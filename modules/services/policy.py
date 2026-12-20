"""Limit the pinned Webapp's multiplexed RPC socket to personal chat."""
import asyncio
import os
import re
import sys
from pathlib import Path
from agent import prompt_builder
from hermes_cli.main import main
from tui_gateway.ws import _WSDispatchLanes

# Isolated mode omits this file's directory, so load the classification beside it.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import gateway_policy
sys.path.pop(0)
sys.path.insert(0, os.environ["HOUSEHOLD_PLUGIN"])
import project_space
import home_guide
sys.path.pop(0)


def sandbox_hints():
    # Pinned upstream otherwise advertises the gateway's own home and scratch path.
    if os.environ.get("ROOM") or not os.environ.get("WORK_SOCKET"):
        return ["Shared room assistant. No terminal or private workspace."]
    folder = project_space.current() if os.getenv("PERSONAL_WORKSPACE") else ""
    return ["Host: isolated Linux workspace\nUser home directory: /workspace\n"
            f"Current working directory: /workspace/{folder}\nScratch directory: /tmp (one command only). "
            "Use workspace_shell for file and directory operations and run_python for scripts. "
            "Use relative paths. Files persist across commands and models in this account."]


prompt_builder._local_host_hints = sandbox_hints

# The mobile model sheet reads these values. Other config.get keys include the
# full config, the Hermes home path, and the custom prompt.
SAFE_CONFIG_READS = {"fast", "reasoning", "approvals.mode", "approval_mode"}
queue = _WSDispatchLanes.queue_request


SAFE_PICK = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,100}")


def allowed_pick(params):
    if not isinstance(params, dict) or os.environ.get("ROOM"):
        return False
    model, provider = params.get("model"), params.get("provider")
    if not isinstance(model, str) or not isinstance(provider, str):
        return False
    if not SAFE_PICK.fullmatch(model) or not SAFE_PICK.fullmatch(provider):
        return False
    if params.get("base_url") or params.get("api_key"):
        return False
    if os.environ.get("CHAT_LOCAL_PICK") and model == os.environ.get("CHAT_LOCAL_PICK") and provider == "custom:home-local":
        return True
    if provider == "custom:home-primary" and os.environ.get("CHAT_PRIMARY_PROVIDER") == "custom":
        return model == os.environ.get("CHAT_PRIMARY_MODEL")
    if provider == os.environ.get("CHAT_PRIMARY_PROVIDER") and model == os.environ.get("CHAT_PRIMARY_MODEL"):
        return True
    # A personal account may select a model or provider saved from its own settings.
    return True


async def chat_only(self, req, **kwargs):
    method = req.get("method") if isinstance(req, dict) else None
    params = req.get("params", {}) if isinstance(req, dict) else {}
    if os.environ.get("ROOM") and isinstance(params, dict):
        params.pop("model_override", None)
    personal = os.getenv("PERSONAL_WORKSPACE") and not os.getenv("ROOM")
    if personal and isinstance(params, dict):
        try:
            if method == "projects.delete":
                raise ValueError("Ask Hermes to remove the project and choose keep or trash for its files.")
            if method == "projects.create":
                req["params"] = await asyncio.to_thread(project_space.new_project, params)
                return await queue(self, req, **kwargs)
            if method in ("projects.list", "projects.get", "projects.tree", "projects.project_sessions",
                          "projects.set_active", "projects.archive", "projects.update"):
                req["params"] = {k: params[k] for k in ("id", "restore", "name", "description", "icon", "color",
                                 "project_id", "limit", "offset") if k in params}
                return await queue(self, req, **kwargs)
            if method in ("session.cwd.set", "session.workspace.move", "projects.for_cwd"):
                path = await asyncio.to_thread(project_space.selected, params)
                req["params"] = dict(cwd=path, **{k: params[k] for k in ("session_id", "session_key") if k in params})
                return await queue(self, req, **kwargs)
            if method == "session.create":
                path = await asyncio.to_thread(project_space.selected, params)
        except (ValueError, TypeError, OSError) as exc:
            error = self.error(-32602, str(exc), req.get("id"))
            return await self.reply(error, "send_failed", "project selection failed")
    if method == "client.capabilities":
        # Mobile verifies the connection here. Exclude device and local desktop registration.
        req["params"] = {k: v for k, v in params.items() if k == "client"} if isinstance(params, dict) else {}
    if method == "session.create" and isinstance(params, dict):
        # The native client can supply toolsets, credentials, cwd and environment.
        req["params"] = {k: v for k, v in params.items() if k in (
            "request_id", "title", "reasoning", "client", "cols", "hidden")}
        req["params"]["source"] = "cli"
        if personal:
            req["params"].update(cwd=path, cwd_explicit=True)
        if allowed_pick(params):
            req["params"].update(model=params["model"], provider=params["provider"])
    if method == "session.mutate" and isinstance(params, dict) and params.get("operation") == "model":
        pick = params.get("payload")
        if allowed_pick(pick) and set(pick) <= {"model", "provider", "reasoning", "confirm"}:
            if pick["provider"] == "custom":
                pick["provider"] = "custom:home-primary"
            return await queue(self, req, **kwargs)
    if method == "prompt.submit" and isinstance(params, dict) and params.get("attachments"):
        method = None
    if method == "session.mutate" and isinstance(req.get("params"), dict) and req["params"].get("operation") in ("archive", "rename", "compress", "rewind", "branch"):
        return await queue(self, req, **kwargs)
    if method == "commands.catalog":
        # Skill discovery follows cwd. Keep only the session and profile selectors.
        req["params"] = {k: v for k, v in params.items() if k in ("session_id", "profile")} if isinstance(params, dict) else {}
    if method == "config.get":
        key = params.get("key") if isinstance(params, dict) else None
        if key not in SAFE_CONFIG_READS:
            error = self.error(-32601, "Disabled on this family server", req.get("id") if isinstance(req, dict) else None)
            return await self.reply(error, "send_failed", "policy response failed")
        req["params"] = {k: params[k] for k in ("key", "session_id", "profile") if k in params}
        return await queue(self, req, **kwargs)
    if method == "tools.configure":
        names = params.get("names", []) if isinstance(params, dict) else []
        action = str(params.get("action", "")).strip().lower() if isinstance(params, dict) else ""
        locked = [name for name in names if isinstance(name, str) and name.split(":", 1)[0] in gateway_policy.LOCKED_TOOLSETS]
        if not personal or action not in {"enable", "disable"} or (action == "enable" and locked):
            error = self.error(-32601, "Disabled on this family server", req.get("id") if isinstance(req, dict) else None)
            return await self.reply(error, "send_failed", "policy response failed")
        req["params"] = {k: params[k] for k in ("action", "names", "session_id") if k in params}
        return await queue(self, req, **kwargs)
    if method in gateway_policy.NARROW:
        keep = gateway_policy.NARROW[method]
        req["params"] = {k: v for k, v in params.items() if k in keep} if isinstance(params, dict) else {}
    # Personal project calls return above after the path rewrite.
    if not isinstance(method, str) or not gateway_policy.allowed(method, personal=personal):
        error = self.error(-32601, "Disabled on this family server", req.get("id") if isinstance(req, dict) else None)
        return await self.reply(error, "send_failed", "policy response failed")
    return await queue(self, req, **kwargs)


_WSDispatchLanes.queue_request = chat_only
home_guide.install()
sys.exit(main())
