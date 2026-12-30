---
name: lgtm-spring-boot
description: Scaffold a Spring Boot project with full dev toolchain — SDKMAN (JDK 25 Temurin, Maven 3.10, Spring Boot CLI), OpenTelemetry + Micrometer observability, structured file logging for Claude, Testcontainers + JUnit + Newman testing, kcat for Kafka, and UBI 10 Containerfiles. Use whenever starting a new Spring Boot project, setting up Spring Boot dev prerequisites, or wiring up test infrastructure. Also triggers for "new Spring Boot project", "set up Spring Boot", "Spring Boot prerequisites", "Spring Boot testing setup", or any request combining Spring Boot with observability, testing, or Testcontainers tooling.
---

# lgtm-spring-boot Skill

A skill that scaffolds a Spring Boot project with a complete development toolchain —
from SDKMAN-managed prerequisites through observability wiring, structured logging
for Claude Code, and a multi-layer test framework.

The output is a project-ready setup: prerequisites verified, observability wired
from day one, logging wired for AI-assisted diagnosis, and test infrastructure
scaffolded.

## When to use this skill

Use whenever the user is:

- **Starting a new Spring Boot project** and needs the full toolchain from scratch.
- **Setting up prerequisites** for an existing Spring Boot project (SDKMAN, JDK 25,
  Maven 3.10, Spring Boot CLI).
- **Setting up test infrastructure** (Testcontainers integration tests, Newman/Postman
  API tests, Micrometer assertions).
- **Adding structured logging** for post-run AI-assisted diagnosis.
- **Containerizing a Spring Boot app** with UBI 10 multi-stage Containerfiles.

## What the skill does NOT do

- It does not scaffold Kubernetes infrastructure — pair with `lgtm-minikube-stack`
  for that.
- It does not scaffold observability infrastructure (Grafana, Loki, Tempo, Mimir) —
  pair with `lgtm-docker-stack` (or `lgtm-podman-stack` for podman users) or `lgtm-minikube-stack`.
- It does not produce tutorial prose or documentation sites — pair with
  `lgtm-jekyll` or `lgtm-tutorial`.
- It does not install SDKMAN, JDK, or Maven itself — it produces the commands
  and verifies they succeed. The user runs the installs.

## Workflow

When invoked, do this in order:

1. **Check prerequisites** — verify or guide installation of each tool. Use
   `references/prerequisites.md` for the full checklist and install commands.

2. **Scaffold or update the project** — either create a new Spring Boot project
   with the Spring Boot CLI (Spring Initializr) or update an existing one with
   starters, logging, and test deps.

3. **Wire up logging** — add Spring Boot (logback) file logging with rotation for
   Claude Code post-run diagnosis. Use `references/logging.md`.

4. **Wire up testing** — add Testcontainers integration test deps, Newman/Postman
   API test runner, and Micrometer assertion patterns. Use `references/testing.md`.

5. **Add Containerfile** — UBI 10 multi-stage build. Use `templates/Containerfile`.

6. **Generate CLAUDE.md** if new project — include project-specific context for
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

- **Newest UBI, newest runtime, exact tags.** Containerfiles use the newest UBI major that publishes JDK 25 (`ubi10/openjdk-25[-runtime]`, pinned to an exact tag such as `1.24-47`), falling back to `ubi9/openjdk-25` -- never an older JDK to stay on UBI 10. Find tags with `skopeo list-tags docker://registry.access.redhat.com/<repo>` and confirm with `skopeo inspect`. Use the smallest viable runtime variant for the final stage (`ubi10/openjdk-25-runtime` over the full JDK; `ubi-micro` for a native/copied binary), keeping build tooling in the builder stage.

- **SDKMAN is the single tool manager.** JDK 25 and Maven 3.10 install through
  SDKMAN, as does the Spring Boot CLI. Don't mix package managers for these
  tools.

- **JDK 25 Temurin for development and compile target.** Containerfiles use
  `ubi10/openjdk-25-runtime`. Set `<java.version>25</java.version>` (or
  `maven.compiler.release=25`) in the POM. Default GC is G1GC; Shenandoah is
  available with `-XX:+UseShenandoahGC` if lower-latency pauses are needed.

- **Spring Boot pin: newest GA minor, latest patch.** Spring Boot has no LTS label. Pin Spring Boot 4.2.1 (Spring Framework 7.1.1, Spring Kafka 4.2.1, Kafka clients 4.4.0, Spring gRPC 1.1.2, Jackson 3.1.9, Hibernate 7.4.18), checked 2026-12-29. `RestTemplate` and `TestRestTemplate` are deprecated in 4.2: use `RestClient` in application code and `RestTestClient` in tests.

- **Spring Boot 4.2.x is a major jump from 3.x — mind the breaking changes.**
  Spring Boot 4 requires Jakarta EE 11 (`jakarta.*` namespace, Servlet 6.1) and
  Jackson 3 (new `tools.jackson` package namespace, not `com.fasterxml.jackson`),
  and runs on Spring Framework 7. The baseline JDK is 17+, but this skill
  compiles to JDK 25. Do not assume Spring Boot 3.x idioms or `com.fasterxml`
  Jackson imports carry over — check the migration guide before porting an
  existing 3.x codebase.

- **Structured file logging is non-negotiable for AI-assisted development.**
  Spring Boot (via logback) writes logs to rotating files that Claude Code can
  read after a crash or test failure. Console logging alone is insufficient —
  it scrolls away and can't be grep'd by an agent post-mortem.

- **Test in layers, not monolithically.** Layer 1 (JUnit 5 + Spring Boot Test
  slices) runs in seconds. Layer 2 (Testcontainers integration tests) runs in
  minutes. Layer 3 (Newman/Postman API tests) runs against a live stack. Each
  layer catches different classes of bugs.

- **Micrometer + OpenTelemetry from day one — use the Java agent, not the
  starter, on Boot 4.x.** The OpenTelemetry Spring Boot *starter* is built
  against Spring Boot 3.x autoconfiguration and Jackson 2
  (`com.fasterxml.jackson`); it does **not** work on Spring Boot 4.x (Jackson 3
  `tools.jackson`, Jakarta EE 11, Spring Framework 7). Instrument with the
  **OpenTelemetry Java agent** (`-javaagent`): version-agnostic, auto-instruments
  HTTP, gRPC, JDBC, and Kafka, bridges Micrometer to OTLP, injects
  `trace_id`/`span_id` into the logback MDC, and propagates context + baggage.
  Add Micrometer for application metrics. Attach the Grafana Pyroscope Java agent
  for the profiles signal. Wire all of this at project creation. See
  `references/observability.md` (verified against Spring Boot 4.2.1 + Java 25).

- **UBI 10 multi-stage Containerfiles, never Dockerfiles.** Red Hat Universal
  Base Images, `openjdk-25` builder stage, `openjdk-25-runtime` final stage.
  Name the file `Containerfile`, not `Dockerfile`. The container
  runtime is Docker Engine; build with `docker build -f Containerfile` and run
  infrastructure with `docker compose` (the compose plugin, not the legacy
  `docker-compose` binary).

- **Supported stable releases only, always pinned.** Every dependency, BOM,
  plugin, container image, and CLI is pinned to a supported stable release:
  the latest non-prerelease version, unless an actual incompatibility holds it
  back (record the hold and reason next to the pin). Never `HEAD`,
  `main`, or other branch references, `SNAPSHOT`, alpha, beta, milestone, or
  RC builds, floating `RELEASE`/`LATEST` versions, or `latest` image tags.
  Maven Central's `<latest>`/`<release>` metadata can point at a prerelease
  (e.g. `4.2.0-RC1`), so check the version list. Spring Boot's parent POM
  pins most transitive versions; where a dependency sits outside the parent
  BOM (e.g. Testcontainers modules not covered by `spring-boot-dependencies`),
  pin it explicitly via the relevant BOM import.

- **Pin versions in SDKMAN installs.** `sdk install java 25-tem` not
  `sdk install java`. Reproducible toolchains prevent "works on my machine."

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

- `references/prerequisites.md` — SDKMAN, JDK 25, Maven 3.10, Spring Boot CLI,
  Docker Engine, kcat, Newman install checklist with verification commands.
- `references/logging.md` — Spring Boot (logback) file logging configuration
  for Claude Code AI-assisted diagnosis.
- `references/testing.md` — Testcontainers integration tests, Newman/Postman
  API tests, Micrometer assertions, Maven profiles.
- `references/dependencies.md` — Recommended Spring Boot starter sets by
  project type.
- `references/observability.md` — OTel + Micrometer on Boot 4.x: why to use the
  OTel Java agent (not the starter), the five signals wiring, Pyroscope, and the
  Boot-4 runtime gotchas (Kafka autoconfig, keep-alive, UBI perms, Jackson 3).
- `references/mcp-servers.md` — why there is no dev-assistant MCP for Spring Boot
  (unlike Quarkus/Camel); scaffold with the CLI; the optional, vet-before-use
  Spring Initializr MCP; and Spring AI's server starters (for exposing a Spring
  app AS an MCP server, a different use).

## Snippets

Drop-in reusable patterns:

- `snippets/application-logging.properties` — Spring Boot (logback) file
  logging with rotation.
- `snippets/application-test.properties` — Test profile with mock services.
- `snippets/pom-test-deps.xml` — Test dependency block (spring-boot-starter-test,
  Testcontainers).

## Templates

- `templates/Containerfile` — UBI 10 multi-stage build.
- `templates/CLAUDE.md.template` — Project CLAUDE.md template.
- `templates/newman-run.sh.template` — Newman/Postman test runner script.

## Multi-step work → `lgtm-relay`

For non-trivial projects (multi-module, Kafka + Postgres + LLM), use `lgtm-relay`:
Opus plans the starter set and module structure, Sonnet scaffolds and wires
everything, Opus validates against a real `mvn spring-boot:run` run.
