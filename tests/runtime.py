"""Real packaged services, ephemeral homes, no remote inference or machine activation."""
from contextlib import ExitStack, contextmanager
import errno
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess as sp
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from account import password_hash
from credentials import configure
from probe import status


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@contextmanager
def fixture_home():
    # A gateway child may finish writing .hermes after the launcher exits.
    home = tempfile.TemporaryDirectory()
    try:
        yield home.name
    finally:
        for attempt in range(6):
            try:
                home.cleanup()
                break
            except OSError as error:
                if error.errno != errno.ENOTEMPTY or attempt == 5:
                    raise
                time.sleep(0.25 * (attempt + 1))


def stop(process):
    process.terminate()
    try:
        process.wait(15)
    except sp.TimeoutExpired:
        process.kill()
        process.wait()


def start(stack, base, mode, binary, port, env):
    home = base / mode
    home.mkdir(exist_ok=True)
    env.update(HOME=str(home), CREDENTIALS_DIRECTORY=str(base / "credentials"),
               PATH=os.environ["PATH"], LANG="C.UTF-8")
    env.update(API_SERVER_HOST="127.0.0.1", API_SERVER_PORT=str(port),
               HERMES_HOME=str(home / ".hermes"),
               HERMES_MANAGED="nixos" if env.get("ROOM") else "false",
               HERMES_POLICY=str(ROOT / "modules/services/policy.py"),
               HOUSEHOLD_PLUGIN=str(ROOT / "modules/services/household"),
               MEMBER=base.name, WEB_DOMAIN=base.name+".home.arpa")
    env.setdefault("WEB_PORT", str(free_port()))
    args = ["gateway", "run"]
    process = sp.Popen([sys.executable, ROOT / "modules/services/launch.py", mode, binary, *args],
                       env=env, stdout=sp.DEVNULL, stderr=sp.DEVNULL)
    stack.callback(stop, process)
    for _ in range(150):
        if process.poll() is not None:
            raise RuntimeError(f"{mode} exited with {process.returncode}")
        try:
            if status(port, "/v1/models") in (200, 401, 403):
                return process
        except OSError:
            pass
        time.sleep(1)
    raise RuntimeError(f"{mode} failed readiness")


def main():
    with fixture_home() as directory, ExitStack() as stack:
        instances = []
        for member in ["alice", "bob"]:
            base = Path(directory) / member
            cred = base / "credentials"
            configure(cred, {"model": {"provider": "openrouter", "default": "unconfigured"}})
            port = free_port()
            password = secrets.token_hex(20)
            (cred / "owner").write_text(password_hash(password))
            web = free_port()
            p = start(stack, base, "agent", sys.argv[1], port, {"WEB_PORT":str(web)})
            cookies = login(web, member, password)
            instances.append((web, member, cookies))
            key = (cred / "api").read_text().strip()
            assert status(port, "/v1/models") in (401, 403)
            assert status(port, "/v1/models", key) == 200
            instances[-1] += (port, key,)
        for i, (web, member, cookies, port, key) in enumerate(instances):
            foreign = instances[1-i]
            assert status(port, "/v1/models", foreign[4]) in (401, 403)
            assert "profiles" not in web_request(web, member, "/api/status", foreign[2])[1]
        print("Native login, isolated cookies and API keys passed")


def web_request(port, member, path, cookies="", payload=None):
    from http.client import HTTPConnection
    domain = member + ".home.arpa"
    conn = HTTPConnection("127.0.0.1", port, timeout=10)
    headers = {"Host": domain, "Origin": "https://"+domain, "X-Forwarded-Proto":"https",
               "Content-Type":"application/json", "Cookie":cookies}
    conn.request("POST" if payload is not None else "GET", path,
                 json.dumps(payload) if payload else None, headers)
    response = conn.getresponse()
    body = response.read()
    conn.close()
    if response.status == 503: raise ConnectionError()
    assert response.status == 200, (path, response.status, body[:120] if response.status != 200 else "")
    return "; ".join(v.split(";")[0] for k,v in response.getheaders() if k.lower()=="set-cookie"), json.loads(body)


def login(port, member, password):
    for _ in range(60):
        try:
            info = web_request(port, member, "/api/status")[1]
            break
        except OSError:
            time.sleep(1)
    else:
        raise RuntimeError("Webapp not listening")
    assert info.get("version") not in (None, "", "0.0.0", "unknown"), "Missing Hermes release stamp"
    assert info["auth_required"] and info["auth_providers"] == ["basic"], info.get("auth_providers")
    cookies, _ = web_request(port, member, "/auth/password-login", payload=dict(
        username=member, password=password, provider="basic"))
    assert "profiles" in web_request(port, member, "/api/status", cookies)[1]
    return cookies


if __name__ == "__main__":
    main()
