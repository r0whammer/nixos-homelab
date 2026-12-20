"""Second stage, run from the checkout on the live system."""
import argparse
import getpass
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys
import time

from credentials import configure, provider_input
from machine import (
    disks,
    ethernet,
    fingerprint,
    github_username,
    lans4,
    lans6,
    output,
    parse_keys,
    require,
    validate,
    wifi_connection,
)
from prompt import ask_default, ask_ipv4_cidr, ask_ipv6_cidr, ask_matching, choose


def run(*args):
    sp.run(args, check=True)


def fetch_github_keys(user):
    require(github_username(user) == user, "Invalid GitHub username")
    try:
        source = output("curl", "-fsSL", "--retry", "4", f"https://github.com/{user}.keys")
    except sp.CalledProcessError as exc:
        raise ValueError(f"Could not download SSH keys for GitHub user {user}") from exc
    keys = parse_keys(source)
    require(
        keys,
        f"GitHub user {user} has no SSH public keys. On a computer that can copy and paste, "
        "add a key at https://github.com/settings/keys and rerun the installer.",
    )
    return keys


def keys(default_github):
    options = [f"Use GitHub user {default_github}", "Use a different GitHub username"]
    selection = choose("Administrator SSH keys", options, 1)
    user = default_github if selection == 1 else ask_matching(
        "GitHub username", r"[A-Za-z0-9-]{1,39}", "Use the GitHub username only, without github:."
    )
    while True:
        try:
            result = fetch_github_keys(user)
            break
        except ValueError as exc:
            print(exc)
            retry = choose("SSH keys unavailable", ["Check GitHub again", "Cancel installation"], 1)
            require(retry == 1, "No administrator SSH key")
    print(f"Keys published by {user}:")
    for key in result:
        print(" ", fingerprint(key))
    action = choose(
        "These keys will receive passwordless sudo",
        ["Trust every listed key", "Choose keys", "Cancel"],
        1,
    )
    require(action != 3, "SSH trust not confirmed")
    if action == 2:
        chosen = []
        for key in result:
            if choose(fingerprint(key), ["Trust this key", "Skip this key"], 1) == 1:
                chosen.append(key)
        require(chosen, "Select at least one administrator key")
        result = chosen
    return result


def pick_nic(nics):
    names = list(nics)
    if len(names) == 1:
        name = names[0]
        print("Permanent Ethernet:", name, *nics[name])
        return name
    labels = [f"{name}  {nics[name][0]}  {nics[name][1]}  {nics[name][3]}" for name in names]
    return names[choose("Permanent PCI Ethernet interface", labels, 1) - 1]


def pick_disk(options):
    paths = list(options)
    labels = []
    for path in paths:
        disk = options[path]
        labels.append(f'{disk["model"]}  {disk["size"] / 2**30:.1f} GiB  serial {disk["serial"]}  {path}')
    return paths[choose("Install disk. USB and mounted disks are hidden.", labels, 1) - 1]


def pick_names(defaults):
    hostname, admin, domain = defaults["hostname"], defaults["admin"], defaults["domain"]
    print(f"Names: hostname {hostname}, administrator {admin}, DNS {domain}")
    if choose("Host names", ["Keep these defaults", "Change names"], 1) == 1:
        return hostname, admin, domain
    hostname = ask_default("Hostname", hostname)
    admin = ask_default("Administrator", admin)
    domain = ask_default("Primary DNS", domain)
    return hostname, admin, domain


def pick_trusted4():
    detected = lans4(output("ip", "-o", "-4", "addr", "show", "scope", "global"))
    labels = [f"{cidr}  detected on {iface}" for cidr, iface in detected]
    labels.append("Enter a different private IPv4 CIDR")
    print("Trusted LAN is the permanent UniFi network that may reach SSH and HTTPS.")
    print("ISO Wi-Fi is only a suggestion. Confirm the wired server network.")
    selection = choose("Permanent trusted IPv4 LAN", labels, 1)
    if selection <= len(detected):
        return detected[selection - 1][0]
    return ask_ipv4_cidr()


def pick_trusted6():
    detected = lans6(output("ip", "-o", "-6", "addr", "show", "scope", "global"))
    labels = ["Disable IPv6 administration"]
    labels.extend(f"{cidr}  detected on {iface}" for cidr, iface in detected)
    labels.append("Enter a different IPv6 CIDR")
    selection = choose("Optional trusted IPv6 LAN", labels, 1)
    if selection == 1:
        return None
    if selection <= len(detected) + 1:
        return detected[selection - 2][0]
    return ask_ipv6_cidr()


def pick_addressing(data):
    if choose("Permanent IPv4 addressing", ["DHCP", "Static address"], 1) == 1:
        return
    data["static"] = dict(
        address=input("IPv4/prefix: ").strip(),
        gateway=input("IPv4 gateway: ").strip(),
        dns=input("IPv4 DNS: ").strip(),
    )


def pick_wifi():
    found, reason = wifi_connection()
    if not found:
        print(f"Wi-Fi fallback unavailable: {reason}. The server will use Ethernet only.")
        return None, None
    wifi, psk = found
    selection = choose(
        "Wi-Fi fallback. Ethernet stays preferred; Wi-Fi carries traffic only without a wired route.",
        [f"Save the ISO's Wi-Fi {wifi['ssid']} as a fallback", "Ethernet only"],
        1,
    )
    return (wifi, psk) if selection == 1 else (None, None)


def pick_console(admin):
    selection = choose(
        "Login at the server's own screen and keyboard. SSH stays key-only either way.",
        [f"Allow {admin} to log in at the console with a password", "No console login"],
        1,
    )
    return selection == 1


def console_hash(admin):
    while True:
        first = getpass.getpass(f"Console password for {admin} (min 8 characters, hidden): ")
        if len(first) < 8:
            print("Use at least 8 characters.")
            continue
        if getpass.getpass("Repeat it: ") == first:
            break
        print("They did not match. Try again.")
    # The password goes to mkpasswd on stdin only, never as an argument.
    result = sp.run(["mkpasswd", "-m", "yescrypt", "-s"], input=first + "\n", text=True,
                    capture_output=True, check=True)
    hashed = result.stdout.strip()
    require(hashed.startswith("$y$"), "Could not hash the console password")
    return hashed


def write_secret(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w") as handle:
        handle.write(content + "\n")


def select():
    run("ip", "-br", "address")
    nics = ethernet()
    require(nics, "No supported PCI Ethernet driver. Check firmware, BIOS and lspci -nnk.")
    nic = pick_nic(nics)
    options = disks()
    require(options, "No eligible unused internal SATA/SAS/NVMe disk with a unique ID (minimum 64 GiB)")
    disk = pick_disk(options)
    defaults = json.loads(output("nix", "eval", "--json", "--file", "hosts/hermes/settings.nix"))
    hostname, admin, domain = pick_names(defaults)
    data = dict(
        hostname=hostname,
        admin=admin,
        domain=domain,
        mac=nics[nic][0],
        disk=disk,
        trusted4=pick_trusted4(),
        trusted6=pick_trusted6(),
        members={admin: 1},
        keys=keys(defaults.get("github") or "r0whammer"),
    )
    pick_addressing(data)
    wifi, psk = pick_wifi()
    if wifi:
        data["wifi"] = wifi
    data["console"] = pick_console(admin)
    validate(data)
    print("Summary")
    print(f"  Disk: {disk}")
    print(f"  Ethernet: {nics[nic][0]}")
    print(f"  Names: {hostname} / {admin} / {domain}")
    print(f"  Trusted LAN: {data['trusted4']}  IPv6: {data['trusted6'] or 'disabled'}")
    print(f"  Addressing: {data.get('static', 'DHCP')}")
    print(f"  Keys: {len(data['keys'])}")
    print(f"  Wi-Fi fallback: {wifi['ssid'] if wifi else 'off'}")
    print(f"  Console login: {'password' if data['console'] else 'off'}")
    require(choose("Proceed with this configuration?", ["Continue", "Cancel"], 1) == 1, "Cancelled")
    return data, options[disk], nics, psk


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
    # Evaluate the whole system before Disko. `nix flake check --no-build` evaluates with a
    # read-only store, which fails on upstream filtered sources that are read during evaluation.
    run("nix", "eval", "--raw", "--no-update-lock-file",
        flake + "#nixosConfigurations.hermes.config.system.build.toplevel.drvPath")
    print()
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
    print("ALL DATA WILL BE LOST on", original["path"], original["model"], original["serial"])
    require(
        choose(
            f'Erase {original["model"]} serial {original["serial"]}?',
            ["Cancel", "Erase this disk and install"],
            1,
        )
        == 2,
        "Cancelled",
    )
    require(
        choose(
            "Final confirmation. This cannot be undone.",
            ["Cancel", f'Confirm erase of serial {original["serial"]}'],
            1,
        )
        == 2,
        "Cancelled",
    )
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
    extra = ""
    if data.get("wifi"):
        extra += (f"grep -Fxq 'PermanentMACAddress={data['wifi']['mac']}' systemd/network/11-wifi.link; "
                  "test -s /var/lib/homelab-wifi/psk.conf; "
                  "test -e systemd/system/homelab-wifi-secret.service; ")
    if data.get("console"):
        extra += "test -s /var/lib/homelab/console-password; "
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
        test "$(stat -c %a /etc/ssh)" = 755
        test "$(stat -c %a /etc)" = 755
        grep -Fxq '{data["keys"][0]}' ssh/authorized_keys.d/{admin}
        grep -Eq '^{admin}[[:space:]].*NOPASSWD: ALL' sudoers
        grep -Fq '{data["disk"]}-part2 / ext4' fstab
        rules=$(sed -n 's/^ExecStart=\\(.*-nftables-rules\\)$/\\1/p' systemd/system/nftables.service)
        grep -Fq 'iifname "lan0" ip saddr {data["trusted4"]} tcp dport {{ 22, 443 }} accept' "$rules"
        {extra}
        for item in owner signing api provider; do
            test -s "/var/lib/homelab/secrets/{admin}/$item"
        done
    """)


def install(data, tree, provider, nics, psk, console):
    admin = data["admin"]
    for parent in ("/mnt/etc", "/mnt/var", "/mnt/var/lib"):
        Path(parent).mkdir(exist_ok=True)
        os.chmod(parent, 0o755)
    shutil.copytree(tree / "local", "/mnt/etc/homelab")
    shutil.copytree(Path.cwd(), "/mnt/etc/nixos")
    configure(Path("/mnt/var/lib/homelab/secrets") / admin, provider)
    if data.get("wifi"):
        write_secret(Path("/mnt/var/lib/homelab-wifi/psk.conf"), "psk_fallback=" + psk)
    if console:
        write_secret(Path("/mnt/var/lib/homelab/console-password"), console)
    ssh = Path("/mnt/etc/ssh")
    ssh.mkdir(exist_ok=True)
    # The installer runs with umask 077. sshd reads authorized_keys.d as the
    # target user, so a 0700 /etc/ssh silently rejects every key.
    os.chmod(ssh, 0o755)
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
    if data.get("wifi"):
        print("Wi-Fi fallback:", data["wifi"]["ssid"], "on", data["wifi"]["mac"])
    print("After boot the console shows the server's addresses above the login prompt.")
    if console:
        print(f"Console login: {admin} with the password you set, then run sudo netcheck for a network report.")
    print("If it never shows an address, boot this USB and run: sudo bash /tmp/install.sh --diagnose")
    print("Power off, remove USB, relocate, plug Ethernet and power, then boot headless.")
    print("Locate the MAC in UniFi, reserve its address if DHCP, create DNS:", data["domain"])
    print(f"ssh {admin}@SERVER_IP   |   https://{data['domain']}")
    print(f"Run sudo bash /etc/nixos/scripts/password.sh {admin} and install Caddy's public CA.")
    if "key" not in provider:
        print("Provider deferred. Run sudo bash /etc/nixos/scripts/configure-secrets.sh", admin)
    run("sync")
    choice = choose("When installation finishes",
                    ["Power off for relocation", "Reboot now", "Stay in the shell"], 1)
    if choice in (1, 2):
        run("systemctl", "poweroff" if choice == 1 else "reboot")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    require(os.geteuid() == 0 and Path("/sys/firmware/efi/efivars").is_dir()
            and output("findmnt", "-n", "-o", "FSTYPE", "-M", "/iso") == "iso9660",
            "Use install.sh on the official UEFI ISO")
    data, original, nics, psk = select()
    tree = Path.cwd().parent / "snapshot"
    program = prepare(data, tree)
    provider = None if args.dry_run else provider_input()
    console = None if args.dry_run or not data["console"] else console_hash(data["admin"])
    if erase(data, original, program, args.dry_run):
        install(data, tree, provider, nics, psk, console)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, sp.CalledProcessError, KeyboardInterrupt, EOFError) as exc:
        sys.exit(f"Installation stopped: {exc}")
