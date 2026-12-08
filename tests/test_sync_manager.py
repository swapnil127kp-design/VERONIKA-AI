"""
Tests for Phase 11 PC Client Sync (memory/sync_manager.py) against the real
FastAPI sync server (`server/sync_api.py`).
"""
import importlib
import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from memory.database import Database
from memory.sync_manager import HttpResponse, SyncManager


class FastAPISyncTransport:
    """Routes SyncManager calls straight to FastAPI TestClient (can toggle offline)."""

    def __init__(self, client: TestClient):
        self.client = client
        self.offline = False

    def request(self, method, path, json_body=None, headers=None, params=None):
        if self.offline:
            return HttpResponse(status_code=0, data=None, error="Simulated offline")
        resp = self.client.request(
            method=method,
            url=path,
            json=json_body,
            headers=headers or {},
            params=params or {},
        )
        try:
            data = resp.json()
        except Exception:
            data = resp.text
        return HttpResponse(status_code=resp.status_code, data=data)


@pytest.fixture
def sync_env(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("JWT_SECRET_KEY", "test-secret-key-at-least-32-chars-long")
    from server.sync_api import app

    with TestClient(app) as client:
        pc_db = Database(db_path=tmp_path / "pc_local.db")
        phone_db = Database(db_path=tmp_path / "phone_local.db")
        pc_transport = FastAPISyncTransport(client)
        phone_transport = FastAPISyncTransport(client)

        pc_sync = SyncManager(database=pc_db, transport=pc_transport, conflict_strategy="record_conflict")
        phone_sync = SyncManager(database=phone_db, transport=phone_transport, conflict_strategy="record_conflict")

        reg = pc_sync.register("swapnil", "swapnil@example.com", "StrongPass123!")
        assert reg.status_code in (200, 201)
        assert pc_sync.login("swapnil@example.com", "StrongPass123!", device_name="Swapnil-PC", device_type="desktop")
        assert phone_sync.login("swapnil@example.com", "StrongPass123!", device_name="Swapnil-Android", device_type="android")

        yield pc_sync, phone_sync, pc_transport, phone_transport


def test_offline_queue_flush_and_cross_device_pull(sync_env):
    pc_sync, phone_sync, pc_transport, _ = sync_env

    # Go offline on PC and enqueue chat, memory, and task
    pc_transport.offline = True
    pc_sync.enqueue_chat_message("user", "Aaj provider manager implement karenge.", title="Dev Session", client_message_id="msg-100")
    pc_sync.enqueue_memory_create("project", "Working on VERONIKA provider manager", source="pc", client_memory_id="mem-100")
    pc_sync.enqueue_task_create("Test provider manager", status="pending", priority=1, client_task_id="task-100")

    offline_report = pc_sync.flush_outbox()
    assert not offline_report.online
    assert offline_report.failed == 1
    assert len(pc_sync.get_pending_outbox()) == 3

    # Come back online and sync
    pc_transport.offline = False
    pc_report = pc_sync.sync_now()
    assert pc_report.online
    assert pc_report.pushed == 3
    assert len(pc_sync.get_pending_outbox()) == 0

    # Phone pulls the exact same chat, memory, and task
    phone_report = phone_sync.pull_all()
    assert phone_report.online
    assert phone_report.pulled_conversations == 1
    assert phone_report.pulled_memories == 1
    assert phone_report.pulled_tasks == 1

    memories = phone_sync.get_cached_entities("memory")
    assert any("provider manager" in m["content"] for m in memories)
    tasks = phone_sync.get_cached_entities("task")
    assert any(t["title"] == "Test provider manager" for t in tasks)


def test_idempotent_retry_deduplicates(sync_env):
    pc_sync, _, _, _ = sync_env

    pc_sync.enqueue_memory_create("fact", "Swapnil prefers Hindi/Hinglish/English", client_memory_id="same-uid-1")
    r1 = pc_sync.flush_outbox()
    assert r1.pushed == 1

    # Re-enqueue with same client_memory_id (simulating retry after dropped ACK)
    pc_sync.enqueue_memory_create("fact", "Swapnil prefers Hindi/Hinglish/English", client_memory_id="same-uid-1")
    r2 = pc_sync.flush_outbox()
    assert r2.duplicates == 1
    assert r2.pushed == 0


def test_conflict_409_recorded_and_client_wins_option(sync_env):
    pc_sync, phone_sync, _, _ = sync_env

    pc_sync.enqueue_task_create("Sync task", status="pending", client_task_id="task-conflict-1")
    pc_sync.flush_outbox()
    remote_task = pc_sync.get_cached_entities("task")[0]
    task_id = remote_task["id"]

    # Phone updates v1 -> v2
    phone_sync.enqueue_task_update(task_id=task_id, expected_version=1, status="in_progress")
    assert phone_sync.flush_outbox().pushed == 1

    # PC tries stale v1 update -> recorded as conflict (never silently dropped)
    pc_sync.enqueue_task_update(task_id=task_id, expected_version=1, status="completed")
    conflict_report = pc_sync.flush_outbox()
    assert conflict_report.conflicts == 1
    conflicts = pc_sync.get_conflicts(unresolved_only=True)
    assert len(conflicts) == 1
    assert conflicts[0]["entity_type"] == "task"

    # With client_wins strategy, retry bumps expected_version to server's current_version and succeeds
    pc_sync.conflict_strategy = "client_wins"
    pc_sync.enqueue_task_update(task_id=task_id, expected_version=1, status="completed")
    win_report = pc_sync.flush_outbox()
    assert win_report.pushed == 1
    updated = [t for t in pc_sync.get_cached_entities("task") if t["id"] == task_id][0]
    assert updated["status"] == "completed"
    assert updated["version"] == 3


def test_token_refresh_on_expired_access_and_device_revocation(sync_env):
    pc_sync, phone_sync, _, _ = sync_env

    # Force invalid/expired access token; refresh token should recover automatically
    pc_sync.access_token = "expired.token.value"
    report = pc_sync.pull_all()
    assert report.online
    assert pc_sync.access_token != "expired.token.value"

    # Revoke phone device from PC
    devices = pc_sync.list_devices()
    assert len(devices) >= 2
    assert pc_sync.revoke_device(phone_sync.device_id)

    # Revoked phone can no longer pull or refresh
    phone_sync.access_token = "expired.token.value"
    revoked_report = phone_sync.pull_all()
    assert revoked_report.pulled_tasks == 0
    assert phone_sync.refresh_access_token() is False
