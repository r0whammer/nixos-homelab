"""Exercise the isolated, primary-only receiver on a disposable VM."""
import socket

value = b'.'.join([b'demo' * 10] * 3)
with socket.socket(socket.AF_UNIX) as sock:
    sock.settimeout(5)
    sock.connect('/run/hermes-enroll/prompt.sock')
    sock.sendall(len(value).to_bytes(2, 'big') + value)
    sock.shutdown(socket.SHUT_WR)
    assert sock.recv(10) == b'OK'
