#!/usr/bin/env bash
# shellcheck source=scripts/common.sh
source /etc/nixos/scripts/common.sh
lock_operations
check_member "${1:?Use password.sh MEMBER}"
python3 scripts/account.py "$1"
systemctl restart "hermes-$1"
bash scripts/healthcheck.sh
echo "Sign in as $1"
