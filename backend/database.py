import json
import os
import sqlite3
from datetime import datetime, timezone

DB_PATH = os.getenv("DB_PATH", "nagarfix.db")


def _conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with _conn() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS complaints(
            complaint_id TEXT PRIMARY KEY,
            tracking_id TEXT,
            issue_type TEXT, severity INT, summary TEXT,
            location TEXT, authority TEXT, user_contact TEXT,
            status TEXT, escalation_level INT DEFAULT 0,
            follow_up_count INT DEFAULT 0,
            days_offset INT DEFAULT 0,
            draft TEXT, rti_draft TEXT,
            created_at TEXT)""")
        c.execute("""CREATE TABLE IF NOT EXISTS events(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            complaint_id TEXT, ts TEXT, kind TEXT, message TEXT)""")


def save_complaint(state: dict, tracking_id: str):
    with _conn() as c:
        c.execute("""INSERT OR REPLACE INTO complaints
            (complaint_id, tracking_id, issue_type, severity, summary,
             location, authority, user_contact, status,
             escalation_level, follow_up_count, draft, created_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (state["complaint_id"], tracking_id, state["issue_type"],
             state["severity"], state.get("issue_summary", ""),
             json.dumps(state["location"]), json.dumps(state["authority"]),
             json.dumps(state["user_contact"]), state["status"],
             state.get("escalation_level", 0),
             state.get("follow_up_count", 0),
             state.get("complaint_draft", ""),
             datetime.now(timezone.utc).isoformat()))


def get_complaint(cid: str) -> dict | None:
    with _conn() as c:
        row = c.execute("SELECT * FROM complaints WHERE complaint_id=?",
                        (cid,)).fetchone()
    if not row:
        return None
    d = dict(row)
    for k in ("location", "authority", "user_contact"):
        d[k] = json.loads(d[k])
    created = datetime.fromisoformat(d["created_at"])
    d["days_open"] = (datetime.now(timezone.utc) - created).days + d["days_offset"]
    return d


def list_complaints() -> list[dict]:
    with _conn() as c:
        rows = c.execute("SELECT * FROM complaints ORDER BY created_at DESC").fetchall()
    out = []
    for r in rows:
        d = dict(r)
        for k in ("location", "authority", "user_contact"):
            d[k] = json.loads(d[k])
        created = datetime.fromisoformat(d["created_at"])
        d["days_open"] = (datetime.now(timezone.utc) - created).days + d["days_offset"]
        out.append(d)
    return out


def update_fields(cid: str, **fields):
    cols = {k: v for k, v in fields.items()
            if k in ("status", "escalation_level", "follow_up_count", "rti_draft")}
    if not cols:
        return
    sets = ", ".join(f"{k}=?" for k in cols)
    with _conn() as c:
        c.execute(f"UPDATE complaints SET {sets} WHERE complaint_id=?",
                  (*cols.values(), cid))


def bump_days(cid: str, n: int):
    with _conn() as c:
        c.execute("UPDATE complaints SET days_offset = days_offset + ? "
                  "WHERE complaint_id=?", (n, cid))


def log_event(cid: str, kind: str, message: str):
    with _conn() as c:
        c.execute("INSERT INTO events (complaint_id, ts, kind, message) VALUES (?,?,?,?)",
                  (cid, datetime.now(timezone.utc).isoformat(), kind, message))


def get_events(cid: str) -> list[dict]:
    with _conn() as c:
        rows = c.execute("SELECT * FROM events WHERE complaint_id=? ORDER BY ts",
                         (cid,)).fetchall()
    return [dict(r) for r in rows]