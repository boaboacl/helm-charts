# Tasks: music-assistant Helm Chart

Spec: `docs/specs/music-assistant/SPEC.md`
Plan: `docs/specs/music-assistant/plan.md`

## Task 1: Scaffold chart and common dependency

**Description:** Create `charts/music-assistant/` with `Chart.yaml` (apiVersion
v2, application, version `0.1.0`, `appVersion: "2.11.1"`), dependency on
`common` `5.4.0` from `https://bjw-s-labs.github.io/helm-charts/`, and minimal
`templates/common.yaml` + `templates/guard.yaml`. Run `helm dependency update
charts/music-assistant`; commit `Chart.lock`, do not commit vendored tgz.

**Acceptance criteria:**
- [ ] `Chart.yaml` declares `common` `5.4.0`; `Chart.lock` is generated.
- [ ] `git status` does not include `charts/music-assistant/charts/*.tgz`.
- [ ] `helm template music-assistant charts/music-assistant` runs.

**Verification:**
- [ ] `helm dependency update charts/music-assistant`
- [ ] `helm template music-assistant charts/music-assistant`

**Dependencies:** None

**Files likely touched:** `charts/music-assistant/Chart.yaml`,
`charts/music-assistant/Chart.lock`, `charts/music-assistant/templates/common.yaml`,
`charts/music-assistant/templates/guard.yaml`

**Estimated scope:** Small (3-4 files)

## Task 2: Workload, sidecar toggle, service, persistence, ingress values

**Description:** Fill `values.yaml` with app-generic defaults: `controllers.main`
(deployment, Recreate, replicas 1, image `ghcr.io/music-assistant/server:2.11.1`,
port http 8095, `LOG_LEVEL: info`, HTTP probes, resources), `ytmusicPot` disabled
block (image/args/loopback probes/resources), `service.main` port 8095, PVC
`persistence.data` 10Gi `suffix: data` mounted `/data` with `retain: true`, and
`ingress.main` disabled. Implement sidecar injection in `templates/common.yaml`
before loader generate and replicas guard in `templates/guard.yaml`. Add
commented/written hostPath music example only as comments/README consumer config.

**Acceptance criteria:**
- [ ] Default render has Deployment `music-assistant`, one `main` container, env
      `LOG_LEVEL`, probes on 8095, resources, Service port 8095, PVC
      `music-assistant-data` with keep annotation, no Ingress/sidecar.
- [ ] `--set ytmusicPot.enabled=true` adds `ytmusic-pot` container with expected
      image, args and loopback exec probes.
- [ ] `--set controllers.main.replicas=2` exits non-zero with clear message.
- [ ] Alternate release name renders PVC `<fullname>-data`.
- [ ] `values.yaml` contains no `TZ`, site domain/name, FQDN, storageClass or
      hostPath live default.

**Verification:**
- [ ] `helm lint charts/music-assistant`
- [ ] `helm template` default + sidecar + replicas=2 + alternate release
- [ ] `scripts/check-charts-agnostic.sh`

**Dependencies:** Task 1

**Files likely touched:** `charts/music-assistant/values.yaml`,
`charts/music-assistant/templates/common.yaml`,
`charts/music-assistant/templates/guard.yaml`

**Estimated scope:** Medium (3 files)

## Checkpoint: Chart render matrix

- [ ] Default, sidecar-enabled, replicas>1 failure, alternate release renders
      match spec.
- [ ] Review rendered manifests before writing README/publication.

## Task 3: README and site-agnostic lint

**Description:** Write `charts/music-assistant/README.md` covering purpose,
values table, service/stream/snapcast ports, `ytmusicPot` toggle, consumer
values example (hostNetwork/ClusterFirstWithHostNet, TZ, hostPath music
read-only, ingress/TLS, storageClass, sidecar), secret posture (no chart
Secrets; `/data` state), and migration notes (immutable selector requires
legacy Deployment delete; PVC adoption). Run lint and agnostic check.

**Acceptance criteria:**
- [ ] README documents all values, sidecar, consumer example, ports, PVC
      adoption and selector cutover note.
- [ ] `helm lint charts/music-assistant` clean.
- [ ] `scripts/check-charts-agnostic.sh` passes.
- [ ] No secret material or live site identifiers in chart files except README
      examples.

**Verification:**
- [ ] `helm lint charts/music-assistant`
- [ ] `scripts/check-charts-agnostic.sh`

**Dependencies:** Task 2

**Files likely touched:** `charts/music-assistant/README.md`

**Estimated scope:** Small (1 file)

## Checkpoint: Static verification complete

- [ ] All chart success criteria in spec met
- [ ] Ready to merge/publish chart

## Task 4: Merge and publish chart 0.1.0

**Description:** Commit/merge the chart change on `main` so the existing
chart-releaser workflow publishes `music-assistant` `0.1.0` to
`https://boaboacl.github.io/helm-charts`. Verify the index lists it.

**Acceptance criteria:**
- [ ] Chart change merged on `helm-charts` `main`.
- [ ] Release workflow publishes `music-assistant-0.1.0`.
- [ ] `https://boaboacl.github.io/helm-charts/index.yaml` includes
      `music-assistant` `0.1.0`.

**Verification:**
- [ ] `helm repo update && helm search repo boaboacl/music-assistant`
- [ ] `curl -fsS https://boaboacl.github.io/helm-charts/index.yaml | grep -A5 music-assistant`

**Dependencies:** Task 3

**Files likely touched:** none beyond merged chart; release workflow output

**Estimated scope:** Small (release step)
