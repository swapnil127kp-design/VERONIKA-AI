"""Calendar Agent — availability checking, conflict detection, and approval-gated event creation."""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from memory.database import Database, db as default_db


@dataclass
class CalendarEvent:
    event_id: str
    title: str
    start_iso: str
    end_iso: str
    description: str = ""
    source: str = "local"


class CalendarAgent:
    """Manages local/authorized calendar schedule with conflict checking & approval gates."""

    def __init__(self, database: Optional[Database] = None):
        self.db = database or default_db
        with self.db.get_cursor() as c:
            c.execute("""
                CREATE TABLE IF NOT EXISTS calendar_events (
                    event_id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    start_iso TEXT NOT NULL,
                    end_iso TEXT NOT NULL,
                    description TEXT DEFAULT '',
                    source TEXT DEFAULT 'local',
                    created_at TEXT NOT NULL
                )
            """)

    def find_conflicts(self, start_iso: str, end_iso: str) -> List[dict]:
        start_dt = datetime.fromisoformat(start_iso)
        end_dt = datetime.fromisoformat(end_iso)
        with self.db.get_cursor() as c:
            c.execute("SELECT * FROM calendar_events ORDER BY start_iso ASC")
            rows = [dict(r) for r in c.fetchall()]
        conflicts = []
        for r in rows:
            rs = datetime.fromisoformat(r["start_iso"])
            re_ = datetime.fromisoformat(r["end_iso"])
            if start_dt < re_ and end_dt > rs:
                conflicts.append(r)
        return conflicts

    def schedule_event(
        self,
        title: str,
        start_iso: str,
        duration_minutes: int = 60,
        description: str = "",
        approved: bool = False,
    ) -> Dict[str, object]:
        start_dt = datetime.fromisoformat(start_iso)
        end_dt = start_dt + timedelta(minutes=max(5, duration_minutes))
        end_iso = end_dt.isoformat()

        conflicts = self.find_conflicts(start_iso, end_iso)
        if conflicts:
            return {
                "created": False,
                "reason": "Schedule conflict detected",
                "conflicts": conflicts,
            }
        if not approved:
            return {
                "created": False,
                "requires_approval": True,
                "proposed_event": {"title": title, "start_iso": start_iso, "end_iso": end_iso},
            }

        eid = f"cal-{uuid.uuid4().hex[:10]}"
        now = datetime.now(timezone.utc).isoformat()
        with self.db.get_cursor() as c:
            c.execute(
                """
                INSERT INTO calendar_events (event_id, title, start_iso, end_iso, description, source, created_at)
                VALUES (?, ?, ?, ?, ?, 'local', ?)
                """,
                (eid, title, start_iso, end_iso, description, now),
            )
        return {"created": True, "event_id": eid, "title": title, "start_iso": start_iso, "end_iso": end_iso}

    def list_events(self, limit: int = 50) -> List[dict]:
        with self.db.get_cursor() as c:
            c.execute("SELECT * FROM calendar_events ORDER BY start_iso ASC LIMIT ?", (limit,))
            return [dict(r) for r in c.fetchall()]
