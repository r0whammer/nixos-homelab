# <img src="assets/icon.svg" width="42" height="42" alt=""> Hermes home server

Run a private, persistent AI assistant for each family member on one headless x86_64 NixOS 26.11 machine. Phones and computers use HTTPS on the trusted LAN. Each person has a separate Hermes Webapp, session database, workspace, memory, API key and service identities. Hosted models receive conversation content.

```mermaid
flowchart LR
  LAN[Trusted LAN] -->|443| C[Caddy internal TLS]
  C -->|hermes.home.arpa| HA[Hermes A]
  C -->|sam.hermes.home.arpa| HB[Hermes B]
  HA & HB -->|HTTPS| P[Model provider]
  LAN -->|22 key only| SSH[Admin]
```

## Install over Wi-Fi

Bring a UEFI desktop, an unused internal SATA/SAS/NVMe disk of at least 64 GiB, a supported PCI Ethernet controller, the [official minimal ISO](https://nixos.org/download/), monitor, keyboard and Wi-Fi. Put the administrator SSH public key on GitHub before you start. The installer offers numbered choices and uses the default GitHub user `r0whammer`. Confirm the permanent LAN it suggests. A provider, model ID and key can wait. Allow substantial time and bandwidth for the first Nix build. The target is unencrypted.

Publish the reviewed repository at `r0whammer/nixos-homelab` on `main` first. Boot the USB in UEFI mode, run `sudo nmtui`, connect to Wi-Fi, and leave Ethernet unplugged. [Installation](docs/installation.md) covers media preparation, a commit-pinned command, dry-run, retries and relocation.

```bash
curl -fsSL https://raw.githubusercontent.com/r0whammer/nixos-homelab/main/scripts/install.sh -o /tmp/install.sh && sudo bash /tmp/install.sh
```

**The final ERASE confirmation destroys the selected disk.** Save the SSH host fingerprint and Ethernet MAC. Keep the Wi-Fi fallback and console login choices unless you have a reason not to. Choose power off, remove the USB, move to the utility room, connect Ethernet and power, and boot headless. Wi-Fi settings stay on the ISO.

## First boot and login

1. Find the wired MAC in UniFi, reserve the lease and create the local record `hermes.home.arpa`. Use the IP while DNS propagates. Verify the saved host fingerprint before accepting.
2. From a trusted laptop, replace `SERVER_IP` and run the commands below. The password command enables native Hermes login as `trent`.

```bash
ssh trent@SERVER_IP
sudo bash /etc/nixos/scripts/healthcheck.sh
sudo bash /etc/nixos/scripts/password.sh trent
# If deferred
sudo bash /etc/nixos/scripts/configure-secrets.sh trent   # pick ChatGPT subscription to sign in without API billing
```

3. [Copy and trust only the public CA certificate](docs/networking.md). Sign in at **https://hermes.home.arpa**. Before DNS is ready, use the [temporary hosts entry](docs/networking.md#before-dns) on the administrator's computer.
4. Run `sudo bash /etc/nixos/scripts/add-user.sh sam`, confirm the deployment from a second SSH session, and add DNS for `sam.hermes.home.arpa`. Give Sam that URL and the login `sam` privately. [Family access](docs/family-access.md) covers additional devices, resets and removal.

## Shared household requests

Ask Hermes to check for conflicting daily on/off schedules before sharing a proposal. Read the [household guide](docs/household.md) for examples, privacy limits and administrator review. The Home Assistant connector is disabled until migration.

## Operations

```bash
sudo journalctl -u hermes-trent -u caddy -b
sudo systemctl restart hermes-trent
sudo bash /etc/nixos/scripts/backup.sh            # after restic setup
sudo bash /etc/nixos/scripts/deploy.sh            # reviewed fast-forward from main
sudo bash /etc/nixos/scripts/healthcheck.sh
```

Read [architecture and upstream references](docs/architecture.md), [administration and testing](docs/administration.md), [security boundaries](docs/security.md), [secrets](docs/secrets.md), [backup and recovery](docs/backup-and-recovery.md) and [troubleshooting](docs/troubleshooting.md). The bare repository evaluates a fictitious two-user machine. Always deploy through the scripts so the real disk, network and keys are included.
