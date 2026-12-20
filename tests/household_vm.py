"""Run inside the throwaway VM as real system users."""
import json
import socket
import sys

op = sys.argv[1]
req = dict(operation=op, entity="light.porch", area="porch", time="22:00",
           action="off" if op == "propose" else "on")
if op == "approve":
    req = dict(operation=op, id=1, reviewed=[])
with socket.socket(socket.AF_UNIX) as sock:
    sock.connect("/run/household/requests.sock")
    sock.sendall(json.dumps(req).encode()+b"\n")
    result = json.loads(sock.makefile("rb").readline())
if op == "propose":
    assert result["state"] == "pending"
elif op == "check":
    assert result["related"][0]["member"] == "sam"
    assert result["related"][0]["match"] == "possible conflict"
else:
    assert "error" in result
