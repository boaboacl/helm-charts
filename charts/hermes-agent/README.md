# hermes-agent

Deploys [NousResearch Hermes Agent](https://github.com/NousResearch/hermes-agent) as a single stateful pod running `gateway run` under the image's internal s6-overlay supervision, with the supervised web dashboard and the OpenAI-compatible API server exposed as Services.

Built on the [bjw-s common library](https://github.com/bjw-s-labs/helm-charts) (v5.x).

## Requirements

- Kubernetes >= 1.31 (imposed by the common library)
- A default StorageClass (the chart creates an 8Gi PVC for `/opt/data`)

## Before installing

The image reads credentials from environment variables (which override `/opt/data/.env`). Create a Secret out-of-band with everything the agent needs:

```bash
kubectl create ns hermes

cat > hermes.env <<'EOF'
# Required: at least one model provider key
OPENAI_API_KEY=sk-...
# ANTHROPIC_API_KEY=sk-ant-...
# GLM_API_KEY=...          # z.ai / ZhipuAI GLM (provider: zai; the coding-plan
#                           # endpoint is auto-detected from the key)

# Required with default values (dashboard auth gate fails closed otherwise)
HERMES_DASHBOARD_BASIC_AUTH_USERNAME=admin
HERMES_DASHBOARD_BASIC_AUTH_PASSWORD=change-me        # what you type at login
HERMES_DASHBOARD_BASIC_AUTH_SECRET=openssl-rand-base64-32-output  # session token-signing key; set it so logins survive pod restarts

# Recommended before exposing the API service
# API_SERVER_KEY=run-openssl-rand-hex-32

# Optional: chat platform tokens
# TELEGRAM_BOT_TOKEN=...
# DISCORD_BOT_TOKEN=...
EOF

kubectl -n hermes create secret generic hermes-agent-env --from-env-file=hermes.env
```

> The chart never creates Secrets from values and no secret material belongs in `values.yaml`.

## Install

```bash
helm install hermes ./charts/hermes-agent -n hermes
# or from this repo's published charts:
helm repo add boaboacl https://boaboacl.github.io/helm-charts
helm install hermes boaboacl/hermes-agent -n hermes
```

Enable env injection by setting `secret.existingSecret` to your Secret's name — the default `""` disables it entirely.

## Site config is consumer-supplied

This chart ships no site identity — no `TZ`, no hostnames, no Secret names as
live defaults (see [docs/CHART_CONVENTIONS.md](../../docs/CHART_CONVENTIONS.md)).
A bare install boots the gateway but the dashboard fails closed until
credentials arrive (set `secret.existingSecret` to a Secret containing at
least `HERMES_DASHBOARD_BASIC_AUTH_*`). Everything deployment-specific is set
by the consumer; the homeserver wires it in
[boaboa-iac](https://github.com/boaboacl/boaboa-iac)'s Argo `valuesObject`:

```yaml
controllers:
  main:
    containers:
      main:
        env:
          TZ: America/Santiago        # site locale
secret:
  existingSecret: hermes-agent-env    # site Secret name
ingress:
  main:
    enabled: true
    # ...host, className, TLS per site
```

> The model choice itself (`model.provider` / `model.default` in `config.yaml`) has no env var by design — set it after first boot via the dashboard (**Models → Change**) or `kubectl exec -it deploy/hermes-agent -- hermes model`. It persists in the PVC.

## Deploying with ArgoCD (GitOps)

This chart is deployed by [boaboa-iac](https://github.com/boaboacl/boaboa-iac) using the app-of-apps pattern:

- `applications/hermes-agent/apps/helm.yaml` — ArgoCD Application sourcing this chart (`targetRevision: "0.*"`) with `valuesObject` for `secret.existingSecret` and the ingress
- `applications/hermes-agent/resources/` — a SealedSecret (sealed for the target namespace) replacing the manual `kubectl create secret` step:

```bash
kubectl -n applications create secret generic hermes-agent-env \
  --from-env-file=hermes.env --dry-run=client -o yaml \
  | kubeseal --controller-namespace kube-system \
      --controller-name sealed-secrets-controller \
      --namespace applications -o yaml \
  > hermes-agent-env-sealed.yaml
```

Keep channel tokens in the SealedSecret only — env vars override whatever the dashboard's QR-pairing flows write to `/opt/data/.env`.

## Access

| Surface | Service | Port | Notes |
|---|---|---|---|
| Web dashboard | `hermes-agent-main` | 9119 | basic-auth via the Secret vars; supervised by s6 |
| OpenAI-compatible API | `hermes-agent-api` | 8642 | set `API_SERVER_KEY` (min 8 chars) before use |

Port-forward for a quick look: `kubectl -n hermes port-forward svc/hermes-agent-main 9119:9119`

### Enabling an Ingress for the dashboard

Use a values file (`my-values.yaml`) — nested arrays like `hosts` are replaced wholesale by `--set`, so `--set 'ingress.main.hosts[0].host=...'` would drop the paths:

```yaml
ingress:
  main:
    enabled: true
    hosts:
      - host: hermes.example.com
        paths:
          - path: /
            pathType: Prefix
            service:
              identifier: main
              port: 9119
```

## Values

| Key | Default | Description |
|---|---|---|
| `controllers.main.containers.main.image.tag` | `v1.0.8` | Pinned upstream image tag (single source of truth: initContainers and the optional backup CronJob inherit it) |
| `secret.existingSecret` | `""` | Existing Secret injected as env via `envFrom` (disabled until set) |
| `persistence.data.size` | `8Gi` | Size of the `/opt/data` PVC (all agent state) |
| `persistence.data.retain` | `true` | Keep the PVC on uninstall |
| `controllers.main.containers.main.env` | see `values.yaml` | `HERMES_DASHBOARD`, `API_SERVER_*` (site env like `TZ` is consumer-supplied) |
| `service.main.ports.http.port` | `9119` | Dashboard |
| `service.api.ports.http.port` | `8642` | OpenAI-compatible API |
| `ingress.main.enabled` | `false` | Dashboard Ingress (see snippet above) |
| `backup.enabled` | `false` | Optional nightly backup CronJob (see below) |
| `backup.schedule` | `"30 4 * * *"` | Backup CronJob schedule |
| `backup.timeZone` | `""` | Schedule timezone (consumer sets the site zone) |
| `backup.hostPath` | `""` | Node directory for the archives (required when `backup.enabled`) |
| `backup.retention` | `14` | Number of daily archives to keep |
| `backup.name` | `""` | CronJob name override (defaults to `<fullname>-backup`) |

All other options follow the [common library values](https://github.com/bjw-s-labs/helm-charts/tree/main/charts/library/common).

### Init containers inherit the main image

Any entry under `controllers.main.initContainers` that does not define its own
`image` gets `controllers.main.containers.main.image` (repository, tag/digest,
pullPolicy) at render time. Consumers therefore pin the image tag only once,
in the chart's `values.yaml` (or a single override of the main image). An init
container with an explicit `image.repository`/`tag`/`digest` keeps its own
image. `backup` uses the same main image.

## Backup CronJob (optional, disabled by default)

`backup.enabled: true` renders a nightly `CronJob` that archives the agent
identity set (SOUL.md, memories, cron, skills, profiles, config.yaml, .env,
auth.json, kanban, plus WAL-consistent SQLite copies) from the `/opt/data` PVC
onto a node `hostPath` (created with `DirectoryOrCreate`, mounted at
`/backups`). The job runs as root and mounts the PVC read-only.

```yaml
backup:
  enabled: true
  hostPath: /path/on/node/for/backups   # site-specific
  timeZone: <IANA timezone>             # site-specific
  schedule: "30 4 * * *"                # optional
  retention: 14                         # optional
```

`backup.enabled` fails rendering if `backup.hostPath` is empty or `retention < 1`.
The backup container image is derived from the main container image, so a
tag bump needs no second pin. Manual run:
`kubectl create job --from=cronjob/<cronjob-name> -n <namespace> <name>-now`.

## Constraints

- **Exactly one replica.** All state (sessions, memory, skills, SQLite `state.db`) lives on the single `/opt/data` volume; concurrent gateways corrupt it. The chart refuses to render with `replicas > 1`.
- **Never share `/opt/data`** between two hermes deployments.
- **Do not override the container command/entrypoint** — the s6-overlay dispatcher must own PID 1 for supervised services (gateway, dashboard, per-profile gateways).
- The pod starts as root (`runAsUser: 0`) so the image's stage2 init can fix volume ownership; s6 then drops everything to the `hermes` user (UID 10000).
- Upgrades: bump the image tag in the chart and release; the image runs config migrations on boot. PVC is retained. Do not pin the image again in consumer values (init containers and the backup CronJob inherit it). With ArgoCD, a manual sync of a child app must wait for the parent app-of-apps to apply the updated Application CR; otherwise the child can sync the old `valuesObject` against the new chart.

## Managing the agent

The setup wizard is skipped in favor of env-only bootstrap. For anything else, exec into the running pod — the `hermes` shim drops root automatically:

```bash
kubectl -n hermes exec deploy/hermes-agent -- hermes gateway status
kubectl -n hermes exec deploy/hermes-agent -- hermes profile create coder
kubectl -n hermes exec deploy/hermes-agent -- hermes logs --follow
```

Additional profiles are s6-supervised in the same pod; give each profile its own `API_SERVER_PORT` if you expose more than one API server.
