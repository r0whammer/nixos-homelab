# Operating the appliance

Use an interactive terminal. The checkout is owned by root. Local scripts assume the installed paths. For SSH, generate keys on the client, never on the server's behalf.

```bash
ssh-keygen -t ed25519 -a 64 -f ~/.ssh/id_ed25519
# Then add ~/.ssh/id_ed25519.pub to https://github.com/settings/keys
# Alternative for a compatible hardware authenticator
ssh-keygen -t ed25519-sk
ssh-keygen -lf ~/.ssh/id_ed25519.pub
ssh admin@hermes.home.arpa
sudo bash /etc/nixos/scripts/healthcheck.sh
sudo systemctl --failed
sudo journalctl -b -u sshd -u caddy -u hermes-trent
sudo systemctl restart hermes-trent
sudo smartctl --scan-open
df -h / /boot
```

To add administrator keys run `sudoedit /etc/homelab/machine.json`, append each verified public key as a separate string in `keys` with only the type and base64 fields, then run `sudo bash /etc/nixos/scripts/deploy.sh --local`. Test in another terminal before removing an old key. Home-directory authorized_keys files are ignored.

## Change and deploy

Edit, review, commit and push from the development computer. Make an encrypted backup before upgrades. On the host run one of these commands.

```bash
sudo bash /etc/nixos/scripts/deploy.sh
sudo bash /etc/nixos/scripts/deploy.sh FULL_REVIEWED_COMMIT
sudo bash /etc/nixos/scripts/deploy.sh --local
```

Default deploy fetches main, checks fast-forward ancestry and refuses dirty checkouts. A hash selects an explicit descendant. Local deploy uses the current commit and makes no Git fetch. A temporary source tree includes the non-secret machine files. After flake evaluation and build, the script arms a ten-minute independent rollback timer, tests activation, and runs local health probes. Open a **new SSH connection** and verify `sudo -n true` before typing `KEEP`. A failed test attempts to reactivate the previous system. A lost connection during the test leaves the timer to restore the running system. Do not start another deployment before an outstanding timer has settled. Keep local machine edits under review, as they survive a system rollback.

To intentionally refresh dependencies on a clean Linux development checkout use `bash scripts/update.sh hermes`, `bash scripts/update.sh nixpkgs` or `bash scripts/update.sh` for everything. Review flake.lock and rerun tests. When changing nixpkgs, synchronize the bootstrap revision in install.sh. Preserve the stateVersion across release updates unless following a specific migration procedure. Nothing automatically upgrades or reboots the server.

## Rollback

```bash
sudo nix-env --profile /nix/var/nix/profiles/system --list-generations
sudo nixos-rebuild switch --rollback
sudo bash /etc/nixos/scripts/healthcheck.sh
```

You can also select an older generation in systemd-boot with a keyboard and monitor. A generation contains the OS and service definitions. It does **not** restore a previous database, keys, checkout, DNS or member roster. Revert bad public changes in a new commit, reconcile local files, and use [restic recovery](backup-and-recovery.md) for incompatible database migrations. Older generations can reinstate old keys and removed members. Eight boot entries are configured, subject to available generations and weekly garbage collection of generations older than 30 days.

## Verify a checkout

Use x86_64 Linux and Nix with nix-command and flakes enabled. A fresh application build downloads several GiB and compiles large web assets. Allow ample RAM, swap and disk. No provider account is used in these checks.

```bash
nix develop -c bash scripts/check.sh
nix flake check --no-update-lock-file
nix build --no-link .#provision .#system
agent=$(nix build --no-link --print-out-paths .#agent)/bin/hermes
python3 -B tests/runtime.py "$agent"
python3 -B tests/chat.py "$agent"
nix build -L --no-link .#vm
```

The VM test uses a synthetic management link and a disposable disk. A KVM-capable builder is preferred. To try software emulation use `driver=$(nix build --no-link --print-out-paths .#vm.driver)` then `(cd "$(mktemp -d)" && "$driver/bin/nixos-test-driver")`. CI runs the VM when the builder advertises KVM. Also test the live installer with `--dry-run` and a spare UEFI machine. Never run the Disko program on a development host.

The Hermes wrapper takes its release version from the locked upstream pyproject.toml. Check the version returned by /api/status after upgrades. A 0.0.0 stamp can cause mobile clients to reject a working gateway. After changing the Hermes lock, rerun `tests/chat.py` and refresh `modules/services/gateway_policy.py` from the pinned gateway methods before deploying. A new method stays disabled until it is classified.

After enabling `pascalInference`, reboot once so Nouveau unloads. Then confirm `nvidia-smi` and, after a local prompt, `ollama ps` showing GPU placement. Ollama waits for the NVIDIA driver at startup. Personal file tools use `/workspace`, which is the member's `/var/lib/work-MEMBER` directory.

## Separate SSH and personal identities

The optional `sshAdmin` machine setting selects the existing Linux administrator for SSH, console access and sudo. If unset, it defaults to `admin` (the primary Hermes member ID). On this server SSH remains `admin`, while the personal assistant, its slot 1 service, permission records and credential directory use `trent`. Keep `primaryLogin` set to `trent` to retain the landing page and subdomain. The disabled slot 4 is reserved as `retired4`. Do not reactivate that placeholder. The recovery copy under /var/lib/homelab/identity-backup is private to root. Rolling back to a generation before this rename also requires restoring the matching machine file, household database, service data and credentials while those services are stopped.

## Assistant orientation

The managed [home guide](../modules/services/household/home_guide.py) supplies the role, local tools, sharing rules, privacy limits and project workflow in Hermes' environment hints. The launcher selects only public account settings. Change the guide in the repository and redeploy. A per-account digest in `.family-guide-version` requests a native prompt refresh on the next turn when the rendered guide changes. Existing chat history and pinned tool lists stay intact. Start a new chat if an older session lacks a recently added tool. The guide is descriptive. Enforcement remains in the gateway, service mounts, household database and review service.
