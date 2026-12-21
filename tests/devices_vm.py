"""Test real service credentials, socket activation and caller identity without HA."""
import json
import socket
import sys

with socket.socket(socket.AF_UNIX) as sock:
    sock.settimeout(12)
    sock.connect('/run/family-ha.sock')
    sock.sendall(b'{"operation":"list"}\n')
    result = json.loads(sock.makefile('rb').readline())
    if sys.argv[1] == 'allowed':
        assert result == {'lights': {}, 'groups': [], 'controls': False}
    else:
        assert 'error' in result
