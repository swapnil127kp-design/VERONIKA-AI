"""VERONIKA AI — Feature Adoption Manager

Tracks lifecycle of discovered capabilities and enforces that no feature is
marked AVAILABLE until implementation + tests pass and owner approval is recorded.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Dict, List, Optional

from memory.database import Database, db as default_db


class FeatureState(str, Enum):
    DISCOVERED = "DISCOVERED"
    INVESTIGATING = "INVESTIGATING"
    EVALUATED = "EVALUATED"
    PROPOSED = "PROPOSED"
    APPROVED = "APPROVED"
    IMPLEMENTING = "IMPLEMENTING"
    TESTING = "TESTING"
    AVAILABLE = "AVAILABLE"
    UNAVAILABLE = "UNAVAILABLE"
    DEPRECATED = "DEPRECATED"


@dataclass
class FeatureProposal:
    feature_id: str
    name: str
    description: str
    source: str
    documentation_url: str = ""
    pricing_tier: str = "free"  # free | local | paid
    status: FeatureState = FeatureState.DISCOVERED
    test_passed: bool = False
    owner_approved: bool = False
    dependencies: List[str] = field(default_factory=list)
    updated_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class FeatureAdoptionManager:
    """Registry & lifecycle state machine for VERONIKA self-evolution."""

    def __init__(self, database: Optional[Database] = None):
        self.db = database or default_db
        with self.db.get_cursor() as c:
            c.execute("""
                CREATE TABLE IF NOT EXISTS feature_adoption (
                    feature_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    description TEXT NOT NULL,
                    source TEXT NOT NULL,
                    documentation_url TEXT DEFAULT '',
                    pricing_tier TEXT NOT NULL DEFAULT 'free',
                    status TEXT NOT NULL,
                    test_passed INTEGER NOT NULL DEFAULT 0,
                    owner_approved INTEGER NOT NULL DEFAULT 0,
                    dependencies_json TEXT DEFAULT '[]',
                    updated_at TEXT NOT NULL
                )
            """)

    def register_proposal(self, proposal: FeatureProposal) -> FeatureProposal:
        now = datetime.now(timezone.utc).isoformat()
        proposal.updated_at = now
        with self.db.get_cursor() as c:
            c.execute(
                """
                INSERT INTO feature_adoption
                    (feature_id, name, description, source, documentation_url, pricing_tier,
                     status, test_passed, owner_approved, dependencies_json, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(feature_id) DO UPDATE SET
                    name = excluded.name,
                    description = excluded.description,
                    status = excluded.status,
                    test_passed = excluded.test_passed,
                    owner_approved = excluded.owner_approved,
                    updated_at = excluded.updated_at
                """,
                (
                    proposal.feature_id,
                    proposal.name,
                    proposal.description,
                    proposal.source,
                    proposal.documentation_url,
                    proposal.pricing_tier,
                    proposal.status.value,
                    int(proposal.test_passed),
                    int(proposal.owner_approved),
                    json.dumps(proposal.dependencies),
                    now,
                ),
            )
        return proposal

    def transition(
        self,
        feature_id: str,
        new_state: FeatureState,
        test_passed: Optional[bool] = None,
        owner_approved: Optional[bool] = None,
    ) -> dict:
        row = self.get(feature_id)
        if not row:
            raise KeyError(f"Unknown feature_id: {feature_id}")

        effective_test = bool(row["test_passed"]) if test_passed is None else bool(test_passed)
        effective_approved = bool(row["owner_approved"]) if owner_approved is None else bool(owner_approved)

        if new_state == FeatureState.AVAILABLE and not (effective_test and effective_approved):
            raise ValueError("Cannot mark feature AVAILABLE before tests pass and owner approves.")

        now = datetime.now(timezone.utc).isoformat()
        with self.db.get_cursor() as c:
            c.execute(
                """
                UPDATE feature_adoption
                SET status = ?, test_passed = ?, owner_approved = ?, updated_at = ?
                WHERE feature_id = ?
                """,
                (new_state.value, int(effective_test), int(effective_approved), now, feature_id),
            )
        return self.get(feature_id)

    def get(self, feature_id: str) -> Optional[dict]:
        with self.db.get_cursor() as c:
            c.execute("SELECT * FROM feature_adoption WHERE feature_id = ?", (feature_id,))
            r = c.fetchone()
            return dict(r) if r else None

    def list_all(self) -> List[dict]:
        with self.db.get_cursor() as c:
            c.execute("SELECT * FROM feature_adoption ORDER BY updated_at DESC")
            return [dict(r) for r in c.fetchall()]
