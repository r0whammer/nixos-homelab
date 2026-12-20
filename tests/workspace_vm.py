import socket
import sys


def run(command):
    with socket.socket(socket.AF_UNIX) as sock:
        sock.settimeout(30)
        sock.connect("/run/work-trent.sock")
        sock.sendall(command.encode())
        sock.shutdown(socket.SHUT_WR)
        return sock.makefile("rb").read().decode()


if sys.argv[1] == "room":
    try:
        run("pwd")
    except PermissionError:
        pass
    else:
        raise AssertionError("room accessed a personal workspace")
else:
    out = run("set -e; test \"$PWD\" = /workspace; test \"$HOME\" = /workspace; test ! -e /etc/homelab; test ! -e /var/lib/hermes-trent; "
              "test ! -e /run/credentials; test ! -e /run/household; "
              "python3 -c 'print(6*7)' > example")
    assert "Exit status 0" in out, out
    assert "42" in run("mkdir -p docs && mv example docs/ && echo edited >> docs/example && cat /workspace/docs/example | grep -B1 edited")

import json
with socket.socket(socket.AF_UNIX) as sock:
    try:
        sock.connect("/run/hermes-ops/submit")
    except PermissionError:
        assert sys.argv[1] == "room"
    else:
        assert sys.argv[1] == "personal"
        sock.sendall(json.dumps(dict(operation="execute", script="id -u | tee /run/test-ops-complete; echo diagnostic >&2; printf '%070000d' 0; echo tail; exit 7")).encode()+b"\n")
        job = json.loads(sock.makefile("rb").readline())
        assert job["state"] == "running"

if sys.argv[1] == "personal":
    import time
    for _ in range(60):
        time.sleep(0.2)
        with socket.socket(socket.AF_UNIX) as sock:
            sock.connect("/run/hermes-ops/submit")
            sock.sendall(json.dumps(dict(operation="status", id=job["id"])).encode()+b"\n")
            result = json.loads(sock.makefile("rb").readline())
        if result["state"] != "running":
            break
    assert result["exit_code"] == 7 and not result["truncated"], result
    assert result["output"].startswith("0\ndiagnostic\n")
    assert result["next_offset"] == len(result["output"]) == 65536
    with socket.socket(socket.AF_UNIX) as sock:
        sock.connect("/run/hermes-ops/submit")
        sock.sendall(json.dumps(dict(operation="status", id=job["id"], offset=result["next_offset"])).encode()+b"\n")
        last = json.loads(sock.makefile("rb").readline())
    assert last["next_offset"] is None and last["output"].endswith("tail\n")
    assert len(result["output"] + last["output"]) == result["total_bytes"]

if sys.argv[1] == "personal":
    assert "Exit status 0" in run("set -e; for x in recipes manuals home-automation projects family-documents; do echo test > /shared/$x/probe; done")
