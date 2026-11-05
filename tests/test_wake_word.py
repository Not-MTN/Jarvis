"""Wake word: fuzzy matching, energy gate state machine, listener lifecycle, endpoints."""

import math

import pytest


def _tone(ms, amplitude=0.2, freq=220, rate=16000):
    n = int(rate * ms / 1000)
    return [amplitude * math.sin(2 * math.pi * freq * i / rate) for i in range(n)]


def _silence(ms, rate=16000):
    return [0.0] * int(rate * ms / 1000)


@pytest.fixture()
def wake():
    from core import wake_word
    return wake_word


@pytest.fixture()
def restore_wake_config():
    """The endpoint tests toggle wake settings; never leave them disabled."""
    import core.server as server
    keys = ("wake_enabled", "wake_phrase", "wake_sensitivity", "voice_setup_version")
    before = server.load_ai_config()
    snapshot = {k: before[k] for k in keys if k in before}
    yield
    if snapshot:
        server.save_ai_config(snapshot)


def test_match_exact_and_case_insensitive(wake):
    assert wake.match_transcript("Jarvis, check the disk")["matched"] is True
    assert wake.match_transcript("hey jarvis open spotify")["command"] == "open spotify"
    assert wake.match_transcript("jarvis")["command"] == ""
    assert wake.match_transcript("the service is down")["matched"] is False


def test_match_tolerates_one_typo_but_not_noise(wake):
    assert wake.match_transcript("jarvus what time is it")["matched"] is True
    assert wake.match_transcript("jervis, status")["matched"] is True
    assert wake.match_transcript("jars status")["matched"] is False
    assert wake.match_transcript("harvest season")["matched"] is False


def test_multiword_phrase(wake):
    result = wake.match_transcript("hey jarvis, what's the weather", phrase="hey jarvis")
    assert result["matched"] is True
    assert result["command"].startswith("what's the weather")


def test_sensitivity_maps_to_threshold(wake):
    assert wake.energy_threshold(0.0) == pytest.approx(0.02)
    assert wake.energy_threshold(1.0) == pytest.approx(0.004)
    assert wake.energy_threshold(0.5) == pytest.approx(0.012)
    assert wake.energy_threshold("junk") == pytest.approx(0.012)


def test_energy_gate_emits_utterance_and_transcribes(wake):
    heard = []
    listener = wake.Listener(transcribe=lambda chunks: heard.append(len(chunks)) or "jarvis open spotify",
                             on_wake=lambda text, cmd: heard.append(cmd))
    events = listener.feed_audio(_tone(300))
    assert events["speech"] is True
    # Speech, then enough silence to close the utterance.
    for _ in range(14):
        listener.feed_audio(_silence(50))
    assert heard[0] > 0
    assert heard[1] == "open spotify"
    assert listener.status()["utterances"] == 1
    assert listener.status()["wakes"] == 1


def test_short_blip_is_ignored(wake):
    called = []
    listener = wake.Listener(transcribe=lambda chunks: called.append(1) or "jarvis")
    listener.feed_audio(_tone(100))  # below SPEECH_START_MS / MIN_UTTERANCE_MS
    for _ in range(14):
        listener.feed_audio(_silence(50))
    assert called == []


def test_cooldown_prevents_double_wake(wake, monkeypatch):
    hits = []
    listener = wake.Listener(transcribe=None, on_wake=lambda text, cmd: hits.append(cmd))
    first = listener.process_transcript("jarvis status")
    second = listener.process_transcript("jarvis status again")
    assert first["matched"] is True and len(hits) == 1
    assert second.get("cooldown") is True and len(hits) == 1


def test_start_without_transcriber_is_graceful(wake):
    result = wake.Listener(transcribe=None).start()
    assert result["ok"] is False and result["reason"] == "no_transcriber"


def test_start_reports_missing_audio_stack(wake, monkeypatch):
    import builtins
    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name == "sounddevice":
            raise ImportError("no audio here")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    listener = wake.Listener(transcribe=lambda chunks: "")
    result = listener.start()
    assert result["ok"] is False and result["reason"] == "no_audio_input"
    assert listener.status()["state"] == "unavailable"


def test_simulate_uses_the_singleton(wake):
    wake.configure(transcribe=lambda chunks: "", on_wake=None, phrase="jarvis", sensitivity=0.5)
    result = wake.simulate("jarvis, status report")
    assert result["matched"] is True
    assert result["command"] == "status report"


def test_wake_endpoints(client, auth, restore_wake_config):
    client.post("/api/wake", json={"enabled": False, "phrase": "jarvis"}, headers=auth)
    status = client.get("/api/wake", headers=auth).json()
    assert status["ok"] is True and "running" in status
    assert client.get("/api/wake").status_code == 401
    tested = client.post("/api/wake/test", json={"text": "jarvis hello"}, headers=auth).json()
    assert tested["ok"] is True and tested["matched"] is True
    assert client.post("/api/wake/test", json={}, headers=auth).status_code == 400
    disabled = client.post("/api/wake", json={"enabled": False, "phrase": "computer"},
                           headers=auth).json()
    assert disabled["ok"] is True and disabled["status"]["enabled"] is False
    assert disabled["status"]["phrase"] == "computer"
    client.post("/api/wake", json={"enabled": False, "phrase": "jarvis"}, headers=auth)


def test_wake_gate_preserves_initial_speech_without_duplicating_trigger(wake):
    captured = []
    listener = wake.Listener(transcribe=lambda chunks: captured.append(chunks) or '')
    silence = [0.0] * 800
    speech = [[0.11] * 800, [0.12] * 800, [0.13] * 800, [0.14] * 800]
    for _ in range(10):
        listener.feed_audio(silence)
    for chunk in speech:
        listener.feed_audio(chunk)
    for _ in range(14):
        listener.feed_audio(silence)
    assert len(captured) == 1
    flattened = [sample for chunk in captured[0] for sample in chunk]
    assert flattened[:1600] == [0.0] * 1600  # 100 ms before first speech
    assert flattened[1600:4800] == sum(speech, [])
    assert listener._preroll_samples <= 4000


def test_wake_preroll_is_bounded_for_large_and_small_chunks(wake):
    listener = wake.Listener(transcribe=lambda chunks: '')
    listener.feed_audio([0.0] * 16000)
    assert listener._preroll_samples == 4000
    for _ in range(100):
        listener.feed_audio([0.0] * 80)
    assert listener._preroll_samples == 4000


def test_wake_processing_does_not_block_capture_or_queue_old_speech(wake):
    import threading
    entered, release = threading.Event(), threading.Event()
    calls, hits = [], []
    def transcribe(chunks):
        calls.append(chunks)
        entered.set()
        assert release.wait(3)
        return 'jarvis test'
    listener = wake.Listener(transcribe=transcribe, on_wake=lambda text, cmd: hits.append(cmd))
    try:
        listener._submit_utterance([[0.1] * 800])
        assert entered.wait(1)
        listener._submit_utterance([[0.2] * 800])
        assert len(calls) == 1 and listener.status()['droppedWhileBusy'] == 1
        listener.stop()
        release.set()
        assert listener._work_lock.acquire(timeout=3)
        listener._work_lock.release()
        assert not hits, 'A transcription finishing after stop must not wake or execute a command'
    finally:
        release.set()


def test_wake_capture_feed_dispatches_without_waiting(wake):
    import threading
    entered, release = threading.Event(), threading.Event()
    def transcribe(chunks):
        entered.set()
        assert release.wait(3)
        return ''
    listener = wake.Listener(transcribe=transcribe)
    try:
        for _ in range(4):
            listener.feed_audio(_tone(50), defer_processing=True)
        for _ in range(14):
            listener.feed_audio(_silence(50), defer_processing=True)
        assert entered.wait(1)
        assert listener._work_lock.locked()
    finally:
        release.set()
        assert listener._work_lock.acquire(timeout=3)
        listener._work_lock.release()


def test_handle_utterance_records_transcribe_timing(wake):
    listener = wake.Listener(transcribe=lambda chunks: "jarvis")
    listener._handle_utterance([[0.1] * 800])
    status = listener.status()
    assert isinstance(status["lastTranscribeMs"], int)
    assert status["lastTranscribeMs"] >= 0
    assert status["wakes"] == 1
