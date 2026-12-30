# Versions: newest stable, checked upstream

**Rule: always promote the latest stable.** Every component is promoted to its
latest stable release (no rc, beta or alpha) whenever one is out, re-checked
upstream at the start of work. A pin that is older than the latest stable is a
finding to fix, not a default to keep. The Kubernetes version is
the latest stable release (the newest patch of the newest minor) if possible.
Step back only when a component actually fails on it (check the support
matrices), and record the hold and its reason. A tool's "newer than supported"
warning alone is not a reason to step back. Pass `--kubernetes-version`
explicitly so the choice is visible. Never stay on an EOL line. Record any deliberate
hold with its reason (in the setup script comment and in the table below).

The same rule applies to OpenShift / CRC operator pins: install the newest CSV
in the channel and approve only that InstallPlan (do not approve an older
InstallPlan the subscription generated, and do not leave Manual approval
pending on a stale one).

## Re-check recipes

```bash
# GitHub releases (stable only)
gh release list -R istio/istio --exclude-pre-releases -L 5
gh release list -R kedacore/http-add-on --exclude-pre-releases -L 5
gh release list -R kubernetes/minikube --exclude-pre-releases -L 5

# Helm chart repos
helm repo add grafana-community https://grafana-community.github.io/helm-charts
helm repo add grafana https://grafana.github.io/helm-charts
helm repo update
helm search repo grafana-community/loki --versions | head -3
helm search repo grafana/mimir-distributed --versions | head -3
curl -s https://kedacore.github.io/charts/index.yaml | grep -m3 'version:'   # or any repo's index.yaml

# OCI charts
helm show chart oci://quay.io/strimzi-helm/strimzi-kafka-operator --version 1.4.0

# Container tags
skopeo list-tags docker://docker.io/library/redis | grep '^8\.'
skopeo inspect --no-tags docker://docker.io/otel/opentelemetry-collector-contrib:0.167.0

# Before bumping a chart: diff its values and render it with the skill's values
helm show values <repo>/<chart> --version <new> > new.yaml
helm template <rel> <repo>/<chart> --version <new> -f <values>   # confirm Service names and ports
```

Kubernetes: `gh release list -R kubernetes/kubernetes --exclude-pre-releases`
for the newest patch of each minor, then check each component's supported
Kubernetes range (Istio supported-releases page, Strimzi release notes, KEDA
compatibility table, CNPG supported releases, minikube release notes). Use the
latest stable release; step back only for a component that fails on it.

## Pin table (surveyed 2026-12-29)

| Component | Pin | Where | Notes |
|---|---|---|---|
| minikube | v1.39.0 (floor; latest stable, 2026-09-02) | `setup-profile.sh` check | supports Kubernetes up to 1.37 (default v1.37.0) |
| Kubernetes | v1.37.4 | `setup-profile.sh` `--kubernetes-version` | override with `KUBERNETES_VERSION`. Held at v1.37.4: not live-verified on v1.38.x; the next live run tries v1.38 first and records the result. Context: Istio 1.32 does not list 1.38 and minikube v1.39.0 defaults to 1.37 |
| kubectl | 1.37.4 | host | within one minor of the cluster |
| helm | 4.3.3 (3.13+ works) | host | |
| Istio | 1.32.2 | `setup-istio.sh` `ISTIO_VERSION` | istioctl must match; Kiali comes from the 1.32 addon manifest; the supported-releases table lists Kubernetes 1.33-1.37 for 1.32 |
| KEDA | 2.21.2 | `setup-keda.sh` | chart 2.21.2 |
| KEDA HTTP add-on | 0.16.0 (chart; app 0.16.1) | `setup-keda.sh` | newest chart is 0.16.0; `interceptor.readinessTimeout` replaces `interceptor.replicas.waitTimeout`; see known-issues Issue 5 |
| Strimzi | 1.4.0 | `setup-kafka-operator.sh` | v1 CRDs only; Kafka 4.4.0 default (4.3.x also supported); Kubernetes 1.32+ |
| CloudNativePG | chart 0.30.0 (operator 1.31.0) | `setup-postgres-operator.sh` | Cluster `imageName: ghcr.io/cloudnative-pg/postgresql:19.0-standard-trixie` | CNPG 1.31 supports Postgres 15-19; CNPG operand not run live |
| Apicurio Registry | 3.4.1 | `setup-apicurio.sh` | in-memory storage, so the 3.4 SQL schema upgrade (v115) and the removed 3.3 GitOps properties do not apply; management port 9000 health unchanged (3.4.1 application.properties); 3.4.1 fixes CVE-2026-133354 (operator only); image smoke-tested 2026-12-30 (health :9000 UP); template not run live |
| OpenMetadata | chart 2.1.2 (server and dependencies) | `setup-openmetadata.sh` | not re-rendered against the 2.0.5 values; check the chart's value changes before use |
| OpenSearch (OpenMetadata dependency) | 3.4.0, held back (latest is 3.10.1; the 2.1.2 dependencies chart ships the 3.11.0 chart) | `setup-openmetadata.sh` (`OPENSEARCH_TAG`) | hold carried over from 2.0.5: the chart's 3.5.0 rejected OpenMetadata 2.0.5's `X-Request-Id`; every index write returned HTTP 500. Not re-tested against OpenMetadata 2.1.2: try dropping the hold with a live run |
| Grafana | chart 15.7.1 (Grafana 13.4.1) | `setup-lgtm.sh`, repo `grafana-community` | `sidecar.*.labelValue` must be a string (`--set-string`) |
| Loki | chart 22.8.1 (Loki 3.7.11) | `setup-lgtm.sh`, repo `grafana-community` | `deploymentMode=Monolithic`; the chart schema rejects unknown top-level keys, so `minio.enabled` was removed |
| Tempo | chart 3.2.2 (Tempo 3.1.2) | `setup-lgtm.sh`, repo `grafana-community` | Tempo 3 removed the ingester (live-store, backend-scheduler/worker); the chart renders it |
| Mimir | `grafana/mimir-distributed` 6.2.4 (Mimir 3.2.8) | `setup-lgtm.sh` | lean values: ingest storage off, one replica each, filesystem; Service is `mimir-gateway` (was `mimir-nginx`) |
| OTel Collector | chart 0.185.0, image `otel/opentelemetry-collector-contrib:0.167.0` | `setup-lgtm.sh` | tag pinned to the chart's appVersion; Service name forced to `otel-collector` |
| Redis | 8.12.2-alpine | `setup-redis.sh` | |

Deliberate holds: OpenSearch 3.4.0 (see the row above); Kubernetes v1.37.4
rather than v1.38.0, because it is not live-verified on v1.38.x (the next live
run tries v1.38 first and records the result; context: Istio 1.32 does not list
1.38 and minikube v1.39.0 defaults to 1.37). Survey 2026-12-29 verified only
that every chart and image tag exists and that Loki 22.8.1, Tempo 3.2.2,
Grafana 15.7.1, Mimir 6.2.4 and Collector 0.185.0 render with the skill's
values (`helm template`: same Service names as before). The pins below the
"Verified live 2026-10-17" heading were run live on the October pins, not on
these; re-run `bootstrap.sh` on an empty profile before trusting this table.

Kubernetes 1.37 status per component (2026-10-17, older pins): listed - Istio 1.31
(supported 1.32-1.37), minikube 1.39.0, Strimzi 1.3.0 (1.32+ with no upper
bound); not yet listed - KEDA 2.21 (tested v1.34-v1.36), CloudNativePG 1.30
(supported 1.34-1.36; 1.37 "tested, but not supported"); no stated matrix
(chart `kubeVersion` is a floor only) - Loki, Tempo, Grafana, Mimir, OTel
Collector, Apicurio, OpenMetadata, Redis. A matrix that has not caught up is
not an incompatibility; those rows are promoted and verified live.

**Verified live 2026-10-17** (October pins, superseded by the table above) on profile `lgtm-pin-check` (minikube v1.39.0, Docker
Engine, docker driver, containerd 2.3.4, Kubernetes v1.37.1, 10g RAM / 6 CPUs;
single `bootstrap.sh` run from the substituted templates, 390 s from empty
profile to LGTM installed; Kiali, Redis, Apicurio, OpenMetadata off):

- minikube v1.39.0 starts Kubernetes v1.37.1: node Ready. It prints "1.37.1 is
  newer than the newest supported version: v1.37.0" and "not found in Kubernetes
  version list"; both are warnings only (the start succeeds).
- KEDA 2.21.0 and HTTP add-on 0.16.0: all `keda` pods Running (the operator
  restarts once at start-up, a normal cert-rotation exit with code 0). A cron
  `ScaledObject` scaled a Deployment 1 -> 3 (READY True, ACTIVE True).
- CloudNativePG chart 0.29.1 / operator 1.30.1: `Cluster` with
  `postgresql:18.6-standard-trixie` reached "Cluster in healthy state".
- Strimzi 1.3.0: operator rolled out; `kafka.strimzi.io/v1` Kafka +
  KafkaNodePool (one dual-role node) Ready, Kafka 4.3.1.
- Istio 1.31.2 (istioctl 1.31.2): istiod Available; control plane and data
  plane report 1.31.2.
- Grafana chart 14.0.1 (Grafana 13.2.4): datasource and dashboard sidecars
  loaded the `mimir`, `loki`, `tempo` (and `prometheus`) UIDs; all three
  datasource health checks return OK; four dashboards in folder "LGTM".
- Loki 18.17.0, Tempo 3.2.0, Mimir 6.2.1: Running (Mimir monolithic lean values,
  Tempo single `tempo-0` pod).
- OTel Collector chart 0.176.0 / image 0.162.0: one OTLP/HTTP trace and one
  metric posted to `127.0.0.1:30418` arrived: the trace was fetched from Tempo
  by ID and `pin_smoke_total` queried from Mimir, both through Grafana's
  datasource proxy.
- Not re-verified: OpenMetadata 2.0.5 with the OpenSearch 3.4.0 hold
  (OpenMetadata is optional and heavy and was skipped; the hold's check against
  3.5.0+ is still open), Apicurio, Redis, Kiali.

No holds were added and no chart-key changes were needed.

## Things that bit during the bump

- **`minikube start` without `--keep-context` rewrites kubectl's current-context.**
  `setup-profile.sh` now passes `--keep-context` on both starts; the live run
  caught the missing flag.
- **Kubernetes resource names change with the charts.** Mimir's gateway is
  `mimir-gateway`, not `mimir-nginx`; the Collector chart names its Service
  `<release>-opentelemetry-collector` unless `fullnameOverride=otel-collector`.
  Render with the skill's values and read the Service names before wiring
  datasources and exporters.
- **Grafana datasource UIDs.** Dashboards and the Tempo datasource link to
  `mimir`, `loki`, `tempo` by UID. The datasources in `grafana-datasources.yaml`
  set those UIDs explicitly; Grafana would otherwise generate random ones.
- **Mimir filesystem paths.** Mimir refuses a `*_storage.filesystem.dir` that
  overlaps a component working dir (`/data`). The lean values use sub-directories;
  validate any edit with `docker run grafana/mimir:<ver> -config.file=... -modules`.
- **Strimzi 1.x.** Kafka, KafkaNodePool, KafkaTopic and KafkaUser CRs must use
  `apiVersion: kafka.strimzi.io/v1`. The skill's templates ship no CRs (the
  Kafka and Cluster CRs live in the project's own charts); convert those.
