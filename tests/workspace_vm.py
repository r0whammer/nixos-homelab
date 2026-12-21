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


if sys.argv[1] == "personal":
    assert "Exit status 0" in run('test "$(id -u)" -ne 0')
    assert "Exit status 0" in run("set -e; for x in recipes manuals home-automation projects family-documents; do echo test > /shared/$x/probe; done")
