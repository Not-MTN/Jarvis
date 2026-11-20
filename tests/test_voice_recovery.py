from types import SimpleNamespace


def test_push_to_talk_retries_when_whisper_vad_discards_voice(server, monkeypatch):
    flags = []

    def transcribe(_audio, *, vad_filter, **_options):
        flags.append(vad_filter)
        return ([] if vad_filter else [SimpleNamespace(text='what is my volume')]), None

    monkeypatch.setattr(server, 'load_ai_config', lambda: {})
    monkeypatch.setattr(server, 'WHISPER_MODEL', SimpleNamespace(transcribe=transcribe))
    audio = server.np.full(8000, 0.025, dtype=server.np.float32)
    assert server.transcribe_pcm_16k(audio, retry_unfiltered=True) == ('what is my volume', 'faster_whisper')
    assert flags == [True, False]


def test_whisper_boot_uses_cpu_without_cuda_runtime(server, monkeypatch):
    import sys

    calls = []
    monkeypatch.setitem(sys.modules, 'faster_whisper', SimpleNamespace(
        WhisperModel=lambda size, **opts: calls.append((size, opts)) or object()))
    monkeypatch.setattr(server, 'WHISPER_MODEL', None)
    monkeypatch.setattr(server, 'WHISPER_MODEL_LOADED_SIZE', '')
    monkeypatch.setattr(server, 'load_ai_config', lambda: {'whisper_model_size': 'base'})
    server.load_whisper_background()
    server.load_whisper_background()
    assert calls == [('base', {'device': 'cpu', 'compute_type': 'int8'})]
