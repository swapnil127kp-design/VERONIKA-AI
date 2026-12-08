"""
VERONIKA AI — Cross-Device Sync Client (Phase 11)

Bridges the desktop MemoryManager/local SQLite store with the Phase 9/11
FastAPI Sync Server (`server/sync_api.py`).

Capabilities:
- Owner registration, login, JWT access/refresh lifecycle, device tracking.
- Local SQLite-backed offline outbox (`sync_outbox`) with idempotent client IDs
  (`client_message_id`, `client_memory_id`, `client_task_id`).
- Safe retry & flush with automatic 401 token refresh.
- Optimistic version conflict detection (HTTP 409) with configurable strategy
  (`server_wins` | `client_wins` | `record_conflict`) so edits are never
  silently discarded.
- Incremental pull of conversations, shared memories, and shared tasks into
  local storage without duplicates.
"""
from __future__ import annotations

import json
import logging
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Protocol, Tuple

from memory.database import Database, db as default_db

logger = logging.getLogger(__name__)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class HttpResponse:
    """Normalized HTTP response returned by SyncTransport."""
    status_code: int
    data: Any = None
    error: Optional[str] = None


class SyncTransport(Protocol):
    """Transport abstraction for sync REST calls (urllib or FastAPI TestClient)."""

    def request(
        self,
        method: str,
        path: str,
        json_body: Optional[dict] = None,
        headers: Optional[Dict[str, str]] = None,
        params: Optional[Dict[str, Any]] = None,
    ) -> HttpResponse:
        ...


class UrllibSyncTransport:
    """Zero-dependency HTTP transport using stdlib urllib."""

    def __init__(self, base_url: str = "http://127.0.0.1:8000", timeout: float = 10.0):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def request(
        self,
        method: str,
        path: str,
        json_body: Optional[dict] = None,
        headers: Optional[Dict[str, str]] = None,
        params: Optional[Dict[str, Any]] = None,
    ) -> HttpResponse:
        url = f"{self.base_url}{path}"
        if params:
            filtered = {k: v for k, v in params.items() if v is not None}
            if filtered:
                url = f"{url}?{urllib.parse.urlencode(filtered)}"

        req_headers = {"Accept": "application/json"}
        if headers:
            req_headers.update(headers)

        data_bytes: Optional[bytes] = None
        if json_body is not None:
            data_bytes = json.dumps(json_body).encode("utf-8")
            req_headers["Content-Type"] = "application/json"

        req = urllib.request.Request(url, data=data_bytes, headers=req_headers, method=method.upper())
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read().decode("utf-8")
                parsed = json.loads(raw) if raw else None
                return HttpResponse(status_code=resp.status, data=parsed)
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8", errors="replace")
            try:
                parsed = json.loads(raw) if raw else None
            except json.JSONDecodeError:
                parsed = {"detail": raw}
            return HttpResponse(status_code=exc.code, data=parsed, error=str(exc))
        except Exception as exc:  # network down / connection refused / timeout
            return HttpResponse(status_code=0, data=None, error=str(exc))


@dataclass
class SyncConflict:
    """Recorded optimistic-locking conflict (HTTP 409)."""
    outbox_id: int
    entity_type: str
    entity_id: Optional[int]
    client_payload: dict
    server_detail: dict
    detected_at: str = field(default_factory=_utc_now)


@dataclass
class SyncReport:
    """Summary of one sync cycle."""
    pushed: int = 0
    duplicates: int = 0
    conflicts: int = 0
    failed: int = 0
    pulled_conversations: int = 0
    pulled_memories: int = 0
    pulled_tasks: int = 0
    online: bool = False
    error: Optional[str] = None


class SyncManager:
    """PC client synchronization manager with persistent offline outbox."""

    def __init__(
        self,
        database: Optional[Database] = None,
        transport: Optional[SyncTransport] = None,
        base_url: str = "http://127.0.0.1:8000",
        conflict_strategy: str = "record_conflict",
    ):
        self.db = database or default_db
        self.transport: SyncTransport = transport or UrllibSyncTransport(base_url=base_url)
        self.conflict_strategy = conflict_strategy

        self.access_token: Optional[str] = None
        self.refresh_token: Optional[str] = None
        self.user_id: Optional[int] = None
        self.device_id: Optional[int] = None
        self.online: bool = False
        self.last_sync_at: Optional[str] = None

        self._init_sync_tables()
        self._load_sync_meta()

    # ------------------------------------------------------------------
    # Local schema & metadata
    # ------------------------------------------------------------------

    def _init_sync_tables(self) -> None:
        with self.db.get_cursor() as c:
            c.execute("""
                CREATE TABLE IF NOT EXISTS sync_outbox (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    op_type TEXT NOT NULL,
                    client_uid TEXT NOT NULL UNIQUE,
                    payload_json TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    attempts INTEGER NOT NULL DEFAULT 0,
                    last_error TEXT DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)
            c.execute("""
                CREATE TABLE IF NOT EXISTS sync_conflicts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    outbox_id INTEGER NOT NULL,
                    entity_type TEXT NOT NULL,
                    entity_id INTEGER,
                    client_payload_json TEXT NOT NULL,
                    server_detail_json TEXT NOT NULL,
                    resolved INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                )
            """)
            c.execute("""
                CREATE TABLE IF NOT EXISTS sync_state (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)
            c.execute("""
                CREATE TABLE IF NOT EXISTS synced_remote_cache (
                    entity_type TEXT NOT NULL,
                    remote_id INTEGER NOT NULL,
                    version INTEGER NOT NULL DEFAULT 1,
                    payload_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (entity_type, remote_id)
                )
            """)

    def _set_meta(self, key: str, value: str) -> None:
        now = _utc_now()
        with self.db.get_cursor() as c:
            c.execute(
                """
                INSERT INTO sync_state (key, value, updated_at) VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                """,
                (key, value, now),
            )

    def _get_meta(self, key: str) -> Optional[str]:
        with self.db.get_cursor() as c:
            c.execute("SELECT value FROM sync_state WHERE key = ?", (key,))
            row = c.fetchone()
            return row["value"] if row else None

    def _load_sync_meta(self) -> None:
        self.last_sync_at = self._get_meta("last_sync_at")
        uid = self._get_meta("user_id")
        did = self._get_meta("device_id")
        self.user_id = int(uid) if uid is not None else None
        self.device_id = int(did) if did is not None else None

    def _auth_headers(self) -> Dict[str, str]:
        if not self.access_token:
            return {}
        return {"Authorization": f"Bearer {self.access_token}"}

    def _authed_request(
        self,
        method: str,
        path: str,
        json_body: Optional[dict] = None,
        params: Optional[Dict[str, Any]] = None,
    ) -> HttpResponse:
        resp = self.transport.request(
            method, path, json_body=json_body, headers=self._auth_headers(), params=params
        )
        if resp.status_code == 401 and self.refresh_token:
            if self.refresh_access_token():
                resp = self.transport.request(
                    method, path, json_body=json_body, headers=self._auth_headers(), params=params
                )
        if resp.status_code == 0:
            self.online = False
        elif resp.status_code < 500:
            self.online = True
        return resp

    # ------------------------------------------------------------------
    # Authentication & device lifecycle
    # ------------------------------------------------------------------

    def register(self, username: str, email: str, password: str) -> HttpResponse:
        resp = self.transport.request(
            "POST",
            "/api/auth/register",
            json_body={"username": username, "email": email, "password": password},
        )
        if resp.status_code in (200, 201):
            self.online = True
        return resp

    def login(
        self,
        email: str,
        password: str,
        device_name: str = "VERONIKA-PC",
        device_type: str = "desktop",
    ) -> bool:
        resp = self.transport.request(
            "POST",
            "/api/auth/login",
            json_body={
                "email": email,
                "password": password,
                "device_name": device_name,
                "device_type": device_type,
            },
        )
        if resp.status_code == 200 and isinstance(resp.data, dict):
            self.access_token = resp.data.get("access_token")
            self.refresh_token = resp.data.get("refresh_token")
            self.user_id = resp.data.get("user_id")
            self.device_id = resp.data.get("device_id")
            if self.user_id is not None:
                self._set_meta("user_id", str(self.user_id))
            if self.device_id is not None:
                self._set_meta("device_id", str(self.device_id))
            self.online = True
            return True
        if resp.status_code == 0:
            self.online = False
        return False

    def refresh_access_token(self) -> bool:
        if not self.refresh_token:
            return False
        resp = self.transport.request(
            "POST",
            "/api/auth/refresh",
            json_body={"refresh_token": self.refresh_token},
        )
        if resp.status_code == 200 and isinstance(resp.data, dict) and resp.data.get("access_token"):
            self.access_token = resp.data["access_token"]
            self.online = True
            return True
        if resp.status_code in (401, 403):
            self.access_token = None
        return False

    def logout(self) -> None:
        self.access_token = None
        self.refresh_token = None
        self.online = False

    def list_devices(self) -> List[dict]:
        resp = self._authed_request("GET", "/api/devices")
        if resp.status_code == 200 and isinstance(resp.data, list):
            return resp.data
        return []

    def revoke_device(self, device_id: int) -> bool:
        resp = self._authed_request("POST", f"/api/devices/{device_id}/revoke")
        return resp.status_code == 200

    # ------------------------------------------------------------------
    # Offline outbox queueing
    # ------------------------------------------------------------------

    def enqueue_chat_message(
        self,
        role: str,
        content: str,
        conversation_id: Optional[int] = None,
        title: Optional[str] = None,
        client_message_id: Optional[str] = None,
    ) -> int:
        uid = client_message_id or f"msg-{uuid.uuid4().hex}"
        payload = {
            "role": role,
            "content": content,
            "client_message_id": uid,
        }
        if conversation_id is not None:
            payload["conversation_id"] = conversation_id
        if title is not None:
            payload["title"] = title
        return self._insert_outbox("chat_message", uid, payload)

    def enqueue_memory_create(
        self,
        category: str,
        content: str,
        source: Optional[str] = None,
        client_memory_id: Optional[str] = None,
    ) -> int:
        uid = client_memory_id or f"mem-{uuid.uuid4().hex}"
        payload = {
            "category": category,
            "content": content,
            "source": source,
            "client_memory_id": uid,
        }
        return self._insert_outbox("memory_create", uid, payload)

    def enqueue_memory_update(
        self,
        memory_id: int,
        expected_version: int,
        category: Optional[str] = None,
        content: Optional[str] = None,
    ) -> int:
        uid = f"mem-upd-{memory_id}-{expected_version}-{uuid.uuid4().hex[:8]}"
        payload = {
            "memory_id": memory_id,
            "expected_version": expected_version,
            "category": category,
            "content": content,
        }
        return self._insert_outbox("memory_update", uid, payload)

    def enqueue_task_create(
        self,
        title: str,
        description: Optional[str] = None,
        status: str = "pending",
        priority: int = 2,
        due_at: Optional[str] = None,
        client_task_id: Optional[str] = None,
    ) -> int:
        uid = client_task_id or f"task-{uuid.uuid4().hex}"
        payload = {
            "title": title,
            "description": description,
            "status": status,
            "priority": priority,
            "due_at": due_at,
            "client_task_id": uid,
        }
        return self._insert_outbox("task_create", uid, payload)

    def enqueue_task_update(
        self,
        task_id: int,
        expected_version: int,
        title: Optional[str] = None,
        description: Optional[str] = None,
        status: Optional[str] = None,
        priority: Optional[int] = None,
        due_at: Optional[str] = None,
    ) -> int:
        uid = f"task-upd-{task_id}-{expected_version}-{uuid.uuid4().hex[:8]}"
        payload = {
            "task_id": task_id,
            "expected_version": expected_version,
            "title": title,
            "description": description,
            "status": status,
            "priority": priority,
            "due_at": due_at,
        }
        return self._insert_outbox("task_update", uid, payload)

    def _insert_outbox(self, op_type: str, client_uid: str, payload: dict) -> int:
        now = _utc_now()
        with self.db.get_cursor() as c:
            c.execute(
                """
                INSERT INTO sync_outbox (op_type, client_uid, payload_json, status, attempts, last_error, created_at, updated_at)
                VALUES (?, ?, ?, 'pending', 0, '', ?, ?)
                ON CONFLICT(client_uid) DO UPDATE SET
                    payload_json = excluded.payload_json,
                    status = 'pending',
                    updated_at = excluded.updated_at
                """,
                (op_type, client_uid, json.dumps(payload), now, now),
            )
            c.execute("SELECT id FROM sync_outbox WHERE client_uid = ?", (client_uid,))
            return int(c.fetchone()["id"])

    def get_pending_outbox(self) -> List[dict]:
        with self.db.get_cursor() as c:
            c.execute(
                "SELECT * FROM sync_outbox WHERE status IN ('pending', 'retry') ORDER BY id ASC"
            )
            return [dict(row) for row in c.fetchall()]

    def get_conflicts(self, unresolved_only: bool = True) -> List[dict]:
        with self.db.get_cursor() as c:
            if unresolved_only:
                c.execute("SELECT * FROM sync_conflicts WHERE resolved = 0 ORDER BY id ASC")
            else:
                c.execute("SELECT * FROM sync_conflicts ORDER BY id ASC")
            return [dict(row) for row in c.fetchall()]

    # ------------------------------------------------------------------
    # Flush outbox & conflict resolution
    # ------------------------------------------------------------------

    def _dispatch_outbox_item(self, op_type: str, payload: dict) -> Tuple[str, Optional[int], HttpResponse]:
        if op_type == "chat_message":
            return "chat", None, self._authed_request("POST", "/api/chat", json_body=payload)
        if op_type == "memory_create":
            return "memory", None, self._authed_request("POST", "/api/memory", json_body=payload)
        if op_type == "memory_update":
            mid = payload["memory_id"]
            body = {k: v for k, v in payload.items() if k != "memory_id" and v is not None}
            return "memory", mid, self._authed_request("PUT", f"/api/memory/{mid}", json_body=body)
        if op_type == "task_create":
            return "task", None, self._authed_request("POST", "/api/tasks", json_body=payload)
        if op_type == "task_update":
            tid = payload["task_id"]
            body = {k: v for k, v in payload.items() if k != "task_id" and v is not None}
            return "task", tid, self._authed_request("PUT", f"/api/tasks/{tid}", json_body=body)
        raise ValueError(f"Unsupported outbox operation: {op_type}")

    def flush_outbox(self) -> SyncReport:
        report = SyncReport()
        if not self.access_token:
            report.error = "Not authenticated"
            return report

        items = self.get_pending_outbox()
        for item in items:
            outbox_id = item["id"]
            op_type = item["op_type"]
            payload = json.loads(item["payload_json"])

            entity_type, entity_id, resp = self._dispatch_outbox_item(op_type, payload)
            now = _utc_now()

            if resp.status_code == 0:
                # Offline: keep item pending without losing data
                with self.db.get_cursor() as c:
                    c.execute(
                        "UPDATE sync_outbox SET status = 'retry', attempts = attempts + 1, last_error = ?, updated_at = ? WHERE id = ?",
                        (resp.error or "Network unreachable", now, outbox_id),
                    )
                report.failed += 1
                report.online = False
                report.error = resp.error
                break

            report.online = True

            if 200 <= resp.status_code < 300:
                is_dup = isinstance(resp.data, dict) and bool(resp.data.get("duplicate"))
                if is_dup:
                    report.duplicates += 1
                else:
                    report.pushed += 1
                if isinstance(resp.data, dict) and "id" in resp.data:
                    self._cache_remote(entity_type, int(resp.data["id"]), resp.data)
                with self.db.get_cursor() as c:
                    c.execute(
                        "UPDATE sync_outbox SET status = 'synced', attempts = attempts + 1, updated_at = ? WHERE id = ?",
                        (now, outbox_id),
                    )
            elif resp.status_code == 409:
                handled = self._handle_conflict(outbox_id, op_type, entity_type, entity_id, payload, resp.data)
                if handled == "resolved_pushed":
                    report.pushed += 1
                elif handled == "resolved_server":
                    report.conflicts += 1
                else:
                    report.conflicts += 1
            else:
                detail = str((resp.data or {}).get("detail", resp.error or f"HTTP {resp.status_code}"))
                with self.db.get_cursor() as c:
                    c.execute(
                        "UPDATE sync_outbox SET status = 'failed', attempts = attempts + 1, last_error = ?, updated_at = ? WHERE id = ?",
                        (detail, now, outbox_id),
                    )
                report.failed += 1

        return report

    def _handle_conflict(
        self,
        outbox_id: int,
        op_type: str,
        entity_type: str,
        entity_id: Optional[int],
        payload: dict,
        server_data: Any,
    ) -> str:
        now = _utc_now()
        detail = server_data.get("error") if isinstance(server_data, dict) and "error" in server_data else server_data
        if not isinstance(detail, dict):
            detail = {"raw": str(detail)}

        if self.conflict_strategy == "client_wins" and "current_version" in detail:
            payload["expected_version"] = detail["current_version"]
            _, _, retry_resp = self._dispatch_outbox_item(op_type, payload)
            if 200 <= retry_resp.status_code < 300:
                if isinstance(retry_resp.data, dict) and "id" in retry_resp.data:
                    self._cache_remote(entity_type, int(retry_resp.data["id"]), retry_resp.data)
                with self.db.get_cursor() as c:
                    c.execute(
                        "UPDATE sync_outbox SET status = 'synced', payload_json = ?, updated_at = ? WHERE id = ?",
                        (json.dumps(payload), now, outbox_id),
                    )
                return "resolved_pushed"

        resolved_flag = 1 if self.conflict_strategy == "server_wins" else 0
        with self.db.get_cursor() as c:
            c.execute(
                """
                INSERT INTO sync_conflicts (outbox_id, entity_type, entity_id, client_payload_json, server_detail_json, resolved, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (outbox_id, entity_type, entity_id, json.dumps(payload), json.dumps(detail), resolved_flag, now),
            )
            c.execute(
                "UPDATE sync_outbox SET status = ?, attempts = attempts + 1, last_error = 'HTTP 409 conflict', updated_at = ? WHERE id = ?",
                ("resolved_server" if resolved_flag else "conflict", now, outbox_id),
            )
        return "resolved_server" if resolved_flag else "recorded"

    def _cache_remote(self, entity_type: str, remote_id: int, data: dict) -> None:
        now = _utc_now()
        version = int(data.get("version", 1) or 1)
        with self.db.get_cursor() as c:
            c.execute(
                """
                INSERT INTO synced_remote_cache (entity_type, remote_id, version, payload_json, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(entity_type, remote_id) DO UPDATE
                SET version = excluded.version, payload_json = excluded.payload_json, updated_at = excluded.updated_at
                """,
                (entity_type, remote_id, version, json.dumps(data), now),
            )

    def get_cached_entities(self, entity_type: str) -> List[dict]:
        with self.db.get_cursor() as c:
            c.execute(
                "SELECT payload_json FROM synced_remote_cache WHERE entity_type = ? ORDER BY remote_id ASC",
                (entity_type,),
            )
            return [json.loads(r["payload_json"]) for r in c.fetchall()]

    # ------------------------------------------------------------------
    # Pull from remote & full sync cycle
    # ------------------------------------------------------------------

    def pull_all(self, since: Optional[str] = None) -> SyncReport:
        report = SyncReport()
        if not self.access_token:
            report.error = "Not authenticated"
            return report

        params = {"since": since} if since else None

        chat_resp = self._authed_request("GET", "/api/chat/history", params=params)
        if chat_resp.status_code == 0:
            report.online = False
            report.error = chat_resp.error
            return report

        report.online = True
        if chat_resp.status_code == 200 and isinstance(chat_resp.data, list):
            for conv in chat_resp.data:
                self._cache_remote("conversation", int(conv["conversation_id"]), conv)
                report.pulled_conversations += 1

        mem_resp = self._authed_request("GET", "/api/memory", params=params)
        if mem_resp.status_code == 200 and isinstance(mem_resp.data, list):
            for mem in mem_resp.data:
                self._cache_remote("memory", int(mem["id"]), mem)
                report.pulled_memories += 1

        task_resp = self._authed_request("GET", "/api/tasks", params=params)
        if task_resp.status_code == 200 and isinstance(task_resp.data, list):
            for task in task_resp.data:
                self._cache_remote("task", int(task["id"]), task)
                report.pulled_tasks += 1

        self.last_sync_at = _utc_now()
        self._set_meta("last_sync_at", self.last_sync_at)
        return report

    def sync_now(self, since: Optional[str] = None) -> SyncReport:
        """Push pending outbox items then pull latest remote state."""
        push_report = self.flush_outbox()
        if not push_report.online and self.get_pending_outbox():
            return push_report
        pull_report = self.pull_all(since=since)
        return SyncReport(
            pushed=push_report.pushed,
            duplicates=push_report.duplicates,
            conflicts=push_report.conflicts,
            failed=push_report.failed,
            pulled_conversations=pull_report.pulled_conversations,
            pulled_memories=pull_report.pulled_memories,
            pulled_tasks=pull_report.pulled_tasks,
            online=pull_report.online,
            error=push_report.error or pull_report.error,
        )

    def get_status(self) -> dict:
        return {
            "authenticated": bool(self.access_token),
            "online": self.online,
            "user_id": self.user_id,
            "device_id": self.device_id,
            "pending_outbox": len(self.get_pending_outbox()),
            "unresolved_conflicts": len(self.get_conflicts(unresolved_only=True)),
            "last_sync_at": self.last_sync_at,
        }
