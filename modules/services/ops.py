"""Trusted operator gateways submit commands after a native one-time decision."""
import json
import os
import re
import secrets
import socket
import threading
import time
import socketserver
import struct
import subprocess

USERS = json.loads(os.getenv("OPS_USERS", "{}"))


jobs = {}
lock = threading.Lock()


def execute(key, script):
    # Send the approved script on stdin. Keep command output out of chat and logs.
    state = "failed"
    try:
        proc = subprocess.run([
            "/run/current-system/sw/bin/systemd-run", "--quiet", "--wait", "--pipe", "--collect",
            "--property=RuntimeMaxSec=15min", "--working-directory=/", "--setenv=HOME=/root",
            "--setenv=PATH=/run/current-system/sw/bin", "/run/current-system/sw/bin/bash",
            "--noprofile", "--norc", "-euo", "pipefail", "-s",
        ], input=script.encode()+b"\n", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        state = f"exit {proc.returncode}"
    finally:
        with lock:
            jobs[key].update(state=state, expires=time.monotonic()+600)


def request(actor, data):
    if actor not in USERS.values():
        raise ValueError
    op = data["operation"]
    if op == "permissions":
        return {"permissions": subprocess.check_output(
            ["/run/current-system/sw/bin/household", "permissions"], timeout=5, text=True)}
    with lock:
        for key, job in list(jobs.items()):
            if job["expires"] < time.monotonic():
                del jobs[key]
        if op == "status":
            job = jobs[data["id"]]
            if actor != job["actor"]:
                raise ValueError
            return {"state": job["state"]}
        if op != "execute" or sum(job["actor"] == actor for job in jobs.values()) >= 20:
            raise ValueError
        script = data["script"]
        if not isinstance(script, str) or not script.strip() or not re.fullmatch(r"[ -~\n]{1,16384}", script):
            raise ValueError
        key = secrets.token_hex(16)
        jobs[key] = dict(actor=actor, state="running", expires=float("inf"))
        threading.Thread(target=execute, args=(key, script), daemon=True).start()
        return {"id": key, "state": "running"}


class Submit(socketserver.StreamRequestHandler):
    def handle(self):
        self.connection.settimeout(4)
        try:
            _, uid, _ = struct.unpack("3i", self.connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
            actor = USERS[str(uid)]
            result = request(actor, json.loads(self.rfile.readline(40000)))
        except Exception:
            result = {"error": "Request rejected or expired"}
        self.wfile.write(json.dumps(result).encode()+b"\n")


if __name__ == "__main__":
    with socketserver.UnixStreamServer("/run/hermes-ops/submit", Submit) as submit:
        os.chmod(submit.server_address, 0o660)
        submit.serve_forever()
