"""Exercise Hermes streaming against a disposable local OpenAI-compatible provider."""
from contextlib import ExitStack
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
import sys
import tempfile
import threading
from urllib import request

from runtime import account, configure, free_port, start, web_environment


class Model(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.calls.append((self.headers.get("Authorization") == "Bearer " + self.server.token,
                                  [tool["function"]["name"] for tool in body.get("tools", [])]))
        answer = {"role": "assistant", "content": "local-fixture-answer"}
        response = dict(id="chatcmpl-local", model="fixture", created=1)
        if body.get("stream"):
            chunks = [dict(**response, object="chat.completion.chunk", choices=[
                dict(index=0, delta=delta, finish_reason=reason)]) for delta, reason in [(answer, None), ({}, "stop")]]
            data = "".join("data: " + json.dumps(chunk) + "\n\n" for chunk in chunks) + "data: [DONE]\n\n"
            mime = "text/event-stream"
        else:
            data = json.dumps(dict(**response, object="chat.completion", choices=[
                dict(index=0, message=answer, finish_reason="stop")]))
            mime = "application/json"
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data.encode())


with tempfile.TemporaryDirectory() as directory, ExitStack() as stack:
    server = stack.enter_context(ThreadingHTTPServer(("127.0.0.1", 0), Model))
    server.token = secrets.token_hex(32)
    server.calls = []
    threading.Thread(target=server.serve_forever, daemon=True).start()
    stack.callback(server.shutdown)
    base = Path(directory)
    credentials = base / "credentials"
    variable = "HOMELAB_MODEL_KEY"
    configure(credentials, dict(model=dict(provider="custom", default="fixture", api_mode="chat_completions",
                                           key_env=variable, base_url=f"http://127.0.0.1:{server.server_port}/v1"),
                                variable=variable, key=server.token))
    port = free_port()
    start(stack, base, "agent", sys.argv[1], port, {})
    key = (credentials / "api").read_text().strip()
    body = dict(model="hermes-agent", stream=True, messages=[dict(role="user", content="Say hello")])
    req = request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", json.dumps(body).encode(),
                          {"Authorization": "Bearer " + key, "Content-Type": "application/json"})
    with request.urlopen(req, timeout=90) as reply:
        assert reply.headers.get_content_type() == "text/event-stream"
        data = reply.read()
    assert b"local-fixture-answer" in data and b"[DONE]" in data
    if len(sys.argv) > 2:
        web = free_port()
        start(stack, base, "web", sys.argv[2], web, web_environment(port))
        password = secrets.token_hex(16)
        owner = (credentials / "owner").read_text().strip()
        email = account("tester", web, owner, password)
        url = f"http://127.0.0.1:{web}/api/"
        login = request.Request(url + "v1/auths/signin", json.dumps(dict(email=email, password=password)).encode(),
                                {"Content-Type": "application/json"})
        token = json.load(request.urlopen(login, timeout=15))["token"]
        body["messages"][0]["content"] = "Second request through Open WebUI"
        req = request.Request(url + "chat/completions", json.dumps(body).encode(),
                              {"Authorization": "Bearer " + token, "Content-Type": "application/json"})
        with request.urlopen(req, timeout=90) as reply:
            assert reply.headers.get_content_type() == "text/event-stream"
            data = reply.read()
        assert b"local-fixture-answer" in data and server.token.encode() not in data and key.encode() not in data
        print("Authenticated WebUI to Hermes streaming passed")
    assert server.calls and all(valid for valid, _ in server.calls)
    tools = {name for _, names in server.calls for name in names}
    assert tools == {"memory"}, tools
    print("Custom provider auth, streaming and memory-only tool exposure passed")
