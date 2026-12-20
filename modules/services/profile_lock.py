"""Keep every named Hermes agent on this account's tool and plugin locks."""
import json
import os
import re
from pathlib import Path

PROFILE_NAME = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}\Z")
RESERVED = frozenset({"hermes", "default", "test", "tmp", "root", "sudo"})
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
        data = load_yaml(text)
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ValueError("Hermes config is not a mapping")
    return data


def load_yaml(text):
    try:
        import yaml
        return yaml.safe_load(text)
    except ModuleNotFoundError:
        import hermes_yaml
        return hermes_yaml.safe_load(text)


def named_profile(value, *, allow_default=False):
    name = str(value or "").strip().lower()
    if allow_default and name == "default":
        return name
    if not PROFILE_NAME.fullmatch(name) or name in RESERVED:
        raise ValueError("Choose a lowercase agent name")
    return name


def install_household(profile_dir, plugin=None):
    source = plugin or os.environ.get("HOUSEHOLD_PLUGIN")
    if not source:
        return
    plugins = Path(profile_dir) / "plugins"
    plugins.mkdir(exist_ok=True)
    link = plugins / "household"
    if link.is_symlink() or link.exists():
        if link.is_symlink() and Path(os.readlink(link)) == Path(source):
            return
        if link.is_dir() and not link.is_symlink():
            return
        link.unlink()
    link.symlink_to(source, target_is_directory=True)


def lock_config(profile_dir, *, personal):
    profile_dir = Path(profile_dir)
    path = profile_dir / "config.yaml"
    current = read_config(path)
    plugins = current.get("plugins") if isinstance(current.get("plugins"), dict) else {}
    enabled = [name for name in plugins.get("enabled", []) if isinstance(name, str)]
    if "household" not in enabled:
        enabled.append("household")
    plugins = dict(plugins)
    plugins["enabled"] = enabled
    current["plugins"] = plugins
    current["tools"] = {"tool_search": {"enabled": "off"}}
    current["platform_toolsets"] = {
        platform: list(PERSONAL_TOOLSETS if personal else ROOM_PLATFORM_TOOLSETS)
        for platform in ("cli", "api_server")
    }
    agent = current.get("agent") if isinstance(current.get("agent"), dict) else {}
    agent = dict(agent)
    agent["disabled_toolsets"] = list(LOCKED_TOOLSETS if personal else ROOM_TOOLSETS)
    current["agent"] = agent
    profile_dir.mkdir(parents=True, exist_ok=True)
    fresh = profile_dir / "config.new"
    fresh.unlink(missing_ok=True)
    with fresh.open("x") as handle:
        json.dump(current, handle)
    fresh.replace(path)
    return current


def prepare_named(home, name, *, personal):
    name = named_profile(name)
    profile_dir = Path(home) / "profiles" / name
    if not profile_dir.is_dir():
        return False
    install_household(profile_dir)
    lock_config(profile_dir, personal=personal)
    return True


def lock_named_profiles(home, *, personal):
    root = Path(home) / "profiles"
    if not root.is_dir():
        return
    for profile_dir in sorted(root.iterdir()):
        if profile_dir.name.startswith(".") or not profile_dir.is_dir():
            continue
        try:
            named_profile(profile_dir.name)
        except ValueError:
            continue
        install_household(profile_dir)
        lock_config(profile_dir, personal=personal)
