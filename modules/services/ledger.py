"""Local, serialized household proposals. No chat database or model credentials."""
import json
from http.client import HTTPConnection, HTTPException
import uuid
import os
from pathlib import Path
import re
import socket
import socketserver
import sqlite3
import struct

SOCKET = Path("/run/household/requests.sock")


def connect(path):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS requests (
        id INTEGER PRIMARY KEY AUTOINCREMENT, member TEXT NOT NULL,
        entity TEXT NOT NULL, area TEXT NOT NULL, time TEXT NOT NULL, action TEXT NOT NULL,
        created TEXT DEFAULT CURRENT_TIMESTAMP, state TEXT DEFAULT 'pending',
        decided TEXT, automation_id TEXT UNIQUE)""")
    db.executescript("""
        CREATE TABLE IF NOT EXISTS items (
            id INTEGER PRIMARY KEY, member TEXT NOT NULL, bucket TEXT NOT NULL, body TEXT NOT NULL,
            created TEXT DEFAULT CURRENT_TIMESTAMP, done_by TEXT);
        CREATE UNIQUE INDEX IF NOT EXISTS active_item ON items(bucket,body) WHERE done_by IS NULL;
        CREATE TABLE IF NOT EXISTS permission (
            member TEXT, capability TEXT, enabled INTEGER, PRIMARY KEY(member, capability));
        CREATE TABLE IF NOT EXISTS decisions (
            request INTEGER PRIMARY KEY, member TEXT NOT NULL, decided TEXT DEFAULT CURRENT_TIMESTAMP);
    """)
    return db


def minutes(value):
    return int(value[:2])*60 + int(value[3:])


def related(db, item):
    matches = []
    for row in db.execute("""SELECT * FROM requests WHERE state IN ('pending','approved','applied')
                             AND (entity=? OR area=?) ORDER BY id DESC""", (item["entity"], item["area"])):
        if row["id"] == item.get("id"):
            continue
        delta = abs(minutes(row["time"]) - minutes(item["time"]))
        near = min(delta, 1440-delta) <= 30
        same = row["entity"] == item["entity"]
        if same or near:
            kind = "related"
            if near:
                kind = "possible conflict" if row["action"] != item["action"] else "possible duplicate"
            matches.append(dict(row, match=kind))
    return matches


def publish(item):
    # Only the opt-in local connector gets this credential. Never follow redirects.
    if not os.environ.get("CREDENTIALS_DIRECTORY") or not item["entity"].startswith("light."):
        return {"error": "Local Home Assistant is disabled or this is not a light."}
    token = (Path(os.environ["CREDENTIALS_DIRECTORY"]) / "ha-token").read_text().strip()
    if not token:
        return {"error": "Missing Home Assistant credential"}
    automation = {
        "alias": f"Household {item['id']} {item['entity']} {item['action']}",
        "triggers": [{"trigger": "time", "at": item["time"] + ":00"}],
        "conditions": [],
        "actions": [{"action": "light.turn_" + item["action"], "target": {"entity_id": item["entity"]}}],
        "mode": "single",
    }
    conn = HTTPConnection("127.0.0.1", 8123, timeout=5)
    try:
        conn.request("POST", "/api/config/automation/config/" + item["automation_id"], json.dumps(automation),
                     {"Authorization": "Bearer " + token, "Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status == 200 and json.load(response).get("result") == "ok":
            return {"applied": True}
    except (OSError, ValueError, HTTPException, AttributeError):
        pass
    finally:
        conn.close()
    return {"error": "Unverified write. Inspect Home Assistant before retrying the same ID."}


ACCESS = json.loads(os.environ.get("ACCESS", "{}"))
CAPABILITIES = ("read", "edit", "propose", "approve")


def permissions(db, member):
    role = ACCESS.get(member, {})
    flags = {"read": True, "edit": True, "propose": True, "approve": role.get("approve", False)}
    flags.update({r["capability"]: bool(r["enabled"]) for r in db.execute(
        "SELECT * FROM permission WHERE member=?", (member,))})
    if role.get("room", True):
        flags["approve"] = False
    return flags


def require_access(db, member, capability):
    flags = permissions(db, member)
    if not flags["read"] or not flags[capability]:
        raise ValueError


def shared(db, member, req):
    op = req.get("operation")
    if member == "@operator" and op in ("permissions", "set"):
        if op == "set":
            name, cap, enabled = req["member"], req["capability"], req["enabled"]
            if name not in ACCESS or cap not in CAPABILITIES or type(enabled) is not bool:
                raise ValueError
            if cap == "approve" and ACCESS[name]["room"]:
                raise ValueError
            db.execute("INSERT OR REPLACE INTO permission VALUES (?,?,?)", (name, cap, enabled))
        return {n: dict(login=r["login"], room=r["room"], **permissions(db, n)) for n, r in ACCESS.items()}
    require_access(db, member, "read")
    if op == "requests" and set(req) == {"operation"}:
        return {"requests": [dict(r) for r in db.execute(
            "SELECT id,member,entity,area,time,action,state, (SELECT member FROM decisions WHERE request=id) AS approved_by FROM requests ORDER BY id DESC LIMIT 60")]}
    if op == "review" and set(req) == {"operation", "id"}:
        result = handle(db, "@operator", req)
        if permissions(db, member)["approve"]:
            result["confirm_in_browser"] = f"https://{ACCESS[member]['domain']}/household/{req['id']}"
        result["related"] = result["related"][:40]
        return result
    if op == "items" and set(req) <= {"operation", "list"}:
        name = req.get("list")
        if name is None:
            return {"lists": [dict(r) for r in db.execute(
                "SELECT bucket AS name,count(*) AS open FROM items WHERE done_by IS NULL GROUP BY bucket LIMIT 80")]}
        return {"items": [dict(r) for r in db.execute(
            "SELECT id,member,body,created FROM items WHERE bucket=? AND done_by IS NULL ORDER BY id DESC LIMIT 40",
            (name,))]}
    if op == "add" and set(req) == {"operation", "list", "text"}:
        require_access(db, member, "edit")
        bucket, text = req["list"], req["text"].strip()
        if not re.fullmatch("[a-z][a-z0-9_]{0,31}", bucket) or not text.isprintable() or not 1 <= len(text) <= 240:
            raise ValueError
        db.execute("INSERT OR IGNORE INTO items(member,bucket,body) VALUES (?,?,?)", (member, bucket, text))
        return dict(db.execute("SELECT id,member,bucket,body FROM items WHERE bucket=? AND body=? AND done_by IS NULL",
                               (bucket, text)).fetchone())
    if op == "complete" and set(req) == {"operation", "id"} and type(req["id"]) is int:
        require_access(db, member, "edit")
        if db.execute("UPDATE items SET done_by=? WHERE id=? AND done_by IS NULL", (member, req["id"])).rowcount != 1:
            raise ValueError
        return {"completed": req["id"]}
    raise ValueError


def handle(db, member, req):
    if not isinstance(req, dict):
        raise ValueError
    op = req.get("operation")
    if op in ("requests", "items", "add", "complete", "permissions", "set") or (op == "review" and member != "@operator"):
        return shared(db, member, req)
    if member != "@operator":
        require_access(db, member, "propose" if op in ("propose", "withdraw") else "read")
    if member == "@operator" and op == "list":
        return {"requests": [dict(r) for r in db.execute("SELECT * FROM requests ORDER BY id DESC LIMIT 100")]}
    if op in ("review", "approve", "cancel", "withdraw", "apply"):
        if type(req.get("id")) is not int or (op != "withdraw" and member != "@operator"):
            raise ValueError
        row = db.execute("SELECT * FROM requests WHERE id=?", (req["id"],)).fetchone()
        if not row or (op == "withdraw" and row["member"] != member):
            raise ValueError
        item = dict(row)
        matches = related(db, item)
        if op == "review":
            return dict(request=item, related=matches)
        if op == "apply":
            if item["state"] != "approved" or req.get("reviewed") != [r["id"] for r in matches]:
                raise ValueError
            if any(r["entity"] == item["entity"] and r["time"] == item["time"] for r in matches):
                return {"error": "Resolve other requests for this entity and time first."}
            result = publish(item)
            if result.get("applied"):
                db.execute("UPDATE requests SET state='applied', decided=CURRENT_TIMESTAMP WHERE id=?", (item["id"],))
            return result
        if item["state"] != "pending" and not (op == "cancel" and item["state"] == "approved"):
            raise ValueError
        if op == "approve" and req.get("reviewed") != [r["id"] for r in matches]:
            return {"error": "Related requests changed. Review again."}
        state = "approved" if op == "approve" else "cancelled"
        db.execute("UPDATE requests SET state=?, decided=CURRENT_TIMESTAMP WHERE id=?", (state, item["id"]))
        return dict(id=item["id"], state=state, applied=False)
    if op not in ("check", "propose") or set(req) != {"operation", "entity", "area", "time", "action"}:
        raise ValueError
    if not (re.fullmatch(r"[a-z][a-z0-9_]{0,31}\.[a-z0-9_]{1,64}", req["entity"])
            and re.fullmatch(r"[a-z][a-z0-9_]{0,39}", req["area"])
            and re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", req["time"])
            and req["action"] in ("on", "off")):
        raise ValueError
    matches = related(db, req)
    result = dict(related=matches[:40], total=len(matches), applied=False)
    if op == "propose":
        for row in matches:
            if row["member"] == member and all(row[k] == req[k] for k in ("entity","area","time","action")):
                return dict(result, id=row["id"], state=row["state"], applied=row["state"] == "applied")
        cursor = db.execute("INSERT INTO requests(member,entity,area,time,action,automation_id) VALUES (?,?,?,?,?,?)",
                            (member, req["entity"], req["area"], req["time"], req["action"], "household_" + uuid.uuid4().hex))
        result.update(id=cursor.lastrowid, state="pending")
    return result


class Handler(socketserver.StreamRequestHandler):
    timeout = 3

    def handle(self):
        _, uid, _ = struct.unpack("3i", self.request.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
        try:
            member = "@operator" if uid == 0 else self.server.members[str(uid)]
            payload = self.rfile.readline(2049)
            if len(payload) > 2048 or not payload.endswith(b"\n"):
                raise ValueError
            with self.server.db as db:
                result = handle(db, member, json.loads(payload))
        except (KeyError, TypeError, ValueError, RecursionError, OverflowError, AttributeError, sqlite3.Error):
            result = {"error": "Invalid request or permission denied."}
        self.wfile.write(json.dumps(result, ensure_ascii=False).encode() + b"\n")


if __name__ == "__main__":
    SOCKET.unlink(missing_ok=True)
    with socketserver.UnixStreamServer(str(SOCKET), Handler) as server:
        server.members = json.loads(os.environ["MEMBERS"])
        server.db = connect("/var/lib/household/requests.sqlite")
        SOCKET.chmod(0o660)
        server.serve_forever()
