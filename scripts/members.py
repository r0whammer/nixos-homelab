"""Reserve service UIDs and ports permanently while a member is disabled."""
import json
from pathlib import Path
import sys

from credentials import atomic, configure, provider_input
from machine import member_id, require, validate
from prompt import choose


def change(data, action, name):
    member_id(name)
    active = data["members"]
    disabled = data.setdefault("disabled", {})
    if action == "add":
        require(name not in active, "Already enabled")
        if name in disabled:
            active[name] = disabled.pop(name)
            if name in data.get("disabledRooms", {}):
                data.setdefault("rooms", {})[name] = data["disabledRooms"].pop(name)
        else:
            used = set(active.values()) | set(disabled.values())
            require(len(used) < 99, "No free slot")
            active[name] = min(set(range(1, 100)) - used)
    else:
        require(name in active and name != data["admin"], "Cannot disable this member")
        disabled[name] = active.pop(name)
        if name in data.get("approvers", []):
            data["approvers"].remove(name)
        if name in data.get("rooms", {}):
            data.setdefault("disabledRooms", {})[name] = data["rooms"].pop(name)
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
            require(choose("Existing data found for this member",
                           ["Reuse existing data and credentials", "Cancel"], 1) == 1, "Cancelled")
        else:
            configure(path, provider_input())
    atomic(file, json.dumps(data, indent=2))
