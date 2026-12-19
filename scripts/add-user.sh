#!/usr/bin/env bash
# shellcheck source=scripts/common.sh
source /etc/nixos/scripts/common.sh
lock_operations
name=${1:?Use add-user.sh MEMBER}
python3 scripts/members.py add "$name"
flock -u 9
bash scripts/deploy.sh --local
bash scripts/password.sh "$name"
echo "Add a DNS record for $name.$(jq -r .domain "$machine") pointing to this server."
