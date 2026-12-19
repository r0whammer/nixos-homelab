"""Fail closed on ambiguous storage, addressing, and public-key inputs."""
import ipaddress
import json
from pathlib import Path
import re
import subprocess as sp


def output(*args):
    return sp.check_output(args, text=True).strip()


def require(test, message):
    if not test:
        raise ValueError(message)


def member_id(name):
    require(re.fullmatch("[a-z][a-z0-9]{0,19}", name) and
            name not in {"all", "root", "nobody", "owner", "caddy", "daemon", "sshd", "ollama"},
            "Use a non-reserved lower-case ID, 1-20 letters/digits, starting with a letter.")
    return name


def validate(data):
    admin = member_id(data["admin"])
    require(re.fullmatch("[a-z][a-z0-9-]{0,61}[a-z0-9]|[a-z]", data["hostname"]), "Invalid hostname")
    require(data["domain"].endswith(".home.arpa") and len(data["domain"]) < 230 and
            all(re.fullmatch("[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", s)
                for s in data["domain"].split(".")), "Use a DNS name under home.arpa")
    require(re.fullmatch("[0-9a-f]{2}(:[0-9a-f]{2}){5}", data["mac"]) and
            data["mac"] != "00:00:00:00:00:00" and not int(data["mac"][:2], 16) & 1, "Invalid permanent MAC")
    require(re.fullmatch(r"/dev/disk/by-id/(ata-|nvme-|wwn-|scsi-)[A-Za-z0-9_+.:=-]+", data["disk"]),
            "Expected a persistent disk ID")
    require("/" in data["trusted4"], "Include the permanent LAN prefix length")
    net = ipaddress.IPv4Network(data["trusted4"])
    require(any(net.subnet_of(ipaddress.ip_network(n)) for n in
                ["10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"]), "Use a private LAN CIDR")
    if data.get("trusted6"):
        v6 = ipaddress.IPv6Network(data["trusted6"])
        require(v6.prefixlen >= 48 and not (v6.is_multicast or v6.is_link_local), "Invalid LAN IPv6 prefix")
    if data.get("static"):
        static = data["static"]
        interface = ipaddress.IPv4Interface(static["address"])
        gateway = ipaddress.IPv4Address(static["gateway"])
        ipaddress.IPv4Address(static["dns"])
        require(interface.ip in net and gateway in interface.network and gateway != interface.ip
                and interface.ip not in (interface.network.network_address, interface.network.broadcast_address),
                "Check static address, LAN and gateway")
    disabled = data.get("disabled", {})
    require(admin in data["members"] and not disabled.keys() & data["members"].keys(), "Invalid active roster")
    members = data["members"] | disabled
    for name in members:
        member_id(name)
    require(len(set(members.values())) == len(members) and
            all(type(i) is int and 1 <= i <= 99 for i in members.values()), "Invalid or duplicate slots")
    require(data["keys"], "Supply an admin key")
    for key in data["keys"]:
        fingerprint(key)


def fingerprint(key):
    require(re.fullmatch(r"(ssh-ed25519|ssh-rsa|ecdsa-sha2-nistp(256|384|521)|sk-(ssh-ed25519|ecdsa-sha2-nistp256)@openssh.com) [A-Za-z0-9+/]+=*", key),
            "Provide a single OpenSSH public key without options")
    result = sp.run(["ssh-keygen", "-lf", "-"], text=True, input=key + "\n", capture_output=True)
    require(result.returncode == 0 and len(result.stdout.splitlines()) == 1, "Invalid public key")
    require(not key.startswith("ssh-rsa ") or int(result.stdout.split()[0]) >= 3072, "Use RSA >=3072 or Ed25519")
    return result.stdout.strip()


def safe_disk(disk):
    # Reject the entire device if any partition is mounted (including swap or
    # the ISO), encrypted/assembled, or is installation media.
    if (disk["type"] != "disk" or disk["rm"] or disk["ro"] or disk["tran"] not in
            {"sata", "ata", "sas", "nvme"} or not disk["serial"] or disk["size"] < 64 * 1024**3):
        return False
    for child in [disk, *disk.get("children", [])]:
        if (any(child["mountpoints"]) or child["fstype"] in
                {"iso9660", "udf", "linux_raid_member", "LVM2_member", "zfs_member", "mpath_member"} or
                (child is not disk and (child["type"] != "part" or child.get("children")))):
            return False
    return True


def disks():
    sp.run(["udevadm", "settle"], check=True)
    devices = json.loads(output("lsblk", "-bJ", "-o",
                                "NAME,PATH,TYPE,RM,RO,TRAN,MODEL,SERIAL,SIZE,FSTYPE,MOUNTPOINTS"))["blockdevices"]
    result = {}
    for device in devices:
        if not safe_disk(device) or sum(d["serial"] == device["serial"] for d in devices) != 1:
            continue
        ids = sorted(p for p in Path("/dev/disk/by-id").iterdir()
                     if re.fullmatch(r"(ata-|nvme-|wwn-|scsi-)[A-Za-z0-9_+.:=-]+", p.name)
                     and p.resolve() == Path(device["path"]))
        if ids:
            if any(list((Path("/sys/class/block") / c["name"] / "holders").iterdir())
                   for c in [device, *device.get("children", [])]):
                continue
            result[str(ids[0])] = device
    return result


def ethernet():
    result = {}
    for nic in sorted(Path("/sys/class/net").iterdir()):
        driver = nic / "device/driver"
        if (not driver.exists() or (nic / "wireless").exists() or (nic / "phy80211").exists()
                or (nic / "type").read_text().strip() != "1"):
            continue
        # Only PCI Ethernet controllers. A USB tether must never become the management link.
        pci = nic / "device/class"
        if not pci.exists() or not pci.read_text().startswith("0x0200"):
            continue
        mac = output("ethtool", "-P", nic.name).split()[-1].lower()
        model = output("lspci", "-s", (nic / "device").resolve().name)
        state = (nic / "operstate").read_text().strip()
        result[nic.name] = (mac, driver.resolve().name, state, model)
    return result


if __name__ == "__main__":
    import sys
    validate(json.loads(Path(sys.argv[1]).read_text()))
