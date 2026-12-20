"""Operator-only runtime files. Never pass a secret to a subprocess."""
import getpass
import json
import os
from pathlib import Path
import re
import secrets
import subprocess as sp
import sys
import tempfile
from urllib.parse import urlsplit

from machine import member_id, require
from prompt import choose


def atomic(path, content):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode="w") as f:
        f.write(content + "\n")
    os.replace(f.name, path)


DEFERRED = {"model": {"provider": "openrouter", "default": "unconfigured"}}
# Points at the pinned Hermes CLI; world-readable so the member's service user can run it.
HERMES = Path("/etc/hermes-agent-bin")


def hermes_env(name):
    """Run as the member's Hermes service user with the same home and managed mode as its unit."""
    unit = f"hermes-{member_id(name)}"
    home = f"/var/lib/{unit}"
    return ["runuser", "-u", unit, "--", "env", "-i", f"HOME={home}", f"HERMES_HOME={home}/.hermes",
            "HERMES_MANAGED=nixos", "PATH=/run/current-system/sw/bin", "TERM=" + os.environ.get("TERM", "linux")]


def hermes_python():
    # The wrapper execs the package's Python environment; its interpreter can import hermes_cli.
    match = re.search(r'^exec "(/nix/store/[^"/]+)/bin/hermes"', HERMES.resolve().read_text(), re.M)
    require(match, "Unexpected Hermes wrapper; inspect the pinned package")
    python = Path(match.group(1)) / "bin/python3"
    require(python.exists(), "Hermes Python environment not found")
    return str(python)


LIST_MODELS = """
import json
from hermes_cli.codex_models import get_codex_model_ids
try:
    from hermes_cli.auth import resolve_codex_runtime_credentials
    found = resolve_codex_runtime_credentials() or {}
    ids = get_codex_model_ids(found.get("api_key"), found.get("base_url"))
except Exception:
    ids = get_codex_model_ids()
print(json.dumps([str(i) for i in ids]))
"""


def chatgpt_input(name):
    print("ChatGPT sign-in: open the link below on any phone or computer, sign in to ChatGPT")
    print("and enter the code shown. Use this member's own ChatGPT account.")
    # Managed Hermes refuses to start without its state directories (normally made by launch.py).
    state = f"/var/lib/hermes-{name}/.hermes"
    sp.run([*hermes_env(name), "mkdir", "-p", *(f"{state}/{d}" for d in
            ("cron", "sessions", "logs", "memories", "plugins", "skills"))], check=True)
    result = sp.run([*hermes_env(name), str(HERMES), "auth", "add", "openai-codex", "--type", "oauth",
                     "--no-browser"])
    require(result.returncode == 0, "ChatGPT sign-in did not finish. Run configure-secrets.sh again.")
    listed = sp.run([*hermes_env(name), hermes_python(), "-I", "-c", LIST_MODELS],
                    capture_output=True, text=True)
    models = []
    if listed.returncode == 0 and listed.stdout.strip():
        models = [m for m in json.loads(listed.stdout.strip().splitlines()[-1])
                  if isinstance(m, str) and re.fullmatch(r"[A-Za-z0-9._:/-]{1,100}", m)][:12]
    labels = [*models, "Type a different model ID"]
    picked = choose("Model for this member (first is Hermes' default for ChatGPT plans)", labels, 1)
    model = models[picked - 1] if picked <= len(models) else input("Model ID: ").strip()
    require(re.fullmatch(r"[A-Za-z0-9._:/-]{1,100}", model or ""), "A model is required")
    return {"model": {"provider": "openai-codex", "default": model}, "auth": "chatgpt"}


def provider_input(name=None):
    """name is the member on an installed server. The installer passes none: no service user yet."""
    names = ["chatgpt", "defer", "openrouter", "openai", "anthropic", "custom"]
    chatgpt = ("ChatGPT subscription: sign in, no API billing" if name else
               "ChatGPT subscription: sign in afterwards with configure-secrets.sh MEMBER")
    provider = names[choose(
        "Model provider",
        [chatgpt, "Defer for now", "OpenRouter API key", "OpenAI API key (billed per use)",
         "Anthropic API key", "Custom HTTPS endpoint"],
        1,
    ) - 1]
    variables = {"openrouter": "OPENROUTER_API_KEY", "openai": "OPENAI_API_KEY",
                 "anthropic": "ANTHROPIC_API_KEY", "custom": "HOMELAB_MODEL_KEY"}
    if provider == "chatgpt" and name:
        return chatgpt_input(name)
    if provider in ("defer", "chatgpt"):
        return DEFERRED
    name = input("Provider's model ID: ").strip()
    require(name and name.isprintable(), "A model is required")
    model = {"provider": provider, "default": name}
    if provider == "custom":
        url = input("OpenAI-compatible API base including /v1: ").strip().rstrip("/")
        parsed = urlsplit(url)
        require(parsed.hostname and parsed.username is None and not parsed.query and not parsed.fragment
                and (parsed.scheme == "https" or (parsed.scheme == "http" and parsed.hostname == "127.0.0.1")),
                "Use HTTPS without embedded credentials, or local loopback HTTP")
        model.update(base_url=url, key_env=variables[provider], api_mode="chat_completions")
    key = getpass.getpass("API key (blank only for local Ollama): ")
    if not key and provider == "custom" and parsed.hostname == "127.0.0.1":
        key = "ollama"
    require(key and key.isprintable() and key.strip() == key, "A valid key is required")
    return {"model": model, "variable": variables[provider], "key": key}


def configure(path, provider=None, rotate=None):
    os.umask(0o077)
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    for item in ("api", "signing", "owner"):
        if not (path / item).exists() or rotate == item:
            atomic(path / item, secrets.token_hex(32))
    if provider is not None:
        atomic(path / "provider", json.dumps(provider))


if __name__ == "__main__":
    require(os.geteuid() == 0 and sys.stdin.isatty(), "Use sudo from a terminal")
    name = member_id(sys.argv[1])
    require(name in json.loads(Path("/etc/homelab/machine.json").read_text())["members"], "Unknown member")
    mode = sys.argv[2] if len(sys.argv) > 2 else "provider"
    require(mode in ("provider", "api", "signing"), "Use provider, api or signing")
    require(mode != "provider" or name not in json.loads(Path("/etc/homelab/machine.json").read_text()).get("rooms", {}),
            "Room assistants always use the local model")
    configure(Path("/var/lib/homelab/secrets") / name, provider_input(name) if mode == "provider" else None, mode)
