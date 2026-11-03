"""Regression tests for the voice/wake and Spotify contracts that broke the HUD.

These tests exercise the canonical payload shapes, the new diagnostic endpoints
and the daemon's portable status writer without requiring a real microphone,
Windows SMTC, Spotify, or network access.
"""

import importlib.util
import json
import os
import sys
import time
from types import SimpleNamespace

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DAEMON = os.path.join(ROOT, "services", "spotify", "spotify_daemon.py")


def _canonical_fixture(now_ms=None):
    return {
        "title": "Sunflower",
        "track": "Sunflower",
        "artist": "Post Malone",
        "playing": True,
        "active": True,
        "cover_url": "data:image/jpeg;base64,AAA",
        "position_sec": 12.4,
        "duration_sec": 158,
        "lyrics": [{"time": 0, "text": "First line"}, {"time": 8, "text": "Second line"}],
        "current_lyric": "Second line",
        "connected": True,
        "updatedAtMs": now_ms if now_ms is not None else int(time.time() * 1000),
    }


# ------------------------------------------------------------- saved defaults
def test_voice_defaults_enable_the_wake_word(server):
    assert server.DEFAULT_AI_CONFIG["wake_enabled"] is True
    assert server.DEFAULT_AI_CONFIG["wake_phrase"] == "jarvis"
    assert server.DEFAULT_AI_CONFIG["voice_setup_version"] == 2
    assert "voice_setup_version" in server.OPTION_KEYS
    assert "force_execute" in open(os.path.join(ROOT, "core", "server.py"), encoding="utf-8").read()


def test_options_report_voice_setup_state(client, auth, server, monkeypatch):
    monkeypatch.setattr(server, "load_ai_config", lambda: {
        **server.DEFAULT_AI_CONFIG, "wake_enabled": True, "voice_setup_version": 2
    })
    data = client.get("/api/options", headers=auth).json()
    assert data["ok"] is True
    assert data["options"]["wake_enabled"] is True
    assert data["options"]["voice_setup_version"] == 2
    assert data["options"]["wake_phrase"] == "jarvis"


def test_options_patch_can_enable_wake_word(client, auth, server, monkeypatch):
    saved = {}
    monkeypatch.setattr(server, "load_ai_config", lambda: dict(server.DEFAULT_AI_CONFIG))

    def fake_save(patch):
        saved.update(patch)
        return {**server.DEFAULT_AI_CONFIG, **patch}

    class DummyListener:
        def start(self): return {"ok": True}
        def stop(self): return {"ok": True}

    monkeypatch.setattr(server, "save_ai_config", fake_save)
    monkeypatch.setattr(server, "_wake_listener", lambda: DummyListener())
    response = client.post(
        "/api/options",
        json={"wake_enabled": True, "voice_setup_version": 2},
        headers=auth,
    ).json()
    assert response["ok"] is True
    assert saved.get("wake_enabled") is True
    assert saved.get("voice_setup_version") == 2


# ------------------------------------------------------------- voice diagnostics
def test_voice_diagnose_reports_exact_blockers(client, auth):
    data = client.get("/api/voice/diagnose", headers=auth).json()
    for key in ("ok", "wakeEnabled", "wakePhrase", "sttReady", "ttsReady",
                "sttEngines", "ttsEngines", "micDevices", "wake", "problems", "fixes"):
        assert key in data
    assert isinstance(data["problems"], list)
    assert isinstance(data["fixes"], list)
    assert "canHear" in data["wake"]
    assert "dependenciesReady" in data["wake"]


def test_wake_status_reports_capability_not_just_a_green_tick(client, auth):
    data = client.get("/api/wake", headers=auth).json()
    assert data["ok"] is True
    assert "enabled" in data
    assert "dependenciesReady" in data
    assert "sttReady" in data
    assert "canHear" in data


# ------------------------------------------------------------- Spotify contract
def test_core_normalizes_legacy_spotify_file(server, monkeypatch, tmp_path):
    status_file = tmp_path / "spotify_status.json"
    status_file.write_text(json.dumps(_canonical_fixture()), encoding="utf-8")
    monkeypatch.setattr(server, "SPOTIFY_STATUS", str(status_file))
    sp = server.read_spotify_status(force=True)
    assert sp["state"] == "playing"
    assert sp["connected"] is True and sp["daemonFresh"] is True
    assert sp["title"] == sp["track"] == "Sunflower"
    assert sp["is_playing"] is sp["playing"] is True
    assert sp["current_lyric"] == sp["currentLyric"] == "Second line"
    assert sp["hasLyrics"] is True and len(sp["lyrics"]) == 2
    assert sp["cover_url"].startswith("data:image")
    assert sp["currentLyricIndex"] == 1


def test_core_clears_stale_cover_and_marks_daemon_offline(server, monkeypatch, tmp_path):
    stale = _canonical_fixture(int(time.time() * 1000) - 30_000)
    status_file = tmp_path / "spotify_status.json"
    status_file.write_text(json.dumps(stale), encoding="utf-8")
    monkeypatch.setattr(server, "SPOTIFY_STATUS", str(status_file))
    sp = server.read_spotify_status(force=True)
    assert sp["state"] == "offline"
    assert sp["daemonFresh"] is False and sp["stale"] is True
    assert sp["cover_url"] == ""
    assert sp["reason"] == "waiting_for_spotify" or sp["reason"] == "daemon_not_running"


def test_status_exposes_top_level_spotify(client, auth, server, monkeypatch):
    payload = _canonical_fixture()
    monkeypatch.setattr(server, "read_spotify_status", lambda *a, **k: payload)
    data = client.get("/api/status", headers=auth).json()
    assert data["ok"] is True
    assert data["spotify"]["title"] == "Sunflower"
    assert data["spotify"]["playing"] is True


def test_media_status_endpoint(client, auth, server, monkeypatch):
    payload = {**_canonical_fixture(), "state": "playing", "connected": True}
    monkeypatch.setattr(server, "read_spotify_status", lambda *a, **k: payload)
    data = client.get("/api/media/status", headers=auth).json()
    assert data["ok"] is True
    assert data["connected"] is True
    assert data["state"] == "playing"
    assert data["spotify"]["title"] == "Sunflower"


def test_island_resize_endpoint(client, auth):
    data = client.post("/api/island/resize", json={"expanded": True, "height": 72}, headers=auth).json()
    assert data["ok"] is True
    assert data["expanded"] is True
    assert data["height"] == 72


def test_diagnostics_paths_honour_jarvis_home(tmp_path, monkeypatch):
    monkeypatch.setenv("JARVIS_HOME", str(tmp_path))
    name = "jarvis_diagnostics_contract_test"
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, "core", "diagnostics.py"))
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, name, module)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    assert module.ROOT_DIR == str(tmp_path)
    assert module.STORAGE_DIR == str(tmp_path / "storage")
    assert module.CREATIONS_DIR == str(tmp_path / "creations")


def test_daemon_writes_one_canonical_status(tmp_path, monkeypatch):
    mock_file = tmp_path / "mock.json"
    mock_file.write_text(json.dumps({
        "title": "Sunflower",
        "artist": "Post Malone",
        "is_playing": True,
        "position": 12.4,
        "duration": 158,
        "cover_url": "data:image/jpeg;base64,AAA",
        "lyrics": [{"t": 0, "text": "First line"}, {"t": 8, "text": "Second line"}],
    }), encoding="utf-8")
    monkeypatch.setenv("JARVIS_HOME", str(tmp_path))
    monkeypatch.setenv("JARVIS_SPOTIFY_MOCK", str(mock_file))
    module_name = "jarvis_spotify_daemon_contract_test"
    spec = importlib.util.spec_from_file_location(module_name, DAEMON)
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, module_name, module)
    assert spec.loader is not None
    spec.loader.exec_module(module)

    class NoNetworkThread:
        def __init__(self, *args, **kwargs): pass
        def start(self): pass

    # mock_status() would otherwise spawn a metadata lookup thread.
    monkeypatch.setattr(module, "threading", SimpleNamespace(Thread=NoNetworkThread))
    status = module.mock_status()
    assert status is not None
    assert status["state"] == "playing"
    assert status["title"] == status["track"] == "Sunflower"
    assert status["playing"] is status["is_playing"] is True
    assert status["connected"] is status["link_connected"] is True
    assert status["current_lyric"] == status["currentLyric"] == "Second line"
    assert status["hasLyrics"] is True
    assert status["cover_url"] == status["coverUrl"] == "data:image/jpeg;base64,AAA"
    assert status["platform"] and "smtc" in status
    assert module.STORAGE_DIR == str(tmp_path / "storage")

    module.safe_write_status(status)
    written = json.loads((tmp_path / "storage" / "spotify_status.json").read_text(encoding="utf-8"))
    assert written["title"] == "Sunflower"
    assert written["current_lyric"] == "Second line"

    first = module.acquire_daemon_lock(0)
    assert first is not None
    port = first.getsockname()[1]
    try:
        assert module.acquire_daemon_lock(port) is None
    finally:
        first.close()
    replacement = module.acquire_daemon_lock(port)
    assert replacement is not None
    replacement.close()
