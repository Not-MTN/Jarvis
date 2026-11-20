"""Isolated real FastAPI/WebSocket server for browser integration smoke tests.

Launched only by core_browser_smoke.js with a temporary JARVIS_HOME. It does
not start the app's background services, real audio, downloads, or accounts.
"""
import sys
import time
from types import SimpleNamespace

import core.server as server
import uvicorn

if server.np is None:
    raise RuntimeError("numpy is required for the synthetic PCM test")

# Keep the actual capture/PCM endpoint and state transitions; fake only the
# device and transcription so no microphone, model, or cloud service is used.
def synthetic_record(frames, **_kwargs):
    return server.np.zeros((frames, 1), dtype="float32")


def synthetic_wait():
    time.sleep(1.2)


sys.modules["sounddevice"] = SimpleNamespace(rec=synthetic_record, wait=synthetic_wait, query_devices=lambda: [])
server.transcribe_pcm_16k = lambda _audio, **_options: ("", "synthetic_silence")
server.speak_async = lambda *_args, **_kwargs: None
server.play_cached_phrase = lambda *_args, **_kwargs: None
server._kokoro_engine = lambda: None
server.STATE["wakeEnabled"] = False

# Deliberately don't call _start_background_services() or the __main__ launcher.
uvicorn.run(server.api, host="127.0.0.1", port=17780, log_config=None, access_log=False)
