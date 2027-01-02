# Rust idioms

Idiomatic Rust (edition 2024, toolchain 1.101) for example and tutorial code, with
the crates this collection uses: axum 0.8 (HTTP), sqlx 0.9 (PostgreSQL), rdkafka
0.40 (Kafka), tokio 1.55 (runtime), thiserror 2 and anyhow 1 (errors), tracing 0.1
with OpenTelemetry 0.33 (logs and traces). Authority: the Rust release notes and
edition guide, the Clippy lint list, each crate's documentation on docs.rs, and
`lgtm-systems-programming` for anything that needs `unsafe`. Severity tiers match
the SKILL: **reinvented** > **deprecated** > **structure** > **style**.

Clippy is the first reviewer. A workspace that runs `cargo clippy --locked
--all-targets` with `-D warnings` already rejects many of these findings. This
skill adds what Clippy does not see: an outdated crate idiom, a blocking call on an
async task, a string-built query, a container build that can resolve new versions.
Where a rule is greppable, `scripts/scan.sh` carries it; the rest is read by hand.

## `?` with typed errors, no `unwrap` in service code (structure)

Service code returns `Result` and propagates with `?`. `.unwrap()` turns a
recoverable condition into a panic. In a spawned task (an axum handler runs in one)
tokio catches the panic and ends that task or request; in `main`, or with
`panic = "abort"`, it ends the process. Scanner: `.unwrap()` outside tests is ban
tier, `.expect()` is watch tier.

```rust
// before
let row = sqlx::query_as::<_, OrderRow>("SELECT id, total FROM orders WHERE id = $1")
    .bind(id)
    .fetch_one(&pool)
    .await
    .unwrap();

// after
let row = sqlx::query_as::<_, OrderRow>("SELECT id, total FROM orders WHERE id = $1")
    .bind(id)
    .fetch_one(&pool)
    .await?;
```

Configure the policy once so the compiler holds it:

```toml
[workspace.lints.clippy]
unwrap_used = "deny"
expect_used = "deny"
```

plus `allow-unwrap-in-tests = true` and `allow-expect-in-tests = true` in
`clippy.toml`. `.expect("reason")` is acceptable for an invariant the program
establishes itself, such as parsing a constant; say so with
`#[expect(clippy::expect_used, reason = "...")]`.

`todo!()`, `unimplemented!()` and `dbg!()` do not belong in example code that is
meant to run. `try!` has been deprecated since 1.39 and from edition 2018 `try` is
a reserved keyword, so `try!(..)` does not parse (only `r#try!(..)` does); write `?`.

## `thiserror` for typed errors, `anyhow` at the edge (structure)

Modules that callers may match on define an enum with `thiserror`. `anyhow` adds
context to errors that only need to be reported, which is the situation in `main`
and in start-up code.

```rust
// before: a String carries no type, so a handler cannot choose a status code
fn load(id: Uuid) -> Result<Order, String> {
    fetch(id).map_err(|e| e.to_string())
}

// after
#[derive(Debug, thiserror::Error)]
pub enum AppError {
    #[error("{0}")]
    BadRequest(&'static str),
    #[error("database error: {0}")]
    Database(#[from] sqlx::Error),
}

fn load(id: Uuid) -> Result<Order, AppError> {
    Ok(fetch(id)?)
}
```

`#[from]` generates the `From` impl that makes `?` convert the source error. In
`main`, `anyhow::Result<()>` with `.context("read configuration")?` gives a chain
that reads well in the log. Keep `anyhow` out of library-style modules whose errors
a caller might inspect. The `failure` and `error-chain` crates are unmaintained.

`map_err(|e| e.to_string())` flattens a typed error and is a watch-tier scanner
hit. Keep it when the target is a string, such as a CLI message.

## One error type mapped to HTTP in one place (structure)

Handlers return `Result<T, AppError>` and `AppError` implements `IntoResponse`. The
status code, the body shape and the logging of internal causes then live in one
`match`.

```rust
impl IntoResponse for AppError {
    fn into_response(self) -> Response {
        match self {
            Self::BadRequest(reason) => {
                (StatusCode::BAD_REQUEST, Json(ErrorBody { error: reason })).into_response()
            }
            Self::Database(source) => {
                tracing::error!(error = %source, "database error");
                (StatusCode::INTERNAL_SERVER_ERROR, Json(ErrorBody { error: "internal error" }))
                    .into_response()
            }
        }
    }
}
```

The caller gets no internal detail; the log gets the cause. A handler that builds
its own `(StatusCode, String)` tuple for each failure drifts into inconsistent error
shapes.

## axum 0.8 (deprecated / structure)

**Path syntax.** Captures are `/{id}` and wildcards `/{*rest}`. The `/:id` and
`/*rest` forms are the 0.7 syntax; in 0.8 they panic when the router is built.
Scanner: ban tier.

```rust
// before (0.7)
Router::new().route("/orders/:id", get(show)).route("/files/*rest", get(files))

// after (0.8)
Router::new().route("/orders/{id}", get(show)).route("/files/{*rest}", get(files))
```

**Serving.** `axum::Server` and `hyper::Server` are gone. Bind a
`tokio::net::TcpListener` and call `axum::serve`, with graceful shutdown:

```rust
let listener = TcpListener::bind("0.0.0.0:8080").await?;
axum::serve(listener, router(state))
    .with_graceful_shutdown(shutdown_signal())
    .await?;
```

**Extractors.** `FromRequest` and `FromRequestParts` use native async fn in traits
since 0.8, so `#[async_trait]` on a custom extractor is a leftover. `Option<T>` as
an extractor now needs `OptionalFromRequestParts`; use `Result<T, T::Rejection>`
when the handler wants to see the failure.

**Rejections.** The default rejection for `Json` and `Query` is a plain-text body.
When the API contract is JSON errors, take the extractor as a `Result` and map the
rejection into `AppError`:

```rust
async fn list(
    query: Result<Query<ListParams>, QueryRejection>,
) -> Result<Json<Vec<OrderResponse>>, AppError> {
    let Query(params) = query.map_err(|_| AppError::BadRequest("invalid query"))?;
    ...
}
```

The plain `Json(body): Json<T>` form is a watch-tier hit; it is fine when a
fallback layer or a custom extractor already shapes rejections.

**State.** Put shared handles in one `#[derive(Clone)]` struct and pass it with
`.with_state(state)`. Cloneable fields (a pool, an `Arc<str>`) need no outer `Arc`.

## DTOs apart from database rows (structure)

A struct that derives both `sqlx::FromRow` and `Serialize` ties the wire contract
to the schema: adding a column changes the JSON. Keep a row type for the query and
a response type for the API.

```rust
// before
#[derive(sqlx::FromRow, Serialize)]
struct Order { id: Uuid, total: Decimal, internal_note: String }

// after
#[derive(sqlx::FromRow)]
struct OrderRow { id: Uuid, total: Decimal, internal_note: String }

#[derive(Serialize)]
struct OrderResponse { id: Uuid, total: f64 }

impl From<OrderRow> for OrderResponse { /* copy the public fields */ }
```

Scanner: watch tier. A read-only projection that already is the public shape can
keep one struct.

## sqlx (reinvented / structure)

Bind parameters with `$1` and `.bind(value)`. Building SQL with `format!` puts user
input in the statement text. Scanner: ban tier.

sqlx 0.9 makes this harder to write by accident: the `query*` functions take an
`impl SqlSafeStr`, which a `&'static str` satisfies and a formatted `String` does
not, so `query(&format!(..))` no longer compiles. The remaining way to do it is to
assert the string is safe with `AssertSqlSafe`, and that call is what to flag. The
scanner also still matches the older `query(&format!(..))` form for pre-0.9 code.

```rust
// before
let sql = format!("SELECT * FROM orders WHERE sku = '{sku}'");
sqlx::query(AssertSqlSafe(sql)).fetch_all(&pool).await?;

// after
sqlx::query_as::<_, OrderRow>("SELECT id, sku, total FROM orders WHERE sku = $1")
    .bind(&sku)
    .fetch_all(&pool)
    .await?;
```

- The `query!` family checks SQL at compile time but needs a live `DATABASE_URL`
  or committed `.sqlx` offline data in every build, including the container build.
  An example that must build from a clean checkout is simpler with `query_as` and
  `FromRow`. Scanner: watch tier.
- `PgPool` is already a shared handle that clones cheaply; pass `PgPool` or store
  it in state, without `Arc<PgPool>`. The same holds for `reqwest::Client` and
  rdkafka's `FutureProducer`. Scanner: watch tier.
- Size the pool and set `acquire_timeout` from configuration. `connect_lazy` lets a
  service start before its database and report the state on `/readyz`.
- Close the pool at shutdown with `pool.close().await`.
- The schema belongs to the migration or `db/init` scripts, not to application
  start-up code.

## No blocking on runtime threads (structure)

An `async fn` runs on a small pool of worker threads. A blocking call holds a worker
and stalls every task scheduled on it.

| Blocking call in async code | Replacement |
|-----------------------------|-------------|
| `std::thread::sleep` | `tokio::time::sleep(..).await` |
| `std::fs::*` | `tokio::fs::*`, or `spawn_blocking` for a larger job |
| `reqwest::blocking` | the async `reqwest::Client` |
| `Handle::block_on` / `Runtime::block_on` | `.await` the future; tokio's `block_on` panics inside a runtime |
| `futures::executor::block_on` | `.await` the future; it blocks the worker thread |
| heavy CPU work | `tokio::task::spawn_blocking` or a rayon pool |

A client library with a blocking transport, such as an exporter that uses
`reqwest-blocking-client`, is flushed off the workers:

```rust
tokio::task::spawn_blocking(move || telemetry.shutdown()).await?;
```

A `std::sync::Mutex` guard held across an `.await` makes the future `!Send` and
fails to compile under `tokio::spawn`; keep the critical section short and drop the
guard before awaiting, or use `tokio::sync::Mutex` when the lock must span an await.
`#[tokio::main]` is multi-threaded by default and needs the `rt-multi-thread`
feature.

The three scanner rows for this section (`std::thread::sleep`, `std::fs` and
`reqwest::blocking`, `block_on`) are watch tier and fire only in files that
contain an `async fn`. Startup code that runs before the server accepts traffic may
read a file synchronously.

## rdkafka: `StreamConsumer` and commit after processing (structure)

In async code, use `StreamConsumer` and `recv().await`. `BaseConsumer` is a
blocking poll loop meant for a dedicated thread.

```rust
// before
let consumer: BaseConsumer = config.create()?;
loop {
    if let Some(Ok(msg)) = consumer.poll(Duration::from_millis(100)) { handle(&msg).await; }
}

// after
let consumer: StreamConsumer = config.create()?;
loop {
    let msg = consumer.recv().await?;
    handle(&msg).await?;
    consumer.commit_message(&msg, CommitMode::Async)?;
}
```

Delivery semantics come from when the offset is committed. Disable
`enable.auto.commit` and commit after the side effect, so a crash redelivers and
does not lose the record. Two ways to do that:

- `enable.auto.commit=false` and `commit_message` after processing.
- `enable.auto.offset.store=false` with auto commit on, and
  `store_offset_from_message(&msg)` after processing; librdkafka commits stored
  offsets in the background.

`enable.auto.commit=true` with the default automatic offset store can commit an
offset before the handler finished. The scanner reports the setting as watch tier.

`CommitMode::Sync` makes a blocking librdkafka call. In a loop that has nothing else
to run the cost is small and the strict ordering can be the point; in a consumer
that also serves other work, prefer `CommitMode::Async` or the store-offset
approach. The scanner reports it so each use gets a decision.

Create one `FutureProducer` and clone it; it is a shared handle. Call `flush` on the
producer before exit so queued messages are delivered.

## Shutdown (structure)

A service stops on SIGTERM. Resolve a future on `ctrl_c` or SIGTERM and hand it to
`with_graceful_shutdown`; a consumer loop watches a `tokio::sync::watch` channel in
`select!` so a retry wait ends when shutdown starts. After the server or loop
returns, close pools and flush telemetry in that order.

```rust
async fn shutdown_signal() {
    let ctrl_c = async { let _ = tokio::signal::ctrl_c().await; };
    #[cfg(unix)]
    let terminate = async {
        if let Ok(mut s) = tokio::signal::unix::signal(SignalKind::terminate()) { s.recv().await; }
    };
    #[cfg(not(unix))]
    let terminate = std::future::pending::<()>();
    tokio::select! { () = ctrl_c => {}, () = terminate => {} }
}
```

The `tokio` `signal` feature must be enabled. A container runs the binary as PID 1
with an exec-form `ENTRYPOINT`, so the signal reaches it.

## tracing (structure / style)

Use the `tracing` macros with fields, and install one subscriber at start-up.

```rust
// before
println!("order {} placed", id);
log::info!("order placed");
tracing::info!("{}", format!("order {id} placed"));

// after
tracing::info!(order_id = %id, "order placed");
```

- `%` records a value with `Display`, `?` with `Debug`. A structured field can be
  queried in the log backend; text interpolated into the message cannot.
- A message that interpolates with the macro's own formatting, `info!("started {n}")`,
  is fine. Calling `format!` inside the macro costs an extra allocation when the
  level is enabled and gives up the structured fields; the arguments are not
  evaluated when the level is disabled.
- `#[tracing::instrument(skip(pool), err)]` creates a span per call and records the
  returned error. Skip arguments that are large or secret.
- Do not mix the `log` crate and `env_logger` into a service that uses `tracing`;
  `tracing-log` bridges a dependency's `log` records when that is needed.
- `EnvFilter` needs the `env-filter` feature. Set the ANSI option from the output:
  `.with_ansi(std::io::stdout().is_terminal())`, so a piped or containerised log has
  no escape codes.
- For traces, `tracing-opentelemetry` connects spans to an OpenTelemetry tracer
  provider. Keep the provider and call its `shutdown` before exit. Propagate trace
  context on outgoing messages and requests with the text-map propagator.
- `println!` and `eprintln!` are right in a CLI or in code that runs after the
  subscriber is gone, such as the last line of a shutdown path.

## State and statics (structure)

Shared state goes in a struct that the runtime owns and handlers receive, not in a
global. When a global is the right tool, the standard library has it.

```rust
// before
lazy_static! { static ref PATTERN: Regex = Regex::new("^[a-z]+$").unwrap(); }

// after
static PATTERN: LazyLock<Regex> = LazyLock::new(|| Regex::new("^[a-z]+$").expect("constant pattern"));
```

`std::sync::OnceLock` is stable since 1.70 and `LazyLock` since 1.80; together they
replace `lazy_static` and most uses of `once_cell`. Scanner: `lazy_static` is ban
tier and `once_cell` is watch tier. Use `Arc<str>` or `Arc<T>` for immutable shared data and avoid a `Mutex`
when an atomic or a channel does the job.

## Configuration (structure)

Read the environment once at start-up into a typed struct, with defaults and
validation in one place, and pass the struct to the code that needs it.

```rust
pub struct Config { pub pg_conninfo: String, pub pool_size: u32 }

impl Config {
    pub fn from_env() -> anyhow::Result<Self> { Self::from_lookup(|k| std::env::var(k).ok()) }

    pub fn from_lookup(lookup: impl Fn(&str) -> Option<String>) -> anyhow::Result<Self> {
        Ok(Self {
            pg_conninfo: lookup("PG_CONNINFO").unwrap_or_else(|| DEFAULT_PG_CONNINFO.to_owned()),
            pool_size: lookup("PG_POOL_SIZE").map(|v| v.parse()).transpose()?.unwrap_or(4),
        })
    }
}
```

The `from_lookup` seam lets a test supply values without touching the process
environment. In edition 2024 `std::env::set_var` and `remove_var` are `unsafe`
because they race with other threads, which is one more reason to avoid them in
tests.

## Workspace, lints and pins (structure)

- A virtual workspace with `resolver = "3"` and `edition = "2024"` in
  `[workspace.package]`; members inherit with `edition.workspace = true`.
- `rust-version` states the minimum toolchain, and `rust-toolchain.toml` pins the
  one the build uses.
- `[workspace.lints]` holds the policy (`[workspace.lints.rust] unsafe_code =
  "forbid"` and `[workspace.lints.clippy] unwrap_used = "deny"`), and each member
  opts in with `[lints] workspace = true`.
- Dependencies are declared once in `[workspace.dependencies]` with three-part
  versions; members write `tokio.workspace = true`.
- Commit `Cargo.lock` for every binary workspace, and pass `--locked` to every
  cargo command.
- Opt out of a lint with `#[expect(lint, reason = "...")]`, stable since 1.81. Unlike
  `#[allow]`, it warns when the lint no longer fires, so stale opt-outs surface.
  `#![allow(warnings)]` and blanket `allow(clippy::pedantic)` are watch-tier hits.
- Edition 2015 and 2018 idioms are superseded: `extern crate` and `#[macro_use]` are
  replaced by paths, and an edition older than 2024 is a watch-tier hit.
- `unsafe` in an example needs a reason and a `// SAFETY:` comment; a workspace that
  sets `unsafe_code = "forbid"` makes the question moot.

## Container build (structure)

```dockerfile
FROM docker.io/library/rust:1.101.0-slim-bookworm AS deps
WORKDIR /src
COPY Cargo.toml Cargo.lock ./
COPY app/Cargo.toml app/
RUN mkdir -p app/src && echo 'fn main() {}' > app/src/main.rs \
    && cargo build --release --locked --workspace \
    && cargo clean --release --locked --workspace \
    && rm -rf app/src

FROM deps AS builder
COPY app/ app/
RUN cargo build --release --locked --offline --workspace

FROM registry.access.redhat.com/ubi10/ubi-minimal:10.3
COPY --from=builder /src/target/release/app /usr/local/bin/app
USER 1001
ENTRYPOINT ["/usr/local/bin/app"]
```

- `--locked` on every `cargo` line, so the image builds the versions in
  `Cargo.lock` and nothing newer. The scanner treats a `cargo build`, `test`,
  `check`, `clippy`, `run` or `install` without `--locked` or `--frozen` in a
  Containerfile, Dockerfile or workflow as ban tier, including after `RUN --mount=..`,
  an environment assignment or a `+toolchain`. Only files named exactly
  `Containerfile` or `Dockerfile` are picked up; a variant such as
  `Containerfile.build` is not. Keep each cargo command on one
  line so the check can see its flags. The `--locked`/`--frozen` exemption applies to
  the whole line, so a second command on the same line is not checked:
  `RUN cargo fetch --locked && cargo build --release` passes. Use one cargo command
  per `RUN` line; the scanner does not check each `&&` segment.
- A `deps` stage that compiles against placeholder sources keeps the compiled
  dependencies in a layer; editing application code rebuilds only the application.
  `--offline` in the second stage proves it resolves nothing new.
- Build on the oldest glibc that the runtime image also has. A binary linked on a
  newer distribution fails to start on an older runtime.
- Run as a non-root user, copy only the binary, and strip it.

## Tests (structure)

- Unit tests sit in a `#[cfg(test)] mod tests` at the end of the file they cover;
  integration tests live under `tests/`. The scanner skips both with a heuristic that
  can miss or over-report, so `unwrap` and `expect` in tests usually do not appear.
  It blanks a column-0 `#[cfg(test)]` module (also `cfg(all(test, ..))`
  and after other attributes) through the end of the file, so code placed after that
  module is not scanned. `cfg(any(test, ..))` modules compile into non-test builds,
  so they are scanned. An indented `#[cfg(test)]` inside an
  `impl` is scanned, and so is a `src/tests/` directory that has no `Cargo.toml` of
  its own.
- Clippy agrees when `clippy.toml` sets `allow-unwrap-in-tests` and
  `allow-expect-in-tests`.
- Use `#[tokio::test]` for async tests, `expect_err` to assert a failure, and a
  lookup closure or builder for configuration instead of environment variables.
- Test the decision, such as "which outcome commits the offset", as a pure function
  and leave the broker and database to the example's `verify.sh`.

## Deprecated or superseded (deprecated)

| Before | After |
|--------|-------|
| `try!(expr)` (deprecated 1.39, not parseable in edition 2018+) | `expr?` |
| `std::mem::uninitialized` | `MaybeUninit` |
| `extern crate`, `#[macro_use]` | `use` paths |
| `lazy_static!`, `once_cell::sync::Lazy` | `std::sync::LazyLock` (1.80), `OnceLock` (1.70) |
| `#[async_trait]` on a trait used statically | native `async fn` in traits (1.75) |
| `failure`, `error-chain` | `thiserror` for typed errors, `anyhow` at the edge |
| `axum::Server`, `hyper::Server::bind` | `axum::serve(TcpListener, app)` |
| axum route `/:id`, `/*rest` | `/{id}`, `/{*rest}` (axum 0.8) |
| `#[allow(lint)]` for a known exception | `#[expect(lint, reason = "...")]` (1.81) |
| `log` + `env_logger` in a service | `tracing` + `tracing-subscriber` |
| `std::env::set_var` in safe code | a lookup closure; `unsafe` in edition 2024 |
| `Box<dyn Error>` from a public function | a `thiserror` enum |
| edition 2015, 2018 or 2021 | edition 2024 |

## Do not flag

- `#[async_trait]` on a trait that is used as `dyn Trait`: native async fn in traits
  is not dyn-compatible.
- `.expect("...")` on an invariant the program establishes itself, with the reason in
  the message or an `#[expect]` attribute.
- `CommitMode::Sync` in a sequential consumer loop whose comment says why.
- `anyhow::Result` in `main` and in start-up code that only reports errors.
- `eprintln!` in a shutdown path after the subscriber is gone, and `println!` in a
  CLI whose stdout is the interface.
- `std::fs` or other blocking calls in start-up code before the server accepts
  traffic.
- Format interpolation inside a tracing message, `info!("started {n}")`.
- `unwrap`, `expect` and `println!` in tests, benches and `build.rs`.
- Scanner blind spots on the `.unwrap()` and `.expect(` rows: a `//` inside a string
  literal, such as `"http://x"`, hides the rest of that line, so a later `.unwrap()`
  is missed; an `.unwrap()` written inside a string or a block comment is reported.
- `unsafe` in a chapter whose subject is the failure
  (`lgtm-systems-programming` demos are marked LAB-ONLY).
- `chrono` versus `time`: pick the one the workspace already uses.
