"""Create or reset the sole non-administrator through Open WebUI's local API."""
from getpass import getpass
import json
from pathlib import Path
import sys
from urllib import request, error

from machine import member_id, require


def account(name, port, owner, password):
    # Never honor a proxy environment, or follow redirects with a bearer token.
    class Direct(request.HTTPRedirectHandler):
        def redirect_request(self, *args):
            return None

    client = request.build_opener(request.ProxyHandler({}), Direct())
    headers = {"Content-Type": "application/json"}

    def api(path, data=None):
        body = None if data is None else json.dumps(data).encode()
        req = request.Request(f"http://127.0.0.1:{port}/api/v1/{path}", body, headers)
        with client.open(req, timeout=20) as response:
            return json.load(response)

    auth = api("auths/signin", {"email": "owner@example.com", "password": owner})
    require(auth["role"] == "admin", "Owner not provisioned")
    headers["Authorization"] = "Bearer " + auth["token"]
    users = [u for u in api("users/")["users"] if u["id"] != auth["id"]]
    email = name + "@example.com"
    if not users:
        user = api("auths/add", dict(name=name, role="user", email=email, password=password))
    else:
        require(len(users) == 1 and users[0]["role"] == "user", "Unexpected accounts; inspect before resetting")
        user = api(f"users/{users[0]['id']}/update", dict(email=email, password=password))
    require(user["role"] == "user" and user["email"] == email, "Account verification failed")
    return email


if __name__ == "__main__":
    name = member_id(sys.argv[1])
    slot = json.loads(Path("/etc/homelab/machine.json").read_text())["members"][name]
    while True:
        password = getpass("New WebUI password (at least 14 characters, hidden): ")
        if not 14 <= len(password.encode()) <= 72:
            print(f"That was {len(password)} characters. Use 14 to 72; a few words with spaces works well.")
            continue
        if password != getpass("Repeat password: "):
            print("The passwords did not match. Try again.")
            continue
        break
    try:
        owner = Path("/var/lib/homelab/secrets", name, "owner").read_text().strip()
        print("Sign in as", account(name, 19000 + slot, owner, password))
    except error.URLError as exc:
        sys.exit(f"WebUI account request failed ({getattr(exc, 'code', 'unavailable')}). Check service and owner state.")
    except ValueError as exc:
        sys.exit(str(exc))
