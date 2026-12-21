import http.client
import os
from pathlib import Path
import re
import secrets
import socket
import tempfile
import threading
import unittest
from urllib.parse import urlencode

from modules.services import enroll


HOST = 'alex.hermes.home.arpa'
ROUTE = '/household/credentials/home-assistant'


class Enrollment(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dest = Path(tmp.name) / 'access'
        self.sock = str(Path(tmp.name) / 'prompt.sock')
        self.server = enroll.Server(self.sock, HOST, self.dest)
        self.addCleanup(self.server.server_close)
        worker = threading.Thread(target=self.server.serve_forever, args=(0.02,), daemon=True)
        worker.start()
        self.addCleanup(self.server.shutdown)
        self.fixture = '.'.join(secrets.token_urlsafe(35) for _ in range(3))

    def request(self, body=None, path=ROUTE, **headers):
        conn = http.client.HTTPConnection(HOST, timeout=2)
        conn.sock = socket.socket(socket.AF_UNIX)
        conn.sock.settimeout(2)
        conn.sock.connect(self.sock)
        base = {'Host': HOST, 'Origin': 'https://' + HOST,
                'Content-Type': 'application/x-www-form-urlencoded'}
        conn.request('GET' if body is None else 'POST', path, body, base | headers)
        response = conn.getresponse()
        data = response.read().decode()
        conn.close()
        self.assertNotIn(self.fixture, data + str(response.headers))
        self.assertEqual(response.getheader('Cache-Control'), 'no-store')
        return response.status, data

    def form(self):
        status, data = self.request()
        self.assertEqual(status, 200)
        self.assertIn('type="password"', data)
        return urlencode({'nonce': re.search('name="nonce" value="([^"]+)"', data)[1],
                          'credential': self.fixture})

    def test_save_once(self):
        body = self.form()
        self.assertEqual(self.request(body)[0], 303)
        self.assertEqual(self.dest.read_text(), self.fixture)
        self.assertEqual(self.dest.stat().st_mode & 0o777, 0o600)
        self.assertNotIn('<form', self.request()[1])
        self.assertNotEqual(self.request(body)[0], 303)

    def test_deny_cross_origin_and_bad_input(self):
        for overrides in ({'Origin': 'https://kitchen.hermes.home.arpa'}, {'Host': 'other'},
                          {'Content-Type': 'text/plain'}, {'Origin': ''}):
            self.assertEqual(self.request(self.form(), **overrides)[0], 403)
        for body in ('nonce=bad', self.form() + '&destination=elsewhere', 'x'*4700,
                     self.form().replace(self.fixture, 'not-a-token')):
            self.assertEqual(self.request(body)[0], 403)
        self.assertFalse(self.dest.exists())

    def test_separate_body_and_short_read(self):
        import time
        for origin, missing in [('https://other.home.arpa', 0), ('https://' + HOST, 1)]:
            payload = self.form().encode()
            with socket.socket(socket.AF_UNIX) as peer:
                peer.settimeout(2)
                peer.connect(self.sock)
                peer.sendall((f'POST {ROUTE} HTTP/1.0\r\nHost: {HOST}\r\nOrigin: {origin}\r\n'
                              'Content-Type: application/x-www-form-urlencoded\r\n'
                              f'Content-Length: {len(payload) + missing}\r\n\r\n').encode())
                time.sleep(0.05)
                peer.sendall(payload)
                peer.shutdown(socket.SHUT_WR)
                with http.client.HTTPResponse(peer) as reply:
                    reply.begin()
                    self.assertEqual(reply.status, 403)
            self.assertFalse(self.dest.exists())

    def test_expired_and_superseded(self):
        body = self.form()
        fresh = self.form()
        self.assertEqual(self.request(body)[0], 403)
        from unittest.mock import patch
        with patch('time.monotonic', return_value=10**12):
            self.assertEqual(self.request(fresh)[0], 403)
        self.assertFalse(self.dest.exists())

    def test_no_replacement_even_after_render(self):
        body = self.form()
        self.dest.write_text('previous')
        self.assertEqual(self.request(body)[0], 403)
        self.assertEqual(self.dest.read_text(), 'previous')
        self.assertCountEqual(os.listdir(self.dest.parent), ["access", "prompt.sock"])
