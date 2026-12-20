#!/usr/bin/env bash
# shellcheck source=scripts/restic-common.sh
source /etc/nixos/scripts/restic-common.sh
restic cat config >/dev/null
if [[ $scope == all ]]; then
  paths+=(/etc/homelab /etc/ssh/ssh_host_ed25519_key /etc/ssh/ssh_host_ed25519_key.pub)
  for member in $(jq -r '(.disabled // {})|keys[]' "$machine"); do
    for path in "/var/lib/hermes-$member" "/var/lib/webui-$member" "/var/lib/homelab/secrets/$member"; do
      if [[ -d $path ]]; then paths+=("$path"); fi
    done
    if [[ -d /var/lib/work-$member ]]; then
      paths+=("/var/lib/work-$member")
    fi
  done
fi
quiesce
restic backup --tag "$scope" --tag "$(git rev-parse HEAD)" "${paths[@]}"
