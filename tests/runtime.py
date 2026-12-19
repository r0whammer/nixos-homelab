"""Real packaged services, ephemeral homes, no remote inference or machine activation."""
from contextlib import ExitStack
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
from account import account
from credentials import configure
from probe import status


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def web_environment(port):
    return json.loads(sp.check_output(["nix", "eval", "--impure", "--json", "--expr",
        f'import {ROOT}/modules/services/open-webui.nix {{name="test"; domain="test.home.arpa"; api="{port}";}}']))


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
    if mode == "agent":
        env.update(API_SERVER_HOST="127.0.0.1", API_SERVER_PORT=str(port),
                   HERMES_HOME=str(home / ".hermes"), HERMES_MANAGED="nixos")
        args = ["gateway", "run"]
    else:
        env.update(DATA_DIR=str(home / "data"), STATIC_DIR=str(home / "static"), HF_HOME=str(home / "hf"))
        args = ["serve", "--host", "127.0.0.1", "--port", str(port)]
    process = sp.Popen([sys.executable, ROOT / "modules/services/launch.py", mode, binary, *args],
                       env=env, stdout=sp.DEVNULL, stderr=sp.DEVNULL)
    stack.callback(stop, process)
    for _ in range(150):
        if process.poll() is not None:
            raise RuntimeError(f"{mode} exited with {process.returncode}")
        try:
            if status(port, "/v1/models" if mode == "agent" else "/health") in (200, 401, 403):
                return process
        except OSError:
            pass
        time.sleep(1)
    raise RuntimeError(f"{mode} failed readiness")


def main():
    with tempfile.TemporaryDirectory() as directory, ExitStack() as stack:
        instances = []
        for member in ["alice", "bob"]:
            base = Path(directory) / member
            cred = base / "credentials"
            configure(cred, {"model": {"provider": "openrouter", "default": "unconfigured"}})
            port = free_port()
            p = start(stack, base, "agent", sys.argv[1], port, {})
            key = (cred / "api").read_text().strip()
            assert status(port, "/v1/models") in (401, 403)
            assert status(port, "/v1/models", key) == 200
            instances.append((base, port, key, p))
        for i, (base, port, key, p) in enumerate(instances):
            assert status(port, "/v1/models", instances[1-i][2]) in (401, 403)
            assert status(port, "/p/bob/v1/models", instances[1-i][2]) != 200
        print("Two deferred Hermes APIs accepted only their own key", flush=True)
        if len(sys.argv) == 2:
            return
        from urllib import request
        tokens = []
        for base, port, key, _ in instances:
            web = free_port()
            start(stack, base, "web", sys.argv[2], web, web_environment(port))
            owner = (base / "credentials/owner").read_text().strip()
            account(base.name, web, owner, secrets.token_hex(16))
            password = secrets.token_hex(16)
            email = account(base.name, web, owner, password)
            url = f"http://127.0.0.1:{web}/api/"
            login = request.Request(url + "v1/auths/signin", json.dumps(dict(email=email, password=password)).encode(),
                                    {"Content-Type": "application/json"})
            token = json.load(request.urlopen(login, timeout=15))["token"]
            tokens.append((web, token))
            models = request.Request(url + "models", headers={"Authorization": "Bearer " + token})
            assert json.load(request.urlopen(models, timeout=20))["data"]
        for i, (web, _) in enumerate(tokens):
            assert status(web, "/api/models", tokens[1-i][1]) in (401, 403)
        print("WebUI onboarding, password resets, model visibility and foreign token rejection passed")


if __name__ == "__main__":
    main()
