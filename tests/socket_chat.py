"""Exercise both mobile and browser chat through their respective ticket flows."""
import json
import sys
import socket
from websockets.sync.client import connect

port, domain, cookies, ticket, native_ticket = json.load(sys.stdin)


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
        assert rpc("profiles.create", name="blocked")["error"]["code"] == -32601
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
    sent = rpc("prompt.submit", session_id=session, submission_id="test-submit-" + client, text="Say hello")
    assert "result" in sent, sent.get("error")
    for _ in range(200):
        message = ws.recv(timeout=45)
        if "local-fixture-answer" in message:
            print(client, "authenticated streaming passed")
            break
    else:
        raise AssertionError("No answer")


with connect("ws://" + domain + "/api/ws?ticket=" + native_ticket,
             sock=socket.create_connection(("127.0.0.1", port)), proxy=None,
             additional_headers={"X-Forwarded-Proto": "https"}) as ws:
    exercise_chat(ws, "mobile")

with connect("ws://" + domain + "/api/ws", sock=socket.create_connection(("127.0.0.1", port)), proxy=None,
             origin="https://" + domain, additional_headers={"Cookie": cookies, "X-Forwarded-Proto":"https"},
             subprotocols=["hermes-gateway-v1", "hermes-gateway-ticket." + ticket]) as ws:
    exercise_chat(ws, "browser")
