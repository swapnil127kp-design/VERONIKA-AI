"""Tests for Android Companion structure/contract and Phase 14 API hardening."""
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

ANDROID_ROOT = Path(__file__).resolve().parent.parent / "android" / "VERONIKA-Companion"


def test_android_companion_structure_and_attribution():
    assert (ANDROID_ROOT / "THIRD-PARTY-NOTICES.md").exists()
    notices = (ANDROID_ROOT / "THIRD-PARTY-NOTICES.md").read_text(encoding="utf-8")
    assert "TAMCL v1.0" in notices and "Tech GPTx" in notices
    assert "MYRAA" in notices

    manifest = ANDROID_ROOT / "app" / "src" / "main" / "AndroidManifest.xml"
    assert manifest.exists()
    tree = ET.parse(manifest)
    root = tree.getroot()
    perms = {el.attrib.get("{http://schemas.android.com/apk/res/android}name") for el in root.findall("uses-permission")}
    assert "android.permission.INTERNET" in perms
    assert "android.permission.RECORD_AUDIO" in perms
    assert "android.permission.FOREGROUND_SERVICE_MICROPHONE" in perms

    java_dir = ANDROID_ROOT / "app" / "src" / "main" / "java" / "com" / "veronika" / "companion"
    for fname in (
        "MainActivity.java",
        "VeronikaKeystore.java",
        "OfflineOutboxDb.java",
        "VeronikaSyncClient.java",
        "LiveVoiceService.java",
    ):
        assert (java_dir / fname).exists(), f"Missing Android Java source: {fname}"

    sync_src = (java_dir / "VeronikaSyncClient.java").read_text(encoding="utf-8")
    for route in ("/api/auth/login", "/api/auth/refresh", "/api/chat", "/api/memory", "/api/tasks"):
        assert route in sync_src

    assert (ANDROID_ROOT / "app" / "src" / "main" / "assets" / "orb" / "three.min.js").exists()
    assert (ANDROID_ROOT / "app" / "src" / "main" / "assets" / "veronika" / "index.html").exists()
    assert (ANDROID_ROOT / "scripts" / "build-android.ps1").exists()


def test_phase14_logout_denylist_profile_and_galaxy_endpoints(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("JWT_SECRET_KEY", "test-secret-key-at-least-32-chars-long")
    from server.sync_api import app

    with TestClient(app) as client:
        assert client.post(
            "/api/auth/register",
            json={"username": "swapnil", "email": "swapnil@example.com", "password": "Password123!"},
        ).status_code == 200
        login_res = client.post(
            "/api/auth/login",
            json={"email": "swapnil@example.com", "password": "Password123!", "device_name": "PC"},
        )
        assert login_res.status_code == 200
        token = login_res.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        prof = client.get("/api/auth/profile", headers=headers)
        assert prof.status_code == 200
        assert prof.json()["username"] == "swapnil"

        gal = client.get("/api/galaxy/snapshot", headers=headers)
        assert gal.status_code == 200
        assert "nodes" in gal.json()

        # Logout revokes current access token JTI immediately
        out = client.post("/api/auth/logout", headers=headers)
        assert out.status_code == 200
        assert client.get("/api/auth/profile", headers=headers).status_code == 401
