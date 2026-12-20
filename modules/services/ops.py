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


OUTPUT_LIMIT = 8192
jobs = {}
lock = threading.Lock()


def capture(command, script):
    # A memory-backed stdin avoids a pipe deadlock if Bash writes before reading
    # the entire script. Drain even after reaching the limit so the job can exit.
    with os.fdopen(os.memfd_create("server-script"), "w+b") as source:
        source.write(script.encode()+b"\n")
        source.seek(0)
        with subprocess.Popen(command, stdin=source, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT) as proc:
            output = proc.stdout.read(OUTPUT_LIMIT)
            truncated = False
            while proc.stdout.read(65536):
                truncated = True
            code = proc.wait()
    return dict(state=f"exit {code}", exit_code=code, output=output.decode(errors="replace"),
                truncated=truncated)


def execute(key, script):
    result = {"state": "failed"}
    try:
        result = capture([
            "/run/current-system/sw/bin/systemd-run", "--quiet", "--wait", "--pipe", "--collect",
            "--property=RuntimeMaxSec=15min", "--working-directory=/", "--setenv=HOME=/root",
            "--setenv=PATH=/run/current-system/sw/bin", "/run/current-system/sw/bin/bash",
            "--noprofile", "--norc", "-euo", "pipefail", "-s",
        ], script)
    finally:
        with lock:
            jobs[key].update(result=result, expires=time.monotonic()+600)


def expire():
    now = time.monotonic()
    for key, job in list(jobs.items()):
        if job["expires"] <= now:
            del jobs[key]


class HostServer(socketserver.UnixStreamServer):
    def service_actions(self):
        with lock:
            expire()


def request(actor, data):
    if actor not in USERS.values():
        raise ValueError
    op = data["operation"]
    if op == "permissions":
        return {"permissions": subprocess.check_output(
            ["/run/current-system/sw/bin/household", "permissions"], timeout=5, text=True)}
    with lock:
        expire()
        if op == "status":
            job = jobs[data["id"]]
            if actor != job["actor"]:
                raise ValueError
            return dict(job["result"], id=data["id"])
        if op != "execute" or sum(job["actor"] == actor for job in jobs.values()) >= 20:
            raise ValueError
        script = data["script"]
        if not isinstance(script, str) or not script.strip() or not re.fullmatch(r"[ -~\n]{1,16384}", script):
            raise ValueError
        key = secrets.token_hex(16)
        jobs[key] = dict(actor=actor, result={"state": "running"}, expires=float("inf"))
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
    with HostServer("/run/hermes-ops/submit", Submit) as submit:
        os.chmod(submit.server_address, 0o660)
        submit.serve_forever()
