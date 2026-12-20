"""Trusted operator gateways submit commands after a native one-time decision."""
import codecs
import json
import os
import re
import secrets
import socket
import tempfile
import threading
import time
import socketserver
import struct
import subprocess

USERS = json.loads(os.getenv("OPS_USERS", "{}"))


PAGE_SIZE = 64 * 1024
RETAIN_LIMIT = 8 * 1024 * 1024
jobs = {}
lock = threading.Lock()


def capture(command, script, *, directory="/var/tmp"):
    # A memory-backed stdin avoids a pipe deadlock if Bash writes before reading
    # the entire script. Drain even after reaching the limit so the job can exit.
    with os.fdopen(os.memfd_create("server-script"), "w+b") as source:
        source.write(script.encode()+b"\n")
        source.seek(0)
        with subprocess.Popen(command, stdin=source, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT) as proc:
            # Keep raw bytes in an anonymous private file, not in the service heap.
            spool = tempfile.TemporaryFile(dir=directory)
            try:
                size = 0
                while block := proc.stdout.read(PAGE_SIZE):
                    if size < RETAIN_LIMIT:
                        spool.write(block[:RETAIN_LIMIT-size])
                    size += len(block)
                code = proc.wait()
                spool.flush()
                return dict(state=f"exit {code}", exit_code=code, spool=spool, total_bytes=size)
            except BaseException:
                spool.close()
                raise


def page(result, offset=0):
    if type(offset) is not int or offset < 0:
        raise ValueError
    if "spool" not in result:
        if offset:
            raise ValueError
        return dict(result)
    total = result["total_bytes"]
    retained = min(total, RETAIN_LIMIT)
    if offset and offset >= retained:
        raise ValueError
    raw = os.pread(result["spool"].fileno(), PAGE_SIZE, offset)
    # Leave a partial UTF-8 character for the next page, including its first byte.
    decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
    output = decoder.decode(raw, final=offset+len(raw) == retained)
    end = offset + len(raw) - len(decoder.getstate()[0])
    return dict(state=result["state"], exit_code=result["exit_code"], offset=offset,
                next_offset=end if end < retained else None, total_bytes=total,
                retained_bytes=retained, truncated=total > retained, output=output)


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
            if "spool" in job["result"]:
                job["result"]["spool"].close()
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
            return dict(id=data["id"], **page(job["result"], data.get("offset", 0)))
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
