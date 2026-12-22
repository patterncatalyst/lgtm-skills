#!/usr/bin/env bash
# lgtm leak gate: a git pre-push hook that blocks a push whose new commits would
# publish something identifying the owner or their machine. It scans what the push
# adds, meaning commits the target remote does not already have: file contents and
# file names, Office file metadata and text, commit and tag messages, author, committer
# and tagger names, and the ref names being pushed. The scan is lgtm-host-scrub's
# host_ids.py, which covers:
#   - home paths and the layout of this home (~/Dev/<project> that exists here)
#   - the account name, hostname, CPU and laptop model, kernel build, MACs, UUIDs
#   - the owner's full name (GECOS), e.g. in a LICENSE line or a deck's author field
#   - private names listed in ~/.config/host-scrub/extra.txt (codenames, customers),
#     a file that lives outside every repository
#   - a pushed change to .host-scrub.toml, which could switch the scan off
# Hits are printed as path and category only, never the value.
#
#   pre-push-leak-gate.sh install [<repo-dir>]          install as the pre-push hook
#   pre-push-leak-gate.sh scan [<repo-dir>] [<remote>]  scan HEAD's commits that
#                                                       <remote> lacks (default: the
#                                                       upstream's remote, else origin)
#
# Installed as hooks/pre-push, the same file runs as the hook. Install it in every
# public repository; a private repo whose content may name internal projects does not
# need it. HOST_IDS overrides the scanner's path. A blocked push is fixed by rewriting
# the unpushed commits (git commit --amend, git rebase), never by bypassing the hook;
# `git push --no-verify` is the owner's call alone, for a hit they have read and judged
# a false positive (then record it in the repo's .host-scrub.toml [allow_match], which
# holds patterns for public values, not identifiers).
set -euo pipefail

MARKER="lgtm leak gate"

die() { echo "leak-gate: $*" >&2; exit 1; }

find_host_ids() {
  local c
  for c in "${HOST_IDS:-}" \
           "${CLAUDE_SKILLS_DIR:-$HOME/.claude/skills}/lgtm-host-scrub/scripts/host_ids.py"; do
    if [[ -n "$c" && -f "$c" ]]; then echo "$c"; return 0; fi
  done
  return 1
}

need_scanner() {
  command -v python3 >/dev/null || die "python3 is required; push blocked"
  python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' ||
    die "python3 3.11 or newer is required by host_ids.py; push blocked (install a newer python3, do not bypass the hook)"
  IDS="$(find_host_ids)" || die "host_ids.py not found (install lgtm-host-scrub, or set HOST_IDS); push blocked"
}

# The revisions a push to <remote> adds. A configured remote name excludes only that
# remote's tracking refs: a commit fetched from another remote (a private mirror, a
# fork) is still new to this one. A URL has no tracking refs, so the whole ancestry of
# the pushed object is scanned.
range_for() {  # <repo-top> <remote> <sha>
  if [[ "$2" =~ ^[A-Za-z0-9._-]+$ ]] && git -C "$1" remote get-url -- "$2" >/dev/null 2>&1; then
    echo "$3 --not --remotes=$2"
  else
    echo "$3"
  fi
}

scan() {  # <repo-top> <revs> [<ref-name>...]
  local top=$1 revs=$2 ref
  local args=(history --repo "$top" --range "$revs")
  shift 2
  for ref in "$@"; do args+=(--ref-name "$ref"); done
  if ! python3 "$IDS" "${args[@]}"; then
    cat >&2 <<'EOF'

leak-gate: push blocked. The commits above would publish identifying details.
  - Files: fix them (host_ids.py scrub rewrites most), then rewrite the unpushed
    commits (git commit --amend, or git rebase -i onto the remote branch).
  - <author and committer names> or <tagger names>: set the public identity
    (git config user.name "<brand>"), then git commit --amend --reset-author, or
    git rebase -r <base> --exec 'git commit --amend --no-edit --reset-author'.
  - <file paths> or <ref names>: rename the file or the branch or tag.
  - config-change: review .host-scrub.toml; the owner may push once with
    HOST_SCRUB_CONFIG_OK=1.
EOF
    return 1
  fi
}

if [[ "$(basename -- "$0")" == pre-push ]]; then
  # Run by git: $1 is the remote name or URL, $2 the URL, and stdin lists
  # "<local-ref> <local-sha> <remote-ref> <remote-sha>" for each pushed ref.
  need_scanner
  top="$(git rev-parse --show-toplevel)"
  zero="0000000000000000000000000000000000000000"
  rc=0
  while read -r lref lsha rref _rsha; do
    [[ -n "${lsha:-}" && "$lsha" != "$zero" ]] || continue   # a deletion adds nothing
    [[ "$lsha" =~ ^[0-9a-f]{40,64}$ ]] || die "unexpected object name on stdin"
    scan "$top" "$(range_for "$top" "${1:-}" "$lsha")" "$lref" "$rref" || rc=1
  done
  exit "$rc"
fi

case "${1:-}" in
install)
  top="$(git -C "${2:-.}" rev-parse --show-toplevel)" || die "${2:-.} is not a git work tree"
  hooks="$(git -C "$top" rev-parse --git-path hooks)"
  [[ "$hooks" = /* ]] || hooks="$top/$hooks"
  if [[ -n "$(git -C "$top" config core.hooksPath || true)" ]]; then
    echo "leak-gate: note: core.hooksPath is set; installing into $hooks, which may be shared with other repositories" >&2
  fi
  dst="$hooks/pre-push"
  [[ ! -L "$dst" ]] || die "$dst is a symlink; replace it by hand"
  if [[ -e "$dst" ]] && ! grep -q "$MARKER" "$dst"; then
    die "$dst exists and is not the leak gate; merge the two hooks by hand"
  fi
  mkdir -p "$hooks"
  tmp="$(mktemp "$hooks/.pre-push.XXXXXX")"
  cp "$0" "$tmp"
  chmod 755 "$tmp"
  mv -f "$tmp" "$dst"
  find_host_ids >/dev/null || echo "leak-gate: warning: host_ids.py not found yet; pushes stay blocked until lgtm-host-scrub is installed" >&2
  echo "leak-gate: installed $dst"
  ;;
scan)
  need_scanner
  top="$(git -C "${2:-.}" rev-parse --show-toplevel)" || die "${2:-.} is not a git work tree"
  remote="${3:-}"
  if [[ -z "$remote" ]]; then
    upstream="$(git -C "$top" rev-parse --abbrev-ref --symbolic-full-name '@{u}' 2>/dev/null || true)"
    remote="${upstream%%/*}"
    [[ -n "$remote" ]] || remote=origin
  fi
  scan "$top" "$(range_for "$top" "$remote" "$(git -C "$top" rev-parse HEAD)")"
  ;;
*)
  die "usage: $0 install [<repo-dir>] | scan [<repo-dir>] [<remote>]"
  ;;
esac
