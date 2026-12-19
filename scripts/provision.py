"""Second stage, run from the checkout on the live system."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess as sp
import sys
import time

from credentials import configure, provider_input
from machine import disks, ethernet, fingerprint, output, require, validate


def run(*args):
    sp.run(args, check=True)


def ask(label, default):
    return input(f"{label} [{default}]: ").strip() or default


def keys():
    source = input("Paste admin public key or github:USERNAME: ").strip()
    if source.startswith("github:"):
        user = source[7:]
        require(re.fullmatch("[A-Za-z0-9-]{1,39}", user), "Invalid GitHub username")
        source = output("curl", "-fsSL", "--retry", "4", f"https://github.com/{user}.keys")
    result = [" ".join(line.split()[:2]) for line in source.splitlines() if line.strip()]
    require(result, "No SSH keys found")
    for key in result:
        print(fingerprint(key))
    require(input("Type TRUST to grant ALL listed keys passwordless sudo: ") == "TRUST",
            "SSH trust not confirmed")
    return result


def select():
    run("ip", "-br", "address")
    run("lspci", "-nnk", "-d", "::0200")
    nics = ethernet()
    for name, details in nics.items():
        print(name, *details)
    require(nics, "No supported PCI Ethernet driver. Check firmware, BIOS and lspci -nnk.")
    nic = ask("Permanent PCI Ethernet interface (carrier optional)", next(iter(nics))) if len(nics) == 1 else input("Permanent Ethernet interface: ")
    require(nic in nics, "Select an interface listed above")
    options = disks()
    for path, d in options.items():
        print(d["path"], d["model"], f'{d["size"]/2**30:.1f} GiB', d["serial"], path)
    require(options, "No eligible unused internal SATA/SAS/NVMe disk with a unique ID (minimum 64 GiB)")
    disk = input("Type the exact /dev/disk/by-id/... path to install on: ").strip()
    require(disk in options, "Disk not on the eligible list")
    defaults = json.loads(output("nix", "eval", "--json", "--file", "hosts/hermes/settings.nix"))
    admin = ask("Administrator", defaults["admin"])
    data = dict(hostname=ask("Hostname", defaults["hostname"]), admin=admin,
                domain=ask("Primary DNS", defaults["domain"]), mac=nics[nic][0], disk=disk,
                trusted4=input("Permanent trusted IPv4 LAN CIDR (required): ").strip(),
                trusted6=input("Optional trusted LAN IPv6 CIDR (blank denies): ").strip() or None,
                members={admin: 1}, keys=keys())
    mode = ask("Permanent IPv4 dhcp/static", "dhcp")
    require(mode in ("dhcp", "static"), "Choose dhcp or static")
    if mode == "static":
        data["static"] = dict(address=input("IPv4/prefix: "), gateway=input("IPv4 gateway: "), dns=input("IPv4 DNS: "))
    validate(data)
    return data, options[disk], nics


def prepare(data, tree):
    # A clean path flake includes generated files and excludes Git metadata and secrets.
    tree.mkdir(mode=0o700)
    archive = tree.parent / "source.tar"
    run("git", "archive", "-o", str(archive), "HEAD")
    run("tar", "xf", str(archive), "-C", str(tree))
    local = tree / "local"
    local.mkdir()
    (local / "machine.json").write_text(json.dumps(data, indent=2) + "\n")
    hardware = output("nixos-generate-config", "--show-hardware-config", "--no-filesystems")
    (local / "hardware-configuration.nix").write_text(hardware + "\n")
    flake = f"path:{tree}"
    run("nix", "flake", "check", "--no-build", "--no-update-lock-file", flake)
    provision = output("nix", "build", "--no-link", "--print-out-paths", "--no-update-lock-file",
                       flake + "#provision")
    program = Path(provision) / "bin/disko-destroy-format-mount"
    require(os.access(program, os.X_OK), "Disko did not produce the expected executable")
    return program


def erase(data, original, program, dry_run):
    if dry_run:
        print("Dry run finished before confirmation. No disk or credentials changed.")
        return False
    disk = data["disk"]
    token = f'ERASE {disk} {original["serial"]}'
    print("ALL DATA WILL BE LOST on", original["path"], original["model"], original["serial"])
    require(input(f"Type exactly {token}\n> ") == token, "Cancelled")
    require(disks().get(disk) == original, "Storage changed. Refusing to erase.")
    require(not any(p.split()[4] == "/mnt" or p.split()[4].startswith("/mnt/")
                    for p in Path("/proc/self/mountinfo").read_text().splitlines()), "/mnt already in use")
    run(str(program), "--yes-wipe-all-disks")
    for mount, suffix in [("/mnt", "-part2"), ("/mnt/boot", "-part1")]:
        require(Path(output("findmnt", "-n", "-o", "SOURCE", "-M", mount)).samefile(disk + suffix),
                f"Unexpected mount at {mount}")
    return True


def verify_target(data):
    admin = data["admin"]
    network = "Address=" + data["static"]["address"] if data.get("static") else "DHCP=ipv4"
    # Use the installed profile inside the target so absolute store symlinks
    # resolve against the target store, even if the ISO does not have them.
    run("nixos-enter", "--root", "/mnt", "-c", f"""
        set -eu
        cd /nix/var/nix/profiles/system/etc
        for unit in sshd nftables systemd-networkd caddy hermes-{admin} webui-{admin}; do
            test -e "systemd/system/multi-user.target.wants/$unit.service"
        done
        grep -Fxq 'PermanentMACAddress={data["mac"]}' systemd/network/10-home.link
        grep -Fxq '{network}' systemd/network/10-home.network
        grep -Fxq 'AuthenticationMethods publickey' ssh/sshd_config
        grep -Fxq '{data["keys"][0]}' ssh/authorized_keys.d/{admin}
        grep -Eq '^{admin}[[:space:]].*NOPASSWD: ALL' sudoers
        grep -Fq '{data["disk"]}-part2 / ext4' fstab
        rules=$(sed -n 's/^ExecStart=\\(.*-nftables-rules\\)$/\\1/p' systemd/system/nftables.service)
        grep -Fq 'iifname "lan0" ip saddr {data["trusted4"]} tcp dport {{ 22, 443 }} accept' "$rules"
        for item in owner signing api provider; do
            test -s "/var/lib/homelab/secrets/{admin}/$item"
        done
    """)


def install(data, tree, provider, nics):
    admin = data["admin"]
    for parent in ("/mnt/etc", "/mnt/var", "/mnt/var/lib"):
        Path(parent).mkdir(exist_ok=True)
        os.chmod(parent, 0o755)
    shutil.copytree(tree / "local", "/mnt/etc/homelab")
    shutil.copytree(Path.cwd(), "/mnt/etc/nixos")
    configure(Path("/mnt/var/lib/homelab/secrets") / admin, provider)
    ssh = Path("/mnt/etc/ssh")
    ssh.mkdir(exist_ok=True)
    host = str(ssh / "ssh_host_ed25519_key")
    run("ssh-keygen", "-q", "-N", "", "-t", "ed25519", "-f", host)
    # Keep an independently resumable flake on the target, outside the checkout.
    target = "/mnt/var/lib/homelab/install"
    shutil.copytree(tree, target)
    cmd = ["nixos-install", "--root", "/mnt", "--no-root-password", "--no-channel-copy",
           "--no-update-lock-file", "--flake", "path:" + target + "#hermes"]
    print("If interrupted after mounting, retry only this command on the ISO:\n"
          "sudo env NIX_CONFIG='experimental-features = nix-command flakes'", *cmd, flush=True)
    os.umask(0o022)
    for delay in (5, 15, 0):
        if sp.call(cmd) == 0:
            break
        time.sleep(delay)
    else:
        raise ValueError("Install failed. Reconnect and retry the printed nixos-install command. Do NOT reformat.")
    require(Path("/mnt/boot/EFI/systemd/systemd-bootx64.efi").exists()
            and list(Path("/mnt/boot/loader/entries").glob("*.conf")), "Verify systemd-boot before relocation")
    verify_target(data)
    print("Installed", data["hostname"], "admin", admin, "SSH host fingerprint:")
    run("ssh-keygen", "-lf", host + ".pub")
    for key in data["keys"]:
        print("Administrator", fingerprint(key))
    print("Trusted networks:", data["trusted4"], data["trusted6"] or "IPv6 management disabled")
    for name, details in nics.items():
        print(name, *details)
    print("Ethernet:", data["mac"], data.get("static", "DHCP on carrier"))
    print("Power off, remove USB, relocate, plug Ethernet and power, then boot headless.")
    print("Locate the MAC in UniFi, reserve its address if DHCP, create DNS:", data["domain"])
    print(f"ssh {admin}@SERVER_IP   |   https://{data['domain']}")
    print(f"Run sudo bash /etc/nixos/scripts/password.sh {admin} and install Caddy's public CA.")
    if "key" not in provider:
        print("Provider deferred. Run sudo bash /etc/nixos/scripts/configure-secrets.sh", admin)
    run("sync")
    choice = ask("1 power off for relocation (recommended), 2 reboot, 3 shell", "1")
    if choice in ("1", "2"):
        run("systemctl", "poweroff" if choice == "1" else "reboot")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    require(os.geteuid() == 0 and Path("/sys/firmware/efi/efivars").is_dir()
            and output("findmnt", "-n", "-o", "FSTYPE", "-M", "/iso") == "iso9660",
            "Use install.sh on the official UEFI ISO")
    data, original, nics = select()
    tree = Path.cwd().parent / "snapshot"
    program = prepare(data, tree)
    provider = None if args.dry_run else provider_input()
    if erase(data, original, program, args.dry_run):
        install(data, tree, provider, nics)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, sp.CalledProcessError, KeyboardInterrupt, EOFError) as exc:
        sys.exit(f"Installation stopped: {exc}")
