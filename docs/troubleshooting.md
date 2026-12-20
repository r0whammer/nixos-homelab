# Troubleshooting and ISO recovery

## Installation and cold boot

- Missing Wi-Fi on the ISO? Check `nmcli device status`, `rfkill list`, `lspci -nnk`, `lsusb` and `sudo dmesg | grep -i firmware`. Unblock the radio, use a newer minimal ISO or use USB tethering. The installer offers to reuse the ISO's WPA2/WPA3-personal Wi-Fi as a fallback for the installed system and never imports other profile types.
- No PCI Ethernet interface? Check firmware onboard LAN, `lspci -nnk -d ::0200`, `ip -br link`, `sudo ethtool -i INTERFACE` and `sudo ethtool -P INTERFACE`. A missing driver requires a supported kernel/module or another NIC. The installer deliberately stops before erasure if it cannot identify a PCI wired controller.
- No UniFi lease? Confirm power, link lights, cable, switch port VLAN and DHCP pool. Search by permanent MAC, including offline clients. A static host might have no lease. Check the boot order and remove the USB. Attach a monitor if POST stalls, disable keyboard-error halts, and check systemd-boot. Hold Space during boot and try a previous generation.
- Server never appears on the network? Read the addresses on its login screen. Log in at the console and run `sudo netcheck`, or boot the USB and run `sudo bash /tmp/install.sh --diagnose` for a read-only report from the installed disk. A warning that no device has the expected Ethernet MAC means the NIC or driver changed. `cable none` points to the cable or switch port.
- Link or DHCP failure with existing SSH access? Use `networkctl status lan0`, `ip -br addr`, `ip route`, `sudo ethtool lan0`, `sudo journalctl -b -u systemd-networkd` and `sudo networkctl renew lan0`. Compare permanent MAC with machine.json. A missing lan0 may indicate a replaced controller, wrong MAC or driver failure.

## Access

- SSH timeout usually means routing, a firewall or wrong address. Check the client source address against the permanent CIDRs, VLAN policy and `sudo nft list ruleset`. Try the reserved IPv4 address directly. Refused connections call for `sudo systemctl status sshd` and `sudo ss -lntp`. A changed host key requires independent verification.
- Authentication failure? Try `ssh -vv -o IdentitiesOnly=yes -i ~/.ssh/id_ed25519 admin@SERVER_IP`. Check the admin name, the key fingerprint, hardware authenticator touch and `sudo journalctl -u sshd -b`. Password and root login are intentionally unavailable.
- DNS failure? Compare `nslookup hermes.home.arpa` with the actual lease. Confirm the client uses the UniFi resolver and test the SSH tunnel. Certificate errors call for a trusted public root, accurate time and the exact hostname.
- A 502 just after startup can mean Hermes Webapp is still initializing. Run `sudo bash /etc/nixos/scripts/healthcheck.sh` and `sudo systemctl status caddy hermes-trent nftables`. Check `sudo journalctl -b -u caddy -u hermes-trent`, `df -h` and `sudo systemctl show hermes-trent -p NRestarts -p Result`. Verify credential files exist and are root-only without printing them.
- For delayed Internet check `resolvectl status`, `timedatectl status` and `curl -I https://cache.nixos.org`. DNS and HTTPS need to work for remote providers. Retry the message after connectivity returns. Use `sudo systemctl restart hermes-trent` if needed. Check provider balance, model ID, credentials, outbound rules and provider availability separately. A passing health check makes no billable request and cannot prove model access.
- Local model stuck on CPU? Confirm `"pascalInference": true` in machine.json, reboot after the NVIDIA driver change, then check `lspci -nnk | grep -A3 NVIDIA`, `nvidia-smi` and `ollama ps`. If `nvidia-smi` works and Ollama is inactive, start `ollama` after the driver is ready. If `ollama ps` still shows CPU, restart `ollama`. A 65,536-token context on the 8 GiB card depends on the quantized KV cache. If the driver fails to boot, select the previous systemd-boot generation.

## Locked out or wrong network

Use the trusted minimal ISO, connect with nmtui and identify the installed disk by serial. This procedure mounts an existing system without Disko. Replace the ID and confirm the partition filesystems. Never run install.sh for a key reset.

```bash
lsblk -o NAME,PATH,SIZE,MODEL,SERIAL,FSTYPE,MOUNTPOINTS
ls -l /dev/disk/by-id/
disk=/dev/disk/by-id/REPLACE_WITH_INSTALLED_DISK
sudo mount "$disk-part2" /mnt
sudo mount "$disk-part1" /mnt/boot
sudo journalctl --directory=/mnt/var/log/journal --list-boots
sudo journalctl --directory=/mnt/var/log/journal -b 0 -u systemd-networkd -u sshd
sudo nano /mnt/etc/homelab/machine.json
```

Replace `keys` with at least one verified OpenSSH public key (type and base64 only), or fix `trusted4`, `mac` and addressing. If the machine was moved to new hardware, regenerate the hardware file only after verifying the disk and boot layout.

```bash
sudo nixos-generate-config --no-filesystems --show-hardware-config | sudo tee /mnt/etc/homelab/hardware-configuration.nix >/dev/null
```

Rebuild the installed generation from the root-owned checkout. Verify that checkout before trusting it if compromise is suspected. No new keys or passwords are generated by this recovery procedure.

```bash
sudo bash -euo pipefail <<'RECOVERY'
export NIX_CONFIG='experimental-features = nix-command flakes'
cd /mnt/etc/nixos
snapshot=$(mktemp -d /mnt/var/tmp/recover.XXXXXXXX)
# Use live Nix to supply Git if unavailable on the minimal ISO.
nix shell github:NixOS/nixpkgs/nixos-26.11#git -c git archive HEAD | tar xf - -C "$snapshot"
mkdir "$snapshot/local"
cp /mnt/etc/homelab/{machine.json,hardware-configuration.nix} "$snapshot/local/"
nix shell github:NixOS/nixpkgs/nixos-26.11#python3 -c python3 -B scripts/machine.py "$snapshot/local/machine.json"
nixos-install --root /mnt --no-root-password --no-channel-copy --no-update-lock-file --flake "path:$snapshot#hermes"
ssh-keygen -lf /mnt/etc/ssh/ssh_host_ed25519_key.pub
RECOVERY
```

If only the bootloader was damaged after an otherwise successful install, try `sudo nixos-enter --root /mnt -c 'NIXOS_INSTALL_BOOTLOADER=1 /nix/var/nix/profiles/system/bin/switch-to-configuration boot'`. Verify the ESP and UEFI boot entry, power off and remove the USB. Revoke lost keys in every other system that trusted them. Old boot entries may still authorize them.

## Hermes shows 100% and waits at setup

The startup bar tracks the gateway. Chat also requires a configured model. Run `sudo bash /etc/nixos/scripts/healthcheck.sh`. If the provider is deferred, use `sudo bash /etc/nixos/scripts/configure-secrets.sh admin` with your actual member ID. Choose option 1 for ChatGPT, authorize on your own device and finish the model selection in the terminal. A personal account can save model and provider settings from its own site. A room account still rejects those writes. Reload the site after the restart. The client needs setup.status and setup.runtime_check on the authenticated chat socket. Both are exercised by tests/socket_chat.py.

## Mobile app rejects a saved password

If the dashboard accepts the password, check the chat ticket route before resetting it.
The native app needs an authenticated POST to `/api/auth/ws-ticket` before opening
`/api/ws`. The deployment probe expects HTTP 401 without a session. A 403 can indicate
a proxy rule blocking the route. Keep tickets, cookies and WebSocket query strings out of logs.

If verification times out after a successful upgrade, check that the chat policy accepts
`client.capabilities`. Only client identity passes through this handshake.

The mobile Home screen also reads the project tree and scheduled jobs for the
signed-in member’s isolated instance. The proxy allows only GET and HEAD on
those two routes. The deployment check verifies that anonymous reads require
login and that POST remains blocked.

Keep `runtime.describe` available to authenticated chat clients. It advertises
`durable-admission-v1` so mobile can send a submission ID with each prompt.
If opening Hermes shows “Disabled on this family server” or sending returns
`invalid_params`, reconnect after checking that capability. Preserve client IDs
across retries so a previously accepted prompt cannot run twice under a new ID.

A server review link lasts ten minutes and lives only in the review service memory. The path is `/server/` plus a 32-character id. Open that link on the same personal site that issued it. If you are signed out, Hermes sends you to login and then back to the review. Trailing punctuation from chat, such as a closing parenthesis, is ignored. You can also open `/server/` on your personal site to list pending requests. If the page says the review is incomplete or no longer available, ask the assistant for a new proposal. Restarting the review service also clears pending links. The generic unavailable page still means the password, host, or operator permission did not match.

The built-in Hermes conversation also uses `profiles.list` to locate its chat
within the member’s own gateway. Each family member has a separate OS user and
Hermes home. A personal account can create extra agents in that home. Room
accounts still cannot. Creating an agent uses the chat socket method
`profiles.create`. A refusal of `Disabled on this family server` means that
socket method is still closed. After creating an agent, open a new chat for it.
That chat uses a gateway ticket minted for the named agent and `/api/ws?profile=`
with that agent name. The launcher restores the host-tool lock on every named
agent at restart.

The mobile Model sheet lists providers from `model.options` and reads Fast,
reasoning and the approval mode with `config.get`. A new chat also loads
`commands.catalog`. Those reads stay available. `config.get` for `full`,
`profile` or any other key remains disabled, and `config.set` stays blocked.
A chat can still switch models with `session.mutate`. The settings Model,
Providers, Skills, Connections, Plugins and MCP screens use the personal
HTTPS routes and the matching socket methods. A 403 means the proxy blocked
the path. Most of those routes return 401 without a login. The dashboard
plugin list can answer without a session once the proxy allows it. Room
sites keep those settings paths blocked. If the sheet shows “Disabled
on this family server” and “No models to show”, reconnect after confirming
`model.options` and those sheet reads are allowed. The browser picker uses
`/api/model/options`. Saving a model uses `/api/model/set`.

Session Details fills the context breakdown from `session.context_breakdown`.
The Usage row reads `session.account_usage` and `session.stats`. Those session
reads stay available. The same “Disabled on this family server” text is the
family socket refusing a method that is not classified for chat. After a Hermes
update, rerun `tests/chat.py`. It compares the pinned gateway inventory with
`modules/services/gateway_policy.py` and fails until every new method is
recorded. Classify a new chat read there. Leave host, vault, billing and
`config.set` disabled. Personal settings methods belong in the personal class.
