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
    info!(format!("x"));
    let e = f().map_err(|e| e.to_string());
}
EOF

  cat > "$bad_dir/Containerfile" <<'EOF'
FROM docker.io/library/rust:1.101.0-slim-bookworm
RUN cargo build --release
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
  expect_label "$bad_dir" 'SQL built with format!' 1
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
  expect_label "$bad_dir" 'cargo without --locked' 2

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

  # Gate exit codes.
  local rc
  rc=0; bash "$scan" --fail --tier ban "$bad_dir" > /dev/null || rc=$?
  if [[ "$rc" == 1 ]]; then ok "--fail --tier ban on the bad fixture exits 1"; else bad "--fail --tier ban on the bad fixture exited $rc"; fi
  rc=0; bash "$scan" --fail --tier ban "$good_dir" > /dev/null || rc=$?
  if [[ "$rc" == 0 ]]; then ok "--fail --tier ban on the good fixture exits 0"; else bad "--fail --tier ban on the good fixture exited $rc"; fi
}

case_rust

printf -- '--\n%d checks, %d failed\n' "$checks" "$fails"
[[ "$fails" -eq 0 ]]
