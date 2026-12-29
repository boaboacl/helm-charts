# Spec: actual-budget and actual-budget-mcp Helm Charts

Status: approved 2026-12-29
Owner: pperez
Date: 2026-12-29

## Objective

Create two generic, cluster-agnostic Helm charts in `boaboacl/helm-charts`:

1. `charts/actual-budget` — deploys the [Actual Budget](https://actualbudget.org)
   sync server / web UI (`ghcr.io/actualbudget/actual`) as a single-replica
   deployment with persistent `/data` and optional HTTP ingress.
2. `charts/actual-budget-mcp` — deploys the
   [`@ellamaxine/actual-budget-mcp`](https://www.npmjs.com/package/@ellamaxine/actual-budget-mcp)
   MCP server in streamable-HTTP mode behind a bearer token, as a ClusterIP-only
   workload with no ingress.

Both charts follow [`docs/CHART_CONVENTIONS.md`](../../CHART_CONVENTIONS.md):
application-generic defaults only, built on the bjw-s common library `5.4.0`.
All site identity (`TZ`, hostnames, TLS, storage class, secret names, Actual
server URL, sync ID) lives in the consumer's Argo `valuesObject` in
`boaboa-iac`.

**Target user:** homelab operator deploying via ArgoCD from `boaboa-iac`, plus
any other cluster-agnostic consumer.

**Success looks like:** `helm install actual-budget boaboacl/actual-budget`
renders a working Actual server with `/data` persistence and optional ingress;
`helm install actual-budget-mcp boaboacl/actual-budget-mcp` renders a non-root
Node pod running the pinned MCP server on port 3000 with an existing Secret
providing env/secrets; both charts pass lint, render, agnosticism check and
negative replica guards; `actual-budget-0.1.0` and `actual-budget-mcp-0.1.0`
are published to `https://boaboacl.github.io/helm-charts`.

## Assumptions

1. Actual Budget latest release `>= 26.12.0` is `v26.12.0` (published
   2026-12-01). The published official image `ghcr.io/actualbudget/actual`
   (same digest as `actualbudget/actual-server`) is pinned to
   `26.12.0@sha256:8d54b6672b0f006b24280899baa16feb84f68b4e79b14040aaaed4227ebe3316`.
   The image runs Node 24 Debian bookworm and has a non-root `actual` user
   (UID/GID 1001) with `/data` owned by that user; the Dockerfile does not set
   `USER`, so the chart explicitly runs the container as UID/GID 1001 with pod
   `fsGroup: 1001` to keep mounted volumes writable.
2. Latest `1.x` of `@ellamaxine/actual-budget-mcp` is `1.0.3`; it pins
   `@actual-app/api@26.12.0`, requires Node `>= 22`, and supports stdio or
   MCP streamable HTTP with bearer auth. The chart runs
   `npx -y @ellamaxine/actual-budget-mcp@1.0.3` on
   `docker.io/library/node:22-bookworm-slim@sha256:c88745c2d38bc82ba20d2bdfdb18423b1d2b8968dbcfc6dbae140044ed14b31e`
   (glibc for `better-sqlite3`).
3. The MCP package reads `ACTUAL_SERVER_URL`, `ACTUAL_SYNC_ID`,
   `ACTUAL_API_KEY` (or `ACTUAL_SESSION_TOKEN`/`ACTUAL_PASSWORD`),
   `ACTUAL_ENCRYPTION_PASSWORD`, `ACTUAL_DATA_DIR`, `TZ`, `MCP_HTTP_PORT`,
   `MCP_HTTP_HOST`, `MCP_BEARER_TOKEN` (>= 16 chars required with HTTP). It
   exposes the ten expected tools `actual_accounts`, `actual_transactions`,
   `actual_budget_month`, `actual_categories`, `actual_payees`,
   `actual_add_transaction`, `actual_add_transfer`,
   `actual_set_transaction_category`, `actual_set_budget_amount`,
   `actual_create_rule` (plus `actual_snapshot`, which is not in the Hermes
   allowlist).
4. Actual Budget v26.12.0 reads OpenID configuration from
   `ACTUAL_OPENID_DISCOVERY_URL`, `ACTUAL_OPENID_CLIENT_ID`,
   `ACTUAL_OPENID_CLIENT_SECRET`, `ACTUAL_OPENID_SERVER_HOSTNAME`,
   `ACTUAL_OPENID_AUTH_METHOD` (`openid` or `oauth2`),
   `ACTUAL_USER_CREATION_MODE` (`manual` or `login`) and
   `ACTUAL_OPENID_ENFORCE`; the redirect URI is
   `<server_hostname>/openid/callback`. The chart only transports these as
   consumer env — it never wires SSO defaults.
5. Charts never create Secrets from values and never contain secret material.
   Consumers reference existing Secrets via `secret.existingSecrets` (injected
   as `envFrom`) and via `sharedEnv`/`env` entries with `valueFrom`.
6. Chart versions start at `0.1.0`, dependency `common` `5.4.0`, published by
   the existing chart-releaser workflow on merge to `main`. Nothing in
   `boaboa-iac` points at `0.*` until the versions are present in the published
   `index.yaml`.

## Commands

```bash
# In boaboacl/helm-charts (branch from origin/main)
helm repo add bjw-s https://bjw-s-labs.github.io/helm-charts
helm repo update
helm dependency update charts/actual-budget
helm dependency update charts/actual-budget-mcp

helm lint charts/actual-budget
helm lint charts/actual-budget-mcp
helm template actual-budget charts/actual-budget
helm template actual-budget-mcp charts/actual-budget-mcp
scripts/check-charts-agnostic.sh

# Negative guard tests (must fail)
helm template actual-budget charts/actual-budget \
  --set controllers.main.replicas=2
helm template actual-budget-mcp charts/actual-budget-mcp \
  --set controllers.main.replicas=2
```

## Project structure

```
charts/actual-budget/
  Chart.yaml          # app chart v0.1.0, appVersion "26.12.0", dep common 5.4.0
  Chart.lock          # generated by helm dependency update (committed)
  values.yaml         # app-generic defaults only
  templates/
    common.yaml       # init + sharedEnv/secret injection + generate
    guard.yaml        # refuse replicas > 1, require image repository
  README.md           # values, ports, secret contract, consumer example

charts/actual-budget-mcp/
  Chart.yaml          # app chart v0.1.0, appVersion "1.0.3", dep common 5.4.0
  Chart.lock          # committed
  values.yaml         # app-generic defaults only
  templates/
    common.yaml       # init + npx package@version args + env/secret injection + generate
    guard.yaml        # refuse replicas > 1, require image/package/version
  README.md           # values, HTTP contract, secret contract, consumer example
```

## Values design — `charts/actual-budget`

### `controllers.main`

- `type: deployment`, `strategy: Recreate`, `replicas: 1`.
- `pod.securityContext.fsGroup: 1001`.
- `containers.main`:
  - image `ghcr.io/actualbudget/actual`, tag `"26.12.0"`, digest
    `sha256:8d54b6672b0f006b24280899baa16feb84f68b4e79b14040aaaed4227ebe3316`,
    `pullPolicy: IfNotPresent`;
  - `securityContext`: `runAsNonRoot: true`, `runAsUser: 1001`,
    `runAsGroup: 1001`;
  - port `http` 5006/TCP;
  - readiness/liveness HTTP `GET /health` on port 5006 (readiness initial 10s
    / period 10s / timeout 5s; liveness initial 30s / period 30s / timeout 5s /
    failureThreshold 5);
  - resources requests `cpu: 100m`, `memory: 256Mi`; limits `memory: 1Gi`;
  - `env: {}`.

### Shared env and secrets

- Top-level `sharedEnv: {}` merged into every container env (consumer overrides
  win via `mergeOverwrite`); supports plain values and `valueFrom` entries.
- Top-level `secret.existingSecrets: []` appended as `envFrom[].secretRef`
  entries. Empty names filtered out. Chart never creates Secrets.

### `service.main`

- Controller `main`, port `http` port `80` → `targetPort: http`, TCP primary.
- Service named `<fullname>` = `actual-budget` for the homelab release.

### `persistence`

- `data`: enabled, type persistentVolumeClaim, `retain: true`,
  `accessMode: ReadWriteOnce`, size `5Gi`, `suffix: data`,
  `advancedMounts.main.main: [{path: /data}]`. No storageClass default;
  consumer sets `openebs-hostpath`. Renders PVC `<fullname>-data`.

### `ingress`

- `ingress.main.enabled: false` by default. Consumers enable Traefik ingress,
  TLS annotations, host and path `/` → service identifier `main` port `80`.

### Guard

- `templates/guard.yaml` fails if `controllers.main.replicas > 1` (single RWO
  `/data` volume and SQLite state) or if image repository is empty.

## Values design — `charts/actual-budget-mcp`

### `controllers.main`

- `type: deployment`, `strategy: Recreate`, `replicas: 1`.
- `pod.securityContext.fsGroup: 1000`.
- `containers.main`:
  - image `docker.io/library/node`, tag `"22-bookworm-slim"`, digest
    `sha256:c88745c2d38bc82ba20d2bdfdb18423b1d2b8968dbcfc6dbae140044ed14b31e`,
    `pullPolicy: IfNotPresent`;
  - `command: ["npx"]`; `args` derived in `templates/common.yaml` as
    `["-y", "<mcp.package>@<mcp.version>"]`;
  - `securityContext`: `runAsNonRoot: true`, `runAsUser: 1000`,
    `runAsGroup: 1000`;
  - env defaults (app-generic, no site identity):
    `ACTUAL_DATA_DIR: /tmp/actual`, `NPM_CONFIG_CACHE: /tmp/.npm`,
    `HOME: /tmp`, `MCP_HTTP_PORT: "3000"`, `MCP_HTTP_HOST: 0.0.0.0`;
  - port `http` 3000/TCP;
  - readiness/liveness TCP probes on port 3000 (readiness initial 10s / period
    10s / timeout 5s; liveness initial 30s / period 30s / timeout 5s /
    failureThreshold 5);
  - resources requests `cpu: 50m`, `memory: 128Mi`; limits `memory: 512Mi`.

### MCP package pin

- Top-level:
  ```yaml
  mcp:
    package: "@ellamaxine/actual-budget-mcp"
    version: "1.0.3"
  ```
- Pinned argument version is configurable in consumer values; guard requires a
  non-empty package and version.

### Env and secrets

- Top-level `env: {}` merged into the main container env (consumer overrides
  chart env defaults; supports `valueFrom`). Consumer supplies
  `TZ`, `ACTUAL_SERVER_URL`, `ACTUAL_SYNC_ID` (and optionally
  `ACTUAL_ENCRYPTION_PASSWORD` via Secret).
- Top-level `secret.existingSecrets: []` appended as `envFrom[].secretRef`.
  Consumer Secret supplies `MCP_BEARER_TOKEN`, `ACTUAL_API_KEY` and, if E2E is
  enabled, `ACTUAL_ENCRYPTION_PASSWORD`. Chart never creates Secrets.

### `service.main`

- Controller `main`, explicit `type: ClusterIP`, port `http` `3000` →
  `targetPort: http`, TCP primary. No Ingress template or values.

### `persistence`

- `actual-data`: type `emptyDir`, `advancedMounts.main.main: [{path: /tmp/actual}]`.
- `npm-cache`: type `emptyDir`, `advancedMounts.main.main: [{path: /tmp/.npm}]`.

### Guard

- `templates/guard.yaml` fails if `controllers.main.replicas > 1` (single
  writable budget cache and serialized SQLite access), if image repository is
  empty, or if `mcp.package`/`mcp.version` is empty.

## Code style

Follow sibling charts: plain 2-space YAML, grouped by common-library keys,
comments only where non-obvious, `templates/common.yaml` initializes the common
loader first, mutates values, then renders via
`{{- include "bjw-s.common.loader.generate" . }}`. Include `templates/guard.yaml`
with `fail` and actionable messages. No site identifiers, domains, `TZ`,
timezone values, cluster FQDNs, storage classes or Secret names in
`values.yaml`.

## Testing strategy

Render-based verification (no unit-test framework in this repo):

1. `helm dependency update` for both charts; commit `Chart.lock`; vendored
   `charts/*.tgz` stay ignored.
2. `helm lint` clean for both charts.
3. Default `helm template actual-budget`:
   - Deployment `actual-budget`, container image pinned by tag+digest, port
     5006, `/health` probes, resources, non-root securityContext, fsGroup 1001;
   - Service `actual-budget` port 80 → named `http`;
   - PVC `actual-budget-data` 5Gi with retain annotation and `/data` mount;
   - no Ingress, no Secret.
4. Default `helm template actual-budget-mcp`:
   - Deployment `actual-budget-mcp`, `npx -y @ellamaxine/actual-budget-mcp@1.0.3`,
     node image pinned by digest, port 3000, TCP probes, non-root UID/GID 1000,
     fsGroup 1000, emptyDir mounts at `/tmp/actual` and `/tmp/.npm`;
   - Service `actual-budget-mcp` ClusterIP port 3000;
   - no Ingress, no Secret.
5. Sample consumer values for each chart (stored as examples in README, and
   rendered locally with `-f`): `TZ`, ingress TLS, storageClass, existingSecret
   envFrom, explicit Secret refs, `ACTUAL_SERVER_URL`/`ACTUAL_SYNC_ID`.
6. Negative guard tests: `--set controllers.main.replicas=2` fails for both
   charts; missing package/version fails for MCP chart.
7. `scripts/check-charts-agnostic.sh` passes.
8. Merge to `main`; wait for Release Charts workflow and verify
   `actual-budget-0.1.0` and `actual-budget-mcp-0.1.0` in
   `https://boaboacl.github.io/helm-charts/index.yaml`.

## Boundaries

Always:

- Run `helm lint`, `helm template` (default and sample consumer), both negative
  guard tests and `scripts/check-charts-agnostic.sh`.
- Keep image/package versions pinned; never use `latest`.
- Bump chart version on chart/template changes.
- Keep chart defaults free of site identity (`TZ`, domains, cluster FQDNs,
  storage class names, secret names, Actual server URL/sync ID).
- Keep MCP chart ClusterIP-only with no Ingress.

Ask first:

- Changing pinned Actual or MCP package versions, changing `common`
  major/minor.
- Exposing the MCP service via Ingress or adding an unauthenticated mode.
- Adding chart-managed Secrets or default credentials.
- Changing default PVC size, port numbers or the replica guard.

Never:

- Put site names, domains, `TZ`, timezone values, `.svc.cluster.local`,
  storageCode or Secret names in `values.yaml`.
- Create Secrets from values or commit secret material/placeholder values.
- Allow replicas > 1 silently or remove the guard.
- Put an Ingress in `actual-budget-mcp`.

## Success criteria

- [ ] `charts/actual-budget` exists with `Chart.yaml` 0.1.0, `appVersion`
      26.12.0, dependency `common` 5.4.0, committed `Chart.lock`, pinned image
      tag+digest in `values.yaml`.
- [ ] `charts/actual-budget-mcp` exists with `Chart.yaml` 0.1.0, `appVersion`
      1.0.3, dependency `common` 5.4.0, committed `Chart.lock`, pinned Node
      image digest and configurable `mcp.package`/`mcp.version` default
      `@ellamaxine/actual-budget-mcp@1.0.3`.
- [ ] `helm lint`, default `helm template`, sample consumer `helm template`,
      both negative guards and `scripts/check-charts-agnostic.sh` pass.
- [ ] READMEs document values, ports, env/secret contract, consumer examples,
      and boundaries.
- [ ] Both 0.1.0 charts published to `https://boaboacl.github.io/helm-charts`.

## Open Questions

None — image/registry, MCP package version and HTTP/bearer support verified
on 2026-12-29.
