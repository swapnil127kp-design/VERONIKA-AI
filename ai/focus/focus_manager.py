"""VERONIKA AI — Focus Mode & Session Accountability Tracker."""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Optional

from memory.database import Database, db as default_db


@dataclass
class FocusSession:
    session_id: str
    task_label: str
    duration_minutes: int
    status: str  # active | paused | completed | cancelled
    started_at: str
    ended_at: Optional[str] = None


class FocusManager:
    """Non-invasive productivity timer & work-session summary manager."""

    def __init__(self, database: Optional[Database] = None):
        self.db = database or default_db
        with self.db.get_cursor() as c:
            c.execute("""
                CREATE TABLE IF NOT EXISTS focus_sessions (
                    session_id TEXT PRIMARY KEY,
                    task_label TEXT NOT NULL,
                    duration_minutes INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    started_at TEXT NOT NULL,
                    ended_at TEXT
                )
            """)

    def start_session(self, task_label: str, duration_minutes: int = 25) -> FocusSession:
        sid = f"focus-{uuid.uuid4().hex[:10]}"
        now = datetime.now(timezone.utc).isoformat()
        with self.db.get_cursor() as c:
            c.execute(
                "INSERT INTO focus_sessions (session_id, task_label, duration_minutes, status, started_at) VALUES (?, ?, ?, 'active', ?)",
                (sid, task_label, int(duration_minutes), now),
            )
        return FocusSession(sid, task_label, int(duration_minutes), "active", now)

    def update_status(self, session_id: str, status: str) -> bool:
        ended = datetime.now(timezone.utc).isoformat() if status in ("completed", "cancelled") else None
        with self.db.get_cursor() as c:
            c.execute(
                "UPDATE focus_sessions SET status = ?, ended_at = COALESCE(?, ended_at) WHERE session_id = ?",
                (status, ended, session_id),
            )
            return c.rowcount > 0

    def list_sessions(self, limit: int = 20) -> List[dict]:
        with self.db.get_cursor() as c:
            c.execute("SELECT * FROM focus_sessions ORDER BY started_at DESC LIMIT ?", (limit,))
            return [dict(r) for r in c.fetchall()]
