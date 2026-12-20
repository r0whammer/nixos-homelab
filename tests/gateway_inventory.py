"""List gateway RPC methods from a pinned Hermes tree or installed package."""
import json
import re
import sys
from pathlib import Path

PATTERNS = (
    re.compile(r"""@_session_method\(\s*['"]([^'"]+)['"]"""),
    re.compile(r"""@_scoped_rpc\(\s*['"]([^'"]+)['"]"""),
    re.compile(r"""@_rpc\(\s*['"]([^'"]+)['"]"""),
    re.compile(r"""@method\(\s*['"]([^'"]+)['"]"""),
    re.compile(r"""(?<![\w.])method\(\s*['"]([^'"]+)['"]"""),
    re.compile(r"""canonical_method\(\s*['"]([^'"]+)['"]"""),
    re.compile(r"""_billing_view\(\s*['"]([^'"]+)['"]"""),
    re.compile(r"""_profile_handler\(\s*['"]([^'"]+)['"]"""),
)
NAME = re.compile(r"^[a-z][A-Za-z0-9_.]*$")


def methods_in(root):
    root = Path(root)
    found = set()
    contract = root / "apps/shared/src/gateway-contract.openrpc.json"
    if contract.is_file():
        found.update(item["name"] for item in json.loads(contract.read_text(encoding="utf-8"))["methods"])
    for folder in ("gateway", "tui_gateway"):
        base = root / folder
        if not base.is_dir():
            continue
        for path in base.rglob("*.py"):
            text = path.read_text(encoding="utf-8", errors="ignore")
            for pattern in PATTERNS:
                found.update(name for name in pattern.findall(text) if NAME.fullmatch(name))
    return found


def package_root(python):
    import subprocess
    code = "import gateway, pathlib; print(pathlib.Path(gateway.__file__).resolve().parent.parent)"
    out = subprocess.check_output([python, "-c", code], text=True)
    return Path(out.strip())


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("--source", "--python"):
        raise SystemExit("usage: gateway_inventory.py --source DIR | --python HERMES_PYTHON")
    root = Path(sys.argv[2]) if sys.argv[1] == "--source" else package_root(sys.argv[2])
    print(json.dumps(sorted(methods_in(root))))
