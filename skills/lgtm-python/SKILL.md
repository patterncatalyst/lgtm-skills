---
name: lgtm-python
description: Scaffold a Python project with full dev toolchain — uv (env/deps manager, Python 3.14, pyenv as the interpreter-version alternative), FastAPI/grpcio/Strawberry/aiokafka/asyncpg service shapes, opentelemetry-distro zero-code auto-instrumentation plus a manual OTel SDK setup, structured file logging for Claude, pytest + ruff + Testcontainers + Newman testing, kcat for Kafka inspection, and UBI 10 Containerfiles. Use whenever starting a new Python project, setting up Python dev prerequisites, wiring up observability for a Python service, or adding test infrastructure. Also triggers for "new Python project", "set up Python", "Python prerequisites", "Python testing setup", or any request combining Python with observability, testing, or service scaffolding. Also supports a local-only LIBRARY MODE (no containers, no services, no OTel) — uv + pytest + pytest-mock + ruff + mypy --strict — for pure-language books, libraries, and CLIs; the Python sibling of lgtm-csharp and lgtm-cpp. Triggers for "pure Python library", "local-only Python", "Python design patterns", "pytest + mypy setup", "no containers".
---

# lgtm-python Skill

A skill that scaffolds a Python project with a complete development toolchain — from
uv-managed prerequisites through OpenTelemetry instrumentation, structured logging for
Claude Code, and a multi-layer test framework.

The output is a project-ready setup: prerequisites verified, observability wired in
from the start, logging configured for AI-assisted diagnosis, and test infrastructure
scaffolded.

## Two modes: service (default) and library (local-only)

This skill scaffolds Python in one of two modes. Pick the mode first; it decides
which dependencies, tests, and templates apply.

- **Service mode (default).** A running service: FastAPI/grpcio/Strawberry/aiokafka/
  asyncpg shapes, OpenTelemetry from day one, Testcontainers + Newman integration
  tests, and a UBI 10 Containerfile. This is the rest of this document.
- **Library mode (local-only).** A pure-language project — a book, a library, a CLI,
  the design-patterns material — with **no containers, no services, no observability**.
  The trimmed toolchain is **uv + pytest + pytest-mock + ruff + mypy `--strict`**. It
  is the Python sibling of `lgtm-csharp` and `lgtm-cpp`. See
  `references/library-mode.md`; it overrides the service-mode defaults below (no
  Containerfile, no OTel, no Testcontainers/Newman layer).

If the project exposes HTTP/gRPC/Kafka, needs tracing, or ships a container, use
service mode. Otherwise use library mode. When unsure, ask which one fits.

## When to use this skill

Use whenever the user is:

- **Starting a new Python project** and needs the full toolchain from scratch.
- **Setting up prerequisites** for an existing Python project (uv, Python 3.14,
  Docker Engine, kcat, Newman).
- **Choosing a service shape** — FastAPI (REST), grpcio (gRPC), Strawberry
  (GraphQL), aiokafka (Kafka), asyncpg (Postgres) — and the dependency set that
  goes with it.
- **Setting up test infrastructure** (pytest unit tests, Testcontainers
  integration tests, Newman/Postman API tests).
- **Adding structured logging** for post-run AI-assisted diagnosis.
- **Wiring up observability** (OpenTelemetry auto- or manual instrumentation,
  Prometheus metrics) from day one.
- **Containerizing a Python app** with UBI 10 multi-stage Containerfiles.

## What the skill does NOT do

- It does not scaffold Kubernetes infrastructure — pair with `lgtm-minikube-stack`
  for that.
- It does not scaffold observability infrastructure (Grafana, Loki, Tempo, Mimir) —
  pair with `lgtm-docker-stack` (or `lgtm-podman-stack` for podman users) or `lgtm-minikube-stack`.
- It does not produce tutorial prose or documentation sites — pair with
  `lgtm-jekyll` or `lgtm-tutorial`.
- It does not install uv, Python, or Docker Engine itself — it produces the commands
  and verifies they succeed. The user runs the installs.

## Workflow

When invoked, do this in order:

1. **Check prerequisites** — verify or guide installation of each tool. Use
   `references/prerequisites.md` for the full checklist and install commands.

2. **Scaffold or update the project** — either create a new Python project with
   `uv init` and the right service-shape dependencies, or update an existing one
   with dependencies, logging, and test deps. Use `references/dependencies.md` to
   pick the dependency set for the service shape(s) in play.

3. **Wire up logging** — add Python file logging with rotation for Claude Code
   post-run diagnosis. Use `references/logging.md` and `snippets/logging-config.py`.

4. **Wire up observability** — add `opentelemetry-distro` for zero-code
   auto-instrumentation, or wire the manual OTel SDK for fine-grained control.
   Use `references/dependencies.md`.

5. **Wire up testing** — add pytest + ruff unit test tooling, Testcontainers
   integration fixtures, and the Newman/Postman API test runner. Use
   `references/testing.md`.

6. **Add Containerfile** — UBI 10 multi-stage build. Use `templates/Containerfile`.

7. **Generate CLAUDE.md** if new project — include project-specific context for
   Claude Code.

## Dependency and platform policy (non-negotiable)

- **Upstream, latest stable, pinned.** Always promote the upstream project's latest stable
  release (never a prerelease), surveyed upstream at the start of work, and pin it exactly. When
  a project publishes LTS and non-LTS lines, take the latest patch of the newest LTS line, never
  the intermediate release; a project with no LTS label gets the newest GA minor. Step
  back only for an actual incompatibility, and record the hold and its reason next to the pin. A
  "newer than supported" warning or a support matrix that has not caught up is not, on its own, a
  reason to step back. Never a floating tag.
- **Maintained open source first.** Before adding any library, image, service or tool, look for a
  maintained open-source option: an open license, recent releases, and no fees or license keys.
  An archived or unmaintained project is not an option; say so and pick a maintained one.
- **No vendor cloud components unless the user decides otherwise.** Do not bring AWS, Google
  Cloud, Microsoft/Azure or other company-specific services, SDKs or managed offerings into
  examples or recommended solutions (for example `aws-sdk-*`, `boto3`, S3 pre-signed URLs, STS,
  Azure or Google Cloud client libraries) unless the user has explicitly decided to. Describe the
  capability generically and implement it with open-source components. The rule is about
  proprietary and managed services, not about who sponsors an open-source project: the stack
  leans on Red Hat-led open source (UBI images, Quarkus, Strimzi, Apicurio, Debezium, Keycloak),
  and that is welcome.
- **Prefer CNCF and vendor-neutral standards.** When options compete, prefer CNCF projects and
  other vendor-neutral, industry-standard open source: OpenTelemetry, Strimzi, CloudNativePG,
  KEDA, Istio, Kyverno, Falco, and OpenMetadata for metadata catalogs.
- **Generic Kubernetes is the target.** minikube (docker driver, containerd) is the primary
  Kubernetes target because it is generic upstream Kubernetes. OpenShift Local (CRC) appears only
  to show the same examples running on an on-premises Kubernetes distribution: application code,
  images, verification and recommended solutions never depend on OpenShift-, CRC- or ACS-specific
  features.

## Key principles (always apply)

- **uv is the single tool manager.** Interpreter installs, virtual environments,
  dependency resolution, and lockfiles all go through uv — the same role SDKMAN
  plays for the JVM skills. Don't mix `pip install`, Poetry, or conda into a
  project that uv already manages. **pyenv** is the accepted alternative for
  managing interpreter versions only, when a project or host constraint rules
  out uv's own Python installs — don't run both for the same project.

- **Python 3.14 for development and the baseline target.** `uv python install
  3.14`, `uv venv --python 3.14`, and `requires-python = ">=3.14"` in
  `pyproject.toml`. The container uses Python 3.14 too:
  `ubi10/python-314-minimal` (UBI 10 publishes only `-minimal` Python images),
  falling back to `ubi9/python-314` if it is unavailable -- never an older
  Python to stay on UBI 10. Pin the exact tag (`skopeo list-tags` +
  `skopeo inspect`) rather than tracking `latest`.

- **Structured file logging is non-negotiable for AI-assisted development.**
  The app writes logs to rotating files that Claude Code can read after a crash
  or test failure. Console logging alone is insufficient — it scrolls away and
  can't be grep'd by an agent post-mortem.

- **Test in layers, not monolithically.** Layer 1 (pytest unit tests + ruff
  lint/format) runs in seconds. Layer 2 (Testcontainers integration tests)
  runs in minutes against real Postgres/Kafka containers. Layer 3
  (Newman/Postman API tests) runs against a live stack. Each layer catches
  different classes of bugs.

- **Observability from day one.** Add `opentelemetry-distro` and
  `opentelemetry-exporter-otlp` at project creation, not retroactively. Add
  the matching instrumentations with
  `uv add $(uv run opentelemetry-bootstrap -a requirements)` (a uv venv has no
  pip, so `-a install` silently installs nothing), then launch under
  `opentelemetry-instrument` for zero-code tracing and metrics. Reach for the
  manual OTel SDK setup only when auto-instrumentation doesn't cover a custom
  span or metric. The cost of adding observability later is much higher than
  including it from the start.

- **UBI 10 multi-stage Containerfiles, never Dockerfiles.** Red Hat Universal
  Base Images, a `uv`-equipped builder stage, and the smallest viable runtime
  stage (`ubi10/python-314-minimal`, or `ubi-micro` for a self-contained artifact). Name the
  file `Containerfile`, not `Dockerfile`. The container runtime is Docker
  Engine; build with `docker build -f Containerfile` and run infrastructure with
  `docker compose` (the compose plugin, not the legacy `docker-compose` binary).

- **Supported stable releases only, always pinned.** Every dependency, base
  image, and CLI is pinned to a supported stable release: the newest
  non-prerelease version, unless an actual incompatibility holds it back
  (record the hold and reason next to the pin). Never floating specifiers
  (`fastapi` with no version bound that resolves to whatever is newest at
  install time), pre-release or dev versions (`rc`, `a`, `b`, `.dev`), `HEAD`
  or branch references, or `latest` image tags. Pin dependency versions in
  `pyproject.toml` and commit the resulting `uv.lock` — the lockfile, not the
  `pyproject.toml` ranges, is what guarantees a reproducible install. Pin the
  UBI image tag in the Containerfile (newest UBI major with Python 3.14, else
  the older major with the same Python; minimal images have no compiler, so a
  builder stage that compiles wheels installs one with `microdnf`).

- **Pin the interpreter and lock dependencies.** `uv python install 3.14`, not
  an unpinned `uv python install`. `uv sync` against a committed `uv.lock`
  reproduces the exact environment; reproducible toolchains prevent "works on
  my machine."

- **CLI tooling over GUIs.** Inspect Kafka with `kcat`, not a GUI consumer —
  this collection prefers CLI tooling throughout; Grafana (from
  `lgtm-docker-stack` / `lgtm-minikube-stack`) is the one GUI exception, for
  dashboards.

- **Open source only, no fees.** Every runtime, framework, library, image,
  operator and tool must be usable without a license fee, license key or paid
  subscription: anyone who clones the project runs it for free. Use the
  latest stable release; an LTS line is not a reason to hold back. When a project's newest
  release moves to a commercial license, pin the newest open-source line instead
  and record why next to the pin (for example MassTransit 8.5.x under
  Apache-2.0 rather than the commercial 9.x). Check the license field on the
  registry (pom, nuspec, PyPI, chart) when bumping. Free-registration items such
  as the Red Hat pull secret for OpenShift Local are acceptable; paid ones are not.

## Reference files

Read these as needed, not preemptively:

- `references/prerequisites.md` — uv, Python 3.14, Docker Engine, Git, kcat, Newman
  install checklist with verification commands.
- `references/dependencies.md` — Recommended dependency sets by service shape
  (FastAPI, grpcio, Strawberry, aiokafka, asyncpg, OTel, AI/LLM).
- `references/logging.md` — Python file logging configuration for Claude Code
  AI-assisted diagnosis.
- `references/testing.md` — pytest unit tests, Testcontainers integration
  tests, Newman/Postman API tests, ruff lint/format.
- `references/library-mode.md` — the local-only **library mode**: uv + pytest +
  pytest-mock + ruff + mypy `--strict`, no containers/services/OTel. Platform policy,
  src-layout project structure, the mypy-strict gate, and pattern-testing seams.

## Snippets

Drop-in reusable patterns:

- `snippets/logging-config.py` — Rotating file handler with structured
  formatting, wired into stdlib `logging`.
- `snippets/pyproject-test-deps.toml` — Test dependency group (pytest,
  pytest-asyncio, ruff, testcontainers).
- `snippets/conftest-example.py` — pytest fixtures, including a Testcontainers
  Postgres/Kafka fixture.
- `snippets/pyproject-library.toml` — **library-mode** pyproject: pytest +
  pytest-mock, ruff, and `mypy --strict` config, src layout, no Testcontainers.

## Templates

- `templates/Containerfile` — UBI 10 multi-stage build (service mode).
- `templates/CLAUDE.md.template` — Project CLAUDE.md template (service mode).
- `templates/newman-run.sh.template` — Newman/Postman test runner script (service mode).
- `templates/CLAUDE.library.md.template` — **library-mode** CLAUDE.md: local-only, no
  containers.
- `templates/check-prereqs.sh.template` — **library-mode** toolchain gate (uv, Python
  3.14, ruff, mypy, pytest, git); exits non-zero on anything missing.

## Multi-step work → `lgtm-relay`

For non-trivial projects (multiple service shapes, Kafka + Postgres + LLM), use
`lgtm-relay`: Opus plans the dependency set and module structure, Sonnet
scaffolds and wires everything, Opus validates against a real `uv run uvicorn`
(or equivalent) run.
