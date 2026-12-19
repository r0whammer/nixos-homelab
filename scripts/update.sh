#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
[[ -z $(git status --porcelain) ]] || { echo "Use a clean development checkout."; exit 1; }
nix flake update "$@"
nix flake check --no-update-lock-file
nix build --no-link .#system
git diff -- flake.lock
echo "Review, commit and publish the lock change separately."
