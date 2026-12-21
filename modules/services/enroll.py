"""One-time credential receiver for the primary operator. No HTTP listener."""
import os
from pathlib import Path
import re
import socket
import struct
import tempfile

DEST = Path("/var/lib/homelab/family-ha/access")


def install(dest, value):
    # Publish only complete writes. Hard linking fails if the destination exists.
    with tempfile.NamedTemporaryFile(dir=dest.parent) as tmp:
        os.fchmod(tmp.fileno(), 0o600)
        tmp.write(value.encode('ascii'))
        tmp.flush()
        os.fsync(tmp.fileno())
        os.link(tmp.name, dest)
    fd = os.open(dest.parent, os.O_DIRECTORY | os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def receive(client, uid, dest):
    _, peer, _ = struct.unpack('3i', client.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
    if peer != uid or os.path.lexists(dest):
        return
    client.settimeout(5)
    with client.makefile('rb') as reader:
        header = reader.read(2)
        length = int.from_bytes(header, 'big')
        if len(header) != 2 or not 80 <= length <= 4096:
            return
        value = reader.read(length)
        if len(value) != length or reader.read(1):
            return
        if not re.fullmatch(rb'[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+', value):
            return
        install(dest, value.decode('ascii'))
        client.sendall(b'OK')


if __name__ == '__main__':
    path = '/run/hermes-enroll/prompt.sock'
    uid = int(os.environ['ENROLL_UID'])
    with socket.socket(socket.AF_UNIX) as server:
        server.bind(path)
        os.chmod(path, 0o660)
        server.listen(2)
        while not os.path.lexists(DEST):
            client, _ = server.accept()
            with client:
                try:
                    receive(client, uid, DEST)
                except OSError:
                    pass  # No exception text or user data in logs.
