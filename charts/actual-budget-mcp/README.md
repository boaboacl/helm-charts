# actual-budget-mcp

Deploys [`@ellamaxine/actual-budget-mcp`](https://www.npmjs.com/package/@ellamaxine/actual-budget-mcp)
on Node (`docker.io/library/node:22-bookworm-slim`) in MCP streamable HTTP mode
with a bearer-token requirement. Built on the
[bjw-s common library](https://github.com/bjw-s-labs/helm-charts) (v5.x).

The chart is cluster-agnostic and ClusterIP-only: it renders **no Ingress** and
no NodePort/LoadBalancer service. Site identity (`TZ`, Actual server URL, sync
ID, Secret names, ingress-less exposure) is consumer-supplied — see
[docs/CHART_CONVENTIONS.md](../../docs/CHART_CONVENTIONS.md) and the consumer
example below.

## Requirements

- Kubernetes >= 1.31 (imposed by the common library)
- An existing Secret with `MCP_BEARER_TOKEN` (>= 16 chars), `ACTUAL_API_KEY`
  (or `ACTUAL_SESSION_TOKEN`/`ACTUAL_PASSWORD`) and, when the budget is
  end-to-end encrypted, `ACTUAL_ENCRYPTION_PASSWORD`
- Egress from the pod to `npx` registry on first start (scratch caches are
  emptyDir, so each pod downloads the pinned package) and to the Actual server

## Ports and endpoint

| Surface | Service | Port | Notes |
|---|---|---|---|
| MCP streamable HTTP | `actual-budget-mcp` (ClusterIP) | 3000 | Endpoint `/mcp`; bearer token required |

## Runtime contract

- The chart runs `npx -y <mcp.package>@<mcp.version>` with the Node image
  pinned by tag+digest (`node:22-bookworm-slim`, glibc for `better-sqlite3`).
  Default package/version: `@ellamaxine/actual-budget-mcp@1.0.3`.
- Container runs as non-root `node` (UID/GID 1000) with pod `fsGroup: 1000`.
- HTTP mode is enabled via chart env defaults: `MCP_HTTP_PORT=3000`,
  `MCP_HTTP_HOST=0.0.0.0`.
- `ACTUAL_DATA_DIR=/tmp/actual`, `NPM_CONFIG_CACHE=/tmp/.npm`, `HOME=/tmp`.
  `/tmp/actual` and `/tmp/.npm` are emptyDir volumes; caches do not survive
  pod replacement.
- TCP readiness/liveness probes on port 3000.
- The bearer token is mandatory: the server exits if `MCP_BEARER_TOKEN` is
  missing or shorter than 16 characters.

### Exposed tools

The pinned server exposes these tools (plus `actual_snapshot`, which consumers
may exclude via client allowlists):

- Read: `actual_accounts`, `actual_transactions`, `actual_budget_month`,
  `actual_categories`, `actual_payees`
- Write: `actual_add_transaction`, `actual_add_transfer`,
  `actual_set_transaction_category`, `actual_set_budget_amount`,
  `actual_create_rule`

Write tools preview/confirm or duplicate-check before writing; set
`ACTUAL_READ_ONLY=1` in consumer `env` to omit write tools entirely.

## Secret contract

The chart never creates Secrets and contains no secret material.

- `secret.existingSecrets` lists existing Secret names injected wholesale into
  the container with `envFrom[].secretRef` (e.g. `MCP_BEARER_TOKEN`,
  `ACTUAL_API_KEY`, `ACTUAL_ENCRYPTION_PASSWORD`).
- `env` holds env vars merged into the container env (consumer overrides chart
  defaults; supports `valueFrom`).

Consumers supply at least:

- `TZ` (timezone for "today" and default dates)
- `ACTUAL_SERVER_URL`
- `ACTUAL_SYNC_ID`
- `ACTUAL_API_KEY` (or `ACTUAL_SESSION_TOKEN`/`ACTUAL_PASSWORD`) via Secret
- `MCP_BEARER_TOKEN` via Secret
- optional `ACTUAL_ENCRYPTION_PASSWORD` via Secret when E2E is on

## Consumer example (ArgoCD `valuesObject`)

```yaml
env:
  TZ: America/Santiago
  ACTUAL_SERVER_URL: http://actual-budget.applications.svc.cluster.local
  ACTUAL_SYNC_ID: 00000000-0000-0000-0000-000000000000
  MCP_HTTP_PORT: "3000"
  MCP_HTTP_HOST: 0.0.0.0
secret:
  existingSecrets:
    - actual-budget-mcp
```

The referenced Secret `actual-budget-mcp` is created out-of-band (SealedSecret)
with `MCP_BEARER_TOKEN` (`openssl rand -hex 32`), `ACTUAL_API_KEY`, and
`ACTUAL_ENCRYPTION_PASSWORD` only if E2E is enabled.

## Values

| Key | Default | Description |
|---|---|---|
| `mcp.package` | `@ellamaxine/actual-budget-mcp` | MCP package run via `npx` |
| `mcp.version` | `1.0.3` | Pinned package version (required; `latest` not allowed) |
| `controllers.main.replicas` | `1` | Refuses render above 1 (single serialized budget cache) |
| `controllers.main.strategy` | `Recreate` | Avoids overlapping pods on the scratch cache |
| `controllers.main.containers.main.image` | `node:22-bookworm-slim@sha256:c88745c2d38bc82ba20d2bdfdb18423b1d2b8968dbcfc6dbae140044ed14b31e` | Pinned Node image |
| `env` | `{}` | Env vars merged into the container; supports `valueFrom` |
| `secret.existingSecrets` | `[]` | Existing Secrets injected via `envFrom` |
| `service.main.type` | `ClusterIP` | Never exposed beyond the cluster |
| `service.main.ports.http.port` | `3000` | MCP HTTP Service port |
| `persistence.actual-data` / `npm-cache` | `emptyDir` at `/tmp/actual`, `/tmp/.npm` | Scratch caches |

All other options follow the
[common library values](https://github.com/bjw-s-labs/helm-charts/tree/main/charts/library/common).

## Install

```bash
helm repo add boaboacl https://boaboacl.github.io/helm-charts
helm install actual-budget-mcp boaboacl/actual-budget-mcp -n applications \
  --set env.ACTUAL_SERVER_URL=http://actual-budget.applications.svc.cluster.local \
  --set env.ACTUAL_SYNC_ID=<sync-id> \
  --set secret.existingSecrets[0]=actual-budget-mcp
```

## Constraints

- **Exactly one replica.** `templates/guard.yaml` refuses `replicas > 1`
  because tool calls share one serialized SQLite budget cache.
- **No Ingress.** This chart intentionally has no ingress template; keep the
  service ClusterIP-only and reach it from in-cluster clients.
- **Bearer token required.** Do not remove `MCP_HTTP_PORT`/`MCP_BEARER_TOKEN`
  expectations; the upstream server refuses unauthenticated HTTP mode.
- **No automatic TZ/Actual target.** Consumers set `TZ`,
  `ACTUAL_SERVER_URL`, `ACTUAL_SYNC_ID` and Secret names; chart defaults contain
  none.
- **No secret material.** Never put credentials in `values.yaml`.
