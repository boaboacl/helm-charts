# multica-runtime

An always-on Multica daemon runtime running the
`ghcr.io/boaboacl/multica-runtime-image` image (Multica CLI, OpenCode, mise,
git credential helper). It registers an OpenCode runtime, keeps its profile
and repo cache on a single RWO volume, and mounts the runtime credentials from
existing Secrets supplied by the consumer.

The chart is cluster-agnostic. Site values (Multica URL, workspace slug,
device name, secret names, NetworkPolicy rules, image digest) live in the
consumer's Argo CD `valuesObject`; for this homelab that is `boaboa-iac`.

## Values highlights

| Key | Default | Notes |
| --- | --- | --- |
| `controllers.main.containers.main.image.repository` | empty | Required. Consumer supplies `ghcr.io/boaboacl/multica-runtime-image`. |
| `controllers.main.containers.main.image.tag` / `.digest` | `latest` / empty | Pin `.digest` in the consumer. |
| `controllers.main.containers.main.env` | profile, HOME, concurrency, workspaces root | Consumer must set `MULTICA_SERVER_URL` and `MULTICA_WORKSPACE_SLUG`; optionally `MULTICA_DEVICE_NAME` and `MULTICA_RUNTIME_NAME`. |
| `secret.multicaToken.existingSecret` / `.key` | empty / `token` | Secret with the workspace-scoped Multica PAT. Mounted at `/run/secrets/multica-pat`. Required. |
| `secret.opencodeAuth.existingSecret` / `.key` | empty / `opencode-auth.json` | Secret with the minimal OpenCode DeepSeek credential export. Mounted at `/run/secrets/opencode-auth.json`. Required. |
| `persistence.data` | 10Gi PVC at `/home/runtime` | Retained on uninstall. Holds the daemon profile, repo cache, OpenCode credentials and per-project mise toolchains. |
| `networkpolicies` | `{}` | Optional native rules; consumer supplies site-specific DNS/Multica/egress rules. |

The chart refuses to render with more than one replica, or without the two
secret names and the Multica server/workspace env vars.

## Consumer example

```yaml
controllers:
  main:
    containers:
      main:
        image:
          repository: ghcr.io/boaboacl/multica-runtime-image
          tag: latest
          digest: sha256:<image-digest>
        env:
          MULTICA_SERVER_URL: https://multica.example.org
          MULTICA_WORKSPACE_SLUG: my-workspace
          MULTICA_DEVICE_NAME: my-host
          MULTICA_RUNTIME_NAME: my-host
secret:
  multicaToken:
    existingSecret: multica-runtime-token
    key: token
  opencodeAuth:
    existingSecret: multica-runtime-opencode-auth
    key: opencode-auth.json
networkpolicies:
  main:
    enabled: true
    type: native
    policyTypes:
      - Ingress
      - Egress
    rules:
      ingress: []
      egress: []
```
