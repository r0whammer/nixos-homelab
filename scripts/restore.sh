#!/usr/bin/env bash
# shellcheck source=scripts/restic-common.sh
source /etc/nixos/scripts/restic-common.sh
snapshot=${2:?Use restore.sh all|MEMBER SNAPSHOT_ID}
[[ $snapshot =~ ^[a-f0-9]{8,64}$ ]] || fail "Use an explicit snapshot ID."
stage=$(mktemp -d /var/lib/homelab/restore.XXXXXXXX)
echo "Restoring to $stage. The previous state will be retained there."
restic restore "$snapshot" --verify --target "$stage"
for path in "${paths[@]}"; do
  # Older snapshots may predate personal workspaces.
  if [[ ( $path == /var/lib/work-* || $path == /var/lib/homelab-shared-files ) && ! -e $stage$path ]]; then
    continue
  fi
  [[ -d $stage$path && ! -L $stage$path ]] || fail "Missing $path in snapshot. Check active roster."
done
if [[ $scope == all ]]; then
  saved=$stage/etc/homelab/machine.json
  [[ -f $saved ]] && [[ $(jq -Sc .members "$saved") == "$(jq -Sc .members "$machine")" ]] ||
    fail "Reconcile member names and slots first. See recovery guide."
fi
read -r -p "Type RESTORE $scope to replace active application state: " confirm
[[ $confirm == "RESTORE $scope" ]] || fail "Cancelled."
quiesce
trap - EXIT
for path in "${paths[@]}"; do
  if [[ ( $path == /var/lib/work-* || $path == /var/lib/homelab-shared-files ) && ! -e $stage$path ]]; then
    continue
  fi
  mkdir -p "$stage/previous$(dirname "$path")"
  if [[ -e $path ]]; then mv -- "$path" "$stage/previous$path"; fi
  mv -- "$stage$path" "$path"
done
for u in "${units[@]}"; do
  user=${u%.service}
  user=${user%.socket}
  chown -hR "$user:$user" "/var/lib/$user"
done
systemctl start "${units[@]}"
bash scripts/healthcheck.sh
