"""Verify sign-in, Caddy identity binding and confirmation against a disposable ledger."""
import http.client
import json
from pathlib import Path
import re
import socket
import ssl
from urllib.parse import urlencode, quote

ca = "/var/lib/caddy/.local/share/caddy/pki/authorities/local/root.crt"
context = ssl.create_default_context(cafile=ca)


def request(domain, path, method="GET", body="", cookie="", origin=None):
    conn = http.client.HTTPSConnection(domain, context=context, timeout=15)
    conn._create_connection = lambda *a, **kw: socket.create_connection(("127.0.0.1", 443), 5)
    headers = {"Cookie": cookie, "Origin": origin or "https://" + domain,
               "X-Household-Member": "trent",
               "Content-Type": "application/json" if path.startswith(("/auth", "/api/")) else "application/x-www-form-urlencoded"}
    if path == "/api/chat/file-upload":
        headers["Content-Type"] = "multipart/form-data; boundary=fixture"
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
    assert request(host, "/server/", cookie=cookie)[0] == 403
    prompt = "/household/credentials/home-assistant"
    assert request(host, prompt)[0] == 401
    status, _, form, _ = request(host, prompt, cookie=cookie)
    if member == "sam":
        assert status == 403
    else:
        assert status == 200 and 'type="password"' in form
        nonce = re.search('name="nonce" value="([^"]+)"', form)[1]
        fixture = '.'.join(['demo' * 10] * 3)
        payload = urlencode(dict(nonce=nonce, credential=fixture))
        assert request(host, prompt, 'POST', payload)[0] == 401
        status, _, result, location = request(host, prompt, 'POST', payload, cookie)
        assert status == 303 and location == prompt and fixture not in result
        dest = Path('/var/lib/homelab/family-ha/access')
        assert dest.stat().st_uid == 0 and dest.stat().st_mode & 0o777 == 0o600
        assert dest.read_text() == fixture
        assert request(host, prompt, 'POST', payload, cookie)[0] == 403
    png = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
    payload = json.dumps(dict(data_url="data:image/png;base64," + png, filename="pixel.png"))
    upload = "/api/chat/image-upload"
    assert request(host, upload, "POST", payload)[0] == 401
    status, _, result, _ = request(host, upload, "POST", payload, cookie)
    assert status == 200 and json.loads(result)["ok"], status
    preview = "/api/media?path=" + quote(json.loads(result)["path"])
    assert request(host, preview)[0] == 401
    assert request(host, preview, cookie=cookie)[0] == 200
    for route, data in [
        ("/api/chat/media-upload", json.dumps(dict(data_url="data:audio/wav;base64,YWJj", filename="clip.wav"))),
        ("/api/chat/file-upload", b'--fixture\r\nContent-Disposition: form-data; name="file"; filename="note.txt"\r\n'
                                  b'Content-Type: text/plain\r\n\r\nnote\r\n--fixture--\r\n'),
    ]:
        assert request(host, route, "POST", data)[0] == 401
        status, _, result, _ = request(host, route, "POST", data, cookie)
        assert status == 200 and json.loads(result)["ok"], (route, status)
    code, _, html, _ = request(host, path, cookie=cookie)
    if member == "sam":
        assert code == 403, code
        continue
    assert code == 200, code
    body = urlencode({"confirm": re.search('name="confirm" value="([^"]+)"', html)[1]})
    assert request(host, path, "POST", body, cookie, "https://sam.hermes.home.arpa")[0] == 403
    assert request(host, path, "POST", body, cookie)[0] == 200
    assert request(host, path, "POST", body, cookie)[0] == 403
