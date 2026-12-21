import os
from pathlib import Path
import socket
import tempfile
import unittest

from modules.services import enroll


class Enrollment(unittest.TestCase):
    def test_write_once(self):
        self.assertTrue(hasattr(enroll, 'receive'))
        with tempfile.TemporaryDirectory() as d:
            dest = Path(d) / 'access'
            def exchange(data, uid=os.getuid()):
                left, right = socket.socketpair()
                with left, right:
                    right.sendall(data)
                    right.shutdown(socket.SHUT_WR)
                    enroll.receive(left, uid, dest)
                    left.shutdown(socket.SHUT_WR)
                    return right.recv(100)
            value = b'.'.join([b'demo' * 10] * 3)
            packet = len(value).to_bytes(2, 'big') + value
            for bad in (b'', packet[:-1], packet + b'x', packet[:-1] + b'!', b'\xff\xff'):
                self.assertNotEqual(exchange(bad), b'OK')
                self.assertFalse(dest.exists())
            self.assertNotEqual(exchange(packet, os.getuid()+1), b'OK')
            self.assertFalse(dest.exists())
            self.assertEqual(exchange(packet), b'OK')
            self.assertNotEqual(exchange(packet.replace(b'demo', b'test')), b'OK')
            self.assertEqual(dest.read_bytes(), value)
            self.assertEqual(dest.stat().st_mode & 0o777, 0o600)

    def test_no_tool_supplied_values(self):
        from modules.services import household
        from unittest.mock import patch
        with patch.dict(os.environ, {'SERVER_REQUESTS': '1', 'HA_ENROLL_HOME': '/test'}, clear=True):
            for op in ('test_prompt', 'enroll_ha'):
                with self.assertRaises(ValueError):
                    household.server_request({'operation': op, 'script': 'not allowed'})
            self.assertTrue(hasattr(household, 'native_prompt'))
