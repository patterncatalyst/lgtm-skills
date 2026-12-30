# Camel Prerequisites

Everything needed to build and run Camel on Quarkus projects. Install in this order.

## 1. SDKMAN

Manages JDK, Maven, JBang, and Quarkus CLI.

```bash
curl -s "https://get.sdkman.io" | bash
source "$HOME/.sdkman/bin/sdkman-init.sh"
sdk version
```

## 2. JDK 25 (Temurin)

```bash
sdk install java 25-tem
java -version   # should show Temurin 25.x
```

### JVM garbage collector

The UBI 10 runtime image (`ubi10/openjdk-25-runtime`, OpenJDK 25.0.5 LTS Red Hat
build) defaults to **G1GC**. Shenandoah is available for lower-latency GC pauses:

```bash
java -XX:+UseShenandoahGC -jar app.jar
```

For Camel on Quarkus, set via `application.properties`:

```properties
quarkus.jvm.args=-XX:+UseShenandoahGC
```

## 3. Maven 3.10

```bash
sdk install maven 3.10.3
mvn -version    # should show 3.10.3
```

## 4. JBang

Required for the Camel CLI and Camel MCP server.

```bash
sdk install jbang
jbang version
```

## 5. Quarkus CLI

For Camel on Quarkus projects (the default runtime):

```bash
sdk install quarkus
quarkus version
```

### Adding Camel extensions to a Quarkus project

```bash
quarkus ext add camel-quarkus-core
quarkus ext add camel-quarkus-kafka
quarkus ext add camel-quarkus-rest
quarkus ext add camel-quarkus-jackson
# Search for available Camel extensions
quarkus ext ls -i -s camel
```

## 6. Camel CLI

Install the pinned CLI from Maven Central via JBang. Use the latest stable
patch on the Camel line your Quarkus platform BOM pins (4.22.3, the 4.22 LTS
patch, for `quarkus-camel-bom` 3.40.2.1, which itself carries 4.22.2; check
`https://repo1.maven.org/maven2/org/apache/camel/camel-launcher/maven-metadata.xml`):

```bash
jbang app install --name camel org.apache.camel:camel-launcher:4.22.3
camel version    # should report 4.22.3
```

`camel-launcher` is the self-contained Camel CLI jar (main class
`org.apache.camel.dsl.jbang.launcher.CamelLauncher`). Do not install the
`camel@apache/camel` catalog alias: it fetches `CamelJBang.java` from GitHub
`blob/HEAD`, adds the Apache snapshot repository, and triggers JBang's
untrusted-source prompt.

For a single-file route that must run without the CLI (demos, CI), make the
file a self-contained JBang script with pinned dependencies and a `main()`
that starts Camel Main:

```java
///usr/bin/env jbang "$0" "$@" ; exit $?
//JAVA 25+
//DEPS org.apache.camel:camel-main:4.22.3
//DEPS org.apache.camel:camel-timer:4.22.3
//DEPS org.apache.camel:camel-log:4.22.3
//DEPS org.slf4j:slf4j-simple:2.0.20
```

Local files are trusted by JBang by default and Maven Central dependencies need
no trust prompt.

### Key commands

```bash
# Prototyping
camel init hello.java                      # scaffold a route file
camel run hello.java                       # run it (auto-resolves deps)
camel run hello.java --dev                 # run with live reload

# Managing running integrations
camel ps                                   # list running processes
camel get                                  # inspect integration details
camel log                                  # tail logs
camel trace                                # trace messages through routes
camel tui                                  # terminal dashboard

# Export to Maven project
camel export --runtime=quarkus             # generate Quarkus Maven project
camel export --runtime=camel-main          # generate standalone project

# Testing
camel test                                 # run Citrus tests

# Local infrastructure for prototyping and tests
camel infra list                           # list available services
camel infra run kafka --background         # start a service
camel infra ps                             # list running services
camel infra get kafka                      # print connection details
camel infra log kafka                      # tail service logs
camel infra restart kafka --background     # restart a service
camel infra stop kafka                     # stop a service
```

`camel infra` complements Quarkus Dev Services. It exposes Camel test-infra
services that may not have an equivalent Quarkus Dev Service and is also useful
when the infrastructure must outlive a single `quarkus dev` or test process.

## 7. Docker Engine (for containerization)

```bash
# Fedora
sudo dnf -y install dnf-plugins-core
sudo dnf config-manager addrepo --from-repofile=https://download.docker.com/linux/fedora/docker-ce.repo
# RHEL: use https://download.docker.com/linux/rhel/docker-ce.repo instead

sudo dnf install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo systemctl enable --now docker
sudo usermod -aG docker $USER       # log out and back in to apply

docker --version                    # 29.x+
docker compose version              # the compose v2 plugin, not the legacy docker-compose binary
```

Install only Docker's packages; do not install `podman-docker` or Fedora's
`moby-engine` alongside `docker-ce`.

## Verify everything

```bash
echo "=== JDK ===" && java -version 2>&1 | head -1
echo "=== Maven ===" && mvn -version 2>&1 | head -1
echo "=== JBang ===" && jbang version 2>&1 | head -1
echo "=== Quarkus CLI ===" && quarkus version
echo "=== Camel CLI ===" && camel version
echo "=== Docker ===" && docker --version && docker compose version
```
