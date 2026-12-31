---
name: lgtm-quarkus
description: Scaffold a Quarkus project with full dev toolchain — SDKMAN (JDK 25, Maven 3.10, JBang, Quarkus CLI), Quarkus Agent MCP server, Micrometer observability, structured file logging for Claude, Citrus + Newman testing, and UBI 10 Containerfiles. Use whenever starting a new Quarkus project, setting up Quarkus dev prerequisites, adding MCP tooling to an existing Quarkus app, or wiring up test infrastructure. Also triggers for "new Quarkus project", "set up Quarkus", "Quarkus prerequisites", "add Quarkus MCP", "Quarkus testing setup", or any request combining Quarkus with observability, testing, or AI agent tooling.
---

# lgtm-quarkus Skill

A skill that scaffolds a Quarkus project with a complete development toolchain — from
SDKMAN-managed prerequisites through MCP server integration, structured logging for
Claude Code, and a multi-layer test framework.

The output is a project-ready setup: prerequisites verified, MCP servers configured,
logging wired for AI-assisted diagnosis, and test infrastructure scaffolded.

## When to use this skill

Use whenever the user is:

- **Starting a new Quarkus project** and needs the full toolchain from scratch.
- **Setting up prerequisites** for an existing Quarkus project (SDKMAN, JDK 25,
  Maven 3.10, JBang, Quarkus CLI).
- **Adding MCP server integration** to a Quarkus project for Claude Code or other
  AI agents.
- **Setting up test infrastructure** (Citrus integration tests, Newman/Postman
  API tests, Micrometer assertions).
- **Adding structured logging** for post-run AI-assisted diagnosis.
- **Containerizing a Quarkus app** with UBI 10 multi-stage Containerfiles.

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

2. **Configure MCP servers** — set up the Quarkus Agent MCP server and optionally
   the Camel MCP server. Use `references/mcp-servers.md` for configuration.

3. **Scaffold or update the project** — either create a new Quarkus project with
   the Quarkus CLI or update an existing one with extensions, logging, and test deps.

4. **Wire up logging** — add Quarkus file logging with rotation for Claude Code
   post-run diagnosis. Use `references/logging.md`.

5. **Wire up testing** — add Citrus integration test deps, Newman/Postman API test
   runner, and Micrometer assertion patterns. Use `references/testing.md`.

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

- **Newest UBI, newest runtime, exact tags.** Containerfiles use the newest UBI major that publishes JDK 25 (`ubi10/openjdk-25[-runtime]`, pinned to an exact tag such as `1.24-47`), falling back to `ubi9/openjdk-25` -- never an older JDK to stay on UBI 10. Find tags with `skopeo list-tags docker://registry.access.redhat.com/<repo>` and confirm with `skopeo inspect`. Use the smallest viable runtime variant for the final stage (`ubi10/openjdk-25-runtime` over the full JDK; `ubi-micro` for a native/copied binary), keeping build tooling in the builder stage.

- **Quarkus pin: newest LTS line, latest patch.** Quarkus 3.40.2.1 (Quarkus CLI 3.40.2.1), checked 2026-12-29. 3.40 is LTS to 2027-09-30. Quarkus 4.0.x is not an LTS line (EOL 2027-01-01); stay on 3.40 until the first 4.x LTS (4.3 is proposed for March 2027). Hold recorded: 4.x skipped because it is not LTS.

- **SDKMAN is the single tool manager.** JDK 25, Maven 3.10, JBang, and Quarkus CLI
  all install through SDKMAN. Don't mix package managers for these tools.

- **JDK 25 Temurin for development and compile target.** Containerfiles use
  `ubi10/openjdk-25-runtime` (OpenJDK 25.0.5 LTS, Red Hat build). Set
  `maven.compiler.release=25` in the POM. Default GC is G1GC; Shenandoah is
  available with `-XX:+UseShenandoahGC` if lower-latency pauses are needed.

- **Quarkus Agent MCP for AI-assisted development.** The Quarkus Agent MCP handles
  project lifecycle (create, start, stop, logs, dev UI proxy, doc search) and
  provides extension-specific coding skills. Runs via JBang — no build step needed.
  See `references/mcp-servers.md`.

- **Structured file logging is non-negotiable for AI-assisted development.**
  Quarkus writes logs to rotating files that Claude Code can read after a crash
  or test failure. Console logging alone is insufficient — it scrolls away and
  can't be grep'd by an agent post-mortem.

- **Test in layers, not monolithically.** Layer 1 (route unit tests with
  MockEndpoint) runs in seconds. Layer 2 (Citrus integration with Testcontainers)
  runs in minutes. Layer 3 (Newman/Postman API tests) runs against a live stack.
  Each layer catches different classes of bugs.

- **Micrometer + OTel from day one.** Add the Micrometer and OpenTelemetry
  extensions at project creation, not retroactively. The cost of adding them
  later is much higher than including them from the start.

- **UBI 10 multi-stage Containerfiles, never Dockerfiles.** Red Hat Universal
  Base Images, `openjdk-25` builder stage, `openjdk-25-runtime` final stage.
  Name the file `Containerfile`, not `Dockerfile`. The container
  runtime is Docker Engine; build with `docker build -f Containerfile` and run
  infrastructure with `docker compose` (the compose plugin, not the legacy
  `docker-compose` binary).

- **Supported stable releases only, always pinned.** Every dependency, BOM,
  plugin, container image, CLI, and MCP server is pinned to a supported stable
  release: the latest non-prerelease version, unless an actual incompatibility holds it
  back (record the hold and reason next to the pin). Never
  `HEAD`, `main`, or other branch references, `SNAPSHOT`, alpha, beta,
  milestone, or RC builds, floating `RELEASE`/`LATEST` versions, or `latest`
  image tags. Maven Central's `<latest>`/`<release>` metadata can point at a
  prerelease (e.g. `2.1.0-alpha1`), so check the version list. Prefer
  pinned Maven coordinates over JBang catalog aliases (`name@org`): an alias
  resolves through a GitHub-hosted catalog at `HEAD`, can float its version,
  and makes JBang prompt the user to trust the source. Inside Maven modules
  the platform BOM pins versions; JBang scripts sit outside the BOM, so pin
  their `//DEPS` explicitly, matching the BOM's line where one applies.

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

- `references/prerequisites.md` — SDKMAN, JDK 25, Maven 3.10, JBang, Quarkus CLI,
  Docker Engine install checklist with verification commands.
- `references/mcp-servers.md` — Quarkus Agent MCP and Camel MCP server setup,
  tools inventory, and Claude Code configuration.
- `references/logging.md` — Quarkus file logging configuration for Claude Code
  AI-assisted diagnosis.
- `references/testing.md` — Citrus integration tests, Newman/Postman API tests,
  Micrometer assertions, Maven profiles.
- `references/extensions.md` — Recommended Quarkus extension sets by project type.

## Snippets

Drop-in reusable patterns:

- `snippets/application-logging.properties` — Quarkus file logging with rotation.
- `snippets/application-test.properties` — Test profile with mock services.
- `snippets/pom-test-deps.xml` — Test dependency block (quarkus-junit, REST Assured, Citrus).

## Templates

- `templates/Containerfile` — UBI 10 multi-stage build.
- `templates/CLAUDE.md.template` — Project CLAUDE.md template.
- `templates/newman-run.sh.template` — Newman/Postman test runner script.

## Multi-step work → `lgtm-relay`

For non-trivial projects (multi-module, Kafka + Postgres + LLM), use `lgtm-relay`:
Opus plans the extension set and module structure, Sonnet scaffolds and wires
everything, Opus validates against a real `quarkus dev` run.
