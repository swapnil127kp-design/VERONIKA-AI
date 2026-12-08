"""Phase 11 sync tests — chat + shared memory across two devices."""
import pytest
from fastapi.testclient import TestClient

from server.sync_api import app


PASSWORD = "veronika-sync-password"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with TestClient(app) as test_client:
        yield test_client


def _account(client, email, username):
    response = client.post(
        "/api/auth/register",
        json={"username": username, "email": email, "password": PASSWORD},
    )
    assert response.status_code == 200, response.text


def _login(client, email, device_name):
    response = client.post(
        "/api/auth/login",
        json={
            "email": email,
            "password": PASSWORD,
            "device_name": device_name,
            "device_type": "desktop" if "PC" in device_name else "mobile",
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


def _headers(session):
    return {"Authorization": f"Bearer {session['access_token']}"}


def _send(client, session, content, client_id, conversation_id=None, role="user"):
    body = {
        "role": role,
        "content": content,
        "client_message_id": client_id,
    }
    if conversation_id is not None:
        body["conversation_id"] = conversation_id
    else:
        body["title"] = "Provider manager work"
    response = client.post("/api/chat", headers=_headers(session), json=body)
    assert response.status_code == 200, response.text
    return response.json()


class TestChatSync:
    def test_pc_and_phone_share_conversation(self, client):
        _account(client, "swapnil@example.com", "swapnil")
        pc = _login(client, "swapnil@example.com", "Swapnil-PC")
        phone = _login(client, "swapnil@example.com", "Pixel-Phone")

        first = _send(client, pc, "Aaj provider manager implement karenge.", "pc-1")
        assert first["duplicate"] is False

        history = client.get("/api/chat/history", headers=_headers(phone))
        assert history.status_code == 200
        items = history.json()
        assert len(items) == 1
        assert items[0]["conversation_id"] == first["conversation_id"]
        assert items[0]["messages"][0]["content"] == "Aaj provider manager implement karenge."

        _send(client, phone, "Phone se continue kar rahe hain.", "phone-1",
              conversation_id=first["conversation_id"], role="assistant")

        full = client.get(
            f"/api/chat/{first['conversation_id']}", headers=_headers(pc)
        )
        assert full.status_code == 200
        assert [m["client_message_id"] for m in full.json()["messages"]] == ["pc-1", "phone-1"]

    def test_retry_is_idempotent(self, client):
        _account(client, "swapnil@example.com", "swapnil")
        pc = _login(client, "swapnil@example.com", "Swapnil-PC")

        first = _send(client, pc, "Offline queued message", "retry-1")
        second = _send(client, pc, "Offline queued message", "retry-1")

        assert second["duplicate"] is True
        assert second["id"] == first["id"]

        history = client.get("/api/chat/history", headers=_headers(pc)).json()
        assert len(history[0]["messages"]) == 1

    def test_users_cannot_read_or_write_each_other(self, client):
        _account(client, "swapnil@example.com", "swapnil")
        _account(client, "other@example.com", "other")
        swapnil = _login(client, "swapnil@example.com", "Swapnil-PC")
        other = _login(client, "other@example.com", "Other-PC")

        msg = _send(client, swapnil, "Private owner message", "private-1")

        thread = client.get(f"/api/chat/{msg['conversation_id']}", headers=_headers(other))
        assert thread.status_code == 404
        assert client.get("/api/chat/history", headers=_headers(other)).json() == []

        hijack = client.post(
            "/api/chat",
            headers=_headers(other),
            json={
                "conversation_id": msg["conversation_id"],
                "role": "user",
                "content": "injected",
                "client_message_id": "hijack-1",
            },
        )
        assert hijack.status_code == 404

    def test_conversation_version_conflict(self, client):
        _account(client, "swapnil@example.com", "swapnil")
        pc = _login(client, "swapnil@example.com", "Swapnil-PC")
        phone = _login(client, "swapnil@example.com", "Pixel-Phone")

        msg = _send(client, pc, "Start", "v-1")
        conversation_id = msg["conversation_id"]

        renamed = client.put(
            f"/api/chat/{conversation_id}",
            headers=_headers(phone),
            json={"title": "Renamed on phone", "expected_version": 1},
        )
        assert renamed.status_code == 200, renamed.text
        assert renamed.json()["version"] == 2

        stale = client.put(
            f"/api/chat/{conversation_id}",
            headers=_headers(pc),
            json={"title": "Stale rename", "expected_version": 1},
        )
        assert stale.status_code == 409
        assert stale.json()["error"]["current_version"] == 2

        retried = client.put(
            f"/api/chat/{conversation_id}",
            headers=_headers(pc),
            json={"title": "Correct rename", "expected_version": 2},
        )
        assert retried.status_code == 200
        assert retried.json()["title"] == "Correct rename"

    def test_since_filter_returns_nothing_for_future(self, client):
        _account(client, "swapnil@example.com", "swapnil")
        pc = _login(client, "swapnil@example.com", "Swapnil-PC")
        _send(client, pc, "hello", "since-1")

        history = client.get(
            "/api/chat/history",
            headers=_headers(pc),
            params={"since": "2999-01-01T00:00:00+00:00"},
        )
        assert history.status_code == 200
        assert history.json() == []


class TestMemorySync:
    def test_memory_created_on_pc_is_visible_on_phone(self, client):
        _account(client, "swapnil@example.com", "swapnil")
        pc = _login(client, "swapnil@example.com", "Swapnil-PC")
        phone = _login(client, "swapnil@example.com", "Pixel-Phone")

        created = client.post(
            "/api/memory",
            headers=_headers(pc),
            json={
                "category": "project",
                "content": "VERONIKA provider manager is the active task.",
                "client_memory_id": "mem-1",
            },
        )
        assert created.status_code == 200, created.text
        assert created.json()["duplicate"] is False

        listed = client.get("/api/memory", headers=_headers(phone),
                            params={"category": "project"})
        assert listed.status_code == 200
        assert len(listed.json()) == 1
        assert listed.json()[0]["client_memory_id"] == "mem-1"

    def test_memory_retry_and_versioning(self, client):
        _account(client, "swapnil@example.com", "swapnil")
        pc = _login(client, "swapnil@example.com", "Swapnil-PC")

        payload = {
            "category": "preference",
            "content": "Default persona: FRIDAY",
            "client_memory_id": "mem-retry",
        }
        first = client.post("/api/memory", headers=_headers(pc), json=payload).json()
        second = client.post("/api/memory", headers=_headers(pc), json=payload).json()
        assert second["duplicate"] is True
        assert second["id"] == first["id"]

        updated = client.put(
            f"/api/memory/{first['id']}",
            headers=_headers(pc),
            json={"content": "Default persona: ULTRON", "expected_version": 1},
        )
        assert updated.status_code == 200
        assert updated.json()["version"] == 2

        stale = client.put(
            f"/api/memory/{first['id']}",
            headers=_headers(pc),
            json={"content": "Stale", "expected_version": 1},
        )
        assert stale.status_code == 409

    def test_memory_isolation_and_delete(self, client):
        _account(client, "swapnil@example.com", "swapnil")
        _account(client, "other@example.com", "other")
        owner = _login(client, "swapnil@example.com", "Swapnil-PC")
        other = _login(client, "other@example.com", "Other-PC")

        mem = client.post(
            "/api/memory",
            headers=_headers(owner),
            json={"category": "user", "content": "Owner name: Swapnil Kumar"},
        ).json()

        assert client.get("/api/memory", headers=_headers(other)).json() == []
        assert client.put(
            f"/api/memory/{mem['id']}", headers=_headers(other),
            json={"content": "hijack", "expected_version": 1},
        ).status_code == 404
        assert client.delete(
            f"/api/memory/{mem['id']}", headers=_headers(other)
        ).status_code == 404

        deleted = client.delete(f"/api/memory/{mem['id']}", headers=_headers(owner))
        assert deleted.status_code == 200
        assert client.get("/api/memory", headers=_headers(owner)).json() == []


class TestTaskSync:
    def _create(self, client, session, **overrides):
        body = {"title": "Implement provider fallback", "priority": 1}
        body.update(overrides)
        response = client.post("/api/tasks", headers=_headers(session), json=body)
        assert response.status_code == 200, response.text
        return response.json()

    def test_task_lifecycle_across_devices(self, client):
        _account(client, "swapnil@example.com", "swapnil")
        pc = _login(client, "swapnil@example.com", "Swapnil-PC")
        phone = _login(client, "swapnil@example.com", "Pixel-Phone")

        task = self._create(client, pc, client_task_id="task-1")
        assert task["status"] == "pending"
        assert task["version"] == 1

        listed = client.get("/api/tasks", headers=_headers(phone))
        assert listed.status_code == 200
        assert [t["id"] for t in listed.json()] == [task["id"]]

        done = client.put(
            f"/api/tasks/{task['id']}",
            headers=_headers(phone),
            json={"status": "completed", "expected_version": 1},
        )
        assert done.status_code == 200, done.text
        assert done.json()["status"] == "completed"
        assert done.json()["version"] == 2
        assert done.json()["completed_at"] is not None

        reopened = client.put(
            f"/api/tasks/{task['id']}",
            headers=_headers(pc),
            json={"status": "in_progress", "expected_version": 2},
        )
        assert reopened.status_code == 200
        assert reopened.json()["completed_at"] is None

    def test_task_retry_is_idempotent(self, client):
        _account(client, "swapnil@example.com", "swapnil")
        pc = _login(client, "swapnil@example.com", "Swapnil-PC")

        first = self._create(client, pc, client_task_id="retry-task")
        second = self._create(client, pc, client_task_id="retry-task", title="Different title")

        assert second["duplicate"] is True
        assert second["id"] == first["id"]
        assert len(client.get("/api/tasks", headers=_headers(pc)).json()) == 1

    def test_task_isolation_and_conflict(self, client):
        _account(client, "swapnil@example.com", "swapnil")
        _account(client, "other@example.com", "other")
        owner = _login(client, "swapnil@example.com", "Swapnil-PC")
        other = _login(client, "other@example.com", "Other-PC")

        task = self._create(client, owner, client_task_id="private-task")

        assert client.get("/api/tasks", headers=_headers(other)).json() == []
        assert client.put(
            f"/api/tasks/{task['id']}", headers=_headers(other),
            json={"status": "completed", "expected_version": 1},
        ).status_code == 404
        assert client.delete(
            f"/api/tasks/{task['id']}", headers=_headers(other)
        ).status_code == 404

        stale = client.put(
            f"/api/tasks/{task['id']}", headers=_headers(owner),
            json={"title": "Renamed", "expected_version": 5},
        )
        assert stale.status_code == 409
        assert stale.json()["error"]["current_version"] == 1

        deleted = client.delete(f"/api/tasks/{task['id']}", headers=_headers(owner))
        assert deleted.status_code == 200
        assert client.get("/api/tasks", headers=_headers(owner)).json() == []
