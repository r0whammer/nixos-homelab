"""Operator-only runtime files. Never pass a secret to a subprocess."""
import getpass
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile
from urllib.parse import urlsplit

from machine import member_id, require
from prompt import choose


def atomic(path, content):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode="w") as f:
        f.write(content + "\n")
    os.replace(f.name, path)


def provider_input():
    names = ["defer", "openrouter", "openai", "anthropic", "custom"]
    provider = names[choose(
        "Model provider",
        ["Defer for now", "OpenRouter", "OpenAI", "Anthropic", "Custom HTTPS endpoint"],
        1,
    ) - 1]
    variables = {"openrouter": "OPENROUTER_API_KEY", "openai": "OPENAI_API_KEY",
                 "anthropic": "ANTHROPIC_API_KEY", "custom": "HOMELAB_MODEL_KEY"}
    if provider == "defer":
        return {"model": {"provider": "openrouter", "default": "unconfigured"}}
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
    configure(Path("/var/lib/homelab/secrets") / name, provider_input() if mode == "provider" else None, mode)
