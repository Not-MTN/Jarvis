"""
J.A.R.V.I.S. OS - Offline TTS/STT fallback
===========================================
Text-to-speech and speech-to-text that work without cloud APIs.

TTS: uses Piper (if installed) or espeak (Windows/macOS/Linux) or pyttsx3.
STT: uses faster-whisper (if installed) or falls back to a message.

Jarvis can:
  * Speak text offline ("say this out loud")
  * Transcribe audio offline ("listen to this file")

Endpoints: /api/voice/offline/tts, /api/voice/offline/stt
"""

import os
import subprocess
import tempfile

from core.tool_registry import tool

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
AUDIO_DIR = os.path.join(ROOT_DIR, "creations", "audio")


def _ensure_dirs():
    os.makedirs(AUDIO_DIR, exist_ok=True)


def _tts_piper(text, out_path):
    """Use Piper TTS if available."""
    try:
        import piper  # noqa: F401
    except Exception:
        return False
    try:
        # Piper CLI: echo text | piper --model model.onnx --output_file out.wav
        model = os.path.join(AUDIO_DIR, "en_US-lessac-medium.onnx")
        if not os.path.exists(model):
            return False
        proc = subprocess.run(
            ["piper", "--model", model, "--output_file", out_path],
            input=text, capture_output=True, text=True, timeout=30,
        )
        return proc.returncode == 0 and os.path.exists(out_path)
    except Exception:
        return False


def _tts_espeak(text, out_path):
    """Use espeak TTS if available."""
    try:
        proc = subprocess.run(
            ["espeak", "-w", out_path, text],
            capture_output=True, text=True, timeout=30,
        )
        return proc.returncode == 0 and os.path.exists(out_path)
    except Exception:
        return False


def _tts_pyttsx3(text, out_path):
    """Use pyttsx3 TTS if available."""
    try:
        import pyttsx3
        engine = pyttsx3.init()
        engine.save_to_file(text, out_path)
        engine.runAndWait()
        return os.path.exists(out_path)
    except Exception:
        return False


@tool(name="tts_offline", category="voice_offline", permission="safe",
      description="Speak text using offline TTS (no cloud API).",
      parameters={"type": "object", "properties": {
          "text": {"type": "string", "description": "Text to speak"},
          "save": {"type": "boolean", "description": "Save to audio file instead of playing"}},
          "required": ["text"]})
def tts_offline(text, save=False):
    _ensure_dirs()
    out_path = os.path.join(AUDIO_DIR, "tts-%d.wav" % int(__import__("time").time() * 1000))
    ok = _tts_piper(text, out_path) or _tts_espeak(text, out_path) or _tts_pyttsx3(text, out_path)
    if not ok:
        return {"ok": False, "error": "tts_unavailable",
                "message": "No offline TTS engine found. Install piper, espeak, or pyttsx3."}
    if save:
        return {"ok": True, "audio_path": out_path,
                "message": "Offline TTS saved, sir."}
    # Play it back
    try:
        import platform
        sys_plat = platform.system()
        if sys_plat == "Windows":
            os.startfile(out_path)
        elif sys_plat == "Darwin":
            subprocess.run(["afplay", out_path], capture_output=True)
        else:
            subprocess.run(["aplay", out_path], capture_output=True)
    except Exception:
        pass
    return {"ok": True, "audio_path": out_path,
            "message": "Spoken offline, sir."}


@tool(name="stt_offline", category="voice_offline", permission="safe",
      description="Transcribe an audio file using offline STT (faster-whisper).",
      parameters={"type": "object", "properties": {
          "audio_path": {"type": "string", "description": "Path to the audio file"}},
          "required": ["audio_path"]})
def stt_offline(audio_path):
    if not os.path.exists(audio_path):
        return {"ok": False, "error": "file_not_found", "message": "File not found: " + audio_path}
    try:
        from faster_whisper import WhisperModel
        model = WhisperModel("base", device="cpu", compute_type="int8")
        segments, info = model.transcribe(audio_path, beam_size=5)
        text = " ".join(seg.text for seg in segments).strip()
        return {"ok": True, "text": text, "language": info.language,
                "message": "Transcription complete, sir."}
    except ImportError:
        return {"ok": False, "error": "stt_unavailable",
                "message": "faster-whisper not installed. pip install faster-whisper."}
    except Exception as e:
        return {"ok": False, "error": str(e), "message": "Offline transcription failed."}
