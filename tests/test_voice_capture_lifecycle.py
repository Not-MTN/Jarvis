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


def test_voice_stage_logs_do_not_include_spoken_text(server, monkeypatch):
    events = []
    monkeypatch.setattr(server, 'log_msg', events.append)
    monkeypatch.setattr(server, 'transcribe_pcm_16k', lambda audio: ('private spoken phrase', 'fake'))
    monkeypatch.setattr(server, 'load_ai_config', lambda: {})
    monkeypatch.setattr(server, 'route_jarvis_command', lambda *a, **k: 'private reply')
    monkeypatch.setattr(server, 'remember_turn', lambda *a, **k: {'history': []})
    monkeypatch.setattr(server, 'speak_async', lambda *a, **k: None)
    result = server.handle_pcm_utterance(None, force_execute=True)
    assert result['heard']
    assert any('transcription started' in x for x in events)
    assert any('transcription finished' in x for x in events)
    assert any('routing started' in x for x in events)
    assert any('routing finished' in x for x in events)
    assert 'private' not in ' '.join(events)


def test_whisper_defaults_to_cpu_even_if_cuda_is_available(server, monkeypatch):
    calls = []
    def model(size, **kwargs):
        calls.append((size, kwargs))
        return object()
    monkeypatch.setitem(sys.modules, 'faster_whisper', SimpleNamespace(WhisperModel=model))
    monkeypatch.setattr(server, 'load_ai_config', lambda: {})
    monkeypatch.setattr(server, 'WHISPER_MODEL', None)
    monkeypatch.setattr(server, 'WHISPER_MODEL_LOADED_SIZE', '')
    server.load_whisper_background()
    assert calls == [('small', {'device': 'cpu', 'compute_type': 'int8'})]


def test_whisper_cuda_opt_in_falls_back_to_cpu(server, monkeypatch):
    calls = []
    def model(size, **kwargs):
        calls.append(kwargs['device'])
        if kwargs['device'] == 'cuda':
            raise RuntimeError('unavailable')
        return object()
    monkeypatch.setitem(sys.modules, 'faster_whisper', SimpleNamespace(WhisperModel=model))
    monkeypatch.setattr(server, 'load_ai_config', lambda: {'whisper_device': 'cuda'})
    monkeypatch.setattr(server, 'WHISPER_MODEL', None)
    monkeypatch.setattr(server, 'WHISPER_MODEL_LOADED_SIZE', '')
    server.load_whisper_background()
    assert calls == ['cuda', 'cpu']


def test_stale_transcription_does_not_execute_command(server, monkeypatch):
    ticks = iter([0.0, 80.0, 80.0])
    monkeypatch.setattr(server.time, 'monotonic', lambda: next(ticks))
    monkeypatch.setattr(server, 'transcribe_pcm_16k', lambda a: ('open something', 'fake'))
    monkeypatch.setattr(server, 'route_jarvis_command', lambda *a, **k: pytest.fail('stale command must not run'))
    monkeypatch.setattr(server, 'log_msg', lambda *a: None)
    result = server.handle_pcm_utterance(None, force_execute=True)
    assert not result['ok'] and not result['heard'] and 'not executed' in result['error']


@pytest.mark.parametrize('language, expected', [('en', 'en'), ('auto', None)])
def test_whisper_uses_selected_speech_language(server, monkeypatch, language, expected):
    calls = []
    class Model:
        def transcribe(self, audio, **kwargs):
            calls.append(kwargs)
            return [SimpleNamespace(text='hello there')], None
    monkeypatch.setattr(server, 'WHISPER_MODEL', Model())
    monkeypatch.setattr(server, 'load_ai_config', lambda: {'speech_language': language})
    monkeypatch.setattr(server, 'log_msg', lambda *a: None)
    monkeypatch.setitem(server.STATE, 'voiceStatus', {})
    result, engine = server.transcribe_pcm_16k(server.np.full(16000, 0.1, dtype='float32'))
    assert result == 'hello there' and engine == 'faster_whisper'
    assert calls[0].get('language') == expected


def test_speech_language_options_are_validated(client, auth):
    response = client.post('/api/options', headers=auth, json={'speech_language': 'not-a-language'})
    assert response.status_code == 400


def test_offline_voice_does_not_fall_back_to_cloud(server, monkeypatch):
    calls = []
    monkeypatch.setattr(server, 'load_ai_config', lambda: {'voice_offline': True})
    monkeypatch.setattr(server, '_speak_kokoro', lambda *a: False)
    monkeypatch.setattr(server, '_speak_sapi', lambda *a: calls.append('sapi'))
    monkeypatch.setitem(sys.modules, 'edge_tts', SimpleNamespace(Communicate=lambda *a, **k: pytest.fail('offline TTS must not use cloud')))
    monkeypatch.setattr(server, 'SPEECH_GEN', 3)
    monkeypatch.setitem(server.STATE, 'mode', 'speaking')
    server._speak_worker('test', 'voice', 3)
    assert calls == ['sapi']


def test_media_player_has_failure_and_open_deadline(server, monkeypatch):
    seen = []
    class Process:
        returncode = 1
        def poll(self): return 1
    monkeypatch.setattr(server, 'HAS_WIN32', True)
    monkeypatch.setattr(server.subprocess, 'Popen', lambda args, **kwargs: seen.append(args[-1]) or Process())
    assert server._play_mp3('dummy.mp3', 0) is False
    assert 'mediaFailed' in seen[0] and '$guard -gt 50' in seen[0]


def test_wake_model_defaults_to_tiny_on_cpu(server, monkeypatch):
    calls = []
    def model(size, **kwargs):
        calls.append((size, kwargs))
        return object()
    monkeypatch.setitem(sys.modules, 'faster_whisper', SimpleNamespace(WhisperModel=model))
    monkeypatch.setattr(server, 'load_ai_config', lambda: {})
    monkeypatch.setattr(server, 'WAKE_WHISPER_MODEL', None)
    monkeypatch.setattr(server, 'WAKE_WHISPER_MODEL_LOADED_SIZE', '')
    server.load_wake_whisper_background()
    assert calls == [('tiny', {'device': 'cpu', 'compute_type': 'int8'})]


def test_wake_transcription_uses_wake_model_and_stays_local(server, monkeypatch):
    class WakeModel:
        def transcribe(self, audio, **kwargs):
            return [SimpleNamespace(text='jarvis')], None
    monkeypatch.setattr(server, 'WAKE_WHISPER_MODEL', WakeModel())
    monkeypatch.setattr(server, 'WHISPER_MODEL', SimpleNamespace(
        transcribe=lambda *a, **k: pytest.fail('wake path must not use the Talk model')))
    monkeypatch.setattr(server, 'load_ai_config', lambda: {
        'speech_language': 'en', 'groq_api_key': 'x', 'openai_api_key': 'y'})
    monkeypatch.setattr(server, 'requests', SimpleNamespace(
        post=lambda *a, **k: pytest.fail('wake path must not call cloud STT')))
    monkeypatch.setattr(server, 'log_msg', lambda *a: None)
    monkeypatch.setitem(server.STATE, 'voiceStatus', {})
    result, engine = server.transcribe_pcm_16k(
        server.np.full(16000, 0.1, dtype='float32'), wake_fast=True)
    assert result == 'jarvis' and engine == 'faster_whisper_wake'


def test_wake_transcription_never_falls_through_to_cloud(server, monkeypatch):
    class SilentModel:
        def transcribe(self, audio, **kwargs):
            return [], None
    monkeypatch.setattr(server, 'WAKE_WHISPER_MODEL', SilentModel())
    monkeypatch.setattr(server, 'load_ai_config', lambda: {
        'speech_language': 'en', 'groq_api_key': 'x', 'openai_api_key': 'y'})
    monkeypatch.setattr(server, 'requests', SimpleNamespace(
        post=lambda *a, **k: pytest.fail('wake path must not call cloud STT')))
    monkeypatch.setattr(server, 'log_msg', lambda *a: None)
    result, engine = server.transcribe_pcm_16k(
        server.np.full(16000, 0.1, dtype='float32'), wake_fast=True)
    assert result == '' and engine == 'faster_whisper_wake'


def test_wake_model_size_options_are_validated(client, auth):
    response = client.post('/api/options', headers=auth,
                           json={'wake_whisper_model_size': 'huge'})
    assert response.status_code == 400
