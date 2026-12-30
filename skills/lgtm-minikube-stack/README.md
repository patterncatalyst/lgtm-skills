# lgtm-minikube-stack

A complete Kubernetes platform stack on a single minikube node, with the full
Grafana LGTM observability suite (Loki + Grafana + Tempo + Mimir) plus the
service mesh, autoscaling, messaging, and database operators that turn a vanilla
cluster into a usable substrate for modern Python services.

This is a project-scaffolding template: drop the files into a new project, set
the feature flags you need, and `./scripts/bootstrap.sh` brings up the whole
stack from a fresh profile in about 25 minutes.

## What you get

| Component                     | Role                                                                 | Default | Flag                  |
|-------------------------------|----------------------------------------------------------------------|---------|-----------------------|
| **minikube profile**          | The cluster itself (single node, docker driver, containerd runtime)  | always  | —                     |
| **Istio**                     | Service mesh: mTLS, traffic management, telemetry from sidecars      | on      | `ENABLE_ISTIO`        |
| **KEDA + HTTP add-on**        | Event-driven autoscaling: Kafka lag, HTTP volume, scale-to-zero      | on      | `ENABLE_KEDA`         |
| **Strimzi**                   | Kafka operator + a single-node Kafka cluster (KRaft, no ZooKeeper)   | on      | `ENABLE_KAFKA`        |
| **CloudNativePG**             | Postgres operator + a single-node Postgres cluster                   | on      | `ENABLE_POSTGRES`     |
| **Loki**                      | Log aggregation (single-binary mode, filesystem storage)             | on      | `ENABLE_LGTM`         |
| **Grafana**                   | Visualization, with datasources and dashboards pre-provisioned       | on      | `ENABLE_LGTM`         |
| **Tempo**                     | Distributed-tracing backend (monolithic mode)                        | on      | `ENABLE_LGTM`         |
| **Mimir**                     | Prometheus-compatible metrics backend (monolithic mode)              | on      | `ENABLE_LGTM`         |
| **OpenTelemetry Collector**   | Single OTLP receiver, routes signals to Loki/Tempo/Mimir             | on      | `ENABLE_LGTM`         |
| **Kiali**                     | Mesh-topology UI, wired to the existing observability stack          | on*     | `ENABLE_KIALI`        |
| **Apicurio Registry**         | Schema registry (OpenAPI, Protobuf, AsyncAPI, GraphQL SDL)           | off     | `ENABLE_APICURIO`     |
| **OpenMetadata**              | Data catalog + lineage graph (heavy; data-mesh-shaped only)          | off     | `ENABLE_OPENMETADATA` |

Kafka topics, messages, and consumer groups are inspected with the `kcat` CLI
(`kcat -b <broker>:9092 -L`) rather than a browser UI — Grafana is the only GUI
in this stack.

\* Kiali turns on automatically when Istio is enabled; turn it off explicitly
with `ENABLE_KIALI=false` if you don't want the topology UI.

## Bootstrap in one command

```bash
# Defaults (most projects)
./scripts/bootstrap.sh

# A thin substrate (no Kafka, no Postgres)
ENABLE_KAFKA=false ENABLE_POSTGRES=false ./scripts/bootstrap.sh

# Full data-mesh-shaped stack
ENABLE_APICURIO=true ENABLE_OPENMETADATA=true ./scripts/bootstrap.sh

# Replace an existing profile (wipes the cluster)
./scripts/setup-profile.sh --replace
./scripts/bootstrap.sh
```

The bootstrap is ten tiers, each gated on health before the next starts. It's
idempotent: re-running picks up wherever it left off, so an interrupted run can
be resumed by re-invoking the same command.

## Verified configuration

- **Host:** Fedora 44 with Docker Engine (docker-ce, context `default`); minikube v1.39.0 with `--driver=docker --container-runtime=containerd`, Kubernetes v1.37.4 (last live run: v1.37.1)
- **Memory:** 64 GB RAM (the cluster uses 24 GB; rest is host headroom)
- **Disk:** 1 TB total, ≥30 GB free for the image cache and PVs
- **Kernel:** `fs.inotify.max_user_instances ≥ 256` (preflight checks this)
- **Tooling:** Docker Engine, minikube, kubectl, helm, istioctl

RHEL uses the same commands with Docker's RHEL repo. `setup-profile.sh` names
exactly what's missing and prints the fix command. No `minikube config set`:
every flag is passed on `minikube start`, and every call names its profile
(`-p`) and context (`--context`).

## What's in the box

```
project/
├── scripts/
│   ├── bootstrap.sh                  ← orchestrator, ten tiers, opt-in flags
│   ├── setup-profile.sh              ← preflight + minikube start
│   ├── setup-istio.sh
│   ├── setup-keda.sh                 ← KEDA 2.21.2 + HTTP add-on 0.16.0
│   ├── setup-kafka-operator.sh       ← Strimzi
│   ├── setup-postgres-operator.sh    ← CloudNativePG
│   ├── setup-lgtm.sh                 ← Loki + Grafana + Tempo + Mimir + Collector
│   ├── setup-kiali.sh
│   ├── setup-apicurio.sh             ← opt-in
│   ├── setup-openmetadata.sh         ← opt-in
│   ├── build-image.sh                ← docker build + minikube image load (no registry)
│   ├── cluster-status.sh             ← one-shot health summary
│   └── teardown.sh                   ← delete the profile, free resources
├── observability/
│   ├── otel-collector-config.yaml    ← canonical 3-signal pipeline
│   ├── grafana-datasources.yaml      ← Loki, Tempo, Mimir provisioned at install
│   └── grafana-dashboards/           ← one sample dashboard per datasource
└── docs/
    ├── preflight-and-prerequisites.md
    ├── known-issues.md
    ├── ports-and-endpoints.md
    ├── lgtm-on-minikube-sizing.md
    └── runtime-portability.md
```

## What the LGTM components do

- **Loki** — Log aggregation. Apps emit logs to the OTel Collector via OTLP; the
  Collector forwards to Loki. Query in Grafana with LogQL.
- **Grafana** — Visualization. Datasources for Loki / Tempo / Mimir are
  pre-provisioned. Four sample dashboards ship to give you something to look at
  on day one; build project-specific dashboards on top.
- **Tempo** — Distributed tracing. Apps emit spans to the Collector via OTLP;
  the Collector forwards to Tempo. Query traces by ID or by service name.
- **Mimir** — Prometheus-compatible metrics backend. Apps emit metrics to the
  Collector (or to Mimir directly via remote-write); query with PromQL. Mimir
  replaces a standalone Prometheus deployment — anything that wrote PromQL
  against a Prometheus still works.
- **OpenTelemetry Collector** — The single emission target for application
  services. One pod (`deployment` mode, single replica) on a single-node
  minikube. Receives OTLP-HTTP at `:4318` and OTLP-gRPC at `:4317`; routes the
  three signals to their respective backends.

## Known issues and important notes

- **KEDA HTTP add-on is pinned to 0.16.0.** v0.14.0 had an upstream Go panic in
  the interceptor's POST forwarding path
  ([kedacore/http-add-on#1668](https://github.com/kedacore/http-add-on/issues/1668));
  the fix (PR [#1669](https://github.com/kedacore/http-add-on/pull/1669)) shipped
  in v0.15.0 (there is no 0.14.1 binary). Since 0.14 the interceptor's default
  timeouts changed (readiness timeout disabled instead of 20s) and timeouts
  return 504 instead of 502, so `setup-keda.sh` sets
  `interceptor.readinessTimeout=180s` (this replaces
  `interceptor.replicas.waitTimeout`). `HTTPScaledObject` still works; upstream
  deprecates it in favor of `InterceptorRoute`.
- **Versions are the newest stable, checked upstream** (Kubernetes v1.37.4,
  Istio 1.32.2, Strimzi 1.4.0, ...). See `references/versions.md` for the pin
  table and how to re-check.
- **Istio 1.29+ (pinned 1.32.2) uses native sidecars.** `istio-proxy` injects as an
  `initContainer` with `restartPolicy: Always`, not a regular container. A
  meshed pod still reports `2/2`. Membership checks must look at
  `.spec.initContainers`.
- **Mesh selectively, not namespace-wide.** When Istio is on, the bootstrap does
  not enable automatic injection on the application namespace. Inject per
  Deployment to keep Job pods (which hang at `1/2` when meshed) and
  operator-managed databases (TLS conflicts) out of the mesh by default.
- **Idle-node decay.** Long-lived minikube nodes can lose kube-proxy's `/dev`
  mounts and stop routing Service traffic, while every pod still reports Ready.
  Cycle the node if you see Service-to-pod timeouts that pod-to-pod traffic
  doesn't show.
- **Project images: build + load, no registry.** `./scripts/build-image.sh`
  runs `docker build` and `minikube -p <profile> image load`; Deployments use
  the bare image name with `imagePullPolicy: Never`, and the script restarts
  the Deployment after each reload. A recreated profile loses loaded images
  (`ErrImageNeverPull`); load them again.
- **Node PID limit.** The node is one container; `setup-profile.sh` reports its
  `PidsLimit` (Docker's default is unlimited) and fails only if a daemon-level
  default caps it.

See `docs/known-issues.md` for the full set.

## Where this came from

This stack is the substrate used by the data-mesh reference architecture at
[`patterncatalyst/datamesh-reference-arch-python`](https://github.com/patterncatalyst/datamesh-reference-arch-python).
It was factored out into a project-template skill because the same shape works
for any Kubernetes-on-minikube project — the data-mesh use case is one of
several it serves.

The decision log entries that produced these scripts (and the lessons learned
that informed them) are in that repo's
[`_plans/archive/capstone-decisions.md`](https://github.com/patterncatalyst/datamesh-reference-arch-python/blob/main/_plans/archive/capstone-decisions.md),
CAP-001 through CAP-047.
