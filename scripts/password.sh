#!/usr/bin/env bash
# shellcheck source=scripts/common.sh
source /etc/nixos/scripts/common.sh
lock_operations
check_member "${1:?Use password.sh MEMBER}"
python3 scripts/account.py "$1"
