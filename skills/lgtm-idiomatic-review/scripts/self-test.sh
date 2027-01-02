#!/usr/bin/env bash
# Self-test for scan.sh and patterns.tsv.
#
#   self-test.sh
#
# Writes small fixture trees into a temporary directory, runs scan.sh on them and
# asserts exact per-label hit counts. Exits 0 when every assertion holds, 1
# otherwise. Each stack has one case_<stack> function; fixtures live in heredocs
# so nothing extra ships inside the skill.
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
scan="$here/scan.sh"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

fails=0
checks=0

ok()  { checks=$((checks + 1)); printf 'ok    %s\n' "$1"; }
bad() { checks=$((checks + 1)); fails=$((fails + 1)); printf 'FAIL  %s\n' "$1"; }

# count_label DIR LABEL_PREFIX -> hit lines for the pattern whose label starts with the prefix
count_label() {
  local n
  n="$(bash "$scan" "$1" | awk -F'\t' -v key="$2" 'index($4, key) == 1 { s += $1 } END { print s + 0 }')"
  printf '%s' "$n"
}

# total_hits DIR -> total matching lines
total_hits() {
  bash "$scan" "$1" | sed -n 's/^total: \([0-9]*\) matching.*/\1/p'
}

expect_label() {  # expect_label DIR LABEL_PREFIX EXPECTED
  local got
  got="$(count_label "$1" "$2")"
  if [[ "$got" == "$3" ]]; then ok "$2 = $3"; else bad "$2: expected $3, got $got"; fi
}

expect_total() {  # expect_total DIR EXPECTED DESCRIPTION
  local got
  got="$(total_hits "$1")"
  if [[ "$got" == "$2" ]]; then ok "$3 = $2"; else bad "$3: expected $2, got $got"; fi
}

case_shared() {
  local t

  # One stable, obvious row per non-Rust stack: the shared plumbing must still find it.
  t="$work/shared-py"; mkdir -p "$t"
  printf 'from fastapi import FastAPI\napp = FastAPI()\n\n@app.on_event("startup")\nasync def up():\n    pass\n' > "$t/main.py"
  expect_label "$t" 'deprecated @app.on_event' 1

  t="$work/shared-java"; mkdir -p "$t"
  printf 'package x;\nimport javax.persistence.Entity;\nclass A {}\n' > "$t/A.java"
  expect_label "$t" 'javax.* Jakarta EE import' 1

  t="$work/shared-go"; mkdir -p "$t"
  printf 'package main\n\nimport "io/ioutil"\n\nfunc main() { _ = ioutil.Discard }\n' > "$t/main.go"
  expect_label "$t" 'io/ioutil' 1

  t="$work/shared-cpp"; mkdir -p "$t"
  printf '#include <cstring>\nvoid f(char* d, const char* s) {\n  strcpy(d, s);\n}\n' > "$t/a.cpp"
  expect_label "$t" 'unbounded C string function' 1

  # A clean tree in each stack reports nothing.
  t="$work/shared-clean"; mkdir -p "$t"
  printf 'def f():\n    return 1\n' > "$t/a.py"
  printf 'int main() { return 0; }\n' > "$t/a.cpp"
  expect_total "$t" 0 "clean py + cpp tree"

  # Non-Rust Containerfile row (watch requirements.txt) still reports at the right line,
  # including after a continuation block.
  t="$work/shared-cf"; mkdir -p "$t"
  printf 'FROM ubi\nRUN pip install \\\n    --no-cache-dir \\\n    flask\nCOPY requirements.txt .\n' > "$t/Containerfile"
  expect_label "$t" 'requirements.txt' 1
  local out
  out="$(bash "$scan" --hits requirements "$t")"
  if [[ "$out" == *"Containerfile:5:"* ]]; then ok "Containerfile row after a continuation reports line 5"; else bad "Containerfile line number: $out"; fi
}

case_rust() {
  local bad_dir="$work/rust-bad" good_dir="$work/rust-good"
  mkdir -p "$bad_dir/src" "$bad_dir/.github/workflows" "$good_dir/src" "$good_dir/.github/workflows"

  cat > "$bad_dir/Cargo.toml" <<'EOF'
[package]
name = "bad"
version = "0.1.0"
edition = "2018"

[dependencies]
lazy_static = "1"
once_cell = "1"
failure = "0.1"
async-trait = "0.1"
log = "0.4"
env_logger = "0.11"
EOF

  cat > "$bad_dir/src/main.rs" <<'EOF'
#![allow(warnings)]
#[allow(clippy::pedantic)]
#[macro_use] extern crate serde;
use axum::{Json, Router, extract::{Path, Query}};
use tracing::info;
use lazy_static::lazy_static;
use once_cell::sync::Lazy;
use failure::Error;

#[async_trait]
trait Repo {}

#[derive(Debug, FromRow, Serialize)]
struct Row { id: i64 }

struct State { pool: Arc<PgPool> }

unsafe impl Send for State {}

async fn handler(Json(body): Json<Body>) {
    let a = x.unwrap();
    let b = x.expect("set");
    todo!();
    dbg!(a);
    let v = try!(f());
    let m = std::mem::uninitialized::<u8>();
    let app = Router::new().route("/items/:id", get(h)).route("/f/*rest", get(h));
    axum::Server::bind(&addr);
    let q = sqlx::query(&format!("select {}", x));
    let r = sqlx::query!("select 1");
    std::thread::sleep(d);
    let t = std::fs::read_to_string("x");
    block_on(fut);
    consumer.commit_message(&m, CommitMode::Sync);
    let c: BaseConsumer = cfg.create();
    cfg.set("enable.auto.commit", "true");
    println!("x");
    eprintln!("not flagged");
    log::info!("x");
    env_logger::init();
    info!("{}", format!("x"));
    let q2 = sqlx::query(AssertSqlSafe(format!("select {}", x)));
    let e = f().map_err(|e| e.to_string());
}
EOF

  cat > "$bad_dir/Containerfile" <<'EOF'
FROM docker.io/library/rust:1.101.0-slim-bookworm
RUN cargo build --release
RUN --mount=type=cache,target=/x cargo build --release
CARGO_TERM_COLOR=always cargo build
RUN cargo +nightly build
EOF

  cat > "$bad_dir/.github/workflows/ci.yml" <<'EOF'
jobs:
  check:
    steps:
      - run: cargo test
EOF

  cat > "$good_dir/Cargo.toml" <<'EOF'
[package]
name = "good"
version = "0.1.0"
edition = "2024"

[dependencies]
thiserror = "2.0.30"
anyhow = "1.0.105"
tracing = "0.1.45"
EOF

  cat > "$good_dir/src/main.rs" <<'EOF'
use axum::{Json, Router, extract::{Path, rejection::JsonRejection}, routing::get};
use std::sync::LazyLock;
use tracing::info;

static NAME: LazyLock<String> = LazyLock::new(|| "good".to_owned());

#[derive(Debug, sqlx::FromRow)]
struct Row { id: i64 }

#[derive(Debug, serde::Serialize)]
struct Dto { id: i64 }

#[expect(clippy::too_many_arguments, reason = "mirrors the wire format")]
fn wide() {}

async fn create(payload: Result<Json<Dto>, JsonRejection>) -> Result<(), AppError> {
    let Json(dto) = payload?;
    let label = std::env::var("X").unwrap_or_default();
    tokio::time::sleep(std::time::Duration::from_millis(1)).await;
    consumer.commit_message(&m, CommitMode::Async)?;
    info!(order = %dto.id, "placed");
    info!("started {count}");
    let failure = Some(e);
    failure = Some(e);
    log = vec![1];
    eprintln!("stderr is fine");
    Ok(())
}

fn router() -> Router {
    Router::new().route("/items/{id}", get(show)).route("/files/{*rest}", get(show))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses() {
        let v = parse("x").unwrap();
        let w = parse("y").expect("valid");
        println!("{v:?}{w:?}");
    }
}
EOF

  cat > "$good_dir/Containerfile" <<'EOF'
FROM docker.io/library/rust:1.101.0-slim-bookworm
RUN cargo build --locked --release
EOF

  cat > "$good_dir/.github/workflows/ci.yml" <<'EOF'
jobs:
  check:
    steps:
      - name: cargo clippy
        run: cargo clippy --locked --all-targets
      - name: cargo clippy
      - run: cargo fmt --check
EOF

  # Every Rust row in patterns.tsv is exercised below.
  local rows
  rows="$(sed -n '/^# --- Rust/,$p' "$here/patterns.tsv" | grep -cE '^(ban|watch)'"$(printf '\t')")"
  if [[ "$rows" == 31 ]]; then ok "patterns.tsv has 31 Rust rows"; else bad "patterns.tsv has $rows Rust rows, expected 31"; fi

  expect_label "$bad_dir" '.unwrap() outside tests' 1
  expect_label "$bad_dir" '.expect() outside tests' 1
  expect_label "$bad_dir" 'todo!/unimplemented!/dbg!' 2
  expect_label "$bad_dir" 'try! macro' 1
  expect_label "$bad_dir" 'std::mem::uninitialized' 1
  expect_label "$bad_dir" 'lazy_static' 2
  expect_label "$bad_dir" 'once_cell' 2
  expect_label "$bad_dir" 'failure / error-chain' 2
  expect_label "$bad_dir" 'async-trait' 2
  expect_label "$bad_dir" 'axum 0.7 path syntax' 1
  expect_label "$bad_dir" 'axum::Server' 1
  expect_label "$bad_dir" 'plain axum extractor' 1
  expect_label "$bad_dir" 'one #[derive] with FromRow' 1
  expect_label "$bad_dir" 'SQL built with format!' 2
  expect_label "$bad_dir" 'sqlx query! macros' 1
  expect_label "$bad_dir" 'Arc around a handle' 1
  expect_label "$bad_dir" 'std::thread::sleep in async' 1
  expect_label "$bad_dir" 'blocking I/O in async' 1
  expect_label "$bad_dir" 'block_on in async' 1
  expect_label "$bad_dir" 'rdkafka CommitMode::Sync' 1
  expect_label "$bad_dir" 'rdkafka BaseConsumer' 1
  expect_label "$bad_dir" 'enable.auto.commit=true' 1
  expect_label "$bad_dir" 'println!/print!' 1
  expect_label "$bad_dir" 'log crate / env_logger' 4
  expect_label "$bad_dir" 'format! passed to a tracing macro' 1
  expect_label "$bad_dir" 'error flattened to a String' 1
  expect_label "$bad_dir" 'lint opt-out' 2
  expect_label "$bad_dir" 'unsafe in example code' 1
  expect_label "$bad_dir" 'extern crate' 1
  expect_label "$bad_dir" 'edition older than 2024' 1
  expect_label "$bad_dir" 'cargo without --locked' 5

  expect_total "$good_dir" 0 "good fixture total"

  # Test-region cases.
  local t
  t="$work/case-a"; mkdir -p "$t/src"
  cat > "$t/src/lib.rs" <<'EOF'
pub fn prod() {}

#[cfg(test)]
mod tests {
    fn t() { x.unwrap(); }
}
EOF
  expect_label "$t" '.unwrap() outside tests' 0

  t="$work/case-b"; mkdir -p "$t/src"
  cat > "$t/src/lib.rs" <<'EOF'
#[cfg(test)]
fn helper() {}

fn prod() { y.unwrap(); }
EOF
  expect_label "$t" '.unwrap() outside tests' 1

  t="$work/case-c"; mkdir -p "$t/tests"
  printf '[package]\nname = "c"\n' > "$t/Cargo.toml"
  printf 'fn it() { x.unwrap(); }\n' > "$t/tests/it.rs"
  expect_label "$t" '.unwrap() outside tests' 0

  t="$work/case-d/examples/x/src"; mkdir -p "$t"
  printf 'fn main() { x.unwrap(); }\n' > "$t/main.rs"
  expect_label "$work/case-d" '.unwrap() outside tests' 1

  t="$work/case-e"; mkdir -p "$t/src"
  printf 'fn main() { x.unwrap(); }\n' > "$t/build.rs"
  printf 'fn t() { x.unwrap(); }\n' > "$t/src/tests.rs"
  expect_label "$t" '.unwrap() outside tests' 0

  t="$work/case-f"; mkdir -p "$t/src"
  printf '#![cfg(test)]\nfn t() { x.unwrap(); }\n' > "$t/src/lib.rs"
  expect_label "$t" '.unwrap() outside tests' 0

  t="$work/case-g"; mkdir -p "$t"
  printf 'FROM scratch\nRUN cargo build --release\n' > "$t/Containerfile"
  expect_label "$t" 'cargo without --locked' 1
  printf 'FROM scratch\nRUN cargo build --locked --release\n' > "$t/Containerfile"
  expect_label "$t" 'cargo without --locked' 0

  # A long line whose --locked sits past the +/-70-char excerpt window: summary and
  # --hits must agree, because `unless` is applied to the whole line.
  t="$work/case-h"; mkdir -p "$t"
  printf 'FROM scratch\nRUN cargo build --release --target x86_64-unknown-linux-gnu --bin service-with-a-long-name --features "alpha,beta,gamma,delta,epsilon" --jobs 4 --locked\n' > "$t/Containerfile"
  expect_label "$t" 'cargo without --locked' 0
  local rc2=0 out2
  out2="$(bash "$scan" --hits all --fail "$t")" || rc2=$?
  if [[ "$rc2" == 0 && -z "$out2" ]]; then ok "long line with trailing --locked: --hits all --fail exits 0 with no hits"; else bad "long line with trailing --locked: --hits exit $rc2, output: $out2"; fi
  printf 'FROM scratch\nRUN cargo build --release --target x86_64-unknown-linux-gnu --bin service-with-a-long-name --features "alpha,beta,gamma,delta,epsilon" --jobs 4\n' > "$t/Containerfile"
  rc2=0; out2="$(bash "$scan" --hits cargo --fail "$t")" || rc2=$?
  if [[ "$rc2" == 1 && "$out2" == *"cargo without --locked"* ]]; then ok "long line without --locked: --hits exits 1 with a hit"; else bad "long line without --locked: --hits exit $rc2"; fi

  # More test-region shapes.
  t="$work/case-i"; mkdir -p "$t/src"
  printf 'fn prod() {}\n\n#[cfg(test)]\n#[allow(clippy::unwrap_used)]\nmod tests {\n    fn t() { x.unwrap(); }\n}\n' > "$t/src/lib.rs"
  expect_label "$t" '.unwrap() outside tests' 0

  t="$work/case-j"; mkdir -p "$t/src"
  printf 'fn prod() {}\n\n#[cfg(test)] mod tests {\n    fn t() { x.unwrap(); }\n}\n' > "$t/src/lib.rs"
  expect_label "$t" '.unwrap() outside tests' 0

  t="$work/case-k"; mkdir -p "$t/src"
  printf 'fn prod() {}\n\n#[cfg(all(test, feature = "x"))]\nmod tests {\n    fn t() { x.unwrap(); }\n}\n' > "$t/src/lib.rs"
  printf 'fn prod() {}\n\n#[cfg(any(test, debug_assertions))]\nmod tests {\n    fn t() { x.unwrap(); }\n}\n' > "$t/src/other.rs"
  expect_label "$t" '.unwrap() outside tests' 1   # any(test, ..) compiles into non-test builds
  t="$work/case-k2"; mkdir -p "$t/src"
  printf 'fn prod() {}\n\n#[cfg(all(test, feature = "x"))]\nmod tests {\n    fn t() { x.unwrap(); }\n}\n' > "$t/src/lib.rs"
  expect_label "$t" '.unwrap() outside tests' 0

  # A ':' in a directory name must not break the `unless` keys: line 2 has --locked
  # and is dropped, line 3 lacks it and is the only hit.
  t="$work/case-colon/we:ird"; mkdir -p "$t"
  printf 'FROM scratch\nRUN cargo build --locked --release\nRUN cargo build --release\n' > "$t/Containerfile"
  out2="$(bash "$scan" --hits all "$work/case-colon")"
  if [[ "$out2" == *"we:ird/Containerfile:3:"* && "$out2" != *"Containerfile:2:"* && "$(grep -c 'Containerfile:' <<< "$out2")" == 1 ]]; then ok "colon in dir name: --hits all shows line 3 only"; else bad "colon in dir name: output: $out2"; fi

  # A scan root that is itself named tests/ is scanned even when its parent has a Cargo.toml.
  t="$work/case-l"; mkdir -p "$t/tests"
  printf '[package]\nname = "l"\n' > "$t/Cargo.toml"
  printf 'fn it() { x.unwrap(); }\n' > "$t/tests/it.rs"
  expect_label "$t/tests" '.unwrap() outside tests' 1
  expect_label "$t" '.unwrap() outside tests' 0

  # A src/tests/ directory without its own Cargo.toml is scanned.
  t="$work/case-m"; mkdir -p "$t/src/tests"
  printf 'fn it() { x.unwrap(); }\n' > "$t/src/tests/mod.rs"
  expect_label "$t" '.unwrap() outside tests' 1

  # Containerfile continuation lines are joined in the mirror.
  t="$work/case-cf1"; mkdir -p "$t"
  printf 'FROM rust\nRUN cargo build --release \\\n    --locked\n' > "$t/Containerfile"
  expect_label "$t" 'cargo without --locked' 0

  t="$work/case-cf2"; mkdir -p "$t"
  printf 'FROM rust\nRUN set -e; \\\n    cargo fetch\n' > "$t/Containerfile"
  expect_label "$t" 'cargo without --locked' 1
  local cfout
  cfout="$(bash "$scan" --hits cargo "$t")"
  if [[ "$cfout" == *"Containerfile:2:"* && "$cfout" != *"Containerfile:3:"* ]]; then ok "joined RUN reports at its first line (2)"; else bad "joined RUN line: $cfout"; fi

  t="$work/case-cf3"; mkdir -p "$t"
  printf 'FROM rust\nRUN set -e; \\\n    cargo fetch --locked\nRUN cargo test\n' > "$t/Containerfile"
  cfout="$(bash "$scan" --hits cargo "$t")"
  if [[ "$cfout" == *"Containerfile:4:"* && "$(grep -c 'Containerfile:' <<< "$cfout")" == 1 ]]; then ok "single line after a continuation block reports line 4"; else bad "line after continuation: $cfout"; fi

  # Gate exit codes.
  local rc
  rc=0; bash "$scan" --fail --tier ban "$bad_dir" > /dev/null || rc=$?
  if [[ "$rc" == 1 ]]; then ok "--fail --tier ban on the bad fixture exits 1"; else bad "--fail --tier ban on the bad fixture exited $rc"; fi
  rc=0; bash "$scan" --fail --tier ban "$good_dir" > /dev/null || rc=$?
  if [[ "$rc" == 0 ]]; then ok "--fail --tier ban on the good fixture exits 0"; else bad "--fail --tier ban on the good fixture exited $rc"; fi
}

case_rust
case_shared

printf -- '--\n%d checks, %d failed\n' "$checks" "$fails"
[[ "$fails" -eq 0 ]]
