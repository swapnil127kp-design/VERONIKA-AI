"""
VERONIKA AI — Neural Galaxy Activity Events & Real-Time Data Flow

Tracks concrete backend execution steps and emits graph activity pulses to
subscribers (WebSocket bridge, UI timeline, and audit logs). Never exposes
private chain-of-thought or secrets.
"""
from __future__ import annotations

import json
import logging
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Callable, Dict, List, Optional

from memory.database import Database, db as default_db

logger = logging.getLogger(__name__)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ActivityStage(str, Enum):
    UNDERSTANDING_REQUEST = "understanding_request"
    CREATING_PLAN = "creating_plan"
    SELECTING_AGENT = "selecting_agent"
    SELECTING_MODEL = "selecting_model"
    SEARCHING_RESOURCES = "searching_resources"
    INVESTIGATING_REA = "investigating_rea"
    READING_EVIDENCE = "reading_evidence"
    EDITING_FILES = "editing_files"
    RUNNING_TESTS = "running_tests"
    REVIEWING_OUTPUT = "reviewing_output"
    WAITING_APPROVAL = "waiting_approval"
    SYNCHRONIZING = "synchronizing"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class ActivityEvent:
    event_id: str
    task_id: str
    stage: ActivityStage
    summary: str
    agent_node_id: Optional[str] = None
    model_node_id: Optional[str] = None
    source_node_id: Optional[str] = None
    target_node_id: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    timestamp: str = field(default_factory=_utc_now)

    def to_dict(self) -> dict:
        return {
            "event_id": self.event_id,
            "task_id": self.task_id,
            "stage": self.stage.value,
            "summary": self.summary,
            "agent_node_id": self.agent_node_id,
            "model_node_id": self.model_node_id,
            "source_node_id": self.source_node_id,
            "target_node_id": self.target_node_id,
            "metadata": self.metadata,
            "timestamp": self.timestamp,
        }


class ActivityEventBus:
    """Stores and broadcasts traceable Galaxy activity events."""

    def __init__(self, database: Optional[Database] = None):
        self.db = database or default_db
        self._listeners: List[Callable[[dict], None]] = []
        self._lock = threading.Lock()
        self._init_table()

    def _init_table(self) -> None:
        with self.db.get_cursor() as c:
            c.execute("""
                CREATE TABLE IF NOT EXISTS galaxy_activity_events (
                    event_id TEXT PRIMARY KEY,
                    task_id TEXT NOT NULL,
                    stage TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    agent_node_id TEXT,
                    model_node_id TEXT,
                    source_node_id TEXT,
                    target_node_id TEXT,
                    metadata_json TEXT DEFAULT '{}',
                    timestamp TEXT NOT NULL
                )
            """)
            c.execute(
                "CREATE INDEX IF NOT EXISTS idx_galaxy_activity_ts ON galaxy_activity_events(timestamp DESC)"
            )

    def subscribe(self, callback: Callable[[dict], None]) -> None:
        with self._lock:
            if callback not in self._listeners:
                self._listeners.append(callback)

    def unsubscribe(self, callback: Callable[[dict], None]) -> None:
        with self._lock:
            if callback in self._listeners:
                self._listeners.remove(callback)

    def emit(
        self,
        task_id: str,
        stage: ActivityStage,
        summary: str,
        agent_node_id: Optional[str] = None,
        model_node_id: Optional[str] = None,
        source_node_id: Optional[str] = None,
        target_node_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> ActivityEvent:
        ev = ActivityEvent(
            event_id=f"act-{uuid.uuid4().hex[:12]}",
            task_id=task_id,
            stage=stage,
            summary=summary,
            agent_node_id=agent_node_id,
            model_node_id=model_node_id,
            source_node_id=source_node_id,
            target_node_id=target_node_id,
            metadata=metadata or {},
        )
        with self.db.get_cursor() as c:
            c.execute(
                """
                INSERT INTO galaxy_activity_events
                    (event_id, task_id, stage, summary, agent_node_id, model_node_id,
                     source_node_id, target_node_id, metadata_json, timestamp)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ev.event_id,
                    ev.task_id,
                    ev.stage.value,
                    ev.summary,
                    ev.agent_node_id,
                    ev.model_node_id,
                    ev.source_node_id,
                    ev.target_node_id,
                    json.dumps(ev.metadata),
                    ev.timestamp,
                ),
            )
        payload = ev.to_dict()
        with self._lock:
            listeners = list(self._listeners)
        for cb in listeners:
            try:
                cb(payload)
            except Exception as exc:
                logger.debug("Activity listener error: %s", exc)
        return ev

    def recent(self, limit: int = 50, task_id: Optional[str] = None) -> List[dict]:
        with self.db.get_cursor() as c:
            if task_id:
                c.execute(
                    "SELECT * FROM galaxy_activity_events WHERE task_id = ? ORDER BY timestamp DESC LIMIT ?",
                    (task_id, limit),
                )
            else:
                c.execute(
                    "SELECT * FROM galaxy_activity_events ORDER BY timestamp DESC LIMIT ?",
                    (limit,),
                )
            rows = c.fetchall()
        return [
            {
                "event_id": r["event_id"],
                "task_id": r["task_id"],
                "stage": r["stage"],
                "summary": r["summary"],
                "agent_node_id": r["agent_node_id"],
                "model_node_id": r["model_node_id"],
                "source_node_id": r["source_node_id"],
                "target_node_id": r["target_node_id"],
                "metadata": json.loads(r["metadata_json"] or "{}"),
                "timestamp": r["timestamp"],
            }
            for r in rows
        ]
