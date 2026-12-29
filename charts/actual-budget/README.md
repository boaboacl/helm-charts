# actual-budget

Deploys the [Actual Budget](https://actualbudget.org) server
(`ghcr.io/actualbudget/actual`) as a single-replica deployment with persistent
`/data` storage and an optional HTTP ingress. Built on the
[bjw-s common library](https://github.com/bjw-s-labs/helm-charts) (v5.x).

The chart is cluster-agnostic. Site identity (`TZ`, OIDC provider settings,
ingress/TLS, storage class, Secret names) is consumer-supplied — see
[docs/CHART_CONVENTIONS.md](../../docs/CHART_CONVENTIONS.md) and the consumer
example below.

## Requirements

- Kubernetes >= 1.31 (imposed by the common library)
- A default StorageClass (or set `persistence.data.storageClass` in consumer values)

## Ports

| Surface | Service | Port | Notes |
|---|---|---|---|
| Web UI / sync API | `actual-budget` | 80 | Targets named container port `http` (5006) |

## Image and security context

The chart pins `ghcr.io/actualbudget/actual:26.12.0` by tag and digest. The
image ships an `actual` user (UID/GID 1001) and `/data` is owned by it; the
chart runs the container as UID/GID 1001 with pod `fsGroup: 1001` so a freshly
provisioned PVC mounted at `/data` stays writable.

## Secret contract

The chart never creates Secrets and contains no secret material.

- `secret.existingSecrets` lists existing Secret names injected wholesale into
  every container with `envFrom[].secretRef`.
- `sharedEnv` holds env vars (plain or `valueFrom` Secret references) merged
  into every container; empty by default.

For OIDC, consumers set `ACTUAL_OPENID_DISCOVERY_URL`,
`ACTUAL_OPENID_CLIENT_ID`, `ACTUAL_OPENID_CLIENT_SECRET` (from a
`secretKeyRef`), `ACTUAL_OPENID_SERVER_HOSTNAME`, `ACTUAL_OPENID_AUTH_METHOD`,
and `ACTUAL_USER_CREATION_MODE` via `sharedEnv`. Leave
`ACTUAL_OPENID_ENFORCE` unset to keep local password login as break-glass.
The provider redirect URI is `<ACTUAL_OPENID_SERVER_HOSTNAME>/openid/callback`.

## Stored data and PVC

`persistence.data` creates `<fullname>-data` (release `actual-budget` → PVC
`actual-budget-data`) with `helm.sh/resource-policy: keep` and mounts it at
`/data`. Server files and budgets live there; back it up before upgrades.

## Consumer example (ArgoCD `valuesObject`)

```yaml
sharedEnv:
  TZ: America/Santiago
  ACTUAL_OPENID_DISCOVERY_URL: https://sso.example.org/application/o/actual-budget/.well-known/openid-configuration
  ACTUAL_OPENID_CLIENT_ID: actual-budget
  ACTUAL_OPENID_CLIENT_SECRET:
    valueFrom:
      secretKeyRef:
        name: actual-budget-oidc
        key: OIDC_CLIENT_SECRET
  ACTUAL_OPENID_SERVER_HOSTNAME: https://actual-budget.example.org
  ACTUAL_OPENID_AUTH_METHOD: openid
  ACTUAL_USER_CREATION_MODE: login
secret:
  existingSecrets:
    - actual-budget-oidc
persistence:
  data:
    storageClass: openebs-hostpath
ingress:
  main:
    enabled: true
    className: traefik
    annotations:
      traefik.ingress.kubernetes.io/router.tls: "true"
    hosts:
      - host: actual-budget.example.org
        paths:
          - path: /
            pathType: Prefix
            service:
              identifier: main
              port: 80
    tls:
      - hosts:
          - actual-budget.example.org
```

## Values

| Key | Default | Description |
|---|---|---|
| `controllers.main.replicas` | `1` | Refuses render above 1 (single RWO `/data` + SQLite) |
| `controllers.main.strategy` | `Recreate` | Avoids two pods overlapping on the RWO claim |
| `controllers.main.containers.main.image` | `ghcr.io/actualbudget/actual:26.12.0@sha256:8d54b6672b0f006b24280899baa16feb84f68b4e79b14040aaaed4227ebe3316` | Pinned server image |
| `controllers.main.containers.main.probes` | HTTP `/health` :5006 | Readiness 10s delay; liveness 30s delay/failureThreshold 5 |
| `sharedEnv` | `{}` | Env vars merged into every container; supports `valueFrom` |
| `secret.existingSecrets` | `[]` | Existing Secrets injected via `envFrom` |
| `service.main.ports.http.port` | `80` | Web UI/API Service port; targets `http` (5006) |
| `persistence.data.size` | `5Gi` | `/data` PVC (retained; name `<fullname>-data`) |
| `ingress.main.enabled` | `false` | Disabled by default; configure host/TLS in consumer values |

All other options follow the
[common library values](https://github.com/bjw-s-labs/helm-charts/tree/main/charts/library/common).

## Install

```bash
helm repo add boaboacl https://boaboacl.github.io/helm-charts
helm install actual-budget boaboacl/actual-budget -n applications
```

## Constraints

- **Exactly one replica.** `templates/guard.yaml` refuses `replicas > 1`
  because budget state lives on a single RWO volume.
- **No automatic TZ/OIDC.** Consumers set `TZ`, OIDC env vars and Secret names;
  chart defaults contain none.
- **No secret material.** Never put credentials in `values.yaml`.
