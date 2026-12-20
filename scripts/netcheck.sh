#!/usr/bin/env bash
# Network report. On the server: sudo netcheck
# From the install USB: install.sh --diagnose mounts the installed disk and runs
# this with --root, reading that system's saved logs and settings.
set -euo pipefail
root=/
if [[ ${1:-} == --root ]]; then
  root=${2:?Use --root DIR}
fi
offline=false
[[ $root != / ]] && offline=true
machine=$root/etc/homelab/machine.json
section() { printf '\n== %s\n' "$1"; }

section "Expected hardware (from install)"
if [[ -r $machine ]]; then
  expected=$(jq -r '.mac' "$machine")
  wifi=$(jq -r '.wifi.mac // empty' "$machine")
  echo "Ethernet MAC: $expected"
  echo "Wi-Fi fallback: $(jq -r 'if .wifi then "\(.wifi.ssid) on \(.wifi.mac)" else "not configured" end' "$machine")"
  jq -r '.additionalLans[]? | "Additional LAN: \(.cidr) HTTPS\(if .ssh then " and SSH" else "" end)"' "$machine"
  echo "Trusted LAN: $(jq -r '.trusted4' "$machine")"
else
  expected=
  wifi=
  echo "Missing $machine"
fi

section "Network devices on this boot$($offline && echo " (install USB)")"
found=false
for nic in /sys/class/net/*; do
  name=${nic##*/}
  [[ -e $nic/device ]] || continue
  permanent=$(ethtool -P "$name" 2>/dev/null | grep -oE '([0-9a-f]{2}:){5}[0-9a-f]{2}' || true)
  driver=none
  [[ -e $nic/device/driver ]] && driver=$(basename "$(readlink -f "$nic/device/driver")")
  if $offline && [[ ! -e $nic/wireless ]]; then
    # Bring a wired port up briefly so the cable can be tested from the USB.
    ip link set dev "$name" up 2>/dev/null || true
    sleep 3
  fi
  carrier=$(cat "$nic/carrier" 2>/dev/null || echo 0)
  speed=$(cat "$nic/speed" 2>/dev/null || true)
  tag=
  [[ -n $expected && $permanent == "$expected" ]] && tag="  <- expected Ethernet" && found=true
  [[ -n $wifi && $permanent == "$wifi" ]] && tag="  <- expected Wi-Fi"
  echo "$name  mac $permanent  driver $driver  cable $([[ $carrier == 1 ]] && echo connected || echo none)${speed:+  ${speed}Mb/s}$tag"
done
if [[ -n $expected ]] && ! $found; then
  echo "WARNING: no device has the expected Ethernet MAC $expected. The controller, driver or MAC changed."
fi

section "SSH access"
# Follow /etc symlinks inside the inspected root, not the running system.
resolve() {
  local path=$1 hops=0 next
  while [[ -L $path && $hops -lt 10 ]]; do
    next=$(readlink "$path")
    if [[ $next == /* ]]; then path=$root$next; else path=$(dirname "$path")/$next; fi
    hops=$((hops + 1))
  done
  printf '%s\n' "$path"
}
config=$(resolve "$root/etc/ssh/sshd_config")
if [[ -r $config ]]; then
  echo "Allowed SSH user: $(grep -i '^AllowUsers' "$config" | cut -d' ' -f2- || echo unknown)"
else
  echo "No sshd_config yet. The installed system may never have booted."
fi
for keys in "$root"/etc/ssh/authorized_keys.d/*; do
  [[ -e $keys && $keys != *.uid && $keys != *.gid && $keys != *.mode ]] || continue
  echo "Keys for ${keys##*/}:"
  ssh-keygen -lf "$(resolve "$keys")" 2>/dev/null | sed 's/^/  /' || echo "  unreadable"
done
host=$root/etc/ssh/ssh_host_ed25519_key.pub
[[ -r $host ]] && echo "Server host key: $(ssh-keygen -lf "$host" | cut -d' ' -f2)"

if ! $offline; then
  section "Addresses and routes"
  ip -br address
  ip route
  section "networkd"
  networkctl list --no-pager || true
fi

section "Network log, $($offline && echo "last boot of the installed system" || echo "this boot")"
journal=(journalctl --no-pager -o short-monotonic)
if $offline; then
  journal+=(--directory "$root/var/log/journal" -b -0)
else
  journal+=(-b)
fi
"${journal[@]}" -u systemd-networkd -u systemd-udevd -u wpa_supplicant-wifi0 -n 40 2>&1 |
  grep -vE 'Hint: You are currently not seeing' || echo "No network log found."
section "Kernel link messages"
"${journal[@]}" -k -n 400 2>&1 | grep -iE 'link (is )?(up|down)|renamed|firmware|lan0|wifi0|r8169|igc|e1000|carrier' |
  tail -n 15 || echo "No kernel link messages."
