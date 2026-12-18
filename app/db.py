"""SQLite: committed records and the action journal (with Undo). Local and fast, safe inside the event loop."""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime

from app.config import settings
from app.logs import log

DB_PATH = settings.DATA_DIR / "lehrling.db"
_lock = threading.Lock()
_conn: sqlite3.Connection | None = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS records (
  id INTEGER PRIMARY KEY AUTOINCREMENT, app TEXT, mode TEXT, actor TEXT,
  state_json TEXT, status TEXT, created TEXT);
CREATE TABLE IF NOT EXISTS log (
  id INTEGER PRIMARY KEY AUTOINCREMENT, app TEXT, mode TEXT, actor TEXT, action TEXT,
  detail_json TEXT, record_id INTEGER, undone INTEGER DEFAULT 0, created TEXT);
"""


def _db() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        _conn = sqlite3.connect(DB_PATH, check_same_thread=False, isolation_level=None)
        _conn.row_factory = sqlite3.Row
        _conn.executescript(SCHEMA)
    return _conn


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def ping() -> str:
    with _lock:
        _db().execute("SELECT 1").fetchone()
    return "ok"


def commit_record(app: str, mode: str, actor: str, state: dict) -> tuple[int, int]:
    action = str(state.get("action") or "")
    with _lock:
        cur = _db().execute(
            "INSERT INTO records(app, mode, actor, state_json, status, created) VALUES (?,?,?,?,?,?)",
            (app, mode, actor, json.dumps(state, ensure_ascii=False), action, _now()))
        record_id = cur.lastrowid
        cur = _db().execute(
            "INSERT INTO log(app, mode, actor, action, detail_json, record_id, created) VALUES (?,?,?,?,?,?,?)",
            (app, mode, actor, action, json.dumps(state, ensure_ascii=False), record_id, _now()))
        log_id = cur.lastrowid
    log.info("store", "db.commit", f"{app}/{mode} {actor}: {action}", record_id=record_id, log_id=log_id, state=state)
    return record_id, log_id


def add_log(app: str, mode: str, actor: str, action: str, detail: dict, record_id: int | None = None) -> int:
    with _lock:
        cur = _db().execute(
            "INSERT INTO log(app, mode, actor, action, detail_json, record_id, created) VALUES (?,?,?,?,?,?,?)",
            (app, mode, actor, action, json.dumps(detail, ensure_ascii=False), record_id, _now()))
        return cur.lastrowid


def _row(r: sqlite3.Row) -> dict:
    d = dict(r)
    d["detail"] = json.loads(d.pop("detail_json") or "{}")
    d["undone"] = bool(d["undone"])
    return d


def list_log(mode: str | None = None, limit: int = 200) -> list[dict]:
    with _lock:
        if mode:
            rows = _db().execute("SELECT * FROM log WHERE mode=? ORDER BY id DESC LIMIT ?", (mode, limit)).fetchall()
        else:
            rows = _db().execute("SELECT * FROM log ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [_row(r) for r in rows]


def get_log(log_id: int) -> dict | None:
    with _lock:
        r = _db().execute("SELECT * FROM log WHERE id=?", (log_id,)).fetchone()
    return _row(r) if r else None


def last_log(actor: str = "agent", mode: str = "live") -> dict | None:
    """Latest not-undone journal entry with a committed record (for undo_last)."""
    with _lock:
        r = _db().execute(
            "SELECT * FROM log WHERE actor=? AND mode=? AND undone=0 AND record_id IS NOT NULL ORDER BY id DESC LIMIT 1",
            (actor, mode)).fetchone()
    return _row(r) if r else None


def undo(log_id: int) -> dict:
    entry = get_log(log_id)
    if entry is None:
        raise KeyError(f"journal entry {log_id} not found")
    if entry["undone"]:
        return {"ok": True, "id": log_id, "record_id": entry["record_id"], "status": "reverted", "already": True, "entry": entry}
    with _lock:
        _db().execute("UPDATE log SET undone=1 WHERE id=?", (log_id,))
        if entry["record_id"]:
            _db().execute("UPDATE records SET status='reverted' WHERE id=?", (entry["record_id"],))
    log.info("store", "db.undo", f"undo journal {log_id} ({entry['action']} by {entry['actor']})",
             log_id=log_id, record_id=entry["record_id"])
    entry["undone"] = True
    return {"ok": True, "id": log_id, "record_id": entry["record_id"], "status": "reverted", "entry": entry}


def active_tickets(app: str, mode: str) -> set[str]:
    """Tickets with a committed, not reverted record (hidden from the open list)."""
    from app import domain
    with _lock:
        rows = _db().execute(
            "SELECT state_json FROM records WHERE app=? AND mode=? AND status!='reverted'", (app, mode)).fetchall()
    out = set()
    for r in rows:
        state = json.loads(r["state_json"] or "{}")
        ticket = domain.ticket_of(state)
        if ticket:
            out.add(ticket)
    return out


def reset(mode: str | None = None) -> None:
    with _lock:
        if mode:
            _db().execute("DELETE FROM records WHERE mode=?", (mode,))
            _db().execute("DELETE FROM log WHERE mode=?", (mode,))
        else:
            _db().execute("DELETE FROM records")
            _db().execute("DELETE FROM log")
    log.info("store", "db.reset", f"reset {mode or 'all'}")


def undo_last(actor: str = "agent", mode: str = "live") -> dict:
    """undo_last tool: revert the latest agent action in live mode (trust.on_undo is called by tools.py)."""
    from app import domain, events

    entry = last_log(actor, mode)
    if entry is None:
        log.info("store", "db.undo_last.empty", "nothing to undo")
        return {"ok": False, "reason": "nothing to undo"}
    result = undo(entry["id"])
    ticket = domain.ticket_of(entry["detail"])
    events.emit("result", f"Undone: {domain.button_for(entry['action']) or entry['action']} on {domain.noun()} {ticket}".strip(), component="store")
    return {k: v for k, v in result.items() if k != "entry"}
