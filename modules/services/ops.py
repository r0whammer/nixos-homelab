"""Ephemeral server requests. Only the Caddy socket can confirm a pending operation."""
import base64
import hashlib
import hmac
import html
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import re
import secrets
import socket
import socketserver
import struct
import subprocess
import threading
import time
from urllib.parse import parse_qs

USERS = json.loads(os.getenv("OPS_USERS", "{}"))
APPROVERS = json.loads(os.getenv("OPS_APPROVERS", "{}"))
pending = {}
lock = threading.RLock()
failures = {}


def password_ok(actor, password):
    encoded = (Path("/var/lib/homelab/secrets") / actor / "owner").read_text().strip()
    if not encoded.startswith("scrypt$16384$8$1$"):
        return False
    salt, expected = map(base64.b64decode, encoded.split("$")[4:])
    actual = hashlib.scrypt(password.encode(), salt=salt, n=16384, r=8, p=1, dklen=32)
    return hmac.compare_digest(actual, expected)


def expire():
    now = time.monotonic()
    for key, row in list(pending.items()):
        if row["expires"] < now:
            del pending[key]


REVIEW_PATH = re.compile(r"/server/([a-f0-9]{32})(?:/|[^/a-f0-9].*)?$")


def request_host(value):
    host = (value or "").strip().lower()
    if host.count(":") == 1:
        host = host.rsplit(":", 1)[0]
    return host


def parse_review_path(path):
    raw = (path or "").split("?", 1)[0]
    if raw in ("/server", "/server/"):
        return "list", None
    match = REVIEW_PATH.fullmatch(raw)
    if match:
        return "review", match[1]
    return None, None


def request(actor, data):
    if actor not in USERS.values() or not APPROVERS:
        raise ValueError
    op = data["operation"]
    if op == "permissions":
        return {"permissions": subprocess.check_output(
            ["/run/current-system/sw/bin/household", "permissions"], timeout=5, text=True)}
    with lock:
        expire()
        if op == "status":
            row = pending[data["id"]]
            if actor != row["actor"] and actor not in APPROVERS:
                raise ValueError
            return {"state": row["state"]}
        if op == "pending" and actor in APPROVERS:
            return {"requests": [{"from": row["actor"], "review": f"https://{APPROVERS[actor]}/server/{key}"}
                                 for key, row in pending.items() if row["state"] == "pending"]}
        if op != "propose" or sum(row["actor"] == actor for row in pending.values()) >= 20:
            raise ValueError
        script = data["script"]
        if not isinstance(script, str) or not script.strip() or not re.fullmatch(r"[ -~\n]{1,16384}", script):
            raise ValueError
        key = secrets.token_hex(16)
        pending[key] = dict(actor=actor, script=script, expires=time.monotonic()+600, state="pending", tokens={})
        return {"id": key, "state": "pending", "expires_in_minutes": 10,
                "review": [f"https://{domain}/server/{key}" for domain in APPROVERS.values()]}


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


def execute(key, script):
    # The script travels on stdin, never in argv or a unit description.
    proc = subprocess.Popen(["/run/current-system/sw/bin/systemd-run", "--quiet", "--wait", "--pipe",
                             "--collect", "--property=RuntimeMaxSec=15min", "--working-directory=/",
                             "--setenv=HOME=/root", "--setenv=PATH=/run/current-system/sw/bin",
                             "/run/current-system/sw/bin/bash", "--noprofile", "--norc", "-euo", "pipefail", "-s"],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    output = bytearray()
    try:
        proc.stdin.write(script.encode()+b"\n")
        proc.stdin.close()
    except BrokenPipeError:
        pass
    while chunk := proc.stdout.read(8192):
        output.extend(chunk[:max(0, 32768-len(output))])
    code = proc.wait()
    with lock:
        if key in pending:
            pending[key].update(state=f"exit {code}", output=output.decode(errors="replace"), expires=time.monotonic()+600)


class Browser(HTTPServer):
    address_family = socket.AF_UNIX

    def get_request(self):
        conn, _ = self.socket.accept()
        conn.settimeout(5)
        return conn, ("local", 0)

    def handle_error(self, *args):
        pass


class Review(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def page(self, body, status=200):
        content = ('<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
                   '<title>Server review</title><style>body{background:#102431;color:white;font:17px/1.5 system-ui;'
                   'margin:auto;padding:1rem;max-width:48rem}pre{background:#05131a;padding:1em;overflow:auto}'
                   'input,button{padding:1em;margin:.5em;font:inherit}strong{color:#ffc395}</style>'
                   '<h1>Hermes server review</h1>'+body).encode()
        self.send_response(status)
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'")
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self):
        try:
            actor = self.headers["X-Server-Member"]
            domain = APPROVERS[actor]
            kind, key = parse_review_path(self.path)
            if request_host(self.headers["Host"]) != domain:
                raise ValueError
            if kind is None:
                self.page("This review link is incomplete or no longer available. Ask Hermes for a new review link.", 403)
                return
            if kind == "list":
                if self.command != "GET":
                    raise ValueError
                with lock:
                    expire()
                    rows = [(item, row) for item, row in pending.items() if row["state"] == "pending"]
                if not rows:
                    self.page("<p>No server requests are waiting for review.</p>")
                    return
                items = "".join(
                    f'<li><a style="color:white" href="/server/{item}">Review request from {html.escape(row["actor"])}</a></li>'
                    for item, row in rows)
                self.page("<p>Pending server requests:</p><ul>"+items+"</ul>")
                return
            with lock:
                expire()
                row = pending.get(key)
                if row is None:
                    self.page("This review link is no longer available. Ask Hermes for a new review link.", 403)
                    return
                if self.command == "POST":
                    self.confirm(actor, domain, key, row)
                body = f'<p>Requested by {html.escape(row["actor"])} · {row["state"]}</p>'
                body += '<pre>'+html.escape(row["script"])+'</pre>'
                if row["state"] == "pending":
                    token = secrets.token_urlsafe(32)
                    row["tokens"][actor] = token
                    body += ('<strong>Full root access. Check every line, including files and downloads. '
                             'Reject anything you do not understand.</strong>'
                             '<form method="post" action="/server/'+key+'"><input type="hidden" name="token" value="'+token+'">'
                             '<p>Confirm with your personal Hermes password. Never paste it into chat.</p>'
                             '<input type="password" name="password" required autocomplete="current-password">'
                             '<button name="action" value="reject">Reject</button>'
                             '<button name="action" value="run">Run as root</button></form>')
                elif row["state"] == "running":
                    body += f'<a style="color:white" href="/server/{key}">Refresh result</a>'
                elif "output" in row:
                    body += '<p>First 32 KiB. Check for secrets before sharing.</p><pre>'+html.escape(row["output"])+'</pre>'
            self.page(body)
        except Exception:
            self.page("Unavailable. Check the password and permissions or reopen the review link.", 403)

    def confirm(self, actor, domain, key, row):
        size = int(self.headers.get("Content-Length", "0"))
        if (self.headers["Origin"] != "https://"+domain or row["state"] != "pending"
                or self.headers.get_content_type() != "application/x-www-form-urlencoded" or not 0 < size <= 1024):
            raise ValueError
        form = parse_qs(self.rfile.read(size).decode(), strict_parsing=True)
        if not secrets.compare_digest(row["tokens"].pop(actor), form["token"][0]):
            raise ValueError
        now = time.monotonic()
        failures[actor] = [t for t in failures.get(actor, []) if now-t < 300]
        if len(failures[actor]) >= 5:
            raise ValueError
        if not password_ok(actor, form["password"][0]):
            failures[actor].append(now)
            raise ValueError
        if time.monotonic() >= row["expires"]:
            raise ValueError
        failures[actor].clear()
        row["tokens"].clear()
        row["state"] = "rejected"
        if form["action"] == ["run"]:
            row.update(state="running", expires=now+1200)
            threading.Thread(target=execute, args=(key,row["script"]), daemon=True).start()

    do_POST = do_GET


if __name__ == "__main__":
    with socketserver.UnixStreamServer("/run/hermes-ops/submit", Submit) as submit:
        os.chmod(submit.server_address, 0o660)
        threading.Thread(target=submit.serve_forever, daemon=True).start()
        with Browser("", Review, bind_and_activate=False) as server:
            server.socket.close()
            server.socket = socket.socket(fileno=3)
            server.serve_forever()
