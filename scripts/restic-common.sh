#!/usr/bin/env bash
# shellcheck source=scripts/common.sh
source /etc/nixos/scripts/common.sh
lock_operations
export RESTIC_REPOSITORY_FILE=/var/lib/homelab/restic/repository
export RESTIC_PASSWORD_FILE=/var/lib/homelab/restic/password
[[ -s $RESTIC_PASSWORD_FILE && -s $RESTIC_REPOSITORY_FILE ]] || fail "Configure restic first (docs/backup-and-recovery.md)."
scope=${1:-all}
paths=()
units=()
collect() {
  paths+=("/var/lib/hermes-$1" "/var/lib/homelab/secrets/$1")
  units+=("hermes-$1.service")
  if [[ -d /var/lib/work-$1 ]]; then
    paths+=("/var/lib/work-$1")
    units+=("work-$1.socket")
  fi
}
if [[ $scope == all ]]; then
  for member in $(jq -r '.members|keys[]' "$machine"); do collect "$member"; done
  paths+=(/var/lib/caddy /var/lib/household /var/lib/homelab-shared-files)
  units+=(caddy.service household.service)
else
  check_member "$scope"
  collect "$scope"
fi
quiesce() {
  restart=()
  for u in "${units[@]}"; do
    if systemctl is-active --quiet "$u"; then restart+=("$u"); fi
  done
  trap 'if (( ${#restart[@]} )); then systemctl start "${restart[@]}"; fi' EXIT
  systemctl stop "${units[@]}"
}
