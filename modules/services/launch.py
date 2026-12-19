"""Map only this service's systemd credentials to upstream runtime interfaces."""
import json
import os
from pathlib import Path
import sys

credentials = Path(os.environ["CREDENTIALS_DIRECTORY"])
key = (credentials / "api").read_text().strip()
if len(key) < 32:
    raise SystemExit(1)
home = Path.home()
if sys.argv[1] == "agent":
    config = Path(os.environ["HERMES_HOME"])
    config.mkdir(exist_ok=True)
    for directory in ("cron", "sessions", "logs", "memories", "plugins", "skills"):
        (config / directory).mkdir(exist_ok=True)
    workspace = home / "workspace"
    workspace.mkdir(exist_ok=True)
    os.chdir(workspace)
    provider = json.loads((credentials / "provider").read_text())
    model = provider["model"]
    if provider.get("variable"):
        os.environ[provider["variable"]] = provider["key"]
    os.environ["API_SERVER_KEY"] = key
    policy = {
        "model": model,
        "platform_toolsets": {"api_server": ["memory"]},
        "agent": {"disabled_toolsets": [
            "terminal", "file", "browser", "web", "code_execution", "delegation",
            "cronjob", "skills", "connections", "mcp", "session_search",
        ]},
    }
    # JSON is valid YAML. Replace atomically, never include the credential.
    path = config / "config.new"
    path.unlink(missing_ok=True)
    with path.open("x") as f:
        json.dump(policy, f)
    path.replace(config / "config.yaml")
else:
    (home / "data").mkdir(exist_ok=True)
    os.environ.update(
        OPENAI_API_KEYS=key,
        WEBUI_SECRET_KEY=(credentials / "signing").read_text().strip(),
        WEBUI_ADMIN_PASSWORD=(credentials / "owner").read_text().strip(),
    )
os.execv(sys.argv[2], sys.argv[2:])
