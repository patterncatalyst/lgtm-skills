#!/usr/bin/env bash
# lab-up.sh — (re)start the direct-qemu lab guests and wait until ssh answers.
#   export LAB_PREFIX=myproject
#   ./lab-up.sh
#
# For each of <prefix>-target and <prefix>-peer: if its qemu is already
# running, does nothing but wait for ssh. If it was shut down (./lab-down.sh),
# relaunches it on its existing overlay disk (state preserved) via
# provision-vm.sh RELAUNCH=1. If it was never provisioned, says so and skips it.
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
LAB_PREFIX="${LAB_PREFIX:-lab}"
CACHE_DIR="${LAB_CACHE:-$HOME/${LAB_PREFIX}-lab}"
TARGET="${TARGET_VM:-${LAB_PREFIX}-target}"
PEER="${PEER_VM:-${LAB_PREFIX}-peer}"

for VM in "$TARGET" "$PEER"; do
  PIDFILE="$CACHE_DIR/${VM}.pid"
  OVERLAY="$CACHE_DIR/${VM}.qcow2"
  pid="$(cat "$PIDFILE" 2>/dev/null || true)"
  if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
    echo "$VM already running (pid $pid)"
  elif [ -f "$OVERLAY" ]; then
    echo "relaunching $VM on its existing disk ..."
    RELAUNCH=1 "$SCRIPT_DIR/provision-vm.sh" "$VM"
  else
    echo "$VM not provisioned (skipping) — run: $SCRIPT_DIR/provision-vm.sh $VM" >&2
  fi
done

echo "waiting for ssh ..." >&2
for VM in "$TARGET" "$PEER"; do
  [ -f "$CACHE_DIR/${VM}.qcow2" ] || continue
  if "$SCRIPT_DIR/lab-ssh.sh" "$VM" --wait; then echo "$VM: $SCRIPT_DIR/lab-ssh.sh $VM"; fi
done
