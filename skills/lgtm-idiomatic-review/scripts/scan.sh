#!/usr/bin/env bash
# Scan example / tutorial code for high-signal, non-idiomatic anti-patterns.
#
#   scan.sh [options] PATH...         # summary (files and/or directories): hits per pattern, worst first
#   scan.sh --files PATH              # hits per file, worst first (for splitting a sweep)
#   scan.sh --hits on_event PATH     # file:line excerpts for patterns whose label matches
#   scan.sh --hits all --tier ban PATH
#
# Options:
#   --tier ban|watch|all   which tier to report (default: all)
#                          ban   = clear anti-pattern, fix by default
#                          watch = review by hand; many are legitimate in context
#   --hits LABEL           print excerpts for patterns whose label contains LABEL ("all" = every pattern)
#   --files                print per-file hit totals instead of per-pattern
#   --ext LIST             comma-separated extensions to scan; a leading + appends to the default
#                          (default: py,java,yaml,yml,properties,xml,tpl,cs,csproj,go,
#                          cpp,cc,cxx,hpp,hh,hxx,h,cmake,rs; e.g. --ext +md to also scan code
#                          fenced inside Markdown tutorial pages)
#   --exclude NAME         prune a directory or file name (repeatable); _plans is pruned by default
#   --patterns FILE        extra TSV patterns (same format as patterns.tsv); repeatable
#   --fail                 exit 1 when any ban-tier pattern hits (pre-commit / CI gate)
#
# Generated code (*.pb.go, *.pb.cc, *.pb.h, *.g.cs, *.Designer.cs) and build output
# (target, build, bin, obj, cmake-build-*) are skipped.
#
# Rust: .rs files and Cargo.toml are scanned. Rust test code is skipped by a heuristic
# that can miss or over-report: a file named build.rs or tests.rs, a file with a
# #![cfg(test)] line, and a .rs file under a tests/ or benches/ directory inside a
# crate (a Cargo.toml in the parent, looked for only below the scan root) are skipped.
# In a .rs file a column-0 `#[cfg(test)]` (also cfg(all(test, ..)); cfg(any(test, ..)) is scanned)
# followed, possibly after more #[..] attribute lines, by `mod name {` blanks everything
# from there to the end of the file, so code after a column-0 test module is not
# scanned. An indented #[cfg(test)] (inside an impl) and a src/tests/ directory without
# its own Cargo.toml are scanned. A Rust file named directly on the command line
# (e.g. `scan.sh tests/b.rs`) is scanned, because the scan root is its own directory.
#
# A pattern row may carry a 7th column, `unless`: a hit whose full source line matches it
# is dropped.
#
# Containerfile and Dockerfile: in the temp mirror only, backslash-continued lines are
# joined into the first physical line, and each consumed line becomes an empty line, so
# a multi-line RUN is matched as one command and reported at the line number of its first
# line, and later line numbers stay correct. A trailing CR (CRLF files) is dropped. The
# scanned tree is not modified; other file types are untouched.
#
# Read-only: the tree is never modified. This scanner is deliberately
# conservative — it carries only anti-patterns that rarely false-positive.
# Everything nuanced (a missing response_model, a wrong probe, field injection)
# is left to the per-stack checklists in ../references/, not grepped.
# ---
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
pattern_files=("$here/patterns.tsv")
tier=all; hits=""; mode=summary; fail=0
default_exts="py,java,yaml,yml,properties,xml,tpl,cs,csproj,go,cpp,cc,cxx,hpp,hh,hxx,h,cmake,rs"
exts="$default_exts"
excludes=(_plans)
roots=()

while [[ $# -gt 0 ]]; do
  case "$1" in
    --tier)     tier="$2"; shift 2 ;;
    --hits)     hits="$2"; mode=hits; shift 2 ;;
    --files)    mode=files; shift ;;
    --ext)      if [[ "$2" == +* ]]; then exts="$default_exts,${2#+}"; else exts="$2"; fi; shift 2 ;;
    --exclude)  excludes+=("$2"); shift 2 ;;
    --patterns) pattern_files+=("$2"); shift 2 ;;
    --fail)     fail=1; shift ;;
    -h|--help)  sed -n '2,/^# ---$/p' "$0" | sed '$d' | sed 's/^# \?//'; exit 0 ;;
    -*)         echo "unknown option: $1" >&2; exit 2 ;;
    *)          roots+=("$1"); shift ;;
  esac
done
[[ ${#roots[@]} -gt 0 ]] || { echo "usage: scan.sh [options] PATH... (see --help)" >&2; exit 2; }
for r in "${roots[@]}"; do [[ -e "$r" ]] || { echo "no such file or directory: $r" >&2; exit 2; }; done
case "$tier" in ban|watch|all) ;; *) echo "--tier must be ban, watch, or all" >&2; exit 2 ;; esac

# UTF-8 so non-ASCII in source files matches predictably.
if locale -a 2>/dev/null | grep -qi '^c\.utf-\?8$'; then export LC_ALL=C.UTF-8; else export LC_ALL=en_US.UTF-8; fi

mirror="$(mktemp -d)"
# The hit list lives outside the mirror: inside it, grep would read its own output back.
out="$(mktemp)"
trap 'rm -rf "$mirror" "$out"' EXIT

# --- Build the mirror: candidate files only (copied verbatim; code is the subject).
# Container build files have no extension, and CMakeLists.txt shares .txt with prose,
# so match them by name as well.
find_args=()
IFS=',' read -ra ext_list <<< "$exts"
for e in "${ext_list[@]}"; do find_args+=(-o -name "*.$e"); done
find_args+=(-o -name Containerfile -o -name Dockerfile -o -name CMakeLists.txt -o -name Cargo.toml)
find_args=("${find_args[@]:1}")
prune_args=()
for x in .git node_modules _site vendor target dist build .bundle .jekyll-cache \
         __pycache__ .venv venv .sass-cache bin obj 'cmake-build-*' "${excludes[@]}"; do
  [[ -n "$x" ]] && prune_args+=(-o -name "$x")
done
prune_args=("${prune_args[@]:1}")

# A Rust file is test code when it is named build.rs or tests.rs, carries an inner
# #![cfg(test)], or sits under a tests/ or benches/ directory whose parent holds a
# Cargo.toml. The upward walk covers only directories strictly below the scan root,
# so scanning a directory that is itself named tests/ still scans its files.
rust_is_test_file() {  # rust_is_test_file FILE STOPDIR
  local f="$1" stop="$2" b d
  b="$(basename "$f")"
  [[ "$b" == build.rs || "$b" == tests.rs ]] && return 0
  grep -qE '^#!\[cfg\(test\)\]' "$f" 2>/dev/null && return 0
  d="$(dirname "$f")"
  while [[ "$d" != / && "$d" != . && -n "$d" && "$d" != "$stop" ]]; do
    if [[ "$(basename "$d")" == tests || "$(basename "$d")" == benches ]] && [[ -f "$(dirname "$d")/Cargo.toml" ]]; then
      return 0
    fi
    d="$(dirname "$d")"
  done
  return 1
}

# The root that contains a file: the root itself when it is a directory holding the
# file, or the file's own directory when the file was named directly.
scan_root_of() {
  local f="$1" r ar
  for r in "${roots[@]}"; do
    if [[ -d "$r" ]]; then
      ar="$(realpath "$r")"
      [[ "$f" == "$ar"/* ]] && { printf '%s' "$ar"; return 0; }
    fi
  done
  dirname "$f"
}

while IFS= read -r -d '' f; do
  if [[ ${#roots[@]} -eq 1 && -d "${roots[0]}" ]]; then
    rel="$(realpath --relative-to="${roots[0]}" "$f")"
  else
    rel="$(realpath --relative-to=. "$f")"; rel="${rel#../}"; rel="${rel//..\//}"
  fi
  mkdir -p "$mirror/$(dirname "$rel")"
  if [[ "$f" == *.rs ]]; then
    rust_is_test_file "$(realpath "$f")" "$(scan_root_of "$(realpath "$f")")" && continue
    awk '
      function is_mod(l) { return l ~ /^(pub(\([^)]*\))?[[:space:]]+)?mod[[:space:]]+[A-Za-z0-9_]+[[:space:]]*\{/ }
      held {
        if ($0 ~ /^[[:space:]]*#\[/) { buf[nbuf++] = $0; next }   # more attributes: keep holding
        held = 0
        if (is_mod($0)) {
          skip = 1
          for (j = 0; j < nbuf; j++) print ""
          print ""; nbuf = 0; next
        }
        for (j = 0; j < nbuf; j++) print buf[j]
        nbuf = 0
      }
      skip { print ""; next }
      /^#\[cfg\((all\()?test[,)]/ {
        rest = $0
        sub(/^#\[cfg\([^]]*\)\][[:space:]]*/, "", rest)
        if (is_mod(rest)) { skip = 1; print ""; next }
        held = 1; buf[0] = $0; nbuf = 1; next
      }
      { print }
      END { for (j = 0; j < nbuf; j++) print buf[j] }
    ' "$f" > "$mirror/$rel"
  elif [[ "$(basename "$f")" == Containerfile || "$(basename "$f")" == Dockerfile ]]; then
    awk '
      { line = $0; sub(/\r$/, "", line) }
      !joining { cur = ""; n = 0 }
      { n++ }
      line ~ /\\$/ { cur = cur substr(line, 1, length(line) - 1) " "; joining = 1; next }
      { cur = cur line; print cur; for (k = 1; k < n; k++) print ""; joining = 0 }
      END { if (joining) { print cur; for (k = 1; k < n; k++) print "" } }
    ' "$f" > "$mirror/$rel"
  else
    cp "$f" "$mirror/$rel"
  fi
done < <(find "${roots[@]}" \( "${prune_args[@]}" \) -prune \
  -o -type f \( "${find_args[@]}" \) ! -name '*.min.js' ! -name 'package-lock.json' \
  ! -name '*.pb.go' ! -name '*.pb.cc' ! -name '*.pb.h' ! -name '*.g.cs' ! -name '*.Designer.cs' -print0)

# --- Load patterns: tier \t case \t label \t regex [\t only [\t if [\t unless]]]
tiers=(); cases=(); labels=(); regexes=(); onlys=(); ifs=(); unlesses=()
for pf in "${pattern_files[@]}"; do
  [[ -f "$pf" ]] || { echo "patterns file not found: $pf" >&2; exit 2; }
  while IFS=$'\t' read -r t c l r x y z; do
    [[ -z "$t" || "$t" == \#* ]] && continue
    [[ "$tier" != all && "$t" != "$tier" ]] && continue
    [[ "${x:-}" == - ]] && x=""
    [[ "${y:-}" == - ]] && y=""
    tiers+=("$t"); cases+=("$c"); labels+=("$l"); regexes+=("$r"); onlys+=("${x:-}"); ifs+=("${y:-}"); unlesses+=("${z:-}")
  done < "$pf"
done

grep_pat() {  # grep_pat INDEX [-o]  -- hits for one pattern; optional 7th column drops hits whose full line matches
  if [[ -n "${unlesses[$1]}" ]]; then
    # `unless` must see the whole line (not the +/-70-char excerpt) and never the path.
    # grep -Z ends the file name at a NUL, so a ':' in a directory name cannot confuse
    # the file/line keys.
    local -A keep=()
    local p rest n
    while IFS= read -r -d '' p && IFS= read -r rest; do
      n="${rest%%:*}"
      if ! grep -qE -e "${unlesses[$1]}" <<< "${rest#*:}"; then keep["$p:$n"]=1; fi
    done < <(RAW_Z=1 grep_pat_raw "$1")
    [[ ${#keep[@]} -eq 0 ]] && return 0
    while IFS= read -r -d '' p && IFS= read -r rest; do
      n="${rest%%:*}"
      [[ -n "${keep["$p:$n"]:-}" ]] && printf '%s:%s\n' "$p" "$rest"
    done < <(RAW_Z=1 grep_pat_raw "$@")
    return 0
  else
    grep_pat_raw "$@"
  fi
}

grep_pat_raw() {  # grep_pat_raw INDEX [-o]  -- with -o, print a ~70-char excerpt around each hit
  local i="$1" re="${regexes[$1]}" opt=()
  local ci=(); [[ "${cases[$i]}" == i ]] && ci=(-i)
  local zf=(); [[ -n "${RAW_Z:-}" ]] && zf=(-Z)
  local inc=()  # optional 5th column: extensions (py) or exact file names (CMakeLists.txt, Containerfile, Dockerfile)
  if [[ -n "${onlys[$i]}" ]]; then
    local e; IFS=',' read -ra _exts <<< "${onlys[$i]}"
    for e in "${_exts[@]}"; do
      if [[ "$e" == *.* || "$e" == Containerfile || "$e" == Dockerfile ]]; then inc+=("--include=$e"); else inc+=("--include=*.$e"); fi
    done
  fi
  if [[ "${2:-}" == -o ]]; then opt=(-o); re=".{0,70}(${re}).{0,70}"; fi
  if [[ -n "${ifs[$i]}" ]]; then
    # optional 6th column: only files that also match this ERE (e.g. a framework import)
    local -a in_scope=()
    mapfile -t in_scope < <(grep -rlE "${inc[@]}" -e "${ifs[$i]}" "$mirror" 2>/dev/null || true)
    [[ ${#in_scope[@]} -eq 0 ]] && return 0
    grep -HnE "${zf[@]}" "${ci[@]}" "${opt[@]}" -e "$re" -- "${in_scope[@]}" 2>/dev/null || true
    return 0
  fi
  grep -rnE "${zf[@]}" "${ci[@]}" "${opt[@]}" "${inc[@]}" -e "$re" "$mirror" 2>/dev/null || true
}

ban_hits=0
: > "$out"

case "$mode" in
  summary)
    for i in "${!labels[@]}"; do
      res="$(grep_pat "$i")"
      [[ -z "$res" ]] && continue
      n=$(printf '%s\n' "$res" | wc -l)
      nf=$(printf '%s\n' "$res" | cut -d: -f1 | sort -u | wc -l)
      [[ "${tiers[$i]}" == ban ]] && ban_hits=$((ban_hits + n))
      printf '%6d\t%5d\t%-5s\t%s\n' "$n" "$nf" "${tiers[$i]}" "${labels[$i]}" >> "$out"
    done
    printf '%6s\t%5s\t%-5s\t%s\n' LINES FILES TIER PATTERN
    sort -t$'\t' -k1,1nr "$out"
    total=$(awk -F'\t' '{s+=$1} END{print s+0}' "$out")
    echo "--"
    echo "total: $total matching lines ($ban_hits ban-tier) under ${roots[*]}"
    ;;
  files)
    for i in "${!labels[@]}"; do
      res="$(grep_pat "$i")"
      [[ -z "$res" ]] && continue
      printf '%s\n' "$res" | cut -d: -f1 >> "$out"
      [[ "${tiers[$i]}" == ban ]] && ban_hits=$((ban_hits + $(printf '%s\n' "$res" | wc -l)))
    done
    printf '%6s\t%s\n' HITS FILE
    sed "s|^$mirror/||" "$out" | sort | uniq -c | sort -k1,1nr | awk '{printf "%6d\t%s\n", $1, $2}'
    ;;
  hits)
    for i in "${!labels[@]}"; do
      [[ "$hits" != all && "${labels[$i],,}" != *"${hits,,}"* ]] && continue
      res="$(grep_pat "$i" -o | sed "s|^$mirror/||")"
      [[ -z "$res" ]] && continue
      [[ "${tiers[$i]}" == ban ]] && ban_hits=$((ban_hits + $(printf '%s\n' "$res" | wc -l)))
      echo "## [${tiers[$i]}] ${labels[$i]}"
      printf '%s\n' "$res" | awk '{ match($0, /:[0-9]+:/); k = substr($0, 1, RSTART + RLENGTH - 1) } !seen[k]++'
      echo
    done
    ;;
esac

[[ $fail -eq 1 && $ban_hits -gt 0 ]] && exit 1
exit 0
