"""Short-lived, write-once HA enrollment. Caddy authenticates the primary operator."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import os
from pathlib import Path
import re
import secrets
import socket
import tempfile
import time
from urllib.parse import parse_qs


ROUTE = '/household/credentials/home-assistant'
DEST = Path('/var/lib/homelab/family-ha/access')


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


class Prompt(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def page(self, code, content):
        body = ('<!doctype html><html lang="en"><meta charset="utf-8">'
                '<meta name="viewport" content="width=device-width, initial-scale=1">'
                '<title>Family Hermes · Home Assistant</title>'
                '<style>body{background:#101921;color:#eef6fa;font:17px/1.5 system-ui;'
                'max-width:30rem;margin:9vh auto;padding:1.5rem}small{color:#92dacf}h1{line-height:1.2}'
                'input,button{box-sizing:border-box;width:100%;padding:.8rem;font:inherit;'
                'border:1px solid #91adaf;border-radius:.5rem;margin:.5rem 0}button{cursor:pointer;'
                'background:#92dacf;color:#102321;font-weight:650}a{color:#92dacf}</style>'
                '<main><small>FAMILY HERMES / SERVER SETUP</small><h1>Home Assistant</h1>'
                + content + '</main></html>').encode()
        self.send_response(code)
        if code == 303:
            self.send_header('Location', ROUTE)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Content-Security-Policy', "default-src 'none'; style-src 'unsafe-inline'; "
                         "frame-ancestors 'none'; form-action 'self'; base-uri 'none'")
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        correct_site = self.path == ROUTE and self.headers.get_all('Host') == [self.server.host]
        if self.command == 'POST':
            try:
                self.submit(correct_site)
            except (ValueError, KeyError, OSError):
                return self.page(403, 'Save not confirmed. Reopen the setup page to check.')
            return self.page(303, 'Saved.')
        if not correct_site:
            return self.page(403, 'Unavailable.')
        if os.path.lexists(self.server.dest):
            return self.page(200, '<p>Credential present. No replacement allowed. Connection not tested.</p>')
        nonce = secrets.token_urlsafe(32)
        self.server.challenge = nonce
        self.server.expires = time.monotonic() + 300
        return self.page(200, '<p>Save the Family Hermes token to the home server for the shared '
                         'connector. It inherits the issuing account’s permissions. It is not sent to chat.</p>'
                         '<form method="post" autocomplete="off">'
                         f'<input type="hidden" name="nonce" value="{nonce}">'
                         '<label>Long-lived access token<input name="credential" type="password" '
                         'required maxlength="4096" autocomplete="off" spellcheck="false"></label>'
                         '<button>Save to server</button></form><p>Close this page to cancel.</p>')

    def submit(self, correct_site):
        if self.headers.get('Transfer-Encoding') or len(self.headers.get_all('Content-Length', [])) != 1:
            raise ValueError
        # Consume bounded bodies even on denial: headers and body can arrive separately.
        length = int(self.headers['Content-Length'])
        if not 1 <= length <= 8192:
            raise ValueError
        body = self.rfile.read(length)
        if len(body) != length or length > 4608 or not correct_site:
            raise ValueError
        if (self.headers.get_all('Origin') != ['https://' + self.server.host]
                or self.headers.get_content_type() != 'application/x-www-form-urlencoded'):
            raise ValueError
        form = parse_qs(body.decode('ascii'), strict_parsing=True,
                        max_num_fields=2, keep_blank_values=True)
        if not self.server.challenge or form['nonce'] != [self.server.challenge]:
            raise ValueError
        self.server.challenge = None
        if time.monotonic() >= self.server.expires:
            raise ValueError
        value = form['credential'][0]
        if not 80 <= len(value) <= 4096 or not re.fullmatch(r'[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+', value):
            raise ValueError
        install(self.server.dest, value)

    do_POST = do_GET


class Server(HTTPServer):
    address_family = socket.AF_UNIX
    challenge = None

    def __init__(self, path, host, dest):
        self.host, self.dest = host, dest
        super().__init__(path, Prompt)

    def server_bind(self):
        self.socket.bind(self.server_address)

    def get_request(self):
        client, _ = self.socket.accept()
        client.settimeout(5)
        return client, ('local', 0)

    def handle_error(self, *args):
        pass  # Never log request data or tracebacks.


if __name__ == '__main__':
    path = '/run/hermes-enroll/prompt.sock'
    with Server(path, os.environ['ENROLL_HOST'], DEST) as server:
        os.chmod(path, 0o660)
        server.serve_forever()
