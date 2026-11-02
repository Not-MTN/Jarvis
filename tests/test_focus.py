"""Tier 2: focus shield depth - levels, categories, pause budget, stats."""


def test_start_applies_level_and_categories(client, auth, clean_focus):
    r = client.post("/api/focus", json={
        "action": "start", "minutes": 20, "label": "Exam Lock", "goal": "linear algebra",
        "shieldLevel": "deep", "blockTabs": False, "allowedProcs": ["slack.exe"],
    }, headers=auth)
    assert r.status_code == 200
    focus = r.json()["focus"]
    assert focus["active"] is True
    assert focus["shieldLevel"] == "deep"
    assert focus["blockApps"] is True and focus["blockTabs"] is False
    assert focus["allowedProcs"] == ["slack.exe"]
    assert focus["blockedCount"] == 0 and focus["blockedLog"] == []


def test_invalid_level_falls_back_to_standard(client, auth, clean_focus):
    r = client.post("/api/focus", json={"action": "start", "minutes": 5, "shieldLevel": "turbo"}, headers=auth)
    assert r.json()["focus"]["shieldLevel"] == "standard"


def test_configure_updates_shield(client, auth, clean_focus):
    client.post("/api/focus", json={"action": "start", "minutes": 5}, headers=auth)
    r = client.post("/api/focus", json={
        "action": "configure", "shieldLevel": "light", "blockNotifications": False,
        "allowedProcs": ["Zoom.exe", " slack.exe "], "pauseBudgetMin": 3,
    }, headers=auth)
    focus = r.json()["focus"]
    assert focus["shieldLevel"] == "light"
    assert focus["blockNotifications"] is False
    assert focus["allowedProcs"] == ["zoom.exe", "slack.exe"]
    assert focus["pauseBudgetSec"] == 180


def test_pause_tracks_budget(client, auth, clean_focus):
    client.post("/api/focus", json={"action": "start", "minutes": 5}, headers=auth)
    r = client.post("/api/focus", json={"action": "pause"}, headers=auth)
    assert r.json()["focus"]["paused"] is True
    assert "pause budget" in r.json()["reply"].lower()
    r = client.post("/api/focus", json={"action": "pause"}, headers=auth)
    assert r.json()["focus"]["paused"] is False
    assert r.json()["focus"]["pausedTotalSec"] >= 0


def test_add_time_and_stop(client, auth, clean_focus):
    client.post("/api/focus", json={"action": "start", "minutes": 10}, headers=auth)
    before = client.get("/api/focus", headers=auth).json()["focus"]["totalSec"]
    client.post("/api/focus", json={"action": "add_time", "extraMinutes": 5}, headers=auth)
    after = client.get("/api/focus", headers=auth).json()["focus"]["totalSec"]
    assert after == before + 300
    r = client.post("/api/focus", json={"action": "stop"}, headers=auth)
    assert r.json()["focus"]["active"] is False


def test_shield_view_exposes_config(client, auth, clean_focus):
    client.post("/api/focus", json={"action": "start", "minutes": 5, "shieldLevel": "deep"}, headers=auth)
    shield = client.get("/api/focus", headers=auth).json()["shield"]
    assert shield["level"] == "deep"
    assert shield["tickMs"] == 400
    assert shield["pauseBudgetSec"] >= 0


def test_block_events_and_stats(client, auth, server, clean_focus):
    client.post("/api/focus", json={"action": "start", "minutes": 5}, headers=auth)
    server.push_focus_block_event("App: steam.exe")
    server.push_focus_block_event("YOUTUBE (Chrome)")
    assert server.FOCUS_STATE["blockedCount"] == 2
    assert server.FOCUS_STATE["blockedLog"][0]["item"] == "YOUTUBE (Chrome)"
    assert "at" in server.FOCUS_STATE["blockedLog"][0]
    stats = client.get("/api/focus/stats", headers=auth).json()
    assert stats["ok"] is True
    assert "week" in stats and len(stats["week"]) == 7
    assert stats["today"]["blocked"] >= 2


def test_block_events_survive_a_reload(client, auth, server, clean_focus):
    """Blocked counts are persisted per day, not just kept in memory."""
    import time
    today = time.strftime("%Y-%m-%d")
    before = int((server.load_focus_stats().get(today) or {}).get("blocked", 0))
    server.push_focus_block_event("App: discord.exe")
    after = int((server.load_focus_stats().get(today) or {}).get("blocked", 0))
    assert after == before + 1
    # A fresh read from disk (what the endpoint does) sees the same number.
    assert client.get("/api/focus/stats", headers=auth).json()["today"]["blocked"] >= after


def test_focus_flag_and_crash_recovery(client, auth, server, clean_focus):
    client.post("/api/focus", json={"action": "start", "minutes": 5, "label": "Crash Test"}, headers=auth)
    flag = server.read_json(server.FOCUS_FLAG_FILE, {})
    assert flag["active"] is True
    server.restore_focus_after_crash()
    assert server.FOCUS_STATE["active"] is False
    assert "Recovered" in server.FOCUS_STATE["shieldStatus"]
    assert not server.os.path.exists(server.FOCUS_FLAG_FILE)


def test_voice_focus_commands(server, clean_focus):
    assert "deactivated" in server._focus_voice_control("stop focus mode").lower()
    server._focus_voice_control("start focus for 15 minutes to finish the report")
    assert server.FOCUS_STATE["active"] is True
    assert "minutes" in server._focus_voice_control("how long left in focus").lower()
    reply = server._focus_voice_control("shield level deep")
    assert server.FOCUS_STATE["shieldLevel"] == "deep"
    assert "configured" in reply.lower()
    assert "streak" in server._focus_voice_control("focus stats").lower()
    server.control_focus_timer("stop")
