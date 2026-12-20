# Install over Wi-Fi, then move to wired Ethernet

This is a destructive, single-disk installer. Back up the target and disconnect unrelated disks. On the motherboard enable UEFI, disable CSM and Secure Boot for this unsigned image, enable the onboard NIC, choose restore power after AC failure, disable halt on keyboard/display errors, and put Windows/network boot behind the internal Linux boot entry. Keep the GTX 1080 installed if firmware needs a display adapter for POST. No TPM, GPU driver, disk passphrase or console login is required.

## Prepare the official USB

On Linux, download this fixed [26.11 minimal release](https://releases.nixos.org/nixos/26.11/nixos-26.11.3048.458eea23fac6/). Verify the digest against the release site. To choose a newer installer see [NixOS downloads](https://nixos.org/download/).

```bash
iso=nixos-minimal-26.11.3048.458eea23fac6-x86_64-linux.iso
curl -fLO "https://releases.nixos.org/nixos/26.11/nixos-26.11.3048.458eea23fac6/$iso"
echo "55eb1884a053f90eb9b76a17c2d43d370bc10981c5ec6990b71e7dbacaaf25c1  $iso" | sha256sum -c -
lsblk -o NAME,PATH,TRAN,SIZE,MODEL,SERIAL,MOUNTPOINTS
```

Only after a successful checksum, unmount the USB partitions. The following command overwrites the **whole USB**. Replace the example ID with the USB stick, never the target SSD or a partition.

```bash
sudo dd if="$iso" of=/dev/disk/by-id/usb-REPLACE_WITH_INSTALL_STICK bs=4M status=progress conv=fsync
```

On Windows use Rufus in DD mode for that ISO. Boot the entry labelled UEFI. Use the normal live system, without copy-to-RAM or Ventoy, so the installer can check the ISO mount.

## Temporary connection

```bash
test -d /sys/firmware/efi/efivars && echo UEFI
nmcli device status
ip -br link
sudo nmtui
```

Choose **Activate a connection**, select Wi-Fi and enter the password in the prompt. Alternatively run the following with your SSID. Never put a password in the command.

```bash
nmcli device wifi list
sudo nmcli --ask device wifi connect 'YOUR SSID'
ip -br address
ip route
getent ahosts github.com
curl -fsSL https://cache.nixos.org/nix-cache-info
```

No Ethernet carrier is needed. For a missing adapter try `sudo rfkill unblock wifi`, `sudo nmcli radio wifi on`, `lspci -nnk`, `lsusb` and `sudo dmesg | grep -i firmware`. Try a recent official ISO or plug in an unlocked phone with USB tethering enabled. Check the new route and DNS. The live NetworkManager profile stays on the ISO.

## Bootstrap

After publishing to the stated repository, run this from the ISO shell. The dry run still downloads dependencies, asks about the target and SSH trust, generates hardware configuration, evaluates the system and builds the provisioner. It never invokes the provisioner or asks for provider secrets.

```bash
curl -fsSL https://raw.githubusercontent.com/r0whammer/nixos-homelab/main/scripts/install.sh -o /tmp/install.sh && sudo bash /tmp/install.sh --dry-run
```

For installation remove `--dry-run`. Prefer a reviewed immutable revision. Obtain the full hash with `git rev-parse HEAD` on the development checkout after publishing that commit. This pins **both** the bootstrap and its checkout.

```bash
read -rp 'Reviewed 40-character commit: ' rev
[[ $rev =~ ^[0-9a-f]{40}$ ]] && curl -fsSL "https://raw.githubusercontent.com/r0whammer/nixos-homelab/$rev/scripts/install.sh" -o /tmp/install.sh && sudo env HOMELAB_REV="$rev" bash /tmp/install.sh
```

For a fork change the URL and supply `sudo env HOMELAB_REPO=OWNER/REPO HOMELAB_REV="$rev" bash /tmp/install.sh`. The downloaded script runs as root. Review its contents first.

Most answers are numbered choices. Press Enter to accept the default. The installer reads disks, Ethernet, and the current ISO addresses, then asks you to confirm them.

1. Check the PCI wired controller, MAC, driver and link state. No supported controller means stop and diagnose before committing to a headless boot. Compare `lspci -nnk` and `ethtool -i INTERFACE`. A working ISO driver and redistributable firmware improve confidence but cannot prove the target kernel or cable. If more than one wired NIC is present, pick it by number.
2. Pick the install disk by number. USB, removable, read-only, mounted, active, duplicate-serial and ambiguous devices are excluded. The layout uses GPT, 1 GiB FAT ESP, ext4 on the remainder, no LUKS and no swap partition.
3. Keep the default hostname, administrator and DNS unless you need different short names. Confirm the trusted private IPv4 network. The installer offers the ISO's current LAN as a suggestion only; choose the UniFi network the wired server will join. IPv6 administration stays off unless you select a prefix. Leave DHCP selected unless you need a static address. Keep **Save the ISO's Wi-Fi as a fallback** unless the server must never use Wi-Fi. It reuses the network you joined with nmtui, so nothing is retyped. Keep **Allow console login** so you can log in at the server's own screen. You type that password once, hidden, just before erasure. SSH stays key-only.
4. Add at least one OpenSSH public key to the GitHub account first, from a computer that can copy and paste. The default key source is GitHub user `r0whammer`. Compare **every** SHA256 fingerprint against your own `ssh-keygen -lf ~/.ssh/id_ed25519.pub` or equivalent, then trust the listed keys.
5. Choose a provider or defer. For remote inference supply a model ID and hidden API key. On a real install, confirm the displayed disk model and serial twice before erasure.
6. Nix builds in the target store. Expect a large first build, including web assets. On connection loss reconnect using nmtui. After Disko succeeded, use the printed `nixos-install` command with the same mounts. Never rerun formatting to fix downloads. After a failed build, confirm `findmnt /mnt` and `findmnt /mnt/boot`, then use this from the ISO.

```bash
sudo env NIX_CONFIG='experimental-features = nix-command flakes' nixos-install --root /mnt --no-root-password --no-channel-copy --no-update-lock-file --flake path:/mnt/var/lib/homelab/install#hermes
sudo ssh-keygen -lf /mnt/etc/ssh/ssh_host_ed25519_key.pub
sudo ls /mnt/boot/loader/entries
```

If Disko itself failed, inspect storage before taking further action. Do not assume mounts are correct or the installation is resumable. A manual retry bypasses the final summary. Check boot files, keys and wired MAC yourself.

## Relocate

Record the summary and host key fingerprint offline. Choose 1 to power off (default), 2 to reboot immediately or 3 to stay in the shell. Remove USB **after shutdown**, move to the utility room, plug Ethernet into the intended VLAN, connect power, boot without peripherals, then find the wired MAC in UniFi. [Reserve the address, add DNS and trust the CA](networking.md), SSH in, set the first Hermes Webapp password and configure any deferred provider. Verify service health, test a conversation and reboot once before relying on unattended operation.

If the server does not appear, attach a monitor. The login screen shows the Ethernet and Wi-Fi addresses. With console login, sign in as the administrator and run `sudo netcheck`. Without a login, boot the USB, reconnect Wi-Fi with nmtui, download install.sh as above and run `sudo bash /tmp/install.sh --diagnose`. It mounts the installed disk read-only and prints the expected MACs, cable state on each port and the last boot's network log.
