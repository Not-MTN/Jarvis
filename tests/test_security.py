"""Tier 0: local API token, CORS allow-list, destructive-endpoint guards."""


def test_health_is_public(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["ok"] is True


def test_status_requires_token(client):
    assert client.get("/api/status").status_code == 401
    assert client.get("/api/status", headers={"X-Jarvis-Token": "nope"}).status_code == 401


def test_status_accepts_header_and_query_token(client, auth, server):
    assert client.get("/api/status", headers=auth).status_code == 200
    assert client.get(f"/api/status?token={server.API_TOKEN}").status_code == 200


def test_api_docs_are_disabled(client):
    assert client.get("/openapi.json").status_code == 404
    assert client.get("/docs").status_code == 404


def test_cross_site_origin_gets_no_cors_permission(client, auth):
    r = client.get("/api/status", headers={**auth, "Origin": "https://evil.example"})
    assert r.headers.get("access-control-allow-origin") is None


def test_shutdown_requires_confirmation(client, auth):
    r = client.post("/api/shutdown", json={}, headers=auth)
    assert r.status_code == 400
    assert r.json()["error"] == "confirmation_required"


def test_websocket_rejects_missing_token(client):
    with pytest_raises_disconnect(client):
        with client.websocket_connect("/ws") as ws:
            ws.receive_json()


def test_websocket_accepts_token(client, server):
    with client.websocket_connect(f"/ws?token={server.API_TOKEN}") as ws:
        payload = ws.receive_json()
    assert "focus" in payload


def test_patch_target_allowlist(server, tmp_path, monkeypatch):
    # Exercise real platform paths and a portable root rather than treating a
    # Windows path as one literal filename on POSIX.
    root = tmp_path / "jarvis"
    monkeypatch.setattr(server, "PROJECT_ROOT", str(root))
    allow, _ = server.safe_patch_target(str(root / "core" / "server.py"))
    assert allow
    for blocked in (root / ".git" / "config", root / "storage" / "ai_config.json",
                    root / "node_modules" / "x.js", tmp_path / "outside" / "x.py"):
        ok, reason = server.safe_patch_target(str(blocked))
        assert not ok and reason


# --- tiny helper so the websocket assertion reads well -----------------------
import contextlib

from starlette.websockets import WebSocketDisconnect


@contextlib.contextmanager
def pytest_raises_disconnect(client):
    try:
        yield
    except WebSocketDisconnect:
        return
    raise AssertionError("WebSocket connection should have been rejected")
