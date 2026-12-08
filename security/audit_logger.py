"""Local SQLite security audit logger."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import List, Optional

from memory.database import Database, db as default_db


class LocalAuditLogger:
    """Appends immutable security/automation audit entries into local SQLite."""

    def __init__(self, database: Optional[Database] = None):
        self.db = database or default_db
        with self.db.get_cursor() as c:
            c.execute("""
                CREATE TABLE IF NOT EXISTS local_audit_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    actor TEXT NOT NULL,
                    action TEXT NOT NULL,
                    target TEXT DEFAULT '',
                    outcome TEXT NOT NULL,
                    details_json TEXT DEFAULT '{}',
                    timestamp TEXT NOT NULL
                )
            """)

    def record(self, actor: str, action: str, outcome: str, target: str = "", details: Optional[dict] = None) -> int:
        now = datetime.now(timezone.utc).isoformat()
        with self.db.get_cursor() as c:
            c.execute(
                """
                INSERT INTO local_audit_logs (actor, action, target, outcome, details_json, timestamp)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (actor, action, target, outcome, json.dumps(details or {}), now),
            )
            return c.lastrowid

    def recent(self, limit: int = 100) -> List[dict]:
        with self.db.get_cursor() as c:
            c.execute("SELECT * FROM local_audit_logs ORDER BY id DESC LIMIT ?", (limit,))
            return [dict(r) for r in c.fetchall()]
