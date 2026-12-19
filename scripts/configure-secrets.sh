#!/usr/bin/env bash
# shellcheck source=scripts/common.sh
source /etc/nixos/scripts/common.sh
lock_operations
check_member "${1:?Use configure-secrets.sh MEMBER [provider|api|signing]}"
python3 scripts/credentials.py "$@"
systemctl restart "hermes-$1.service" "webui-$1.service"
bash scripts/healthcheck.sh
