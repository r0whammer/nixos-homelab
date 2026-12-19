"""Reserve service UIDs and ports permanently while a member is disabled."""
import json
from pathlib import Path
import sys

from credentials import atomic, configure, provider_input
from machine import member_id, require, validate


def change(data, action, name):
    member_id(name)
    active = data["members"]
    disabled = data.setdefault("disabled", {})
    if action == "add":
        require(name not in active, "Already enabled")
        if name in disabled:
            active[name] = disabled.pop(name)
        else:
            used = set(active.values()) | set(disabled.values())
            require(len(used) < 99, "No free slot")
            active[name] = min(set(range(1, 100)) - used)
    else:
        require(name in active and name != data["admin"], "Cannot disable this member")
        disabled[name] = active.pop(name)
    return data


if __name__ == "__main__":
    file = Path("/etc/homelab/machine.json")
    data = json.loads(file.read_text())
    action, name = sys.argv[1:]
    existing = name in data.get("disabled", {})
    validate(change(data, action, name))
    if action == "add":
        path = Path("/var/lib/homelab/secrets") / name
        if existing and path.exists():
            require(input("Type REENABLE to reuse the existing data and credentials: ") == "REENABLE", "Cancelled")
        else:
            configure(path, provider_input())
    atomic(file, json.dumps(data, indent=2))
