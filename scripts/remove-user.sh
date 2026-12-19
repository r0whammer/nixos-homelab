#!/usr/bin/env bash
# shellcheck source=scripts/common.sh
source /etc/nixos/scripts/common.sh
lock_operations
name=${1:?Use remove-user.sh MEMBER [--delete]}
check_member "$name"
python3 scripts/members.py disable "$name"
flock -u 9
bash scripts/deploy.sh --local
if [[ ${2:-} == --delete ]]; then
  lock_operations
  jq -e --arg n "$name" '.disabled[$n] and (.members[$n] == null)' "$machine" >/dev/null
  for service in "hermes-$name" "webui-$name"; do
    if systemctl is-active --quiet "$service"; then fail "Service still running."; fi
  done
  read -r -p "Type DELETE $name to permanently remove local data and credentials: " confirm
  [[ $confirm == "DELETE $name" ]] || fail "Disabled, data kept."
  rm -rf --one-file-system -- "/var/lib/hermes-$name" "/var/lib/webui-$name" "/var/lib/homelab/secrets/$name"
fi
