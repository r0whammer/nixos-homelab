"""Human confirmation over a Caddy-only socket after same-site Hermes authentication."""
import html
from http.server import BaseHTTPRequestHandler, HTTPServer
import re
import secrets
import socket
import sqlite3
import time
from urllib.parse import parse_qs

import ledger


def snapshot(db, member, number):
    ledger.require_access(db, member, "approve")
    result = ledger.handle(db, "@operator", {"operation": "review", "id": number})
    if result["request"]["state"] != "pending":
        raise ValueError
    return result


def decide(db, member, expected):
    with db:
        db.execute("BEGIN IMMEDIATE")
        number = expected["request"]["id"]
        if snapshot(db, member, number) != expected:
            raise ValueError
        result = ledger.handle(db, "@operator", dict(operation="approve", id=number,
                                                     reviewed=[r["id"] for r in expected["related"]]))
        if result.get("state") != "approved":
            raise ValueError
        db.execute("INSERT INTO decisions(request,member) VALUES (?,?)", (number, member))


def describe(row):
    return html.escape(f"#{row['id']} · {row['member']} · {row['entity']} ({row['area']}) "
                       f"daily {row['action']} at {row['time']} · {row['state']}")


class Review(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def page(self, body, status=200):
        data = ('<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
                '<title>Household review</title><style>body{margin:8vh auto;padding:1rem;max-width:36rem;'
                'background:#141424;color:#f5f3ff;font:17px/1.6 system-ui}button{background:#c6beff;'
                'border:0;border-radius:1rem;padding:1rem;font:inherit;color:#19172e}</style>'
                '<main><strong>Hermes · Household</strong>' + body + '</main>').encode()
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; "
                         "frame-ancestors 'none'; form-action 'self'; base-uri 'none'")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        try:
            member = self.headers["X-Household-Member"]
            host = ledger.ACCESS[member]["domain"]
            match = re.fullmatch(r"/household/([1-9][0-9]{0,15})", self.path)
            if not match or self.headers["Host"] != host:
                raise ValueError
            number = int(match[1])
            tokens = self.server.tokens
            now = time.monotonic()
            for key in list(tokens):
                if tokens[key][0] < now:
                    del tokens[key]
            if self.command == "POST":
                if self.headers["Origin"] != "https://" + host or self.headers.get_content_type() != "application/x-www-form-urlencoded":
                    raise ValueError
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size < 256:
                    raise ValueError
                token = parse_qs(self.rfile.read(size).decode())["confirm"][0]
                _, actor, data = tokens.pop(token)
                if member != actor or number != data["request"]["id"]:
                    raise ValueError
                decide(self.server.db, member, data)
                self.page(f"<h1>Request #{number} approved</h1><p>Decision recorded. No device was changed.</p>")
                return
            data = snapshot(self.server.db, member, number)
            if len(tokens) >= 64:
                tokens.pop(next(iter(tokens)))
            token = secrets.token_urlsafe(32)
            tokens[token] = (now + 300, member, data)
            related = "".join(f"<li>{row['match']} · {describe(row)}</li>" for row in data["related"])
            self.page(f"<h1>Review request #{number}</h1><p>{describe(data['request'])}</p>"
                      + (f"<h2>Related requests</h2><ul>{related}</ul>" if related else "<p>No related requests.</p>")
                      + "<p>Approval records a decision only. No device will change.</p>"
                      + f'<form method="post"><button name="confirm" value="{token}">Approve #{number}</button></form>')
        except (ValueError, KeyError, TypeError, sqlite3.Error):
            self.page("<h1>Review unavailable</h1><p>Check your permissions or reopen the pending request.</p>", 403)

    do_POST = do_GET


class Server(HTTPServer):
    address_family = socket.AF_UNIX

    def get_request(self):
        client, _ = self.socket.accept()
        client.settimeout(5)
        return client, ("local", 0)


if __name__ == "__main__":
    with Server("", Review, bind_and_activate=False) as server:
        server.socket.close()
        server.socket = socket.socket(fileno=3)
        server.tokens = {}
        server.db = ledger.connect("/var/lib/household/requests.sqlite")
        server.serve_forever()
