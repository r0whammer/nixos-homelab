"""Reset the native Hermes basic provider and invalidate existing sessions."""
import base64
from getpass import getpass
import hashlib
import json
import os
from pathlib import Path
import sys

from machine import member_id
from credentials import atomic


def password_hash(password):
    salt = os.urandom(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=16384, r=8, p=1, dklen=32)
    return "scrypt$16384$8$1$" + "$".join(base64.b64encode(v).decode() for v in (salt, digest))


if __name__ == "__main__":
    name = member_id(sys.argv[1])
    slot = json.loads(Path("/etc/homelab/machine.json").read_text())["members"][name]
    while True:
        password = getpass("New Hermes password (at least 14 bytes, hidden): ")
        if not 14 <= len(password.encode()) <= 72:
            print(f"That was {len(password.encode())} bytes. Use 14 to 72; a few words with spaces works well.")
            continue
        if password != getpass("Repeat password: "):
            print("The passwords did not match. Try again.")
            continue
        break
    atomic(Path("/var/lib/homelab/secrets", name, "owner"), password_hash(password))
