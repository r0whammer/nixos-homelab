"""Hermes tool. The server derives the caller from the socket, never from model input."""
import json
import socket
import os


def call(args, **kwargs):
    try:
        with socket.socket(socket.AF_UNIX) as sock:
            sock.settimeout(5)
            sock.connect(os.environ.get("HOUSEHOLD_SOCKET", "/run/household/requests.sock"))
            sock.sendall(json.dumps(args).encode() + b"\n")
            with sock.makefile("rb") as reader:
                return json.dumps(json.loads(reader.readline(65536)))
    except (OSError, ValueError):
        return json.dumps({"error": "Household review unavailable. Do not assume there are no conflicts."})


def register(ctx):
    description = (
        "Before suggesting a Home Assistant schedule, check related household requests. "
        "Use check privately first. Share a proposal only when the user explicitly requests sharing it. "
        "Send only entity ID, area slug, on/off and local daily HH:MM. Never send private chat text. "
        "Report possible conflicts and ask how to reconcile. Proposals require separate administrator "
        "approval and do not operate devices. Withdraw only your own pending proposal by id."
    )
    schema = dict(name="household", description=description, parameters={
        "type": "object", "additionalProperties": False, "required": ["operation"],
        "properties": {
            "operation": {"type": "string", "enum": ["check", "propose", "withdraw"]},
            "entity": {"type": "string", "description": "Example light.porch"},
            "area": {"type": "string", "description": "Lowercase area slug, e.g. front_porch"},
            "time": {"type": "string", "description": "Local HH:MM"},
            "action": {"type": "string", "enum": ["on", "off"]},
            "id": {"type": "integer"},
        }})
    ctx.register_tool(name="household", toolset="household", schema=schema, handler=call)
