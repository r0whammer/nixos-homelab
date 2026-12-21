"""Exercise Hermes streaming against a disposable local OpenAI-compatible provider."""
from contextlib import ExitStack
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
import sys
import threading
from urllib import request

from runtime import fixture_home, configure, free_port, start, login, password_hash, web_request
import subprocess
import os
import socketserver
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "modules/services"))
import profile_lock
import gateway_policy
import ledger


class Model(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        prompt = str([m for m in body.get("messages", []) if m.get("role") == "system"])
        if "Family Hermes | shared room: Kitchen" in prompt:
            assert "/shared/recipes" in prompt and "/shared/family-documents" not in prompt
            assert "No shell" in prompt and "server_request permissions" not in prompt
            self.server.room_tools = [t["function"]["name"] for t in body.get("tools", [])]
        elif "Family Hermes | personal account:" in prompt:
            assert "personal_projects" in prompt and "server_request permissions" in prompt
            assert "Use household for the common database" in prompt
            self.server.personal_seen = True
        if "Current working directory: /workspace" in prompt:
            self.server.workspace_seen = True
        assert ".hermes/cache/scratch" not in prompt
        self.server.calls.append((self.headers.get("Authorization") == "Bearer " + self.server.token,
                                  [tool["function"]["name"] for tool in body.get("tools", [])]))
        answer = {"role": "assistant", "content": "local-fixture-answer"}
        finish = "stop"
        if "household" in self.server.calls[-1][1]:
            if any(m.get("role") == "tool" and "possible conflict" in str(m.get("content"))
                   for m in body["messages"]):
                self.server.saw_conflict = True
            elif not self.server.requested:
                self.server.requested = True
                finish = "tool_calls"
                function = dict(name="household", arguments=json.dumps(dict(
                    operation="check", entity="light.porch", area="porch", time="22:00", action="on")))
                tool = dict(type="function", id="call_house", function=function)
                if body.get("stream"):
                    tool["index"] = 0
                answer = dict(role="assistant", content=None, tool_calls=[tool])
        if "fixture-project-instructions" in prompt and "workspace_shell" in self.server.calls[-1][1]:
            if any(m.get("role") == "tool" and "fixture-project-tool-cwd" in str(m.get("content"))
                   for m in body["messages"]):
                self.server.project_ok = True
            elif not getattr(self.server, "project_checked", False):
                self.server.project_checked = True
                finish = "tool_calls"
                function = dict(name="workspace_shell", arguments=json.dumps(dict(command="pwd")))
                tool = dict(type="function", id="call_pwd", function=function, index=0)
                answer = dict(role="assistant", content=None, tool_calls=[tool])
        if (finish == "stop" and "fixture-root" in str(body.get("messages", [])) and "server_request" in self.server.calls[-1][1]
                and not getattr(self.server, "root_requested", False)):
            self.server.root_requested = True
            finish = "tool_calls"
            fn = dict(name="server_request", arguments=json.dumps(dict(operation="propose", script="id -u")))
            answer = dict(role="assistant", content=None, tool_calls=[dict(type="function", id="root", function=fn, index=0)])
        if any(m.get("role") == "tool" and "fixture-host-result".ljust(65536, "x") in str(m.get("content"))
               for m in body.get("messages", [])):
            if not getattr(self.server, "page_requested", False):
                self.server.page_requested = True
                finish = "tool_calls"
                fn = dict(name="server_request", arguments=json.dumps(dict(operation="status", id="test", offset=65536)))
                answer = dict(role="assistant", content=None, tool_calls=[dict(type="function", id="page", function=fn, index=0)])
        if any(m.get("role") == "tool" and "second-page-result" in str(m.get("content"))
               for m in body.get("messages", [])):
            self.server.output_seen = True
        assert not any("test-only" in str(m.get("content")) for m in body.get("messages", []) if m.get("role") == "tool")
        if (finish == "stop" and "fixture-root" in str(body.get("messages", []))
                and "server_request" in self.server.calls[-1][1] and not getattr(self.server, "secret_requested", False)):
            self.server.secret_requested = True
            finish = "tool_calls"
            fn = dict(name="server_request", arguments=json.dumps(dict(operation="test_prompt")))
            answer = dict(role="assistant", content=None, tool_calls=[dict(type="function", id="probe", function=fn, index=0)])
        if any(m.get("role") == "tool" and "prompt test passed" in str(m.get("content")) for m in body.get("messages", [])):
            self.server.secret_ok = True
        if any(m.get("role") == "user" and "fixture-text-content" in str(m.get("content"))
               for m in body.get("messages", [])):
            self.server.note_seen = True
        response = dict(id="chatcmpl-local", model="fixture", created=1)
        if body.get("stream"):
            chunks = [dict(**response, object="chat.completion.chunk", choices=[
                dict(index=0, delta=delta, finish_reason=reason)]) for delta, reason in [(answer, None), ({}, finish)]]
            data = "".join("data: " + json.dumps(chunk) + "\n\n" for chunk in chunks) + "data: [DONE]\n\n"
            mime = "text/event-stream"
        else:
            data = json.dumps(dict(**response, object="chat.completion", choices=[
                dict(index=0, message=answer, finish_reason=finish)]))
            mime = "application/json"
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data.encode())


with fixture_home() as directory, ExitStack() as stack:
    server = stack.enter_context(ThreadingHTTPServer(("127.0.0.1", 0), Model))
    local = stack.enter_context(ThreadingHTTPServer(("127.0.0.1", 0), Model))
    local.token = "ollama"
    local.calls = []
    local.requested = True
    threading.Thread(target=local.serve_forever, daemon=True).start()
    stack.callback(local.shutdown)
    server.token = secrets.token_hex(32)
    server.calls = []
    server.requested = server.saw_conflict = False
    work = str(Path(directory) / "work.sock")
    class Worker(socketserver.StreamRequestHandler):
        def handle(self):
            command = self.rfile.read().decode()
            if "mkdir -- projects/" in command:
                output = "fixture-project-instructions"
            elif "cd -P -- /workspace/projects/" in command:
                output = "fixture-project-tool-cwd" if "pwd" in command else "fixture-project-instructions"
            else:
                output = "wrong directory"
            self.wfile.write((output + "\nExit status 0\n").encode())
    executed = []
    class Host(socketserver.StreamRequestHandler):
        def handle(self):
            req = json.loads(self.rfile.readline())
            if req == {"operation": "status", "id": "test"}:
                result = dict(id="test", state="exit 0", exit_code=0, next_offset=65536,
                              output="fixture-host-result".ljust(65536, "x"))
                self.wfile.write(json.dumps(result).encode()+b"\n")
            elif req == {"operation": "status", "id": "test", "offset": 65536}:
                self.wfile.write(b'{"state":"exit 0","next_offset":null,"output":"second-page-result"}\n')
            else:
                executed.append(req)
                self.wfile.write(b'{"state":"running","id":"test"}\n')
    host_socket = str(Path(directory) / "host.sock")
    host = stack.enter_context(socketserver.UnixStreamServer(host_socket, Host))
    threading.Thread(target=host.serve_forever, daemon=True).start()
    stack.callback(host.shutdown)
    worker = stack.enter_context(socketserver.UnixStreamServer(work, Worker))
    threading.Thread(target=worker.serve_forever, daemon=True).start()
    stack.callback(worker.shutdown)
    address = str(Path(directory) / "requests.sock")
    service = stack.enter_context(socketserver.UnixStreamServer(address, ledger.Handler))
    service.members = {str(os.getuid()): "tester"}
    dbpath = Path(directory) / "ledger"
    with ledger.connect(dbpath) as db:
        ledger.handle(db, "sam", dict(operation="propose", entity="light.porch", area="porch",
                                      time="22:00", action="off"))
    db.close()

    def serve():
        service.db = ledger.connect(dbpath)
        try:
            service.serve_forever()
        finally:
            service.db.close()

    threading.Thread(target=serve, daemon=True).start()
    stack.callback(service.shutdown)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    stack.callback(server.shutdown)
    base = Path(directory)
    credentials = base / "credentials"
    variable = "HOMELAB_MODEL_KEY"
    configure(credentials, dict(model=dict(provider="custom", default="fixture", api_mode="chat_completions",
                                           key_env=variable, base_url=f"http://127.0.0.1:{server.server_port}/v1"),
                                variable=variable, key=server.token))
    port = free_port()
    web = free_port()
    password = secrets.token_hex(16)
    (credentials / "owner").write_text(password_hash(password))
    start(stack, base, "agent", sys.argv[1], port, {"FAMILY_DEVICES":"1", "HA_ENROLL_HOME":str(base / "agent" / ".hermes"), "SERVER_REQUESTS":"1", "SERVER_SOCKET":host_socket, "WORK_SOCKET":work, "PERSONAL_WORKSPACE":str(base / "workspace"), "WEB_PORT":str(web), "HOUSEHOLD_SOCKET":address,
        "ROOM_MODEL":"qwen3:4b-instruct-2507-q4_K_M", "ROOM_CONTEXT":"65536", "OLLAMA_LOCAL_PORT":str(local.server_port)})
    key = (credentials / "api").read_text().strip()
    body = dict(model="hermes-agent", stream=True, messages=[dict(role="user", content="Say hello")])
    req = request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", json.dumps(body).encode(),
                          {"Authorization": "Bearer " + key, "Content-Type": "application/json"})
    with request.urlopen(req, timeout=90) as reply:
        assert reply.headers.get_content_type() == "text/event-stream"
        data = reply.read()
    assert b"local-fixture-answer" in data and b"[DONE]" in data
    cookies = login(web, base.name, password)
    png = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
    upload = web_request(web, base.name, "/api/chat/image-upload", cookies,
                         dict(data_url="data:image/png;base64," + png, filename="pixel.png"))[1]
    assert upload["ok"] and upload["mime_type"] == "image/png"
    options = web_request(web, base.name, "/api/model/options", cookies)[1]
    assert any(p["slug"] == "custom:home-local" and "qwen3:4b-instruct-2507-q4_K_M" in p["models"]
               for p in options["providers"])
    python = next(line.split("'")[1] for line in Path(sys.argv[1]).read_text().splitlines()
                  if line.startswith("export HERMES_PYTHON="))
    discovered = set(json.loads(subprocess.check_output(
        [python, "-I", Path(__file__).with_name("gateway_inventory.py"), "--python", python], text=True)))
    assert discovered == gateway_policy.METHODS, sorted(discovered ^ gateway_policy.METHODS)
    subprocess.run([python, "-I", Path(__file__).with_name("socket_chat.py")],
                   input=json.dumps([web, base.name+".home.arpa", cookies]), text=True, check=True, timeout=160)
    assert getattr(server, "secret_ok", False) and getattr(local, "secret_ok", False)
    assert getattr(server, "output_seen", False), "Missing server output in model request"
    assert getattr(server, "note_seen", False) and getattr(local, "note_seen", False), "attachment content missing"
    assert executed == [dict(operation="execute", script="id -u")], executed
    named = profile_lock.read_config(base / "agent/.hermes/profiles/fixture-agent/config.yaml")
    assert named["platform_toolsets"]["cli"] == ["memory", "household", "skills", "connections", "mcp"]
    assert "terminal" in named["agent"]["disabled_toolsets"]
    assert (base / "agent/.hermes/profiles/fixture-agent/plugins/household").is_symlink()
    assert getattr(local, "project_ok", False), (getattr(local, "project_checked", False), "project routing")
    assert server.workspace_seen and local.workspace_seen
    assert local.calls and all(valid for valid, _ in local.calls)
    assert len(server.calls) >= 3
    assert server.saw_conflict, "Hermes did not return the household warning to the model"
    assert server.calls and all(valid for valid, _ in server.calls)
    tools = {name for _, names in server.calls for name in names}
    assert tools == {"family_devices", "memory", "household", "current_time", "weather_forecast", "search_web", "workspace_shell", "run_python", "server_request", "personal_projects", "skills_list", "skill_view", "skill_manage", "manage_connections"}, tools
    print("Custom provider auth, streaming and personal tool exposure passed")

    assert server.personal_seen and local.personal_seen
    # Verify the real model request generated by the local-only room service.
    room = base / "kitchen"
    room.mkdir()
    configure(room / "credentials", dict(model=dict(provider="openrouter", default="unconfigured")))
    room_port = free_port()
    start(stack, room, "agent", sys.argv[1], room_port, {
        "FAMILY_DEVICES":"1", "ROOM": "Kitchen", "HOUSEHOLD_SOCKET": address, "SHARED_FOLDERS": "recipes:manuals:home-automation",
        "ROOM_MODEL":"qwen3:4b-instruct-2507-q4_K_M", "ROOM_CONTEXT":"65536",
        "OLLAMA_LOCAL_PORT": str(local.server_port)})
    room_key = (room / "credentials/api").read_text().strip()
    req = request.Request(f"http://127.0.0.1:{room_port}/v1/chat/completions", json.dumps(body).encode(),
                          {"Authorization": "Bearer " + room_key, "Content-Type": "application/json"})
    with request.urlopen(req, timeout=90) as reply:
        assert b"local-fixture-answer" in reply.read()
    assert "shared_files" in local.room_tools, local.room_tools
    assert "family_devices" in local.room_tools
    assert "workspace_shell" not in local.room_tools
    assert "skill_manage" not in local.room_tools
    assert "manage_connections" not in local.room_tools
    print("Personal and room guidance reached their respective model requests")
