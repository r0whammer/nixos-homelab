"""Map only this service's systemd credentials to upstream runtime interfaces."""
import hashlib
import json
import os
from pathlib import Path
import sys

LOCKED_TOOLSETS = [
    "terminal", "file", "browser", "web", "code_execution", "delegation",
    "cronjob", "session_search",
]
ROOM_TOOLSETS = LOCKED_TOOLSETS + ["skills", "connections", "mcp"]
PERSONAL_TOOLSETS = ["memory", "household", "skills", "connections", "mcp"]
ROOM_PLATFORM_TOOLSETS = ["memory", "household"]


def read_config(path):
    if not path.exists():
        return {}
    text = path.read_text()
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        import yaml
        data = yaml.safe_load(text)
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise SystemExit("Hermes config is not a mapping")
    return data


def provider_digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def local_provider(local_model, context, port):
    endpoint = f"http://127.0.0.1:{int(port)}/v1"
    return endpoint, dict(provider="custom", base_url=endpoint, api_mode="chat_completions",
                          context_length=int(context), key_env="HOMELAB_OLLAMA_KEY")


def custom_providers(model, fallback, local_model, endpoint, local):
    providers = []
    if fallback:
        providers.append(dict(
            name="home-local", base_url=endpoint, key_env=local["key_env"], api_mode=local["api_mode"],
            model=local_model, models={local_model: {"context_length": local["context_length"]}}))
        if model.get("provider") == "custom" and model.get("base_url") and model.get("base_url") != endpoint:
            providers.append(dict(
                name="home-primary", base_url=model["base_url"], key_env=model["key_env"],
                api_mode=model["api_mode"], model=model["default"]))
    return providers


def merge_named(existing, required):
    rows = [row for row in existing if isinstance(row, dict)] if isinstance(existing, list) else []
    names = {row.get("name") for row in rows}
    for row in required:
        if row["name"] not in names:
            rows.append(row)
    return rows


def enabled_plugins(current):
    plugins = current.get("plugins") if isinstance(current.get("plugins"), dict) else {}
    enabled = [name for name in plugins.get("enabled", []) if isinstance(name, str)]
    if "household" not in enabled:
        enabled.append("household")
    plugins = dict(plugins)
    plugins["enabled"] = enabled
    return plugins


def write_runtime_config(config, provider, *, room, local_model, room_context, ollama_port,
                         web_port, web_domain, provider_path):
    """Write the member config. Personal settings survive a restart until the operator provider changes."""
    config = Path(config)
    path = config / "config.yaml"
    stamp = config / ".homelab-provider"
    digest = provider_digest(provider_path)
    current = read_config(path)
    fallback = []
    endpoint = local = None
    model = provider["model"]
    if local_model:
        if int(room_context) < 64000:
            raise SystemExit("Hermes requires a local context of at least 64000")
        endpoint, local = local_provider(local_model, room_context, ollama_port)
        if room or model.get("default") == "unconfigured":
            provider = dict(model=dict(local, default=local_model))
            model = provider["model"]
        elif model.get("base_url") != endpoint:
            fallback = [dict(local, model=local_model)]
    elif room:
        raise SystemExit("Room requires local inference")

    personal = not room
    previous = stamp.read_text().strip() if stamp.exists() else ""
    saved = current.get("model") if isinstance(current.get("model"), dict) else {}
    keep = personal and previous == digest and saved.get("provider") and saved.get("default")
    if keep:
        model = saved
    required = custom_providers(model, fallback, local_model, endpoint, local) if fallback else []
    if keep:
        current["custom_providers"] = merge_named(current.get("custom_providers"), required)
        current["fallback_providers"] = fallback
    else:
        current = dict(current) if personal else {}
        current["model"] = model
        current["fallback_providers"] = fallback
        if required:
            current["custom_providers"] = required
        elif not personal:
            current.pop("custom_providers", None)

    current["plugins"] = enabled_plugins(current if personal else {})
    current["tools"] = {"tool_search": {"enabled": "off"}}
    current["webapp"] = dict(enabled=True, host="127.0.0.1", port=int(web_port),
                             public_url="https://" + web_domain)
    current["platform_toolsets"] = {
        platform: list(PERSONAL_TOOLSETS if personal else ROOM_PLATFORM_TOOLSETS)
        for platform in ("cli", "api_server")
    }
    agent = current.get("agent") if isinstance(current.get("agent"), dict) else {}
    agent = dict(agent)
    agent["disabled_toolsets"] = list(LOCKED_TOOLSETS if personal else ROOM_TOOLSETS)
    current["agent"] = agent

    # JSON is valid YAML. Replace atomically, never include the credential.
    fresh = config / "config.new"
    fresh.unlink(missing_ok=True)
    with fresh.open("x") as handle:
        json.dump(current, handle)
    fresh.replace(path)
    stamp.write_text(digest)
    return model, fallback


def main():
    credentials = Path(os.environ["CREDENTIALS_DIRECTORY"])
    key = (credentials / "api").read_text().strip()
    if len(key) < 32:
        raise SystemExit(1)
    home = Path.home()
    config = Path(os.environ["HERMES_HOME"])
    config.mkdir(exist_ok=True)
    for directory in ("cron", "sessions", "logs", "memories", "plugins", "skills"):
        (config / directory).mkdir(exist_ok=True)
    plugin = config / "plugins/household"
    if plugin.is_symlink():
        plugin.unlink()
    plugin.symlink_to(os.environ["HOUSEHOLD_PLUGIN"], target_is_directory=True)
    workspace = Path(os.environ.get("PERSONAL_WORKSPACE") or home / "workspace")
    workspace.mkdir(exist_ok=True)
    if os.environ.get("PERSONAL_WORKSPACE"):
        (workspace / "projects").mkdir(exist_ok=True)
        workspace = workspace / "general"
        workspace.mkdir(exist_ok=True)
    os.chdir(workspace)
    os.environ["TERMINAL_CWD"] = str(workspace)
    provider = json.loads((credentials / "provider").read_text())
    room = os.environ.get("ROOM")
    local_model = os.environ.get("ROOM_MODEL")
    if local_model:
        os.environ["HOMELAB_OLLAMA_KEY"] = "ollama"
    model, fallback = write_runtime_config(
        config, provider, room=room, local_model=local_model,
        room_context=os.environ.get("ROOM_CONTEXT", "65536"),
        ollama_port=os.environ.get("OLLAMA_LOCAL_PORT", "11434"),
        web_port=os.environ["WEB_PORT"], web_domain=os.environ["WEB_DOMAIN"],
        provider_path=credentials / "provider")
    os.environ["CHAT_PRIMARY_PROVIDER"] = model["provider"]
    os.environ["CHAT_PRIMARY_MODEL"] = model["default"]
    os.environ["CHAT_LOCAL_PICK"] = local_model if fallback else ""
    if provider.get("variable"):
        os.environ[provider["variable"]] = provider["key"]
    os.environ["API_SERVER_KEY"] = key
    # An uninitialized or legacy owner value must never become a usable login.
    import secrets
    encoded = (credentials / "owner").read_text().strip()
    os.environ.update(HERMES_DASHBOARD_BASIC_AUTH_USERNAME=os.environ["MEMBER"],
                      HERMES_DASHBOARD_BASIC_AUTH_SECRET=(credentials / "signing").read_text().strip())
    if encoded.startswith("scrypt$"):
        os.environ["HERMES_DASHBOARD_BASIC_AUTH_PASSWORD_HASH"] = encoded
    else:
        os.environ["HERMES_DASHBOARD_BASIC_AUTH_PASSWORD"] = secrets.token_hex(32)
    # Preserve the packaged environment, substituting only the Python entry point.
    wrapper = Path(sys.argv[2]).resolve()
    prefix, marker, command = wrapper.read_text().rpartition('\nexec "')
    if not marker or '/bin/hermes"' not in command or 'HERMES_PYTHON=' not in prefix:
        raise SystemExit("Unexpected pinned Hermes wrapper")
    os.execv(prefix.splitlines()[0][2:].strip().split()[0],
             ["bash", "-ec", prefix + '\nexec "$HERMES_PYTHON" -I "$HERMES_POLICY" "$@"',
              str(wrapper), *sys.argv[3:]])


if __name__ == "__main__":
    main()
