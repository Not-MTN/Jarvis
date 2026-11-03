"""v19.7: voice/chat routing, mute-proof notifications, expressions, notes/reminders,
options, telemetry, and the Control Center / HUD UI contracts."""

import base64
import os
import re

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
HUD = os.path.join(ROOT, "hud_app")


def read(name):
    with open(os.path.join(HUD, name), encoding="utf-8") as fh:
        return fh.read()


@pytest.fixture()
def restore_cfg(server):
    """Snapshot ai_config keys touched by a test and restore them afterwards."""
    keys = (
        "notifications_dnd", "quiet_hours_enabled", "tg_respect_muted", "tg_mute_channels",
        "tg_mute_groups", "telegram_notify_only_important", "persona_address",
        "response_verbosity", "default_expression", "auto_expressions", "friends",
        "wake_enabled", "wake_phrase", "wake_sensitivity", "voice_setup_version",
    )
    before = server.load_ai_config()
    snap = {k: before.get(k) for k in keys if k in before}
    missing = [k for k in keys if k not in before]
    yield
    patch = dict(snap)
    for k in missing:
        patch[k] = server.DEFAULT_AI_CONFIG.get(k)
    server.save_ai_config(patch)


@pytest.fixture()
def quiet_voice(server, monkeypatch):
    spoken = []
    monkeypatch.setattr(server, "speak_async", lambda text, *a, **k: spoken.append(text))
    return spoken


# ----------------------------------------------------------------- expressions
def test_expression_catalog_has_17_unique_entries():
    from core import expressions
    items = expressions.list_expressions()
    ids = [e["id"] for e in items]
    assert len(ids) == 17 and len(set(ids)) == 17
    assert ids[-1] == "dizzy"
    for e in items:
        assert e["label"] and e["color"].startswith("#") and e["description"]


def test_expression_commands_and_inference():
    from core import expressions
    assert expressions.parse_expression_command("wink at me")[0] == "wink"
    assert expressions.parse_expression_command("put on your sunglasses")[0] == "cool"
    assert expressions.parse_expression_command("what's the weather")[0] is None
    assert expressions.infer_expression("anything", mode="listening") == "listening"
    assert expressions.resolve_expression("happy") == "happy"


def test_expression_endpoints(client, auth):
    r = client.get("/api/expressions", headers=auth).json()
    assert r["ok"] and len(r["expressions"]) == 17
    r = client.post("/api/expression", json={"expression": "celebrating", "durationSec": 2}, headers=auth).json()
    assert r["ok"] and r["expression"] == "celebrating"


def test_timed_expression_expires_to_configured_default(client, auth, server, monkeypatch):
    monkeypatch.setitem(server.STATE, "expression", "neutral")
    monkeypatch.setitem(server.STATE, "expressionUntil", 0)
    monkeypatch.setattr(server, "load_ai_config", lambda: {"default_expression": "happy"})

    selected = client.post("/api/expression", json={"expression": "wink", "durationSec": 30}, headers=auth).json()
    assert selected["expression"] == "wink" and selected["expressionUntil"] > 0
    assert server.expire_jarvis_expression(selected["expressionUntil"] - 1) is False
    assert server.set_jarvis_expression("thinking", preserve_timed=True) == "wink"
    assert server.STATE["expression"] == "wink"

    # The first API read after expiry restores the configured default and
    # clears the deadline, rather than leaving the selected pose stuck.
    server.STATE["expressionUntil"] = 1
    assert client.get("/api/expressions", headers=auth).json()["current"] == "happy"
    assert server.STATE["expressionUntil"] == 0
    assert server.set_jarvis_expression("thinking", preserve_timed=True) == "thinking"

    server.STATE.update(expression="sad", expressionUntil=1)
    monkeypatch.setattr(server, "read_spotify_status", lambda **kwargs: {})
    status = client.get("/api/status", headers=auth).json()
    assert status["state"]["expression"] == "happy" and status["state"]["expressionUntil"] == 0


def test_expiry_cannot_erase_a_newer_expression(server, monkeypatch):
    monkeypatch.setitem(server.STATE, "expression", "sad")
    monkeypatch.setitem(server.STATE, "expressionUntil", 1)

    def choose_new_expression_during_config_read():
        server.set_jarvis_expression("celebrating", duration_sec=30)
        return {"default_expression": "neutral"}

    monkeypatch.setattr(server, "load_ai_config", choose_new_expression_during_config_read)
    assert server.expire_jarvis_expression(now_ms=2) is False
    assert server.STATE["expression"] == "celebrating"
    assert server.STATE["expressionUntil"] > 2


def test_websocket_publishes_expired_expression_default(client, server, monkeypatch):
    monkeypatch.setitem(server.STATE, "expression", "sad")
    monkeypatch.setitem(server.STATE, "expressionUntil", 1)
    monkeypatch.setattr(server, "load_ai_config", lambda: {"default_expression": "cool"})
    monkeypatch.setattr(server, "read_spotify_status", lambda **kwargs: {})
    with client.websocket_connect(f"/ws?token={server.API_TOKEN}") as socket:
        state = socket.receive_json()
    assert state["expression"] == "cool" and state["expressionUntil"] == 0


# ----------------------------------------------------------------- notes & reminders
def test_notes_crud_roundtrip(client, auth):
    r = client.post("/api/notes", json={"action": "add", "title": "Groceries", "content": "milk", "tags": "home, food"},
                    headers=auth).json()
    assert r["ok"]
    nid = r["note"]["id"]
    assert r["note"]["tags"] == ["home", "food"]
    assert client.post("/api/notes", json={"action": "pin", "id": nid, "pinned": True}, headers=auth).json()["ok"]
    notes = client.get("/api/notes?tag=home", headers=auth).json()["notes"]
    assert notes and notes[0]["pinned"] is True
    assert client.post("/api/notes", json={"action": "delete", "id": nid}, headers=auth).json()["removed"] is True
    assert client.post("/api/notes", json={"action": "add"}, headers=auth).status_code == 400


def test_reminders_add_complete_and_pop(client, auth):
    from core import notes_reminders
    r = client.post("/api/reminders", json={"action": "add", "text": "Stretch", "inMinutes": 5, "priority": "high"},
                    headers=auth).json()
    assert r["ok"] and r["reminder"]["priority"] == "high"
    rid = r["reminder"]["id"]
    assert client.get("/api/reminders", headers=auth).json()["reminders"][0]["id"] == rid
    due = notes_reminders.pop_due_reminders(now_ms=r["reminder"]["dueAt"] + 1)
    assert [x["id"] for x in due] == [rid]
    assert notes_reminders.pop_due_reminders(now_ms=r["reminder"]["dueAt"] + 10) == []
    r2 = client.post("/api/reminders", json={"action": "add", "text": "Call mom", "time": "23:59"}, headers=auth).json()
    assert client.post("/api/reminders", json={"action": "complete", "id": r2["reminder"]["id"]},
                       headers=auth).json()["ok"]


def test_voice_note_and_reminder_parser():
    from core import notes_reminders
    assert "Quick Notes" in notes_reminders.parse_voice_note_or_reminder("take a note: buy batteries")
    assert "Reminder armed" in notes_reminders.parse_voice_note_or_reminder("remind me in 10 minutes to stretch")
    assert notes_reminders.parse_voice_note_or_reminder("tell me a joke") is None


# ----------------------------------------------------------------- mute-proof notifications
def test_muted_chat_never_notifies(restore_cfg, server):
    from core import persons
    server.save_ai_config({"notifications_dnd": False, "quiet_hours_enabled": False})
    assert persons.should_notify("555", "Dave", "Dave") is True
    persons.set_notify("555", False, chat_title="Dave")
    assert persons.is_muted(chat_id="555", sender="Dave", chat_title="Dave") is True
    assert persons.should_notify("555", "Dave", "Dave") is False
    persons.set_notify("555", True, chat_title="Dave")
    assert persons.should_notify("555", "Dave", "Dave") is True


def test_telegram_muted_and_dnd_are_respected(restore_cfg, server):
    from core import persons
    server.save_ai_config({"notifications_dnd": False, "quiet_hours_enabled": False, "tg_respect_muted": True,
                           "tg_mute_channels": True})
    assert persons.should_notify("777", "Eve", "Eve", tg_muted=True) is False
    assert persons.should_notify("778", "News", "News", is_channel=True) is False
    server.save_ai_config({"notifications_dnd": True})
    assert persons.should_notify("779", "Frank", "Frank") is False


def test_annotate_importance_ignores_notify_flag(server, restore_cfg):
    from core import persons
    server.save_ai_config({"friends": []})
    persons.add_person("Carol", "", "family", "high", True, "333")
    persons.set_notify("444", True, chat_title="Random Group")
    threads = [{"id": "333", "name": "Carol"}, {"id": "444", "name": "Random Group"},
               {"id": "555", "name": "Pinned", "pinned": True}]
    persons.annotate_importance(threads)
    assert [t["important"] for t in threads] == [True, False, True]


def test_mute_endpoint_toggles_thread_and_hides_banner(client, auth, server, monkeypatch):
    thread = {"id": "9001", "chat_id": "9001", "name": "Noisy Group", "type": "Group Chat", "unread": 3,
              "muted": False, "messages": []}
    monkeypatch.setattr(server, "TELEGRAM_THREADS", [thread])
    monkeypatch.setattr(server, "save_tg_threads", lambda threads: None)
    server.STATE["tgNotification"] = {"chat_id": "9001", "text": "ping"}
    r = client.post("/api/telegram/mute", json={"threadId": "9001"}, headers=auth).json()
    assert r["ok"] and r["muted"] is True
    assert server.STATE["tgNotification"] == {}
    assert r["threads"][0]["muted"] is True and "important" in r["threads"][0]
    r = client.post("/api/telegram/mute", json={"threadId": "9001", "muted": False}, headers=auth).json()
    assert r["muted"] is False
    assert client.post("/api/telegram/mute", json={}, headers=auth).status_code == 400


def test_notification_settings_roundtrip(client, auth, restore_cfg):
    r = client.post("/api/notifications/settings", json={"tg_mute_groups": True, "not_a_key": 1}, headers=auth).json()
    assert r["ok"] and r["settings"]["tg_mute_groups"] is True
    assert "not_a_key" not in r["settings"]
    assert isinstance(r["mutedIds"], list)
    assert client.post("/api/notifications/clear", headers=auth).json()["ok"]


# ----------------------------------------------------------------- voice & chat
def test_voice_status_lists_engines_in_fallback_order(client, auth):
    r = client.get("/api/voice/status", headers=auth).json()
    assert [e["id"] for e in r["sttEngines"]] == ["faster_whisper", "groq_whisper", "openai_whisper", "windows_sapi"]
    assert r["voices"] and "conversationMode" in r


def test_voice_speak_and_transcribe_text(client, auth, quiet_voice):
    assert client.post("/api/voice/speak", json={"text": ""}, headers=auth).status_code == 400
    assert client.post("/api/voice/speak", json={"text": "Hello"}, headers=auth).json()["ok"]
    assert quiet_voice[-1] == "Hello"
    r = client.post("/api/voice/transcribe_text", json={"text": "Jarvis, take a note: test the mic", "speak": False},
                    headers=auth).json()
    assert r["ok"] and r["command"].lower().startswith("take a note")
    assert "Quick Notes" in r["reply"]


def test_audio_phrase_rejects_garbage_when_waiting(client, auth):
    r = client.post("/api/audio_phrase", json={"pcm_b64": "%%%not-base64%%%", "wait": True}, headers=auth)
    assert r.status_code in (200, 400)
    silent = base64.b64encode(b"\x00" * 4 * 1600).decode()
    r = client.post("/api/audio_phrase", json={"pcm_b64": silent, "wait": True, "force_execute": True}, headers=auth)
    assert r.status_code == 200 and r.json()["ok"] is True


def test_chat_sync_routes_expression_command(client, auth, quiet_voice):
    r = client.post("/api/chat_sync", json={"command": "wink at me", "speak": False}, headers=auth).json()
    assert r["ok"] and r["expression"] == "wink"
    assert r["sessionTurns"] >= 2


# ----------------------------------------------------------------- options & telemetry
def test_options_whitelist(client, auth, restore_cfg):
    r = client.post("/api/options", json={"options": {"persona_address": "boss", "groq_api_key": "leak"}},
                    headers=auth).json()
    assert r["options"]["persona_address"] == "boss"
    assert "groq_api_key" not in r["options"]


def test_telemetry_shape(client, auth):
    t = client.get("/api/system/telemetry", headers=auth).json()
    for key in ("cpuPct", "ram", "disk", "uptimeSec", "telegram"):
        assert key in t
    assert set(t["telegram"]) >= {"unmutedUnread", "mutedUnread", "mutedSuppressed"}


def test_new_endpoints_require_token(client):
    for path in ("/api/options", "/api/system/telemetry", "/api/notes", "/api/voice/status"):
        assert client.get(path).status_code == 401


# ----------------------------------------------------------------- UI contracts
def _last_script(page):
    return re.findall(r"<script>(.*?)</script>", read(page), re.S)[-1]


def test_control_center_workspaces_and_tools():
    html = read("control.html")
    for view in ("dash", "voice", "notify", "expr", "notes", "options", "bots", "apps", "focus", "ui", "vault"):
        assert f'id="view_{view}"' in html and f'id="nav_{view}"' in html
    for marker in ("paletteBackdrop", "toastStack", "miniReactor", "mmFilter", "tgFilterSeg", "sbDnd", "sbPtt"):
        assert f'id="{marker}"' in html
    js = _last_script("control.html")
    for api in ("/api/telegram/mute", "/api/notifications/settings", "/api/audio_phrase", "/api/voice/transcribe_text",
                "/api/voice/listen_once", "/api/expression", "/api/notes", "/api/reminders", "/api/options",
                "/api/system/telemetry", "/api/conversation_mode"):
        assert api in js


def test_renderers_never_use_node_buffer():
    for page in ("index.html", "control.html"):
        js = _last_script(page)
        assert re.search(r"(?<![A-Za-z])Buffer\.(from|alloc)", js) is None
        assert "require(" not in js
        assert "btoa(" in js


def test_control_center_does_not_hijack_persona_on_load():
    js = _last_script("control.html")
    assert "selectBot('coding', true);" in js


def test_voice_hotkeys_target_a_single_window():
    main = read("main.js")
    assert "voiceHotkeyTarget" in main
    block = main[main.index("globalShortcut.register('F8'"):main.index("globalShortcut.register('Control+Alt+M'")]
    assert "controlWindow.webContents.send" not in block and "mainWindow.webContents.send" not in block
