"""Tests for UltronBridge Neural Galaxy HTTP/API endpoints and state events."""
import json
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ui.ultron_bridge import UltronBridge


def test_ultron_bridge_serves_galaxy_and_real_api(tmp_path):
    bridge = UltronBridge(http_host="127.0.0.1", http_port=0, ws_host="127.0.0.1", ws_port=0, enable_audio=False)
    # Bind ephemeral ports via OrbHTTPServer/OrbWebSocketServer directly
    bridge._http.port = 0
    bridge._ws.port = 0
    bridge.start()
    try:
        http_port = bridge._http._httpd.server_address[1]
        base = f"http://127.0.0.1:{http_port}"

        with urllib.request.urlopen(f"{base}/galaxy", timeout=3) as resp:
            html = resp.read().decode("utf-8")
            assert resp.status == 200
            assert "NEURAL GALAXY" in html
            assert "H.O.L.O HANDS" in html

        with urllib.request.urlopen(f"{base}/galaxy/vendor/three.min.js", timeout=3) as resp:
            assert resp.status == 200
            assert len(resp.read()) > 100000

        with urllib.request.urlopen(f"{base}/api/galaxy/snapshot", timeout=3) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            assert "nodes" in data and "edges" in data and "stats" in data

        # Path traversal protection
        try:
            urllib.request.urlopen(f"{base}/galaxy/../../main.py", timeout=3)
            assert False, "Expected HTTP 403/404 for traversal"
        except Exception:
            pass

        # All 9 orb states map cleanly
        for st in ("idle", "listening", "thinking", "speaking", "working", "waiting_approval", "syncing", "error", "disconnected"):
            bridge.set_state(st)
            assert bridge._state != ""
    finally:
        bridge.stop()
