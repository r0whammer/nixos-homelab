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


def handle(db, member, req):
    if not isinstance(req, dict):
        raise ValueError
    op = req.get("operation")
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
        except (KeyError, TypeError, ValueError, RecursionError, OverflowError):
            result = {"error": "Invalid or unauthorized request. Use a daily entity, area, HH:MM and on/off."}
        self.wfile.write(json.dumps(result).encode() + b"\n")


if __name__ == "__main__":
    SOCKET.unlink(missing_ok=True)
    with socketserver.UnixStreamServer(str(SOCKET), Handler) as server:
        server.members = json.loads(os.environ["MEMBERS"])
        server.db = connect("/var/lib/household/requests.sqlite")
        SOCKET.chmod(0o660)
        server.serve_forever()
