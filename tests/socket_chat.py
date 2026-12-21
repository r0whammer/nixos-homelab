"""Exercise both mobile and browser chat through their respective ticket flows."""
from http.client import HTTPConnection
import base64
import struct
import zlib
import json
import sys
import socket
import time
from websockets.exceptions import InvalidStatus
from websockets.sync.client import connect

port, domain, cookies = json.load(sys.stdin)


# One-use tickets expire after 30 seconds. Mint immediately before each dial.
def socket_ticket(profile="", *, native=False):
    path = "/api/auth/ws-ticket" if native else "/api/webapp/socket-ticket?socket=gateway"
    if profile:
        path += "&profile=" + profile
    conn = HTTPConnection("127.0.0.1", port, timeout=10)
    conn.request(
        "POST",
        path,
        headers={
            "Host": domain,
            "Origin": "https://" + domain,
            "X-Forwarded-Proto": "https",
            "Content-Type": "application/json",
            "Cookie": cookies,
        },
    )
    response = conn.getresponse()
    body = response.read()
    conn.close()
    if response.status != 200:
        raise RuntimeError((profile, response.status, body[:120]))
    return json.loads(body)["ticket"]


def named_socket(profile):
    last = None
    for _ in range(12):
        try:
            return connect(
                "ws://" + domain + "/api/ws?profile=" + profile,
                sock=socket.create_connection(("127.0.0.1", port)),
                proxy=None,
                origin="https://" + domain,
                additional_headers={"Cookie": cookies, "X-Forwarded-Proto": "https"},
                subprotocols=["hermes-gateway-v1", "hermes-gateway-ticket." + socket_ticket(profile)],
            )
        except (InvalidStatus, RuntimeError, OSError) as exc:
            last = exc
            time.sleep(0.5)
    raise last


def photo():
    # A valid 1024 x 1024 RGB PNG with uncompressed scanlines (>3 MiB).
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    rgb = (b"\x00" + b"\x42\x70\x90"*1024)*1024
    image = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1024, 1024, 8, 2, 0, 0, 0))
             + chunk(b"IDAT", zlib.compress(rgb, 0)) + chunk(b"IEND", b""))
    return base64.b64encode(image).decode()


def file_upload():
    conn = HTTPConnection("127.0.0.1", port, timeout=15)
    data = (b'--fixture\r\nContent-Disposition: form-data; name="file"; filename="note.txt"\r\n'
            b'Content-Type: text/plain\r\n\r\nfixture-text-content\r\n--fixture--\r\n')
    conn.request("POST", "/api/chat/file-upload", data, headers={
        "Host": domain, "Origin": "https://" + domain, "X-Forwarded-Proto": "https",
        "Content-Type": "multipart/form-data; boundary=fixture", "Cookie": cookies})
    response = conn.getresponse()
    assert response.status == 200, response.status
    result = json.loads(response.read())
    conn.close()
    return result["staged_upload"]


def exercise_chat(ws, client):
    def rpc(method, **params):
        ws.send(json.dumps(dict(jsonrpc="2.0", id=method, method=method, params=params)))
        while True:
            frame = json.loads(ws.recv(timeout=45))
            if frame.get("id") == method:
                return frame

    if client == "mobile":
        assert "server_requests" in rpc("client.capabilities")["result"]
        assert "durable-admission-v1" in rpc("runtime.describe")["result"]["capabilities"]
        roster = rpc("profiles.list", include_sessions=True)["result"]["profiles"]
        assert len(roster) == 1
        assert rpc("profiles.create", name="../etc")["error"]["code"] == -32602
        created = rpc("profiles.create", name="fixture-agent", description="chat fixture",
                      clone_channels=True, clone_all=True, no_alias=False)
        assert created.get("result", {}).get("name") == "fixture-agent", created.get("error")
        roster = rpc("profiles.list", include_sessions=True)["result"]["profiles"]
        assert {row["name"] for row in roster} >= {"default", "fixture-agent"}
        described = rpc("profiles.describe", name="fixture-agent")
        assert described.get("result", {}).get("name") == "fixture-agent", described.get("error")
        configured = rpc("profiles.configure", name="fixture-agent", soul="Stay on this family account.",
                         enabled_toolsets=["terminal", "file", "memory"])
        assert "result" in configured, configured.get("error")
    assert rpc("config.set")["error"]["code"] == -32601
    for method in ("connectors.list", "mcp.servers.list", "plugins.list", "toolsets.list"):
        frame = rpc(method)
        assert frame.get("error", {}).get("code") != -32601, (method, frame)
    assert rpc("tools.configure", action="enable", names=["terminal"])["error"]["code"] == -32601
    assert rpc("config.get", key="full")["error"]["code"] == -32601
    assert rpc("config.get", key="profile")["error"]["code"] == -32601
    catalog = rpc("model.options", explicit_only=True)
    assert any(row.get("models") for row in catalog.get("result", {}).get("providers", [])), catalog.get("error")
    commands = rpc("commands.catalog")
    assert "result" in commands, commands.get("error")
    for key in ("fast", "reasoning", "approvals.mode"):
        assert "value" in rpc("config.get", key=key).get("result", {}), key
    for method, field in [("setup.status", "provider_configured"), ("setup.runtime_check", "ok")]:
        frame = rpc(method)
        assert field in frame.get("result", {}), (method, frame.get("error"))
    print("Both native startup readiness checks answered")
    pick = dict(model="qwen3:4b-instruct-2507-q4_K_M", provider="custom:home-local")
    assert "error" in rpc("session.create", cwd="/etc")
    project = rpc("projects.create", name=client + " demo", primary_path="/etc", folders=["/etc"], use=True)
    assert "result" in project, project.get("error")
    folder = project["result"]["project"]["primary_path"]
    assert folder.endswith("/projects/" + client + "-demo"), folder
    assert "error" in rpc("projects.delete", id=project["result"]["project"]["id"])
    assert rpc("projects.list")["result"]["active_id"] == project["result"]["project"]["id"]
    assert "error" in rpc("session.create", cwd=folder + "/../../general")
    created = rpc("session.create", source="gui", toolsets=["terminal"], **(pick if client == "browser" else {}))
    assert created["result"]["info"]["cwd"] == folder, created.get("error")
    assert "result" in created, created.get("error")
    session = created["result"]["session_id"]
    plan = rpc("slash.exec", session_id=session, command="plan design a fixture")
    assert plan.get("result", {}).get("type") == "send", plan.get("error")
    assert "PLAN MODE" in plan["result"]["message"] and "design a fixture" in plan["result"]["message"]
    for mode in ("smart", "manual"):
        changed = rpc("slash.exec", session_id=session, command="approvals " + mode)
        assert "result" in changed, changed.get("error")
        read = rpc("config.get", session_id=session, key="approvals.mode")
        assert read["result"]["value"] == mode, (changed, read)
    for value in ("1", "0"):
        toggle = rpc("config.set", session_id=session, key="yolo", value=value)
        assert toggle.get("result", {}).get("value") == value, toggle
        assert rpc("config.get", session_id=session, key="yolo")["result"]["value"] == value
    for method, params in (("config.set", dict(key="yolo", value="1", scope="global")),
                           ("slash.exec", dict(command="shell id")),
                           ("command.dispatch", dict(name="init"))):
        assert rpc(method, session_id=session, **params)["error"]["code"] == -32601
    print(client, "native plan, approvals and session YOLO passed", flush=True)
    png = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
    if client == "mobile":
        png = photo()
    image = rpc("image.attach_bytes", session_id=session, filename="pixel.png", content_base64=png)
    assert image["result"]["attached"], image.get("error")
    staged = dict(path=image["result"]["path"], mime="image/png")
    assert rpc("prompt.submit", session_id=session, text="blocked", submission_id="bad-image",
               attachments=[dict(path="/etc/passwd", mime="image/png")])["error"]["code"] == -32601
    assert rpc("image.attach", session_id=session, path="/etc/passwd")["error"]["code"] == -32601
    assert "error" in rpc("file.attach", session_id=session, path="/etc/passwd")
    assert "error" in rpc("file.attach", session_id=session, staged_upload={"path": "/etc/passwd"})
    source = (dict(staged_upload=file_upload()) if client == "browser" else
              dict(data_url="data:text/plain;base64," + base64.b64encode(b"fixture-text-content").decode(),
                   path="/etc/passwd"))
    note = rpc("file.attach", session_id=session, name="note.txt", **source)
    assert note.get("result", {}).get("attached"), note.get("error")
    ref = note["result"]["ref_text"]
    assert "/etc/passwd" not in ref
    for name in ("voice.wav", "clip.mov"):
        media = rpc("media.attach_bytes", session_id=session, filename=name, content_base64="YWJj")
        assert media.get("result", {}).get("attached"), media.get("error")
    print(client, "image, media and file staging and path restrictions passed")
    if client == "mobile":
        with named_socket("fixture-agent") as named:
            def named_rpc(method, **params):
                named.send(json.dumps(dict(jsonrpc="2.0", id=method, method=method, params=params)))
                while True:
                    frame = json.loads(named.recv(timeout=45))
                    if frame.get("id") == method:
                        return frame
            agent = named_rpc("session.create", source="gui")
            info = agent.get("result", {}).get("info", {})
            assert info.get("profile_name") == "fixture-agent", agent
            assert str(info.get("cwd", "")).endswith("/workspace/general"), agent
            assert info.get("enabled_toolsets") == ["connections", "household", "mcp", "memory", "skills"], info
            assert "terminal" not in str(info.get("tools", {}))
    if client == "mobile":
        state = created["result"]
        def switch(payload, request):
            return rpc("session.mutate", session_id=session, request_id=request,
                       expected_revision=state["revision"], expected_generation=state["execution_generation"],
                       operation="model", payload=payload)
        assert switch(dict(pick, base_url="https://example.invalid"), "blocked")["error"]["code"] == -32601
        changed = switch(pick, "select-local")
        assert changed["result"]["provider"] == pick["provider"]
        state = changed["result"]
        back = switch(dict(model="fixture", provider="custom"), "select-primary")
        assert back["result"]["provider"] == "custom:home-primary"
    stats = rpc("session.stats", session_id=session, profile="default", api_key="blocked")
    assert stats.get("error", {}).get("code") != -32601, stats
    account = rpc("session.account_usage", session_id=session, base_url="https://example.invalid")
    assert account.get("error", {}).get("code") != -32601, account
    if "result" in account:
        assert isinstance(account["result"].get("lines"), list), account
    transcript = rpc("session.transcript", session_id=session, subagent_id="other")
    assert transcript.get("error", {}).get("code") != -32601, transcript
    assert rpc("usage.bars").get("error", {}).get("code") != -32601
    assert rpc("insights.get", days=7).get("error", {}).get("code") != -32601
    assert rpc("shell.exec", command="id")["error"]["code"] == -32601
    assert rpc("session.delete", session_id=session)["error"]["code"] == -32601
    assert "result" in rpc("projects.set_active", id=None)
    general = rpc("session.create", source="gui")
    assert general["result"]["info"]["cwd"].endswith("/general")
    assert "error" in rpc("session.cwd.set", session_id=session, cwd="/etc")
    sent = rpc("prompt.submit", session_id=session, submission_id="test-submit-" + client, text="Say hello fixture-guard " + ref,
               attachments=[staged])
    assert "result" in sent, sent.get("error")
    prompted = False
    answered_secret = False
    for _ in range(200):
        message = ws.recv(timeout=45)
        frame = json.loads(message)
        if frame.get("method") == "secret":
            assert not answered_secret and frame["params"]["env_var"] == "PROMPT_TEST"
            ws.send(json.dumps(dict(jsonrpc="2.0", id=frame["id"], result=dict(value="test-only"))))
            answered_secret = True
            continue
        event = json.loads(message).get("params", {})
        if event.get("type") == "approval.request":
            prompt = event["payload"]
            assert not prompted and prompt["command"] == "rm -rf fixture-disposable"
            assert set(prompt["choices"]) >= {"once", "deny"}
            choice = "once" if client == "mobile" else "deny"
            answer = rpc("approval.respond", session_id=session, prompt_id=prompt["prompt_id"],
                         execution_generation=prompt["execution_generation"], choice=choice)
            assert "result" in answer, answer.get("error")
            prompted = True
            print(client, "native approval", choice, flush=True)
        if "local-fixture-answer" in message:
            assert prompted, "No native server prompt"
            assert answered_secret, "No native secret request"
            print(client, "authenticated streaming passed")
            break
    else:
        raise AssertionError("No answer")


with connect("ws://" + domain + "/api/ws?ticket=" + socket_ticket(native=True),
             sock=socket.create_connection(("127.0.0.1", port)), proxy=None,
             additional_headers={"X-Forwarded-Proto": "https"}) as ws:
    exercise_chat(ws, "mobile")

with connect("ws://" + domain + "/api/ws", sock=socket.create_connection(("127.0.0.1", port)), proxy=None,
             origin="https://" + domain, additional_headers={"Cookie": cookies, "X-Forwarded-Proto":"https"},
             subprotocols=["hermes-gateway-v1", "hermes-gateway-ticket." + socket_ticket()]) as ws:
    exercise_chat(ws, "browser")
