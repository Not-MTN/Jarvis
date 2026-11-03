"""Host-mic lifecycle checks with a fake audio device, never real hardware."""

import json
import sys
import time
from types import SimpleNamespace

import pytest


@pytest.mark.parametrize("outcome", ["silence", "device_error", "speaking"])
def test_host_capture_resets_only_its_own_listening_state(server, monkeypatch, outcome):
    if server.np is None:
        pytest.skip("numpy is unavailable")
    monkeypatch.setattr(server, "CONVERSATION_MODE_ACTIVE", False)
    monkeypatch.setitem(server.STATE, "mode", "idle")
    monkeypatch.setitem(server.STATE, "expression", "neutral")
    monkeypatch.setitem(server.STATE, "expressionUntil", 0)
    monkeypatch.setattr(server, "load_ai_config", lambda: {"default_expression": "neutral"})

    def record(*_args, **_kwargs):
        assert server.STATE["mode"] == "idle", "capture is not confirmed before the device opens"
        if outcome == "device_error":
            raise RuntimeError("no test microphone")
        return server.np.zeros((16, 1), dtype="float32")

    def wait():
        assert server.STATE["mode"] == "listening", "opened host capture is visible while recording"

    def utterance(*_args, **_kwargs):
        if outcome == "speaking":
            server.STATE["mode"] = "speaking"
            return {"ok": True, "heard": True, "reply": "Synthetic reply"}
        return {"ok": True, "heard": False, "engine": "silence"}

    monkeypatch.setitem(sys.modules, "sounddevice", SimpleNamespace(rec=record, wait=wait))
    monkeypatch.setattr(server, "handle_pcm_utterance", utterance)
    result = server.post_voice_listen_once({"duration": 1.5})
    payload = json.loads(result.body)
    if outcome == "speaking":
        assert payload["ok"] is True and server.STATE["mode"] == "speaking"
    else:
        assert server.STATE["mode"] == "idle"
        assert server.STATE["expression"] == "neutral"
        if outcome == "device_error":
            assert payload["ok"] is False


def test_failed_host_open_does_not_reset_an_existing_listening_state(server, monkeypatch):
    if server.np is None:
        pytest.skip("numpy is unavailable")
    monkeypatch.setattr(server, "CONVERSATION_MODE_ACTIVE", False)
    monkeypatch.setitem(server.STATE, "mode", "listening")
    monkeypatch.setitem(server.STATE, "expression", "listening")
    monkeypatch.setitem(server.STATE, "expressionUntil", 0)

    def fail(*_args, **_kwargs):
        raise RuntimeError("device did not open")

    monkeypatch.setitem(sys.modules, "sounddevice", SimpleNamespace(rec=fail, wait=lambda: None))
    result = json.loads(server.post_voice_listen_once({"duration": 1.5}).body)
    assert result["ok"] is False
    assert server.STATE["mode"] == "listening"
    assert server.STATE["expression"] == "listening"


def test_host_capture_keeps_explicit_timed_expression(server, monkeypatch):
    if server.np is None:
        pytest.skip("numpy is unavailable")
    monkeypatch.setattr(server, "CONVERSATION_MODE_ACTIVE", False)
    monkeypatch.setitem(server.STATE, "mode", "idle")
    monkeypatch.setitem(server.STATE, "expression", "love")
    monkeypatch.setitem(server.STATE, "expressionUntil", int(time.time() * 1000) + 10000)
    monkeypatch.setitem(sys.modules, "sounddevice", SimpleNamespace(rec=lambda *_a, **_k: server.np.zeros((16, 1), dtype="float32"), wait=lambda: None))
    monkeypatch.setattr(server, "handle_pcm_utterance", lambda *_a, **_k: {"ok": True, "heard": False, "engine": "silence"})
    server.post_voice_listen_once({"duration": 1.5})
    assert server.STATE["mode"] == "idle"
    assert server.STATE["expression"] == "love"
