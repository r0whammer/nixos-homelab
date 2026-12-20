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
    if data.get("sshAdmin") is not None:
        member_id(data["sshAdmin"])
    require(re.fullmatch("[a-z][a-z0-9-]{0,61}[a-z0-9]|[a-z]", data["hostname"]), "Invalid hostname")
    require(data["domain"].endswith(".home.arpa") and len(data["domain"]) < 230 and
            all(re.fullmatch("[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", s)
                for s in data["domain"].split(".")), "Use a DNS name under home.arpa")
    require(valid_mac(data["mac"]), "Invalid permanent MAC")
    if data.get("wifi") is not None:
        validate_wifi(data["wifi"])
        require(data["wifi"]["mac"] != data["mac"], "Wi-Fi and Ethernet MACs must differ")
    require(isinstance(data.get("console", False), bool), "console must be true or false")
    validate_sites(data)
    require(re.fullmatch(r"/dev/disk/by-id/(ata-|nvme-|wwn-|scsi-)[A-Za-z0-9_+.:=-]+", data["disk"]),
            "Expected a persistent disk ID")
    require("/" in data["trusted4"], "Include the permanent LAN prefix length")
    net = ipaddress.IPv4Network(data["trusted4"])
    require(any(net.subnet_of(ipaddress.ip_network(n)) for n in
                ["10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"]), "Use a private LAN CIDR")
    lans = data.get("additionalLans", [])
    require(isinstance(lans, list), "additionalLans must be a list")
    seen = [net]
    for lan in lans:
        require(isinstance(lan, dict) and set(lan) == {"cidr", "ssh"} and type(lan["ssh"]) is bool
                and isinstance(lan["cidr"], str), "Each LAN needs an IPv4 CIDR and explicit SSH boolean")
        extra = ipaddress.IPv4Network(lan["cidr"])
        require(str(extra) == lan["cidr"] and any(extra.subnet_of(n) for n in PRIVATE4)
                and not any(extra.overlaps(n) for n in seen), "Use distinct private IPv4 network CIDRs")
        seen.append(extra)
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
    home_lans = {data["trusted4"]} | {lan["cidr"] for lan in data.get("additionalLans", []) if lan["ssh"]}
    require(all(net in home_lans for net in data.get("roomLans", [])), "Room LAN outside trusted networks")
    require(all(type(port) is int and 1 <= port <= 65535 for port in data.get("roomWebPorts", [])), "Invalid room port")
    rooms = data.get("rooms", {})
    approvers = data.get("approvers", [])
    require(data.get("pascalInference", False) in (True, False), "pascalInference must be true or false")
    require(not data.get("pascalInference") or data.get("localInference") is True,
            "Pascal GPU inference requires localInference")
    require(isinstance(rooms, dict) and (not rooms or data.get("localInference") is True)
            and admin not in rooms and all(name in data["members"] and isinstance(label, str)
            and re.fullmatch(r"[A-Za-z0-9 ]{1,48}", label) for name, label in rooms.items()), "Invalid room roster")
    require(isinstance(approvers, list) and all(name in data["members"] and name not in rooms
            for name in approvers), "Only active personal accounts can approve")
    members = data["members"] | disabled
    for name in members:
        member_id(name)
    require(len(set(members.values())) == len(members) and
            all(type(i) is int and 1 <= i <= 99 for i in members.values()), "Invalid or duplicate slots")
    require(data["keys"], "Supply an admin key")
    for key in data["keys"]:
        fingerprint(key)


KEY = re.compile(
    r"(ssh-ed25519|ssh-rsa|ecdsa-sha2-nistp(?:256|384|521)|"
    r"sk-(?:ssh-ed25519|ecdsa-sha2-nistp256)@openssh.com) [A-Za-z0-9+/]+=*"
)
GITHUB_USER = re.compile(r"[A-Za-z0-9-]{1,39}")
PRIVATE4 = tuple(ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))


def parse_keys(source):
    keys = []
    for line in source.splitlines():
        text = line.strip()
        if not text or text.startswith("#"):
            continue
        parts = text.split()
        require(len(parts) >= 2, "Provide a single OpenSSH public key without options")
        key = " ".join(parts[:2])
        fingerprint(key)
        if key not in keys:
            keys.append(key)
    return keys


def github_username(text):
    value = text.strip()
    if value.startswith("github:"):
        value = value[7:]
    if value.startswith("@"):
        value = value[1:]
    return value if GITHUB_USER.fullmatch(value) else None


def private_network4(value):
    network = ipaddress.IPv4Network(value, strict=False)
    return any(network.subnet_of(block) for block in PRIVATE4)


def lans4(addr_text):
    found = []
    for line in addr_text.splitlines():
        match = re.search(r"^\d+:\s+(\S+)\s+inet\s+(\d+\.\d+\.\d+\.\d+/\d+)", line)
        if not match:
            continue
        iface, cidr = match.group(1), match.group(2)
        address = ipaddress.IPv4Interface(cidr)
        if private_network4(address.network):
            item = (str(address.network), iface)
            if item not in found:
                found.append(item)
    return found


def lans6(addr_text):
    found = []
    for line in addr_text.splitlines():
        match = re.search(r"^\d+:\s+(\S+)\s+inet6\s+([0-9a-fA-F:]+/\d+)", line)
        if not match:
            continue
        iface, cidr = match.group(1), match.group(2)
        address = ipaddress.IPv6Interface(cidr)
        network = address.network
        if network.prefixlen >= 48 and (network.is_private or network.is_global) and not network.is_link_local:
            item = (str(network), iface)
            if item not in found:
                found.append(item)
    return found


PAGES = Path(__file__).resolve().parents[1] / "modules/services/pages"


def site_domain(kind, name, domain, taken):
    require(isinstance(domain, str) and domain.endswith(".home.arpa") and domain not in taken and
            all(re.fullmatch("[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", s) for s in domain.split(".")),
            f"{kind} {name}: use an unused name under home.arpa")
    taken.add(domain)


def validate_sites(data):
    """Extra Caddy sites under home.arpa: static pages from the repo, or LAN proxies."""
    taken = {data["domain"]} | {f"{m}.{data['domain']}" for m in data["members"]}
    if data.get("primaryLogin") is not None:
        login = member_id(data["primaryLogin"])
        require(login == data["admin"] or login not in data["members"],
                "Primary login conflicts with an existing member")
        taken.add(f"{login}.{data['domain']}")
    pages = data.get("pages", {})
    require(isinstance(pages, dict), "pages must be a mapping")
    for name, page in pages.items():
        require(re.fullmatch("[a-z][a-z0-9-]{0,30}", name) and isinstance(page, dict) and set(page) == {"domain"},
                f"Page {name} needs domain only")
        require((PAGES / name / "index.html").is_file(), f"Page {name}: no modules/services/pages/{name}/index.html")
        site_domain("Page", name, page["domain"], taken)
    proxies = data.get("proxies", {})
    require(isinstance(proxies, dict), "proxies must be a mapping")
    for name, proxy in proxies.items():
        require(re.fullmatch("[a-z][a-z0-9-]{0,30}", name) and isinstance(proxy, dict)
                and set(proxy) == {"domain", "upstream"}, f"Proxy {name} needs domain and upstream only")
        site_domain("Proxy", name, proxy["domain"], taken)
        match = re.fullmatch(r"(https?)://(\d+\.\d+\.\d+\.\d+):(\d{1,5})", proxy["upstream"] or "")
        require(match and ipaddress.IPv4Address(match.group(2)).is_private and 0 < int(match.group(3)) < 65536,
                f"Proxy {name}: upstream must be http(s)://PRIVATE-IP:PORT")


def valid_mac(mac):
    return bool(isinstance(mac, str) and re.fullmatch("[0-9a-f]{2}(:[0-9a-f]{2}){5}", mac)
                and mac != "00:00:00:00:00:00" and not int(mac[:2], 16) & 1)


def validate_wifi(wifi):
    require(isinstance(wifi, dict) and set(wifi) == {"ssid", "mac"}, "Wi-Fi needs ssid and mac only")
    ssid = wifi["ssid"]
    # The SSID is public and lands in wpa_supplicant.conf inside double quotes.
    require(isinstance(ssid, str) and 1 <= len(ssid.encode()) <= 32 and ssid.isprintable()
            and not set(ssid) & {'"', "\\"}, "Unsupported Wi-Fi network name")
    require(valid_mac(wifi["mac"]), "Invalid Wi-Fi permanent MAC")


def valid_psk(psk):
    return bool(re.fullmatch(r"[\x20-\x7e]{8,63}|[0-9a-fA-F]{64}", psk or ""))


def nm_fields(text):
    # nmcli terse output escapes ':' and '\' inside values.
    return [re.sub(r"\\(.)", r"\1", part) for part in re.split(r"(?<!\\):", text)]


def wifi_connection():
    """The ISO's active NetworkManager Wi-Fi: (ssid, permanent MAC, PSK), or a reason it cannot be reused."""
    try:
        active = output("nmcli", "-t", "-f", "NAME,TYPE,DEVICE", "connection", "show", "--active")
    except (OSError, sp.CalledProcessError):
        return None, "NetworkManager is not running"
    for line in active.splitlines():
        fields = nm_fields(line)
        if len(fields) != 3 or fields[1] != "802-11-wireless":
            continue
        name, _, device = fields

        def get(field, name=name):
            value = output("nmcli", "-s", "-t", "-g", field, "connection", "show", "id", name)
            return nm_fields(value)[0] if value else ""

        ssid, security = get("802-11-wireless.ssid"), get("802-11-wireless-security.key-mgmt")
        if security not in ("wpa-psk", "sae"):
            return None, f"Wi-Fi {ssid or name} uses {security or 'no'} security; only WPA2/WPA3 personal is supported"
        psk = get("802-11-wireless-security.psk")
        if not valid_psk(psk):
            return None, f"The ISO did not store a usable password for {ssid}"
        mac = output("ethtool", "-P", device).split()[-1].lower()
        wifi = {"ssid": ssid, "mac": mac}
        try:
            validate_wifi(wifi)
        except ValueError as exc:
            return None, str(exc)
        return (wifi, psk), None
    return None, "The ISO is not connected to Wi-Fi"


def fingerprint(key):
    require(KEY.fullmatch(key), "Provide a single OpenSSH public key without options")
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
