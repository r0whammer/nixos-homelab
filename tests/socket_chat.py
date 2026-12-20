"""Use the same ticket, JSON-RPC and streaming socket as the native browser client."""
import json
import sys
import socket
from websockets.sync.client import connect

port, domain, cookies, ticket, native_ticket = json.load(sys.stdin)
with connect("ws://" + domain + "/api/ws?ticket=" + native_ticket,
             sock=socket.create_connection(("127.0.0.1", port)), proxy=None,
             additional_headers={"X-Forwarded-Proto": "https"}) as native:
    native.send(json.dumps(dict(jsonrpc="2.0", id=1, method="client.capabilities", params={})))
    while True:
        reply = json.loads(native.recv(timeout=15))
        if reply.get("id") == 1:
            assert "server_requests" in reply.get("result", {})
            break


with connect("ws://" + domain + "/api/ws", sock=socket.create_connection(("127.0.0.1", port)), proxy=None,
             origin="https://" + domain, additional_headers={"Cookie": cookies, "X-Forwarded-Proto":"https"},
             subprotocols=["hermes-gateway-v1", "hermes-gateway-ticket." + ticket]) as ws:
    def rpc(method, **params):
        ws.send(json.dumps(dict(jsonrpc="2.0", id=method, method=method, params=params)))
        while True:
            frame = json.loads(ws.recv(timeout=45))
            if frame.get("id") == method:
                return frame

    assert rpc("config.set")["error"]["code"] == -32601
    for method, field in [("setup.status", "provider_configured"), ("setup.runtime_check", "ok")]:
        frame = rpc(method)
        assert field in frame.get("result", {}), (method, frame.get("error"))
    print("Both native startup readiness checks answered")
    created = rpc("session.create", source="gui", toolsets=["terminal"])
    assert "result" in created, created.get("error")
    session = created["result"]["session_id"]
    sent = rpc("prompt.submit", session_id=session, submission_id="test-submit-1", text="Say hello")
    assert "result" in sent, sent.get("error")
    for _ in range(200):
        message = ws.recv(timeout=45)
        if "local-fixture-answer" in message:
            print("Authenticated native Webapp streaming passed")
            break
    else:
        raise AssertionError("No answer")
