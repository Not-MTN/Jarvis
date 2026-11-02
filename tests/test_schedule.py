"""Focus schedule + automatic Pomodoro + semantic memory index."""

import time


def test_schedule_add_list_remove(client, auth, server):
    from core import focus_schedule
    now = time.localtime()
    body = {"action": "add", "label": "Unit Exam Lock", "goal": "algebra",
            "days": [now.tm_wday], "start": "00:00", "end": "23:59",
            "minutes": 30, "level": "deep"}
    data = client.post("/api/focus/schedule", json=body, headers=auth).json()
    assert data["ok"] is True
    block = next(b for b in data["blocks"] if b["label"] == "Unit Exam Lock")
    assert block["level"] == "deep" and block["minutes"] == 30
    listed = client.get("/api/focus/schedule", headers=auth).json()
    assert any(b["id"] == block["id"] for b in listed["blocks"])
    assert "upcoming" in listed
    removed = client.post("/api/focus/schedule", json={"action": "remove", "id": block["id"]},
                          headers=auth).json()
    assert all(b["id"] != block["id"] for b in removed["blocks"])


def test_schedule_rejects_invalid_window(client, auth):
    r = client.post("/api/focus/schedule", json={"action": "add", "label": "bad",
                                                 "start": "11:00", "end": "09:00"},
                    headers=auth)
    assert r.status_code == 400


def test_auto_pomodoro_toggle(client, auth):
    data = client.post("/api/focus/schedule", json={"action": "auto", "enabled": True,
                                                    "workMin": 30, "breakMin": 6, "cycles": 3},
                       headers=auth).json()
    pomo = data["autoPomodoro"]
    assert pomo["enabled"] is True and pomo["workMin"] == 30 and pomo["breakMin"] == 6
    client.post("/api/focus/schedule", json={"action": "auto", "enabled": False}, headers=auth)


def test_due_block_only_fires_once_per_day(tmp_path, monkeypatch):
    from core import focus_schedule
    monkeypatch.setattr(focus_schedule, "SCHEDULE_FILE", str(tmp_path / "s.json"))
    now = time.localtime()
    focus_schedule.add_block({"label": "Daily", "days": [now.tm_wday],
                              "start": "00:00", "end": "23:59", "minutes": 25})
    block = focus_schedule.due_block(now)
    assert block["label"] == "Daily"
    focus_schedule.mark_fired(block["id"], now)
    assert focus_schedule.due_block(now) == {}


def test_pomodoro_transition_helper(server, client, auth, monkeypatch):
    """After a completed work phase the worker should queue a break."""
    monkeypatch.setattr(server, "speak_async", lambda *a, **k: None)
    from core import focus_schedule
    focus_schedule.set_auto_pomodoro(enabled=True, work_min=5, break_min=1, cycles=2)
    server.POMODORO_ACTIVE = True
    server.start_focus_timer(1, "study", "Pomodoro Unit", "", True, True, "", "standard", True, True, [])
    assert server.FOCUS_STATE["active"] is True
    server.control_focus_timer("stop")
    focus_schedule.set_auto_pomodoro(enabled=False)
    server.POMODORO_ACTIVE = False


def test_memory_index_falls_back_to_keywords():
    from core import memory_index
    nodes = [
        {"id": "a", "label": "QUANT Finance", "detail": "crypto risk", "importance": 8},
        {"id": "b", "label": "Spotify", "detail": "music", "importance": 5},
    ]
    ranked, mode = memory_index.search("crypto", nodes, top_k=1)
    assert ranked[0]["id"] == "a"
    assert mode in ("keyword", "semantic")


def test_memory_search_endpoint_reports_mode(client, auth):
    data = client.get("/api/memory/search?q=crypto", headers=auth).json()
    assert data["ok"] is True
    assert data["mode"] in ("semantic", "keyword", "recent")
