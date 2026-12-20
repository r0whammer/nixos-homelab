"""Read-only, local checks. No inference, proxy environment or argv credentials."""
from http.client import HTTPConnection, HTTPSConnection
import json
from pathlib import Path
import socket
import ssl
import time


def status(port, path, key=None, domain=None, context=None, method="GET"):
    if domain:
        conn = HTTPSConnection(domain, port, timeout=5, context=context)
        conn._create_connection = lambda *a, **kw: socket.create_connection(("127.0.0.1", port), 5)
    else:
        conn = HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        conn.request(method, path, headers={"Authorization": "Bearer " + key} if key else {})
        response = conn.getresponse()
        if path == "/api/status" and response.status == 200:
            info = json.load(response)
            if info.get("version") in (None, "", "0.0.0", "unknown"):
                raise RuntimeError("Missing Hermes release stamp")
            if info.get("auth_required") is not True or info.get("auth_providers") != ["basic"] or "profiles" in info:
                raise RuntimeError("Native Hermes login gate unavailable")
        return response.status
    finally:
        conn.close()


def check(data):
    ca = "/var/lib/caddy/.local/share/caddy/pki/authorities/local/root.crt"
    context = ssl.create_default_context(cafile=ca)
    primary = data.get("primaryLogin")
    if primary and (status(443, "/", domain=data["domain"], context=context) != 200
                    or status(443, "/api/status", domain=data["domain"], context=context) != 404):
        raise RuntimeError("Check the private sign-in landing page")
    if data.get("localInference") and status(11434, "/api/tags") != 200:
        raise RuntimeError("Local inference unavailable")
    keys = set()
    for name, slot in data["members"].items():
        login = primary if name == data["admin"] else name
        domain = (login + "." if login else "") + data["domain"]
        cred = Path("/var/lib/homelab/secrets") / name
        key = (cred / "api").read_text().strip()
        if not key or key in keys:
            raise RuntimeError(f"{name}: missing or duplicate API credential")
        keys.add(key)
        personal = name not in data.get("rooms", {})
        if (status(18000 + slot, "/v1/models") not in (401, 403)
                or status(18000 + slot, "/v1/models", key) != 200
                or status(443, "/api/status", domain=domain, context=context) != 200
                or status(443, "/api/auth/ws-ticket", domain=domain, context=context, method="POST") != 401
                or any(status(443, path, domain=domain, context=context, method=method) != expected
                       for path in ("/api/profiles/projects/tree", "/api/cron/jobs")
                       for method, expected in (("GET", 401), ("POST", 403)))
                or any((status(443, path, domain=domain, context=context) == 403) == personal
                       for path in ("/api/model/auxiliary", "/api/providers/oauth", "/api/skills",
                                    "/api/mcp/servers", "/api/dashboard/plugins", "/api/env"))
                or (personal and status(443, "/api/model/set", domain=domain, context=context, method="POST") == 403)
                or status(443, "/api/profiles", domain=domain, context=context, method="POST") != 403
                or status(443, "/api/profiles/example", domain=domain, context=context) != (401 if personal else 403)
                or status(443, "/api/profiles/example", domain=domain, context=context, method="DELETE") != (401 if personal else 403)
                or status(443, "/household/1", domain=domain, context=context) != 401
                or status(443, "/server/", domain=domain, context=context) != (
                    302 if personal and name in data.get("serverOperators", []) else 403)
                or status(443, "/api/host-terminal", domain=domain, context=context) != 403
                or status(443, "/api/hermes/update", domain=domain, context=context) != 403
                or status(443, "/api/tools/terminal/backend", domain=domain, context=context, method="PUT") != 403):
            raise RuntimeError(f"{name}: check API auth, terminal gate and HTTPS")
        provider = json.loads((cred / "provider").read_text())
        if provider.get("auth") == "chatgpt":
            if not Path(f"/var/lib/hermes-{name}/.hermes/auth.json").exists():
                print(name, "ChatGPT sign-in missing: run configure-secrets.sh", name)
        elif "key" not in provider:
            print(name, "local model" if data.get("localInference") else "provider deferred")


if __name__ == "__main__":
    data = json.loads(Path("/etc/homelab/machine.json").read_text())
    for attempt in range(60):
        try:
            check(data)
            break
        except (RuntimeError, OSError):
            if attempt == 59:
                raise
            time.sleep(3)
