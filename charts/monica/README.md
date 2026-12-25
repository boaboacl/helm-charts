# monica

Deploys [Monica](https://github.com/monicahq/monica) 6 preview: the Apache web
app, a queue worker and the scheduler, all from the same published image and
sharing one storage volume. Built on the
[bjw-s common library](https://github.com/bjw-s-labs/helm-charts) (v5.x).

The chart is cluster-agnostic. Site identity (`TZ`, `APP_URL`, secrets,
database, SMTP, OIDC), ingress/TLS, storage class and image digest are
consumer-supplied, per [docs/CHART_CONVENTIONS.md](../../docs/CHART_CONVENTIONS.md).

## Requirements

- Kubernetes >= 1.31 (imposed by the common library)
- A default StorageClass, or set `persistence.storage.storageClass`
- A database (SQLite on the storage volume by default, or external
  PostgreSQL/MySQL/MariaDB supplied by consumer env)
- Consumer-provided Secrets for `APP_KEY` and credentials; see below

## Components

| Controller | Container | Command | Purpose |
|---|---|---|---|
| `main` | `main` | image default (`apache2-foreground`) | Web UI, API and `/mcp`, runs migrations on startup |
| `queue` | `queue` | `queue.sh` | Background jobs, emails |
| `cron` | `cron` | `cron.sh` | Scheduled work, reminders |

The image runs Apache as `www-data`. Kubernetes does not grant non-root
processes the low ports like Docker does, so the chart mounts an Apache
`ports.conf`/vhost override from a ConfigMap: Apache listens on unprivileged
port `8080`, while the Service stays on port `80` and targets the named `http`
port. The queue and cron probes also talk to the Service on port 80.

The queue and cron pods run a `wait-for-app` init container that calls the
main Service `/up` endpoint before starting. All three controllers use
`Recreate` and a single replica because they share one ReadWriteOnce PVC.

All three containers receive the main image (including any consumer-supplied
digest), `sharedEnv` and `secret.existingSecrets`. The image's entrypoint only
runs setup/migrations in the main container (`apache2-foreground`); queue/cron
pass `queue.sh` and `cron.sh` as args so they skip setup and just exec the
worker.

## Secret contract

The chart never creates Secrets from values and contains no secret material.
Provide environment through two mechanisms, both consumer-supplied:

1. **`secret.existingSecrets`** injects whole Secrets via `envFrom` into all
   containers. Typical entries: an app Secret with `APP_KEY`, a database
   connection Secret with `DB_USERNAME`/`DB_PASSWORD`, and optional OIDC/SMTP
   secrets.
2. **`sharedEnv`** holds non-secret or `valueFrom.secretKeyRef` environment
   variables applied to every container. Site config such as `APP_URL`,
   `MONICA_SELF_HOSTED=true`, `DB_CONNECTION=pgsql`, `DB_HOST`, `DB_DATABASE`,
   `QUEUE_CONNECTION=database` and `MAIL_*` goes here.

`APP_KEY` must be identical across main, queue and cron. Do not let the
entrypoint generate one: it would only live in the container filesystem and
change on restart.

## MCP

Monica 6 ships a built-in MCP server; no extra container or Service is needed.
It is enabled by default through the `mcp-server` flag and answers at
`https://<host>/mcp` using an API key or OAuth. The ingress must route the whole
host to the main Service.

## Consumer example (ArgoCD `valuesObject`)

```yaml
controllers:
  main:
    containers:
      main:
        image:
          repository: ghcr.io/monicahq/monica
          tag: 6.0.0-preview.3-apache
          digest: sha256:aa5e3107f4c81be7811983147bc886d71689c417235b7f451255b26fc0bc2cf4
sharedEnv:
  APP_NAME: Monica
  APP_ENV: production
  APP_URL: https://monica.example.org
  APP_TRUSTED_PROXIES: "*"
  MONICA_SELF_HOSTED: "true"
  DB_CONNECTION: pgsql
  DB_HOST: my-postgres-rw.database.svc
  DB_PORT: "5432"
  DB_DATABASE: monica
  DB_USERNAME:
    valueFrom:
      secretKeyRef:
        name: monica-pgsql-conn
        key: username
  DB_PASSWORD:
    valueFrom:
      secretKeyRef:
        name: monica-pgsql-conn
        key: password
  QUEUE_CONNECTION: database
  SESSION_DRIVER: database
  CACHE_STORE: database
secret:
  existingSecrets:
    - monica-app-secrets
persistence:
  storage:
    storageClass: openebs-hostpath
ingress:
  main:
    enabled: true
    className: traefik
    annotations:
      traefik.ingress.kubernetes.io/router.tls: "true"
    hosts:
      - host: monica.example.org
        paths:
          - path: /
            pathType: Prefix
            service:
              identifier: main
              port: 80
    tls:
      - hosts:
          - monica.example.org
```

## Values

| Key | Default | Description |
|---|---|---|
| `controllers.main.containers.main.image` | `ghcr.io/monicahq/monica:6.0.0-preview.3-apache` | Pinned preview image; consumers may pin a digest |
| `sharedEnv` | `{}` | Env applied to main, queue and cron containers |
| `secret.existingSecrets` | `[]` | Existing Secrets injected via `envFrom` into all containers |
| `persistence.storage.size` | `5Gi` | Shared PVC `<fullname>-storage`, mounted at `/var/www/html/storage` |
| `service.main.ports.http.port` | `80` | Main Service port |
| `ingress.main.enabled` | `false` | Disabled by default; configure host/TLS in consumer values |

## Updating the preview image

Preview image tags are published per release in
`ghcr.io/monicahq/monica:<version>-apache`. Prefer a release tag over
`main-apache`, which moves with every commit to main. Bump the chart default
tag and `appVersion`, or override the consumer digest in `valuesObject` when
you want reproducible updates.

## Install

```bash
helm repo add boaboacl https://boaboacl.github.io/helm-charts
helm install monica boaboacl/monica -n applications
```
