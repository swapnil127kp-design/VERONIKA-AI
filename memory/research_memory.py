"""Persistent SQLite Research & Teardown Memory (cross-device sync-ready metadata)."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import List, Optional

from memory.database import Database, db as default_db


class ResearchMemory:
    """Stores REA teardown reports, evidence metadata, and reconstruction blueprints."""

    def __init__(self, database: Optional[Database] = None):
        self.db = database or default_db
        with self.db.get_cursor() as c:
            c.execute("""
                CREATE TABLE IF NOT EXISTS research_reports (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    evidence_id TEXT UNIQUE NOT NULL,
                    target TEXT NOT NULL,
                    target_kind TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    report_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
            """)

    def save_report(self, evidence_id: str, target: str, target_kind: str, summary: str, report: dict) -> int:
        now = datetime.now(timezone.utc).isoformat()
        with self.db.get_cursor() as c:
            c.execute(
                """
                INSERT INTO research_reports (evidence_id, target, target_kind, summary, report_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(evidence_id) DO UPDATE SET
                    summary = excluded.summary,
                    report_json = excluded.report_json
                """,
                (evidence_id, target, target_kind, summary, json.dumps(report), now),
            )
            c.execute("SELECT id FROM research_reports WHERE evidence_id = ?", (evidence_id,))
            return int(c.fetchone()["id"])

    def search_reports(self, query: str, limit: int = 20) -> List[dict]:
        pat = f"%{query}%"
        with self.db.get_cursor() as c:
            c.execute(
                """
                SELECT * FROM research_reports
                WHERE target LIKE ? OR summary LIKE ? OR report_json LIKE ?
                ORDER BY id DESC LIMIT ?
                """,
                (pat, pat, pat, limit),
            )
            rows = c.fetchall()
        return [
            {
                "id": r["id"],
                "evidence_id": r["evidence_id"],
                "target": r["target"],
                "target_kind": r["target_kind"],
                "summary": r["summary"],
                "report": json.loads(r["report_json"]),
                "created_at": r["created_at"],
            }
            for r in rows
        ]
