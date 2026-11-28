#!/usr/bin/env bash
# lab-down.sh — gracefully power off the direct-qemu lab guests, keeping disks.
#   ./lab-down.sh            # ACPI power-off of <prefix>-target and <prefix>-peer
#   FORCE=1 ./lab-down.sh    # hard-kill any guest that ignores the ACPI request
#
# Run this when you're done. Does NOT delete anything — the overlay disks
# survive; bring the lab back with ./lab-up.sh. Use ./destroy-vm.sh to remove
# a guest's disk too.
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
LAB_PREFIX="${LAB_PREFIX:-lab}"
CACHE_DIR="${LAB_CACHE:-$HOME/${LAB_PREFIX}-lab}"
TARGET="${TARGET_VM:-${LAB_PREFIX}-target}"
PEER="${PEER_VM:-${LAB_PREFIX}-peer}"

for VM in "$TARGET" "$PEER"; do
  PIDFILE="$CACHE_DIR/${VM}.pid"
  pid="$(cat "$PIDFILE" 2>/dev/null || true)"
  if [ -z "$pid" ] || ! kill -0 "$pid" 2>/dev/null; then
    echo "$VM not running"
    continue
  fi

  echo "requesting ACPI power-off of $VM ..."
  "$SCRIPT_DIR/qmp-send.sh" "$VM" system_powerdown >/dev/null 2>&1 || true

  echo "waiting up to 60s for graceful shutdown ..."
  for _ in $(seq 1 120); do kill -0 "$pid" 2>/dev/null || break; sleep 0.5; done

  if kill -0 "$pid" 2>/dev/null; then
    if [ "${FORCE:-0}" = "1" ]; then
      echo "forcing off $VM"; kill "$pid" 2>/dev/null || true; sleep 1; kill -9 "$pid" 2>/dev/null || true
    else
      echo "WARNING: $VM still running (guest ignored ACPI). Re-run with FORCE=1." >&2
    fi
  else
    echo "$VM is down"
  fi
done

echo
echo "note: if you run an observability stack (or any other container) on the host,"
echo "      it is separate from these guests — stop it however you started it."
