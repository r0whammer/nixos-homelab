"""Bridge per-session Hermes project paths to an isolated per-user worker."""
import os
from pathlib import Path
import re
import secrets
import socket


def root():
    return Path(os.environ.get("PERSONAL_WORKSPACE", "/workspace"))


def relative(path):
    if not path or path == str(root()):
        return "general"
    name = str(Path(path).relative_to(root()))
    if not re.fullmatch(r"general|projects/[a-z0-9][a-z0-9_-]{0,63}", name):
        raise ValueError("Select a managed project")
    return name


def current():
    from agent.runtime_cwd import scoped_session_cwd, resolve_agent_cwd
    path = scoped_session_cwd() or str(resolve_agent_cwd())
    return relative(path)


def worker(command, timeout=10):
    if os.environ.get("ROOM") or not os.environ.get("WORK_SOCKET"):
        raise ValueError
    with socket.socket(socket.AF_UNIX) as sock:
        sock.settimeout(timeout)
        sock.connect(os.environ["WORK_SOCKET"])
        sock.sendall(command.encode() + b"\n")
        sock.shutdown(socket.SHUT_WR)
        with sock.makefile("rb") as reader:
            output = reader.read(16385)
    text = output[:16384].decode(errors="replace")
    status = re.search(r"\nExit status (\d+)\n\Z", text) if len(output) <= 16384 else None
    return {"output": text[:status.start()] if status else text, "truncated": len(output) > 16384,
            "exit_code": int(status[1]) if status else None}


def enter(folder):
    return f'cd -P -- /workspace/{folder} && test "$PWD" = /workspace/{folder} || exit 1\n'


def prepare(path, create=False):
    # Never let the gateway follow a project symlink into its own credentials.
    folder = relative(path)
    if not folder.startswith("projects/"):
        return
    cmd = 'set -e\ntest ! -L projects\n'
    if create:
        cmd += f'mkdir -- {folder}\n'
    result = worker(cmd + enter(folder) + 'if test -f AGENTS.md && test ! -L AGENTS.md; then head -c 15000 AGENTS.md; fi')
    if result["exit_code"] != 0:
        raise ValueError("Project folder unavailable or already exists")
    mirror = root() / folder
    mirror.mkdir(exist_ok=True)
    target = mirror / "AGENTS.md"
    if result["output"]:
        temp = mirror / (".instructions-" + secrets.token_hex(8))
        temp.write_text(result["output"])
        temp.replace(target)
    else:
        target.unlink(missing_ok=True)


def new_project(params):
    from hermes_cli import projects_db as db
    name = str(params.get("name") or "").strip()
    if not name or len(name) > 120:
        raise ValueError("Provide a project name")
    slug = db.normalize_slug(params.get("slug")) or db._slugify(name)
    path = str(root() / "projects" / slug)
    prepare(path, create=True)
    return dict(name=name, slug=slug, primary_path=path, folders=[path],
                description=str(params.get("description") or "")[:1000], use=params.get("use") is True)


def selected(params):
    from hermes_cli import projects_db as db
    path = params.get("cwd")
    with db.connect_closing() as conn:
        if path:
            folder = relative(path)
            if folder == "general":
                return str(root() / folder)
            project = db.get_project(conn, folder.split("/")[1])
        else:
            pid = params.get("project_id") or db.get_active_id(conn)
            if not pid:
                return str(root() / "general")
            project = db.get_project(conn, pid)
        if not project or project.archived:
            raise ValueError("Unknown project")
        prepare(project.primary_path)
        return project.primary_path


def manage(args):
    from hermes_cli import projects_db as db
    op = args["operation"]
    with db.connect_closing() as conn:
        if op == "list":
            return dict(current=current(), projects=[p.slug for p in db.list_projects(conn)])
        if op == "create":
            data = new_project(args)
            data.pop("use")
            pid = db.create_project(conn, **data)
        elif op == "general":
            pid = None
        else:
            project = db.get_project(conn, args["slug"])
            if not project:
                raise ValueError
            pid = project.id
            if op == "delete":
                choice = args.get("files")
                if choice not in ("keep", "trash"):
                    return {"ask": "Keep project files or move them to trash? Ask before proceeding."}
                folder = relative(project.primary_path)
                if not folder.startswith("projects/") or folder != "projects/" + project.slug:
                    raise ValueError
                if choice == "trash":
                    dest = "scratch/trash-" + folder.split("/")[1] + "-" + secrets.token_hex(4)
                    result = worker(f"set -e; test ! -L projects; test ! -L scratch; mv -T -- {folder} {dest}")
                    if result["exit_code"] != 0:
                        raise ValueError
                db.delete_project(conn, pid)
                return {"removed": project.slug, "files": folder if choice == "keep" else dest}
            if op != "select":
                raise ValueError
        db.set_active(conn, pid)
        return {"selected_for_new_chats": pid or "general", "next": "Start a new chat. Existing chats retain their folder."}
