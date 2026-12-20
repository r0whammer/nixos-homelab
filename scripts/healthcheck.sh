#!/usr/bin/env bash
# shellcheck source=scripts/common.sh
source /etc/nixos/scripts/common.sh
systemctl is-active --quiet sshd
systemctl is-active --quiet caddy
systemctl is-active --quiet systemd-networkd
systemctl is-active --quiet nftables
systemctl is-active --quiet household
for _ in {1..10}; do [[ -S /run/household/requests.sock ]] && break; sleep 1; done
[[ -S /run/household/requests.sock ]] || fail "Missing household socket."
sshd -T -f /etc/ssh/sshd_config | grep -ix 'passwordauthentication no'
[[ $(df --output=pcent / | tail -1 | tr -dc 0-9) -lt 90 ]] || fail "Root filesystem >=90% full."
ip -br address show lan0
if ! ip -4 -o addr show dev lan0 scope global | grep -q 'inet '; then
  # Running on the Wi-Fi fallback is degraded, not a reason to roll back a deployment.
  ip -4 -o addr show dev wifi0 scope global 2>/dev/null | grep -q 'inet ' ||
    fail "No wired or Wi-Fi IPv4 address. Run sudo netcheck."
  echo "WARNING: Ethernet has no address; the server is on the Wi-Fi fallback. Check the cable and run sudo netcheck." >&2
fi
for name in $(jq -r '.members|keys[]' "$machine"); do
  systemctl is-active --quiet "hermes-$name"
done
python3 "$(dirname "$0")/probe.py"
echo "Local checks passed. Verify access from another LAN device."
