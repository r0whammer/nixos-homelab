"""Limit the pinned Webapp's multiplexed RPC socket to personal chat."""
import os
import sys
from hermes_cli.main import main
from tui_gateway.ws import _WSDispatchLanes

ALLOWED = set("""
profiles.list runtime.describe client.capabilities setup.status setup.runtime_check onboarding.state
session.create session.resume session.list session.active_list session.info session.status
session.history session.messages session.events.since session.title session.usage session.close
session.activate session.archive session.branch session.branch_stored session.branch_whole
session.interrupt session.context_breakdown session.control.read session.compress
prompt.submit prompt.cancel prompt.history.list prompt.history.add prompt.suggestion
prompt.replace_queued prompt.resume_queue prompt.steer_queued model.options
""".split())
queue = _WSDispatchLanes.queue_request


async def chat_only(self, req, **kwargs):
    method = req.get("method") if isinstance(req, dict) else None
    params = req.get("params", {}) if isinstance(req, dict) else {}
    if os.environ.get("ROOM") and isinstance(params, dict):
        params.pop("model_override", None)
    if method == "client.capabilities":
        # Mobile verifies the connection here. Exclude device and local desktop registration.
        req["params"] = {k: v for k, v in params.items() if k == "client"} if isinstance(params, dict) else {}
    if method == "session.create" and isinstance(params, dict):
        # The native client can supply toolsets, credentials, cwd and environment.
        req["params"] = {k: v for k, v in params.items() if k in (
            "request_id", "title", "reasoning", "client", "cols", "hidden")}
        req["params"]["source"] = "cli"
    if method == "prompt.submit" and isinstance(params, dict) and params.get("attachments"):
        method = None
    if method == "session.mutate" and isinstance(req.get("params"), dict) and req["params"].get("operation") in ("archive", "rename", "compress", "rewind", "branch"):
        return await queue(self, req, **kwargs)
    if not isinstance(method, str) or method not in ALLOWED:
        error = self.error(-32601, "Disabled on this family server", req.get("id") if isinstance(req, dict) else None)
        return await self.reply(error, "send_failed", "policy response failed")
    return await queue(self, req, **kwargs)


_WSDispatchLanes.queue_request = chat_only
sys.exit(main())
