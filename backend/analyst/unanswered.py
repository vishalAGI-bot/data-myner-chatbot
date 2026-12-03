"""Questions the data could not answer, kept so an analyst can answer them later.

Every question the assistant tells the user "Our Analyst will get back to you" for is written here as an
open row. An analyst lists the open rows (GET /api/unanswered) and marks one resolved once they have replied.
The file is SQLite under backend/data/ (git-ignored); set ANALYST_UNANSWERED_DB to move it.
"""

from __future__ import annotations

import os
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

PATH = Path(os.getenv("ANALYST_UNANSWERED_DB", Path(__file__).resolve().parent.parent / "data" / "unanswered_queries.db"))
_lock = threading.Lock()


def _connect() -> sqlite3.Connection:
    PATH.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(PATH)
    db.row_factory = sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS unanswered_query (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        asked_at TEXT NOT NULL,
        request_id TEXT NOT NULL DEFAULT '',
        message TEXT NOT NULL,          -- what the user typed
        question TEXT NOT NULL,         -- the part the data could not answer
        reason TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'open',   -- open | resolved
        resolved_at TEXT,
        resolution TEXT NOT NULL DEFAULT '')""")
    return db


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def record(items: list[dict], message: str, request_id: str = "") -> None:
    """Log each unanswered question as open. Never raises: a logging failure must not lose the user's answer."""
    if not items:
        return
    try:
        with _lock, _connect() as db:
            db.executemany(
                "INSERT INTO unanswered_query (asked_at, request_id, message, question, reason) VALUES (?,?,?,?,?)",
                [(_now(), request_id, message, i.get("question") or message, i.get("reason") or "") for i in items])
    except Exception:
        import logging
        logging.getLogger("analyst.unanswered").exception("could not record unanswered query")


def list_rows(status: str = "open", limit: int = 200) -> list[dict]:
    with _lock, _connect() as db:
        sql = "SELECT * FROM unanswered_query" + (" WHERE status = ?" if status != "all" else "")
        rows = db.execute(sql + " ORDER BY id DESC LIMIT ?", ((status, limit) if status != "all" else (limit,)))
        return [dict(r) for r in rows]


def resolve(row_id: int, resolution: str = "") -> bool:
    with _lock, _connect() as db:
        cur = db.execute("UPDATE unanswered_query SET status='resolved', resolved_at=?, resolution=? "
                         "WHERE id=? AND status='open'", (_now(), resolution, row_id))
        return cur.rowcount > 0
