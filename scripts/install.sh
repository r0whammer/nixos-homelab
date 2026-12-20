#!/usr/bin/env bash
set -euo pipefail
umask 077
die() { echo "Installer: $*" >&2; exit 1; }
[[ $EUID == 0 ]] || die "Run with sudo bash."
[[ $(uname -m) == x86_64 ]] || die "Use the x86_64 ISO."
grep -qx 'ID=nixos' /etc/os-release || die "Boot the NixOS minimal ISO."
[[ -d /sys/firmware/efi/efivars ]] || die "Legacy boot detected. Reboot the USB in UEFI mode."
[[ $(findmnt -n -o FSTYPE -M /iso) == iso9660 ]] || die "Expected a mounted official ISO at /iso."
command -v nixos-install >/dev/null || die "Missing nixos-install on the live system."
exec </dev/tty
export NIX_CONFIG="experimental-features = nix-command flakes
download-attempts = 6"
repo=${HOMELAB_REPO:-r0whammer/nixos-homelab}
rev=${HOMELAB_REV:-main}
[[ $repo =~ ^[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+$ ]] || die "Invalid GitHub owner/repo."
[[ $rev == main || $rev =~ ^[0-9a-f]{40}$ ]] || die "Use main or a full commit hash."
getent ahosts github.com >/dev/null || die "DNS unavailable. Connect using sudo nmtui."
base=github:NixOS/nixpkgs/458eea23fac6699754aa45b16e705cbb3ce75ef3
if [[ ${1:-} == --diagnose ]]; then
  # Read-only look at an installed server that never came online. Nothing is written.
  part=/dev/disk/by-partlabel/disk-system-root
  [[ -e $part ]] || die "No installed server disk found ($part)."
  work=$(mktemp -d /run/homelab-diagnose.XXXXXXXX)
  trap 'umount "$work/root" 2>/dev/null || true; rm -rf -- "$work"' EXIT
  mkdir "$work/root"
  mount -o ro,noload "$part" "$work/root"
  curl -fsSL --retry 4 "https://raw.githubusercontent.com/$repo/$rev/scripts/netcheck.sh" -o "$work/netcheck.sh"
  nix shell "$base#ethtool" "$base#jq" "$base#iproute2" -c bash "$work/netcheck.sh" --root "$work/root"
  echo
  echo "Diagnosis finished. Take a photo of this screen. Nothing on the disk was changed."
  exit 0
fi
curl -fsSL --retry 4 --retry-all-errors --connect-timeout 15 https://cache.nixos.org/nix-cache-info >/dev/null ||
  die "Check Internet connectivity and system clock."
work=$(mktemp -d /run/homelab.XXXXXXXX)
trap 'rm -rf -- "$work"' EXIT
# Pin bootstrap tools even before Git is available.
# shellcheck disable=SC2016
nix shell "$base#git" "$base#python3" "$base#ethtool" "$base#pciutils" "$base#mkpasswd" -c bash -euc '
  cd "$1"
  git init -q repo
  cd repo
  git remote add origin "https://github.com/$2.git"
  for delay in 2 5 10; do
    if git fetch --depth=1 origin "$3"; then break; fi
    sleep "$delay"
  done
  git checkout -q --detach FETCH_HEAD
  [[ $3 == main || $(git rev-parse HEAD) == "$3" ]]
  shift 3
  python3 -B scripts/provision.py "$@"
' bootstrap "$work" "$repo" "$rev" "$@"
