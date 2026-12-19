#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
for script in scripts/*.sh; do bash -n "$script"; done
shellcheck -x scripts/*.sh
python3 -B -m unittest discover -s tests -v
find hosts modules tests -name '*.nix' -exec nixfmt --check flake.nix {} +
statix check .
deadnix --fail .
gitleaks dir . --redact --no-banner
if git rev-parse --verify HEAD >/dev/null 2>&1; then gitleaks git . --redact --no-banner; fi
