# Base Images

Application service containers use **Red Hat Universal Base Image (UBI)** as their
base. Infrastructure services (Postgres, Kafka, Apicurio, Grafana/LGTM, Ollama, etc.)
keep their upstream pre-packaged images.

**Default to the newest UBI (currently 10).** Use `ubi10/` variants first; fall back
to `ubi9/` only when the UBI 10 equivalent is not published for the same runtime
version (currently only .NET is UBI 9 only). See "Selecting a base image" below.

## Why UBI

- Free to redistribute, no subscription required for base/minimal variants
- RHEL-quality packages, security updates, FIPS-validated crypto
- Consistent with production Red Hat / OpenShift environments
- Available from `registry.access.redhat.com` (no auth) or `registry.redhat.io` (auth)
- Works identically under `docker build` / `docker buildx` as under any other OCI-compliant builder — UBI images are just OCI images, no Docker-specific quirks

## Selecting a base image

Always check for the newest UBI first. Selection order for any language image:

1. **Newest UBI major with the newest runtime.** `ubi10` over `ubi9`, and the
   newest runtime version the registry offers (Python 3.14, JDK 25).
2. **Older UBI major with that same newest runtime** (e.g. `ubi9/python-314`)
   when step 1 does not exist.
3. **Smallest viable runtime variant.** Once the runtime major is fixed, pick the
   smallest image that still runs the artifact: `ubi-micro` for a static or
   self-contained binary (Go, C++), `-minimal` or a language `*-runtime` image for
   an interpreter or JRE, and the full `ubi` only when you genuinely need
   `dnf`/bash in the running container. Every Containerfile is **multi-stage** —
   compilers, build tools, and dev dependencies stay in an earlier builder stage so
   the heavy image never ships.

Never drop the runtime version to stay on a newer UBI, and never stay on an old
runtime because it is available on the newer UBI. Image names also differ per
major: UBI 10 publishes only `-minimal` Python images (`ubi10/python-314-minimal`;
there is no `ubi10/python-314`), and minimal images have no compiler (add one
with `microdnf` in a builder stage if wheels compile, or use `ubi9/python-314`).

Pin exact tags; find and confirm them with skopeo:

```bash
skopeo list-tags docker://registry.access.redhat.com/ubi10/python-314-minimal
skopeo list-tags docker://registry.access.redhat.com/ubi10/openjdk-25:1.24-47
skopeo inspect  docker://registry.access.redhat.com/ubi10/openjdk-25:1.24-47
```

A missing repo or tag in `list-tags` means that combination is not published
yet; move to step 2. Tags below were verified 2026-12-30; re-check before use.

## Images by language

| Language | Base image | UBI | Notes |
|----------|-----------|-----|-------|
| Java 25 | `registry.access.redhat.com/ubi10/openjdk-25:1.24-47` | **10** | Default JDK, preferred builder; for Spring Boot / Quarkus / Camel fat-jars; fallback `ubi9/openjdk-25:1.24-17` |
| Java 25 (runtime) | `registry.access.redhat.com/ubi10/openjdk-25-runtime:1.24-47` | **10** | Smaller; no compiler; use for the final stage |
| Python 3.14 | `registry.access.redhat.com/ubi10/python-314-minimal:10.3-1797982954` | **10** | UBI 10 has `-minimal` Python only (no compiler); fallback `ubi9/python-314:9.9-1798128494` (full, s2i) |
| Go (runtime) | `registry.access.redhat.com/ubi10/ubi-minimal:10.3-1797938795` | **10** | Multi-stage: build with `docker.io/library/golang:1.27.5`, copy binary |
| .NET 10 (SDK) | `registry.access.redhat.com/ubi9/dotnet-100:9.9-1798065975` | 9 | No UBI 10 .NET image yet; SDK for build stage |
| .NET 10 (runtime) | `registry.access.redhat.com/ubi9/dotnet-100-aspnet:9.9-1798034142` | 9 | ASP.NET Core runtime only |
| C++ (runtime) | `registry.access.redhat.com/ubi10/ubi-minimal:10.3-1797938795` | **10** | Multi-stage: build on `ubi10/ubi` with gcc-toolset-16, copy binary (a Debian `gcc` image builds against a newer libstdc++ than this runtime has) |
| General minimal | `registry.access.redhat.com/ubi10/ubi-minimal:10.3-1797938795` | **10** | ~30 MB, microdnf, good for compiled binaries |
| General full | `registry.access.redhat.com/ubi10/ubi:10.3-1797916092` | **10** | ~200 MB, dnf, bash, more tooling |
| General micro | `registry.access.redhat.com/ubi10/ubi-micro:10.3-1797495513` | **10** | Smallest; no package manager |

## Containerfile patterns

### Java / Quarkus (multi-stage, UBI 10 OpenJDK 25) — preferred

See `templates/Containerfile.multistage-ubi` for the full annotated version. Summary:

```dockerfile
# Build stage — full JDK + Maven
FROM registry.access.redhat.com/ubi10/openjdk-25:1.24-47 AS build
WORKDIR /build
COPY --chown=185 mvnw .
COPY --chown=185 .mvn .mvn
COPY --chown=185 pom.xml .
RUN ./mvnw -B -ntp dependency:go-offline
COPY --chown=185 src ./src
RUN ./mvnw -B -ntp package -DskipTests

# Runtime stage — JRE only, non-root, smaller attack surface
FROM registry.access.redhat.com/ubi10/openjdk-25-runtime:1.24-47 AS runtime
WORKDIR /deployments
COPY --from=build --chown=185 /build/target/quarkus-app/ ./
EXPOSE 8080
USER 185
ENTRYPOINT ["java", "-jar", "quarkus-run.jar"]
```

The UBI OpenJDK runtime images already run as UID `185` by default; keeping that
explicit `USER 185` and `--chown=185` on the copy is what makes the image work the
same way under `docker run` as it does under OpenShift's arbitrary-UID policy.

### Python (FastAPI)

```dockerfile
# UBI 10 ships only -minimal Python images; fallback is ubi9/python-314 (same Python)
FROM registry.access.redhat.com/ubi10/python-314-minimal:10.3-1797982954

WORKDIR /opt/app-root/src
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .

EXPOSE 8080
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8080"]
```

### Go (multi-stage)

```dockerfile
FROM docker.io/library/golang:1.27.5 AS build
WORKDIR /src
COPY go.mod go.sum ./
RUN go mod download
COPY . .
RUN CGO_ENABLED=0 go build -o /app ./cmd/server

FROM registry.access.redhat.com/ubi10/ubi-minimal:10.3-1797938795
COPY --from=build /app /app
EXPOSE 8080
CMD ["/app"]
```

### .NET 10 (multi-stage)

```dockerfile
# UBI 9 — no ubi10/dotnet-100* image published yet
FROM registry.access.redhat.com/ubi9/dotnet-100:9.9-1798065975 AS build
WORKDIR /src
COPY *.csproj .
RUN dotnet restore
COPY . .
RUN dotnet publish -c Release -o /app

FROM registry.access.redhat.com/ubi9/dotnet-100-aspnet:9.9-1798034142
WORKDIR /app
COPY --from=build /app .
EXPOSE 8080
ENTRYPOINT ["dotnet", "MyApp.dll"]
```

### C++ (multi-stage)

```dockerfile
FROM registry.access.redhat.com/ubi10/ubi:10.3-1797916092 AS build
RUN dnf -y install gcc-toolset-16-gcc-c++ cmake ninja-build && dnf clean all
ENV PATH=/opt/rh/gcc-toolset-16/root/usr/bin:$PATH
WORKDIR /src
COPY . .
RUN cmake -B build -G Ninja && cmake --build build

FROM registry.access.redhat.com/ubi10/ubi-minimal:10.3-1797938795
COPY --from=build /src/build/server /app
EXPOSE 8080
CMD ["/app"]
```

## What uses upstream images (not UBI)

These infrastructure services use their vendor-provided images as-is:

- `docker.io/grafana/otel-lgtm`: LGTM observability stack
- `docker.io/library/postgres:19.0-alpine`: Postgres (from 18 the image keeps data under a versioned directory, `/var/lib/postgresql/19/docker` for 19: mount the volume at `/var/lib/postgresql`, not `/var/lib/postgresql/data`, which 18 and later refuse; healthchecks use `pg_isready -h 127.0.0.1`)
- `docker.io/apache/kafka:4.4.0`: Kafka
- `docker.io/library/redis:8.12.2-alpine`: Redis
- `docker.io/apicurio/apicurio-registry:3.4.1`: Apicurio schema registry
- `quay.io/debezium/connect:3.8.0.Final`: Debezium / Kafka Connect
- `docker.io/ollama/ollama:0.40.26`: Ollama (opt-in profile; heaviest image in the stack)
- `ghcr.io/open-feature/flagd:v0.20.0`: flagd

Kafka UI (a browser dashboard) is intentionally not included — this stack prefers CLI
tooling, and Kafka is inspected with `kcat` (a host CLI tool, not a container image).

## Building with `docker`

```bash
# BuildKit is the default builder for current Docker Engine — no flag needed
docker build -t your-org/your-app:dev -f Containerfile .

# Multi-platform builds (e.g., building an arm64 image from an x86_64 laptop)
docker buildx build --platform linux/amd64,linux/arm64 -t your-org/your-app:dev .

# Building via compose (uses the `build:` block on a service)
docker compose build app
```
