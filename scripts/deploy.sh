#!/usr/bin/env bash
# shellcheck source=scripts/common.sh
source /etc/nixos/scripts/common.sh
lock_operations
[[ -z $(git status --porcelain --untracked-files=all) ]] || fail "Checkout is dirty. Resolve local changes first."
old=$(git rev-parse HEAD)
target=$old
case "${1:-main}" in
  --local) ;;
  *)
    ref=${1:-main}
    [[ $ref == main || $ref =~ ^[a-f0-9]{40}$ ]] || fail "Use main, a full commit or --local."
    args=()
    if [[ $(git rev-parse --is-shallow-repository) == true ]]; then args+=(--unshallow); fi
    git fetch --no-tags "${args[@]}" origin "$ref"
    target=$(git rev-parse 'FETCH_HEAD^{commit}')
    git merge-base --is-ancestor "$old" "$target" || fail "Refusing a non-fast-forward deployment."
    ;;
esac
work=$(mktemp -d /var/tmp/homelab.XXXXXXXX)
trap 'rm -rf -- "$work"' EXIT
git archive "$target" | tar -x -C "$work"
mkdir "$work/local"
cp "$machine" /etc/homelab/hardware-configuration.nix "$work/local/"
flake=path:$work
# Building evaluates the full system. Avoid `flake check --no-build`: its read-only store
# cannot evaluate upstream filtered sources that are read during evaluation.
new=$(nix build --no-link --no-update-lock-file --print-out-paths "$flake#system")
previous=$(readlink -f /run/current-system)
profile=/nix/var/nix/profiles/system
# An independent timer survives SSH loss. Test first and only persist after health checks.
unit=homelab-rollback-$$
systemd-run --unit="$unit" --on-active=10m "$previous/bin/switch-to-configuration" test
rollback() {
  trap - ERR
  echo "Restoring previous system. Check application database compatibility." >&2
  nix-env --profile "$profile" --set "$previous"
  "$previous/bin/switch-to-configuration" switch
  git checkout --detach "$old"
  systemctl stop "$unit.timer"
  exit 1
}
trap rollback ERR
"$new/bin/switch-to-configuration" test
bash "$work/scripts/healthcheck.sh"
if [[ -n ${SSH_CONNECTION:-} || -t 0 ]]; then
  read -r -t 150 -p 'Verify a second SSH login, then type KEEP within 150 seconds: ' answer
  [[ $answer == KEEP ]] || rollback
fi
systemctl is-active --quiet "$unit.timer"
nix-env --profile "$profile" --set "$new"
"$new/bin/switch-to-configuration" switch
git checkout --detach "$target"
systemctl stop "$unit.timer"
trap - ERR
echo "Activated $target. Previous system $previous"
