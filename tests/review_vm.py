"""Verify sign-in, Caddy identity binding and confirmation against a disposable ledger."""
import http.client
import json
from pathlib import Path
import re
import socket
import ssl
from urllib.parse import urlencode

ca = "/var/lib/caddy/.local/share/caddy/pki/authorities/local/root.crt"
context = ssl.create_default_context(cafile=ca)


def request(domain, path, method="GET", body="", cookie="", origin=None):
    conn = http.client.HTTPSConnection(domain, context=context, timeout=15)
    conn._create_connection = lambda *a, **kw: socket.create_connection(("127.0.0.1", 443), 5)
    headers = {"Cookie": cookie, "Origin": origin or "https://" + domain,
               "X-Household-Member": "trent",
               "Content-Type": "application/json" if path.startswith(("/auth", "/api/")) else "application/x-www-form-urlencoded"}
    conn.request(method, path, body, headers)
    result = conn.getresponse()
    cookies = "; ".join(v.split(";")[0] for k,v in result.getheaders() if k.lower() == "set-cookie")
    data = result.read().decode()
    location = result.getheader("Location") or ""
    conn.close()
    return result.status, cookies, data, location


for user, member in (("sam", "sam"), ("alex", "trent")):
    host = user + ".hermes.home.arpa"
    path = "/household/1"
    assert request(host, path)[0] == 401
    pwd = Path("/run/test-" + member).read_text().strip()
    code, cookie, _, _ = request(host, "/auth/password-login", "POST",
                              json.dumps(dict(username=user, provider="basic", password=pwd)))
    assert code == 200 and cookie
    png = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
    payload = json.dumps(dict(data_url="data:image/png;base64," + png, filename="pixel.png"))
    upload = "/api/chat/image-upload"
    assert request(host, upload, "POST", payload)[0] == 401
    status, _, result, _ = request(host, upload, "POST", payload, cookie)
    assert status == 200 and json.loads(result)["ok"], status
    code, _, html, _ = request(host, path, cookie=cookie)
    if member == "sam":
        assert code == 403, code
        continue
    assert code == 200, code
    body = urlencode({"confirm": re.search('name="confirm" value="([^"]+)"', html)[1]})
    assert request(host, path, "POST", body, cookie, "https://sam.hermes.home.arpa")[0] == 403
    assert request(host, path, "POST", body, cookie)[0] == 200
    assert request(host, path, "POST", body, cookie)[0] == 403

# Server review is separate from household decisions and only accepts a personal login.
import time

link = Path("/run/test-ops-link").read_text().strip()
assert link.startswith("https://" + host + "/server/")
route = link.removeprefix("https://" + host)
code, _, _, location = request(host, route)
assert code == 302 and location.startswith("/login?next=") and route in location, (code, location)
code, _, page, _ = request("sam.hermes.home.arpa", route, cookie=cookie)
assert code != 200 and "test-ops-complete" not in page, code
code, _, listing, _ = request(host, "/server/", cookie=cookie)
assert code == 200 and route in listing, listing
code, _, page, _ = request(host, route + ")", cookie=cookie)
assert code == 200 and "test-ops-complete" in page, code
login = json.loads(request(host, "/auth/password-login", "POST",
                           json.dumps(dict(username="alex", provider="basic", password=pwd, next=route)))[2])
assert login.get("next") == route, login


def confirmation(password):
    code, _, page, _ = request(host, route, cookie=cookie)
    assert code == 200 and "test-ops-complete" in page, code
    return urlencode(dict(token=re.search('name="token" value="([^"]+)"', page)[1],
                          password=password, action="run"))


assert request(host, route, "POST", confirmation("incorrect"), cookie)[0] == 403
assert not Path("/run/test-ops-complete").exists()
body = confirmation(pwd)
assert request(host, route, "POST", body, cookie)[0] == 200
assert request(host, route, "POST", body, cookie)[0] == 403
for _ in range(40):
    time.sleep(0.25)
    if "exit 0" in request(host, route, cookie=cookie)[2]:
        break
else:
    raise AssertionError("approved server job failed")
assert Path("/run/test-ops-complete").read_text().strip() == "0"
