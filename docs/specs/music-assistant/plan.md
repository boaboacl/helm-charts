# Implementation Plan: music-assistant Helm Chart

Spec: `docs/specs/music-assistant/SPEC.md` (approved 2026-12-24)
Base: `origin/main` of `boaboacl/helm-charts`

## Overview

Add a generic `charts/music-assistant` chart built on `bjw-s/common 5.4.0`,
replacing Music Assistant's raw homelab manifests. The chart deploys the
`ghcr.io/music-assistant/server:2.11.1` server with `/data` persistent storage,
HTTP port 8095, an optional disabled-by-default `ytmusic-pot` loopback sidecar,
guard against multiple replicas, and consumer-supplied hostNetwork/TZ/ingress/
hostPath/storageClass values. Verify with lint, render variants and the
site-agnostic CI lint, then publish via chart-releaser.

## Architecture decisions

1. **Common library defaults only.** Follow `paperless-ngx`/`browser` patterns:
   `templates/common.yaml` initializes the loader, mutates values when the
   optional sidecar is enabled, then renders through the loader. `values.yaml`
   contains no site identity (`TZ`, domains, storage class, host paths, FQDN).
2. **Stable PVC name.** `persistence.data.suffix: data` renders
   `<fullname>-data`, so release `music-assistant` adopts live PVC
   `music-assistant-data` even when consumers add another persistence item.
3. **Optional sidecar via toggle.** `ytmusicPot.enabled: false` keeps the
   default deployment single-container; enabling injects container
   `ytmusic-pot` with image `docker.io/brainicism/bgutil-ytdlp-pot-provider:2.0.2-node`,
   `--host 127.0.0.1`, loopback node exec probes, and live resource settings.
4. **Single replica guard.** `templates/guard.yaml` fails render when
   `controllers.main.replicas > 1` because RWO `/data` and LAN/hostNetwork
   discovery assume one instance.
5. **No secrets in chart.** Music Assistant stores auth/settings in `/data`; the
   chart creates no Secrets and has no secret-name defaults.

## Dependency graph

```
Chart.yaml + common 5.4.0
        │
        ├── values.yaml (main workload, service, PVC data, ingress scaffold)
        │        │
        │        ├── templates/common.yaml (sidecar injection + loader)
        │        └── templates/guard.yaml (replicas=1)
        │
        └── render checks ──► README ──► merge + chart-releaser publish
```

## Task List

### Phase 1: Chart scaffold and workload

- [ ] Task 1: Scaffold chart and common dependency
- [ ] Task 2: Main workload, sidecar toggle, guards, service/persistence/ingress values

### Checkpoint: Default and variant renders

- [ ] `helm lint charts/music-assistant` passes
- [ ] Default render: Deployment/Service/PVC, no sidecar, no Ingress
- [ ] `ytmusicPot.enabled=true` renders loopback sidecar
- [ ] `controllers.main.replicas=2` fails render
- [ ] Alternate release name preserves `<fullname>-data`

### Phase 2: Documentation and publication

- [ ] Task 3: README and site-agnostic lint
- [ ] Task 4: Merge and verify published `0.1.0` in chart repo index

### Checkpoint: Published chart

- [ ] `scripts/check-charts-agnostic.sh` passes
- [ ] `music-assistant` `0.1.0` present at
  `https://boaboacl.github.io/helm-charts/index.yaml`
- [ ] boaboa-iac can consume it with `targetRevision: "0.*"`

## Risks and Mitigations

| Risk | Impact | Mitigation |
| --- | --- | --- |
| Common library names differ from live resources | PVC/Service/Deployment adoption fails | Verify with `helm template` before handoff; use `persistence.data.suffix: data`; confirm Deployment/Service/Ingress names with release `music-assistant`. |
| Immutable Deployment selector differs (adds controller label) | Argo sync fails at cutover | Document one-time legacy Deployment delete in README and boaboa migration plan; PVC untouched. |
| Sidecar probe/schema incompatibility in common v5 | Render fails or pod not Ready | Use `type: COMMAND` + `command` list and loopback node probe; render/lint assertion. |
| Site config leaks into chart defaults | CI `check-charts-agnostic.sh` fails | Keep TZ/domains/host paths/storageClass only as comments/README examples; run lint. |
| Chart release not yet published | Argo source unavailable | Merge/publish chart first, verify `index.yaml` entry before boaboa-iac switch. |

## Open Questions

None blocking.
