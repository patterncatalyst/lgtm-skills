---
name: lgtm-camel
description: Scaffold an Apache Camel project with full dev toolchain — SDKMAN (JDK 25, Maven 3.10, JBang, Quarkus CLI), Camel CLI, Camel TUI, Camel MCP server, Citrus testing, Java DSL by default, with Camel on Quarkus as the default runtime and standalone Camel Main as an option. Use whenever starting a new Camel project, adding Camel routes, setting up Camel MCP tooling, configuring Camel testing with Citrus, or prototyping routes with the Camel CLI before exporting to a Maven project. Also triggers for "new Camel project", "set up Camel", "Camel prerequisites", "add Camel MCP", "Camel testing", "Camel on Quarkus", "Camel route", or any request combining Camel with integration patterns, Kafka, or event-driven architecture.
---

# lgtm-camel Skill

A skill that scaffolds an Apache Camel project with the full development toolchain —
from CLI-based prototyping through MCP-assisted development, structured testing, and
production export. Defaults to Camel on Quarkus with Java DSL.

## When to use this skill

Use whenever the user is:

- **Starting a new Camel project** — prototyping with the CLI or scaffolding a full
  Maven project.
- **Adding Camel routes to an existing Quarkus project** — extensions, route patterns,
  testing.
- **Setting up the Camel MCP server** for Claude Code or other AI agents.
- **Configuring Camel testing** with Citrus, MockEndpoint, or AdviceWith.
- **Prototyping routes** with `camel run` before exporting to a Maven project.
- **Monitoring routes** with the Camel TUI dashboard.

## What the skill does NOT do

- It does not scaffold Kubernetes infrastructure — pair with `lgtm-minikube-stack`.
- It does not scaffold observability infrastructure — pair with `lgtm-docker-stack` (or `lgtm-podman-stack` for podman users).
- It does not set up Quarkus-specific tooling like the Quarkus Agent MCP server
  or structured file logging — use `lgtm-quarkus` for those if needed. This skill
  includes Quarkus CLI installation for Camel on Quarkus projects.
- It does not install prerequisites itself — it produces commands and verifies them.

## Decision tree

Before writing anything, determine the runtime:

| Question | Default | Effect |
|---|---|---|
| Camel on Quarkus or standalone? | **Quarkus** | `camel-quarkus-*` extensions, CDI, dev mode, health/metrics | 
| Java DSL, YAML DSL, or XML? | **Java DSL** | `RouteBuilder` classes, `configure()` method |
| Prototype first with CLI? | Yes for exploration | `camel run` → `camel export --runtime=quarkus` |

## Workflow

When invoked, do this in order:

1. **Check prerequisites** — verify SDKMAN, JDK 25, Maven 3.10, JBang, Quarkus CLI,
   Camel CLI. Use `references/prerequisites.md`.

2. **Configure Camel MCP server** — set up for Claude Code. Use
   `references/camel-mcp.md`. This gives Claude access to the Camel catalog,
   route validation, test scaffolding, and runtime inspection.

3. **Scaffold or update the project** — either:
   - **Prototype path:** `camel init` + `camel run --dev` → iterate → `camel export`
   - **Direct path:** `quarkus create app` + `quarkus ext add camel-quarkus-*`
   
   Default to Java DSL. Use `references/java-dsl.md` for route patterns.

4. **Wire up testing** — Camel test support with MockEndpoint, AdviceWith, and
   Citrus integration tests. Use `references/testing.md`.

5. **Introduce the TUI** — show how to use `camel tui` for monitoring and
   debugging during development. Use `references/camel-tui.md`.

6. **Add Containerfile** if needed — use UBI 10 from `lgtm-quarkus` templates.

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

- **Java DSL is the default.** Unless the user explicitly asks for YAML or XML DSL,
  write routes as Java `RouteBuilder` classes. Java DSL is type-safe, refactorable,
  and IDE-friendly. YAML DSL is for Kamelets and simple integrations; XML DSL is
  legacy.

- **Camel on Quarkus is the default runtime.** Unless the user explicitly asks for
  standalone, use `camel-quarkus-*` extensions. Quarkus gives you CDI, dev mode
  with live reload, native compilation, and the full Quarkus ecosystem (health,
  metrics, OTel). Standalone Camel Main is for lightweight integrations that don't
  need Quarkus. Container images use `ubi10/openjdk-25-runtime` (OpenJDK 25.0.5
  LTS, Red Hat build) — default GC is G1GC, Shenandoah available with
  `-XX:+UseShenandoahGC`.

- **Supported stable releases only, always pinned.** Camel, Camel Quarkus,
  Kamelets, the Camel CLI, and every route dependency are pinned to a supported
  stable release: the latest Quarkus platform, and the latest Camel release that
  Camel Quarkus supports on it (e.g. Camel 4.22.x for `quarkus-camel-bom`
  3.40.2.1). When a newer patch on the same LTS line is out before Camel
  Quarkus carries it (4.22.3 while the platform carries 4.22.2), import
  `org.apache.camel:camel-bom:<patch>` first in `dependencyManagement`, check
  `mvn dependency:tree` shows only that patch, and keep it only if every test
  passes. A Camel line the BOM does not yet carry is an actual incompatibility
  only if it fails to build or run; record the hold next to the pin. Never `HEAD`,
  branch references, `SNAPSHOT`, milestone, or RC builds, or floating
  `RELEASE`/`LATEST` versions. Do not use the `camel@apache/camel` JBang
  alias: it runs `CamelJBang.java` from GitHub `blob/HEAD`, adds the Apache
  snapshot repository to the resolver, and makes JBang prompt the user to
  trust the source. Install the CLI from its pinned Maven Central artifact
  (`org.apache.camel:camel-launcher:<version>`) and pin `//DEPS` in single-file
  JBang routes explicitly.

- **Prototype with the CLI, ship with Maven.** The Camel CLI (`camel run`) is
  excellent for rapid prototyping — no POM, no project skeleton, auto-resolves
  dependencies. When the route is working, `camel export --runtime=quarkus`
  generates a full Maven project. Your prototype code becomes your production code.

- **Use the Camel MCP for validation, not guessing.** Inspect the tools exposed by
  the connected server, then use the applicable catalog and validation tools to
  verify endpoint URIs, component options, dependencies, and supported route
  formats. Tool names and input schemas can change between Camel versions.

- **Test routes with MockEndpoint and AdviceWith.** `AdviceWith` intercepts endpoints
  at test time — replace real Kafka/HTTP endpoints with mocks without changing
  production code. This is Camel's killer testing feature.

- **One route per RouteBuilder class.** Each route gets its own `RouteBuilder` with
  a descriptive route ID. Don't pack multiple routes into one class — it makes
  testing and lifecycle management harder.

- **Use MCP test scaffolding only when compatible.** Check that the discovered tool
  supports the route's DSL and target runtime. Otherwise use
  `references/testing.md`; do not assume a generated test targets Camel Quarkus.

- **Camel TUI for development monitoring.** The TUI provides a terminal dashboard
  with route topology, message tracing, and performance metrics. Use it during
  development instead of tailing logs. Works over SSH and in containers.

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

- `references/prerequisites.md` — JBang, Camel CLI installation and verification.
- `references/camel-mcp.md` — Camel MCP server setup and a schema-aware usage
  workflow.
- `references/java-dsl.md` — Java DSL route patterns, EIP examples, common
  component configurations.
- `references/testing.md` — MockEndpoint, AdviceWith, Citrus integration, test
  scaffolding with MCP.
- `references/camel-tui.md` — TUI installation, usage, and monitoring features.
- `references/standalone.md` — Standalone Camel Main (non-Quarkus) configuration.

## Snippets

- `snippets/RouteBuilder.java` — Minimal Java DSL route template.
- `snippets/RouteTest.java` — MockEndpoint + AdviceWith test template.
- `snippets/application.properties` — Camel and Quarkus application properties.

## Templates

- `templates/export-to-quarkus.sh` — CLI prototype → Quarkus Maven project.

## Multi-step work → `lgtm-relay`

For complex integration projects (multi-route, saga orchestration, event-driven
architectures), use `lgtm-relay`: Opus designs the route topology and EIP patterns,
Sonnet implements the routes and tests, Opus validates against a real `camel run`
or `quarkus dev`.
