#!/usr/bin/env bash
# shellcheck source=scripts/common.sh
source /etc/nixos/scripts/common.sh
systemctl is-active --quiet sshd
systemctl is-active --quiet caddy
systemctl is-active --quiet systemd-networkd
systemctl is-active --quiet nftables
sshd -T -f /etc/ssh/sshd_config | grep -ix 'passwordauthentication no'
[[ $(df --output=pcent / | tail -1 | tr -dc 0-9) -lt 90 ]] || fail "Root filesystem >=90% full."
ip -br address show lan0
ip -4 -o addr show dev lan0 scope global | grep -q 'inet ' || fail "No wired IPv4 address yet. Check networkctl status lan0."
for name in $(jq -r '.members|keys[]' "$machine"); do
  systemctl is-active --quiet "hermes-$name"
  systemctl is-active --quiet "webui-$name"
done
python3 scripts/probe.py
echo "Local checks passed. Verify access from another LAN device."
