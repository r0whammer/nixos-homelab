#!/usr/bin/env bash
set -euo pipefail
umask 077
fail() { echo "$*" >&2; exit 1; }
[[ $EUID == 0 ]] || fail "Run with sudo."
cd /etc/nixos
machine=/etc/homelab/machine.json
export PYTHONDONTWRITEBYTECODE=1
python3 scripts/machine.py "$machine"
check_member() {
  [[ $1 =~ ^[a-z][a-z0-9]{0,19}$ ]] || fail "Invalid member ID."
  jq -e --arg n "$1" '.members[$n]' "$machine" >/dev/null ||
    fail "Unknown active member."
}
lock_operations() {
  exec 9>/run/homelab-operation.lock
  flock -n 9 || fail "Another administrative operation is running."
}
