"""
Phase 9 API tests — FastAPI sync server.

Covers:
- Registration / login / profile / device listing
- Refresh-token rotation
- Device revocation invalidating existing access and refresh tokens
- Cross-user WebSocket isolation (a device never receives another owner's sync)
"""
import asyncio

import pytest
from fastapi.testclient import TestClient

from server.sync_api import ConnectionManager, app


PASSWORD = "veronika-test-password"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    """Fresh server + database per test, isolated in tmp_path."""
    monkeypatch.chdir(tmp_path)
    with TestClient(app) as test_client:
        yield test_client


def _register(client, email="swapnil@example.com", username="swapnil"):
    response = client.post(
        "/api/auth/register",
        json={"username": username, "email": email, "password": PASSWORD},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _login(client, email="swapnil@example.com", device_name="Swapnil-PC"):
    response = client.post(
        "/api/auth/login",
        json={
            "email": email,
            "password": PASSWORD,
            "device_name": device_name,
            "device_type": "desktop",
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


class TestAuthApi:
    def test_health_endpoint(self, client):
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json()["status"] == "ok"

    def test_register_login_and_profile(self, client):
        user = _register(client)
        assert user["email"] == "swapnil@example.com"
        assert "password_hash" not in user
        assert "password_salt" not in user

        session = _login(client)
        assert session["access_token"]
        assert session["refresh_token"]
        assert session["device_id"]

        headers = {"Authorization": f"Bearer {session['access_token']}"}
        me = client.get("/api/users/me", headers=headers)
        assert me.status_code == 200
        assert me.json()["username"] == "swapnil"

        devices = client.get("/api/devices", headers=headers)
        assert devices.status_code == 200
        assert len(devices.json()) == 1
        assert devices.json()[0]["device_name"] == "Swapnil-PC"

    def test_duplicate_registration_rejected(self, client):
        _register(client)
        duplicate = client.post(
            "/api/auth/register",
            json={"username": "other", "email": "swapnil@example.com", "password": PASSWORD},
        )
        assert duplicate.status_code == 400

    def test_invalid_and_missing_tokens_rejected(self, client):
        assert client.get("/api/users/me").status_code == 401
        bad = client.get(
            "/api/users/me", headers={"Authorization": "Bearer not-a-token"}
        )
        assert bad.status_code == 401

    def test_refresh_returns_new_tokens(self, client):
        _register(client)
        session = _login(client)
        refreshed = client.post(
            "/api/auth/refresh", json={"refresh_token": session["refresh_token"]}
        )
        assert refreshed.status_code == 200, refreshed.text
        assert refreshed.json()["access_token"]

    def test_revoked_device_loses_access_and_refresh(self, client):
        _register(client)
        session = _login(client)
        headers = {"Authorization": f"Bearer {session['access_token']}"}

        revoked = client.post(
            f"/api/devices/{session['device_id']}/revoke", headers=headers
        )
        assert revoked.status_code == 200

        # Existing access token no longer works.
        assert client.get("/api/users/me", headers=headers).status_code == 401
        # Refresh token cannot mint a new access token either.
        refreshed = client.post(
            "/api/auth/refresh", json={"refresh_token": session["refresh_token"]}
        )
        assert refreshed.status_code == 401


class _FakeWebSocket:
    def __init__(self):
        self.sent = []

    async def accept(self):
        return None

    async def send_json(self, message):
        self.sent.append(message)


class TestConnectionManagerIsolation:
    """The sync broadcaster must never leak messages across accounts."""

    def test_broadcast_stays_inside_owner_account(self):
        async def scenario():
            manager = ConnectionManager()
            user1_pc = _FakeWebSocket()
            user1_phone = _FakeWebSocket()
            user2_pc = _FakeWebSocket()

            await manager.connect(1, 10, user1_pc)
            await manager.connect(1, 11, user1_phone)
            await manager.connect(2, 20, user2_pc)

            assert manager.active_device_count() == 3

            await manager.broadcast_to_user(
                1, {"type": "sync", "n": 1}, exclude_device=10
            )
            assert user1_pc.sent == []
            assert user1_phone.sent == [{"type": "sync", "n": 1}]
            assert user2_pc.sent == []

            await manager.send_to_device(1, 11, {"type": "sync", "n": 2})
            assert user1_phone.sent[-1] == {"type": "sync", "n": 2}

            # Device 20 belongs to user 2; user 1 must not be able to target it.
            await manager.send_to_device(1, 20, {"type": "sync", "n": 3})
            assert user2_pc.sent == []

            await manager.disconnect(1, 11, user1_phone)
            assert manager.active_device_count() == 2

        asyncio.run(scenario())


class TestJwtSecret:
    def test_unset_secret_is_random_not_public_default(self, tmp_path, monkeypatch):
        from server import sync_api

        monkeypatch.delenv("JWT_SECRET_KEY", raising=False)
        monkeypatch.chdir(tmp_path)
        with TestClient(app):
            secret = sync_api.token_manager.secret_key

        assert secret != "dev-secret-key-change-in-production"
        assert len(secret) >= 32

    def test_configured_secret_is_used(self, tmp_path, monkeypatch):
        from server import sync_api

        monkeypatch.setenv("JWT_SECRET_KEY", "a" * 40)
        monkeypatch.chdir(tmp_path)
        with TestClient(app):
            assert sync_api.token_manager.secret_key == "a" * 40
