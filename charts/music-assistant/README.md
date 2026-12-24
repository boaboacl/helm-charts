# music-assistant

Deploys [Music Assistant](https://www.music-assistant.io/) server
(`ghcr.io/music-assistant/server`) as a single-replica stateful deployment with
persistent `/data` storage. Built on the
[bjw-s common library](https://github.com/bjw-s-labs/helm-charts) (v5.x).

The chart is cluster-agnostic. Site identity (`TZ`, `hostNetwork`,
ingress/TLS, storage class, local library path, sidecar toggle) is
consumer-supplied — see [docs/CHART_CONVENTIONS.md](../../docs/CHART_CONVENTIONS.md)
and the consumer example below.

## Requirements

- Kubernetes >= 1.31 (imposed by the common library)
- A default StorageClass (or set `persistence.data.storageClass` in consumer values)
- Optional: a node-local music library directory if you enable the
  read-only hostPath mount

## Ports

| Surface | Service | Port | Notes |
|---|---|---|---|
| Web UI / API | `music-assistant` | 8095 | HTTP; ingress optional |
| Streamserver | pod | 8097 | Music Assistant streamserver (not part of the default Service) |
| Snapserver | pod | 1704/1705 TCP+UDP, 1780 HTTP | Only when the Snapcast provider is enabled |

## Secret contract

The chart never creates Secrets and contains no secret material. Music
Assistant stores auth users, provider credentials/cookies and settings inside
the `/data` PVC. Consumers needing extra environment variables or mounted
Secrets can use the common-library `env`, `envFrom` or `persistence` entries
directly.

## Optional YouTube Music PO token sidecar

`ytmusicPot.enabled` is `false` by default. When enabled, the chart injects a
second container `ytmusic-pot`
(`docker.io/brainicism/bgutil-ytdlp-pot-provider:2.0.2-node`) bound to loopback
`127.0.0.1:4416` in the same pod, matching Music Assistant's default PO Token
server URL. Probes are node exec probes against loopback because kubelet
`tcpSocket` probes dial the pod IP. The sidecar does not mount `/data`.

## Stored data and PVC adoption

`persistence.data` creates `<fullname>-data` (Release `music-assistant` →
PVC `music-assistant-data`) with `helm.sh/resource-policy: keep` and mounts it
only into the main container at `/data`. A pre-existing claim with that name is
adopted in place by an Argo/Helm upgrade; it is not deleted or recreated.

**Cutover note for legacy raw-manifest deployments:** the common library adds
`app.kubernetes.io/controller: main` to the Deployment selector. Existing
manifests that only had `app.kubernetes.io/name` + `app.kubernetes.io/instance`
cannot be patched in place (Deployment selectors are immutable). During a
migration, delete the legacy Deployment once while sync is paused, then let
Argo/Helm recreate it; the retained PVC (`music-assistant-data`) and its data
are untouched.

## Consumer example (ArgoCD `valuesObject`)

```yaml
controllers:
  main:
    pod:
      # mDNS/uPnP discovery and AirPlay/streaming need layer-2 LAN access.
      hostNetwork: true
      dnsPolicy: ClusterFirstWithHostNet
    containers:
      main:
        env:
          TZ: America/Santiago
persistence:
  data:
    storageClass: openebs-hostpath
  music:
    enabled: true
    type: hostPath
    hostPath: /srv/homelab/media-music
    hostPathType: Directory
    advancedMounts:
      main:
        main:
          - path: /media/music
            readOnly: true
ytmusicPot:
  enabled: true
ingress:
  main:
    enabled: true
    className: traefik
    annotations:
      traefik.ingress.kubernetes.io/router.tls: "true"
    hosts:
      - host: music.example.org
        paths:
          - path: /
            pathType: Prefix
            service:
              identifier: main
              port: 8095
    tls:
      - hosts:
          - music.example.org
```

`pod.hostNetwork` and `pod.dnsPolicy` are common-library pod options under
`controllers.main.pod`. Use `advancedMounts` (rather than `globalMounts`) for
the library mount so the optional sidecar does not receive it.

## Values

| Key | Default | Description |
|---|---|---|
| `controllers.main.replicas` | `1` | Refuses render above 1 (RWO `/data` + LAN discovery) |
| `controllers.main.strategy` | `Recreate` | Avoids two pods overlapping on the RWO claim |
| `controllers.main.containers.main.image` | `ghcr.io/music-assistant/server:2.11.1` | Pinned server image |
| `controllers.main.containers.main.env` | `LOG_LEVEL: info` | App-generic env only; consumers add `TZ` etc. |
| `controllers.main.containers.main.probes` | HTTP `/` :8095 | Readiness 20s delay; liveness 60s delay/failureThreshold 5 |
| `ytmusicPot.enabled` | `false` | Optional loopback PO token sidecar |
| `ytmusicPot.image` | `bgutil-ytdlp-pot-provider:2.0.2-node` | Sidecar image |
| `service.main.ports.http.port` | `8095` | Web UI/API Service port (`music-assistant`) |
| `persistence.data.size` | `10Gi` | `/data` PVC (retained; name `<fullname>-data`) |
| `ingress.main.enabled` | `false` | Disabled by default; configure host/TLS in consumer values |

All other options follow the
[common library values](https://github.com/bjw-s-labs/helm-charts/tree/main/charts/library/common).

## Install

```bash
helm repo add boaboacl https://boaboacl.github.io/helm-charts
helm install music-assistant boaboacl/music-assistant -n applications
```

## Constraints

- **Exactly one replica.** `templates/guard.yaml` refuses `replicas > 1`
  because state is on a single RWO volume and host-network discovery expects one
  instance.
- **No shared storage assumptions.** The default `/data` volume is RWO; do not
  scale horizontally.
- **No automatic TZ/locale.** Consumers set `TZ`; chart defaults contain none.
- **No secret material.** Auth/settings live in `/data`; never put credentials
  in `values.yaml`.
