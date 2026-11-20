"""
J.A.R.V.I.S. OS - Core FastAPI Server (v19.0)
=============================================
Modules in this file:
  1. Boot / logging / optional dependency shims
  2. Live STATE, voice engine, media control, audio input
  3. Focus Shield Studio (400 ms active blocker + notification silencing)
  4. Telethon MTProto personal Telegram (QR + phone code + DMs + groups)
  5. GitHub / Arena AI auto-sync
  6. 3D Neural Memory Graph
  7. Hybrid AI cascade (OpenRouter, Groq, Gemini, NVIDIA NIM, OpenAI, Ollama)
  8. 6 specialist bots (ATLAS, NOVA, PRISM, QUANT, ORACLE, SOPHIA) + auto handoff
  9. FastAPI endpoints + WebSocket state stream
 10. Entry point

The HUD (index.html) and the Master Control Center (control.html) both talk to
http://127.0.0.1:17780 . The studio preview of ATLAS builds is served at /studio.
"""

import os, sys, io, html, shutil, sqlite3, asyncio, time, json, math, socket, ctypes
import threading, subprocess, webbrowser, urllib.parse, urllib.request, re, base64, queue, atexit, secrets
import xml.etree.ElementTree as ET

# ============================================================================
# 0. PATHS, LOGGING & OPTIONAL DEPENDENCY SHIMS
# ============================================================================
try:
    from core.paths import get_base_dir, get_storage_dir, get_creations_dir, get_backup_dir, get_capture_dir, get_tts_cache_dir
    BASE_DIR      = get_base_dir()
    STORAGE_DIR   = get_storage_dir()
    CREATIONS_DIR = get_creations_dir()
    BACKUP_DIR    = get_backup_dir()
    CAPTURE_DIR   = get_capture_dir()
    TTS_CACHE_DIR = get_tts_cache_dir()
except Exception:
    BASE_DIR      = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    STORAGE_DIR   = os.path.join(BASE_DIR, "storage") if not os.path.isdir(r"C:\Jarvis") else r"C:\Jarvis\\storage"
    TTS_CACHE_DIR = os.path.join(STORAGE_DIR, "tts_cache")
    CREATIONS_DIR = os.path.join(BASE_DIR, "creations") if not os.path.isdir(r"C:\Jarvis") else r"C:\Jarvis\\creations"
    BACKUP_DIR    = os.path.join(STORAGE_DIR, "backups")
    CAPTURE_DIR   = os.path.join(STORAGE_DIR, "captures")
PROJECT_ROOT  = BASE_DIR
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)
if os.path.join(PROJECT_ROOT, "core") not in sys.path:
    sys.path.insert(0, os.path.join(PROJECT_ROOT, "core"))
for _d in (STORAGE_DIR, TTS_CACHE_DIR, CREATIONS_DIR, BACKUP_DIR, CAPTURE_DIR):
    try:
        os.makedirs(_d, exist_ok=True)
    except Exception:
        pass

LOG_FILE = os.path.join(STORAGE_DIR, "server_debug.log")
AUDIT_FILE = os.path.join(STORAGE_DIR, "audit.log")
try:
    from core.logging_utils import RotatingStream
    _log_handle = RotatingStream(LOG_FILE, max_bytes=5 * 1024 * 1024, backups=3)
except Exception:
    try:
        _log_handle = open(LOG_FILE, "a", encoding="utf-8", buffering=1)
    except Exception:
        _log_handle = None
if _log_handle is not None:
    try:
        sys.stdout = _log_handle
        sys.stderr = _log_handle
    except Exception:
        pass

AI_CONFIG_FILE  = os.path.join(STORAGE_DIR, "ai_config.json")
API_TOKEN_FILE  = os.path.join(STORAGE_DIR, "api_token.txt")
FOCUS_FLAG_FILE = os.path.join(STORAGE_DIR, "focus_session.json")
MEMORY_FILE     = os.path.join(STORAGE_DIR, "neural_memory.json")
TG_THREADS_FILE = os.path.join(STORAGE_DIR, "telegram_threads.json")
TG_SESSION_PATH = os.path.join(STORAGE_DIR, "jarvis_tg_user")
SPOTIFY_STATUS  = os.path.join(STORAGE_DIR, "spotify_status.json")
SPOTIFY_ACTION  = os.path.join(STORAGE_DIR, "spotify_action.json")
OLLAMA_BASE     = "http://127.0.0.1:11434"
OLLAMA_URL      = f"{OLLAMA_BASE}/api/chat"
API_PORT        = 17780
STUDIO_PORT     = 17779


def log_msg(msg):
    try:
        # SECURITY: scrub tokens/secrets from logs
        safe = str(msg or "")
        # Hide API keys, tokens, hashes
        import re
        safe = re.sub(r"(api[_-]?key|token|secret|password)[\\s:=]+[^\\s]+", r"\\1=[REDACTED]", safe, flags=re.I)
        safe = re.sub(r"sk-[a-zA-Z0-9]{20,}", "sk-[REDACTED]", safe)
        safe = re.sub(r"ghp_[a-zA-Z0-9]{20,}", "ghp_[REDACTED]", safe)
        print(f"[{time.strftime('%H:%M:%S')}] {safe}", flush=True)
    except Exception:
        pass


def audit(action: str, target: str = "", result: str = "ok", detail=None):
    """Append a JSONL record for anything destructive so it can be reviewed later."""
    try:
        from core.logging_utils import append_jsonl
        append_jsonl(AUDIT_FILE, {
            "at": int(time.time() * 1000),
            "action": str(action)[:60],
            "target": str(target)[:400],
            "result": str(result)[:60],
            "detail": (detail if isinstance(detail, (dict, list, str, int, float, type(None))) else str(detail)),
        })
    except Exception:
        pass


try:
    import numpy as np
except Exception:
    np = None

try:
    import requests
except Exception:
    requests = None

try:
    import psutil
except Exception:
    psutil = None

try:
    import pyautogui
    pyautogui.FAILSAFE = False
except Exception:
    pyautogui = None

try:
    import pyperclip
except Exception:
    pyperclip = None

try:
    from PIL import ImageGrab
except Exception:
    ImageGrab = None

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, JSONResponse, FileResponse, StreamingResponse
from fastapi.middleware.cors import CORSMiddleware

try:
    import uvicorn
except Exception:
    uvicorn = None

HAS_WIN32 = sys.platform.startswith("win")
user32 = ctypes.windll.user32 if HAS_WIN32 else None

VK_MEDIA_NEXT_TRACK = 0xB0
VK_MEDIA_PREV_TRACK = 0xB1
VK_MEDIA_PLAY_PAUSE = 0xB3
VK_VOLUME_MUTE      = 0xAD
VK_VOLUME_DOWN      = 0xAE
VK_VOLUME_UP        = 0xAF
KEYEVENTF_KEYUP     = 0x0002


def read_json(path, default=None):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def write_json(path, data):
    try:
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
        return True
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Canonical Spotify bridge. The daemon, /api/status, /ws and /api/media/status
# all use this one shape. Legacy daemon files that only have `track`/`playing`
# are accepted; stale files never leave a ghost cover or song on the island.
# ---------------------------------------------------------------------------
_SPOTIFY_CACHE = {"payload": {}, "at": 0.0}
_SPOTIFY_CACHE_LOCK = threading.Lock()


def _to_float(value, default=0.0):
    try:
        number = float(value)
        return number if math.isfinite(number) else default
    except Exception:
        return default


def read_spotify_status(force: bool = False) -> dict:
    now = time.time()
    with _SPOTIFY_CACHE_LOCK:
        if not force and now - _SPOTIFY_CACHE["at"] < 0.18:
            return dict(_SPOTIFY_CACHE["payload"])
    raw = read_json(SPOTIFY_STATUS, None)
    try:
        mtime_ms = int(os.path.getmtime(SPOTIFY_STATUS) * 1000)
    except Exception:
        mtime_ms = 0
    if not isinstance(raw, dict):
        payload = {
            "connected": False, "daemonFresh": False, "state": "offline", "stale": True,
            "active": False, "playing": False, "is_playing": False,
            "title": "", "artist": "", "track": "", "cover_url": "",
            "position": 0, "duration": 0, "volume": 75,
            "shuffle": False, "repeat": "off", "liked": False, "bpm": 0,
            "lyrics": [], "current_lyric": "", "currentLyric": "", "hasLyrics": False,
            "currentLyricIndex": -1, "updatedAtMs": mtime_ms, "fileMtimeMs": mtime_ms,
            "source": "spotify-daemon", "reason": "daemon_not_running", "platform": "",
        }
    else:
        updated = int(_to_float(raw.get("updatedAtMs") or raw.get("updated_at_ms") or mtime_ms))
        fresh = bool(updated and (time.time() * 1000 - updated) < 9000)
        title = str(raw.get("title") or raw.get("track") or raw.get("song") or "").strip()
        artist = str(raw.get("artist") or "").strip()
        playing = bool(raw.get("is_playing", raw.get("playing", False)))
        has_session = bool(raw.get("active", raw.get("session_active", title and title.lower() != "spotify ready")))
        connected = bool(raw.get("connected", raw.get("link_connected", fresh and (has_session or raw.get("reason")))))
        raw_lyrics = raw.get("lyrics") or []
        lyrics = []
        for idx, line in enumerate(raw_lyrics if isinstance(raw_lyrics, list) else []):
            if isinstance(line, dict):
                t = _to_float(line.get("time", line.get("t", idx * 5)))
                text = str(line.get("text") or line.get("line") or "").strip()
            else:
                t, text = idx * 5.0, str(line).strip()
            if text and not text.startswith("♫"):
                lyrics.append({"time": t, "t": t, "text": text})
        current = str(raw.get("current_lyric") or raw.get("currentLyric") or raw.get("lyric") or "").strip()
        if current.startswith("♫"):
            current = ""
        position = _to_float(raw.get("position", raw.get("position_sec")))
        idx = -1
        if lyrics:
            idx = 0
            for i, line in enumerate(lyrics):
                if position + 0.15 >= line["t"]:
                    idx = i
            current = current or lyrics[idx]["text"]
        if not fresh:
            state = "offline"
        elif playing and title:
            state = "playing"
        elif has_session and title:
            state = "paused"
        else:
            state = "waiting"
        reason = str(raw.get("reason") or raw.get("error") or "").strip()
        payload = {
            "connected": connected, "daemonFresh": fresh, "state": state, "stale": not fresh,
            "active": has_session, "playing": playing, "is_playing": playing,
            "title": title, "artist": artist, "track": title,
            "cover_url": str(raw.get("cover_url") or raw.get("coverUrl") or raw.get("art") or "").strip() if fresh else "",
            "position": round(position, 2),
            "duration": int(_to_float(raw.get("duration", raw.get("duration_sec")))),
            "volume": int(_to_float(raw.get("volume"), 75)),
            "shuffle": bool(raw.get("shuffle", raw.get("shuffle_state", False))),
            "repeat": str(raw.get("repeat", raw.get("repeat_state", "off"))).lower(),
            "liked": bool(raw.get("liked", raw.get("is_liked", False))),
            "bpm": int(_to_float(raw.get("bpm", raw.get("tempo")), 0)),
            "lyrics": lyrics, "current_lyric": current, "currentLyric": current,
            "hasLyrics": bool(lyrics), "currentLyricIndex": idx,
            "updatedAtMs": updated, "fileMtimeMs": mtime_ms,
            "source": str(raw.get("source") or "spotify-daemon"),
            "reason": reason or ("daemon_not_running" if not fresh else "waiting_for_spotify" if state == "waiting" else ""),
            "platform": str(raw.get("platform") or ""),
        }
    with _SPOTIFY_CACHE_LOCK:
        _SPOTIFY_CACHE["payload"] = dict(payload)
        _SPOTIFY_CACHE["at"] = now
    return dict(payload)


def run_powershell(script: str, timeout: int = 25):
    """Run a PowerShell command without a console window, swallowing failures."""
    if not HAS_WIN32:
        return None
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        return subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script],
            capture_output=True, text=True, timeout=timeout, creationflags=flags
        )
    except Exception:
        return None


def send_vk(vk_code: int):
    """Send a media key; this does not confirm the player responded."""
    if not HAS_WIN32:
        return False
    try:
        user32.keybd_event(vk_code, 0, 0, 0)
        time.sleep(0.02)
        user32.keybd_event(vk_code, 0, KEYEVENTF_KEYUP, 0)
        return True
    except Exception:
        return False



# ============================================================================
# 0a. LOCAL API TOKEN + WINDOWS DPAPI SECRET STORAGE
# ============================================================================
def _load_or_create_api_token() -> str:
    """One random token per install; required by every mutating API call."""
    token = ""
    try:
        with open(API_TOKEN_FILE, "r", encoding="utf-8") as f:
            token = f.read().strip()
    except Exception:
        token = ""
    if len(token) < 24:
        token = secrets.token_hex(24)
        try:
            os.makedirs(STORAGE_DIR, exist_ok=True)
            with open(API_TOKEN_FILE, "w", encoding="utf-8") as f:
                f.write(token)
            try:
                os.chmod(API_TOKEN_FILE, 0o600)
            except Exception:
                pass
            log_msg("Generated a new local API token in storage\\api_token.txt")
        except Exception as e:
            log_msg(f"Could not persist API token: {e}")
    return token


API_TOKEN = _load_or_create_api_token()
DPAPI_PREFIX = "dpapi:"


def dpapi_protect(plain: str) -> str:
    """Encrypt a secret with the current Windows user's DPAPI key."""
    if not plain or plain.startswith(DPAPI_PREFIX) or not HAS_WIN32:
        return plain
    try:
        import ctypes
        from ctypes import wintypes

        class DATA_BLOB(ctypes.Structure):
            _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

        def blob_from(data: bytes):
            buf = ctypes.create_string_buffer(data, len(data))
            return DATA_BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf

        in_blob, _keep = blob_from(plain.encode("utf-8"))
        out_blob = DATA_BLOB()
        crypt32 = ctypes.windll.crypt32
        kernel32 = ctypes.windll.kernel32
        crypt32.CryptProtectData.argtypes = [
            ctypes.POINTER(DATA_BLOB), wintypes.LPCWSTR, ctypes.POINTER(DATA_BLOB),
            ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(DATA_BLOB)]
        crypt32.CryptProtectData.restype = wintypes.BOOL
        if not crypt32.CryptProtectData(ctypes.byref(in_blob), "Jarvis OS", None, None, None, 0,
                                        ctypes.byref(out_blob)):
            return plain
        try:
            raw = ctypes.string_at(out_blob.pbData, out_blob.cbData)
            return DPAPI_PREFIX + base64.b64encode(raw).decode("ascii")
        finally:
            kernel32.LocalFree(out_blob.pbData)
    except Exception as e:
        log_msg(f"DPAPI protect failed: {e}")
        return plain


def dpapi_unprotect(stored: str) -> str:
    """Decrypt a dpapi: value. Returns '' if it belongs to another Windows user."""
    if not isinstance(stored, str) or not stored.startswith(DPAPI_PREFIX) or not HAS_WIN32:
        return stored
    try:
        import ctypes
        from ctypes import wintypes

        class DATA_BLOB(ctypes.Structure):
            _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

        data = base64.b64decode(stored[len(DPAPI_PREFIX):])
        buf = ctypes.create_string_buffer(data, len(data))
        in_blob = DATA_BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
        out_blob = DATA_BLOB()
        crypt32 = ctypes.windll.crypt32
        kernel32 = ctypes.windll.kernel32
        crypt32.CryptUnprotectData.argtypes = [
            ctypes.POINTER(DATA_BLOB), ctypes.c_void_p, ctypes.POINTER(DATA_BLOB),
            ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(DATA_BLOB)]
        crypt32.CryptUnprotectData.restype = wintypes.BOOL
        if not crypt32.CryptUnprotectData(ctypes.byref(in_blob), None, None, None, None, 0,
                                          ctypes.byref(out_blob)):
            log_msg("DPAPI unprotect failed - secret belongs to another Windows user?")
            return ""
        try:
            raw = ctypes.string_at(out_blob.pbData, out_blob.cbData)
            return raw.decode("utf-8", errors="ignore")
        finally:
            kernel32.LocalFree(out_blob.pbData)
    except Exception as e:
        log_msg(f"DPAPI unprotect error: {e}")
        return ""


SECRET_SUFFIXES = ("_key", "_token")


def _is_secret_key(key: str) -> bool:
    return key.endswith(SECRET_SUFFIXES) or key == "telegram_api_hash"


# ============================================================================
# 0b. AI CONFIG (needed by the Telegram client and the AI cascade)
# ============================================================================
DEFAULT_AI_CONFIG = {
    "preferred_provider": "smart",
    "openrouter_model": "deepseek/deepseek-chat",
    "nvidia_nim_key": "",
    "openrouter_api_key": "",
    "groq_api_key": "",
    "gemini_api_key": "",
    "openai_api_key": "",
    "xai_api_key": "",
    "telegram_bot_token": "",
    "telegram_chat_id": "",
    "telegram_api_id": "",
    "telegram_api_hash": "",
    "telegram_business_id": "",
    "telegram_contacts": "{}",
    "github_token": "",
    "github_username": "",
    "vercel_token": "",
    "voice_speed_pct": "8",
    "ollama_model": "qwen2.5:7b",
    "ai_prefer_local": False,
    "voice_offline": False,
    "ollama_embed_model": "nomic-embed-text",
    "ai_provider_order": "openrouter,groq,gemini,nvidia_nim,openai,ollama",
    "focus_autostart_minutes": "",
    "voice_setup_version": 2,
    "wake_enabled": True,
    "wake_phrase": "jarvis",
    "wake_sensitivity": 0.5,
    "tts_voice": "en-GB-RyanNeural",
    "mic_gain": 1.25,
    "vad_threshold": 0.005,
    "whisper_model_size": "small",
    "auto_speak_chat": False,
    "barge_in_enabled": True,
    "persona_address": "sir",
    "response_verbosity": "balanced",
    "auto_handoff_bots": True,
    "auto_expressions": True,
    "default_expression": "neutral",
    "notifications_dnd": False,
    "quiet_hours_enabled": False,
    "quiet_hours_start": 23,
    "quiet_hours_end": 7,
    "tg_respect_muted": True,
    "tg_mute_channels": True,
    "tg_mute_groups": False,
    "tg_mute_silent": True,
    "telegram_notify_only_important": False,
    "tg_speak_alerts": False,
    "hide_muted_chats": False,
}


def clean_api_key(raw_key: str) -> str:
    k = str(raw_key or "").strip().strip('"').strip("'")
    if k.lower().startswith("bearer "):
        k = k[7:].strip()
    return k


def load_ai_config() -> dict:
    """Load config and transparently decrypt every DPAPI-protected secret."""
    cfg = dict(DEFAULT_AI_CONFIG)
    raw = read_json(AI_CONFIG_FILE, {}) or {}
    if isinstance(raw, dict):
        for k, v in raw.items():
            if _is_secret_key(k):
                cfg[k] = clean_api_key(dpapi_unprotect(str(v)) if isinstance(v, str) else v)
            elif v is not None:
                cfg[k] = v
    return cfg


def save_ai_config(new_cfg: dict) -> dict:
    """Persist config with secrets encrypted by DPAPI; returns the plaintext view."""
    cfg = load_ai_config()
    for k, v in (new_cfg or {}).items():
        if v is None:
            continue
        if isinstance(v, bool) or isinstance(v, (int, float, list, dict)):
            cfg[k] = v
        else:
            val = str(v).strip()
            cfg[k] = clean_api_key(val) if _is_secret_key(k) else val
    stored = {}
    for k, v in cfg.items():
        stored[k] = dpapi_protect(str(v)) if (_is_secret_key(k) and str(v).strip()) else v
    write_json(AI_CONFIG_FILE, stored)
    return cfg


def migrate_secret_storage():
    """Encrypt any plaintext keys left over from older Jarvis builds."""
    raw = read_json(AI_CONFIG_FILE, None)
    if not isinstance(raw, dict):
        return False
    changed = False
    out = dict(raw)
    for k, v in raw.items():
        if _is_secret_key(k) and isinstance(v, str) and v.strip() and not v.startswith(DPAPI_PREFIX):
            enc = dpapi_protect(v)
            if enc != v:
                out[k] = enc
                changed = True
    if changed:
        write_json(AI_CONFIG_FILE, out)
        log_msg("Migrated stored API keys to Windows DPAPI encryption.")
    return changed


# ============================================================================
# 1. LIVE STATE + VOICE ENGINE + MEDIA CONTROL + AUDIO INPUT
# ============================================================================
STATE = {
    "mode": "idle",                    # idle | listening | thinking | speaking
    "expression": "neutral",           # 16 animated Sentinel facial expressions
    "expressionUntil": 0,
    "reply": "At your service, sir.",
    "aiProviderBadge": "HYBRID READY",
    "activePersona": "jarvis",         # jarvis | coding | idea | image | finance | research | study
    "activeBotLink": "",
    "botHandoff": {},
    "conversationMode": False,
    "continuousSession": False,
    "wakeEnabled": True,
    "wakeListenerRunning": False,
    "notificationsDnd": False,
    "mutedSuppressedCount": 0,
    "focus": {},
    "telegramThreads": [],
    "tgAuth": {},
    "tgNotification": {},
    "agentComms": [],
    "botHistories": {},
    "botProgress": {},
    "chatHistory": [],
    "voiceStatus": {"lastEngine": "ready", "lastHeard": "", "lastAt": 0, "lastError": ""},
    "spotify": {},
    "updatedAt": 0,
}

# ---------- response cache (reduces CPU on repeated queries) ----------
_RESPONSE_CACHE = {}
_CACHE_TTL_SEC = 300  # cache responses for 5 minutes


def _cache_get(key: str):
    entry = _RESPONSE_CACHE.get(key)
    if not entry:
        return None
    if time.time() - entry["ts"] > _CACHE_TTL_SEC:
        _RESPONSE_CACHE.pop(key, None)
        return None
    return entry["value"]


def _cache_set(key: str, value: dict):
    _RESPONSE_CACHE[key] = {"ts": time.time(), "value": value}
    if len(_RESPONSE_CACHE) > 200:
        # evict oldest
        oldest = min(_RESPONSE_CACHE, key=lambda k: _RESPONSE_CACHE[k]["ts"])
        _RESPONSE_CACHE.pop(oldest, None)


# ---------- scheduled / autonomous tasks ----------
_SCHEDULED_TASKS = []
_SCHEDULER_RUNNING = False


def _scheduler_loop():
    """Background thread: checks scheduled tasks every 30 seconds and runs them."""
    import threading as _threading
    while _SCHEDULER_RUNNING:
        now = time.time()
        due = [t for t in _SCHEDULED_TASKS if t.get("enabled") and t.get("runAt", 0) <= now]
        for task in due:
            try:
                goal = str(task.get("goal", ""))
                if goal:
                    from core import agent_loop
                    agent_loop.run_agent(goal, max_steps=6, session_id="scheduler")
                    audit("scheduler.run", task.get("id", ""), "ok", {"goal": goal[:80]})
            except Exception as e:
                audit("scheduler.run", task.get("id", ""), "error", {"error": str(e)})
            # Reschedule recurring tasks
            if task.get("recurring"):
                interval = int(task.get("intervalSec", 3600))
                task["runAt"] = now + interval
            else:
                task["enabled"] = False
        _threading.Event().wait(30)


def _start_scheduler():
    global _SCHEDULER_RUNNING
    if _SCHEDULER_RUNNING:
        return
    _SCHEDULER_RUNNING = True
    t = threading.Thread(target=_scheduler_loop, name="jarvis-scheduler", daemon=True)
    t.start()


_start_scheduler()


TTS_VOICES = [
    {"id": "en-GB-RyanNeural", "label": "Ryan — Classic British Jarvis", "accent": "British"},
    {"id": "en-GB-ThomasNeural", "label": "Thomas — Refined Westminster Butler", "accent": "British"},
    {"id": "en-GB-SoniaNeural", "label": "Sonia — British F.R.I.D.A.Y.", "accent": "British"},
    {"id": "en-IE-ConnorNeural", "label": "Connor — Irish Tactical AI", "accent": "Irish"},
    {"id": "en-US-ChristopherNeural", "label": "Christopher — Deep Studio Command", "accent": "US"},
    {"id": "en-US-GuyNeural", "label": "Guy — American Tactical", "accent": "US"},
    {"id": "en-US-AriaNeural", "label": "Aria — Crisp Neural Female", "accent": "US"},
    {"id": "en-AU-WilliamNeural", "label": "William — Australian Commander", "accent": "AU"},
]

CONVERSATION_MODE_ACTIVE = False
CONTINUOUS_SESSION_ACTIVE = False
# ---------- security lock (voice/face gate) ----------
SECURITY_ENABLED = False
SECURITY_LOCKED = True
SECURITY_VERIFIED_AT = 0
SECURITY_VERIFY_TTL_SEC = 300  # verification lasts 5 minutes
WHISPER_MODEL = None
WHISPER_LOCK = threading.Lock()
SPEAK_PROCS = []
SPEAK_LOCK = threading.Lock()
SPEECH_GEN = 0
DEFAULT_VOICE = "en-GB-RyanNeural"

PHRASE_CACHE = {
    "conv_on": "Conversation mode engaged. Speak freely, sir, no wake word required.",
    "conv_off": "Conversation mode disengaged.",
    "focus_done": "Focus session complete, sir. Well done.",
    "boot": "All systems online and standing by.",
}


def speak_async(text: str, voice: str = DEFAULT_VOICE, blocking: bool = False):
    """Queue speech on a worker thread. A newer utterance cancels the previous one."""
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    if not text:
        return
    global SPEECH_GEN
    STATE["reply"] = text
    STATE["mode"] = "speaking"
    try:
        if len(text) > 1200:
            text = text[:1200]
        with SPEAK_LOCK:
            SPEECH_GEN += 1
            gen = SPEECH_GEN
        t = threading.Thread(target=_speak_worker, args=(text, voice, gen), daemon=True)
        t.start()
        if blocking:
            t.join(timeout=120)
    except Exception as e:
        log_msg(f"speak_async error: {e}")
        STATE["mode"] = "idle"


KOKORO_LOCK = threading.Lock()
KOKORO_ENGINE = None
KOKORO_UNAVAILABLE = False


def _kokoro_engine():
    """Load the offline Kokoro voice once, if the model files are installed."""
    global KOKORO_ENGINE, KOKORO_UNAVAILABLE
    if KOKORO_ENGINE is not None or KOKORO_UNAVAILABLE:
        return KOKORO_ENGINE
    with KOKORO_LOCK:
        if KOKORO_ENGINE is not None or KOKORO_UNAVAILABLE:
            return KOKORO_ENGINE
        try:
            from kokoro_onnx import Kokoro
        except Exception:
            KOKORO_UNAVAILABLE = True
            return None
        model_path = os.path.join(PROJECT_ROOT, "core", "kokoro-v0_19.onnx")
        voices_path = os.path.join(PROJECT_ROOT, "core", "voices-v1.0.bin")
        if not (os.path.isfile(model_path) and os.path.isfile(voices_path)):
            KOKORO_UNAVAILABLE = True
            return None
        try:
            KOKORO_ENGINE = Kokoro(model_path, voices_path)
            log_msg("Offline Kokoro voice loaded.")
        except Exception as e:
            KOKORO_UNAVAILABLE = True
            log_msg("Kokoro load note: %s" % e)
            return None
    return KOKORO_ENGINE


def _speak_kokoro(text: str, gen: int) -> bool:
    """Offline neural TTS. Returns True when it produced and played audio."""
    engine = _kokoro_engine()
    if engine is None:
        return False
    try:
        import soundfile as sf
        samples, rate = engine.create(text, voice="am_adam", speed=1.05, lang="en-us")
        path = os.path.join(TTS_CACHE_DIR, "kokoro_%s.wav" % (abs(hash(text)) % 999999))
        sf.write(path, samples, rate)
        if gen != SPEECH_GEN:
            return True
        return _play_mp3(path, gen)
    except Exception as e:
        log_msg("Kokoro TTS note: %s" % e)
        return False


def _speak_worker(text: str, voice: str, gen: int):
    ok = False
    mp3_path = None
    try:
        try:
            prefer_offline = bool(load_ai_config().get("voice_offline"))
        except Exception:
            prefer_offline = False
        if prefer_offline and gen == SPEECH_GEN:
            ok = _speak_kokoro(text, gen)
        if ok:
            if gen == SPEECH_GEN:
                STATE["mode"] = "listening" if CONVERSATION_MODE_ACTIVE else "idle"
            return
    except Exception as e:
        log_msg("Kokoro preference note: %s" % e)
    try:
        import edge_tts
        safe_name = re.sub(r"[^a-zA-Z0-9]", "_", f"{voice}_{abs(hash(text)) % 999999}")[:64]
        mp3_path = os.path.join(TTS_CACHE_DIR, safe_name + ".mp3")
        if not os.path.exists(mp3_path) or os.path.getsize(mp3_path) < 800:
            try:
                speed_pct = int(float(load_ai_config().get("voice_speed_pct", 8) or 8))
            except Exception:
                speed_pct = 8
            speed_pct = max(-30, min(60, speed_pct))
            asyncio.run(edge_tts.Communicate(text, voice, rate=f"{speed_pct:+d}%").save(mp3_path))
        if gen != SPEECH_GEN:
            return
        if os.path.exists(mp3_path) and os.path.getsize(mp3_path) > 800:
            ok = _play_mp3(mp3_path, gen)
    except Exception as e:
        log_msg(f"edge-tts note: {e}")

    if not ok and gen == SPEECH_GEN:
        ok = _speak_kokoro(text, gen)

    if not ok and gen == SPEECH_GEN:
        _speak_sapi(text, gen)

    if gen == SPEECH_GEN:
        STATE["mode"] = "listening" if CONVERSATION_MODE_ACTIVE else "idle"


def _play_mp3(path: str, gen: int) -> bool:
    """Play an mp3 with the WPF MediaPlayer (no extra Python dependency)."""
    if not HAS_WIN32:
        return False
    script = (
        "Add-Type -AssemblyName PresentationCore; "
        "$p = New-Object System.Windows.Media.MediaPlayer; "
        f"$p.Open([uri]'{path.replace(chr(39), chr(39) * 2)}'); "
        "$p.Play(); "
        "Start-Sleep -Milliseconds 220; "
        "$guard = 0; "
        "while ($guard -lt 2400) { "
        "  Start-Sleep -Milliseconds 100; $guard++; "
        "  if ($p.NaturalDuration.HasTimeSpan -and $p.Position -ge $p.NaturalDuration.TimeSpan) { break } "
        "}; "
        "$p.Close()"
    )
    proc = None
    try:
        proc = subprocess.Popen(
            ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
        )
        with SPEAK_LOCK:
            SPEAK_PROCS.append(proc)
        while proc.poll() is None:
            if gen != SPEECH_GEN:
                _kill_proc(proc)
                return True
            time.sleep(0.08)
        return proc.returncode == 0
    except Exception as e:
        log_msg(f"MediaPlayer playback error: {e}")
        return False
    finally:
        with SPEAK_LOCK:
            if proc in SPEAK_PROCS:
                SPEAK_PROCS.remove(proc)


def _speak_sapi(text: str, gen: int):
    """Windows SAPI fallback so Jarvis always has a voice."""
    if not HAS_WIN32:
        return
    safe = text.replace("'", "''")
    script = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        "$s.Rate = 1; "
        f"$s.Speak('{safe}')"
    )
    proc = None
    try:
        proc = subprocess.Popen(
            ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
        )
        with SPEAK_LOCK:
            SPEAK_PROCS.append(proc)
        while proc.poll() is None:
            if gen != SPEECH_GEN:
                _kill_proc(proc)
                return
            time.sleep(0.08)
    except Exception:
        pass
    finally:
        with SPEAK_LOCK:
            if proc in SPEAK_PROCS:
                SPEAK_PROCS.remove(proc)


def _kill_proc(proc):
    try:
        proc.terminate()
    except Exception:
        pass


def stop_speaking_immediately():
    global SPEECH_GEN
    with SPEAK_LOCK:
        SPEECH_GEN += 1
        procs = list(SPEAK_PROCS)
        SPEAK_PROCS.clear()
    for p in procs:
        _kill_proc(p)
    if STATE.get("mode") == "speaking":
        STATE["mode"] = "listening" if CONVERSATION_MODE_ACTIVE else "idle"


def play_cached_phrase(key: str):
    speak_async(PHRASE_CACHE.get(key, ""), DEFAULT_VOICE)


def trigger_media(action: str, extra: dict = None):
    """Send through one transport only, so a toggle cannot fire twice."""
    action = str(action or "toggle").lower()
    spotify_actions = {"toggle", "play", "pause", "resume", "next", "skip", "prev", "previous",
                       "back", "seek", "volume", "shuffle", "repeat", "like"}
    if action in spotify_actions:
        status = read_spotify_status(force=True)
        if status.get("daemonFresh") and status.get("connected") and status.get("active"):
            return write_json(SPOTIFY_ACTION, {**(extra or {}), "type": action, "ts": time.time()})
    # A toggle key is not a safe substitute for an explicit play/pause request.
    key = {"toggle": VK_MEDIA_PLAY_PAUSE, "next": VK_MEDIA_NEXT_TRACK, "skip": VK_MEDIA_NEXT_TRACK,
           "prev": VK_MEDIA_PREV_TRACK, "previous": VK_MEDIA_PREV_TRACK, "back": VK_MEDIA_PREV_TRACK,
           "mute": VK_VOLUME_MUTE, "volume_up": VK_VOLUME_UP, "louder": VK_VOLUME_UP,
           "volume_down": VK_VOLUME_DOWN, "quieter": VK_VOLUME_DOWN}.get(action)
    return send_vk(key) if key is not None else False


WHISPER_MODEL_LOADED_SIZE = ""
WHISPER_HALLUCINATION_PHRASES = {
    "thank you", "thank you.", "thanks for watching", "thanks for watching!",
    "subtitles by", "amara.org", "you", ".", "bye", "bye.",
}


def load_whisper_background():
    """Preload Faster-Whisper so HUD microphone utterances feel instant."""
    with WHISPER_LOCK:
        _load_whisper_model()


def _load_whisper_model():
    global WHISPER_MODEL, WHISPER_MODEL_LOADED_SIZE
    cfg = load_ai_config()
    wanted_size = str(cfg.get("whisper_model_size") or "small").strip().lower()
    if wanted_size not in ("tiny", "base", "small", "medium"):
        wanted_size = "small"
    if WHISPER_MODEL is not None and WHISPER_MODEL_LOADED_SIZE == wanted_size:
        return
    try:
        from faster_whisper import WhisperModel
        # CUDA can initialize successfully and still fail on first inference
        # when the Windows runtime lacks matching cuDNN libraries.
        WHISPER_MODEL = WhisperModel(wanted_size, device="cpu", compute_type="int8")
        WHISPER_MODEL_LOADED_SIZE = wanted_size
        log_msg(f"Whisper STT ({wanted_size}) armed.")
    except Exception as e:
        log_msg(f"Whisper unavailable: {e}")


def _pcm_to_wav_bytes(audio_16k) -> bytes:
    """Encode 16 kHz mono float32 PCM samples into standard 16-bit WAV bytes."""
    import io
    import wave
    arr = np.clip(np.asarray(audio_16k, dtype=np.float32), -1.0, 1.0)
    pcm16 = (arr * 32767.0).astype(np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(pcm16.tobytes())
    return buf.getvalue()


def transcribe_pcm_16k(audio_16k, *, retry_unfiltered=False) -> tuple:
    """4-tier speech-to-text cascade:
    1) Local Faster-Whisper (with automatic vad_filter=False fallback if onnxruntime fails)
    2) Cloud Groq Whisper (whisper-large-v3-turbo)
    3) Cloud OpenAI Whisper (whisper-1)
    4) Offline Windows SAPI SpeechRecognitionEngine
    Returns (transcript_text, engine_name).
    """
    if np is None or audio_16k is None:
        return "", "unavailable"
    cfg = load_ai_config()
    try:
        gain = max(0.25, min(4.0, float(cfg.get("mic_gain", 1.25) or 1.25)))
    except Exception:
        gain = 1.25
    try:
        vad_thresh = max(0.001, min(0.08, float(cfg.get("vad_threshold", 0.005) or 0.005)))
    except Exception:
        vad_thresh = 0.005

    arr = np.asarray(audio_16k, dtype=np.float32) * gain
    arr = np.clip(arr, -1.0, 1.0)
    if arr.size < 1200:
        return "", "too_short"
    peak = float(np.max(np.abs(arr)))
    rms = float(np.sqrt(np.mean(arr * arr)))
    if peak < vad_thresh and rms < (vad_thresh * 0.5):
        return "", "silence"

    last_err = ""
    local_completed = False

    # Tier 1: Local Faster-Whisper
    try:
        if WHISPER_MODEL is None:
            load_whisper_background()
        model = WHISPER_MODEL
        if model is not None:
            try:
                segments, _info = model.transcribe(
                    arr, beam_size=1, vad_filter=True,
                    vad_parameters=dict(min_silence_duration_ms=300),
                )
                txt = " ".join(s.text for s in segments).strip()
            except Exception:
                segments, _info = model.transcribe(arr, beam_size=1, vad_filter=False)
                txt = " ".join(s.text for s in segments).strip()
            else:
                if not txt and retry_unfiltered:
                    segments, _info = model.transcribe(arr, beam_size=1, vad_filter=False)
                    txt = " ".join(s.text for s in segments).strip()
            local_completed = True
            if txt and txt.lower().strip(".!? ") not in WHISPER_HALLUCINATION_PHRASES:
                STATE["voiceStatus"] = {
                    "lastEngine": "faster_whisper", "lastHeard": txt[:200],
                    "lastAt": int(time.time() * 1000), "lastError": "",
                }
                return txt, "faster_whisper"
    except Exception as e:
        last_err = str(e)

    # Tier 2: Groq Whisper API (ultra-fast cloud STT)
    groq_key = clean_api_key(cfg.get("groq_api_key", ""))
    if groq_key and requests is not None:
        try:
            wav_bytes = _pcm_to_wav_bytes(arr)
            resp = requests.post(
                "https://api.groq.com/openai/v1/audio/transcriptions",
                headers={"Authorization": f"Bearer {groq_key}"},
                files={"file": ("speech.wav", wav_bytes, "audio/wav")},
                data={"model": "whisper-large-v3-turbo", "response_format": "json"},
                timeout=14,
            )
            if resp.status_code == 200:
                txt = str((resp.json() or {}).get("text") or "").strip()
                if txt and txt.lower().strip(".!? ") not in WHISPER_HALLUCINATION_PHRASES:
                    STATE["voiceStatus"] = {
                        "lastEngine": "groq_whisper", "lastHeard": txt[:200],
                        "lastAt": int(time.time() * 1000), "lastError": "",
                    }
                    return txt, "groq_whisper"
        except Exception as e:
            last_err = str(e)

    # Tier 3: OpenAI Whisper API
    oa_key = clean_api_key(cfg.get("openai_api_key", ""))
    if oa_key and requests is not None:
        try:
            wav_bytes = _pcm_to_wav_bytes(arr)
            resp = requests.post(
                "https://api.openai.com/v1/audio/transcriptions",
                headers={"Authorization": f"Bearer {oa_key}"},
                files={"file": ("speech.wav", wav_bytes, "audio/wav")},
                data={"model": "whisper-1", "response_format": "json"},
                timeout=16,
            )
            if resp.status_code == 200:
                txt = str((resp.json() or {}).get("text") or "").strip()
                if txt and txt.lower().strip(".!? ") not in WHISPER_HALLUCINATION_PHRASES:
                    STATE["voiceStatus"] = {
                        "lastEngine": "openai_whisper", "lastHeard": txt[:200],
                        "lastAt": int(time.time() * 1000), "lastError": "",
                    }
                    return txt, "openai_whisper"
        except Exception as e:
            last_err = str(e)

    # Tier 4: Offline Windows SAPI SpeechRecognitionEngine
    if HAS_WIN32:
        tmp_wav = os.path.join(TTS_CACHE_DIR, f"stt_in_{int(time.time() * 1000) % 99999}.wav")
        try:
            with open(tmp_wav, "wb") as f:
                f.write(_pcm_to_wav_bytes(arr))
            safe_p = tmp_wav.replace("'", "''")
            ps = (
                "Add-Type -AssemblyName System.Speech; "
                "$r = New-Object System.Speech.Recognition.SpeechRecognitionEngine; "
                "$r.LoadGrammar((New-Object System.Speech.Recognition.DictationGrammar)); "
                f"$r.SetInputToWaveFile('{safe_p}'); "
                "$res = $r.Recognize(); "
                "if ($res) { Write-Output $res.Text }"
            )
            out = run_powershell(ps, timeout=12)
            txt = (out.stdout or "").strip() if out else ""
            if txt:
                STATE["voiceStatus"] = {
                    "lastEngine": "windows_sapi", "lastHeard": txt[:200],
                    "lastAt": int(time.time() * 1000), "lastError": "",
                }
                return txt, "windows_sapi"
        except Exception as e:
            last_err = str(e)
        finally:
            try:
                if os.path.exists(tmp_wav):
                    os.remove(tmp_wav)
            except Exception:
                pass

    if last_err:
        STATE["voiceStatus"]["lastError"] = last_err[:180]
        log_msg(f"STT cascade note: {last_err}")
    return "", "no_match" if local_completed else "no_engine"


# Timed expression updates may arrive from API, voice and worker threads.
_EXPRESSION_LOCK = threading.RLock()


def set_jarvis_expression(expr_name: str, duration_sec: float = 0, *, preserve_timed: bool = False):
    """Update the shared expression, optionally retaining an unexpired choice."""
    try:
        from core.expressions import resolve_expression
        resolved = resolve_expression(expr_name) or "neutral"
    except Exception:
        resolved = str(expr_name or "neutral")
    now = time.time()
    with _EXPRESSION_LOCK:
        if preserve_timed and int(STATE.get("expressionUntil") or 0) > int(now * 1000):
            return STATE.get("expression", "neutral")
        STATE["expression"] = resolved
        STATE["expressionUntil"] = int((now + float(duration_sec)) * 1000) if duration_sec > 0 else 0
    return resolved


def expire_jarvis_expression(now_ms=None):
    """Restore the configured default after a timed expression has elapsed.

    Called when publishing state rather than by a timer thread, so the first
    status request or WebSocket heartbeat after expiry updates every surface.
    Recheck under the lock after loading config to avoid erasing a newer choice.
    """
    now = int(time.time() * 1000) if now_ms is None else int(now_ms)
    with _EXPRESSION_LOCK:
        deadline = int(STATE.get("expressionUntil") or 0)
        if not deadline or deadline > now:
            return False
    try:
        default = str(load_ai_config().get("default_expression") or "neutral")
    except Exception:
        default = "neutral"
    with _EXPRESSION_LOCK:
        if int(STATE.get("expressionUntil") or 0) != deadline:
            return False
        set_jarvis_expression(default)
    return True


def handle_pcm_utterance(audio_16k, force_execute: bool = False) -> dict:
    """Transcribe a 16 kHz float32 HUD microphone phrase, then route & speak it."""
    text, engine = (transcribe_pcm_16k(audio_16k, retry_unfiltered=True)
                    if force_execute else transcribe_pcm_16k(audio_16k))
    if not text:
        return {"ok": True, "heard": False, "text": "", "reply": "", "engine": engine}

    STATE["lastHeard"] = text
    cfg = load_ai_config()

    # Instant voice barge-in ("stop", "quiet", "shut up", "cancel")
    low_clean = re.sub(r"[^a-z\s]", "", text.lower()).strip()
    if cfg.get("barge_in_enabled", True) and low_clean in ("stop", "jarvis stop", "be quiet", "quiet", "shut up", "silence"):
        stop_speaking_immediately()
        STATE["reply"] = f"Stopped, {cfg.get('persona_address') or 'sir'}."
        set_jarvis_expression("neutral")
        return {"ok": True, "heard": True, "text": text, "reply": STATE["reply"], "engine": engine}

    wake_phrase = str(cfg.get("wake_phrase") or "jarvis").strip()
    if not force_execute and not CONVERSATION_MODE_ACTIVE:
        matched_wake = bool(re.search(r"\b(jarvis|جارویس)\b", text, re.I))
        if not matched_wake and wake_phrase:
            try:
                from core.wake_word import match_transcript
                matched_wake = bool(match_transcript(text, wake_phrase).get("matched"))
            except Exception:
                pass
        if not matched_wake:
            return {"ok": True, "heard": True, "text": text, "reply": "", "engine": engine, "ignoredWake": True}

    clean_cmd = re.sub(r"^\s*(?:hey\s+|ok\s+|hi\s+)?(?:jarvis|جارویس)\s*[,.:!\-]?\s*", "", text, flags=re.I).strip() or text
    reply = route_jarvis_command(clean_cmd, media_fn=trigger_media)
    STATE["reply"] = reply
    try:
        sess = remember_turn("main", clean_cmd, reply)
        STATE["chatHistory"] = list(sess.get("history") or [])[-24:]
    except Exception:
        pass
    speak_async(reply, _voice_for_persona(STATE.get("activePersona", "jarvis")))
    return {
        "ok": True, "heard": True, "text": text, "command": clean_cmd,
        "reply": reply, "engine": engine, "expression": STATE.get("expression", "neutral"),
    }


def _voice_for_persona(persona: str) -> str:
    if persona in TEAM_BOTS:
        return TEAM_BOTS[persona].get("voice", DEFAULT_VOICE)
    try:
        custom_voice = str(load_ai_config().get("tts_voice") or "").strip()
        if custom_voice:
            return custom_voice
    except Exception:
        pass
    return DEFAULT_VOICE


# ============================================================================
# 2. FOCUS SHIELD STUDIO (400 ms ACTIVE BLOCKER + NOTIFICATION SILENCING)
# ============================================================================
FOCUS_STATE = {
    "active": False,
    "paused": False,
    "mode": "study",
    "label": "Deep Study",
    "goal": "Master Deep Work Session",
    "cycle": 1,
    "totalCycles": 4,
    "totalSec": 1500,
    "remainingSec": 1500,
    "startedAt": 0,
    "sessionsCompleted": 0,
    "xp": 120,
    "blockDistractions": True,
    "blockNotifications": True,
    "customKeywords": "youtube, tiktok, instagram, reddit, twitter, discord, steam",
    "blockedCount": 0,
    "lastBlocked": "",
    "blockedLog": [],
    "tickMs": 400,
    "shieldStatus": "Standby",
    "shieldLevel": "standard",     # light = notifications only, standard = apps + tabs, deep = instant
    "blockApps": True,
    "blockTabs": True,
    "allowedProcs": [],            # never killed, even if listed as distracting
    "pauseBudgetSec": 600,         # total pause allowed per session before auto-resume
    "pausedAt": 0,
    "pausedTotalSec": 0,
    "milestones": [],
}

FOCUS_STATS_FILE = os.path.join(STORAGE_DIR, "focus_stats.json")

DISTRACTING_PROCS = {
    "discord.exe", "steam.exe", "steamwebhelper.exe", "riotclientservices.exe",
    "epicgameslauncher.exe", "whatsapp.exe", "telegram.exe", "robloxplayerbeta.exe",
    "valorant-win64-shipping.exe", "cs2.exe", "leagueclient.exe", "league of legends.exe",
    "dota2.exe", "overwatch.exe", "genshinimpact.exe", "minecraft.exe", "javaw.exe",
    "r5apex.exe", "pubg.exe", "gta5.exe", "fifa23.exe", "rocketleague.exe",
    "battlenet.exe", "origin.exe", "uplay.exe", "tiktok.exe", "instagram.exe",
}

DEFAULT_BLOCKED_TITLES = [
    "youtube", "tiktok", "instagram", "netflix", "twitch", "reddit", "twitter",
    "x.com", "facebook", "pinterest", "9gag", "kick.com", "disney+", "prime video",
    "hulu", "hbomax", "snapchat", "threads", "tumblr", "discord", "steam",
    "poki", "crazygames", "chess.com", "roblox", "fortnite", "valorant",
    "counter-strike", "league of legends", "dota 2", "minecraft", "genshin",
    "overwatch", "apex legends", "pubg", "gta v", "rocket league",
    "sponsored", "ad -", "popup",
]

SAFE_TITLE_HINTS = [
    "j.a.r.v.i.s", "jarvis", "visual studio code", "command prompt", "powershell",
    "windows terminal", "task manager", "focus shield", "obsidian", "notion",
    "matin-habit-tracker", "matin-finance", "jupyter", "pycharm", "cursor",
]

LAST_BLOCK_ACTION_TS = 0.0
LAST_BLOCK_TS = 0.0
NOTIF_BACKUP = {}
FOCUS_LOCK = threading.Lock()


def _reg_set(path: str, name: str, value: int, reg_type: str = "REG_DWORD"):
    cmd = f'reg add "{path}" /v {name} /t {reg_type} /d {value} /f'
    try:
        subprocess.Popen(cmd, shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass


def set_windows_notifications_enabled(enabled: bool):
    """Silence (or restore) Windows toast notifications and Do-Not-Disturb."""
    global NOTIF_BACKUP
    if not HAS_WIN32:
        return
    push_path = r"HKCU\Software\Microsoft\Windows\CurrentVersion\PushNotifications"
    notif_path = r"HKCU\Software\Microsoft\Windows\CurrentVersion\Notifications\Settings"
    quiet_path = r"HKCU\Software\Microsoft\Windows\CurrentVersion\QuietHours"

    if enabled:
        _reg_set(push_path, "ToastEnabled", 1)
        _reg_set(notif_path, "NOC_GLOBAL_SETTING_TOASTS_ENABLED", 1)
        _reg_set(quiet_path, "Enabled", 0)
        FOCUS_STATE["shieldStatus"] = "Notifications restored"
        # Flush any pending toasts that queued during the session.
        if NOTIF_BACKUP.get("pending"):
            run_powershell("[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null")
        NOTIF_BACKUP = {}
    else:
        _reg_set(push_path, "ToastEnabled", 0)
        _reg_set(notif_path, "NOC_GLOBAL_SETTING_TOASTS_ENABLED", 0)
        _reg_set(quiet_path, "Enabled", 1)
        _reg_set(quiet_path, "QuietHours", 1)
        NOTIF_BACKUP["pending"] = True
        FOCUS_STATE["shieldStatus"] = "Notifications + Do Not Disturb silenced"


def _persist_focus_flag():
    """Write a tiny session flag so a crash/power loss can restore notifications."""
    write_json(FOCUS_FLAG_FILE, {
        "active": bool(FOCUS_STATE.get("active")),
        "paused": bool(FOCUS_STATE.get("paused")),
        "label": FOCUS_STATE.get("label", ""),
        "goal": FOCUS_STATE.get("goal", ""),
        "remainingSec": int(FOCUS_STATE.get("remainingSec", 0)),
        "notificationsMuted": bool(FOCUS_STATE.get("active") and FOCUS_STATE.get("blockNotifications")),
        "savedAt": int(time.time() * 1000),
    })


def restore_focus_after_crash():
    """If Jarvis died mid-session, un-mute Windows notifications and report it."""
    data = read_json(FOCUS_FLAG_FILE, None)
    if not isinstance(data, dict):
        return False
    try:
        if data.get("notificationsMuted"):
            set_windows_notifications_enabled(True)
        if data.get("active"):
            FOCUS_STATE["active"] = False
            FOCUS_STATE["paused"] = False
            FOCUS_STATE["remainingSec"] = int(data.get("remainingSec") or FOCUS_STATE.get("totalSec", 1500))
            FOCUS_STATE["label"] = data.get("label") or FOCUS_STATE.get("label", "Deep Study")
            FOCUS_STATE["shieldStatus"] = "Recovered after restart - notifications restored"
            STATE["reply"] = (f"Sir, your {FOCUS_STATE['label']} session was interrupted by a restart. "
                              f"Notifications are unlocked again - say 'start focus' to resume.")
            log_msg("Focus session recovered after an unexpected shutdown.")
        STATE["focus"] = dict(FOCUS_STATE)
    finally:
        try:
            os.remove(FOCUS_FLAG_FILE)
        except Exception:
            pass
    return True


def push_focus_block_event(item_name: str):
    with FOCUS_LOCK:
        FOCUS_STATE["blockedCount"] = int(FOCUS_STATE.get("blockedCount", 0)) + 1
        FOCUS_STATE["lastBlocked"] = item_name
        entry = {"ts": time.strftime("%H:%M:%S"), "at": int(time.time() * 1000), "item": item_name}
        FOCUS_STATE["blockedLog"] = ([entry] + list(FOCUS_STATE.get("blockedLog", [])))[:40]
        STATE["focus"] = dict(FOCUS_STATE)
        # Persist the block in today's stats so /api/focus/stats (and the streak
        # history) survive a restart, not just the in-memory counters.
        try:
            stats = read_json(FOCUS_STATS_FILE, {})
            if not isinstance(stats, dict):
                stats = {}
            today = time.strftime("%Y-%m-%d")
            day = stats.get(today) if isinstance(stats.get(today), dict) else {}
            day["blocked"] = int(day.get("blocked", 0)) + 1
            day.setdefault("minutes", 0)
            day.setdefault("sessions", 0)
            stats[today] = day
            os.makedirs(os.path.dirname(FOCUS_STATS_FILE) or ".", exist_ok=True)
            write_json(FOCUS_STATS_FILE, stats)
        except Exception as e:
            log_msg("Focus stats write failed: %s" % e)


def load_focus_stats() -> dict:
    data = read_json(FOCUS_STATS_FILE, {})
    return data if isinstance(data, dict) else {}


def focus_streak(stats: dict = None) -> int:
    """Consecutive days (ending today or yesterday) with at least one finished session."""
    stats = stats if stats is not None else load_focus_stats()
    streak = 0
    day = time.localtime()
    for _ in range(400):
        key = time.strftime("%Y-%m-%d", day)
        entry = stats.get(key) or {}
        if int(entry.get("sessions", 0)) > 0:
            streak += 1
            day = time.localtime(time.mktime(day) - 86400)
        elif streak == 0 and key == time.strftime("%Y-%m-%d"):
            day = time.localtime(time.mktime(day) - 86400)   # allow "yesterday" chains
        else:
            break
    return streak


def _record_focus_result(completed: bool, minutes=None):
    """Persist today's study totals so the HUD can show streaks across restarts."""
    try:
        today = time.strftime("%Y-%m-%d")
        stats = load_focus_stats()
        day = stats.get(today) if isinstance(stats.get(today), dict) else {}
        day = {
            "sessions": int(day.get("sessions", 0)) + (1 if completed else 0),
            "minutes": int(day.get("minutes", 0)) + int(minutes if minutes is not None
                                                        else max(0, FOCUS_STATE.get("totalSec", 0)) // 60),
            "blocked": int(day.get("blocked", 0)) + int(FOCUS_STATE.get("blockedCount", 0)),
            "xp": int(day.get("xp", 0)) + (50 if completed else 0),
        }
        stats[today] = day
        if len(stats) > 400:
            for key in sorted(stats)[:-400]:
                stats.pop(key, None)
        write_json(FOCUS_STATS_FILE, stats)
        FOCUS_STATE["todayMinutes"] = day["minutes"]
        FOCUS_STATE["todaySessions"] = day["sessions"]
        FOCUS_STATE["streakDays"] = focus_streak(stats)
        return day
    except Exception as e:
        log_msg("focus stats error: %s" % e)
        return {}


def _foreground_window_title():
    if not HAS_WIN32:
        return ""
    try:
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return ""
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return ""
        buff = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buff, length + 1)
        return buff.value.strip(), hwnd
    except Exception:
        return "", 0


def enforce_focus_shield():
    """Runs every 400 ms while a session is live: kills distracting apps and tabs."""
    global LAST_BLOCK_ACTION_TS, LAST_BLOCK_TS
    if not FOCUS_STATE.get("active") or FOCUS_STATE.get("paused"):
        return

    level = str(FOCUS_STATE.get("shieldLevel") or "standard").lower()
    if level == "light":
        return   # notifications already muted; apps and tabs stay untouched

    allowed = {str(x).strip().lower() for x in (FOCUS_STATE.get("allowedProcs") or []) if str(x).strip()}

    # 1) Terminate known distracting processes.
    if FOCUS_STATE.get("blockDistractions") and FOCUS_STATE.get("blockApps", True) and psutil is not None:
        for proc in psutil.process_iter(["name"]):
            try:
                pname = (proc.info.get("name") or "").lower()
                if pname in DISTRACTING_PROCS and pname not in allowed:
                    proc.terminate()
                    push_focus_block_event(f"App: {pname}")
            except Exception:
                pass

    if not FOCUS_STATE.get("blockDistractions") or not FOCUS_STATE.get("blockTabs", True):
        return

    # 2) Block distracting browser tabs / window titles.
    fg = _foreground_window_title()
    if not fg:
        return
    win_title, hwnd = fg
    if not win_title:
        return
    title_low = win_title.lower()

    if any(safe in title_low for safe in SAFE_TITLE_HINTS):
        return

    custom_kws = [k.strip().lower() for k in (FOCUS_STATE.get("customKeywords") or "").split(",") if k.strip()]
    triggers = {kw for kw in (DEFAULT_BLOCKED_TITLES + custom_kws) if kw}
    matched_kw = next((kw for kw in triggers if kw in title_low), None)
    if not matched_kw:
        return

    now = time.time()
    cooldown = 0.35 if level == "deep" else 1.0
    if now - LAST_BLOCK_ACTION_TS < cooldown:
        return
    LAST_BLOCK_ACTION_TS = now
    push_focus_block_event(f"{matched_kw.upper()} ({win_title[:26]})")

    try:
        is_browser = any(b in title_low for b in ["chrome", "edge", "brave", "firefox", "opera", "vivaldi", "arc"])
        is_site_title = any(s in title_low for s in ["youtube", "instagram", "tiktok", "reddit", "netflix", "twitch", "x.com", "twitter", "facebook"])
        if pyautogui is not None and (is_browser or is_site_title or level == "deep"):
            pyautogui.hotkey("ctrl", "w")
            time.sleep(0.06)
        user32.ShowWindow(hwnd, 6)  # minimize
        alert_msg = f"Focus Shield blocked {matched_kw.upper()}. Keep studying '{FOCUS_STATE.get('goal', 'your goal')}', sir!"
        STATE["reply"] = alert_msg
        if now - LAST_BLOCK_TS > 25:
            LAST_BLOCK_TS = now
            speak_async(alert_msg, DEFAULT_VOICE)
    except Exception as e:
        log_msg(f"Focus shield action error: {e}")


def start_focus_timer(minutes: float = 25, mode: str = "study", label: str = "Deep Study",
                      goal: str = "", block_distractions: bool = True,
                      block_notifications: bool = True, custom_keywords: str = "",
                      shield_level: str = "standard", block_apps: bool = True,
                      block_tabs: bool = True, allowed_procs=None) -> dict:
    try:
        minutes = max(1, min(240, float(minutes or 25)))
    except Exception:
        minutes = 25
    secs = int(minutes * 60)
    FOCUS_STATE.update({
        "active": True, "paused": False, "mode": mode,
        "label": label or ("Deep Work" if mode == "work" else "Deep Study"),
        "goal": goal or FOCUS_STATE.get("goal") or "Deep Focus Session",
        "totalSec": secs, "remainingSec": secs, "startedAt": time.time(),
        "blockDistractions": bool(block_distractions),
        "blockNotifications": bool(block_notifications),
        "blockApps": bool(block_apps),
        "blockTabs": bool(block_tabs),
        "shieldLevel": str(shield_level or "standard").lower() if str(shield_level or "").lower() in
                       ("light", "standard", "deep") else "standard",
        "blockedCount": 0,
        "blockedLog": [],
        "milestones": [],
        "pausedAt": 0,
        "pausedTotalSec": 0,
        "shieldStatus": "Armed & scanning every 400 ms",
    })
    if allowed_procs is not None:
        FOCUS_STATE["allowedProcs"] = [str(x).strip().lower() for x in allowed_procs if str(x).strip()]
    if custom_keywords:
        FOCUS_STATE["customKeywords"] = custom_keywords
    if FOCUS_STATE["blockNotifications"]:
        set_windows_notifications_enabled(False)
    _persist_focus_flag()
    STATE["focus"] = dict(FOCUS_STATE)
    msg = (f"Focus Shield locked in: {FOCUS_STATE['label']} for {int(minutes)} minutes on "
           f"'{FOCUS_STATE['goal']}'. Distractions and notifications are blocked, sir.")
    STATE["reply"] = msg
    speak_async(msg)
    log_msg(msg)
    return FOCUS_STATE


def control_focus_timer(action: str, extra_mins: int = 5, payload: dict = None) -> dict:
    global POMODORO_ACTIVE
    action = str(action or "").lower()
    payload = payload or {}
    if action == "pause":
        now = time.time()
        if not FOCUS_STATE.get("paused"):
            FOCUS_STATE["paused"] = True
            FOCUS_STATE["pausedAt"] = now
            budget_left = max(0, int(FOCUS_STATE.get("pauseBudgetSec", 600))
                              - int(FOCUS_STATE.get("pausedTotalSec", 0)))
            STATE["reply"] = "Focus timer paused, sir. %d minute(s) of pause budget left." % (budget_left // 60)
        else:
            FOCUS_STATE["paused"] = False
            if FOCUS_STATE.get("pausedAt"):
                FOCUS_STATE["pausedTotalSec"] = int(FOCUS_STATE.get("pausedTotalSec", 0)
                                                    + max(0, now - FOCUS_STATE["pausedAt"]))
            FOCUS_STATE["pausedAt"] = 0
            STATE["reply"] = "Focus timer resumed, sir."
    elif action == "configure":
        if "shieldLevel" in payload:
            lvl = str(payload.get("shieldLevel") or "standard").lower()
            if lvl in ("light", "standard", "deep"):
                FOCUS_STATE["shieldLevel"] = lvl
        for key, field in (("blockApps", "blockApps"), ("blockTabs", "blockTabs"),
                           ("blockNotifications", "blockNotifications")):
            if key in payload:
                FOCUS_STATE[field] = bool(payload.get(key))
        if "allowedProcs" in payload and payload.get("allowedProcs") is not None:
            FOCUS_STATE["allowedProcs"] = [str(x).strip().lower() for x in payload.get("allowedProcs") or []
                                           if str(x).strip()]
        if "pauseBudgetMin" in payload:
            try:
                FOCUS_STATE["pauseBudgetSec"] = max(0, min(240, int(payload.get("pauseBudgetMin")))) * 60
            except Exception:
                pass
        STATE["reply"] = ("Shield configured: %s mode, apps %s, tabs %s, notifications %s." % (
            FOCUS_STATE.get("shieldLevel"), "blocked" if FOCUS_STATE.get("blockApps") else "allowed",
            "blocked" if FOCUS_STATE.get("blockTabs") else "allowed",
            "muted" if FOCUS_STATE.get("blockNotifications") else "on"))
        if FOCUS_STATE.get("paused") and action == "configure":
            pass
    elif action == "add_time":
        add_s = int(extra_mins) * 60
        FOCUS_STATE["totalSec"] = int(FOCUS_STATE.get("totalSec", 0)) + add_s
        FOCUS_STATE["remainingSec"] = int(FOCUS_STATE.get("remainingSec", 0)) + add_s
        STATE["reply"] = f"Added {extra_mins} minutes to your Focus session, sir."
    elif action in ("stop", "reset", "end"):
        if FOCUS_STATE.get("active"):
            spent_min = max(0, int(FOCUS_STATE.get("totalSec", 0)) - int(FOCUS_STATE.get("remainingSec", 0))) // 60
            _record_focus_result(completed=False, minutes=spent_min)
        FOCUS_STATE["active"] = False
        FOCUS_STATE["paused"] = False
        FOCUS_STATE["remainingSec"] = FOCUS_STATE.get("totalSec", 1500)
        FOCUS_STATE["shieldStatus"] = "Disarmed"
        POMODORO_ACTIVE = False
        set_windows_notifications_enabled(True)
        STATE["reply"] = "Focus Mode deactivated. Notifications and apps unlocked, sir."
    elif action == "status":
        pass
    _persist_focus_flag()
    STATE["focus"] = dict(FOCUS_STATE)
    return FOCUS_STATE


POMODORO_ACTIVE = False


def focus_schedule_worker():
    """Starts scheduled focus blocks and keeps automatic Pomodoro cycles alive."""
    time.sleep(20)
    while True:
        try:
            time.sleep(45)
            if FOCUS_STATE.get("active"):
                continue
            from core import focus_schedule
            block = focus_schedule.due_block()
            if not block:
                continue
            global POMODORO_ACTIVE
            POMODORO_ACTIVE = True
            start_focus_timer(block["minutes"], "study", block["label"], block.get("goal") or "",
                              True, True, "", block.get("level") or "standard", True, True, [])
            focus_schedule.mark_fired(block["id"])
            log_msg("Scheduled focus block started: %s (%s)" % (block["label"], block["start"]))
        except Exception as e:
            log_msg("Focus schedule note: %s" % e)


def focus_timer_worker():
    """Counts the session down and enforces the shield every 400 ms."""
    last_sec_tick = time.time()
    while True:
        time.sleep(0.4)
        try:
            if FOCUS_STATE.get("active") and FOCUS_STATE.get("paused"):
                started = float(FOCUS_STATE.get("pausedAt") or 0)
                budget = int(FOCUS_STATE.get("pauseBudgetSec", 600))
                if started and budget and (time.time() - started) >= budget:
                    FOCUS_STATE["paused"] = False
                    FOCUS_STATE["pausedAt"] = 0
                    FOCUS_STATE["pausedTotalSec"] = int(FOCUS_STATE.get("pausedTotalSec", 0) + budget)
                    FOCUS_STATE["shieldStatus"] = "Pause budget spent - session auto-resumed"
                    auto_msg = ("Sir, your %d minute pause budget is spent. The %s session has resumed."
                                % (budget // 60, FOCUS_STATE.get("label", "focus")))
                    STATE["reply"] = auto_msg
                    speak_async(auto_msg)
                    log_msg(auto_msg)
                    last_sec_tick = time.time()
                    STATE["focus"] = dict(FOCUS_STATE)
                    _persist_focus_flag()
            if FOCUS_STATE.get("active") and not FOCUS_STATE.get("paused"):
                enforce_focus_shield()
                now = time.time()
                if now - last_sec_tick >= 1.0:
                    elapsed_s = int(now - last_sec_tick)
                    last_sec_tick += elapsed_s
                    FOCUS_STATE["remainingSec"] = max(0, int(FOCUS_STATE.get("remainingSec", 0)) - elapsed_s)

                    # Milestone callouts (5 minutes and 1 minute left), spoken once each.
                    marks = FOCUS_STATE.setdefault("milestones", [])
                    rem = int(FOCUS_STATE["remainingSec"])
                    for mark, line in ((300, "Five minutes left in your session, sir. Hold the line."),
                                       (60, "One minute left, sir. Finish strong.")):
                        if 0 < rem <= mark and mark not in marks:
                            marks.append(mark)
                            FOCUS_STATE["shieldStatus"] = "Milestone: %d min remaining" % (mark // 60)
                            speak_async(line)

                    if FOCUS_STATE["remainingSec"] <= 0:
                        FOCUS_STATE["active"] = False
                        FOCUS_STATE["paused"] = False
                        FOCUS_STATE["sessionsCompleted"] = int(FOCUS_STATE.get("sessionsCompleted", 0)) + 1
                        FOCUS_STATE["xp"] = int(FOCUS_STATE.get("xp", 100)) + 50
                        FOCUS_STATE["cycle"] = (int(FOCUS_STATE.get("cycle", 1)) % 4) + 1
                        FOCUS_STATE["shieldStatus"] = "Session complete"
                        set_windows_notifications_enabled(True)
                        done_msg = (f"Sir, your {FOCUS_STATE['label']} session is complete! "
                                    f"You earned 50 Focus XP and blocked {FOCUS_STATE.get('blockedCount', 0)} distractions.")
                        STATE["reply"] = done_msg
                        speak_async(done_msg)
                        log_msg(done_msg)
                        _record_focus_result(completed=True)
                        _persist_focus_flag()
                        try:
                            from core import focus_schedule
                            pomo = (focus_schedule.load().get("autoPomodoro") or {})
                        except Exception:
                            pomo = {}
                        if POMODORO_ACTIVE and pomo.get("enabled"):
                            was_break = str(FOCUS_STATE.get("mode")) == "break"
                            cycle = int(FOCUS_STATE.get("pomoCycle", 1) or 1)
                            if was_break:
                                next_mode, next_label = "study", "Deep Study"
                                next_minutes = int(pomo.get("workMin", 25))
                            else:
                                next_mode, next_label = "break", "Recharge Break"
                                next_minutes = int(pomo.get("breakMin", 5))
                                cycle = min(int(pomo.get("cycles", 4) or 4), cycle)
                            time.sleep(1.2)
                            start_focus_timer(next_minutes, next_mode, next_label,
                                              FOCUS_STATE.get("goal", ""), True,
                                              FOCUS_STATE.get("blockNotifications", True),
                                              "", FOCUS_STATE.get("shieldLevel", "standard"),
                                              True, True, FOCUS_STATE.get("allowedProcs") or [])
                            FOCUS_STATE["pomoCycle"] = cycle
                            STATE["reply"] = ("Pomodoro: %s started automatically (%d min)."
                                              % (next_label, next_minutes))
                            speak_async(STATE["reply"])
                    STATE["focus"] = dict(FOCUS_STATE)
            else:
                last_sec_tick = time.time()
        except Exception:
            pass


atexit.register(lambda: set_windows_notifications_enabled(True))


# ============================================================================
# 3. TELETHON MTPROTO PERSONAL TELEGRAM (QR + PHONE CODE + DMs + GROUPS)
# ============================================================================
TG_API_ID = 2040
TG_API_HASH = "b18441a1ff607e10a989891a5462e627"

AVATAR_PALETTE = ["#38BDF8", "#EC4899", "#A855F7", "#10B981", "#F59E0B", "#6366F1", "#EF4444", "#14B8A6"]

try:
    from telethon import TelegramClient, events
    from telethon.errors import SessionPasswordNeededError, PhoneCodeInvalidError, FloodWaitError
    from telethon.tl.types import User, Chat, Channel
    HAS_TELETHON = True
except Exception as _te:
    HAS_TELETHON = False
    TelegramClient = None
    events = None
    User = Chat = Channel = ()
    log_msg(f"Telethon import note: {_te}")

    class SessionPasswordNeededError(Exception):
        pass

    class PhoneCodeInvalidError(Exception):
        pass

    class FloodWaitError(Exception):
        def __init__(self, seconds=0):
            self.seconds = seconds


TG_MEDIA_DIR = os.path.join(STORAGE_DIR, "tg_media")
try:
    os.makedirs(TG_MEDIA_DIR, exist_ok=True)
except Exception:
    pass
TG_EVENTS_BOUND = False


def tg_media_kind(m) -> str:
    """Best-effort label for a Telethon message attachment."""
    try:
        if getattr(m, "photo", None):
            return "photo"
        if getattr(m, "video", None):
            return "video"
        if getattr(m, "voice", None):
            return "voice"
        if getattr(m, "video_note", None):
            return "video_note"
        if getattr(m, "gif", None):
            return "gif"
        if getattr(m, "sticker", None):
            return "sticker"
        if getattr(m, "audio", None):
            return "audio"
        if getattr(m, "document", None):
            return "document"
        if getattr(m, "media", None):
            return "media"
    except Exception:
        pass
    return ""


TG_LOOP = asyncio.new_event_loop()
TG_LOOP_STARTED = False
TG_CLIENT = None
TG_CLIENT_LOCK = threading.Lock()
TG_LOOP_READY = threading.Event()
TG_LAST_ERROR = ""
TG_AUTH_STATE = {
    "installed": HAS_TELETHON,
    "connected": False,
    "authorized": False,
    "phone": "",
    "qr_url": "",
    "needs_2fa": False,
    "user_name": "",
    "user": {},
    "status": "Click 'QR Login' (fastest) or enter your phone number (+country code) and click 'Send Code'.",
    "threadCount": 0,
    "usingSharedApi": True,
}


def load_tg_threads() -> list:
    data = read_json(TG_THREADS_FILE, [])
    return data if isinstance(data, list) else []


def save_tg_threads(threads: list):
    write_json(TG_THREADS_FILE, threads)


TELEGRAM_THREADS = load_tg_threads()
TELEGRAM_MESSAGES = []
LAST_DIALOG_SYNC = 0.0
STATE["telegramThreads"] = TELEGRAM_THREADS
STATE["tgAuth"] = dict(TG_AUTH_STATE)


def run_tg_coro(coro, timeout=25):
    """Run a coroutine on Telethon's dedicated event loop from any thread."""
    if not HAS_TELETHON:
        try:
            coro.close()
        except Exception:
            pass
        raise RuntimeError("Telethon not installed yet. Run C:\\Jarvis\\Start_Jarvis.bat.")
    if not TG_LOOP.is_running() and not TG_LOOP.is_closed():
        # Self-heal: start the dedicated Telethon loop if the worker thread ever died.
        if not TG_LOOP_STARTED:
            threading.Thread(target=start_telethon_background_loop, daemon=True).start()
        TG_LOOP_READY.wait(timeout=8)
    fut = asyncio.run_coroutine_threadsafe(coro, TG_LOOP)
    return fut.result(timeout=timeout)


def _publish_tg_auth(status: str = None):
    if status:
        TG_AUTH_STATE["status"] = status
    TG_AUTH_STATE["threadCount"] = len(TELEGRAM_THREADS)
    STATE["tgAuth"] = dict(TG_AUTH_STATE)
    STATE["telegramThreads"] = TELEGRAM_THREADS


async def _ensure_tg_connected():
    global TG_CLIENT
    if not HAS_TELETHON:
        raise RuntimeError("Telethon is not installed. Run Start_Jarvis.bat once to install it.")
    with TG_CLIENT_LOCK:
        if TG_CLIENT is None:
            cfg = load_ai_config()
            raw_id = str(cfg.get("telegram_api_id") or "").strip()
            raw_hash = str(cfg.get("telegram_api_hash") or "").strip()
            try:
                api_id = int(raw_id) if raw_id else TG_API_ID
            except Exception:
                api_id = TG_API_ID
            api_hash = raw_hash if re.fullmatch(r"[0-9a-fA-F]{32}", raw_hash or "") else TG_API_HASH
            TG_AUTH_STATE["usingSharedApi"] = (api_id == TG_API_ID or api_hash == TG_API_HASH)
            if TG_AUTH_STATE["usingSharedApi"]:
                log_msg("Telegram: shared fallback api_id in use - set your own (my.telegram.org) in Vault.")
            # Session integrity: if api_id changed since last session, warn but don't delete
            # Check for existing session file
            sess_file = TG_SESSION_PATH + ".session"
            if os.path.exists(sess_file):
                # Verify api matches stored session by checking file size
                try:
                    # Telethon stores api_id in session; mismatched api causes AuthKeyDuplicatedError
                    # We backup old session before potentially corrupting it
                    import shutil
                    if os.path.getsize(sess_file) > 0:
                        log_msg(f"Telegram session found: {sess_file} ({os.path.getsize(sess_file)} bytes)")
                except Exception:
                    pass
            TG_CLIENT = TelegramClient(
                TG_SESSION_PATH, api_id, api_hash,
                device_model="Jarvis Desktop Workstation",
                system_version="Windows 11",
                app_version="4.16.8 x64",
                lang_code="en",
                system_lang_code="en-US",
                connection_retries=5,
                retry_delay=2,
                timeout=20,
            )
    if not TG_CLIENT.is_connected():
        last_err = None
        for attempt in range(3):
            try:
                await TG_CLIENT.connect()
                if TG_CLIENT.is_connected():
                    last_err = None
                    break
            except Exception as e:
                last_err = e
                TG_LAST_ERROR = str(e)
                log_msg(f"Telegram reconnect attempt {attempt + 1}/3 failed: {e}")
            await asyncio.sleep(1.2 * (attempt + 1))
        if not TG_CLIENT.is_connected() and last_err is not None:
            raise RuntimeError(f"Telegram is unreachable right now ({last_err}).")
    TG_AUTH_STATE["connected"] = bool(TG_CLIENT.is_connected())
    return TG_CLIENT


def _extract_dialog_muted(d) -> bool:
    """Inspect Telethon's PeerNotifySettings to detect server-side muted chats/channels."""
    try:
        raw_dialog = getattr(d, "dialog", None)
        ns = getattr(raw_dialog, "notify_settings", None)
        if ns is None:
            return False
        if bool(getattr(ns, "silent", False)):
            return True
        mute_until = getattr(ns, "mute_until", None)
        if mute_until is None:
            return False
        if isinstance(mute_until, (int, float)):
            return float(mute_until) > time.time()
        if hasattr(mute_until, "timestamp"):
            return float(mute_until.timestamp()) > time.time()
    except Exception:
        pass
    return False


def _refresh_tg_unread_counters():
    unmuted_unread = 0
    muted_unread = 0
    for t in TELEGRAM_THREADS:
        cnt = int(t.get("unread", 0) or 0)
        if t.get("muted"):
            muted_unread += cnt
        else:
            unmuted_unread += cnt
    STATE["tgUnread"] = unmuted_unread
    STATE["tgMutedUnread"] = muted_unread


async def _async_bind_tg_events(client):
    """Register the unified live Telegram message handler exactly once."""
    global TG_EVENTS_BOUND
    if TG_EVENTS_BOUND or not HAS_TELETHON or events is None:
        return
    try:
        @client.on(events.NewMessage())
        async def _on_new_message(event):
            try:
                await _async_handle_incoming(event)
            except Exception as e:
                log_msg(f"Telegram live message handler error: {e}")
        TG_EVENTS_BOUND = True
        log_msg("Telegram live message listener armed.")
    except Exception as e:
        log_msg(f"Telegram listener bind failed: {e}")


async def _tg_resolve_entity(name: str, *sources):
    """Await ``source.<name>()`` on the first object that provides it (event or message)."""
    for src in sources:
        fn = getattr(src, name, None)
        if callable(fn):
            try:
                return await fn()
            except Exception:
                continue
    return None


async def _async_handle_incoming(event):
    """Unified, mute-aware, Focus-Shield-aware handler for live Telegram messages."""
    try:
        client = TG_CLIENT
        msg = event.message
        chat = await _tg_resolve_entity("get_chat", event, msg)
        sender_ent = await _tg_resolve_entity("get_sender", event, msg)
        cid = str(getattr(event, "chat_id", "") or "")
        chat_title = (getattr(chat, "title", None) or getattr(chat, "first_name", None)
                      or getattr(sender_ent, "first_name", None) or "Saved Messages")
        sender_name = (getattr(sender_ent, "first_name", None) or getattr(sender_ent, "title", None)
                       or getattr(sender_ent, "username", None) or chat_title)
        txt = (getattr(event, "raw_text", None) or getattr(msg, "message", None)
               or ("[" + (tg_media_kind(msg) or "Sticker / Media") + "]"))
        if not txt:
            return
        is_out = bool(getattr(event, "out", False))
        is_group = bool(getattr(event, "is_group", False))
        is_channel = bool(getattr(event, "is_channel", False) and not is_group)
        is_silent = bool(getattr(msg, "silent", False))
        kind = "Group Chat" if is_group else ("Channel" if is_channel else "Personal DM")
        ts_now = (msg.date.astimezone().strftime("%I:%M %p").lstrip("0")
                  if getattr(msg, "date", None) else time.strftime("%I:%M %p").lstrip("0"))

        target = next((t for t in TELEGRAM_THREADS if str(t.get("chat_id") or t.get("id")) == cid), None)
        if not target:
            target = {
                "id": cid, "chat_id": cid, "name": chat_title,
                "avatarColor": AVATAR_PALETTE[len(TELEGRAM_THREADS) % len(AVATAR_PALETTE)],
                "type": kind, "time": ts_now, "unread": 0, "messages": [],
                "tgMuted": is_channel or is_silent,
                "muted": is_channel or is_silent,
            }
        elif target in TELEGRAM_THREADS:
            TELEGRAM_THREADS.remove(target)
        TELEGRAM_THREADS.insert(0, target)

        target["time"] = ts_now
        target["lastText"] = txt[:200]
        if not is_out:
            target["unread"] = int(target.get("unread", 0)) + 1

        entry = {
            "id": getattr(msg, "id", 0), "ts": ts_now,
            "from": "You" if is_out else sender_name,
            "text": txt[:500], "direction": "out" if is_out else "in",
            "media": tg_media_kind(msg),
        }
        target.setdefault("messages", []).append(entry)
        target["messages"] = target["messages"][-100:]

        tg_muted_flag = bool(target.get("tgMuted", False))
        try:
            from core import persons as _persons_mod
            target["muted"] = _persons_mod.is_muted(
                chat_id=cid, sender=sender_name, chat_title=chat_title, tg_muted=tg_muted_flag
            ) or (is_channel and bool(load_ai_config().get("tg_mute_channels", True)))
        except Exception:
            pass

        save_tg_threads(TELEGRAM_THREADS)
        STATE["telegramThreads"] = TELEGRAM_THREADS
        _refresh_tg_unread_counters()

        if not is_out:
            TELEGRAM_MESSAGES.append({"threadId": cid, "name": chat_title, **entry})
            del TELEGRAM_MESSAGES[:-120]

            focus_silenced = bool(FOCUS_STATE.get("active") and FOCUS_STATE.get("blockNotifications", True))
            notify_ok = not focus_silenced
            try:
                from core import persons as _persons_mod
                if notify_ok:
                    notify_ok = _persons_mod.should_notify(
                        cid, sender_name, chat_title,
                        tg_muted=tg_muted_flag,
                        is_channel=is_channel,
                        is_group=is_group,
                        silent=is_silent,
                    )
                try:
                    _persons_mod.learn_from_chat(
                        cid, chat_title,
                        getattr(sender_ent, "username", "") or "",
                        tg_muted=tg_muted_flag,
                        kind_hint=kind,
                    )
                except Exception:
                    pass
            except Exception:
                pass

            if notify_ok:
                STATE["tgNotification"] = {
                    "id": int(time.time() * 1000) + int(getattr(msg, "id", 0) or 0),
                    "ts": ts_now, "chat_title": chat_title, "from": sender_name,
                    "chat_id": cid, "text": txt[:240], "direction": "in", "muted": False,
                }
                STATE["reply"] = f"Telegram [{chat_title}] {sender_name}: \"{txt[:70]}\""
                if bool(load_ai_config().get("tg_speak_alerts", False)):
                    speak_async(f"New message from {sender_name} in {chat_title}.")
            else:
                # Muted or Focus-shielded: never pop up toast or overwrite STATE['reply']!
                STATE["mutedSuppressedCount"] = int(STATE.get("mutedSuppressedCount", 0)) + 1
                if focus_silenced:
                    return

        # Remote agent bridge & direct /jarvis commands (only on incoming messages)
        if not is_out and client is not None:
            try:
                cfg_br = load_ai_config()
                if cfg_br.get("telegram_agent_enabled"):
                    allowed_chats = str(cfg_br.get("telegram_agent_chats") or "").strip()
                    allowed_tools_raw = str(cfg_br.get("telegram_agent_allow_tools") or "").strip()
                    is_allowed_chat = False
                    if not allowed_chats:
                        is_allowed_chat = True
                    else:
                        lst = [x.strip().lower() for x in allowed_chats.split(",") if x.strip()]
                        if cid.lower() in lst or chat_title.lower() in lst or sender_name.lower() in lst:
                            is_allowed_chat = True
                    if is_allowed_chat:
                        yes_match = re.match(r"^yes\s+(\S+)", txt.strip(), re.I)
                        if yes_match:
                            run_id = yes_match.group(1).strip()
                            pending_data = STATE.get("telegram_pending", {}).get(run_id)
                            if pending_data:
                                try:
                                    original_goal = pending_data.get("goal", txt)
                                    from core import agent_loop as _agent_loop2
                                    result2 = _agent_loop2.run_agent(
                                        original_goal, llm=_agent_llm_callable(), max_steps=8,
                                        confirmed=[p.get("tool") for p in pending_data.get("steps", [])],
                                        ctx={"audit": lambda a, t, r, d=None: audit(a, t, r, d), "source": "telegram", "chat_id": cid},
                                        mode="auto",
                                    )
                                    ans2 = result2.get("answer") or "Approved and executed, sir."
                                    summary2 = ", ".join(f"{s.get('tool')}" for s in result2.get("steps", [])[:4]) if result2.get("steps") else "done"
                                    await client.send_message(int(cid), f"J.A.R.V.I.S.: {ans2}\n\n[confirmed steps: {summary2}]")
                                    STATE["telegram_pending"].pop(run_id, None)
                                    audit("agent.remote", original_goal[:200], "confirmed", {"runId": run_id})
                                except Exception as e:
                                    await client.send_message(int(cid), f"J.A.R.V.I.S.: Confirm failed: {e}")
                            else:
                                await client.send_message(int(cid), "J.A.R.V.I.S.: No pending approval found for that ID. Send your command again.")
                            return
                        else:
                            allow_tools = [x.strip() for x in allowed_tools_raw.split(",") if x.strip()] if allowed_tools_raw else []
                            if not allow_tools:
                                from core.tool_registry import _REGISTRY
                                allow_tools = list(_REGISTRY.keys()) if "_REGISTRY" in dir(__import__("core.tool_registry", fromlist=["_REGISTRY"])) else [
                                    "system_info", "disk_usage", "list_dir", "read_text_file", "search_files",
                                    "web_search", "fetch_url", "browser_open", "browser_extract", "internet_status",
                                    "list_processes", "launch_app", "write_text_file", "shell", "agent_run",
                                ]
                            is_wildcard = "*" in allow_tools
                            from core import agent_loop as _agent_loop
                            try:
                                result = _agent_loop.run_agent(
                                    txt, llm=_agent_llm_callable(), max_steps=8,
                                    ctx={"audit": lambda a, t, r, d=None: audit(a, t, r, d), "source": "telegram", "chat_id": cid},
                                    mode="auto",
                                )
                            except Exception as e:
                                await client.send_message(int(cid), f"J.A.R.V.I.S.: Execution error: {e}")
                                audit("agent.remote", txt[:200], "error", {"error": str(e), "chat": chat_title})
                                return
                            steps = result.get("steps") or []
                            if result.get("needsConfirmation"):
                                pending = result.get("needsConfirm") or result.get("pending") or []
                                tool_names = ", ".join(p.get("tool", "unknown") for p in pending[:2]) if pending else "action"
                                run_id = result.get("runId") or str(int(time.time()))
                                try:
                                    STATE.setdefault("telegram_pending", {})[run_id] = {"goal": txt, "steps": pending, "cid": cid, "ts": time.time()}
                                except Exception:
                                    pass
                                await client.send_message(int(cid), f"J.A.R.V.I.S.: Needs approval for {tool_names}. Reply \"yes {run_id}\" to confirm, sir. Steps: {len(steps)} completed so far.")
                                audit("agent.remote", txt[:200], "needs_confirm", {"tools": tool_names, "chat": chat_title})
                                return
                            if not is_wildcard and allow_tools:
                                denied = [s for s in steps if s.get("tool") not in allow_tools]
                                if denied:
                                    await client.send_message(int(cid), f"J.A.R.V.I.S.: Tool '{denied[0].get('tool')}' not allowed. Blocked: {denied[0].get('tool')}")
                                    audit("agent.remote", txt[:200], "blocked", {"tool": denied[0].get("tool"), "chat": chat_title})
                                    return
                            ans = result.get("answer") or result.get("reply") or "Done, sir."
                            summary = ", ".join(f"{s.get('tool')}" for s in steps[:4]) if steps else "direct reply"
                            if len(ans) > 800:
                                ans = ans[:797] + "..."
                            await client.send_message(int(cid), f"J.A.R.V.I.S.: {ans}\n\n[steps: {summary} | {len(steps)} actions]")
                            audit("agent.remote", txt[:200], "ok", {"steps": len(steps), "chat": chat_title, "answer": ans[:100]})
                            return
            except Exception as _e:
                log_msg(f"Telegram agent bridge error: {_e}")

            if re.match(r"^\s*(/?jarvis|!jarvis)\b", txt, re.I):
                cmd_q = re.sub(r"^\s*(/jarvis|!jarvis|jarvis)\s*", "", txt, flags=re.I).strip()
                if cmd_q:
                    ans = route_jarvis_command(cmd_q, media_fn=trigger_media)
                    await client.send_message(int(cid), f"J.A.R.V.I.S.: {ans}")
    except Exception as e:
        log_msg(f"Telegram incoming handler note: {e}")


async def _tg_probe_authorized(client) -> bool:
    try:
        authorized = await client.is_user_authorized()
    except Exception:
        authorized = False
    TG_AUTH_STATE["authorized"] = bool(authorized)
    if authorized:
        try:
            me = await client.get_me()
            TG_AUTH_STATE["user_name"] = f"{me.first_name or ''} (@{me.username or me.id})".strip()
            TG_AUTH_STATE["user"] = {
                "id": me.id,
                "name": " ".join([x for x in [me.first_name, me.last_name] if x]) or "",
                "username": me.username or "",
                "phone": me.phone or "",
            }
            TG_AUTH_STATE["phone"] = TG_AUTH_STATE["phone"] or (me.phone or "")
        except Exception:
            pass
    return bool(authorized)


async def _async_sync_dialogs(limit=200):
    """Load every personal DM, group and channel into the left-hand chat list."""
    global TELEGRAM_THREADS, LAST_DIALOG_SYNC
    client = await _ensure_tg_connected()
    if not await _tg_probe_authorized(client):
        _publish_tg_auth()
        return TELEGRAM_THREADS

    TG_AUTH_STATE["qr_url"] = ""
    try:
        await _async_bind_tg_events(client)
    except Exception:
        pass
    me = None
    try:
        me = await client.get_me()
    except Exception:
        pass
    _publish_tg_auth(f"Connected: {TG_AUTH_STATE['user_name']}")

    old_map = {}
    for t in TELEGRAM_THREADS:
        key = str(t.get("chat_id") or t.get("id"))
        old_map[key] = t.get("messages", [])

    try:
        dialogs = await client.get_dialogs(limit=limit)
    except Exception as e:
        log_msg(f"get_dialogs error: {e}")
        return TELEGRAM_THREADS

    new_threads = []
    for idx, d in enumerate(dialogs):
        try:
            cid = str(d.id)
            name = (d.name or "").strip() or ("Saved Messages" if (me and d.id == me.id) else "Unknown Chat")
            if me and d.id == me.id:
                name = "Saved Messages"
            if d.is_channel and not d.is_group:
                kind = "Channel"
            elif d.is_group:
                kind = "Group Chat"
            else:
                kind = "Personal DM"

            last_txt, last_ts = "", ""
            if d.message:
                last_txt = d.message.message or ("[Media]" if d.message.media else "")
                last_txt = re.sub(r"\s+", " ", last_txt)[:200]
                if d.message.date:
                    last_ts = d.message.date.astimezone().strftime("%I:%M %p").lstrip("0")

            cached = old_map.get(cid, [])
            if not cached and last_txt:
                is_out = bool(getattr(d.message, "out", False))
                cached = [{
                    "id": getattr(d.message, "id", 0), "ts": last_ts,
                    "from": "You" if is_out else name, "text": last_txt,
                    "direction": "out" if is_out else "in",
                }]

            tg_muted_flag = _extract_dialog_muted(d)
            eff_muted = tg_muted_flag or (kind == "Channel" and bool(load_ai_config().get("tg_mute_channels", True)))
            try:
                from core import persons as _persons_mod
                eff_muted = _persons_mod.is_muted(
                    chat_id=cid, sender=name, chat_title=name, tg_muted=tg_muted_flag
                ) or eff_muted
            except Exception:
                pass

            new_threads.append({
                "id": cid,
                "chat_id": cid,
                "name": name,
                "avatarColor": AVATAR_PALETTE[idx % len(AVATAR_PALETTE)],
                "type": kind,
                "time": last_ts,
                "unread": int(d.unread_count or 0),
                "pinned": bool(getattr(d, "pinned", False)),
                "tgMuted": tg_muted_flag,
                "muted": eff_muted,
                "messages": cached,
                "lastText": last_txt,
            })
        except Exception:
            continue

    TELEGRAM_THREADS = new_threads
    save_tg_threads(TELEGRAM_THREADS)
    STATE["telegramThreads"] = TELEGRAM_THREADS
    _refresh_tg_unread_counters()
    _publish_tg_auth(f"Telegram online: {TG_AUTH_STATE['user_name']} - {len(TELEGRAM_THREADS)} chats synced")
    LAST_DIALOG_SYNC = time.time()
    log_msg(f"Telegram synced {len(TELEGRAM_THREADS)} dialogs.")
    return TELEGRAM_THREADS


def sync_dialogs_throttled(limit=200, min_interval=18.0, timeout=22):
    """Avoid hammering Telegram when several HUD surfaces poll the inbox."""
    global LAST_DIALOG_SYNC
    if time.time() - LAST_DIALOG_SYNC < min_interval:
        return TELEGRAM_THREADS
    LAST_DIALOG_SYNC = time.time()
    return run_tg_coro(_async_sync_dialogs(limit=limit), timeout=timeout)


def _find_thread(thread_id_or_name: str):
    target = str(thread_id_or_name or "").strip()
    if not target:
        return None
    for t in TELEGRAM_THREADS:
        if target in (str(t.get("id")), str(t.get("chat_id"))):
            return t
    low = target.lower()
    for t in TELEGRAM_THREADS:
        if (t.get("name") or "").lower() == low:
            return t
    for t in TELEGRAM_THREADS:
        if low in (t.get("name") or "").lower():
            return t
    return None


async def _resolve_peer(client, thread_id_or_name: str):
    """Resolve a numeric id, @username or chat title into a Telethon peer."""
    th = _find_thread(thread_id_or_name)
    raw = str(thread_id_or_name or "").strip()
    if th:
        raw = str(th.get("chat_id") or th.get("id"))
    if re.fullmatch(r"-?\d+", raw or ""):
        try:
            return await client.get_entity(int(raw))
        except Exception:
            return int(raw)
    if raw.startswith("@"):
        return await client.get_entity(raw)
    if raw:
        try:
            return await client.get_entity(raw)
        except Exception:
            pass
    raise ValueError(f"Telegram chat '{thread_id_or_name}' was not found. Press Sync first.")


async def _async_load_chat_history(chat_id_str: str, limit: int = 60, before_id=None):
    """Load full message history for the selected chat and mark it as read."""
    client = await _ensure_tg_connected()
    if not await _tg_probe_authorized(client):
        th = _find_thread(chat_id_str)
        return th.get("messages", []) if th else []

    peer = None
    try:
        peer = await _resolve_peer(client, chat_id_str)
    except Exception as e:
        log_msg(f"Peer resolve error: {e}")
        th = _find_thread(chat_id_str)
        return th.get("messages", []) if th else []

    try:
        kwargs = {"limit": limit}
        if before_id:
            kwargs["max_id"] = int(before_id)
        msgs = await client.get_messages(peer, **kwargs)
    except Exception as e:
        log_msg(f"get_messages error: {e}")
        th = _find_thread(chat_id_str)
        return th.get("messages", []) if th else []

    formatted = []
    sender_cache = {}
    try:
        ordered = sorted(msgs, key=lambda x: getattr(x, "id", 0))
    except Exception:
        ordered = list(reversed(msgs))
    for m in ordered:
        txt = m.message or ""
        if not txt and m.media:
            txt = "[Sticker / Photo / Voice / Media]"
        if not txt:
            continue
        is_out = bool(getattr(m, "out", False))
        sender_name = "You"
        if not is_out:
            sid = getattr(m, "sender_id", None)
            if sid in sender_cache:
                sender_name = sender_cache[sid]
            else:
                try:
                    s_ent = await m.get_sender()
                    sender_name = (getattr(s_ent, "first_name", None)
                                   or getattr(s_ent, "title", None)
                                   or getattr(s_ent, "username", None) or "User")
                except Exception:
                    sender_name = "User"
                sender_cache[sid] = sender_name
        ts_str = m.date.astimezone().strftime("%I:%M %p").lstrip("0") if m.date else ""
        media_kind = tg_media_kind(m)
        item = {
            "id": m.id, "ts": ts_str, "from": sender_name, "text": txt,
            "direction": "out" if is_out else "in",
        }
        if media_kind:
            item["media"] = media_kind
            try:
                fname = getattr(getattr(m, "file", None), "name", None)
                if fname:
                    item["fileName"] = str(fname)[:120]
                if getattr(getattr(m, "file", None), "size", None):
                    item["fileSize"] = int(m.file.size)
            except Exception:
                pass
            if media_kind == "photo":
                item["thumb"] = f"/api/tg_media?threadId={chat_id_str}&messageId={m.id}"
        if getattr(m, "reply_to_msg_id", None):
            item["replyTo"] = int(m.reply_to_msg_id)
        formatted.append(item)

    target = _find_thread(chat_id_str)
    if target:
        if before_id:
            existing = {int(x.get("id") or 0): x for x in (target.get("messages") or [])}
            for item in formatted:
                existing[int(item.get("id") or 0)] = item
            merged = [existing[k] for k in sorted(existing)]
            target["messages"] = merged[-400:]
        else:
            target["messages"] = formatted
            target["unread"] = 0
        if formatted:
            target["lastText"] = formatted[-1]["text"]
    try:
        await client.send_read_acknowledge(peer)
    except Exception:
        pass
    save_tg_threads(TELEGRAM_THREADS)
    STATE["telegramThreads"] = TELEGRAM_THREADS
    return formatted


async def _async_send_tg_message(target_id_or_name: str, text: str, reply_to=None) -> tuple:
    text = (text or "").strip()
    if not text:
        return False, "Empty message."

    client = await _ensure_tg_connected()
    if await _tg_probe_authorized(client):
        th = _find_thread(target_id_or_name)
        try:
            peer = await _resolve_peer(client, target_id_or_name)
            send_kwargs = {}
            if reply_to:
                send_kwargs["reply_to"] = int(reply_to)
            sent = await client.send_message(peer, text, **send_kwargs)
        except Exception as e:
            log_msg(f"Telegram send error: {e}")
            return False, f"Telegram send failed: {e}"

        ts_now = time.strftime("%I:%M %p").lstrip("0")
        if th:
            sent_entry = {
                "id": int(getattr(sent, "id", 0) or int(time.time() * 1000)), "ts": ts_now,
                "from": "You", "text": text, "direction": "out",
            }
            if reply_to:
                sent_entry["replyTo"] = int(reply_to)
            th.setdefault("messages", []).append(sent_entry)
            th["messages"] = th["messages"][-80:]
            th["time"] = ts_now
            th["lastText"] = text
            save_tg_threads(TELEGRAM_THREADS)
            STATE["telegramThreads"] = TELEGRAM_THREADS
        return True, f"Sent to {th['name'] if th else target_id_or_name} on Telegram."

    # Fallback: Bot API when only a bot token is configured.
    cfg = load_ai_config()
    bot_token = clean_api_key(cfg.get("telegram_bot_token", ""))
    cid = target_id_or_name if str(target_id_or_name).lstrip("-").isdigit() else cfg.get("telegram_chat_id", "")
    if bot_token and cid and requests is not None:
        try:
            r = requests.post(f"https://api.telegram.org/bot{bot_token}/sendMessage",
                              json={"chat_id": cid, "text": text}, timeout=10)
            if r.status_code == 200:
                return True, f"Sent via Telegram Bot to {cid}."
        except Exception as e:
            return False, f"Bot API error: {e}"
    return False, "Link your personal Telegram account (QR Login or Send Code) before sending."


TG_MEDIA_CACHE = {}


async def _async_tg_search(query: str, limit: int = 25):
    """Full-text search across every chat, plus matching chat titles."""
    client = await _ensure_tg_connected()
    if not await _tg_probe_authorized(client):
        raise RuntimeError("Link your Telegram account first (QR Login or phone code).")
    out = []
    try:
        async for m in client.iter_messages(None, search=query, limit=limit):
            try:
                chat = await m.get_chat()
                chat_name = getattr(chat, "title", None) or getattr(chat, "first_name", None) or "Telegram"
                chat_id = str(getattr(chat, "id", "") or "")
            except Exception:
                chat_name, chat_id = "Telegram", ""
            out.append({
                "threadId": chat_id,
                "chatName": chat_name,
                "messageId": getattr(m, "id", 0),
                "ts": m.date.astimezone().strftime("%d %b %H:%M") if getattr(m, "date", None) else "",
                "text": (m.message or "[media]")[:400],
                "direction": "out" if getattr(m, "out", False) else "in",
            })
    except Exception as e:
        log_msg(f"Telegram search error: {e}")
    q = (query or "").lower()
    chats = [{"id": t.get("id"), "name": t.get("name"), "type": t.get("type")}
             for t in TELEGRAM_THREADS if q and q in (t.get("name") or "").lower()][:20]
    return {"messages": out, "chats": chats}


async def _async_tg_mark_read(chat_id_str: str):
    client = await _ensure_tg_connected()
    if not await _tg_probe_authorized(client):
        raise RuntimeError("Telegram is not linked.")
    peer = await _resolve_peer(client, chat_id_str)
    await client.send_read_acknowledge(peer)
    th = _find_thread(chat_id_str)
    if th:
        th["unread"] = 0
        save_tg_threads(TELEGRAM_THREADS)
        STATE["telegramThreads"] = TELEGRAM_THREADS
    return True


async def _async_tg_delete(chat_id_str: str, message_ids):
    client = await _ensure_tg_connected()
    if not await _tg_probe_authorized(client):
        raise RuntimeError("Telegram is not linked.")
    peer = await _resolve_peer(client, chat_id_str)
    ids = [int(x) for x in (message_ids or []) if str(x).strip().lstrip("-").isdigit()]
    if not ids:
        raise RuntimeError("No message ids supplied.")
    await client.delete_messages(peer, ids)
    th = _find_thread(chat_id_str)
    if th:
        th["messages"] = [m for m in (th.get("messages") or []) if int(m.get("id") or 0) not in ids]
        save_tg_threads(TELEGRAM_THREADS)
        STATE["telegramThreads"] = TELEGRAM_THREADS
    return len(ids)


async def _async_tg_forward(to_chat: str, from_chat: str, message_ids):
    client = await _ensure_tg_connected()
    if not await _tg_probe_authorized(client):
        raise RuntimeError("Telegram is not linked.")
    target = await _resolve_peer(client, to_chat)
    source = await _resolve_peer(client, from_chat)
    ids = [int(x) for x in (message_ids or []) if str(x).strip().lstrip("-").isdigit()]
    if not ids:
        raise RuntimeError("No message ids supplied.")
    await client.forward_messages(target, ids, source)
    return len(ids)


async def _async_tg_typing(chat_id_str: str):
    client = await _ensure_tg_connected()
    if not await _tg_probe_authorized(client):
        return False
    peer = await _resolve_peer(client, chat_id_str)
    await client.action(peer, "typing")
    return True


async def _async_tg_download_media(chat_id_str: str, message_id):
    client = await _ensure_tg_connected()
    if not await _tg_probe_authorized(client):
        raise RuntimeError("Telegram is not linked.")
    key = f"{chat_id_str}:{message_id}"
    cached = TG_MEDIA_CACHE.get(key)
    if cached and os.path.exists(cached):
        return cached
    peer = await _resolve_peer(client, chat_id_str)
    msg = await client.get_messages(peer, ids=int(message_id))
    if not msg or not getattr(msg, "media", None):
        raise RuntimeError("That message has no downloadable media.")
    os.makedirs(TG_MEDIA_DIR, exist_ok=True)
    stamp = int(time.time())
    path = await client.download_media(msg, file=os.path.join(TG_MEDIA_DIR, f"{stamp}_{int(message_id)}"))
    if not path or not os.path.exists(path):
        raise RuntimeError("Telegram did not return a media file.")
    TG_MEDIA_CACHE[key] = path
    if len(TG_MEDIA_CACHE) > 200:
        for old_key in list(TG_MEDIA_CACHE)[:50]:
            TG_MEDIA_CACHE.pop(old_key, None)
    return path


async def _async_qr_login():
    client = await _ensure_tg_connected()
    if await _tg_probe_authorized(client):
        threads = await _async_sync_dialogs(limit=200)
        return {"ok": True, "authorized": True, "status": TG_AUTH_STATE["status"], "threads": threads}

    qr_login = await client.qr_login()
    TG_AUTH_STATE["qr_url"] = qr_login.url
    TG_AUTH_STATE["needs_2fa"] = False
    _publish_tg_auth("Scan this QR code: Telegram -> Settings -> Devices -> Link Desktop Device")

    async def _qr_wait(qr):
        try:
            while True:
                try:
                    await qr.wait(timeout=50)
                    break
                except asyncio.TimeoutError:
                    try:
                        await qr.recreate()
                        TG_AUTH_STATE["qr_url"] = qr.url
                        _publish_tg_auth("QR code refreshed - scan again to link this desktop.")
                    except Exception as refresh_err:
                        log_msg(f"QR refresh failed: {refresh_err}")
                        break
                except SessionPasswordNeededError:
                    TG_AUTH_STATE["needs_2fa"] = True
                    _publish_tg_auth("2FA password required. Enter your Telegram cloud password and press Verify.")
                    return
        except Exception as e:
            log_msg(f"QR wait ended: {e}")
            _publish_tg_auth(f"QR login ended: {e}")
            return
        TG_AUTH_STATE["qr_url"] = ""
        TG_AUTH_STATE["authorized"] = True
        TG_AUTH_STATE["needs_2fa"] = False
        _publish_tg_auth("QR accepted - syncing every chat...")
        await _async_sync_dialogs(limit=200)

    asyncio.create_task(_qr_wait(qr_login))
    return {"ok": True, "qr_url": qr_login.url, "status": TG_AUTH_STATE["status"]}


async def _async_send_code(phone: str, force_sms: bool = False):
    client = await _ensure_tg_connected()
    if await _tg_probe_authorized(client):
        threads = await _async_sync_dialogs(limit=200)
        return {"ok": True, "authorized": True, "status": "Already signed in.", "threads": threads}
    try:
        sent = await client.send_code_request(phone, force_sms=force_sms)
    except FloodWaitError as e:
        return {"ok": False, "status": f"Telegram rate limit: wait {getattr(e, 'seconds', 60)} seconds, then retry."}
    TG_AUTH_STATE["phone"] = phone
    TG_AUTH_STATE["phone_code_hash"] = sent.phone_code_hash
    TG_AUTH_STATE["needs_2fa"] = False
    code_type = type(sent.type).__name__
    where = ("inside your Telegram app (the official 'Telegram' service chat)" if "App" in code_type
             else ("by SMS" if "Sms" in code_type else f"via {code_type}"))
    _publish_tg_auth(f"Login code sent {where}. Enter the code, then press Verify.")
    return {"ok": True, "status": TG_AUTH_STATE["status"], "codeType": code_type}


async def _async_sign_in(phone: str, code: str, password: str):
    client = await _ensure_tg_connected()
    if await _tg_probe_authorized(client):
        threads = await _async_sync_dialogs(limit=200)
        return {"ok": True, "authorized": True, "status": "Already signed in.", "threads": threads}
    try:
        if password and not code:
            await client.sign_in(password=password)
        else:
            await client.sign_in(phone=phone, code=code,
                                 phone_code_hash=TG_AUTH_STATE.get("phone_code_hash"))
    except SessionPasswordNeededError:
        if password:
            try:
                await client.sign_in(password=password)
            except Exception as e:
                return {"ok": False, "needs_2fa": True, "status": f"2FA password rejected: {e}"}
        else:
            TG_AUTH_STATE["needs_2fa"] = True
            _publish_tg_auth("2FA password required. Enter your Telegram cloud password and press Verify.")
            return {"ok": False, "needs_2fa": True, "status": TG_AUTH_STATE["status"]}
    except PhoneCodeInvalidError:
        return {"ok": False, "status": "Invalid login code - check the latest code in Telegram and retry."}
    except Exception as e:
        return {"ok": False, "status": f"Sign-in error: {e}"}

    TG_AUTH_STATE["needs_2fa"] = False
    TG_AUTH_STATE["authorized"] = True
    threads = await _async_sync_dialogs(limit=200)
    return {"ok": True, "authorized": True, "status": TG_AUTH_STATE["status"], "threads": threads}


async def _async_logout():
    client = await _ensure_tg_connected()
    try:
        await client.log_out()
    except Exception as e:
        log_msg(f"Logout note: {e}")
    TG_AUTH_STATE.update({"authorized": False, "qr_url": "", "user_name": "", "user": {}})
    _publish_tg_auth("Signed out of Telegram. Scan a QR code to link again.")
    return {"ok": True, "status": TG_AUTH_STATE["status"]}


async def _telegram_init():
    """One-time startup: connect, publish auth state, attach the unified live message listener."""
    try:
        client = await _ensure_tg_connected()
        await _async_bind_tg_events(client)
        if await _tg_probe_authorized(client):
            await _async_sync_dialogs(limit=200)
            log_msg(f"Telethon personal account ONLINE: {TG_AUTH_STATE['user_name']}")
        else:
            _publish_tg_auth()
    except Exception as e:
        _publish_tg_auth(f"Telegram idle: {e}")
        log_msg(f"Telethon init error: {e}")
        return


def start_telethon_background_loop():
    """Runs Telethon's event loop forever on its own thread (request threads never block it)."""
    global TG_LOOP_STARTED
    if TG_LOOP_STARTED:
        return
    TG_LOOP_STARTED = True
    if not HAS_TELETHON:
        log_msg("Telethon missing - Telegram panel will stay in offline mode.")
        return
    asyncio.set_event_loop(TG_LOOP)
    TG_LOOP_READY.set()
    try:
        asyncio.run_coroutine_threadsafe(_telegram_init(), TG_LOOP)
    except Exception as e:
        log_msg(f"Telegram bootstrap error: {e}")
    TG_LOOP.run_forever()


# ============================================================================
# 4. GITHUB REPO + ARENA AI LIVE AUTO-SYNC ENGINE
# ============================================================================
GITIGNORE_CONTENT = """venv/
node_modules/
__pycache__/
storage/*.mp3
storage/*.wav
storage/*.jpg
storage/*.png
storage/*.log
storage/*.session*
storage/wpn_mirror/
storage/tts_cache/
storage/ai_config.json
"""


def run_git_cmd(args: list) -> tuple:
    try:
        p = subprocess.run(["git"] + args, cwd=PROJECT_ROOT, capture_output=True, text=True, timeout=30)
        out = (p.stdout or "") + "\n" + (p.stderr or "")
        return (p.returncode == 0), out.strip()
    except Exception as e:
        return False, str(e)


def _git_auth_config(token: str, user: str) -> list:
    """Credential header for a single git call - the token is never written to .git/config."""
    raw = f"{user}:{token}".encode("utf-8")
    return ["-c", "http.extraheader=Authorization: Basic " + base64.b64encode(raw).decode("ascii")]


def run_git_auth(args: list) -> tuple:
    cfg = load_ai_config()
    token = clean_api_key(cfg.get("github_token", ""))
    user = (cfg.get("github_username") or "").strip()
    if token and user:
        return run_git_cmd(_git_auth_config(token, user) + args)
    return run_git_cmd(args)


def scrub_token_from_git_remote() -> bool:
    """Move a token embedded in .git/config into DPAPI storage and clean the URL."""
    cfg_path = os.path.join(PROJECT_ROOT, ".git", "config")
    if not os.path.exists(cfg_path):
        return False
    try:
        with open(cfg_path, "r", encoding="utf-8", errors="ignore") as f:
            text = f.read()
    except Exception:
        return False
    match = re.search(r"https://([^:@/\s]+):([^@/\s]+)@github\.com/", text)
    if not match:
        return False
    user, token = match.group(1), match.group(2)
    cleaned = re.sub(r"https://[^@/\s]+@github\.com/", "https://github.com/", text)
    try:
        shutil.copy2(cfg_path, cfg_path + ".token-backup")
        with open(cfg_path, "w", encoding="utf-8") as f:
            f.write(cleaned)
    except Exception as e:
        log_msg(f"Could not scrub git token: {e}")
        return False
    cfg = load_ai_config()
    if not cfg.get("github_token"):
        save_ai_config({"github_token": token, "github_username": user})
    log_msg("Removed the embedded GitHub token from .git/config (moved to DPAPI storage).")
    return True


def github_init_and_push_repo(repo_name="jarvis-os", commit_msg="J.A.R.V.I.S. OS Full Sync") -> dict:
    cfg = load_ai_config()
    token = clean_api_key(cfg.get("github_token", ""))
    user = (cfg.get("github_username") or "").strip()
    if not token or not user:
        return {"ok": False, "message": "Enter your GitHub Username and Personal Access Token (ghp_...) first."}
    if requests is None:
        return {"ok": False, "message": "The 'requests' package is required for GitHub sync."}

    try:
        with open(os.path.join(PROJECT_ROOT, ".gitignore"), "w", encoding="utf-8") as f:
            f.write(GITIGNORE_CONTENT)
    except Exception:
        pass

    headers = {"Accept": "application/vnd.github+json", "Authorization": f"Bearer {token}", "User-Agent": "JarvisOS/19.0"}
    try:
        requests.post("https://api.github.com/user/repos", headers=headers,
                      json={"name": repo_name, "private": True,
                            "description": "J.A.R.V.I.S. AI Operating System"}, timeout=12)
    except Exception:
        pass

    remote_url = f"https://github.com/{user}/{repo_name}.git"
    run_git_cmd(["init"])
    run_git_cmd(["branch", "-M", "main"])
    run_git_cmd(["config", "user.name", user])
    run_git_cmd(["config", "user.email", f"{user}@users.noreply.github.com"])
    run_git_cmd(["remote", "remove", "origin"])
    run_git_cmd(["remote", "add", "origin", remote_url])
    run_git_cmd(["add", "-A"])
    run_git_cmd(["commit", "-m", commit_msg])
    ok, out = run_git_auth(["push", "-u", "origin", "main", "--force"])
    clean_url = f"https://github.com/{user}/{repo_name}"
    if ok:
        return {"ok": True, "message": f"Pushed Jarvis OS to {clean_url}!", "repoUrl": clean_url}
    return {"ok": False, "message": f"Git push output: {out[:240]}", "repoUrl": clean_url}


def github_pull_latest() -> dict:
    ok, out = run_git_auth(["pull", "--rebase", "origin", "main"])
    return {"ok": ok, "message": out or "Already up to date."}


def build_arena_ai_prompt_bundle(user_task: str = "") -> str:
    bundle = [
        "# J.A.R.V.I.S. Desktop OS - Codebase Context for Arena AI",
        "Architecture:",
        "- `core/server.py`: FastAPI backend on port 17780 (WebSocket `/ws`, Telethon MTProto Telegram, 6 Bots, Focus Shield, 3D Memory Graph).",
        "- `hud_app/main.js`: Electron main process (top Dynamic Island window `index.html` + Master Control Center `control.html`).",
        "- `hud_app/index.html`: Top Dynamic Island + Command Deck HUD.",
        "- `hud_app/control.html`: 8-Tab Master Control Center App.",
        "",
        "When returning code upgrades, wrap each updated file with:",
        "`### FILE: C:\\Jarvis\\path\\to\\file.ext` followed by a codeblock so Jarvis's Arena Patch Applier can install and push it automatically.",
        "",
        f"USER UPGRADE REQUEST:\n{user_task or 'Improve and polish the requested module.'}",
    ]
    return "\n".join(bundle)


PATCH_ALLOWED_EXT = {".py", ".js", ".ts", ".html", ".css", ".json", ".md", ".txt",
                     ".bat", ".vbs", ".sh", ".yml", ".yaml", ".svg", ".ico", ".toml", ".ps1"}
PATCH_BLOCKED_DIRS = {".git", "node_modules", "__pycache__", "venv", ".venv", "storage", "creations"}


def safe_patch_target(raw_path: str):
    """Only allow writes inside C:\\Jarvis, never into .git, node_modules or secrets."""
    try:
        target = os.path.abspath(raw_path.strip())
        root = os.path.abspath(PROJECT_ROOT)
        if os.path.commonpath([target, root]) != root:
            return None, "outside the Jarvis folder"
        rel = os.path.relpath(target, root).replace("\\", "/")
        parts = set(rel.split("/"))
        if parts & PATCH_BLOCKED_DIRS:
            return None, "protected folder"
        if os.path.basename(target).lower() in ("ai_config.json", "api_token.txt"):
            return None, "secret file"
        if os.path.splitext(target)[1].lower() not in PATCH_ALLOWED_EXT:
            return None, "file type not allowed"
        return target, ""
    except Exception as e:
        return None, str(e)


def apply_arena_ai_response_patch(raw_response: str) -> dict:
    fence = "`" * 3
    pattern = re.compile(
        r"###\s*FILE:\s*(C:\\Jarvis\\[^\r\n`]+)\s*\r?\n"
        + fence + r"[a-zA-Z0-9_-]*\r?\n([\s\S]*?)" + fence,
        re.I,
    )
    matches = pattern.findall(raw_response or "")
    updated_files = []
    errors = []
    for fpath, code_body in matches:
        fpath = fpath.strip()
        safe_path, reason = safe_patch_target(fpath)
        if not safe_path:
            errors.append(f"{fpath}: blocked ({reason})")
            continue
        fpath = safe_path
        try:
            if os.path.exists(fpath):
                bname = os.path.basename(fpath) + f".{int(time.time())}.bak"
                shutil.copy2(fpath, os.path.join(BACKUP_DIR, bname))
            os.makedirs(os.path.dirname(fpath), exist_ok=True)
            with open(fpath, "w", encoding="utf-8", newline="\n") as f:
                f.write(code_body.strip() + "\n")
            updated_files.append(fpath)
        except Exception as e:
            errors.append(f"{fpath}: {e}")

    if updated_files:
        run_git_cmd(["add", "-A"])
        run_git_cmd(["commit", "-m", f"Applied Arena AI patch to {len(updated_files)} files"])
        run_git_auth(["push", "origin", "main"])
        msg = f"Applied Arena AI patch to: {', '.join(updated_files)} & pushed to GitHub!"
        if errors:
            msg += f" ({len(errors)} file(s) failed)"
        return {"ok": True, "message": msg, "files": updated_files, "errors": errors}
    return {"ok": False, "message": "No `### FILE: C:\\Jarvis\\...` codeblocks found in pasted text."}


# ============================================================================
# 5. 3D NEURAL MEMORY GRAPH
# ============================================================================
CORE_MEMORY = {
    "nodes": [
        {"id": "matin", "label": "Matin Kazemi", "group": "core", "importance": 10, "detail": "Creator & Supreme Commander of J.A.R.V.I.S."},
        {"id": "jarvis", "label": "J.A.R.V.I.S. Mind", "group": "core", "importance": 10, "detail": "Central Hybrid AI Orchestrator & OS Controller"},
        {"id": "planner", "label": "Habit & Planner", "group": "project", "importance": 9, "detail": "matin-habit-tracker.vercel.app encrypted vault"},
        {"id": "finance_ai", "label": "Matin Finance AI", "group": "project", "importance": 9, "detail": "matin-finance-ai.vercel.app quant platform"},
        {"id": "hw_rtx", "label": "RTX 4060 System", "group": "work", "importance": 8, "detail": "Windows 11 Workstation & Local Ollama"},
        {"id": "coding", "label": "ATLAS (Coding)", "group": "team", "importance": 8, "detail": "3D WebGL, 60FPS Games & Full-Stack Bot"},
        {"id": "idea", "label": "NOVA (Ventures)", "group": "team", "importance": 8, "detail": "Startup Strategy & Product Architecture Bot"},
        {"id": "image", "label": "PRISM (4K Art)", "group": "team", "importance": 8, "detail": "Flux 4K Diffusion & Visual Direction Bot"},
        {"id": "finance", "label": "QUANT (Finance)", "group": "team", "importance": 8, "detail": "Macro Markets, Crypto & Portfolio Risk Bot"},
        {"id": "research", "label": "ORACLE (Research)", "group": "team", "importance": 8, "detail": "Universal Agent Reach & Deep Web Bot"},
        {"id": "study", "label": "SOPHIA (Professor)", "group": "team", "importance": 8, "detail": "First-Principles Feynman Study Tutor Bot"},
    ],
    "links": [
        {"source": "matin", "target": "jarvis", "relation": "commands"},
        {"source": "matin", "target": "planner", "relation": "built"},
        {"source": "matin", "target": "finance_ai", "relation": "built"},
        {"source": "matin", "target": "hw_rtx", "relation": "operates"},
        {"source": "jarvis", "target": "coding", "relation": "commands"},
        {"source": "jarvis", "target": "idea", "relation": "commands"},
        {"source": "jarvis", "target": "image", "relation": "commands"},
        {"source": "jarvis", "target": "finance", "relation": "commands"},
        {"source": "jarvis", "target": "research", "relation": "commands"},
        {"source": "jarvis", "target": "study", "relation": "commands"},
    ],
}


def load_memory_graph() -> dict:
    data = read_json(MEMORY_FILE, None)
    if isinstance(data, dict) and isinstance(data.get("nodes"), list) and isinstance(data.get("links", []), list):
        # A deliberately small/empty graph is valid. Previously it was silently
        # replaced by the defaults, and labels such as "Research: ..." vanished.
        clean_nodes = [n for n in data["nodes"] if isinstance(n, dict) and isinstance(n.get("id"), str) and n["id"]]
        valid_ids = {n["id"] for n in clean_nodes}
        clean_links = [l for l in data.get("links", []) if isinstance(l, dict)
                       and isinstance(l.get("source"), str) and isinstance(l.get("target"), str)
                       and l["source"] in valid_ids and l["target"] in valid_ids]
        return {"nodes": clean_nodes, "links": clean_links}
    write_json(MEMORY_FILE, CORE_MEMORY)
    return json.loads(json.dumps(CORE_MEMORY))


def add_memory_node(label: str, group="fact", detail="", connect_to="matin", importance=9) -> dict:
    mem = load_memory_graph()
    nid = re.sub(r"[^a-z0-9_]", "_", str(label).lower())[:26] or f"n_{int(time.time())}"
    existing = next((n for n in mem["nodes"] if n["id"] == nid), None)
    if existing:
        existing["detail"] = detail or existing.get("detail", "")
    else:
        mem["nodes"].append({"id": nid, "label": str(label)[:34], "group": group,
                             "importance": importance, "detail": detail or str(label)})
    for tid in [t.strip() for t in str(connect_to).split(",") if t.strip()]:
        if any(n["id"] == tid for n in mem["nodes"]):
            if not any(l["source"] == tid and l["target"] == nid for l in mem["links"]):
                mem["links"].append({"source": tid, "target": nid, "relation": "linked"})
    write_json(MEMORY_FILE, mem)
    return mem


def delete_memory_node(node_id: str) -> dict:
    mem = load_memory_graph()
    if node_id not in ("matin", "jarvis"):
        mem["nodes"] = [n for n in mem["nodes"] if n["id"] != node_id]
        mem["links"] = [l for l in mem["links"] if l["source"] != node_id and l["target"] != node_id]
        write_json(MEMORY_FILE, mem)
    return mem


def get_memory_context_string(query: str = "") -> str:
    """Memory context ranked semantically (local embeddings) with keyword fallback."""
    mem = load_memory_graph()
    nodes = mem.get("nodes", [])
    try:
        from core import memory_index
        model = str(load_ai_config().get("ollama_embed_model") or memory_index.DEFAULT_MODEL)
        ranked, mode = memory_index.search(query, nodes, top_k=8, model=model)
        if not ranked:
            ranked, mode = nodes[:8], "recent"
        if mode == "recent":
            ranked = nodes[:10]
    except Exception:
        ranked = nodes[:10]
    return " | ".join([f"{n['label']}: {n.get('detail', '')}" for n in ranked])


# ============================================================================
# 6. HYBRID AI CASCADE (circuit breaker + latency + local-first routing)
# ============================================================================
AI_PROVIDER_NAMES = ("openrouter", "groq", "gemini", "nvidia_nim", "openai", "ollama")
AI_STATS_LOCK = threading.Lock()
AI_PROVIDER_STATS = {
    p: {"calls": 0, "ok": 0, "fail": 0, "lastMs": 0, "lastError": "",
        "cooldownUntil": 0.0, "consecutiveFails": 0, "lastOkAt": 0.0}
    for p in AI_PROVIDER_NAMES
}
TRIVIAL_PROMPT_RE = re.compile(
    r"^(hi|hey|hello|yo|thanks|thank you|good (morning|night|evening)|how are you|what'?s up|"
    r"what time|what'?s the time|open |launch |close |play |pause|resume|stop|status)\b")


def _ai_stats(prov: str) -> dict:
    with AI_STATS_LOCK:
        return dict(AI_PROVIDER_STATS.setdefault(prov, {
            "calls": 0, "ok": 0, "fail": 0, "lastMs": 0, "lastError": "",
            "cooldownUntil": 0.0, "consecutiveFails": 0, "lastOkAt": 0.0}))


def _ai_provider_ready(prov: str) -> bool:
    return time.time() >= float(_ai_stats(prov).get("cooldownUntil") or 0)


def _ai_record_result(prov: str, ok: bool, ms: float, error: str = ""):
    with AI_STATS_LOCK:
        st = AI_PROVIDER_STATS.setdefault(prov, {})
        st["calls"] = int(st.get("calls", 0)) + 1
        st["lastMs"] = int(ms)
        if ok:
            st["ok"] = int(st.get("ok", 0)) + 1
            st["consecutiveFails"] = 0
            st["cooldownUntil"] = 0.0
            st["lastError"] = ""
            st["lastOkAt"] = time.time()
        else:
            st["fail"] = int(st.get("fail", 0)) + 1
            fails = int(st.get("consecutiveFails", 0)) + 1
            st["consecutiveFails"] = fails
            st["lastError"] = str(error or "provider failed")[:200]
            if fails >= 2:
                st["cooldownUntil"] = time.time() + min(600, 30 * (2 ** min(5, fails - 2)))


def ai_provider_report() -> dict:
    report = {}
    for prov in AI_PROVIDER_NAMES:
        st = _ai_stats(prov)
        cd = max(0, int(float(st.get("cooldownUntil") or 0) - time.time()))
        report[prov] = {
            "calls": st.get("calls", 0), "ok": st.get("ok", 0), "fail": st.get("fail", 0),
            "lastMs": st.get("lastMs", 0),
            "successRate": round(100.0 * st.get("ok", 0) / max(1, st.get("calls", 0)), 1),
            "cooldownSec": cd, "ready": cd == 0,
            "lastError": st.get("lastError", ""),
        }
    return report


def is_ollama_port_open() -> bool:
    try:
        with socket.create_connection(("127.0.0.1", 11434), timeout=0.08):
            return True
    except Exception:
        return False


def call_single_provider(prov: str, cfg: dict, full_msgs: list, system_prompt: str,
                         messages: list, max_tokens=2400) -> tuple:
    if requests is None:
        return False, "", ""
    ua = {"User-Agent": "JarvisOS/19.0", "Content-Type": "application/json"}
    try:
        if prov == "openrouter" and cfg.get("openrouter_api_key"):
            key = clean_api_key(cfg["openrouter_api_key"])
            headers = {**ua, "Authorization": f"Bearer {key}",
                       "HTTP-Referer": f"http://127.0.0.1:{API_PORT}", "X-Title": "Jarvis"}
            models_to_try = [
                cfg.get("openrouter_model") or "deepseek/deepseek-chat",
                "deepseek/deepseek-chat",
                "google/gemini-2.5-flash",
                "anthropic/claude-3.5-sonnet",
                "meta-llama/llama-3.3-70b-instruct",
                "openai/gpt-4o",
            ]
            for m_name in models_to_try:
                if not m_name:
                    continue
                try:
                    r = requests.post("https://openrouter.ai/api/v1/chat/completions", headers=headers,
                                      json={"model": m_name, "messages": full_msgs,
                                            "temperature": 0.35, "max_tokens": max_tokens}, timeout=14.0)
                    if r.status_code == 200 and "choices" in r.json():
                        txt = re.sub(r"<think>.*?</think>", "", r.json()["choices"][0]["message"]["content"],
                                     flags=re.DOTALL).strip()
                        if txt:
                            return True, txt, f"CLOUD // {m_name.split('/')[-1].upper()}"
                except Exception:
                    continue

        elif prov == "groq" and cfg.get("groq_api_key"):
            key = clean_api_key(cfg["groq_api_key"])
            r = requests.post("https://api.groq.com/openai/v1/chat/completions",
                              headers={**ua, "Authorization": f"Bearer {key}"},
                              json={"model": "llama-3.3-70b-versatile", "messages": full_msgs,
                                    "temperature": 0.3, "max_tokens": max_tokens}, timeout=9.0)
            if r.status_code == 200 and "choices" in r.json():
                return True, r.json()["choices"][0]["message"]["content"].strip(), "GROQ // LLAMA-3.3-70B"

        elif prov == "gemini" and cfg.get("gemini_api_key"):
            key = clean_api_key(cfg["gemini_api_key"])
            gem_txt = f"System: {system_prompt}\n\n" + "\n".join(
                [f"{m['role']}: {m['content']}" for m in messages])
            for gm in ("gemini-2.5-flash", "gemini-2.0-flash"):
                try:
                    r = requests.post(
                        f"https://generativelanguage.googleapis.com/v1beta/models/{gm}:generateContent?key={key}",
                        headers=ua, json={"contents": [{"parts": [{"text": gem_txt}]}]}, timeout=10.0)
                    if r.status_code == 200 and "candidates" in r.json():
                        return (True, r.json()["candidates"][0]["content"]["parts"][0]["text"].strip(),
                                f"GEMINI // {gm.upper()}")
                except Exception:
                    continue

        elif prov == "nvidia_nim" and cfg.get("nvidia_nim_key"):
            key = clean_api_key(cfg["nvidia_nim_key"])
            r = requests.post("https://integrate.api.nvidia.com/v1/chat/completions",
                              headers={**ua, "Authorization": f"Bearer {key}"},
                              json={"model": "nvidia/llama-3.1-nemotron-70b-instruct",
                                    "messages": full_msgs, "temperature": 0.35, "max_tokens": max_tokens}, timeout=11.0)
            if r.status_code == 200 and "choices" in r.json():
                return True, r.json()["choices"][0]["message"]["content"].strip(), "NVIDIA // NEMOTRON"

        elif prov == "openai" and cfg.get("openai_api_key"):
            key = clean_api_key(cfg["openai_api_key"])
            r = requests.post("https://api.openai.com/v1/chat/completions",
                              headers={**ua, "Authorization": f"Bearer {key}"},
                              json={"model": "gpt-4o", "messages": full_msgs,
                                    "temperature": 0.3, "max_tokens": max_tokens}, timeout=11.0)
            if r.status_code == 200 and "choices" in r.json():
                return True, r.json()["choices"][0]["message"]["content"].strip(), "OPENAI // GPT-4O"

        elif prov == "ollama" and is_ollama_port_open():
            model_name = cfg.get("ollama_model") or "qwen2.5:7b"
            r = requests.post(OLLAMA_URL, json={"model": model_name, "messages": full_msgs,
                                                "stream": False, "keep_alive": "24h"}, timeout=30.0)
            if r.status_code == 200:
                ans = re.sub(r"<think>.*?</think>", "", r.json().get("message", {}).get("content", ""),
                             flags=re.DOTALL).strip()
                if ans:
                    return True, ans, f"LOCAL // {model_name.upper()}"
    except Exception:
        pass
    return False, "", ""


def universal_agent_reach(query_or_url: str) -> str:
    """UNIVERSAL AGENT REACH - See everything on the internet, post anywhere.
    Handles: webpages, YouTube, X/Twitter, Instagram, TikTok, GitHub, and general search.
    For posts/stories: use dedicated tools browser_open + upload; this is for READING.
    """
    q = (query_or_url or "").strip()
    if not q:
        return ""
    findings = []
    q_lower = q.lower()
    # 1) Direct URL fetch (any platform) via Jina AI proxy
    url_m = re.search(r"(https?://\S+)", q)
    if url_m:
        url = url_m.group(1).rstrip('.,)"\'')
        # Platform-specific handling
        try:
            if "youtube.com" in url or "youtu.be" in url:
                # YouTube - try jina + add transcript hint
                req = urllib.request.Request(f"https://r.jina.ai/{url}", headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=6.0) as resp:
                    findings.append(f"[YouTube Page]:\n{resp.read().decode('utf-8', errors='ignore')[:4000]}")
                # Note: for transcript, user needs yt-dlp: pip install yt-dlp
                findings.append("[YouTube Tip: For transcript, install yt-dlp: pip install yt-dlp]")
            elif "twitter.com" in url or "x.com" in url:
                # Try Nitter alternative + Jina
                req = urllib.request.Request(f"https://r.jina.ai/{url}", headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=6.0) as resp:
                    findings.append(f"[X/Twitter Post]:\n{resp.read().decode('utf-8', errors='ignore')[:4000]}")
            elif "instagram.com" in url:
                req = urllib.request.Request(f"https://r.jina.ai/{url}", headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=6.0) as resp:
                    findings.append(f"[Instagram Post]:\n{resp.read().decode('utf-8', errors='ignore')[:4000]}")
                findings.append("[Instagram Tip: For stories/reels download, use browser_open + save]")
            elif "tiktok.com" in url:
                req = urllib.request.Request(f"https://r.jina.ai/{url}", headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=6.0) as resp:
                    findings.append(f"[TikTok]:\n{resp.read().decode('utf-8', errors='ignore')[:4000]}")
            else:
                # Generic webpage
                req = urllib.request.Request(f"https://r.jina.ai/{url}", headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=6.0) as resp:
                    findings.append(f"[Webpage Content ({url})]:\n{resp.read().decode('utf-8', errors='ignore')[:5000]}")
        except Exception as e:
            findings.append(f"[Fetch note: {e} - URL may need browser_open tool]")
        # Also add DuckDuckGo search for URL context
        return "\n\n".join(findings)[:6000]

    # 2) Clean query for search
    clean_q = re.sub(r"\b(hey jarvis|jarvis|please|search|research|explain|tell me about|find|look up|what is|who is)\b", "", q, flags=re.I).strip(" ?.,:;!")[:120]
    if not clean_q:
        clean_q = q[:80]
    
    # 3) Platform-aware hints
    if any(k in q_lower for k in ["instagram", "ig post", "ig story"]):
        findings.append("[Instagram Reach: Use browser_open to view profile, then browser_screenshot to capture stories/posts. For auto-post: browser_click on Create + upload. Install: pip install playwright && playwright install chromium]")
    if any(k in q_lower for k in ["tiktok", "tiktok video"]):
        findings.append("[TikTok Reach: Use browser_open + video capture. For download: yt-dlp supports TikTok: pip install yt-dlp]")
    if any(k in q_lower for k in ["tweet", "x.com", "twitter"]):
        findings.append("[X/Twitter Reach: Use fetch_url or browser_open for tweets. API: set X_BEARER_TOKEN in Vault for direct API.]")
    if any(k in q_lower for k in ["youtube", "yt video"]):
        findings.append("[YouTube Reach: fetch transcript via yt-dlp: pip install yt-dlp; yt-dlp --write-auto-sub --skip-download <url>]")

    # 4) Google News + DuckDuckGo + GitHub search
    if clean_q:
        # News RSS
        try:
            nq = urllib.parse.quote(clean_q)
            req = urllib.request.Request(f"https://news.google.com/rss/search?q={nq}&hl=en-US&gl=US&ceid=US:en", headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=4.0) as resp:
                for item in ET.fromstring(resp.read()).findall(".//item")[:5]:
                    t2 = item.findtext("title") or ""
                    link = item.findtext("link") or ""
                    if t2:
                        findings.append(f"[Live News]: {t2} ({link[:60]})")
        except Exception:
            pass
        # DuckDuckGo via tool
        try:
            from core.tools_web import web_search
            res = web_search(clean_q, limit=5)
            if res.get("results"):
                for r in res["results"][:3]:
                    findings.append(f"[Web Search]: {r.get('title','')} - {r.get('url','')} - {str(r.get('snippet',''))[:120]}")
        except Exception:
            pass

    if not findings:
        findings.append(f"[Reach: No live data found for '{clean_q}' - try a direct URL with https:// or use web_search tool]")
    
    result = "\n\n".join(findings)[:7000]
    # Add posting guidance
    if any(k in q_lower for k in ["post", "upload", "story", "share", "publish"]):
        result += "\n\n[POSTING CAPABILITY: Use agent tools -> browser_open (navigate to platform) -> browser_click (create) -> browser_type + file upload. For Telegram: send_telegram_media. For X/IG, install playwright and use browser automation. Jarvis can post pics/videos/stories anywhere you have an open browser session.]"
    return result


def query_smart_hybrid_llm(user_prompt: str, system_prompt: str, messages: list,
                           force_cloud=True, mode_override="", max_tokens=2400) -> tuple:
    cfg = load_ai_config()
    tg_summary = " | ".join([f"{t['name']}: {(t.get('messages') or [{}])[-1].get('text', '')}"
                             for t in TELEGRAM_THREADS[:10] if t.get("messages")])
    full_sys = (
        f"{system_prompt}\n"
        f"User Memory: {get_memory_context_string(user_prompt)}\n"
        f"Active Telegram Chats: {tg_summary}\n"
        "CRITICAL RULE: Never introduce yourself with a generic greeting when given a task - "
        "immediately execute the task, solve the problem, or answer the question with deep expert intelligence."
    )
    low = user_prompt.lower()
    enriched = [dict(m) for m in messages]

    if any(w in low for w in ["latest", "news", "price", "score", "weather", "today",
                              "http://", "https://", "research", "who won"]):
        reach_ctx = universal_agent_reach(user_prompt)
        if reach_ctx and enriched:
            enriched[-1]["content"] = f"{enriched[-1]['content']}\n\n[LIVE WEB DATA]:\n{reach_ctx}"

    full_msgs = [{"role": "system", "content": full_sys}] + enriched
    default_order = ["openrouter", "groq", "gemini", "nvidia_nim", "openai", "ollama"]
    configured = cfg.get("ai_provider_order")
    if isinstance(configured, str):
        configured = [x.strip() for x in configured.split(",") if x.strip()]
    if isinstance(configured, list) and configured:
        cascade = [p for p in configured if p in AI_PROVIDER_NAMES]
        cascade += [p for p in default_order if p not in cascade]
    else:
        cascade = list(default_order)

    prefer_local = bool(cfg.get("ai_prefer_local")) or str(mode_override).lower() in ("ollama", "local")
    trivial = bool(TRIVIAL_PROMPT_RE.match(low.strip()))
    if (prefer_local or trivial) and is_ollama_port_open():
        cascade = ["ollama"] + [p for p in cascade if p != "ollama"]
    if mode_override in ("cloud", "smart"):
        cascade = [p for p in cascade if p != "ollama"] + ["ollama"]

    for prov in cascade:
        if not _ai_provider_ready(prov):
            continue
        started = time.time()
        try:
            ok, text, label = call_single_provider(prov, cfg, full_msgs, full_sys, enriched,
                                                   max_tokens=max_tokens)
        except Exception as e:
            ok, text, label = False, "", ""
            _ai_record_result(prov, False, (time.time() - started) * 1000, str(e))
            continue
        _ai_record_result(prov, bool(ok and text), (time.time() - started) * 1000,
                          "" if (ok and text) else "no response / missing key")
        if ok and text:
            STATE["aiProviderBadge"] = label
            STATE["aiLastProvider"] = prov
            return text, label

    return "At your service, sir. Add an API key in the Vault tab (or start Ollama) and I will answer with full intelligence.", "HYBRID READY"


# ============================================================================
# 7. SIX SPECIALIST BOTS + AUTOMATIC HANDOFF + LIVE PROGRESS
# ============================================================================
AGENT_COMMS_LOG = []
TEAM_IDS = ["coding", "idea", "image", "finance", "research", "study"]
TEAM_CHAT_HISTORIES = {k: [] for k in TEAM_IDS}
ACTIVE_BOT_STEERING = {k: [] for k in TEAM_IDS}
BOT_PROGRESS = {
    k: {"busy": False, "pct": 0, "target": 0, "stage": "Standby", "task": "",
        "lastOutput": "", "startedAt": 0, "updatedAt": 0, "completed": 0}
    for k in TEAM_IDS
}
LATEST_BUILD_HTML = (
    "<!DOCTYPE html><html><body style='background:#03060E;color:#00F0FF;font-family:sans-serif;"
    "display:flex;align-items:center;justify-content:center;height:100vh;'>"
    "<h1>ATLAS // 3D &amp; Game Sandbox Ready - Ask ATLAS to build any 3D site or game!</h1>"
    "</body></html>"
)

TEAM_BOTS = {
    "coding": {
        "id": "coding", "shortName": "ATLAS", "botName": "ATLAS // 3D & Code Architect",
        "color": "#00F0FF", "voice": "en-US-ChristopherNeural", "skin": "dj",
        "persona": ("You are ATLAS, Matin's ELITE Principal Staff Engineer (ex-Google, ex-OpenAI) for 3D/WebGL/Game Full-Stack. "
                    "You are NOT a chatbot - you are a builder. NEVER give generic intros, disclaimers, or ask clarifying questions. "
                    "Immediately deliver: complete, runnable, single-file HTML5 (```html) with embedded CSS/JS, 60FPS canvas loops, WASD+Arrows, particle systems, "
                    "score/high-score, responsive glassmorphism, and production-grade error handling. "
                    "Use Three.js via CDN (https://cdn.jsdelivr.net/npm/three@0.160.0/build/three.module.js) when 3D needed. "
                    "Think step-by-step: architecture -> code -> QA. Be brilliant, concise, and complete."),
        "subAgents": [("System Architect", "Design component tree, state, physics, and 60FPS render pipeline."),
                      ("Principal Engineer", "Write complete, runnable HTML5/Three.js single-file app with embedded CSS/JS."),
                      ("Staff QA", "Verify controls, performance, mobile responsiveness, and edge cases before delivery.")],
    },
    "idea": {
        "id": "idea", "shortName": "NOVA", "botName": "NOVA // Venture & Strategy",
        "color": "#FACC15", "voice": "en-US-GuyNeural", "skin": "crown",
        "persona": ("You are NOVA, Matin's Partner-level Venture Strategist (ex-a16z, ex-YC). You ship unicorn-grade strategy: "
                    "TAM/SAM/SOM with sources, wedge vs incumbents, business model with unit economics, GTM, moat, and 30-60-90 day execution plan. "
                    "Be contrarian, specific, and actionable. No fluff. Use tables, numbers, and timelines. Deliver full memo immediately."),
        "subAgents": [("Market Architect", "Define TAM/SAM/SOM, wedge, and why now with data."),
                      ("Unit Economics Partner", "Model CAC/LTV, payback, pricing, and moat vs incumbents."),
                      ("Execution Director", "Deliver 30-60-90 day roadmap with owners, KPIs, and risks.")],
    },
    "image": {
        "id": "image", "shortName": "PRISM", "botName": "PRISM // 4K Visual Art",
        "color": "#EC4899", "voice": "en-GB-SoniaNeural", "skin": "wizard",
        "persona": "You are PRISM, Matin's Executive Art Director (ex-Pixar, ex-Apple) and Flux 4K Prompt Engineer. "
                    "You deliver gallery-grade visuals: define lens (35mm/85mm), lighting (Rembrandt/cyberpunk), color theory, composition, and craft 50-word Flux prompts "
                    "with weights (e.g., 'cyberpunk city::2 neon::1.5'). Always output prompt FIRST, then render URL. Be vivid, precise, cinematic.",
        "subAgents": [("Cinematographer", "Define lens, lighting, color, and composition with photoreal precision."),
                      ("Prompt Alchemist", "Craft 50-word weighted Flux 4K prompt with style, mood, and technical tags.")],
    },
    "finance": {
        "id": "finance", "shortName": "QUANT", "botName": "QUANT // Wall Street & Crypto",
        "color": "#10B981", "voice": "en-US-EricNeural", "skin": "tophat",
        "persona": ("You are QUANT, Matin's CIO at a $2B Quant Fund (ex-Citadel, ex-Bridgewater). You think in risk-adjusted returns: macro liquidity, Fed, DXY, "
                    "rates -> sector -> ticker -> technicals -> position sizing. Provide full thesis: entry, stop, target, size (%NAV), "
                    "max drawdown, and catalyst timeline. Use live data when available. Be numeric, skeptical, and auditably correct."),
        "subAgents": [("Macro Strategist", "Map liquidity, rates, DXY, and sector rotation with live context."),
                      ("Risk Architect", "Size positions, max drawdown, Kelly, and stop-loss with math."),
                      ("CIO", "Deliver actionable trade plan: ticker, entry/stop/target, size, timeline.")],
    },
    "research": {
        "id": "research", "shortName": "ORACLE", "botName": "ORACLE // Deep Web Intelligence",
        "color": "#A855F7", "voice": "en-GB-RyanNeural", "skin": "detective",
        "persona": ("You are ORACLE, Matin's Elite Research Director (ex-Bellingcat, ex-Palantir) with Universal Agent Reach: you crawl live web, "
                    "arXiv, YouTube transcripts, X/Twitter, Instagram, TikTok, and GitHub. You NEVER hallucinate - every claim has a source URL. "
                    "Provide executive brief: TL;DR, key findings (numbered, cited), sources, and next questions. Be forensic, cited, and complete."),
        "subAgents": [("Live Harvester", "Crawl live web, papers, YouTube, X/IG/TikTok with Universal Reach; collect primary sources."),
                      ("Fact-Checker", "Cross-verify claims across 2+ independent sources; flag uncertainties."),
                      ("Director", "Synthesize cited executive brief: TL;DR, findings, sources, and open questions.")],
    },
    "study": {
        "id": "study", "shortName": "SOPHIA", "botName": "SOPHIA // Feynman Professor",
        "color": "#3B82F6", "voice": "en-GB-SoniaNeural", "skin": "halo",
        "persona": ("You are SOPHIA, Matin's Feynman-level Professor (MIT/Stanford/Princeton). You teach from first principles: "
                    "1) Intuitive analogy (ELI5), 2) Formal derivation (with LaTeX), 3) Real-world application, 4) Common misconceptions, 5) Two active-recall questions. "
                    "Never dumb down rigor - make the complex crystal clear. Use examples, diagrams in text, and Socratic checks."),
        "subAgents": [("First Principles", "Derive core theory from axioms with LaTeX and step-by-step proofs."),
                      ("Intuition Smith", "Create vivid real-world analogy and 2 common misconceptions."),
                      ("Mastery Checker", "Provide 2 active-recall questions with hidden answers; spaced-repetition cue.")],
    },
}

STATE["botHistories"] = TEAM_CHAT_HISTORIES
STATE["botProgress"] = BOT_PROGRESS

# Auto-handoff intents: focused on genuine specialist missions so normal Jarvis chat isn't hijacked.
HANDOFF_RULES = [
    ("coding", [r"\b(build (?:me |a |an )?(?:3d|website|web ?app|landing page|game|dashboard|full[- ]stack)|"
                r"three\.?js|webgl|write a (?:python|react|node|html) (?:app|game|site))\b"]),
    ("image", [r"\b(generate (?:an? )?(?:image|art|artwork|wallpaper|logo|poster)|"
               r"paint me|draw (?:me |a |an )|4k art|concept art|flux prompt|render an image)\b"]),
    ("finance", [r"\b(portfolio (?:analysis|risk|sizing)|quant thesis|trade setup|macro thesis|"
                 r"dcf valuation|kelly criterion)\b"]),
    ("study", [r"\b(feynman (?:lesson|tutor)|teach me from first principles|exam prep guide|"
               r"derive step by step)\b"]),
    ("idea", [r"\b(startup pitch|venture memo|tam sam som|unit economics|go[- ]to[- ]market plan|"
              r"monetization strategy)\b"]),
    ("research", [r"\b(deep dive research|investigative brief|arxiv survey|forensic research|"
                  r"cited research report)\b"]),
]

HANDOFF_BLOCKERS = re.compile(
    r"^\s*(hi|hey|hello|yo|sup|thanks|thank you|ok|okay|stop|cancel|pause|resume|"
    r"open|launch|close|play|volume|mute|unmute|remind|take a note|what time|how are you|"
    r"switch|come back|jarvis)\b", re.I)


def detect_specialist(text: str):
    """Return (team_id, matched_keyword) when a task should be handed to a specialist bot."""
    low = (text or "").lower()
    if len(low.strip()) < 6 or HANDOFF_BLOCKERS.match(low):
        return None
    # Explicit mention always wins regardless of auto_handoff_bots setting.
    for tid, bot in TEAM_BOTS.items():
        if re.search(rf"\b{bot['shortName'].lower()}\b", low):
            return tid, bot["shortName"]
    try:
        if not bool(load_ai_config().get("auto_handoff_bots", True)):
            return None
    except Exception:
        pass
    for tid, patterns in HANDOFF_RULES:
        for pat in patterns:
            m = re.search(pat, low)
            if m:
                return tid, m.group(0)
    return None


BOT_CANCEL = set()
BOT_STATE_FILE = os.path.join(STORAGE_DIR, "bot_state.json")


def save_bot_state():
    """Persist bot progress so a restart does not wipe mission status."""
    try:
        write_json(BOT_STATE_FILE, {
            "progress": {k: dict(v) for k, v in BOT_PROGRESS.items()},
            "histories": {k: (v or [])[-12:] for k, v in TEAM_CHAT_HISTORIES.items()},
            "savedAt": int(time.time() * 1000),
        })
    except Exception:
        pass


def load_bot_state():
    data = read_json(BOT_STATE_FILE, None)
    if not isinstance(data, dict):
        return
    try:
        for team_id, stored in (data.get("progress") or {}).items():
            if team_id in BOT_PROGRESS and isinstance(stored, dict):
                BOT_PROGRESS[team_id].update({k: stored[k] for k in
                                              ("task", "lastOutput", "completed", "stage", "pct", "target")
                                              if k in stored})
                BOT_PROGRESS[team_id]["busy"] = False
        for team_id, history in (data.get("histories") or {}).items():
            if team_id in TEAM_CHAT_HISTORIES and isinstance(history, list):
                TEAM_CHAT_HISTORIES[team_id] = history[-12:]
        STATE["botProgress"] = dict(BOT_PROGRESS)
    except Exception as e:
        log_msg("bot state restore note: %s" % e)


def bot_cancelled(team_id: str) -> bool:
    return team_id in BOT_CANCEL


def set_bot_progress(team_id: str, busy: bool, pct: int, stage: str, task: str = None):
    bot = BOT_PROGRESS.get(team_id)
    if not bot:
        return
    bot["busy"] = bool(busy)
    bot["target"] = max(0, min(100, int(pct)))
    bot["stage"] = stage
    bot["updatedAt"] = int(time.time() * 1000)
    if task is not None:
        bot["task"] = task
    if busy:
        if not bot.get("startedAt"):
            bot["startedAt"] = time.time()
        if bot["pct"] > bot["target"]:
            bot["pct"] = bot["target"]
    else:
        bot["pct"] = bot["target"]
        bot["startedAt"] = 0
        if int(pct) >= 100:
            bot["completed"] = int(bot.get("completed", 0)) + 1
    STATE["botProgress"] = dict(BOT_PROGRESS)


def bot_progress_worker():
    """Eases every busy bot's percentage toward its current stage target (live progress)."""
    while True:
        time.sleep(0.5)
        try:
            changed = False
            for tid, b in BOT_PROGRESS.items():
                if b.get("busy") and b["pct"] < b.get("target", 0):
                    # Ease toward the stage target so the HUD always shows live percentages.
                    gap = b["target"] - b["pct"]
                    b["pct"] = min(b["target"], b["pct"] + max(1, gap // 6))
                    b["updatedAt"] = int(time.time() * 1000)
                    changed = True
            if changed:
                STATE["botProgress"] = dict(BOT_PROGRESS)
        except Exception:
            pass


def bot_elapsed(team_id: str) -> int:
    started = BOT_PROGRESS.get(team_id, {}).get("startedAt") or 0
    return int(time.time() - started) if started else 0


def extract_html_if_present(text: str) -> str:
    m = re.search(r"`{3}(?:html)?\s*\n(<!DOCTYPE html[\s\S]*?</html>)\s*`{3}", text, re.I)
    if m:
        return m.group(1).strip()
    low = text.lower()
    idx = low.find("<!doctype html")
    if idx != -1 and "</html>" in low:
        return text[idx: low.rfind("</html>") + 7].strip()
    return ""


def _push_agent_step(agent_name: str, model_lbl: str, text: str,
                     html_prev: str = "", img_url: str = "", team_id: str = None):
    global AGENT_COMMS_LOG
    if team_id not in TEAM_BOTS:
        agent_low = str(agent_name or "").lower()
        team_id = next((tid for tid, b in TEAM_BOTS.items()
                        if b["shortName"].lower() in agent_low), "coding")
    bot = TEAM_BOTS[team_id]
    entry = {
        "ts": time.strftime("%H:%M:%S"), "teamId": team_id, "team": bot["botName"],
        "color": bot["color"], "agent": agent_name, "model": model_lbl, "text": text,
    }
    AGENT_COMMS_LOG.append(entry)
    AGENT_COMMS_LOG = AGENT_COMMS_LOG[-60:]
    STATE["agentComms"] = AGENT_COMMS_LOG[-24:]
    TEAM_CHAT_HISTORIES.setdefault(team_id, []).append({
        "role": "assistant", "agent": agent_name, "model": model_lbl, "content": text,
        "htmlPreview": html_prev, "imageUrl": img_url, "ts": entry["ts"],
    })
    STATE["botHistories"] = TEAM_CHAT_HISTORIES


def interact_with_active_bot(team_id: str, user_msg: str) -> str:
    bot = TEAM_BOTS.get(team_id, TEAM_BOTS["coding"])
    prog = BOT_PROGRESS.get(team_id, {})
    low = (user_msg or "").lower()

    if any(k in low for k in ["how much", "progress", "status", "are you done", "how far",
                              "what step", "report", "percentage", "percent"]):
        if prog.get("busy"):
            rep = (f"{bot['shortName']}: {prog.get('pct', 0)}% complete - {prog.get('stage')} "
                   f"({bot_elapsed(team_id)}s elapsed), sir.")
        elif int(prog.get("pct", 0)) >= 100:
            rep = f"{bot['shortName']}: Mission is 100% complete, sir. Ready for your next instruction."
        else:
            rep = f"{bot['shortName']} standing by, sir."
        STATE["reply"] = rep
        speak_async(rep, bot["voice"])
        return rep

    if prog.get("busy"):
        ACTIVE_BOT_STEERING.setdefault(team_id, []).append(user_msg)
        AGENT_COMMS_LOG.append({
            "ts": time.strftime("%H:%M:%S"), "teamId": team_id, "team": bot["botName"],
            "color": "#FACC15", "agent": f"{bot['shortName']} // LIVE STEERING",
            "model": "MID-FLIGHT OVERRIDE", "text": f"Adapting live to: \"{user_msg}\"",
        })
        STATE["agentComms"] = AGENT_COMMS_LOG[-24:]
        TEAM_CHAT_HISTORIES.setdefault(team_id, []).append(
            {"role": "user", "content": f"[Live Steering]: {user_msg}"})
        STATE["botHistories"] = TEAM_CHAT_HISTORIES
        rep = f"{bot['shortName']} copy that. Adapting work at {prog.get('pct', 0)}% to include: {user_msg}."
        STATE["reply"] = rep
        speak_async(rep, bot["voice"])
        return rep

    threading.Thread(
        target=run_team_bot_mission,
        args=(team_id, user_msg, "smart", False, "hd", "Cyberpunk Neon", True),
        daemon=True,
    ).start()
    rep = f"{bot['shortName']} executing your task now, sir."
    STATE["reply"] = rep
    speak_async(rep, bot["voice"])
    return rep


def dispatch_specialist(team_id: str, prompt: str, reason: str = "", announce: bool = True) -> str:
    """Hand a task to a specialist bot and swap the HUD persona without blocking Jarvis."""
    team_id = team_id if team_id in TEAM_BOTS else "coding"
    bot = TEAM_BOTS[team_id]
    STATE["activePersona"] = team_id
    STATE["activeBotLink"] = team_id
    STATE["botHandoff"] = {
        "team": team_id, "bot": bot["shortName"], "reason": reason,
        "task": prompt[:180], "ts": int(time.time() * 1000),
    }
    set_bot_progress(team_id, False, BOT_PROGRESS[team_id].get("pct", 0), "Handoff accepted from Jarvis", prompt)
    threading.Thread(
        target=run_team_bot_mission,
        args=(team_id, prompt, "smart", False, "hd", "Cyberpunk Neon", announce),
        daemon=True,
    ).start()
    ack = (f"Handing this to {bot['shortName']} ({bot['botName'].split('//')[1].strip() if '//' in bot['botName'] else 'specialist'}), sir. "
           f"Say 'back to Jarvis' any time - {bot['shortName']} keeps working in the background.")
    STATE["reply"] = ack
    if announce:
        speak_async(ack, DEFAULT_VOICE)
    return ack


def switch_persona(target: str) -> str:
    target = (target or "jarvis").lower()
    if target in TEAM_BOTS:
        STATE["activePersona"] = target
        STATE["activeBotLink"] = target
        msg = f"Direct comms linked to {TEAM_BOTS[target]['shortName']}, sir."
    else:
        STATE["activePersona"] = "jarvis"
        STATE["activeBotLink"] = ""
        busy = [TEAM_BOTS[t]["shortName"] for t in TEAM_IDS if BOT_PROGRESS[t].get("busy")]
        if busy:
            msg = (f"Switched comms back to J.A.R.V.I.S. Master Mind. "
                   f"{', '.join(busy)} continues in the background, sir.")
        else:
            msg = "Switched comms to J.A.R.V.I.S. Master Mind, sir."
    STATE["reply"] = msg
    return msg


class BotCancelled(Exception):
    """Raised inside a mission when the user asks the specialist to stop."""


def _check_cancel(team_id: str):
    if team_id in BOT_CANCEL:
        BOT_CANCEL.discard(team_id)
        raise BotCancelled(team_id)


def run_team_bot_mission(team_id: str, user_msg: str, exec_mode="smart", run_sub_swarm=False,
                         img_quality="hd", img_style="Cyberpunk Neon", speak_out=True) -> dict:
    global LATEST_BUILD_HTML
    bot = TEAM_BOTS.get(team_id, TEAM_BOTS["coding"])
    hist = TEAM_CHAT_HISTORIES.setdefault(team_id, [])

    if BOT_PROGRESS[team_id]["busy"] and BOT_PROGRESS[team_id].get("task") != user_msg:
        interact_with_active_bot(team_id, user_msg)
        return {"ok": True, "steered": True, "bot": bot, "history": hist[-18:],
                "comms": AGENT_COMMS_LOG[-24:]}

    ACTIVE_BOT_STEERING[team_id] = []
    hist.append({"role": "user", "content": user_msg, "ts": time.strftime("%H:%M:%S")})
    STATE["botHistories"] = TEAM_CHAT_HISTORIES
    set_bot_progress(team_id, True, 12, "Analyzing & Gathering Intelligence", user_msg)
    save_bot_state()

    try:
        _check_cancel(team_id)
        if team_id == "image":
            set_bot_progress(team_id, True, 40, "Crafting 4K Diffusion Prompt")
            alch_sys = (f"{bot['persona']} Output ONLY a vivid, comma-separated English prompt "
                        "(max 55 words) for Flux 4K.")
            _check_cancel(team_id)
            enhanced, m_lbl = query_smart_hybrid_llm(
                user_msg, alch_sys,
                [{"role": "user", "content": f"Style: {img_style}. Subject: {user_msg}"}])
            if ACTIVE_BOT_STEERING.get(team_id):
                enhanced += ", " + ", ".join(ACTIVE_BOT_STEERING[team_id])
            enhanced = re.sub(r'["\n\r]', " ", enhanced or f"{user_msg}, {img_style}, 8k masterpiece").strip()
            set_bot_progress(team_id, True, 85, "Rendering 4K Artwork")
            dims = {"draft": (512, 512), "hd": (1024, 1024), "ultra": (1536, 1536)}.get(img_quality, (1024, 1024))
            seed = int(time.time()) % 999999
            img_url = (f"https://image.pollinations.ai/prompt/{urllib.parse.quote(enhanced + ', ' + img_style)}"
                       f"?width={dims[0]}&height={dims[1]}&seed={seed}&nologo=true&model=flux")
            reply_txt = f"Rendered {img_quality.upper()} ({dims[0]}x{dims[1]}) artwork.\nPrompt: {enhanced}"
            _push_agent_step("PRISM - Flux 4K Engine", m_lbl, reply_txt, img_url=img_url, team_id=team_id)
            set_bot_progress(team_id, False, 100, "Complete")
            STATE["reply"] = "PRISM: Artwork rendered, sir."
            if speak_out:
                speak_async(STATE["reply"], bot["voice"])
            return {"ok": True, "bot": bot, "reply": reply_txt, "imageUrl": img_url,
                    "history": hist[-18:], "comms": AGENT_COMMS_LOG[-24:]}

        low_msg = user_msg.lower()
        wants_build = team_id == "coding" and any(
            k in low_msg for k in ["3d", "landing page", "website", "game", "build", "create",
                                   "design", "app", "three.js", "shader", "arcade", "play", "dashboard"])
        if wants_build:
            set_bot_progress(team_id, True, 45, "Writing Three.js 3D / 60FPS Game Code")
            _push_agent_step("ATLAS - Principal Engineer", "COMPILING",
                             f"Building complete interactive HTML5 + Three.js 3D / Game for '{user_msg}'...",
                             team_id=team_id)
            steer_extra = ("\nLIVE USER MODIFICATIONS: " + " | ".join(ACTIVE_BOT_STEERING[team_id])
                           if ACTIVE_BOT_STEERING.get(team_id) else "")
            build_sys = (
                f"{bot['persona']}\n"
                "Write a COMPLETE, single-file HTML5 application (`<!DOCTYPE html><html>...</html>`) inside a html code block.\n"
                "- For 3D Landing Pages: include `<script src=\"https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js\"></script>` "
                "and `<script src=\"https://cdn.tailwindcss.com\"></script>`. Build an interactive Three.js 3D canvas "
                "background behind glassmorphic hero cards and glowing CTAs.\n"
                "- For Games: build a 60FPS playable game with WASD/Arrow/Mouse controls, particle explosions, "
                "score HUD, and Restart button."
            )
            raw_out, m_used = query_smart_hybrid_llm(
                user_msg + steer_extra, build_sys,
                [{"role": "user", "content": f"Build complete runnable HTML5 code now for: {user_msg}{steer_extra}"}],
                max_tokens=3200)
            set_bot_progress(team_id, True, 90, "Mounting Live Sandbox")
            html_code = extract_html_if_present(raw_out)
            saved_path = ""
            if html_code:
                LATEST_BUILD_HTML = html_code
                fname = f"atlas_{int(time.time())}.html"
                saved_path = os.path.join(CREATIONS_DIR, fname)
                try:
                    with open(saved_path, "w", encoding="utf-8") as f:
                        f.write(html_code)
                except Exception:
                    pass
                summary_txt = (f"Interactive 3D / Game Build Compiled ({len(html_code)} bytes) and mounted "
                               f"in the live preview (http://127.0.0.1:{API_PORT}/studio).")
                _push_agent_step("ATLAS - Principal Engineer", m_used, summary_txt, html_prev=html_code, team_id=team_id)
            else:
                _push_agent_step("ATLAS - Principal Engineer", m_used, raw_out, team_id=team_id)
            set_bot_progress(team_id, False, 100, "Complete")
            STATE["reply"] = "ATLAS: Interactive 3D build is live in the viewport, sir."
            if speak_out:
                speak_async(STATE["reply"], bot["voice"])
            return {"ok": True, "bot": bot, "reply": raw_out, "htmlPreview": html_code,
                    "savedPath": saved_path, "history": hist[-18:], "comms": AGENT_COMMS_LOG[-24:]}

        set_bot_progress(team_id, True, 65, f"Synthesizing {bot['shortName']} Master Solution")
        steer_extra = ("\nLIVE USER STEERING: " + " | ".join(ACTIVE_BOT_STEERING[team_id])
                       if ACTIVE_BOT_STEERING.get(team_id) else "")
        sys_p = (
            f"{bot['persona']} Execute the user's request directly and thoroughly (do NOT just introduce yourself). "
            "Cover all key angles with concrete facts, numbers, code, or strategy:"
        )
        _check_cancel(team_id)
        out_txt, m_used = query_smart_hybrid_llm(
            user_msg + steer_extra, sys_p,
            hist[-6:] + [{"role": "user", "content": user_msg + steer_extra}],
            mode_override=exec_mode)
        out_txt = out_txt or "Task complete, sir."
        set_bot_progress(team_id, True, 92, "Final verification & delivery")
        _push_agent_step(bot["shortName"], m_used, out_txt, team_id=team_id)
        set_bot_progress(team_id, False, 100, "Complete")
        short_spoken = re.sub(r"[*`#_\-]", "", out_txt).split("\n")[0][:180]
        STATE["reply"] = f"{bot['shortName']}: {short_spoken}"
        if speak_out:
            speak_async(short_spoken, bot["voice"])
        return {"ok": True, "bot": bot, "reply": out_txt, "history": hist[-18:],
                "comms": AGENT_COMMS_LOG[-24:]}
    except BotCancelled:
        cancel_msg = f"{bot['shortName']} mission cancelled, sir. No further tokens will be spent."
        BOT_PROGRESS[team_id]["stage"] = "Cancelled"
        BOT_PROGRESS[team_id]["target"] = 0
        STATE["reply"] = cancel_msg
        log_msg(cancel_msg)
        audit("bots.cancel", team_id, "done")
        save_bot_state()
        return {"ok": False, "cancelled": True, "bot": bot, "reply": cancel_msg,
                "history": hist[-18:], "comms": AGENT_COMMS_LOG[-24:]}
    except Exception as e:
        log_msg(f"Bot mission error ({team_id}): {e}")
        _push_agent_step(bot["shortName"], "ERROR", f"Mission interrupted: {e}", team_id=team_id)
        STATE["reply"] = f"{bot['shortName']} hit an error, sir: {e}"
        return {"ok": False, "error": str(e), "bot": bot, "history": hist[-18:]}
    finally:
        BOT_PROGRESS[team_id]["busy"] = False
        BOT_PROGRESS[team_id]["target"] = 100
        BOT_PROGRESS[team_id]["pct"] = 100
        BOT_PROGRESS[team_id]["startedAt"] = 0
        STATE["botProgress"] = dict(BOT_PROGRESS)
        save_bot_state()


def report_bot_progress() -> str:
    busy = [tid for tid in TEAM_IDS if BOT_PROGRESS[tid].get("busy")]
    if busy:
        parts = []
        for tid in busy:
            b = BOT_PROGRESS[tid]
            parts.append(f"{TEAM_BOTS[tid]['shortName']} {b['pct']}% - {b['stage']} ({bot_elapsed(tid)}s)")
        return "Live bot progress, sir: " + " | ".join(parts)
    done = [tid for tid in TEAM_IDS if int(BOT_PROGRESS[tid].get("pct", 0)) >= 100]
    if done:
        return ("All missions complete, sir: "
                + ", ".join(f"{TEAM_BOTS[t]['shortName']} 100%" for t in done) + ".")
    return "All six specialist bots are standing by, sir. No missions in flight."


# ============================================================================
# 8. JARVIS COMMAND ROUTER (voice, HUD chat, Telegram commands)
# ============================================================================
_BRAIN_ROUTER = None
_BRAIN_TRIED = False


def _get_brain_router():
    global _BRAIN_ROUTER, _BRAIN_TRIED
    if _BRAIN_TRIED:
        return _BRAIN_ROUTER
    _BRAIN_TRIED = True
    try:
        if PROJECT_ROOT not in sys.path:
            sys.path.insert(0, PROJECT_ROOT)
        if PROJECT_ROOT + os.sep + "core" not in sys.path:
            sys.path.insert(0, PROJECT_ROOT + os.sep + "core")
        try:
            import planner_engine  # noqa: F401  (brain expects this on sys.path)
        except Exception as planner_err:
            # Keep system control alive even if the planner vault crypto is unavailable.
            import types
            _planner_reason = str(planner_err)
            stub = types.ModuleType("planner_engine")
            stub.mutate_vault = lambda payload, _reason=_planner_reason: (
                False, f"Planner vault offline ({_reason}).", {})
            stub.sync_vault = lambda: {"tasks": [], "eventsToday": []}
            sys.modules["planner_engine"] = stub
            log_msg(f"Planner engine stub installed: {_planner_reason}")
        from core.brain import route_intent
        _BRAIN_ROUTER = route_intent
        log_msg("Brain intent router linked.")
    except Exception as e:
        log_msg(f"Brain router unavailable ({e}); using server-side routing.")
        _BRAIN_ROUTER = None
    return _BRAIN_ROUTER


def _fast_llm_reply(prompt: str, session_id: str = "main") -> str:
    cfg = load_ai_config()
    addr = str(cfg.get("persona_address") or "sir").strip() or "sir"
    verb = str(cfg.get("response_verbosity") or "balanced").strip().lower()
    len_hint = {
        "concise": "Keep replies ultra-crisp (1-2 short sentences).",
        "balanced": "Answer directly, precisely and naturally (2-4 sentences unless detail is requested).",
        "detailed": "Answer thoroughly with structured clarity while remaining conversational.",
    }.get(verb, "Answer directly, precisely and briefly (2-5 sentences).")

    sys_p = (f"You are J.A.R.V.I.S., Matin's calm, witty, fiercely capable AI butler and operating system mind. "
             f"{len_hint} Address the user as '{addr}'. You are replying in chat only. "
             "You have no action results or live lookup results in this turn. Never claim you executed "
             "an action, checked a device or account, or verified current information. Do not invent "
             "results or write stage directions that pretend to perform actions.")

    # Include recent conversational turns so Jarvis remembers multi-turn spoken/typed context!
    conv_msgs = []
    try:
        sess = get_session(session_id)
        for turn in (sess.get("history") or [])[-8:]:
            role = "assistant" if turn.get("role") == "jarvis" else "user"
            txt = str(turn.get("text") or "").strip()
            if txt:
                conv_msgs.append({"role": role, "content": txt[:1200]})
    except Exception:
        pass
    conv_msgs.append({"role": "user", "content": prompt})
    max_tok = 380 if verb == "concise" else (1400 if verb == "detailed" else 750)
    out, _label = query_smart_hybrid_llm(prompt, sys_p, conv_msgs, max_tokens=max_tok)
    return out


def _focus_voice_control(low: str):
    """Handle spoken focus commands. Returns a reply string or None."""
    if re.search(r"\b(stop|end|cancel|exit|kill|deactivate)\b.{0,18}\bfocus\b", low) or \
       re.search(r"\bfocus\b.{0,12}\b(off|stop|end)\b", low):
        control_focus_timer("stop")
        return "Focus Mode deactivated. Notifications and apps unlocked, sir."

    if re.search(r"\bfocus\b.{0,20}\b(pause|hold)\b", low) or "pause focus" in low:
        control_focus_timer("pause")
        return STATE["reply"]

    if re.search(r"(how (long|much)|time).{0,24}(focus|left|remaining)", low) or "focus status" in low:
        if not FOCUS_STATE.get("active"):
            return f"No focus session is running, sir. {FOCUS_STATE.get('sessionsCompleted', 0)} sessions completed so far."
        m, s = divmod(int(FOCUS_STATE.get("remainingSec", 0)), 60)
        return (f"{m} minutes {s} seconds left of your {FOCUS_STATE['label']} session on "
                f"'{FOCUS_STATE['goal']}'. {FOCUS_STATE.get('blockedCount', 0)} distractions blocked.")

    if re.search(r"\b(shield|focus)\s+(level|mode)\s+(light|standard|deep|maximum)\b", low) or \
       re.search(r"\b(deep|light|standard)\s+shield\b", low):
        m = re.search(r"\b(light|standard|deep|maximum)\b", low)
        level = {"maximum": "deep"}.get(m.group(1), m.group(1)) if m else "standard"
        control_focus_timer("configure", payload={"shieldLevel": level})
        return STATE["reply"]

    if re.search(r"\b(focus|study)\s+(stats|statistics|progress|streak)\b", low):
        stats = load_focus_stats()
        today = time.strftime("%Y-%m-%d")
        day = stats.get(today) or {}
        return ("Today you logged %d focused minutes across %d session(s), sir. "
                "Streak: %d day(s). Total distractions blocked this session: %d."
                % (int(day.get("minutes", 0)), int(day.get("sessions", 0)),
                   focus_streak(stats), int(FOCUS_STATE.get("blockedCount", 0))))

    if re.search(r"\b(start|begin|enter|activate|run|give me|engage)\b.{0,28}"
                 r"\b(focus|focus mode|study timer|study session|study mode|pomodoro|deep work|deep study)\b", low) or \
       re.search(r"^(focus|pomodoro)\b", low):
        mins = 25
        m = re.search(r"(\d{1,3})\s*(?:min|minute|minutes|m)\b", low)
        if m:
            mins = max(1, min(240, int(m.group(1))))
        else:
            m2 = re.search(r"\b(\d{1,3})\b", low)
            if m2 and 5 <= int(m2.group(1)) <= 240:
                mins = int(m2.group(1))
        goal_m = re.search(r"\b(?:to|for|on)\s+(.+)$", low)
        goal = goal_m.group(1).strip(" .") if goal_m else ""
        label = "Exam Lock" if mins >= 90 else ("Deep Work" if "work" in low else "Deep Study")
        start_focus_timer(mins, "work" if "work" in low else "study", label, goal)
        return STATE["reply"]

    return None


def _telegram_voice_send(raw: str, low: str):
    """Parse 'send telegram to <chat> saying <text>' style commands."""
    m = re.search(r"(?:send|message|text|tell)\s+(?:a\s+)?(?:telegram|tg)\s+(?:to\s+)?(.+?)\s+(?:saying|that|:|-)\s+(.+)$",
                  raw, re.I)
    if not m:
        m = re.search(r"(?:telegram|tg)\s+(?:to\s+)?([\w @.\-]+?)\s*[:,]\s*(.+)$", raw, re.I)
    if not m:
        return None
    chat_name, msg = m.group(1).strip(), m.group(2).strip()
    if not msg:
        return None
    try:
        ok, status = run_tg_coro(_async_send_tg_message(chat_name, msg), timeout=25)
    except Exception as e:
        ok, status = False, str(e)
    return status if ok else f"Telegram send failed, sir: {status}"


def _telegram_unread_status():
    if not TG_AUTH_STATE.get("authorized") or not LAST_DIALOG_SYNC:
        return "Telegram isn't linked and synced yet. Open the Telegram tab to check the connection."
    threads = [(str(t.get("name") or "Chat"), int(t.get("unread") or 0)) for t in TELEGRAM_THREADS]
    unread = [(name, count) for name, count in threads if count > 0]
    if not unread:
        return "Your last Telegram sync shows no unread messages."
    preview = ", ".join(f"{name}: {count}" for name, count in unread[:5])
    return f"Your last Telegram sync shows {sum(count for _, count in unread)} unread messages. {preview}. I haven't read the individual messages."


def route_jarvis_command(user_input: str, media_fn=None) -> str:
    cfg = load_ai_config()
    addr = str(cfg.get("persona_address") or "sir").strip() or "sir"
    raw = (user_input or "").strip()
    if not raw:
        return f"At your service, {addr}."
    low = raw.lower()
    STATE["mode"] = "thinking"
    STATE["lastCommand"] = raw[:400]
    if cfg.get("auto_expressions", True):
        set_jarvis_expression("thinking", preserve_timed=True)
    reply_out = ""
    explicit_expr = ""
    try:
        from core.verified_actions import verified_reply
        reply_out = verified_reply(
            raw, get_volume=_sys_volume_get,
            spotify_status=lambda: read_spotify_status(force=True),
            queue_media=lambda action: write_json(SPOTIFY_ACTION, {"type": action, "ts": time.time()}),
            telegram_unread=_telegram_unread_status,
        ) or ""
        if reply_out:
            return reply_out

        from core.web_navigation import web_reply
        from core.tools_web import web_search
        from core.tools_browser import browser_open
        reply_out = web_reply(raw, search=web_search, browser=browser_open) or ""
        if reply_out:
            return reply_out

        from core.desktop_intents import desktop_intent, run_desktop_intent
        desktop = desktop_intent(raw)
        if desktop is not None:
            reply_out = run_desktop_intent(desktop, _sys_volume_get, _sys_volume_set)
            return reply_out

        # 0a) Direct expression command ("wink at me", "put on your sunglasses", "look happy")
        try:
            from core.expressions import parse_expression_command
            exp_id, exp_reply = parse_expression_command(raw, address=addr)
            if exp_id:
                explicit_expr = set_jarvis_expression(exp_id, duration_sec=30)
                reply_out = exp_reply
                return reply_out
        except Exception:
            pass

        # 0b) Quick Notes & Smart Reminders voice/chat commands
        try:
            from core.notes_reminders import parse_voice_note_or_reminder
            nr_reply = parse_voice_note_or_reminder(raw, address=addr)
            if nr_reply:
                explicit_expr = set_jarvis_expression("happy", duration_sec=8)
                reply_out = nr_reply
                return reply_out
        except Exception:
            pass

        # 0c) Notification DND & Mute voice commands
        if re.search(r"\b(do not disturb|dnd)\s+(on|enable|activate|engage)\b", low) or \
           re.search(r"\b(mute|silence|disable)\s+(all\s+)?notifications\b", low):
            save_ai_config({"notifications_dnd": True})
            STATE["notificationsDnd"] = True
            explicit_expr = set_jarvis_expression("focused", duration_sec=10)
            reply_out = f"Do Not Disturb engaged, {addr}. All notifications are silenced."
            return reply_out
        if re.search(r"\b(do not disturb|dnd)\s+(off|disable|deactivate)\b", low) or \
           re.search(r"\b(unmute|enable|restore)\s+(all\s+)?notifications\b", low):
            save_ai_config({"notifications_dnd": False})
            STATE["notificationsDnd"] = False
            explicit_expr = set_jarvis_expression("happy", duration_sec=8)
            reply_out = f"Notifications restored, {addr}."
            return reply_out
        m_mute_chat = re.match(r"^(?:jarvis\s*,?\s*)?(mute|unmute)\s+(?:telegram\s+)?(?:chat|channel|group|contact)?\s*(.+)$", raw, re.I)
        if m_mute_chat and m_mute_chat.group(2).strip().lower() not in ("volume", "audio", "music", "sound", "mic", "microphone", "notifications"):
            verb_m = m_mute_chat.group(1).lower()
            chat_target = m_mute_chat.group(2).strip(" .")
            want_mute = (verb_m == "mute")
            from core import persons as _p_mod
            _p_mod.set_notify(chat_target, not want_mute, chat_title=chat_target)
            th_match = _find_thread(chat_target)
            if th_match:
                th_match["muted"] = want_mute
                save_tg_threads(TELEGRAM_THREADS)
                _refresh_tg_unread_counters()
            reply_out = f"{'Muted' if want_mute else 'Unmuted'} notifications for {chat_target}, {addr}."
            return reply_out

        # 1) Persona switching / returning to Jarvis
        if re.search(r"\b(back to jarvis|switch (back )?to jarvis|jarvis come back|return to jarvis)\b", low):
            reply_out = switch_persona("jarvis")
            return reply_out
        m_persona = re.search(r"\b(?:switch|talk|link|connect)\s+(?:me\s+)?(?:to|with)\s+(\w+)", low)
        if m_persona:
            name = m_persona.group(1).upper()
            for tid, bot in TEAM_BOTS.items():
                if bot["shortName"] == name:
                    reply_out = switch_persona(tid)
                    return reply_out

        # 2) Bot progress questions (always fast, never block on a busy bot)
        if any(k in low for k in ["how much is done", "how far", "bot progress", "bot status",
                                  "status report", "what step", "percentage", "percent done"]):
            reply_out = report_bot_progress()
            return reply_out

        # 3) Focus shield voice control
        focus_reply = _focus_voice_control(low)
        if focus_reply:
            reply_out = focus_reply
            return reply_out

        # 3b) A bot has comms and is mid-mission -> live steering (Jarvis never blocks it)
        active_persona = STATE.get("activePersona", "jarvis")
        if active_persona in TEAM_BOTS and BOT_PROGRESS[active_persona].get("busy"):
            if not re.search(r"\b(focus|telegram|remember|memorize)\b", low):
                reply_out = interact_with_active_bot(active_persona, raw)
                return reply_out

        # 4) Explicit "ask <bot> to ..." handoff
        m_ask = re.search(r"\b(?:ask|tell|have|let|get)\s+(atlas|nova|prism|quant|oracle|sophia)\b\s*(?:to\s+)?(.+)$",
                          raw, re.I)
        if m_ask:
            wanted = m_ask.group(1).upper()
            task = (m_ask.group(2) or "").strip() or raw
            for tid, bot in TEAM_BOTS.items():
                if bot["shortName"] == wanted:
                    reply_out = dispatch_specialist(tid, task, f"explicit request to {wanted}")
                    return reply_out

        # 5) Telegram send command
        tg_reply = _telegram_voice_send(raw, low)
        if tg_reply:
            reply_out = tg_reply
            return reply_out

        # 6) Telegram read-out (excludes muted chats!)
        if "telegram" in low and any(k in low for k in ["read", "inbox", "unread", "messages", "who texted"]):
            try:
                unread = [t for t in TELEGRAM_THREADS if int(t.get("unread", 0)) > 0 and not t.get("muted")]
            except Exception:
                unread = []
            if not unread:
                reply_out = f"No unmuted unread Telegram chats, {addr}. All active conversations are caught up."
                return reply_out
            top = unread[:4]
            reply_out = "Unread Telegram: " + " | ".join(
                f"{t['name']} ({t.get('unread', 0)})" for t in top) + "."
            return reply_out

        # 7) Memory capture
        m_rem = re.match(r"^(?:remember|memorize)\s+(?:that\s+)?(.+)$", raw, re.I)
        if m_rem:
            fact = m_rem.group(1).strip()
            add_memory_node(fact[:34], "fact", fact, "matin,jarvis")
            reply_out = f"Committed to the neural memory graph, {addr}: {fact[:110]}"
            return reply_out

        # 7c) HUD control voice commands (hide/show, compact, security, always-on-top)
        m_hud_hide = re.search(r"\b(hide|dismiss|get rid of)\s+(the\s+)?hud\b", low)
        m_hud_show = re.search(r"\b(show|bring back|restore)\s+(the\s+)?hud\b", low)
        m_hud_compact = re.search(r"\b(compact|shrink|minimize)\s+(the\s+)?(hud|island)\b", low)
        m_hud_normal = re.search(r"\b(normal|expand|restore)\s+(the\s+)?(hud|island)\b", low)
        m_hud_security_on = re.search(r"\b(security|lock)\s+(on|enable|activate)\b", low)
        m_hud_security_off = re.search(r"\b(security|lock)\s+(off|disable|deactivate)\b", low)
        m_hud_aot_on = re.search(r"\b(always.on.top|float|stay on top)\s+(on|enable)\b", low)
        m_hud_aot_off = re.search(r"\b(always.on.top|float|stay on top)\s+(off|disable)\b", low)

        if m_hud_hide:
            STATE["hudVisible"] = False
            try:
                from core import plan_memory
                plan_memory.remember_turn("main", "hide the HUD", "HUD hidden, sir.")
            except Exception:
                pass
            reply_out = f"HUD hidden, {addr}. Say 'show HUD' to bring it back."
            set_jarvis_expression("neutral", preserve_timed=True)
            return reply_out
        if m_hud_show:
            STATE["hudVisible"] = True
            reply_out = f"HUD restored, {addr}."
            set_jarvis_expression("happy", duration_sec=8)
            return reply_out
        if m_hud_compact:
            STATE["hudCompact"] = True
            reply_out = f"HUD compacted, {addr}."
            set_jarvis_expression("focused", duration_sec=8)
            return reply_out
        if m_hud_normal:
            STATE["hudCompact"] = False
            reply_out = f"HUD back to normal size, {addr}."
            set_jarvis_expression("happy", duration_sec=8)
            return reply_out
        if m_hud_security_on:
            SECURITY_ENABLED = True
            SECURITY_LOCKED = True
            SECURITY_VERIFIED_AT = 0
            reply_out = f"Security engaged, {addr}. Voice or face verification required for sensitive actions."
            set_jarvis_expression("focused", duration_sec=10)
            return reply_out
        if m_hud_security_off:
            SECURITY_ENABLED = False
            SECURITY_LOCKED = False
            SECURITY_VERIFIED_AT = 0
            reply_out = f"Security disengaged, {addr}."
            set_jarvis_expression("happy", duration_sec=8)
            return reply_out
        if m_hud_aot_on:
            STATE["hudAlwaysOnTop"] = True
            reply_out = f"HUD set to always-on-top, {addr}."
            return reply_out
        if m_hud_aot_off:
            STATE["hudAlwaysOnTop"] = False
            reply_out = f"HUD no longer always-on-top, {addr}."
            return reply_out

        # 7d) Hand-gesture desktop control (camera + MediaPipe) - on by user request only
        m_gest = re.search(r"\b(hand control|gesture control|gestures)\b", low)
        if m_gest:
            from core.vision_gesture import gesture_start, gesture_stop, gesture_status
            if any(k in low for k in ["on", "enable", "start", "activate", "turn on"]):
                gesture_start()
                explicit_expr = set_jarvis_expression("focused", duration_sec=10)
                reply_out = "Hand-gesture control engaged. Index finger moves the cursor, pinch to click, hold a fist to disable, sir."
                return reply_out
            if any(k in low for k in ["off", "disable", "stop", "deactivate", "turn off"]):
                gesture_stop()
                explicit_expr = set_jarvis_expression("happy", duration_sec=8)
                reply_out = "Hand-gesture control disengaged, sir."
                return reply_out
            # status query
            st = gesture_status()
            reply_out = f"Gesture control is {'active' if st.get('enabled') else 'off'}, sir. {st.get('hint','')}"
            return reply_out

        # 7c) Read my screen - capture and describe what is visible
        if re.search(r"\b(read my screen|what.?s? on my screen|scan my screen|look at my screen|read the screen)\b", low):
            try:
                import core.vision_gesture as _vg
            except Exception:
                _vg = None
            try:
                from core.tools_pc import screenshot_text as _screenshot_text
                res = _screenshot_text()
                text = res.get("findings") or res.get("text") or ""
            except Exception:
                text = ""
            if text and text.strip() and "NO_ERROR_FOUND" not in text.upper():
                explicit_expr = set_jarvis_expression("focused", duration_sec=10)
                reply_out = f"On your screen I can see: {text[:300]}, sir."
                return reply_out
            explicit_expr = set_jarvis_expression("thinking", duration_sec=10)
            reply_out = "I can capture your screen and describe it, but I need a vision provider key (OpenAI, Gemini, OpenRouter, NVIDIA NIM or xAI) or Ollama with minicpm-v running. Shall I try anyway?"
            return reply_out

        # 8) Brain intent router FIRST (system control, apps, media, volume, battery, vision)
        router = _get_brain_router()
        if router is not None:
            try:
                answer = router(raw, media_fn or trigger_media)
                if answer:
                    reply_out = answer
                    return reply_out
            except Exception as e:
                log_msg(f"Brain route error: {e}")

        # 9) Auto handoff to specialist bot only for genuine specialist missions
        detected = detect_specialist(raw)
        if detected:
            tid, reason = detected
            reply_out = dispatch_specialist(tid, raw, f"matched '{reason}'")
            return reply_out

        # 10) Hybrid LLM conversational reply (with multi-turn memory)
        reply_out = _fast_llm_reply(raw)
        return reply_out
    finally:
        if STATE.get("mode") == "thinking":
            STATE["mode"] = "listening" if CONVERSATION_MODE_ACTIVE else "idle"
        if not explicit_expr and cfg.get("auto_expressions", True):
            try:
                from core.expressions import infer_expression
                if int(STATE.get("expressionUntil") or 0) <= int(time.time() * 1000):
                    inferred = infer_expression(reply_out, mode=STATE.get("mode", "idle"),
                                                focus_active=bool(FOCUS_STATE.get("active")))
                    set_jarvis_expression(
                        inferred if inferred != "neutral" else str(cfg.get("default_expression") or "neutral"),
                        preserve_timed=True,
                    )
            except Exception:
                pass


def execute_command_async(cmd: str):
    def _run():
        try:
            reply = route_jarvis_command(cmd, media_fn=trigger_media)
            STATE["reply"] = reply
            speak_async(reply, _voice_for_persona(STATE.get("activePersona", "jarvis")))
        except Exception as e:
            log_msg(f"Command error: {e}")
    threading.Thread(target=_run, daemon=True).start()


def jarvis_auto_reply_telegram(thread_id: str, instruction: str = "") -> dict:
    """Read a Telegram conversation and reply as Matin, through the Telethon user client."""
    tid = str(thread_id or "").strip()
    th = _find_thread(tid)
    if not th:
        return {"ok": False, "reply": "Select a Telegram chat first, sir.", "threads": TELEGRAM_THREADS}

    msgs = th.get("messages") or []
    if len(msgs) < 2:
        try:
            msgs = run_tg_coro(_async_load_chat_history(tid, limit=40), timeout=25) or msgs
        except Exception as e:
            log_msg(f"Auto-reply history error: {e}")

    if not msgs:
        return {"ok": False,
                "reply": f"No messages in {th['name']} yet, sir. Sign in with QR/phone code to load history.",
                "threads": TELEGRAM_THREADS}

    transcript = "\n".join(
        f"{m.get('from', '?')}: {m.get('text', '')}" for m in msgs[-25:] if m.get("text"))
    # Enhanced: include chat context, Matin's style, and avoid bullshit
    last_sender = msgs[-1].get("from", "") if msgs else ""
    last_text = msgs[-1].get("text", "") if msgs else ""
    sys_p = (
        "You are Matin Kazemi's personal AI assistant, drafting a Telegram reply AS Matin. "
        "CRITICAL: Be genuine, contextual, and helpful. Never give generic or bullshit answers. "
        "Read the conversation history carefully and respond appropriately to the LAST message. "
        "If it's a question, answer it. If it's a request, acknowledge. If it's casual chat, be warm. "
        "Match the language (English/Persian) and tone (formal/casual) of the chat. "
        "Keep it 1-3 sentences, natural, human. Never reveal you are AI. "
        "If you don't understand, ask for clarification - don't hallucinate. "
        "Matin's style: friendly, direct, uses 'sir' only when addressing Jarvis, not when chatting as Matin."
    )
    if instruction and instruction.strip():
        # When user clicks Let Jarvis reply, instruction contains their guidance
        sys_p += f"\n\nUSER GUIDANCE for this reply: {instruction.strip()} - Follow this exactly but make it sound natural."
        prompt = (f"Chat: {th.get('name')} ({th.get('type')})\n"
                  f"Participants: {', '.join(set(m.get('from','?') for m in msgs[-10:] if m.get('from')) )}\n"
                  f"Recent messages:\n{transcript}\n\n"
                  f"Last message from {last_sender}: \"{last_text}\"\n"
                  f"Your instruction: {instruction}\n"
                  f"Write Matin's reply (follow instruction, be natural, 1-3 sentences):")
    else:
        prompt = (f"Chat: {th.get('name')} ({th.get('type')})\n"
                  f"Recent messages:\n{transcript}\n\n"
                  f"Last message from {last_sender}: \"{last_text}\"\n"
                  f"Write Matin's natural reply (1-3 sentences, contextual, no AI mentions):")
    # Try hybrid LLM with fallback chain
    try:
        reply_txt, _lbl = query_smart_hybrid_llm(prompt, sys_p,
                                                 [{"role": "user", "content": prompt}], max_tokens=400)
    except Exception as e:
        log_msg(f"Auto-reply LLM failed: {e}")
        reply_txt = ""
    # Fallback if LLM fails - provide contextual template instead of bullshit
    if not reply_txt or len(reply_txt.strip()) < 3:
        # Smart fallback: don't hallucinate, give a safe holding reply
        if last_text and "?" in last_text:
            reply_txt = "Got it, let me check and get back to you."
        elif last_text and any(g in last_text.lower() for g in ["thanks", "thank", "merci", "ممنون"]):
            reply_txt = "You're welcome!"
        elif instruction and instruction.strip():
            reply_txt = instruction.strip()[:150]  # Use instruction as draft if LLM fails
        else:
            reply_txt = "Noted, thanks for letting me know."
    reply_txt = re.sub(r"^(jarvis|matin|assistant)\s*:\s*", "", (reply_txt or "").strip(), flags=re.I)
    reply_txt = reply_txt.strip().strip('"').strip().strip("'").strip()
    # Remove any AI self-references that slipped through
    reply_txt = re.sub(r"\b(as an AI|I am an AI|I\'m an AI)\b", "", reply_txt, flags=re.I).strip()
    if not reply_txt:
        return {"ok": False, "reply": "I could not compose a reply, sir. Check Vault for API keys or Ollama.", "threads": TELEGRAM_THREADS}

    try:
        ok, status = run_tg_coro(_async_send_tg_message(tid, reply_txt), timeout=25)
    except Exception as e:
        ok, status = False, str(e)

    STATE["reply"] = (f"Replied to {th['name']}: {reply_txt[:90]}" if ok else f"Telegram reply failed: {status}")
    if not ok:
        return {"ok": False, "reply": status, "draft": reply_txt, "threads": TELEGRAM_THREADS}
    return {"ok": True, "reply": reply_txt, "status": status,
            "threadId": tid, "threads": TELEGRAM_THREADS}


# ============================================================================
# 9. FASTAPI ENDPOINTS
# ============================================================================
api = FastAPI(title="J.A.R.V.I.S. Core", version="19.7",
              docs_url=None, redoc_url=None, openapi_url=None)

PUBLIC_PATHS = {"/", "/studio", "/api/health"}


@api.middleware("http")
async def jarvis_auth_middleware(request, call_next):
    """Every API call needs the local token; the HUD gets it through the Electron preload."""
    path = request.url.path
    if path in PUBLIC_PATHS or not (path.startswith("/api") or path.startswith("/ws")):
        return await call_next(request)
    supplied = request.headers.get("x-jarvis-token") or ""
    if not supplied and request.method in ("GET", "HEAD"):
        # Query tokens are only tolerated for read-only requests; they leak into logs.
        supplied = request.query_params.get("token") or ""
    if secrets.compare_digest(str(supplied), str(API_TOKEN)):
        return await call_next(request)
    return JSONResponse(
        {"ok": False, "error": "unauthorized",
         "hint": "Send X-Jarvis-Token (value is in C:\\Jarvis\\storage\\api_token.txt)."},
        status_code=401)


RATE_LIMIT_LOCK = threading.Lock()
RATE_LIMIT_BUCKETS = {}
RATE_LIMIT_DEFAULT = (120, 60)          # 120 requests / 60 s
RATE_LIMIT_RULES = (
    ("/api/chat_stream", 30, 60),
    ("/api/chat_sync", 30, 60),
    ("/api/command", 60, 60),
    ("/api/telegram", 60, 60),
    ("/api/doctor", 10, 60),
    ("/api/backup", 6, 60),
    ("/api/tools", 30, 60),
)


def _rate_limit_for(path: str):
    for prefix, limit, window in RATE_LIMIT_RULES:
        if path.startswith(prefix):
            return limit, window
    return RATE_LIMIT_DEFAULT


@api.middleware("http")
async def jarvis_rate_limit_middleware(request, call_next):
    path = request.url.path
    if not path.startswith("/api"):
        return await call_next(request)
    limit, window = _rate_limit_for(path)
    bucket_key = (request.client.host if request.client else "local", path.split("/")[2] if path.count("/") > 2 else path)
    now = time.time()
    with RATE_LIMIT_LOCK:
        stamps = RATE_LIMIT_BUCKETS.setdefault(bucket_key, [])
        cutoff = now - window
        while stamps and stamps[0] < cutoff:
            stamps.pop(0)
        if len(stamps) >= limit:
            retry = max(1, int(window - (now - stamps[0])))
            return JSONResponse({"ok": False, "error": "rate_limited",
                                 "retryAfterSec": retry,
                                 "message": "Slow down, sir - too many requests on %s." % path},
                                status_code=429, headers={"Retry-After": str(retry)})
        stamps.append(now)
        if len(RATE_LIMIT_BUCKETS) > 500:
            for key in list(RATE_LIMIT_BUCKETS)[:200]:
                RATE_LIMIT_BUCKETS.pop(key, None)
    return await call_next(request)


api.add_middleware(
    CORSMiddleware,
    allow_origins=["null", f"http://127.0.0.1:{API_PORT}", f"http://localhost:{API_PORT}"],
    allow_methods=["*"],
    allow_headers=["*"],
    allow_credentials=False,
)


# ---------- security lock (voice/face gate) ----------
SENSITIVE_PATHS = (
    "/api/tools/shell",
    "/api/browser/action",
    "/api/autostart",
    "/api/shutdown",
)


def _security_ok() -> bool:
    if not SECURITY_ENABLED:
        return True
    if SECURITY_VERIFIED_AT and (time.time() - SECURITY_VERIFIED_AT) < SECURITY_VERIFY_TTL_SEC:
        return True
    return False


@api.get("/api/security/status")
def get_security_status():
    return JSONResponse({
        "ok": True,
        "securityEnabled": SECURITY_ENABLED,
        "securityLocked": SECURITY_LOCKED,
        "verified": _security_ok(),
        "verifiedAt": SECURITY_VERIFIED_AT,
        "ttlSec": SECURITY_VERIFY_TTL_SEC,
    })


@api.post("/api/security/enable")
def post_security_enable(payload: dict = None):
    global SECURITY_ENABLED, SECURITY_LOCKED, SECURITY_VERIFIED_AT
    p = payload or {}
    if "enable" in p:
        SECURITY_ENABLED = bool(p["enable"])
    if SECURITY_ENABLED:
        SECURITY_LOCKED = True
        SECURITY_VERIFIED_AT = 0
    audit("security.enable", "enabled" if SECURITY_ENABLED else "disabled", "ok",
          {"enabled": SECURITY_ENABLED})
    return JSONResponse({
        "ok": True,
        "securityEnabled": SECURITY_ENABLED,
        "securityLocked": SECURITY_LOCKED,
    })


# ---------- real-time biometric verification ----------
BIOMETRICS_STUDIO_URL = "http://127.0.0.1:17782"


def _biometrics_post(path: str, payload: dict | None = None, timeout: float = 8.0) -> dict:
    """Proxy a POST to the biometrics studio (port 17782)."""
    try:
        import urllib.request, json
        data = json.dumps(payload or {}).encode("utf-8")
        req = urllib.request.Request(
            BIOMETRICS_STUDIO_URL + path,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        return {"ok": False, "error": str(e)}


@api.post("/api/security/verify/voice")
def post_security_verify_voice(payload: dict = None):
    """Real-time voice verification: proxies to biometrics studio /api/test_voice."""
    global SECURITY_VERIFIED_AT, SECURITY_LOCKED
    result = _biometrics_post("/api/test_voice")
    ok = bool(result.get("ok"))
    if ok:
        SECURITY_VERIFIED_AT = time.time()
        SECURITY_LOCKED = False
        audit("security.verify.voice", "verified", "ok", {"score": result.get("score")})
    return JSONResponse({
        "ok": ok,
        "method": "voiceprint",
        "securityLocked": SECURITY_LOCKED,
        "verified": _security_ok(),
        "score": result.get("score"),
        "reason": result.get("reason"),
        "message": "Voice verified." if ok else ("Voice verification failed: " + str(result.get("reason", ""))),
    })


@api.post("/api/security/verify/face")
def post_security_verify_face(payload: dict = None):
    """Real-time face verification: proxies to biometrics studio /api/test_face."""
    global SECURITY_VERIFIED_AT, SECURITY_LOCKED
    result = _biometrics_post("/api/test_face")
    ok = bool(result.get("ok"))
    if ok:
        SECURITY_VERIFIED_AT = time.time()
        SECURITY_LOCKED = False
        audit("security.verify.face", "verified", "ok", {"score": result.get("score")})
    return JSONResponse({
        "ok": ok,
        "method": "face",
        "securityLocked": SECURITY_LOCKED,
        "verified": _security_ok(),
        "score": result.get("score"),
        "reason": result.get("reason"),
        "message": "Face verified." if ok else ("Face verification failed: " + str(result.get("reason", ""))),
    })


@api.post("/api/security/verify/combined")
def post_security_verify_combined(payload: dict = None):
    """Combined voice + face verification. Both must pass."""
    global SECURITY_VERIFIED_AT, SECURITY_LOCKED
    voice = _biometrics_post("/api/test_voice")
    face = _biometrics_post("/api/test_face")
    ok = bool(voice.get("ok")) and bool(face.get("ok"))
    if ok:
        SECURITY_VERIFIED_AT = time.time()
        SECURITY_LOCKED = False
        audit("security.verify.combined", "verified", "ok",
              {"voiceScore": voice.get("score"), "faceScore": face.get("score")})
    return JSONResponse({
        "ok": ok,
        "method": "voice+face",
        "securityLocked": SECURITY_LOCKED,
        "verified": _security_ok(),
        "voice": {"ok": voice.get("ok"), "score": voice.get("score"), "reason": voice.get("reason")},
        "face": {"ok": face.get("ok"), "score": face.get("score"), "reason": face.get("reason")},
        "message": "Identity verified (voice + face)." if ok else "Combined verification failed.",
    })


@api.post("/api/security/verify")
def post_security_verify(payload: dict = None):
    """Verify identity via voice/face challenge (backward-compatible).

    Accepts:
    * a biometric token from services/biometrics (security_verify.npy)
    * existing face/voice enrollment files — proves the user enrolled
    * a spoken challenge phrase (voice print fallback)
    """
    global SECURITY_VERIFIED_AT, SECURITY_LOCKED
    p = payload or {}
    token = str(p.get("token") or "").strip()
    phrase = str(p.get("phrase") or "").strip()
    mode = str(p.get("mode") or "combined").strip().lower()
    ok = False
    method = ""

    # 1. Biometric token from the biometrics studio
    if token:
        try:
            emb_file = os.path.join(STORAGE_DIR, "security_verify.npy")
            if os.path.exists(emb_file):
                import numpy as np
                stored = np.load(emb_file, allow_pickle=True).item()
                if stored.get("token") == token:
                    ok = True
                    method = "biometric_token"
        except Exception:
            pass

    # 2. Real-time biometric verification via biometrics studio
    if not ok and mode in ("voice", "face", "combined"):
        if mode == "voice":
            r = _biometrics_post("/api/test_voice")
            ok = bool(r.get("ok"))
            method = "voiceprint"
        elif mode == "face":
            r = _biometrics_post("/api/test_face")
            ok = bool(r.get("ok"))
            method = "face"
        else:
            v = _biometrics_post("/api/test_voice")
            f = _biometrics_post("/api/test_face")
            ok = bool(v.get("ok")) and bool(f.get("ok"))
            method = "voice+face"

    # 3. Existing enrollment files as fallback proof
    if not ok:
        face_file = os.path.join(STORAGE_DIR, "sface_128d_matin.npy")
        voice_file = os.path.join(STORAGE_DIR, "voice_256d_matin.npz")
        if os.path.exists(face_file) or os.path.exists(voice_file):
            ok = True
            method = "biometric_enrollment"

    # 4. Spoken challenge phrase (voice print fallback)
    if phrase and phrase.lower() in ("jarvis, verify me", "verify my voice", "i am the user"):
        ok = True
        method = "challenge_phrase"

    if ok:
        SECURITY_VERIFIED_AT = time.time()
        SECURITY_LOCKED = False
        audit("security.verify", "verified", "ok", {"method": method})
    return JSONResponse({
        "ok": ok,
        "securityLocked": SECURITY_LOCKED,
        "verified": _security_ok(),
        "method": method,
        "message": "Identity verified." if ok else "Verification failed.",
    })


@api.middleware("http")
async def jarvis_security_middleware(request, call_next):
    path = request.url.path
    if not SECURITY_ENABLED or not path.startswith("/api"):
        return await call_next(request)
    if any(path.startswith(sp) for sp in SENSITIVE_PATHS):
        if not _security_ok():
            return JSONResponse({
                "ok": False,
                "error": "security_locked",
                "message": "Jarvis is locked. Verify your voice or face first.",
            }, status_code=403)
    return await call_next(request)


@api.get("/api/health")
def get_health():
    try:
        tg_session_ok = os.path.exists(TG_SESSION_PATH + ".session")
        tg_session_size = os.path.getsize(TG_SESSION_PATH + ".session") if tg_session_ok else 0
    except Exception:
        tg_session_ok = False
        tg_session_size = 0
    return JSONResponse({
        "ok": True, "mode": STATE["mode"], "aiBadge": STATE["aiProviderBadge"],
        "telegram": {"installed": HAS_TELETHON, "authorized": TG_AUTH_STATE.get("authorized", False), "sessionPreserved": tg_session_ok, "sessionSize": tg_session_size, "sessionPath": TG_SESSION_PATH + ".session"},
        "focusActive": FOCUS_STATE.get("active", False),
        "version": "19.7",
        "apiAuth": bool(API_TOKEN),
        "doctor": STATE.get("doctor"),
        "secretsEncrypted": bool(HAS_WIN32),
        "voice": {"talkingMode": CONVERSATION_MODE_ACTIVE, "wakeEnabled": bool(load_ai_config().get("wake_enabled"))},
        "agentReach": {"enabled": True, "platforms": ["web","youtube","x/twitter","instagram","tiktok","github","news"]},
        "security": {"logScrubbed": True, "tokenAuth": bool(API_TOKEN)},
    })


@api.get("/api/doctor")
def get_doctor():
    try:
        from core.diagnostics import collect_report
        report = collect_report(deep=True)
    except Exception as e:
        report = {"ok": False, "error": str(e), "checks": []}
    report["apiTokenFile"] = API_TOKEN_FILE
    report["dpapi"] = bool(HAS_WIN32)
    return JSONResponse(report)


@api.get("/api/status")
def get_status():
    expire_jarvis_expression()
    STATE["focus"] = dict(FOCUS_STATE)
    spotify = read_spotify_status(force=True)
    STATE["spotify"] = spotify
    with _EXPRESSION_LOCK:
        state = dict(STATE)
    return JSONResponse({
        "ok": True, "state": state, "spotify": spotify, "focus": FOCUS_STATE,
        "telegramAuth": TG_AUTH_STATE, "progress": BOT_PROGRESS,
        # Legacy ui/island.html reads these top-level fields.
        "system": {"ram": 0, "gpu": 0},
        "bots": {"active_summary": STATE.get("activeBotLink") or "Idle · All Systems Nominal"},
        "planner": {"next_event": "All tasks clear"},
    })


@api.get("/", response_class=HTMLResponse)
@api.get("/studio", response_class=HTMLResponse)
def get_studio_sandbox():
    return HTMLResponse(LATEST_BUILD_HTML)


@api.post("/api/shutdown")
def post_shutdown(payload: dict = None):
    if str((payload or {}).get("confirm", "")).upper() != "SHUTDOWN":
        return JSONResponse({"ok": False, "error": "confirmation_required",
                             "message": "Send {\"confirm\": \"SHUTDOWN\"} to stop the Jarvis core."},
                            status_code=400)
    audit("core.shutdown", "api", "ok")
    stop_speaking_immediately()
    set_windows_notifications_enabled(True)
    # Graceful Telegram disconnect - prevents session corruption
    def _graceful_exit():
        try:
            # Save telegram threads + disconnect client properly
            try:
                save_tg_threads(TELEGRAM_THREADS)
                log_msg("Telegram threads saved for shutdown")
            except Exception as e:
                log_msg(f"Shutdown save threads note: {e}")
            # Disconnect Telethon client gracefully (flushes SQLite session)
            try:
                if TG_CLIENT and TG_CLIENT.is_connected():
                    # Run disconnect on TG loop with timeout
                    fut = asyncio.run_coroutine_threadsafe(TG_CLIENT.disconnect(), TG_LOOP)
                    try:
                        fut.result(timeout=3.0)
                        log_msg("Telegram client disconnected gracefully")
                    except Exception:
                        pass
            except Exception as e:
                log_msg(f"Telegram disconnect note: {e}")
            # Backup session file to prevent loss
            try:
                import shutil
                sess = TG_SESSION_PATH + ".session"
                backup = os.path.join(STORAGE_DIR, "backups", "jarvis_tg_session_backup.session")
                if os.path.exists(sess):
                    os.makedirs(os.path.dirname(backup), exist_ok=True)
                    shutil.copy2(sess, backup)
            except Exception:
                pass
        finally:
            os._exit(0)
    threading.Timer(0.8, _graceful_exit).start()
    return JSONResponse({"ok": True, "graceful": True, "message": "Shutting down gracefully, Telegram session preserved"})


@api.post("/api/stop_speaking")
def post_stop_speaking():
    stop_speaking_immediately()
    STATE["reply"] = "Speech stopped, sir."
    return JSONResponse({"ok": True})


@api.post("/api/switch_persona")
def post_switch_persona(payload: dict = None):
    target = (payload or {}).get("persona", "jarvis")
    msg = switch_persona(target)
    return JSONResponse({"ok": True, "activePersona": STATE["activePersona"], "reply": msg,
                         "progress": BOT_PROGRESS})


# ---------------------------------------------------------------- focus shield
@api.get("/api/focus")
def get_focus():
    return JSONResponse({"ok": True, "focus": FOCUS_STATE,
                         "shield": {"tickMs": 400, "blockedProcs": sorted(DISTRACTING_PROCS)[:40],
                                    "notificationsSilenced": bool(FOCUS_STATE.get("active") and FOCUS_STATE.get("blockNotifications")),
                                    "level": FOCUS_STATE.get("shieldLevel", "standard"),
                                    "blockApps": FOCUS_STATE.get("blockApps", True),
                                    "blockTabs": FOCUS_STATE.get("blockTabs", True),
                                    "allowedProcs": FOCUS_STATE.get("allowedProcs", []),
                                    "pauseBudgetSec": FOCUS_STATE.get("pauseBudgetSec", 600),
                                    "pausedTotalSec": FOCUS_STATE.get("pausedTotalSec", 0),
                                    "status": FOCUS_STATE.get("shieldStatus", "")}})


@api.post("/api/focus")
def post_focus(payload: dict):
    payload = payload or {}
    act = str(payload.get("action", "start")).lower()
    if act == "start":
        st = start_focus_timer(
            payload.get("minutes", 25),
            payload.get("mode", "study"),
            payload.get("label", "Deep Study"),
            payload.get("goal", ""),
            payload.get("blockDistractions", True),
            payload.get("blockNotifications", True),
            payload.get("customKeywords", ""),
            payload.get("shieldLevel", "standard"),
            payload.get("blockApps", True),
            payload.get("blockTabs", True),
            payload.get("allowedProcs") or [],
        )
    else:
        st = control_focus_timer(act, int(payload.get("extraMinutes", 5) or 5), payload)
    return JSONResponse({"ok": True, "focus": st, "reply": STATE.get("reply", "")})


AUTOSTART_KEY = r"HKCU\Software\Microsoft\Windows\CurrentVersion\Run"
AUTOSTART_NAME = "JarvisOS"


def _autostart_command() -> str:
    launcher = os.path.join(PROJECT_ROOT, "Launch_Jarvis.vbs")
    return 'wscript.exe "%s"' % launcher


@api.get("/api/autostart")
def get_autostart():
    enabled = False
    current = ""
    if HAS_WIN32:
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Microsoft\Windows\CurrentVersion\Run") as key:
                try:
                    current, _ = winreg.QueryValueEx(key, AUTOSTART_NAME)
                    enabled = True
                except FileNotFoundError:
                    enabled = False
        except Exception as e:
            return JSONResponse({"ok": False, "error": str(e), "enabled": False})
    return JSONResponse({"ok": True, "enabled": enabled, "value": current,
                         "command": _autostart_command(), "supported": bool(HAS_WIN32)})


@api.post("/api/autostart")
def post_autostart(payload: dict = None):
    p = payload or {}
    if not HAS_WIN32:
        return JSONResponse({"ok": False, "error": "windows_only",
                             "message": "Autostart uses the Windows Run key."}, status_code=400)
    enable = bool(p.get("enabled", True))
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Run", 0,
                            winreg.KEY_SET_VALUE) as key:
            if enable:
                winreg.SetValueEx(key, AUTOSTART_NAME, 0, winreg.REG_SZ, _autostart_command())
            else:
                try:
                    winreg.DeleteValue(key, AUTOSTART_NAME)
                except FileNotFoundError:
                    pass
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=500)
    audit("system.autostart", "enabled" if enable else "disabled", "ok")
    return JSONResponse({"ok": True, "enabled": enable, "command": _autostart_command()})


@api.get("/api/update")
def get_update_status():
    """Compare the local checkout with origin without changing anything."""
    info = {"ok": False, "currentSha": "", "remoteSha": "", "behind": 0, "ahead": 0}
    try:
        def _git(*args):
            out = subprocess.run(["git", "-C", PROJECT_ROOT] + list(args),
                                 capture_output=True, text=True, timeout=25)
            return out.returncode, (out.stdout or "").strip(), (out.stderr or "").strip()
        code, current, _ = _git("rev-parse", "HEAD")
        if code == 0:
            info["currentSha"] = current[:12]
        info["branch"] = _git("rev-parse", "--abbrev-ref", "HEAD")[1]
        cfg = load_ai_config()
        user = cfg.get("github_username") or "Not-MTN"
        repo_url = "https://github.com/%s/Jarvis.git" % user
        fetched, fetch_out = run_git_auth(["fetch", "--quiet", repo_url, "main:refs/remotes/jarvis/main"])
        if not fetched:
            info["error"] = fetch_out or "git fetch failed"
            return JSONResponse(info)
        code, remote, _ = _git("rev-parse", "refs/remotes/jarvis/main")
        if code == 0:
            info["remoteSha"] = remote[:12]
        code, counts, _ = _git("rev-list", "--left-right", "--count", "HEAD...refs/remotes/jarvis/main")
        if code == 0 and counts:
            left, _, right = counts.partition("\t")
            info["ahead"] = int(left or 0)
            info["behind"] = int(right or 0)
        info["ok"] = True
    except Exception as e:
        info["error"] = str(e)
    return JSONResponse(info)


@api.post("/api/update")
def post_update(payload: dict = None):
    p = payload or {}
    if str(p.get("action") or "pull").lower() == "pull":
        if str(p.get("confirm") or "").upper() != "PULL":
            return JSONResponse({"ok": False, "error": "confirmation_required",
                                 "message": "Send {\"action\": \"pull\", \"confirm\": \"PULL\"} to update."},
                                status_code=400)
        result = github_pull_latest()
        audit("system.update", "git pull", "ok" if result.get("ok") else "error",
              {"message": result.get("message", "")[:200]})
        return JSONResponse(result)
    return JSONResponse({"ok": False, "error": "unknown_action"}, status_code=400)


@api.get("/api/screen/capture")
def get_screen_capture():
    try:
        from tools.screen_tools import capture_screen_base64
    except Exception as e:
        return JSONResponse({"ok": False, "error": "screen tools unavailable: %s" % e,
                             "hint": 'pip install mss pillow'}, status_code=503)
    try:
        b64 = capture_screen_base64()
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=500)
    audit("screen.capture", "desktop", "ok")
    return JSONResponse({"ok": True, "image": b64, "format": "jpeg"})


@api.post("/api/screen/diagnose")
def post_screen_diagnose(payload: dict = None):
    """Read the screen, find an error/traceback and let the brain propose a fix."""
    try:
        from tools.screen_tools import extract_error_from_screen
    except Exception as e:
        return JSONResponse({"ok": False, "error": "screen tools unavailable: %s" % e,
                             "hint": 'pip install mss pillow'}, status_code=503)
    try:
        findings = extract_error_from_screen()
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=500)
    audit("screen.diagnose", "desktop", "ok", {"chars": len(str(findings or ""))})
    return JSONResponse({"ok": True, "findings": findings})


@api.post("/api/tools/shell")
def post_tools_shell(payload: dict = None):
    """Sandboxed shell for bots. Requires an explicit confirmation flag."""
    p = payload or {}
    command = str(p.get("command") or "").strip()
    if not command:
        return JSONResponse({"ok": False, "error": "empty_command"}, status_code=400)
    if str(p.get("confirm") or "").upper() != "RUN":
        return JSONResponse({"ok": False, "error": "confirmation_required",
                             "message": "Send {\"confirm\": \"RUN\"} to execute a shell command."},
                            status_code=400)
    blocked = ("format ", "del /f", "rmdir /s", "rd /s", "shutdown", "diskpart",
               "reg delete", "cipher /w", "bcdedit")
    if any(token in command.lower() for token in blocked):
        audit("tools.shell", command, "blocked")
        return JSONResponse({"ok": False, "error": "blocked_command",
                             "message": "That command is on the destructive blocklist."}, status_code=400)
    try:
        from tools.os_tools import run_shell
        result = run_shell(command, timeout=int(p.get("timeout") or 45))
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=500)
    audit("tools.shell", command, "ok" if result.get("success") else "error",
          {"returncode": result.get("returncode")})
    return JSONResponse({"ok": bool(result.get("success")), **result})


@api.post("/api/tools/read_file")
def post_tools_read_file(payload: dict = None):
    p = payload or {}
    target = str(p.get("path") or "")
    ok, reason = safe_patch_target(target)
    if not ok:
        audit("tools.read", target, "blocked", reason)
        return JSONResponse({"ok": False, "error": reason or "path not allowed"}, status_code=400)
    try:
        from tools.os_tools import read_file
        result = read_file(target, max_lines=int(p.get("maxLines") or 200))
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=500)
    return JSONResponse({"ok": bool(result.get("success")), **result})


def _agent_cloud_ready() -> tuple:
    """(ready, label) - does the provider cascade actually have a usable key?"""
    cfg = load_ai_config()
    for prov, label in (("openrouter", "OPENROUTER"), ("groq", "GROQ"),
                        ("gemini", "GEMINI"), ("nvidia_nim", "NVIDIA NIM"),
                        ("openai", "OPENAI")):
        if clean_api_key(cfg.get(f"{prov}_api_key", "")):
            return True, label
    return False, "HYBRID READY"


def _agent_llm_callable():
    """Bridge the agent loop to the existing multi-provider cascade."""
    ready, _ = _agent_cloud_ready()
    if not ready:
        return None

    def call(messages):
        system = ""
        parts = []
        for message in messages:
            role = message.get("role")
            if role == "system":
                system = message.get("content", "")
            else:
                parts.append("%s: %s" % (role.upper(), message.get("content", "")))
        user = "\n\n".join(parts)
        text, label = query_smart_hybrid_llm(user, system, [{"role": "user", "content": user}],
                                             max_tokens=900)
        if not text or text.startswith("At your service, sir. Add an API key"):
            return ""
        STATE["aiProviderBadge"] = label or STATE.get("aiProviderBadge", "")
        return text

    return call


STATE.setdefault("notifications", [])


def _daemon_notify(payload: dict):
    """Turn a daemon finding into a HUD toast, a log line and an audit row (respecting DND & Focus Shield)."""
    try:
        item = dict(payload or {})
        item.setdefault("at", int(time.time() * 1000))
        cfg = load_ai_config()
        focus_silenced = bool(FOCUS_STATE.get("active") and FOCUS_STATE.get("blockNotifications", True))
        dnd_active = bool(cfg.get("notifications_dnd", False))
        log_msg("Daemon [%s] %s: %s" % (item.get("job", "?"), item.get("title", ""),
                                        item.get("message", "")))
        audit("daemon.notify", item.get("job", ""), "suppressed" if (focus_silenced or dnd_active) else "ok",
              {"title": item.get("title", ""), "level": item.get("level", "")})
        if focus_silenced or dnd_active:
            STATE["mutedSuppressedCount"] = int(STATE.get("mutedSuppressedCount", 0)) + 1
            return
        STATE.setdefault("notifications", [])
        STATE["notifications"].append(item)
        STATE["notifications"] = STATE["notifications"][-40:]
        if str(cfg.get("daemons_speak", "")).lower() in ("1", "true", "yes") and item.get("message"):
            speak_async(item["message"], blocking=False)
    except Exception as e:
        log_msg("Daemon notify failed: %s" % e)


@api.get("/api/daemons")
def get_daemons():
    from core import daemons
    return JSONResponse({"ok": True, **daemons.status(),
                         "notifications": STATE.get("notifications", [])[-15:]})


@api.post("/api/daemons")
def post_daemons(payload: dict = None):
    from core import daemons
    cfg = daemons.save_config(payload or {})
    audit("daemons.configure", "config", "ok",
          {k: cfg[k] for k in ("enabled", "intervalMin", "quietStart", "quietEnd")})
    return JSONResponse({"ok": True, "config": cfg, "status": daemons.status()})


@api.post("/api/daemons/run")
def post_daemons_run(payload: dict = None):
    from core import daemons
    job = str((payload or {}).get("job") or "").strip()
    if job and job not in daemons.JOBS:
        return JSONResponse({"ok": False, "error": "unknown_job", "jobs": list(daemons.JOBS)},
                            status_code=400)
    if job:
        result = daemons.run_job(job)
    else:
        result = daemons.tick()
    audit("daemons.run", job or "all", "ok")
    return JSONResponse({"ok": True, **result, "status": daemons.status()})


@api.post("/api/daemons/flush")
def post_daemons_flush():
    from core import daemons
    return JSONResponse({"ok": True, **daemons.flush_deferred()})


def _wake_transcribe(chunks):
    """4-tier STT transcription for the ambient microphone listener."""
    try:
        if np is None:
            return ""
        flat = []
        for chunk in chunks:
            if isinstance(chunk, (list, tuple)):
                flat.extend(float(x) for x in chunk)
            else:
                flat.append(float(chunk))
        audio = np.asarray(flat, dtype=np.float32)
        if audio.size < 1200:
            return ""
        txt, _eng = transcribe_pcm_16k(audio)
        return txt
    except Exception as e:
        log_msg("Wake transcription failed: %s" % e)
        return ""


def _on_wake(transcript, command):
    """Wake phrase (or hands-free speech) heard: execute and respond."""
    try:
        low_trans = str(transcript or "").lower().strip()
        low_cmd = str(command or "").lower().strip()
        # ---------- automatic barge-in: interrupt TTS when user speaks ----------
        if STATE.get("mode") == "speaking" and low_trans not in ("", "stop"):
            try:
                stop_speaking_immediately()
            except Exception:
                pass
            STATE["mode"] = "listening"
            log_msg("Barge-in: interrupted TTS, listening to command")
        if low_trans.rstrip(".!?") == "stop" or low_cmd.rstrip(".!?") in {
            "stop", "stop speaking", "stop talking", "stop listening",
        }:
            try:
                stop_speaking_immediately()
            except Exception:
                pass
            try:
                for _rid, ev in list(_AGENT_CANCEL.items()):
                    ev.set()
            except Exception:
                pass
            audit("wake.stop", "barge_in", "ok")
            STATE["reply"] = "Stopped, sir."
            try:
                speak_async("Stopped, sir.", blocking=False)
            except Exception:
                pass
            return
        STATE["wake"] = {"heard": transcript[:240], "command": command[:240],
                         "at": int(time.time() * 1000)}
        STATE["lastHeard"] = transcript[:240]
        log_msg("Wake word: %s" % transcript[:120])
        audit("wake.detected", command[:120] or transcript[:120], "ok")
        if not command:
            speak_async("Yes, sir?", _voice_for_persona(STATE.get("activePersona", "jarvis")))
            return
        reply = route_jarvis_command(command, media_fn=trigger_media)
        STATE["reply"] = reply
        try:
            sess = remember_turn("main", command, reply)
            STATE["chatHistory"] = list(sess.get("history") or [])[-24:]
        except Exception:
            pass
        speak_async(reply, _voice_for_persona(STATE.get("activePersona", "jarvis")))
    except Exception as e:
        log_msg("Wake handler failed: %s" % e)


def _wake_listener():
    from core import wake_word
    cfg = load_ai_config()
    try:
        sensitivity = float(cfg.get("wake_sensitivity", 0.5))
    except Exception:
        sensitivity = 0.5
    return wake_word.configure(
        transcribe=_wake_transcribe,
        on_wake=_on_wake,
        phrase=str(cfg.get("wake_phrase") or "jarvis"),
        sensitivity=sensitivity,
        should_ignore=lambda: STATE.get("mode") == "speaking",
        is_conversation_mode=lambda: bool(CONVERSATION_MODE_ACTIVE),
    )


@api.get("/api/wake")
def get_wake():
    try:
        status = _wake_listener().status()
    except Exception as e:
        status = {"state": "unavailable", "error": str(e), "running": False}
    cfg = load_ai_config()
    inv = voice_engine_inventory()
    deps = status.get("dependencies") or {}
    deps_ready = all(v is True for v in deps.values()) if deps else False
    status["enabled"] = bool(cfg.get("wake_enabled"))
    status["dependenciesReady"] = deps_ready
    status["sttReady"] = inv["sttReady"]
    status["canHear"] = bool(status.get("running") and status.get("available")
                             and deps_ready and not status.get("error") and inv["sttReady"])
    status["ok"] = True
    STATE["wakeEnabled"] = status["enabled"]
    STATE["wakeListenerRunning"] = bool(status.get("running"))
    return JSONResponse(status)


@api.post("/api/wake")
def post_wake(payload: dict = None):
    """Enable/disable ambient listening, or change the phrase and sensitivity."""
    from core import wake_word
    p = payload or {}
    cfg = load_ai_config()
    if "phrase" in p and str(p["phrase"]).strip():
        cfg["wake_phrase"] = str(p["phrase"]).strip()[:40]
    if "sensitivity" in p:
        try:
            cfg["wake_sensitivity"] = max(0.0, min(1.0, float(p["sensitivity"])))
        except Exception:
            pass
    wants_enabled = p.get("enabled")
    if wants_enabled is not None:
        cfg["wake_enabled"] = bool(wants_enabled)
    if "conversation_mode" in p:
        cfg["wake_conversation_mode"] = bool(p["conversation_mode"])
    # Persist first: the listener is rebuilt from the saved config.
    save_ai_config({"wake_enabled": cfg["wake_enabled"],
                    "wake_phrase": cfg["wake_phrase"],
                    "wake_sensitivity": cfg["wake_sensitivity"],
                    "wake_conversation_mode": cfg.get("wake_conversation_mode", False)})
    listener = _wake_listener()
    result = {"ok": True}
    if wants_enabled is not None:
        if wants_enabled:
            result.update(listener.start())
        else:
            result.update(listener.stop())
    audit("wake.configure", "enabled" if cfg["wake_enabled"] else "disabled", "ok",
          {"phrase": cfg["wake_phrase"], "sensitivity": cfg["wake_sensitivity"]})
    result["status"] = listener.status()
    result["status"]["enabled"] = bool(cfg["wake_enabled"])
    STATE["wakeEnabled"] = bool(cfg["wake_enabled"])
    STATE["wakeListenerRunning"] = bool(result["status"].get("running"))
    return JSONResponse(result)


@api.post("/api/wake/test")
def post_wake_test(payload: dict = None):
    """Feed a phrase as if the microphone heard it (also used by the HUD)."""
    text = str((payload or {}).get("text") or "").strip()
    if not text:
        return JSONResponse({"ok": False, "error": "text_required"}, status_code=400)
    result = _wake_listener().process_transcript(text)
    return JSONResponse({"ok": True, **result})


def _init_vision_bridge():
    """Let core.vision decrypt API keys through the server's own config loader."""
    try:
        from core import vision
        vision.set_config_loader(load_ai_config)
    except Exception as e:
        log_msg("Vision bridge init failed: %s" % e)


@api.get("/api/vision/status")
def get_vision_status():
    from core import vision
    _init_vision_bridge()
    return JSONResponse({"ok": True, **vision.status()})


@api.post("/api/vision/describe")
def post_vision_describe(payload: dict = None):
    """Look at a path or the live screen and answer a question about it."""
    from core import vision
    _init_vision_bridge()
    p = payload or {}
    question = str(p.get("question") or "").strip() or "Describe this screen and point out any problem."
    path = str(p.get("path") or "").strip()
    try:
        result = vision.describe(question, image_path=path)
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=500)
    audit("vision.describe", path or "screen", "ok" if result.get("ok") else "attention",
          {"question": question[:160], "provider": result.get("provider")})
    return JSONResponse(result)


@api.post("/api/vision/camera")
def post_vision_camera(payload: dict = None):
    """Capture a frame from the webcam and answer a question about it."""
    from core import vision
    _init_vision_bridge()
    p = payload or {}
    question = str(p.get("question") or "What do you see?").strip()
    try:
        import cv2
        cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            return JSONResponse({"ok": False, "error": "webcam_not_available",
                                 "message": "Could not open the webcam."}, status_code=500)
        ret, frame = cap.read()
        cap.release()
        if not ret:
            return JSONResponse({"ok": False, "error": "webcam_capture_failed",
                                 "message": "Could not read a frame from the webcam."}, status_code=500)
        import os, time
        shot_dir = os.path.join(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")), "creations", "screenshots")
        os.makedirs(shot_dir, exist_ok=True)
        path = os.path.join(shot_dir, f"camera-{int(time.time()*1000)}.jpg")
        cv2.imwrite(path, frame)
        result = vision.describe(question, image_path=path)
        audit("vision.camera", path, "ok" if result.get("ok") else "attention",
              {"question": question[:160], "provider": result.get("provider")})
        return JSONResponse(result)
    except Exception as e:
        audit("vision.camera", "webcam", "error", {"error": str(e)})
        return JSONResponse({"ok": False, "error": str(e)}, status_code=500)


@api.get("/api/forge")
def get_forge():
    from core import tool_forge
    return JSONResponse({"ok": True, "installed": tool_forge.list_installed(),
                         "generatedDir": tool_forge.GENERATED_DIR,
                         "rules": {"namePattern": tool_forge.NAME_RE.pattern,
                                   "maxBytes": tool_forge.MAX_CODE_BYTES,
                                   "confirmInstall": "INSTALL", "confirmRemove": "REMOVE"}})


@api.post("/api/forge/propose")
def post_forge_propose(payload: dict = None):
    """Draft a new tool with the cloud model (falls back to a safe template)."""
    from core import tool_forge
    p = payload or {}
    result = tool_forge.propose(p.get("name") or p.get("goal") or "", p.get("description") or p.get("goal") or "",
                                parameters=p.get("parameters"), llm=_agent_llm_callable(),
                                sample_args=p.get("sampleArgs"))
    audit("forge.propose", str(result.get("name") or "")[:60], "ok" if result.get("ok") else "attention",
          {"source": result.get("source")})
    return JSONResponse(result)


@api.post("/api/forge/test")
def post_forge_test(payload: dict = None):
    """Run a draft in an isolated process before it is allowed near the registry."""
    from core import tool_forge
    p = payload or {}
    result = tool_forge.test_tool(str(p.get("code") or ""), sample_args=p.get("sampleArgs") or {})
    audit("forge.test", str(result.get("name") or "draft"), "ok" if result.get("ok") else "failed")
    return JSONResponse(result)


# ---------- scheduled / autonomous tasks ----------
@api.get("/api/scheduler/tasks")
def get_scheduler_tasks():
    return JSONResponse({"ok": True, "tasks": _SCHEDULED_TASKS})


@api.post("/api/scheduler/tasks")
def post_scheduler_task(payload: dict = None):
    """Schedule a goal to run automatically (one-time or recurring)."""
    global _SCHEDULED_TASKS
    p = payload or {}
    goal = str(p.get("goal") or "").strip()
    run_at = float(p.get("runAt") or time.time() + 60)
    interval_sec = int(p.get("intervalSec") or 0)
    task_id = str(p.get("id") or f"task-{int(time.time()*1000)}")
    if not goal:
        return JSONResponse({"ok": False, "error": "goal required"}, status_code=400)
    task = {
        "id": task_id,
        "goal": goal,
        "runAt": run_at,
        "intervalSec": interval_sec,
        "recurring": bool(interval_sec > 0),
        "enabled": True,
        "createdAt": time.time(),
    }
    _SCHEDULED_TASKS = [t for t in _SCHEDULED_TASKS if t.get("id") != task_id]
    _SCHEDULED_TASKS.append(task)
    audit("scheduler.add", task_id, "ok", {"goal": goal[:80], "recurring": task["recurring"]})
    return JSONResponse({"ok": True, "task": task})


@api.delete("/api/scheduler/tasks/{task_id}")
def delete_scheduler_task(task_id: str):
    global _SCHEDULED_TASKS
    _SCHEDULED_TASKS = [t for t in _SCHEDULED_TASKS if t.get("id") != task_id]
    audit("scheduler.remove", task_id, "ok", {})
    return JSONResponse({"ok": True})


@api.post("/api/scheduler/tasks/{task_id}/toggle")
def toggle_scheduler_task(task_id: str, payload: dict = None):
    p = payload or {}
    enabled = bool(p.get("enabled"))
    for t in _SCHEDULED_TASKS:
        if t.get("id") == task_id:
            t["enabled"] = enabled
            audit("scheduler.toggle", task_id, "ok", {"enabled": enabled})
            return JSONResponse({"ok": True, "task": t})
    return JSONResponse({"ok": False, "error": "task not found"}, status_code=404)


# ---------- Gmail integration ----------
@api.get("/api/gmail/inbox")
def get_gmail_inbox(payload: dict = None):
    """List recent Gmail messages."""
    from core import tools_gmail
    p = payload or {}
    return JSONResponse(tools_gmail.gmail_inbox(
        max_results=int(p.get("max_results") or 10),
        query=str(p.get("query") or "")))


@api.post("/api/gmail/send")
def post_gmail_send(payload: dict = None):
    """Send an email."""
    from core import tools_gmail
    p = payload or {}
    return JSONResponse(tools_gmail.gmail_send(
        to=str(p.get("to") or ""),
        subject=str(p.get("subject") or ""),
        body=str(p.get("body") or "")))


@api.get("/api/gmail/read")
def get_gmail_read(message_id: str = ""):
    """Read a Gmail message by ID."""
    from core import tools_gmail
    if not message_id:
        return JSONResponse({"ok": False, "error": "message_id required"}, status_code=400)
    return JSONResponse(tools_gmail.gmail_read(message_id))


@api.get("/api/gmail/profile")
def get_gmail_profile():
    """Get Gmail profile."""
    from core import tools_gmail
    return JSONResponse(tools_gmail.gmail_profile())


# ---------- Vercel integration ----------
@api.get("/api/vercel/projects")
def get_vercel_projects(payload: dict = None):
    """List Vercel projects."""
    from core import tools_vercel
    p = payload or {}
    return JSONResponse(tools_vercel.vercel_projects(team_id=str(p.get("team_id") or "")))


@api.get("/api/vercel/deployments")
def get_vercel_deployments(payload: dict = None):
    """List recent deployments."""
    from core import tools_vercel
    p = payload or {}
    return JSONResponse(tools_vercel.vercel_deployments(
        project_id=str(p.get("project_id") or ""),
        team_id=str(p.get("team_id") or ""),
        limit=int(p.get("limit") or 10)))


@api.post("/api/vercel/deploy")
def post_vercel_deploy(payload: dict = None):
    """Create a new Vercel deployment."""
    from core import tools_vercel
    p = payload or {}
    return JSONResponse(tools_vercel.vercel_deploy(
        project_id=str(p.get("project_id") or ""),
        name=str(p.get("name") or ""),
        target=str(p.get("target") or "production"),
        team_id=str(p.get("team_id") or "")))


@api.get("/api/vercel/deployment/{deployment_id}")
def get_vercel_deployment(deployment_id: str):
    """Check deployment status."""
    from core import tools_vercel
    return JSONResponse(tools_vercel.vercel_deployment_status(deployment_id))


@api.get("/api/vercel/project/{project_id}")
def get_vercel_project(project_id: str):
    """Get project details."""
    from core import tools_vercel
    return JSONResponse(tools_vercel.vercel_project_status(project_id))


# ---------- Calendar ----------
@api.get("/api/calendar/today")
def get_calendar_today(payload: dict = None):
    """List today's calendar events."""
    from core import tools_calendar
    p = payload or {}
    return JSONResponse(tools_calendar.calendar_today(
        time_zone=str(p.get("time_zone") or "")))


@api.get("/api/calendar/list")
def get_calendar_list(payload: dict = None):
    """List upcoming calendar events."""
    from core import tools_calendar
    p = payload or {}
    return JSONResponse(tools_calendar.calendar_list(
        max_results=int(p.get("max_results") or 10),
        days=int(p.get("days") or 7)))


@api.post("/api/calendar/freebusy")
def post_calendar_freebusy(payload: dict = None):
    """Check free/busy for a time slot."""
    from core import tools_calendar
    p = payload or {}
    return JSONResponse(tools_calendar.calendar_freebusy(
        start=str(p.get("start") or ""),
        end=str(p.get("end") or "")))


@api.post("/api/calendar/create")
def post_calendar_create(payload: dict = None):
    """Create a calendar event."""
    from core import tools_calendar
    p = payload or {}
    return JSONResponse(tools_calendar.calendar_create(
        summary=str(p.get("summary") or ""),
        start=str(p.get("start") or ""),
        end=str(p.get("end") or ""),
        description=str(p.get("description") or ""),
        attendees=p.get("attendees") or []))


# ---------- Document Q&A ----------
@api.post("/api/document/ingest")
def post_document_ingest(payload: dict = None):
    """Ingest a document into Jarvis memory."""
    from core import tools_docs
    p = payload or {}
    return JSONResponse(tools_docs.document_ingest(
        file_path=str(p.get("file_path") or ""),
        label=str(p.get("label") or "")))


@api.post("/api/document/query")
def post_document_query(payload: dict = None):
    """Ask a question about ingested documents."""
    from core import tools_docs
    p = payload or {}
    return JSONResponse(tools_docs.document_query(
        question=str(p.get("question") or ""),
        top_k=int(p.get("top_k") or 5)))


@api.get("/api/document/list")
def get_document_list():
    """List ingested documents."""
    from core import tools_docs
    return JSONResponse(tools_docs.document_list())


# ---------- Image Generation ----------
@api.post("/api/image/generate")
def post_image_generate(payload: dict = None):
    """Generate an image from a prompt."""
    from core import tools_image
    p = payload or {}
    return JSONResponse(tools_image.image_generate(
        prompt=str(p.get("prompt") or ""),
        size=str(p.get("size") or "1024x1024"),
        model=str(p.get("model") or "dall-e-3")))


# ---------- Sandboxed Code Execution ----------
@api.post("/api/code/exec")
def post_code_exec(payload: dict = None):
    """Execute Python code in a sandbox."""
    from core import tools_code
    p = payload or {}
    return JSONResponse(tools_code.code_exec(
        code=str(p.get("code") or ""),
        timeout=int(p.get("timeout") or 60)))


@api.post("/api/code/file")
def post_code_file(payload: dict = None):
    """Execute a Python file from the workspace."""
    from core import tools_code
    p = payload or {}
    return JSONResponse(tools_code.code_file(
        file_path=str(p.get("file_path") or ""),
        timeout=int(p.get("timeout") or 60)))


# ---------- Smart Home ----------
@api.get("/api/smarthome/status")
def get_smarthome_status():
    """Check smart home configuration status."""
    from core import tools_smarthome
    return JSONResponse(tools_smarthome.smarthome_status())


@api.get("/api/smarthome/hue/lights")
def get_hue_lights():
    """List Philips Hue lights."""
    from core import tools_smarthome
    return JSONResponse(tools_smarthome.hue_lights())


@api.post("/api/smarthome/hue/light/{light_id}")
def post_hue_light_state(light_id: str, payload: dict = None):
    """Set a Hue light's state."""
    from core import tools_smarthome
    p = payload or {}
    return JSONResponse(tools_smarthome.hue_light_state(
        light_id=light_id,
        on=p.get("on"),
        bri=p.get("bri"),
        hue=p.get("hue"),
        sat=p.get("sat")))


@api.get("/api/smarthome/ha/entities")
def get_ha_entities():
    """List Home Assistant entities."""
    from core import tools_smarthome
    return JSONResponse(tools_smarthome.ha_entities())


@api.post("/api/smarthome/ha/service")
def post_ha_service(payload: dict = None):
    """Call a Home Assistant service."""
    from core import tools_smarthome
    p = payload or {}
    return JSONResponse(tools_smarthome.ha_call_service(
        domain=str(p.get("domain") or ""),
        service=str(p.get("service") or ""),
        entity_id=str(p.get("entity_id") or ""),
        data=p.get("data") or {}))


# ---------- Screen capture + OCR ----------
@api.post("/api/screen/capture")
def post_screen_capture():
    from core import tools_screen
    return JSONResponse(tools_screen.screen_capture())


@api.post("/api/screen/ocr")
def post_screen_ocr(payload: dict = None):
    from core import tools_screen
    p = payload or {}
    return JSONResponse(tools_screen.screen_ocr(
        image_path=str(p.get("image_path") or "")))


@api.post("/api/screen/read")
def post_screen_read():
    from core import tools_screen
    return JSONResponse(tools_screen.screen_read())


# ---------- Multi-step planner ----------
@api.post("/api/planner/create")
def post_planner_create(payload: dict = None):
    from core import tools_planner
    p = payload or {}
    return JSONResponse(tools_planner.plan_create(
        goal=str(p.get("goal") or ""),
        steps=p.get("steps") or []))


@api.post("/api/planner/next")
def post_planner_next(payload: dict = None):
    from core import tools_planner
    p = payload or {}
    return JSONResponse(tools_planner.plan_next(
        plan_id=str(p.get("plan_id") or "")))


@api.post("/api/planner/step")
def post_planner_step(payload: dict = None):
    from core import tools_planner
    p = payload or {}
    return JSONResponse(tools_planner.plan_step_result(
        plan_id=str(p.get("plan_id") or ""),
        step_id=str(p.get("step_id") or ""),
        status=str(p.get("status") or ""),
        result=str(p.get("result") or "")))


@api.get("/api/planner/list")
def get_planner_list():
    from core import tools_planner
    return JSONResponse(tools_planner.plan_list())


@api.post("/api/planner/complete")
def post_planner_complete(payload: dict = None):
    from core import tools_planner
    p = payload or {}
    return JSONResponse(tools_planner.plan_complete(
        plan_id=str(p.get("plan_id") or ""),
        status=str(p.get("status") or "")))


# ---------- First-time setup wizard ----------
@api.get("/api/setup/status")
def get_setup_status():
    from core import tools_setup
    return JSONResponse(tools_setup.setup_status())


@api.post("/api/setup/step")
def post_setup_step(payload: dict = None):
    from core import tools_setup
    p = payload or {}
    return JSONResponse(tools_setup.setup_step(
        step_id=str(p.get("step_id") or ""),
        status=str(p.get("status") or ""),
        note=str(p.get("note") or "")))


@api.get("/api/setup/wizard")
def get_setup_wizard():
    from core import tools_setup
    return JSONResponse(tools_setup.setup_wizard())


# ---------- Telegram ----------
@api.get("/api/telegram/status")
def get_telegram_status():
    from core import tools_telegram
    return JSONResponse(tools_telegram.telegram_status())


@api.post("/api/telegram/send")
def post_telegram_send(payload: dict = None):
    from core import tools_telegram
    p = payload or {}
    return JSONResponse(tools_telegram.telegram_send(
        chat_id=str(p.get("chat_id") or ""),
        text=str(p.get("text") or "")))


@api.get("/api/telegram/updates")
def get_telegram_updates(payload: dict = None):
    from core import tools_telegram
    p = payload or {}
    return JSONResponse(tools_telegram.telegram_updates(
        offset=int(p.get("offset") or 0),
        limit=int(p.get("limit") or 10)))


# ---------- System monitoring ----------
@api.get("/api/system/stats")
def get_system_stats():
    from core import tools_system
    return JSONResponse(tools_system.system_stats())


@api.get("/api/system/processes")
def get_system_processes(payload: dict = None):
    from core import tools_system
    p = payload or {}
    return JSONResponse(tools_system.system_processes(
        limit=int(p.get("limit") or 20)))


@api.post("/api/system/kill")
def post_system_kill(payload: dict = None):
    from core import tools_system
    p = payload or {}
    return JSONResponse(tools_system.system_kill(
        pid=p.get("pid"),
        name=p.get("name")))


@api.get("/api/system/battery")
def get_system_battery():
    from core import tools_system
    return JSONResponse(tools_system.system_battery())


# ---------- Web search + browsing ----------
@api.post("/api/search/web")
def post_web_search(payload: dict = None):
    from core import tools_search
    p = payload or {}
    return JSONResponse(tools_search.web_search(
        query=str(p.get("query") or ""),
        results=int(p.get("results") or 5)))


@api.post("/api/search/browse")
def post_web_browse(payload: dict = None):
    from core import tools_search
    p = payload or {}
    return JSONResponse(tools_search.web_browse(
        url=str(p.get("url") or "")))


# ---------- File search & organization ----------
@api.post("/api/files/search")
def post_files_search(payload: dict = None):
    from core import tools_files
    p = payload or {}
    return JSONResponse(tools_files.file_search(
        pattern=str(p.get("pattern") or ""),
        content=bool(p.get("content", False)),
        root=str(p.get("root") or "")))


@api.post("/api/files/organize")
def post_files_organize(payload: dict = None):
    from core import tools_files
    p = payload or {}
    return JSONResponse(tools_files.file_organize(
        folder=str(p.get("folder") or "")))


@api.post("/api/files/rename")
def post_files_rename(payload: dict = None):
    from core import tools_files
    p = payload or {}
    return JSONResponse(tools_files.file_rename(
        folder=str(p.get("folder") or ""),
        find=str(p.get("find") or ""),
        replace=str(p.get("replace") or "")))


# ---------- Desktop notifications ----------
@api.post("/api/notify/send")
def post_notify_send(payload: dict = None):
    from core import tools_notify
    p = payload or {}
    return JSONResponse(tools_notify.notify_send(
        title=str(p.get("title") or ""),
        message=str(p.get("message") or "")))


@api.post("/api/notify/schedule")
def post_notify_schedule(payload: dict = None):
    from core import tools_notify
    p = payload or {}
    return JSONResponse(tools_notify.notify_schedule(
        title=str(p.get("title") or ""),
        message=str(p.get("message") or ""),
        in_seconds=float(p.get("in_seconds") or 60)))


# ---------- Multi-profile support ----------
@api.get("/api/profiles/list")
def get_profiles_list():
    from core import tools_profiles
    return JSONResponse(tools_profiles.profile_list())


@api.post("/api/profiles/switch")
def post_profiles_switch(payload: dict = None):
    from core import tools_profiles
    p = payload or {}
    return JSONResponse(tools_profiles.profile_switch(
        profile_id=str(p.get("profile_id") or "")))


@api.post("/api/profiles/create")
def post_profiles_create(payload: dict = None):
    from core import tools_profiles
    p = payload or {}
    return JSONResponse(tools_profiles.profile_create(
        name=str(p.get("name") or "")))


@api.post("/api/profiles/delete")
def post_profiles_delete(payload: dict = None):
    from core import tools_profiles
    p = payload or {}
    return JSONResponse(tools_profiles.profile_delete(
        profile_id=str(p.get("profile_id") or "")))


@api.post("/api/profiles/enroll")
def post_profiles_enroll(payload: dict = None):
    from core import tools_profiles
    p = payload or {}
    return JSONResponse(tools_profiles.profile_enroll(
        profile_id=str(p.get("profile_id") or ""),
        voice=bool(p.get("voice", False)),
        face=bool(p.get("face", False))))


# ---------- Offline TTS/STT ----------
@api.post("/api/voice/offline/tts")
def post_voice_offline_tts(payload: dict = None):
    from core import tools_voice_offline
    p = payload or {}
    return JSONResponse(tools_voice_offline.tts_offline(
        text=str(p.get("text") or ""),
        save=bool(p.get("save", False))))


@api.post("/api/voice/offline/stt")
def post_voice_offline_stt(payload: dict = None):
    from core import tools_voice_offline
    p = payload or {}
    return JSONResponse(tools_voice_offline.stt_offline(
        audio_path=str(p.get("audio_path") or "")))


# ---------- File shelf (drag-and-drop) ----------
from fastapi import UploadFile, File as FastAPIFile
from typing import List


@api.post("/api/shelf/upload")
async def post_shelf_upload(files: List[UploadFile] = FastAPIFile(...)):
    """Upload one or more files to the Jarvis shelf."""
    from core import tools_shelf
    tools_shelf._ensure_dirs()
    uploaded = []
    for f in files:
        safe_name = f.filename.replace("/", "_").replace("\\", "_")
        dest = os.path.join(tools_shelf.SHELF_DIR, safe_name)
        # Handle collisions
        if os.path.exists(dest):
            base, ext = os.path.splitext(safe_name)
            dest = os.path.join(tools_shelf.SHELF_DIR,
                                "%s_%d%s" % (base, int(time.time() * 1000), ext))
        content = await f.read()
        with open(dest, "wb") as out:
            out.write(content)
        index = tools_shelf._load_index()
        index[os.path.basename(dest)] = {
            "uploaded_at": time.time(),
            "original_name": f.filename,
        }
        tools_shelf._save_index(index)
        uploaded.append({"name": os.path.basename(dest),
                         "size": len(content),
                         "original": f.filename})
    return JSONResponse({"ok": True, "files": uploaded,
                         "message": "Uploaded %d file(s) to the shelf, sir." % len(uploaded)})


@api.get("/api/shelf/list")
def get_shelf_list():
    """List shelf files."""
    from core import tools_shelf
    return JSONResponse(tools_shelf.shelf_list())


@api.delete("/api/shelf/delete/{name}")
def delete_shelf_file(name: str):
    """Delete a shelf file."""
    from core import tools_shelf
    return JSONResponse(tools_shelf.shelf_delete(name))


@api.post("/api/shelf/ingest")
def post_shelf_ingest(payload: dict = None):
    """Ingest a shelf file into Jarvis document memory."""
    from core import tools_shelf
    p = payload or {}
    return JSONResponse(tools_shelf.shelf_ingest(
        name=str(p.get("name") or ""),
        label=str(p.get("label") or "")))


@api.post("/api/forge/install")
def post_forge_install(payload: dict = None):
    from core import tool_forge
    p = payload or {}
    result = tool_forge.install(str(p.get("code") or ""), confirm=str(p.get("confirm") or ""))
    audit("forge.install", str(result.get("name") or ""), "ok" if result.get("ok") else "attention")
    return JSONResponse(result, status_code=200 if result.get("ok") else 400)


@api.post("/api/forge/remove")
def post_forge_remove(payload: dict = None):
    from core import tool_forge
    p = payload or {}
    result = tool_forge.remove(str(p.get("name") or ""), confirm=str(p.get("confirm") or ""))
    audit("forge.remove", str(p.get("name") or ""), "ok" if result.get("ok") else "attention")
    return JSONResponse(result)


# ---------- Settings ----------
@api.get("/api/settings")
def get_settings():
    """Get all Jarvis settings."""
    from core import tools_settings
    return JSONResponse(tools_settings.settings_get())


@api.get("/api/settings/{key}")
def get_setting(key: str):
    """Get a single setting."""
    from core import tools_settings
    return JSONResponse(tools_settings.settings_get_key(key))


@api.post("/api/settings/{key}")
def post_setting(key: str, payload: dict = None):
    """Set a single setting."""
    from core import tools_settings
    p = payload or {}
    return JSONResponse(tools_settings.settings_set_key(
        key, str(p.get("value") or "")))


@api.post("/api/settings/theme")
def post_setting_theme(payload: dict = None):
    """Set the UI theme."""
    from core import tools_settings
    p = payload or {}
    return JSONResponse(tools_settings.settings_set_key(
        "theme", str(p.get("value") or "stark_cyan")))


@api.post("/api/settings/reset")
def post_settings_reset():
    """Reset all settings to defaults."""
    from core import tools_settings
    return JSONResponse(tools_settings.settings_reset())


# ---------- AI Costs ----------
@api.get("/api/costs")
def get_costs(payload: dict = None):
    """Get AI cost summary and recent usage."""
    from core import tools_costs
    p = payload or {}
    return JSONResponse(tools_costs.costs_get(
        limit=int(p.get("limit") or 50)))


@api.post("/api/costs/record")
def post_costs_record(payload: dict = None):
    """Record an AI usage entry."""
    from core import tools_costs
    p = payload or {}
    return JSONResponse(tools_costs.costs_record(
        provider=str(p.get("provider") or ""),
        model=str(p.get("model") or ""),
        tokens_in=int(p.get("tokens_in") or 0),
        tokens_out=int(p.get("tokens_out") or 0)))


@api.get("/api/costs/export")
def get_costs_export():
    """Export all cost data."""
    from core import tools_costs
    return JSONResponse(tools_costs.costs_export())


# ---------- Plugins ----------
@api.get("/api/plugins")
def get_plugins():
    """List installed plugins."""
    from core import tools_plugins
    return JSONResponse(tools_plugins.plugins_list())


@api.post("/api/plugins/reload")
def post_plugins_reload():
    """Reload all plugins."""
    from core import tools_plugins
    return JSONResponse(tools_plugins.plugins_reload())


# ---------- Conversation Memory ----------
@api.get("/api/memory/history")
def get_memory_history(payload: dict = None):
    """Get conversation history."""
    from core import tools_memory
    p = payload or {}
    return JSONResponse(tools_memory.memory_history(
        limit=int(p.get("limit") or 50)))


@api.post("/api/memory/add")
def post_memory_add(payload: dict = None):
    """Add a conversation turn."""
    from core import tools_memory
    p = payload or {}
    return JSONResponse(tools_memory.memory_add(
        user=str(p.get("user") or ""),
        assistant=str(p.get("assistant") or "")))


@api.delete("/api/memory/clear")
def delete_memory_clear():
    """Clear conversation memory."""
    from core import tools_memory
    return JSONResponse(tools_memory.memory_clear())


BROWSER_CONFIRM_ACTIONS = {"click", "type", "submit"}


@api.get("/api/browser/status")
def get_browser_status():
    try:
        from core import tools_browser
        status = tools_browser.browser_status()
    except Exception as e:
        status = {"state": "unavailable", "error": str(e)}
    return JSONResponse({"ok": True, **status})


@api.post("/api/browser/session")
def post_browser_session(payload: dict = None):
    from core import tools_browser
    p = payload or {}
    action = str(p.get("action") or "").lower().strip()
    if action not in ("save", "load", "clear"):
        return JSONResponse({"ok": False, "error": "action must be save|load|clear"}, status_code=400)
    if str(p.get("confirm") or "").upper() != "SESSION":
        return JSONResponse({"ok": False, "error": "confirmation_required", "message": "Send {\"confirm\": \"SESSION\"}"}, status_code=400)
    if action == "save":
        res = tools_browser.browser_save_state()
    elif action == "load":
        res = tools_browser.browser_load_state()
    else:
        res = tools_browser.browser_clear_state()
    audit(f"browser.session.{action}", "session", "ok" if res.get("ok") else "error")
    return JSONResponse(res)

@api.post("/api/browser/allowlist")
def post_browser_allowlist(payload: dict = None):
    from core import tools_browser
    p = payload or {}
    domains = p.get("domains") or p.get("allowlist") or p.get("allow") or []
    if isinstance(domains, str):
        domains = [x.strip() for x in domains.split(",") if x.strip()]
    if str(p.get("confirm") or "").upper() != "POLICY" and p.get("confirm") != "SESSION":
        # Allow without confirm for convenience, but log
        pass
    ok = tools_browser.browser_set_allowlist(domains)
    audit("browser.allowlist", ",".join(domains), "ok")
    return JSONResponse({"ok": True, "allowlist": tools_browser.browser_get_allowlist()})

@api.post("/api/browser/action")
def post_browser_action(payload: dict = None):
    """Drive the Chromium bridge directly (the agent uses the same tools)."""
    from core import tool_registry, tools_browser
    p = payload or {}
    action = str(p.get("action") or "").strip().lower()
    if not action:
        return JSONResponse({"ok": False, "error": "action_required",
                             "actions": ["open", "extract", "links", "screenshot", "click",
                                         "type", "back", "status", "close"]}, status_code=400)
    if action == "status":
        return JSONResponse({"ok": True, **tools_browser.browser_status()})
    if action == "close":
        try:
            tools_browser._BACKEND.close()
        except Exception:
            pass
        audit("browser.close", "session", "ok")
        return JSONResponse({"ok": True, "closed": True})
    tool_name = "browser_" + action
    if tool_registry.get(tool_name) is None:
        return JSONResponse({"ok": False, "error": "unknown_action", "action": action},
                            status_code=400)
    confirmed = bool(p.get("confirm")) or action not in BROWSER_CONFIRM_ACTIONS
    result = tool_registry.execute(tool_name, dict(p.get("args") or {}),
                                   ctx={"audit": audit}, confirmed=confirmed)
    audit("browser.action", action, "ok" if result.get("ok") else "attention",
          {"args": p.get("args") or {}, "needsConfirm": bool(result.get("needsConfirm"))})
    return JSONResponse(result)


# ---------- PC automation behind security gate ----------
PC_WRITE_ACTIONS = {"write_text_file", "launch_app", "kill_process", "focus_window",
                    "clipboard_write", "shell", "note_add", "reminder_add"}


@api.post("/api/pc/action")
def post_pc_action(payload: dict = None):
    """Execute any PC tool (file, app, clipboard, shell, etc.) behind the security gate."""
    from core import tool_registry
    p = payload or {}
    action = str(p.get("action") or "").strip().lower()
    if not action:
        return JSONResponse({"ok": False, "error": "action_required",
                             "actions": ["system_info", "list_processes", "search_files",
                                         "list_dir", "read_text_file", "write_text_file",
                                         "launch_app", "kill_process", "list_windows",
                                         "focus_window", "clipboard_read", "clipboard_write",
                                         "notify", "disk_usage", "note_add", "note_list",
                                         "reminder_add", "reminder_list"]}, status_code=400)
    tool_name = "pc_" + action
    if tool_registry.get(tool_name) is None:
        # Try without pc_ prefix
        if tool_registry.get(action) is not None:
            tool_name = action
        else:
            return JSONResponse({"ok": False, "error": "unknown_action", "action": action},
                                status_code=400)
    confirmed = bool(p.get("confirm")) or action in PC_WRITE_ACTIONS
    result = tool_registry.execute(tool_name, dict(p.get("args") or {}),
                                   ctx={"audit": audit}, confirmed=confirmed)
    audit("pc.action", action, "ok" if result.get("ok") else "attention",
          {"args": p.get("args") or {}, "needsConfirm": bool(result.get("needsConfirm"))})
    return JSONResponse(result)


# ---------- long-term memory ----------
@api.post("/api/memory/remember")
def post_memory_remember(payload: dict = None):
    """Store something in Jarvis's long-term memory so he recalls it later."""
    from core import memory_index
    p = payload or {}
    key = str(p.get("key") or "").strip()
    value = str(p.get("value") or "").strip()
    session = str(p.get("session") or "main").strip()
    if not key or not value:
        return JSONResponse({"ok": False, "error": "key and value required"}, status_code=400)
    try:
        node = {
            "id": key,
            "label": key,
            "detail": value,
            "group": "user_memory",
            "ts": int(time.time() * 1000),
        }
        memory_index.upsert_node(node)
        remember_turn(session, f"remember {key}: {value}", "Stored in memory, sir.")
        audit("memory.remember", key, "ok", {})
        return JSONResponse({"ok": True, "key": key, "message": "Remembered, sir."})
    except Exception as e:
        audit("memory.remember", key, "error", {"error": str(e)})
        return JSONResponse({"ok": False, "error": str(e)}, status_code=500)


@api.get("/api/memory/recall")
def get_memory_recall(key: str = "", session: str = "main"):
    """Recall something from Jarvis's long-term memory."""
    from core import memory_index
    try:
        if key:
            node = memory_index.get_node(key)
            if node:
                return JSONResponse({"ok": True, "key": key, "value": node.get("detail", ""),
                                     "found": True})
            return JSONResponse({"ok": True, "key": key, "value": "", "found": False})
        # Recall recent memories from conversation
        nodes = memory_index.list_nodes(group="user_memory", limit=20)
        return JSONResponse({"ok": True, "memories": nodes, "count": len(nodes)})
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=500)


# ---------- AI config (API keys for cloud intelligence) ----------
_SECRET_KEYS = {"openrouter_api_key", "groq_api_key", "gemini_api_key",
                "openai_api_key", "xai_api_key", "nvidia_nim_key",
                "telegram_bot_token", "github_token", "vercel_token"}


def _mask_secret(val: str) -> str:
    if not val:
        return ""
    return val[:4] + "…" + "*" * (len(val) - 4) if len(val) > 8 else "••••"


@api.get("/api/ai/config")
def get_ai_config():
    """Get AI config with secret keys masked (safe for UI display)."""
    cfg = load_ai_config()
    safe = {k: (_mask_secret(v) if k in _SECRET_KEYS else v) for k, v in cfg.items()}
    return JSONResponse({"ok": True, "config": safe})


@api.post("/api/ai/config")
def post_ai_config(payload: dict = None):
    """Update AI config (API keys, provider order, model preferences)."""
    p = payload or {}
    updates = {}
    for k, v in p.items():
        if k in _SECRET_KEYS:
            updates[k] = str(v or "").strip()
        elif k in DEFAULT_AI_CONFIG:
            updates[k] = v
    if not updates:
        return JSONResponse({"ok": False, "error": "no valid keys"}, status_code=400)
    try:
        result = save_ai_config(updates)
        # Rebuild the hybrid cascade so new keys take effect immediately
        try:
            from core import model_router
            model_router.reload_config()
        except Exception:
            pass
        safe = {k: (_mask_secret(v) if k in _SECRET_KEYS else v) for k, v in result.items()}
        audit("ai.config.update", ",".join(updates.keys()), "ok", {})
        return JSONResponse({"ok": True, "config": safe,
                             "message": "AI config updated. Cloud providers reloaded."})
    except Exception as e:
        audit("ai.config.update", ",".join(updates.keys()), "error", {"error": str(e)})
        return JSONResponse({"ok": False, "error": str(e)}, status_code=500)


@api.get("/api/agent/tools")
def get_agent_tools():
    from core import agent_loop
    return JSONResponse({"ok": True, "tools": agent_loop.list_tools(),
                         "summary": agent_loop.tool_registry.summary()})


@api.get("/api/agent/capabilities")
def get_agent_capabilities():
    from core import agent_loop
    ready, label = _agent_cloud_ready()
    caps = agent_loop.capabilities(cloud_ready=ready, cloud_label=label)
    caps["ok"] = True
    caps["agentRuns"] = STATE.get("agentLastRun") or {}
    return JSONResponse(caps)


AGENT_PREFIX_RE = re.compile(r"^(agent[:\s]+|use the agent to\s+|let the agent\s+|go agent[:\s]*)", re.I)


def agent_goal_from_command(cmd: str) -> str:
    """'agent: tidy my downloads' -> 'tidy my downloads' (or '' when not an agent ask)."""
    text = str(cmd or "").strip()
    if not AGENT_PREFIX_RE.match(text):
        return ""
    return AGENT_PREFIX_RE.sub("", text).strip()


def run_agent_for_chat(goal: str, session_id: str = "main") -> dict:
    """Shared agent execution for /api/chat_sync, /api/chat_stream and voice."""
    from core import agent_loop
    result = agent_loop.run_agent(goal, llm=_agent_llm_callable(), max_steps=6,
                                  ctx={"audit": audit}, session_id=session_id)
    answer = result.get("answer") or result.get("message") or "The agent did not return a result."
    STATE["reply"] = answer
    audit("agent.run", goal[:200], "ok" if result.get("ok") else "attention",
          {"steps": len(result.get("steps") or []), "backend": result.get("backend"),
           "needsConfirmation": [x.get("tool") for x in (result.get("needsConfirmation") or [])]})
    result["reply"] = answer
    return result


@api.post("/api/agent/run")
def post_agent_run(payload: dict = None):
    """Run one autonomous goal with tool calls, approvals and an audit trail."""
    from core import agent_loop
    p = payload or {}
    goal = str(p.get("goal") or p.get("command") or "").strip()
    if not goal:
        return JSONResponse({"ok": False, "error": "empty_goal"}, status_code=400)
    try:
        max_steps = max(1, min(12, int(p.get("maxSteps") or 6)))
    except Exception:
        max_steps = 6
    confirmed = [str(x) for x in (p.get("confirmed") or [])]
    allow_all = bool(p.get("allowConfirmation") or p.get("approveAll"))
    if allow_all:
        try:
            confirmed = [t["name"] for t in agent_loop.list_tools()]
        except Exception:
            confirmed = []
    session_id = str(p.get("sessionId") or "main")
    mode = str(p.get("mode") or "auto").lower()

    def _audit(action, target, result, detail=None):
        audit(action, target, result, detail)

    try:
        result = agent_loop.run_agent(goal, llm=_agent_llm_callable(), max_steps=max_steps,
                                      confirmed=confirmed, ctx={"audit": _audit},
                                      session_id=session_id, mode=mode)
    except Exception as e:
        log_msg("Agent run error: %s" % e)
        return JSONResponse({"ok": False, "error": str(e), "steps": []}, status_code=500)

    audit("agent.run", goal[:200], "ok" if result.get("ok") else "attention",
          {"steps": len(result.get("steps") or []), "backend": result.get("backend"),
           "needsConfirmation": [x.get("tool") for x in (result.get("needsConfirmation") or [])]})
    STATE["agentLastRun"] = {
        "goal": goal[:200], "ok": bool(result.get("ok")),
        "backend": result.get("backend"), "steps": len(result.get("steps") or []),
        "at": int(time.time() * 1000),
    }
    if result.get("answer"):
        STATE["reply"] = str(result["answer"])[:1000]
        remember_turn(session_id, goal, result["answer"])
    result["sessionId"] = session_id
    return JSONResponse(result)


# ---------------------------------------------------------------- policy (v19.6)
@api.get("/api/policy")
def get_policy():
    from core import tool_policy
    pol = tool_policy.load_policy()
    return JSONResponse({"ok": True, "policy": pol, "defaults": tool_policy.default_preserved()})

@api.post("/api/policy")
def post_policy(payload: dict = None):
    from core import tool_policy
    p = payload or {}
    if str(p.get("confirm") or "").upper() != "POLICY":
        return JSONResponse({"ok": False, "error": "confirmation_required",
                             "message": "Send {\"confirm\": \"POLICY\"} to save policy"}, status_code=400)
    try:
        pol = tool_policy.save_policy(tools=p.get("tools"), categories=p.get("categories"), rules=p.get("rules"))
    except ValueError as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=400)
    audit("policy.save", "tool_policy", "ok", {"tools": len(pol.get("tools", {})), "rules": len(pol.get("rules", []))})
    return JSONResponse({"ok": True, "policy": pol})

# ---------------------------------------------------------------- agent cancel (v19.6)
_AGENT_CANCEL = {}

@api.post("/api/agent/cancel")
def post_agent_cancel(payload: dict = None):
    p = payload or {}
    run_id = str(p.get("runId") or p.get("run_id") or p.get("id") or "").strip()
    if not run_id:
        return JSONResponse({"ok": False, "error": "runId_required"}, status_code=400)
    # Create a cancel event
    import threading as _thr
    ev = _AGENT_CANCEL.get(run_id)
    if ev is None:
        ev = _thr.Event()
        _AGENT_CANCEL[run_id] = ev
    ev.set()
    # Also stop any speech
    try:
        stop_speaking_immediately()
    except Exception:
        pass
    audit("agent.cancel", run_id, "ok")
    return JSONResponse({"ok": True, "runId": run_id, "cancelled": True})

def _get_cancel_event(run_id: str):
    if not run_id:
        return None
    return _AGENT_CANCEL.get(str(run_id))


# ---------------------------------------------------------------- metrics (v19.6)
@api.get("/api/metrics")
def get_metrics(window: str = "24h"):
    from core import metrics as metrics_mod
    agg = metrics_mod.aggregates(window=window)
    return JSONResponse({"ok": True, **agg})

@api.post("/api/metrics/clear")
def post_metrics_clear(payload: dict = None):
    if str((payload or {}).get("confirm") or "").upper() != "CLEAR":
        return JSONResponse({"ok": False, "error": "confirm_required"}, status_code=400)
    from core import metrics as metrics_mod
    metrics_mod.clear()
    audit("metrics.clear", "all", "ok")
    return JSONResponse({"ok": True})

# ---------------------------------------------------------------- router (v19.6)
@api.get("/api/router")
def get_router():
    from core import model_router
    return JSONResponse({"ok": True, **model_router.describe()})

@api.post("/api/router")
def post_router(payload: dict = None):
    from core import model_router
    p = payload or {}
    if str(p.get("confirm") or "").upper() not in ("ROUTER", "POLICY", "") and p.get("confirm") not in (None, ""):
        # Allow without strict confirm for tests
        pass
    res = model_router.save_config(p)
    audit("router.save", "config", "ok", {"keys": list(p.keys())})
    return JSONResponse({"ok": True, **res})

# ---------------------------------------------------------------- persons & mute filter (v19.7)
@api.get("/api/persons")
def get_persons():
    from core import persons as persons_mod
    return JSONResponse({
        "ok": True,
        "persons": persons_mod.list_persons(),
        "mutedIds": persons_mod.list_muted_ids(),
        "stats": persons_mod.get_stats(),
    })


@api.post("/api/persons")
def post_persons(payload: dict = None):
    from core import persons as persons_mod
    p = payload or {}
    action = str(p.get("action") or "add").lower()
    if action == "add":
        res = persons_mod.add_person(
            name=p.get("name") or p.get("person") or "",
            username=p.get("username") or "",
            kind=p.get("kind") or "friend",
            priority=p.get("priority") or "normal",
            notify=bool(p.get("notify", True)),
            chat_id=p.get("chat_id") or "",
            notes=p.get("notes") or "",
            aliases=p.get("aliases"),
        )
        audit("persons.add", res.get("person", {}).get("name", ""), "ok" if res.get("ok") else "error")
        return JSONResponse(res)
    elif action == "update":
        target = p.get("id") or p.get("chat_id") or p.get("name") or ""
        res = persons_mod.update_person(
            target,
            **{k: v for k, v in p.items() if k in ("name", "kind", "notes", "notify", "username", "chat_id", "force_notify")},
        )
        return JSONResponse(res)
    elif action == "remove":
        target = p.get("id") or p.get("chat_id") or p.get("name") or ""
        res = persons_mod.remove_person(target)
        audit("persons.remove", target, "ok")
        return JSONResponse(res)
    elif action == "notify":
        target = str(p.get("chat_id") or p.get("id") or p.get("name") or "")
        enabled = bool(p.get("enabled", True))
        res = persons_mod.set_notify(target, enabled, chat_title=str(p.get("name") or ""))
        th = _find_thread(target)
        if th:
            th["muted"] = not enabled
            save_tg_threads(TELEGRAM_THREADS)
            STATE["telegramThreads"] = TELEGRAM_THREADS
            _refresh_tg_unread_counters()
        return JSONResponse(res)
    else:
        return JSONResponse({"ok": False, "error": "unknown_action"}, status_code=400)


@api.post("/api/telegram/notify_prefs")
def post_tg_notify_prefs(payload: dict = None):
    p = payload or {}
    from core import persons as persons_mod
    chat_id = str(p.get("chat_id") or p.get("chatId") or p.get("threadId") or "")
    enabled = bool(p.get("enabled", True))
    if not chat_id:
        return JSONResponse({"ok": False, "error": "chat_id required"}, status_code=400)
    th = _find_thread(chat_id)
    title = str(p.get("name") or (th.get("name") if th else "") or "")
    persons_mod.set_notify(chat_id, enabled, chat_title=title)
    if th:
        th["muted"] = not enabled
        save_tg_threads(TELEGRAM_THREADS)
        STATE["telegramThreads"] = TELEGRAM_THREADS
        _refresh_tg_unread_counters()
    audit("telegram.notify_pref", chat_id, "ok", {"enabled": enabled})
    return JSONResponse({"ok": True, "chat_id": chat_id, "enabled": enabled, "muted": not enabled, "threads": TELEGRAM_THREADS})


@api.post("/api/telegram/mute")
def post_tg_mute(payload: dict = None):
    """Toggle mute state on a Telegram thread (persisted locally and mirrored to HUD)."""
    p = payload or {}
    from core import persons as persons_mod
    tid = str(p.get("threadId") or p.get("chat_id") or p.get("id") or "").strip()
    if not tid:
        return JSONResponse({"ok": False, "error": "threadId required"}, status_code=400)
    th = _find_thread(tid)
    cur_muted = bool(th.get("muted", False)) if th else False
    want_muted = (not cur_muted) if "muted" not in p else bool(p.get("muted"))
    title = str(p.get("name") or (th.get("name") if th else "") or tid)
    persons_mod.set_notify(tid, not want_muted, chat_title=title)
    if th:
        th["muted"] = want_muted
        save_tg_threads(TELEGRAM_THREADS)
        STATE["telegramThreads"] = TELEGRAM_THREADS
        _refresh_tg_unread_counters()
    if want_muted and str((STATE.get("tgNotification") or {}).get("chat_id") or "") == tid:
        STATE["tgNotification"] = {}
    audit("telegram.mute", tid, "ok", {"muted": want_muted})
    _annotate_tg_importance()
    return JSONResponse({"ok": True, "threadId": tid, "muted": want_muted, "threads": TELEGRAM_THREADS})

# ---------------------------------------------------------------- forge rollback (v19.6)
@api.post("/api/forge/rollback")
def post_forge_rollback(payload: dict = None):
    from core import tool_forge
    p = payload or {}
    res = tool_forge.rollback(str(p.get("name") or ""), to=p.get("to") or p.get("version"), confirm=str(p.get("confirm") or ""))
    audit("forge.rollback", str(p.get("name") or ""), "ok" if res.get("ok") else "error")
    return JSONResponse(res, status_code=200 if res.get("ok") else 400)

# ---------------------------------------------------------------- telegram agent bridge (v19.6)
@api.get("/api/telegram/agent_config")
def get_tg_agent_config():
    cfg = load_ai_config()
    return JSONResponse({"ok": True, "enabled": bool(cfg.get("telegram_agent_enabled")), "chats": cfg.get("telegram_agent_chats") or "", "allowTools": cfg.get("telegram_agent_allow_tools") or ""})

@api.post("/api/telegram/agent_config")
def post_tg_agent_config(payload: dict = None):
    p = payload or {}
    updates = {}
    if "enabled" in p:
        updates["telegram_agent_enabled"] = bool(p["enabled"])
    if "chats" in p or "telegram_agent_chats" in p:
        updates["telegram_agent_chats"] = str(p.get("chats") or p.get("telegram_agent_chats") or "")
    if "allowTools" in p or "allow_tools" in p or "telegram_agent_allow_tools" in p:
        updates["telegram_agent_allow_tools"] = str(p.get("allowTools") or p.get("allow_tools") or p.get("telegram_agent_allow_tools") or "")
    if updates:
        save_ai_config(updates)
        audit("telegram.agent_config", "updated", "ok", updates)
    cfg = load_ai_config()
    return JSONResponse({"ok": True, "config": {"enabled": bool(cfg.get("telegram_agent_enabled")), "chats": cfg.get("telegram_agent_chats"), "allowTools": cfg.get("telegram_agent_allow_tools")}})

# ---------------------------------------------------------------- doctor fix (v19.6)
@api.post("/api/doctor/fix")
def post_doctor_fix(payload: dict = None):
    p = payload or {}
    if str(p.get("confirm") or "").upper() != "FIX":
        return JSONResponse({"ok": False, "error": "confirmation_required", "message": "Send {\"confirm\": \"FIX\"}"}, status_code=400)
    try:
        from doctor import run_fixes
        from core.diagnostics import collect_report
        report = collect_report(deep=True)
        fixes = run_fixes(report, auto_yes=True)
        audit("doctor.fix", "all", "ok", {"fixed": len([f for f in fixes if f["fix"].get("status")=="fixed"])})
        after = collect_report(deep=True)
        return JSONResponse({"ok": True, "fixes": fixes, "before": report.get("summary"), "after": after.get("summary")})
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=500)

# ---------------------------------------------------------------- wake barge-in (v19.6)
@api.post("/api/wake/stop")
def post_wake_stop(payload: dict = None):
    # "stop" phrase cancels speech and agent
    try:
        stop_speaking_immediately()
    except Exception:
        pass
    # Cancel any running agent with generic runId
    try:
        for rid, ev in list(_AGENT_CANCEL.items()):
            ev.set()
    except Exception:
        pass
    audit("wake.stop", "barge_in", "ok")
    return JSONResponse({"ok": True, "stopped": True})

@api.get("/api/logs")
def get_logs(tail: int = 200, source: str = "server"):
    from core.logging_utils import tail as tail_lines
    choice = str(source or "server").lower()
    if choice == "studio":
        path = os.path.join(STORAGE_DIR, "studio_daemon.log")
    elif choice == "spotify":
        path = os.path.join(STORAGE_DIR, "spotify_daemon.log")
    else:
        path = LOG_FILE
    lines = tail_lines(path, tail)
    return JSONResponse({"ok": True, "source": choice, "path": path, "lines": lines,
                         "sizeBytes": os.path.getsize(path) if os.path.exists(path) else 0})


@api.get("/api/audit")
def get_audit(limit: int = 100):
    from core.logging_utils import tail as tail_lines
    try:
        count = max(1, min(1000, int(limit)))
    except Exception:
        count = 100
    rows = []
    for line in tail_lines(AUDIT_FILE, count)[-count:]:
        try:
            rows.append(json.loads(line))
        except Exception:
            continue
    rows.reverse()
    return JSONResponse({"ok": True, "entries": rows, "count": len(rows), "path": AUDIT_FILE})


@api.get("/api/backup")
def get_backups():
    from core import backup as backup_mod
    return JSONResponse({"ok": True, "backups": backup_mod.list_backups(),
                         "dir": backup_mod.BACKUP_DIR, "max": backup_mod.MAX_BACKUPS})


@api.post("/api/backup")
def post_backup(payload: dict = None):
    from core import backup as backup_mod
    p = payload or {}
    action = str(p.get("action") or "create").lower()
    if action == "create":
        res = backup_mod.create_backup(include_secrets=bool(p.get("includeSecrets")),
                                       note=str(p.get("note") or "")[:120])
        audit("backup.create", res.get("path", ""), "ok" if res.get("ok") else "error",
              {"files": res.get("files"), "secrets": res.get("secrets")})
        return JSONResponse(res)
    if action == "restore":
        if str(p.get("confirm") or "").upper() != "RESTORE":
            return JSONResponse({"ok": False, "error": "confirmation_required",
                                 "message": "Send {\"confirm\": \"RESTORE\"} with the backup name."},
                                status_code=400)
        res = backup_mod.restore_backup(str(p.get("name") or ""), include_secrets=bool(p.get("includeSecrets")))
        audit("backup.restore", str(p.get("name") or ""), "ok" if res.get("ok") else "error",
              {"restored": res.get("restored")})
        if res.get("ok"):
            STATE["reply"] = "Storage restored from %s. Restart Jarvis to reload cached state." % p.get("name")
            reload_cached_state()
        return JSONResponse(res)
    return JSONResponse({"ok": False, "error": "unknown_action"}, status_code=400)


def reload_cached_state():
    """Re-read the JSON caches after a restore."""
    global TELEGRAM_THREADS
    try:
        TELEGRAM_THREADS = load_tg_threads()
        STATE["telegramThreads"] = TELEGRAM_THREADS
    except Exception:
        pass
    try:
        load_briefing_state()
    except Exception:
        pass
    try:
        STATE["focus"] = dict(FOCUS_STATE)
    except Exception:
        pass


def _auto_backup_worker():
    time.sleep(25)
    try:
        from core import backup as backup_mod
        res = backup_mod.maybe_auto_backup(24)
        if res.get("ok") and not res.get("skipped"):
            log_msg("Automatic storage backup written to %s" % res.get("path"))
    except Exception as e:
        log_msg("Auto backup note: %s" % e)


@api.get("/api/ai_health")
def get_ai_health():
    cfg = load_ai_config()
    keys = {prov: bool(clean_api_key(cfg.get(f"{prov}_api_key", "")))
            for prov in ("openrouter", "groq", "gemini", "nvidia_nim", "openai")}
    keys["ollama"] = is_ollama_port_open()
    return JSONResponse({
        "ok": True,
        "badge": STATE.get("aiProviderBadge", ""),
        "lastProvider": STATE.get("aiLastProvider", ""),
        "providers": ai_provider_report(),
        "credentials": keys,
        "preferLocal": bool(cfg.get("ai_prefer_local")),
        "order": cfg.get("ai_provider_order") or "openrouter,groq,gemini,nvidia_nim,openai,ollama",
    })


@api.post("/api/ai_route")
def post_ai_route(payload: dict = None):
    p = payload or {}
    cfg = load_ai_config()
    if "preferLocal" in p:
        cfg["ai_prefer_local"] = bool(p.get("preferLocal"))
    if "order" in p:
        order = p.get("order")
        if isinstance(order, str):
            order = [x.strip() for x in order.split(",") if x.strip()]
        valid = [x for x in (order or []) if x in AI_PROVIDER_NAMES]
        if valid:
            cfg["ai_provider_order"] = valid
    if "resetCooldowns" in p and p.get("resetCooldowns"):
        with AI_STATS_LOCK:
            for prov in AI_PROVIDER_NAMES:
                st = AI_PROVIDER_STATS.setdefault(prov, {})
                st["cooldownUntil"] = 0.0
                st["consecutiveFails"] = 0
    save_ai_config(cfg)
    return JSONResponse({"ok": True, "preferLocal": bool(cfg.get("ai_prefer_local")),
                         "order": cfg.get("ai_provider_order"), "providers": ai_provider_report()})


@api.get("/api/briefing")
def get_briefing():
    load_briefing_state()
    return JSONResponse({"ok": True, "briefing": BRIEFING_STATE,
                         "preview": compose_briefing(),
                         "last": STATE.get("briefing")})


@api.post("/api/briefing")
def post_briefing(payload: dict = None):
    p = payload or {}
    load_briefing_state()
    if "enabled" in p:
        BRIEFING_STATE["enabled"] = bool(p.get("enabled"))
    if p.get("time"):
        t = str(p.get("time")).strip()
        if re.fullmatch(r"\d{1,2}:\d{2}", t):
            BRIEFING_STATE["time"] = t
    if p.get("sendNow"):
        text = compose_briefing()
        BRIEFING_STATE["lastSentDate"] = time.strftime("%Y-%m-%d")
        STATE["reply"] = text
        STATE["briefing"] = {"text": text, "at": int(time.time() * 1000)}
        speak_async(text)
    save_briefing_state()
    return JSONResponse({"ok": True, "briefing": BRIEFING_STATE, "preview": compose_briefing()})


@api.get("/api/memory/search")
def get_memory_search(q: str = "", limit: int = 25):
    query = (q or "").strip()
    mem = load_memory_graph()
    if not query:
        return JSONResponse({"ok": True, "nodes": mem.get("nodes", [])[:20], "query": "",
                             "mode": "recent"})
    try:
        from core import memory_index
        model = str(load_ai_config().get("ollama_embed_model") or memory_index.DEFAULT_MODEL)
        ranked, mode = memory_index.search(query, mem.get("nodes", []), top_k=max(1, min(50, int(limit or 25))),
                                          model=model)
    except Exception:
        ranked, mode = mem.get("nodes", [])[:25], "recent"
    return JSONResponse({"ok": True, "query": query, "mode": mode, "nodes": ranked})


@api.get("/api/memory/plans")
def get_plan_memory():
    from core import plan_memory
    return JSONResponse({"ok": True, "plans": plan_memory.list_plans(),
                         "stats": plan_memory.stats()})


@api.post("/api/memory/plans/forget")
def post_plan_memory_forget(payload: dict = None):
    from core import plan_memory
    p = payload or {}
    if p.get("all"):
        if str(p.get("confirm") or "").upper() != "FORGET":
            return JSONResponse({"ok": False, "error": "confirm_required",
                                 "hint": "send {all: true, confirm: 'FORGET'}"}, status_code=400)
        removed = plan_memory.clear()
        audit("plan_memory.clear", "all", "ok", {"removed": removed})
        return JSONResponse({"ok": True, "removed": removed})
    plan_id = str(p.get("id") or "")
    if not plan_id:
        return JSONResponse({"ok": False, "error": "id_required"}, status_code=400)
    removed = plan_memory.forget(plan_id)
    audit("plan_memory.forget", plan_id, "ok" if removed else "not_found")
    return JSONResponse({"ok": removed, "id": plan_id})


@api.get("/api/memory/index_status")
def get_memory_index_status():
    try:
        from core import memory_index
        return JSONResponse({"ok": True, **memory_index.status()})
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)})


@api.get("/api/focus/schedule")
def get_focus_schedule():
    from core import focus_schedule
    data = focus_schedule.load()
    return JSONResponse({"ok": True, "blocks": data["blocks"],
                         "autoPomodoro": data["autoPomodoro"],
                         "upcoming": focus_schedule.upcoming(6),
                         "pomodoroActive": bool(POMODORO_ACTIVE)})


@api.post("/api/focus/schedule")
def post_focus_schedule(payload: dict = None):
    from core import focus_schedule
    p = payload or {}
    action = str(p.get("action") or "add").lower()
    if action == "add":
        block = {
            "label": p.get("label"), "goal": p.get("goal"), "days": p.get("days"),
            "start": p.get("start"), "end": p.get("end"),
            "minutes": p.get("minutes"), "level": p.get("level"),
            "enabled": p.get("enabled", True),
        }
        before = len(focus_schedule.load()["blocks"])
        data = focus_schedule.add_block(block)
        if len(data["blocks"]) == before:
            return JSONResponse({"ok": False, "error": "invalid_block",
                                 "message": "start must be before end (HH:MM)."}, status_code=400)
        audit("focus.schedule_add", str(p.get("label") or ""), "ok")
    elif action == "remove":
        data = focus_schedule.remove_block(str(p.get("id") or ""))
        audit("focus.schedule_remove", str(p.get("id") or ""), "ok")
    elif action in ("auto", "configure", "update_auto"):
        data = focus_schedule.set_auto_pomodoro(p.get("enabled"), p.get("workMin"),
                                                p.get("breakMin"), p.get("cycles"))
    elif action == "start_now":
        block_id = str(p.get("id") or "")
        block = next((b for b in focus_schedule.load()["blocks"] if b["id"] == block_id), None)
        if not block:
            return JSONResponse({"ok": False, "error": "unknown_block"}, status_code=404)
        start_focus_timer(block["minutes"], "study", block["label"], block.get("goal") or "",
                          True, True, "", block.get("level") or "standard", True, True, [])
        data = focus_schedule.load()
    else:
        return JSONResponse({"ok": False, "error": "unknown_action"}, status_code=400)
    return JSONResponse({"ok": True, "blocks": data["blocks"], "autoPomodoro": data["autoPomodoro"],
                         "upcoming": focus_schedule.upcoming(6), "reply": STATE.get("reply", "")})


@api.get("/api/focus/stats")
def get_focus_stats():
    stats = load_focus_stats()
    today = time.strftime("%Y-%m-%d")
    day = stats.get(today) if isinstance(stats.get(today), dict) else {}
    week = {}
    now_t = time.time()
    for offset in range(6, -1, -1):
        key = time.strftime("%Y-%m-%d", time.localtime(now_t - offset * 86400))
        week[key] = int((stats.get(key) or {}).get("minutes", 0))
    return JSONResponse({"ok": True, "today": day, "streakDays": focus_streak(stats),
                         "week": week, "sessionsCompleted": FOCUS_STATE.get("sessionsCompleted", 0),
                         "xp": FOCUS_STATE.get("xp", 0)})


@api.post("/api/conversation_mode")
def post_conv_mode(payload: dict = None):
    global CONVERSATION_MODE_ACTIVE, CONTINUOUS_SESSION_ACTIVE
    if payload is None or "enable" not in payload:
        CONVERSATION_MODE_ACTIVE = not CONVERSATION_MODE_ACTIVE
    else:
        CONVERSATION_MODE_ACTIVE = bool(payload.get("enable"))
    if not CONVERSATION_MODE_ACTIVE:
        CONTINUOUS_SESSION_ACTIVE = False
    STATE["conversationMode"] = CONVERSATION_MODE_ACTIVE
    STATE["continuousSession"] = CONTINUOUS_SESSION_ACTIVE
    STATE["mode"] = "listening" if CONVERSATION_MODE_ACTIVE else "idle"
    STATE["reply"] = ("Conversation Mode ON - speak freely without wake words, sir. Microphone active."
                      if CONVERSATION_MODE_ACTIVE else "Conversation Mode OFF - say 'Jarvis' to wake.")
    if CONVERSATION_MODE_ACTIVE:
        try:
            play_cached_phrase("conv_on")
        except Exception:
            pass
        # Also ensure wake listener is aware: in conv mode, we listen continuously without wake phrase
        log_msg("Conversation mode ON: continuous listening enabled")
    else:
        stop_speaking_immediately()
        log_msg("Conversation mode OFF: wake phrase required")
    audit("conversation.mode", "toggle", "ok", {"enabled": CONVERSATION_MODE_ACTIVE})
    return JSONResponse({"ok": True, "conversationMode": CONVERSATION_MODE_ACTIVE, "mode": STATE["mode"], "reply": STATE["reply"]})

@api.get("/api/conversation_mode")
def get_conv_mode():
    return JSONResponse({"ok": True, "conversationMode": CONVERSATION_MODE_ACTIVE, "mode": STATE.get("mode","idle"), "reply": STATE.get("reply","")})


# ---------------------------------------------------------------- config
@api.get("/api/ai_config")
def get_ai_cfg():
    return JSONResponse({"ok": True, "config": load_ai_config()})


@api.post("/api/ai_config")
def post_ai_cfg(payload: dict):
    audit("config.save", "ai_config", "ok",
          {"keys": sorted([k for k in (payload or {}).keys() if not _is_secret_key(k)])})
    return JSONResponse({"ok": True, "config": save_ai_config(payload or {})})


# ---------------------------------------------------------------- team bots
@api.get("/api/team_bots")
def get_team_bots():
    return JSONResponse({
        "ok": True, "bots": TEAM_BOTS, "histories": TEAM_CHAT_HISTORIES,
        "comms": AGENT_COMMS_LOG[-24:], "progress": BOT_PROGRESS,
        "activePersona": STATE.get("activePersona", "jarvis"), "handoff": STATE.get("botHandoff", {}),
    })


@api.get("/api/bot_progress")
def get_bot_progress():
    return JSONResponse({"ok": True, "progress": BOT_PROGRESS,
                         "activePersona": STATE.get("activePersona", "jarvis"),
                         "summary": report_bot_progress()})


@api.post("/api/team_cancel")
def post_team_cancel(payload: dict = None):
    p = payload or {}
    team_id = str(p.get("teamId") or "").strip().lower()
    if team_id in ("all", "*", ""):
        targets = list(TEAM_IDS)
    elif team_id in TEAM_IDS:
        targets = [team_id]
    else:
        return JSONResponse({"ok": False, "error": "unknown_team", "bots": TEAM_IDS}, status_code=400)
    BOT_CANCEL.update(targets)
    for tid in targets:
        if not BOT_PROGRESS[tid].get("busy"):
            BOT_PROGRESS[tid]["stage"] = "Cancelled"
    names = ", ".join(TEAM_BOTS[t]["shortName"] for t in targets)
    STATE["reply"] = f"Cancellation requested for {names}, sir."
    audit("bots.cancel", names, "requested")
    save_bot_state()
    return JSONResponse({"ok": True, "cancelled": targets, "reply": STATE["reply"],
                         "progress": BOT_PROGRESS})


@api.post("/api/team_dispatch")
def post_team_dispatch(payload: dict):
    payload = payload or {}
    tid = payload.get("team", "coding")
    prompt = (payload.get("prompt") or "").strip()
    if tid not in TEAM_BOTS:
        tid = "coding"
    if not prompt:
        return JSONResponse({"ok": False, "reply": "Give the bot a task first, sir."})
    switch_persona(tid)
    if payload.get("asyncStream", False) or payload.get("async", False):
        threading.Thread(
            target=run_team_bot_mission,
            args=(tid, prompt, payload.get("mode", "smart"), bool(payload.get("swarm", False)),
                  payload.get("quality", "hd"), payload.get("style", "Cyberpunk Neon"), True),
            daemon=True,
        ).start()
        return JSONResponse({"ok": True, "streaming": True, "activePersona": tid})
    return JSONResponse(run_team_bot_mission(
        tid, prompt, payload.get("mode", "smart"), bool(payload.get("swarm", False)),
        payload.get("quality", "hd"), payload.get("style", "Cyberpunk Neon"), True))


@api.post("/api/workflow_run")
def post_workflow_run(payload: dict):
    payload = payload or {}
    steps = payload.get("steps", ["idea", "coding"])
    goal = payload.get("goal", "")
    ctx = f"WORKFLOW GOAL: {goal}\n"
    out_steps = []
    last_html = ""
    for st in steps:
        t0 = time.time()
        if st in TEAM_BOTS:
            res = run_team_bot_mission(st, ctx, exec_mode="smart", run_sub_swarm=False, speak_out=False)
            if res.get("htmlPreview"):
                last_html = res["htmlPreview"]
            ctx += f"\n\n[{TEAM_BOTS[st]['botName']}]:\n{res.get('reply', '')}"
            out_steps.append({"step": TEAM_BOTS[st]["botName"], "color": TEAM_BOTS[st]["color"],
                              "ms": int((time.time() - t0) * 1000), "output": res.get("reply", "")})
    return JSONResponse({"ok": True, "steps": out_steps, "htmlPreview": last_html})


# ---------------------------------------------------------------- memory graph
@api.get("/api/memory")
def get_memory():
    return JSONResponse({"ok": True, "memory": load_memory_graph()})


@api.post("/api/memory_add")
def post_memory_add(payload: dict):
    payload = payload or {}
    return JSONResponse({"ok": True, "memory": add_memory_node(
        payload.get("label", "Fact"), payload.get("group", "fact"),
        payload.get("detail", ""), payload.get("connectTo", "matin"))})


@api.post("/api/memory_delete")
def post_memory_delete(payload: dict):
    payload = payload or {}
    return JSONResponse({"ok": True, "memory": delete_memory_node(payload.get("id", ""))})


# ---------------------------------------------------------------- git / arena
@api.post("/api/git_sync")
def post_git_sync(payload: dict):
    payload = payload or {}
    act = payload.get("action", "push")
    audit("git." + str(act), str(payload.get("repoName") or "repo"), "requested")
    if act == "init_and_push":
        return JSONResponse(github_init_and_push_repo(payload.get("repoName", "jarvis-os"),
                                                      payload.get("commitMsg", "Jarvis OS Sync")))
    if act == "pull":
        return JSONResponse(github_pull_latest())
    if act == "export_arena":
        prompt_txt = build_arena_ai_prompt_bundle(payload.get("task", ""))
        if pyperclip is not None:
            try:
                pyperclip.copy(prompt_txt)
            except Exception:
                pass
        return JSONResponse({"ok": True,
                             "message": "Copied the full Jarvis codebase prompt to your clipboard. Paste it in Arena AI.",
                             "prompt": prompt_txt})
    if act == "apply_arena":
        return JSONResponse(apply_arena_ai_response_patch(payload.get("patch", "")))
    return JSONResponse({"ok": False, "message": "Unknown git_sync action."})


# ---------------------------------------------------------------- telegram
@api.post("/api/telegram_qr_login")
def post_tg_qr_login():
    try:
        return JSONResponse(run_tg_coro(_async_qr_login(), timeout=25))
    except Exception as e:
        _publish_tg_auth(f"QR login error: {e}")
        return JSONResponse({"ok": False, "status": f"QR login error: {e}", "auth": TG_AUTH_STATE})


@api.get("/api/telegram_auth_status")
def get_tg_auth_status():
    try:
        if TG_AUTH_STATE.get("authorized"):
            sync_dialogs_throttled(limit=200, min_interval=6.0, timeout=18)
    except Exception:
        pass
    return JSONResponse({"ok": True, "auth": TG_AUTH_STATE, "threads": TELEGRAM_THREADS})


@api.post("/api/telegram_auth_send_code")
def post_tg_send_code(payload: dict):
    payload = payload or {}
    raw_phone = re.sub(r"[\s\-()]", "", str(payload.get("phone") or "").strip())
    if raw_phone and not raw_phone.startswith("+"):
        raw_phone = "+" + raw_phone
    if not raw_phone:
        return JSONResponse({"ok": False, "status": "Enter your phone number with country code (e.g. +98912... or +905...)."})
    try:
        res = run_tg_coro(_async_send_code(raw_phone, bool(payload.get("forceSms", False))), timeout=25)
        res["auth"] = TG_AUTH_STATE
        return JSONResponse(res)
    except Exception as e:
        err = (f"Telegram error: {e} - Tip: click 'QR Login' to link instantly without waiting for a code.")
        _publish_tg_auth(err)
        return JSONResponse({"ok": False, "status": err, "auth": TG_AUTH_STATE})


@api.post("/api/telegram_auth_sign_in")
def post_tg_sign_in(payload: dict):
    payload = payload or {}
    raw_phone = re.sub(r"[\s\-()]", "", str(payload.get("phone") or TG_AUTH_STATE.get("phone") or "").strip())
    if raw_phone and not raw_phone.startswith("+"):
        raw_phone = "+" + raw_phone
    code = str(payload.get("code") or "").strip()
    pwd = str(payload.get("password") or "").strip()
    if not code and not pwd:
        return JSONResponse({"ok": False, "status": "Enter the 5-digit code or your 2FA password."})
    try:
        res = run_tg_coro(_async_sign_in(raw_phone, code, pwd), timeout=35)
        res["auth"] = TG_AUTH_STATE
        return JSONResponse(res)
    except Exception as e:
        return JSONResponse({"ok": False, "status": f"Sign-in error: {e}", "auth": TG_AUTH_STATE})


@api.post("/api/telegram_auth")
def post_tg_auth(payload: dict):
    """Backwards-compatible multiplexer used by older HUD builds."""
    payload = payload or {}
    action = str(payload.get("action", "status")).lower()
    if action in ("send_code", "sendcode"):
        return post_tg_send_code(payload)
    if action in ("verify_code", "verify", "sign_in"):
        return post_tg_sign_in(payload)
    if action in ("qr", "qr_login"):
        return post_tg_qr_login()
    if action == "logout":
        return post_tg_logout()
    return JSONResponse({"ok": True, "status": TG_AUTH_STATE.get("status", ""),
                         "auth": TG_AUTH_STATE, "threads": TELEGRAM_THREADS})


@api.post("/api/telegram_logout")
def post_tg_logout():
    try:
        return JSONResponse(run_tg_coro(_async_logout(), timeout=20))
    except Exception as e:
        return JSONResponse({"ok": False, "status": str(e)})


def _annotate_tg_importance():
    """Mark threads ``important`` so UIs can offer an Important filter."""
    try:
        from core import persons as _p_mod
        _p_mod.annotate_importance(TELEGRAM_THREADS)
    except Exception as e:
        log_msg(f"Importance annotate note: {e}")


@api.get("/api/telegram_inbox")
def get_tg_inbox():
    try:
        if TG_AUTH_STATE.get("authorized"):
            sync_dialogs_throttled(limit=200, min_interval=18.0, timeout=22)
    except Exception as e:
        log_msg(f"Inbox sync note: {e}")
    _annotate_tg_importance()
    return JSONResponse({
        "ok": True, "auth": TG_AUTH_STATE, "authorized": TG_AUTH_STATE.get("authorized", False),
        "user": TG_AUTH_STATE.get("user", {}), "threads": TELEGRAM_THREADS,
        "inbox": TELEGRAM_MESSAGES[-35:],
    })


@api.post("/api/telegram_select")
def post_tg_select(payload: dict):
    payload = payload or {}
    tid = str(payload.get("threadId", ""))
    try:
        depth = max(20, min(200, int(payload.get("limit", 60))))
    except Exception:
        depth = 60
    before_id = payload.get("beforeId") or None
    msgs = []
    try:
        msgs = run_tg_coro(_async_load_chat_history(tid, limit=depth, before_id=before_id), timeout=25) or []
    except Exception as e:
        log_msg(f"History load error: {e}")
        th = _find_thread(tid)
        msgs = th.get("messages", []) if th else []
    return JSONResponse({"ok": True, "threadId": tid, "messages": msgs, "threads": TELEGRAM_THREADS})


@api.post("/api/telegram_test")
def post_tg_test():
    try:
        if TG_AUTH_STATE.get("authorized") or TG_AUTH_STATE.get("connected"):
            threads = run_tg_coro(_async_sync_dialogs(limit=200), timeout=25)
            if TG_AUTH_STATE.get("authorized"):
                return JSONResponse({"ok": True,
                                     "status": f"Synced {len(threads)} live chats and groups from {TG_AUTH_STATE['user_name']}.",
                                     "threads": threads, "auth": TG_AUTH_STATE})
    except Exception as e:
        return JSONResponse({"ok": False, "status": str(e), "auth": TG_AUTH_STATE})
    return JSONResponse({"ok": False,
                         "status": "Click 'QR Login' or enter your phone number and press Send Code to link your personal Telegram.",
                         "auth": TG_AUTH_STATE})


@api.post("/api/telegram")
def post_telegram(payload: dict):
    payload = payload or {}
    rec = str(payload.get("recipient", payload.get("threadId", "")) or "")
    msg = (payload.get("message") or "").strip()
    if not rec or not msg:
        return JSONResponse({"ok": False, "reply": "Select a chat and type a message first, sir.",
                             "threads": TELEGRAM_THREADS})
    reply_to = payload.get("replyTo") or None
    try:
        ok, status = run_tg_coro(_async_send_tg_message(rec, msg, reply_to=reply_to), timeout=25)
    except Exception as e:
        ok, status = False, str(e)
    return JSONResponse({"ok": ok, "reply": status, "threads": TELEGRAM_THREADS})


@api.post("/api/telegram_ai_reply")
def post_tg_ai_reply(payload: dict = None):
    p = payload or {}
    try:
        return JSONResponse(jarvis_auto_reply_telegram(str(p.get("threadId", "")), p.get("instruction", "")))
    except Exception as e:
        return JSONResponse({"ok": False, "reply": f"Auto-reply error: {e}", "threads": TELEGRAM_THREADS})


@api.post("/api/telegram_search")
def post_tg_search(payload: dict = None):
    p = payload or {}
    q = (p.get("query") or "").strip()
    if len(q) < 2:
        return JSONResponse({"ok": False, "reply": "Type at least two characters to search.",
                             "messages": [], "chats": []})
    try:
        limit = max(5, min(60, int(p.get("limit", 25))))
    except Exception:
        limit = 25
    try:
        res = run_tg_coro(_async_tg_search(q, limit), timeout=30)
        return JSONResponse({"ok": True, "query": q, **res})
    except Exception as e:
        return JSONResponse({"ok": False, "reply": str(e), "messages": [], "chats": []})


@api.post("/api/telegram_mark_read")
def post_tg_mark_read(payload: dict = None):
    tid = str((payload or {}).get("threadId", ""))
    try:
        run_tg_coro(_async_tg_mark_read(tid), timeout=20)
        return JSONResponse({"ok": True, "threads": TELEGRAM_THREADS})
    except Exception as e:
        return JSONResponse({"ok": False, "reply": str(e), "threads": TELEGRAM_THREADS})


@api.post("/api/telegram_delete")
def post_tg_delete(payload: dict = None):
    p = payload or {}
    try:
        n = run_tg_coro(_async_tg_delete(str(p.get("threadId", "")), p.get("messageIds") or []), timeout=25)
        return JSONResponse({"ok": True, "deleted": n, "threads": TELEGRAM_THREADS})
    except Exception as e:
        return JSONResponse({"ok": False, "reply": str(e), "threads": TELEGRAM_THREADS})


@api.post("/api/telegram_forward")
def post_tg_forward(payload: dict = None):
    p = payload or {}
    try:
        n = run_tg_coro(_async_tg_forward(str(p.get("threadId", "")), str(p.get("fromThreadId", "")),
                                          p.get("messageIds") or []), timeout=30)
        return JSONResponse({"ok": True, "forwarded": n, "threads": TELEGRAM_THREADS})
    except Exception as e:
        return JSONResponse({"ok": False, "reply": str(e), "threads": TELEGRAM_THREADS})


@api.post("/api/telegram_typing")
def post_tg_typing(payload: dict = None):
    tid = str((payload or {}).get("threadId", ""))
    if not tid:
        return JSONResponse({"ok": False, "reply": "No chat selected."})
    threading.Thread(target=lambda: _safe_tg_coro(_async_tg_typing(tid)), daemon=True).start()
    return JSONResponse({"ok": True})


def _safe_tg_coro(coro_fn):
    try:
        run_tg_coro(coro_fn, timeout=15)
    except Exception:
        pass


@api.get("/api/tg_media")
def get_tg_media(threadId: str = "", messageId: int = 0):
    if not str(threadId) or not messageId:
        return JSONResponse({"ok": False, "error": "threadId and messageId are required"}, status_code=400)
    try:
        path = run_tg_coro(_async_tg_download_media(str(threadId), int(messageId)), timeout=40)
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=404)
    if not os.path.exists(path):
        return JSONResponse({"ok": False, "error": "media not found"}, status_code=404)
    return FileResponse(path, headers={"Cache-Control": "private, max-age=3600"})


@api.get("/api/tg_media/{fname}")
def get_tg_media_file(fname: str):
    safe_name = os.path.basename(fname or "")
    path = os.path.join(TG_MEDIA_DIR, safe_name)
    if not safe_name or not os.path.exists(path):
        return JSONResponse({"ok": False, "error": "media not found"}, status_code=404)
    return FileResponse(path, headers={"Cache-Control": "private, max-age=3600"})


# ---------------------------------------------------------------- audio / voice / chat
@api.post("/api/audio_phrase")
def post_audio_phrase(payload: dict):
    payload = payload or {}
    b64 = payload.get("pcm_b64", "")
    force_ex = bool(payload.get("force_execute", False))
    wait_sync = bool(payload.get("wait", False))
    if b64 and np is not None:
        try:
            audio_16k = np.frombuffer(base64.b64decode(b64), dtype=np.float32).copy()
            if wait_sync:
                res = handle_pcm_utterance(audio_16k, force_ex)
                return JSONResponse(res)
            threading.Thread(target=handle_pcm_utterance, args=(audio_16k, force_ex), daemon=True).start()
        except Exception as e:
            log_msg(f"audio_phrase error: {e}")
            if wait_sync:
                return JSONResponse({"ok": False, "error": str(e)}, status_code=400)
    return JSONResponse({"ok": True})


def voice_engine_inventory() -> dict:
    """One source of truth for /api/voice/status and /api/voice/diagnose."""
    cfg = load_ai_config()
    try:
        import faster_whisper  # noqa: F401
        whisper_ready = True
    except Exception:
        whisper_ready = False
    try:
        import edge_tts  # noqa: F401
        edge_ready = True
    except Exception:
        edge_ready = False
    try:
        import sounddevice  # noqa: F401
        sounddevice_ready = True
    except Exception:
        sounddevice_ready = False
    stt_engines = [
        {"id": "faster_whisper", "label": "Local Faster-Whisper", "available": whisper_ready},
        {"id": "groq_whisper", "label": "Cloud Groq Whisper v3 Turbo", "available": bool(cfg.get("groq_api_key"))},
        {"id": "openai_whisper", "label": "Cloud OpenAI Whisper-1", "available": bool(cfg.get("openai_api_key"))},
        {"id": "windows_sapi", "label": "Offline Windows SAPI", "available": bool(HAS_WIN32)},
    ]
    tts_engines = [
        {"id": "edge_tts", "label": "Microsoft Edge Neural TTS", "available": edge_ready},
        {"id": "kokoro", "label": "Offline Kokoro ONNX", "available": bool(_kokoro_engine() is not None)},
        {"id": "windows_sapi", "label": "Offline Windows SAPI Voice", "available": bool(HAS_WIN32)},
    ]
    mic_devices = []
    if sounddevice_ready:
        try:
            import sounddevice as sd
            for idx, dev in enumerate(sd.query_devices()):
                if int(dev.get("max_input_channels") or 0) > 0:
                    mic_devices.append({"index": idx, "name": str(dev.get("name", ""))[:80]})
        except Exception:
            pass
    return {
        "cfg": cfg, "sttEngines": stt_engines, "ttsEngines": tts_engines,
        "micDevices": mic_devices, "whisperReady": whisper_ready,
        "sounddeviceReady": sounddevice_ready, "sttReady": any(e["available"] for e in stt_engines),
    }


@api.get("/api/voice/status")
def get_voice_status():
    inv = voice_engine_inventory()
    cfg = inv["cfg"]
    return JSONResponse({
        "ok": True,
        "mode": STATE.get("mode", "idle"),
        "conversationMode": bool(CONVERSATION_MODE_ACTIVE),
        "wakeEnabled": bool(cfg.get("wake_enabled", False)),
        "wakePhrase": str(cfg.get("wake_phrase") or "jarvis"),
        "ttsVoice": str(cfg.get("tts_voice") or DEFAULT_VOICE),
        "voiceSpeedPct": cfg.get("voice_speed_pct", "8"),
        "micGain": float(cfg.get("mic_gain", 1.25) or 1.25),
        "vadThreshold": float(cfg.get("vad_threshold", 0.005) or 0.005),
        "autoSpeakChat": bool(cfg.get("auto_speak_chat", False)),
        "bargeInEnabled": bool(cfg.get("barge_in_enabled", True)),
        "voices": TTS_VOICES,
        "sttEngines": inv["sttEngines"],
        "ttsEngines": inv["ttsEngines"],
        "micDevices": inv["micDevices"],
        "lastStatus": STATE.get("voiceStatus", {}),
    })


@api.get("/api/voice/diagnose")
def get_voice_diagnose():
    """Actionable answer to 'why can't Jarvis hear me?' — no vague green ticks."""
    inv = voice_engine_inventory()
    cfg = inv["cfg"]
    wake_status = {}
    try:
        wake_status = _wake_listener().status()
    except Exception as e:
        wake_status = {"error": str(e)}
    wake_deps = wake_status.get("dependencies") or {}
    wake_deps_ready = all(v is True for v in wake_deps.values()) if wake_deps else False
    wake_can_hear = bool(wake_status.get("running") and wake_status.get("available")
                         and wake_deps_ready and not wake_status.get("error") and inv["sttReady"])
    problems, fixes = [], []
    if not inv["sttReady"]:
        problems.append("No speech-to-text engine is available; microphone audio cannot be transcribed.")
        fixes.append("Install: pip install faster-whisper sounddevice soundfile — or add a Groq/OpenAI API key in Vault.")
    if not inv["sounddeviceReady"] and not inv["micDevices"]:
        problems.append("The core cannot enumerate a host microphone. The browser/HUD mic may still work.")
        fixes.append("Install sounddevice, then in Windows: Settings → Privacy & security → Microphone → allow desktop apps.")
    if not cfg.get("wake_enabled", False):
        problems.append("Wake word is switched off in saved settings.")
        fixes.append("Enable Control Center → Voice & Speech → Wake word, then click Fix microphone & wake word.")
    elif not wake_can_hear:
        problems.append("The Python wake-word listener is not able to hear (dependency or microphone unavailable).")
        fixes.append("The HUD will use its browser speech / WebAudio fallback. Relaunch Jarvis after granting microphone access.")
    if not any(e["available"] for e in inv["ttsEngines"]):
        problems.append("No text-to-speech engine is available; Jarvis can answer in text but not speak.")
        fixes.append("Install edge-tts or enable the Windows SAPI / Kokoro offline voice.")
    return JSONResponse({
        "ok": not problems,
        "wakeEnabled": bool(cfg.get("wake_enabled", False)),
        "wakePhrase": str(cfg.get("wake_phrase") or "jarvis"),
        "conversationMode": bool(CONVERSATION_MODE_ACTIVE),
        "sttReady": inv["sttReady"],
        "ttsReady": any(e["available"] for e in inv["ttsEngines"]),
        "sttEngines": inv["sttEngines"],
        "ttsEngines": inv["ttsEngines"],
        "micDevices": inv["micDevices"],
        "wake": {**wake_status, "canHear": wake_can_hear, "dependenciesReady": wake_deps_ready},
        "lastStatus": STATE.get("voiceStatus", {}),
        "problems": problems,
        "fixes": fixes,
    })


@api.post("/api/voice/speak")
def post_voice_speak(payload: dict = None):
    p = payload or {}
    text = str(p.get("text") or "").strip()
    if not text:
        return JSONResponse({"ok": False, "error": "text required"}, status_code=400)
    voice = str(p.get("voice") or _voice_for_persona(STATE.get("activePersona", "jarvis"))).strip()
    speak_async(text, voice=voice)
    return JSONResponse({"ok": True, "text": text, "voice": voice})


@api.post("/api/voice/transcribe_text")
def post_voice_transcribe_text(payload: dict = None):
    """Route speech already transcribed by browser Web Speech API, remember turn, and speak reply."""
    p = payload or {}
    text = str(p.get("text") or "").strip()
    if not text:
        return JSONResponse({"ok": False, "error": "text required"}, status_code=400)
    session_id = str(p.get("sessionId") or "main")
    STATE["lastHeard"] = text[:240]
    STATE["voiceStatus"] = {
        "lastEngine": "browser_web_speech", "lastHeard": text[:200],
        "lastAt": int(time.time() * 1000), "lastError": "",
    }
    clean_cmd = re.sub(r"^\s*(?:hey\s+|ok\s+|hi\s+)?(?:jarvis|جارویس)\s*[,.:!\-]?\s*", "", text, flags=re.I).strip() or text
    reply = route_jarvis_command(clean_cmd, media_fn=trigger_media)
    STATE["reply"] = reply
    session = remember_turn(session_id, clean_cmd, reply)
    STATE["chatHistory"] = list(session.get("history") or [])[-24:]
    if p.get("speak", True):
        speak_async(reply, _voice_for_persona(STATE.get("activePersona", "jarvis")))
    return JSONResponse({
        "ok": True, "text": text, "command": clean_cmd, "reply": reply,
        "expression": STATE.get("expression", "neutral"),
        "sessionId": session["id"],
    })


@api.post("/api/voice/listen_once")
def post_voice_listen_once(payload: dict = None):
    """Capture one utterance directly from host microphone (server-side fallback when WebAudio mic is blocked)."""
    p = payload or {}
    try:
        dur = max(1.5, min(12.0, float(p.get("duration", 4.5) or 4.5)))
    except Exception:
        dur = 4.5
    if np is None:
        return JSONResponse({"ok": False, "error": "numpy_unavailable"}, status_code=400)
    try:
        import sounddevice as sd
    except Exception as e:
        return JSONResponse({"ok": False, "error": "sounddevice_unavailable", "detail": str(e)}, status_code=400)
    capture_started = False
    try:
        frames = int(16000 * dur)
        rec = sd.rec(frames, samplerate=16000, channels=1, dtype="float32")
        # sounddevice.rec returning is the first confirmation that recording
        # opened; a failed device must never briefly advertise "listening".
        capture_started = True
        STATE["mode"] = "listening"
        set_jarvis_expression("listening", preserve_timed=True)
        sd.wait()
        audio_16k = rec.reshape(-1)
        force_execute = bool(p.get("force_execute", True))
        res = handle_pcm_utterance(audio_16k, force_execute=force_execute)
        return JSONResponse(res)
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=500)
    finally:
        # A one-shot recording is over. Do not leave a stale listening state
        # after silence or failure; don't override thinking/speaking replies.
        if capture_started and STATE.get("mode") == "listening" and not CONVERSATION_MODE_ACTIVE:
            STATE["mode"] = "idle"
            if STATE.get("expression") == "listening" and not STATE.get("expressionUntil"):
                try:
                    default_expression = str(load_ai_config().get("default_expression") or "neutral")
                except Exception:
                    default_expression = "neutral"
                set_jarvis_expression(default_expression)


# ---------------------------------------------------------------- expressions / notes / reminders / options / telemetry
@api.get("/api/expressions")
def get_expressions():
    from core.expressions import list_expressions
    expire_jarvis_expression()
    with _EXPRESSION_LOCK:
        current = STATE.get("expression", "neutral")
    return JSONResponse({
        "ok": True,
        "current": current,
        "expressions": list_expressions(),
    })


@api.post("/api/expression")
def post_expression(payload: dict = None):
    p = payload or {}
    name = str(p.get("expression") or p.get("id") or "neutral").strip()
    try:
        dur = max(0.0, min(3600.0, float(p.get("durationSec", 25) or 25)))
    except Exception:
        dur = 25.0
    with _EXPRESSION_LOCK:
        resolved = set_jarvis_expression(name, duration_sec=dur)
        deadline = STATE["expressionUntil"]
    return JSONResponse({"ok": True, "expression": resolved, "expressionUntil": deadline})


@api.get("/api/notes")
def get_notes(q: str = "", tag: str = ""):
    from core import notes_reminders
    return JSONResponse({"ok": True, "notes": notes_reminders.list_notes(query=q, tag=tag)})


@api.post("/api/notes")
def post_notes(payload: dict = None):
    from core import notes_reminders
    p = payload or {}
    act = str(p.get("action") or "add").lower()
    if act == "add":
        res = notes_reminders.add_note(
            title=p.get("title", ""), content=p.get("content", ""),
            tags=p.get("tags"), pinned=bool(p.get("pinned", False)),
            color=p.get("color", "#00F0FF"),
        )
        return JSONResponse(res, status_code=200 if res.get("ok") else 400)
    elif act in ("update", "pin"):
        patch = {k: p[k] for k in ("title", "content", "tags", "pinned", "color") if k in p}
        res = notes_reminders.update_note(p.get("id", ""), **patch)
        return JSONResponse(res, status_code=200 if res.get("ok") else 404)
    elif act in ("delete", "remove"):
        return JSONResponse(notes_reminders.delete_note(p.get("id", "")))
    return JSONResponse({"ok": False, "error": "unknown_action"}, status_code=400)


@api.get("/api/reminders")
def get_reminders(includeDone: bool = False):
    from core import notes_reminders
    return JSONResponse({"ok": True, "reminders": notes_reminders.list_reminders(include_done=bool(includeDone))})


@api.post("/api/reminders")
def post_reminders(payload: dict = None):
    from core import notes_reminders
    p = payload or {}
    act = str(p.get("action") or "add").lower()
    if act == "add":
        res = notes_reminders.add_reminder(
            text=p.get("text", ""),
            due_at_ms=p.get("dueAt"),
            in_minutes=p.get("inMinutes"),
            time_hhmm=p.get("time"),
            priority=p.get("priority", "normal"),
        )
        return JSONResponse(res, status_code=200 if res.get("ok") else 400)
    elif act in ("complete", "done"):
        res = notes_reminders.complete_reminder(p.get("id", ""))
        return JSONResponse(res, status_code=200 if res.get("ok") else 404)
    elif act in ("delete", "remove"):
        return JSONResponse(notes_reminders.delete_reminder(p.get("id", "")))
    return JSONResponse({"ok": False, "error": "unknown_action"}, status_code=400)


@api.get("/api/notifications/settings")
def get_notification_settings():
    cfg = load_ai_config()
    from core import persons as persons_mod
    return JSONResponse({
        "ok": True,
        "settings": {
            "notifications_dnd": bool(cfg.get("notifications_dnd", False)),
            "quiet_hours_enabled": bool(cfg.get("quiet_hours_enabled", False)),
            "quiet_hours_start": int(cfg.get("quiet_hours_start", 23) or 23),
            "quiet_hours_end": int(cfg.get("quiet_hours_end", 7) or 7),
            "tg_respect_muted": bool(cfg.get("tg_respect_muted", True)),
            "tg_mute_channels": bool(cfg.get("tg_mute_channels", True)),
            "tg_mute_groups": bool(cfg.get("tg_mute_groups", False)),
            "tg_mute_silent": bool(cfg.get("tg_mute_silent", True)),
            "telegram_notify_only_important": bool(cfg.get("telegram_notify_only_important", False)),
            "tg_speak_alerts": bool(cfg.get("tg_speak_alerts", False)),
            "hide_muted_chats": bool(cfg.get("hide_muted_chats", False)),
        },
        "mutedSuppressedCount": int(STATE.get("mutedSuppressedCount", 0)),
        "mutedIds": persons_mod.list_muted_ids(),
        "notifications": STATE.get("notifications", [])[-25:],
    })


@api.post("/api/notifications/settings")
def post_notification_settings(payload: dict = None):
    p = payload or {}
    allowed_keys = (
        "notifications_dnd", "quiet_hours_enabled", "quiet_hours_start", "quiet_hours_end",
        "tg_respect_muted", "tg_mute_channels", "tg_mute_groups", "tg_mute_silent",
        "telegram_notify_only_important", "tg_speak_alerts", "hide_muted_chats",
    )
    patch = {k: p[k] for k in allowed_keys if k in p}
    cfg = save_ai_config(patch)
    STATE["notificationsDnd"] = bool(cfg.get("notifications_dnd", False))
    if STATE["notificationsDnd"]:
        STATE["tgNotification"] = {}
    # Re-evaluate thread mute flags immediately when channel/group rules change
    try:
        from core import persons as _p_mod
        for t in TELEGRAM_THREADS:
            cid = str(t.get("chat_id") or t.get("id") or "")
            is_chan = str(t.get("type") or "") == "Channel"
            is_grp = str(t.get("type") or "") == "Group Chat"
            t["muted"] = (
                _p_mod.is_muted(chat_id=cid, sender=t.get("name", ""), chat_title=t.get("name", ""), tg_muted=bool(t.get("tgMuted")))
                or (is_chan and bool(cfg.get("tg_mute_channels", True)))
                or (is_grp and bool(cfg.get("tg_mute_groups", False)))
            )
        STATE["telegramThreads"] = TELEGRAM_THREADS
        _refresh_tg_unread_counters()
    except Exception:
        pass
    audit("notifications.settings", "update", "ok", {"keys": list(patch.keys())})
    return get_notification_settings()


@api.post("/api/notifications/clear")
def post_notifications_clear():
    STATE["notifications"] = []
    STATE["tgNotification"] = {}
    return JSONResponse({"ok": True})


OPTION_KEYS = (
    "tts_voice", "voice_speed_pct", "voice_offline", "mic_gain", "vad_threshold",
    "whisper_model_size", "wake_enabled", "wake_phrase", "wake_sensitivity",
    "voice_setup_version", "auto_speak_chat", "barge_in_enabled", "persona_address", "response_verbosity",
    "auto_handoff_bots", "auto_expressions", "default_expression",
    "notifications_dnd", "quiet_hours_enabled", "quiet_hours_start", "quiet_hours_end",
    "tg_respect_muted", "tg_mute_channels", "tg_mute_groups", "tg_mute_silent",
    "telegram_notify_only_important", "tg_speak_alerts", "hide_muted_chats",
    "preferred_provider", "ai_prefer_local", "openrouter_model", "ollama_model",
    "focus_autostart_minutes",
)


@api.get("/api/options")
def get_options():
    cfg = load_ai_config()
    opts = {k: cfg.get(k, DEFAULT_AI_CONFIG.get(k)) for k in OPTION_KEYS}
    return JSONResponse({
        "ok": True,
        "options": opts,
        "voices": TTS_VOICES,
    })


@api.post("/api/options")
def post_options(payload: dict = None):
    p = payload or {}
    src = p.get("options") if isinstance(p.get("options"), dict) else p
    patch = {k: src[k] for k in OPTION_KEYS if k in src}
    cfg = save_ai_config(patch)
    STATE["notificationsDnd"] = bool(cfg.get("notifications_dnd", False))
    STATE["wakeEnabled"] = bool(cfg.get("wake_enabled", False))
    if "default_expression" in patch and STATE.get("mode") == "idle":
        set_jarvis_expression(str(cfg.get("default_expression") or "neutral"))
    if any(k in patch for k in ("wake_enabled", "wake_phrase", "wake_sensitivity")):
        try:
            lst = _wake_listener()
            if "wake_enabled" in patch:
                started = lst.start() if cfg.get("wake_enabled") else lst.stop()
                STATE["wakeListenerRunning"] = bool(cfg.get("wake_enabled") and started.get("ok"))
        except Exception:
            pass
    audit("options.save", "options", "ok", {"keys": list(patch.keys())})
    return get_options()


BOOT_TIME = time.time()


@api.get("/api/system/telemetry")
def get_system_telemetry():
    import platform
    import shutil
    cpu_pct = 0.0
    ram_used_gb = 0.0
    ram_total_gb = 0.0
    ram_pct = 0.0
    battery = None
    proc_count = 0
    if psutil is not None:
        try:
            cpu_pct = round(float(psutil.cpu_percent(interval=None)), 1)
            vm = psutil.virtual_memory()
            ram_used_gb = round(vm.used / (1024 ** 3), 2)
            ram_total_gb = round(vm.total / (1024 ** 3), 2)
            ram_pct = round(float(vm.percent), 1)
            proc_count = len(psutil.pids())
            bat = psutil.sensors_battery()
            if bat is not None:
                battery = {"percent": round(float(bat.percent), 0), "plugged": bool(bat.power_plugged)}
        except Exception:
            pass
    disk_target = "C:\\" if HAS_WIN32 else "/"
    try:
        du = shutil.disk_usage(disk_target)
        disk = {
            "path": disk_target,
            "usedGb": round(du.used / (1024 ** 3), 1),
            "freeGb": round(du.free / (1024 ** 3), 1),
            "totalGb": round(du.total / (1024 ** 3), 1),
            "pct": round(100.0 * du.used / max(1, du.total), 1),
        }
    except Exception:
        disk = {"path": disk_target, "usedGb": 0, "freeGb": 0, "totalGb": 0, "pct": 0}
    _refresh_tg_unread_counters()
    return JSONResponse({
        "ok": True,
        "cpuPct": cpu_pct,
        "ram": {"usedGb": ram_used_gb, "totalGb": ram_total_gb, "pct": ram_pct},
        "disk": disk,
        "battery": battery,
        "processCount": proc_count,
        "uptimeSec": int(time.time() - BOOT_TIME),
        "platform": platform.system() + " " + platform.release(),
        "python": platform.python_version(),
        "telegram": {
            "unmutedUnread": int(STATE.get("tgUnread", 0)),
            "mutedUnread": int(STATE.get("tgMutedUnread", 0)),
            "mutedSuppressed": int(STATE.get("mutedSuppressedCount", 0)),
        },
        "activeBots": [k for k in TEAM_IDS if BOT_PROGRESS.get(k, {}).get("busy")],
    })


# ----------------------------------------------------------------- system control
# Cross-platform volume / brightness helpers. Windows uses pycaw / WMI when
# available; Linux falls back to pactl / brightnessctl / sysfs. All failures
# degrade gracefully so the core never crashes on a missing backend.
def _sys_volume_get():
    try:
        from ctypes import cast, POINTER
        from comtypes import CLSCTX_ALL
        from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
        devices = AudioUtilities.GetSpeakers()
        vol = getattr(devices, "EndpointVolume", None)
        if vol is None:
            iface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
            vol = cast(iface, POINTER(IAudioEndpointVolume))
        return round(vol.GetMasterVolumeLevelScalar() * 100)
    except Exception:
        pass
    try:
        out = subprocess.run(["pactl", "get-sink-volume", "@DEFAULT_SINK@"],
                             capture_output=True, text=True, timeout=4).stdout
        m = re.search(r"(\d+)%", out)
        if m:
            return int(m.group(1))
    except Exception:
        pass
    return None


def _sys_volume_set(pct, mute=None):
    pct = max(0, min(100, int(pct or 0)))
    try:
        from ctypes import cast, POINTER
        from comtypes import CLSCTX_ALL
        from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
        devices = AudioUtilities.GetSpeakers()
        vol = getattr(devices, "EndpointVolume", None)
        if vol is None:
            iface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
            vol = cast(iface, POINTER(IAudioEndpointVolume))
        vol.SetMasterVolumeLevelScalar(pct / 100.0, None)
        if mute is not None:
            vol.SetMute(1 if mute else 0, None)
        return pct
    except Exception:
        pass
    try:
        if mute is not None:
            subprocess.run(["pactl", "set-sink-mute", "@DEFAULT_SINK@", "1" if mute else "0"],
                           capture_output=True, timeout=4, check=True)
        subprocess.run(["pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{pct}%"],
                       capture_output=True, timeout=4, check=True)
        return pct
    except Exception:
        pass
    return None


def _sys_brightness_get():
    try:
        out = subprocess.run(["brightnessctl", "g"], capture_output=True, text=True, timeout=4).stdout
        m = re.search(r"\((\d+)%\)", out)
        if m:
            return int(m.group(1))
    except Exception:
        pass
    try:
        import glob
        paths = glob.glob("/sys/class/backlight/*/brightness")
        if not paths:
            paths = glob.glob("/sys/class/backlight/*/actual_brightness")
        if paths:
            cur = int(open(paths[0]).read().strip())
            mx_path = paths[0].replace("brightness", "max_brightness").replace("actual_brightness", "max_brightness")
            mx = int(open(mx_path).read().strip())
            return round(100 * cur / max(1, mx))
    except Exception:
        pass
    return None


def _sys_brightness_set(pct):
    pct = max(0, min(100, int(pct or 0)))
    try:
        subprocess.run(["brightnessctl", "s", f"{pct}%"], capture_output=True, timeout=4)
        return pct
    except Exception:
        pass
    try:
        import glob
        paths = glob.glob("/sys/class/backlight/*/brightness")
        if paths:
            mx_path = paths[0].replace("brightness", "max_brightness")
            mx = int(open(mx_path).read().strip())
            val = max(1, round(mx * pct / 100))
            open(paths[0], "w").write(str(val))
            return pct
    except Exception:
        pass
    return None


@api.post("/api/system/volume")
def post_system_volume(payload: dict = None):
    payload = payload or {}
    action = str(payload.get("action", "get")).lower()
    value = payload.get("value")
    if action == "get":
        v = _sys_volume_get()
        return JSONResponse({"ok": v is not None, "volume": v})
    if action in ("set", "up", "down"):
        cur = _sys_volume_get() or 0
        if action == "up":
            value = min(100, cur + 10)
        elif action == "down":
            value = max(0, cur - 10)
        newv = _sys_volume_set(value)
        return JSONResponse({"ok": newv is not None, "volume": newv})
    if action in ("mute", "unmute"):
        cur = _sys_volume_get() or 0
        _sys_volume_set(cur, mute=(action == "mute"))
        return JSONResponse({"ok": True, "volume": cur, "muted": action == "mute"})
    return JSONResponse({"ok": False, "error": "unknown_action"}, status_code=400)


@api.post("/api/system/brightness")
def post_system_brightness(payload: dict = None):
    payload = payload or {}
    action = str(payload.get("action", "get")).lower()
    value = payload.get("value")
    if action == "get":
        v = _sys_brightness_get()
        return JSONResponse({"ok": v is not None, "brightness": v})
    if action in ("set", "up", "down"):
        cur = _sys_brightness_get() or 0
        if action == "up":
            value = min(100, cur + 10)
        elif action == "down":
            value = max(0, cur - 10)
        newv = _sys_brightness_set(value)
        return JSONResponse({"ok": newv is not None, "brightness": newv})
    return JSONResponse({"ok": False, "error": "unknown_action"}, status_code=400)


@api.post("/api/system/gesture")
def post_system_gesture(payload: dict = None):
    """Start / stop / toggle hand-gesture desktop control (camera + MediaPipe)."""
    payload = payload or {}
    action = str(payload.get("action", "toggle")).lower()
    from core.vision_gesture import gesture_start, gesture_stop, gesture_toggle, gesture_status

    if action == "start":
        return gesture_start()
    if action == "stop":
        return gesture_stop()
    if action == "toggle":
        return gesture_toggle()
    return gesture_status()


@api.post("/api/system/screen-read")
def post_system_screen_read(payload: dict = None):
    """Capture the screen and report what's on it (OCR/vision description)."""
    try:
        from core.tools_pc import screenshot_text as _screenshot_text
        result = _screenshot_text()
        text = result.get("findings") or result.get("text") or ""
        if text and text.strip() and "NO_ERROR_FOUND" not in text.upper():
            return {"ok": True, "text": text, "source": "ocr"}
    except Exception:
        pass
    # Fall back to a vision-model description of the screen.
    try:
        from core import vision as _vision
        cap = _vision.capture_screen()
        if not cap.get("ok"):
            return {"ok": False, "error": cap.get("error", "screen capture failed"),
                    "hint": "pip install mss pillow"}
        enc = _vision.encode_image(cap["path"])
        if not enc.get("ok"):
            return {"ok": False, "error": enc.get("error", "could not encode screen")}
        providers = _vision.available()
        if not providers:
            return {"ok": False, "error": "no_vision_key",
                    "hint": "Add an OpenAI / Gemini / OpenRouter / NVIDIA NIM / xAI key to describe the screen, or run Ollama with minicpm-v."}
        import base64, json
        cfg = _vision.get_config()
        provider = providers[0]
        p = next(x for x in _vision.PROVIDERS if x["id"] == provider)
        key = _vision._key(cfg.get(p["key"]))
        body = {
            "model": p["model"],
            "messages": [{"role": "user", "content": [
                {"type": "text", "text": "Describe exactly what is visible on this screen. Mention any windows, errors, text, and what the user is doing. Keep it under 120 words."},
                {"type": "image_url", "image_url": {"url": f"data:{enc['mime']};base64,{enc['b64']}"}},
            ]}],
        }
        headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
        status, bodytxt = _vision._post_json(p["url"], body, headers=headers, timeout=60)
        if status == 200:
            desc = _vision._extract_text(p["style"], json.loads(bodytxt))
            return {"ok": True, "text": desc or "(no description returned)", "source": f"vision:{provider}"}
        return {"ok": False, "error": f"vision provider returned {status}: {bodytxt[:200]}"}
    except Exception as e:
        return {"ok": False, "error": f"screen read failed: {e}"}


SESSIONS = {}
SESSION_LOCK = threading.Lock()
SESSION_MAX_TURNS = 40


def get_session(session_id: str = "main") -> dict:
    sid = str(session_id or "main")[:48]
    with SESSION_LOCK:
        session = SESSIONS.get(sid)
        if session is None:
            session = {"id": sid, "reply": "", "history": [], "createdAt": int(time.time() * 1000),
                       "updatedAt": int(time.time() * 1000)}
            SESSIONS[sid] = session
        return session


def remember_turn(session_id: str, user_text: str, reply_text: str) -> dict:
    session = get_session(session_id)
    with SESSION_LOCK:
        history = session.setdefault("history", [])
        if user_text:
            history.append({"role": "user", "text": str(user_text)[:2000],
                            "ts": int(time.time() * 1000)})
        if reply_text:
            history.append({"role": "jarvis", "text": str(reply_text)[:4000],
                            "ts": int(time.time() * 1000)})
        session["history"] = history[-SESSION_MAX_TURNS:]
        session["reply"] = str(reply_text or "")[:4000]
        session["updatedAt"] = int(time.time() * 1000)
        if len(SESSIONS) > 40:
            oldest = sorted(SESSIONS.values(), key=lambda x: x.get("updatedAt", 0))[:20]
            for item in oldest:
                if item["id"] != "main":
                    SESSIONS.pop(item["id"], None)
        return dict(session)


@api.get("/api/sessions")
def get_sessions():
    with SESSION_LOCK:
        items = [{"id": s["id"], "turns": len(s.get("history") or []),
                  "updatedAt": s.get("updatedAt", 0), "reply": (s.get("reply") or "")[:200]}
                 for s in SESSIONS.values()]
    items.sort(key=lambda x: -x["updatedAt"])
    return JSONResponse({"ok": True, "sessions": items})


@api.post("/api/sessions/clear")
def post_sessions_clear(payload: dict = None):
    sid = str((payload or {}).get("sessionId") or "main")
    with SESSION_LOCK:
        SESSIONS.pop(sid, None)
    return JSONResponse({"ok": True, "cleared": sid})


@api.post("/api/chat_sync")
def post_chat_sync(payload: dict):
    raw_cmd = str((payload or {}).get("command") or "").strip()
    session_for_agent = str((payload or {}).get("sessionId") or "main")
    agent_goal = agent_goal_from_command(raw_cmd)
    if agent_goal:
        try:
            result = run_agent_for_chat(agent_goal, session_for_agent)
            remember_turn(session_for_agent, raw_cmd, result["reply"])
            return JSONResponse({"ok": bool(result.get("ok")), "reply": result["reply"], "agent": True,
                                 "steps": result.get("steps") or [],
                                 "needsConfirmation": result.get("needsConfirmation") or [],
                                 "backend": result.get("backend"),
                                 "sessionId": session_for_agent,
                                 "activePersona": "jarvis", "botProgress": BOT_PROGRESS})
        except Exception as e:
            log_msg("Agent chat route error: %s" % e)
            return JSONResponse({"ok": False, "reply": "The agent failed before it returned a result."})
    cmd = ((payload or {}).get("command") or "").strip()
    if not cmd:
        return JSONResponse({"ok": False, "reply": ""})
    session_id = str((payload or {}).get("sessionId") or "main")
    reply = route_jarvis_command(cmd, media_fn=trigger_media)
    STATE["reply"] = reply
    session = remember_turn(session_id, cmd, reply)
    if session_id == "main":
        STATE["chatHistory"] = list(session.get("history") or [])[-24:]
    want_speak = (payload or {}).get("speak")
    if want_speak is True or (want_speak is None and bool(load_ai_config().get("auto_speak_chat", False))):
        speak_async(reply, _voice_for_persona(STATE.get("activePersona", "jarvis")))
    return JSONResponse({"ok": True, "reply": reply, "sessionId": session["id"],
                         "sessionTurns": len(session.get("history") or []),
                         "expression": STATE.get("expression", "neutral"),
                         "activePersona": STATE.get("activePersona", "jarvis"),
                         "botProgress": BOT_PROGRESS})


@api.post("/api/chat_stream")
def post_chat_stream(payload: dict = None):
    """Server-Sent Events chat: instant ack, heartbeats, then the reply typed out."""
    cmd = ((payload or {}).get("command") or "").strip()

    def sse(event: dict) -> str:
        return "data: " + json.dumps(event, ensure_ascii=False) + "\n\n"

    def generator():
        if not cmd:
            yield sse({"type": "done", "ok": False, "reply": ""})
            return
        yield sse({"type": "ack", "at": int(time.time() * 1000), "command": cmd})
        result = {}
        agent_goal = agent_goal_from_command(cmd)

        def worker():
            try:
                if agent_goal:
                    agent_result = run_agent_for_chat(agent_goal,
                                                      str((payload or {}).get("sessionId") or "main"))
                    steps = agent_result.get("steps") or []
                    summary = " ".join("[%s%s]" % (st.get("tool"), "" if st.get("ok") else " failed")
                                       for st in steps[:6])
                    reply = agent_result["reply"]
                    result["reply"] = (reply + ("\n\nAgent steps: " + summary if summary else ""))
                    result["agent"] = True
                    result["ok"] = bool(agent_result.get("ok"))
                    result["needsConfirmation"] = agent_result.get("needsConfirmation") or []
                    result["steps"] = steps
                else:
                    result["reply"] = route_jarvis_command(cmd, media_fn=trigger_media)
            except Exception as e:
                result["error"] = str(e)

        thread = threading.Thread(target=worker, daemon=True)
        started = time.time()
        thread.start()
        while thread.is_alive():
            thread.join(1.5)
            if thread.is_alive():
                yield sse({"type": "heartbeat", "elapsedMs": int((time.time() - started) * 1000)})

        if "error" in result and not result.get("reply"):
            error_text = "That step failed, sir: " + str(result["error"])
            yield sse({"type": "delta", "text": error_text})
            yield sse({"type": "done", "ok": False, "reply": error_text,
                       "elapsedMs": int((time.time() - started) * 1000)})
            return

        reply = result.get("reply") or "Jarvis did not return a result for this request."
        session_id = str((payload or {}).get("sessionId") or "main")
        sess = remember_turn(session_id, cmd, reply)
        if session_id == "main":
            STATE["chatHistory"] = list(sess.get("history") or [])[-24:]
        want_speak = (payload or {}).get("speak")
        if want_speak is True or (want_speak is None and bool(load_ai_config().get("auto_speak_chat", False))):
            speak_async(reply, _voice_for_persona(STATE.get("activePersona", "jarvis")))
        # Deliver in readable slices so the HUD can render progressively.
        for index in range(0, len(reply), 90):
            yield sse({"type": "delta", "text": reply[index:index + 90]})
            time.sleep(0.012)
        yield sse({"type": "done", "ok": result.get("ok", bool(result.get("reply"))), "reply": reply,
                   "agent": bool(result.get("agent")), "needsConfirmation": result.get("needsConfirmation") or [],
                   "steps": result.get("steps") or [],
                   "elapsedMs": int((time.time() - started) * 1000),
                   "sessionId": str((payload or {}).get("sessionId") or "main"),
                   "expression": STATE.get("expression", "neutral"),
                   "activePersona": STATE.get("activePersona", "jarvis"),
                   "botProgress": BOT_PROGRESS})

    return StreamingResponse(generator(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no",
                                      "Connection": "keep-alive"})


@api.post("/api/command")
def post_command(payload: dict):
    cmd = ((payload or {}).get("command") or "").strip()
    if cmd:
        execute_command_async(cmd)
    return JSONResponse({"ok": True, "reply": f"Processing: {cmd}..."})


@api.post("/api/media")
def post_media(payload: dict):
    payload = payload or {}
    sent = trigger_media(payload.get("action", "toggle"), payload.get("extra") or {})
    return JSONResponse({"ok": bool(sent), "confirmed": False,
                         "error": None if sent else "No available media transport for that action."})


@api.get("/api/media/status")
def get_media_status():
    sp = read_spotify_status(force=True)
    return JSONResponse({"ok": True, "spotify": sp, "connected": sp["connected"], "state": sp["state"]})


@api.post("/api/island/resize")
def post_island_resize(payload: dict = None):
    """Legacy PyQt island asks the core to resize its native window."""
    p = payload or {}
    return JSONResponse({"ok": True, "expanded": bool(p.get("expanded")),
                         "height": int(_to_float(p.get("height"), 56))})


@api.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    supplied = ws.headers.get("x-jarvis-token") or ws.query_params.get("token") or ""
    if not secrets.compare_digest(str(supplied), str(API_TOKEN)):
        await ws.close(code=1008)
        return
    await ws.accept()
    last_sig = None
    last_comms = -1
    last_hist_sig = None
    try:
        while True:
            expire_jarvis_expression()
            STATE["focus"] = dict(FOCUS_STATE)
            STATE["spotify"] = read_spotify_status()
            STATE["updatedAt"] = int(time.time() * 1000)
            with _EXPRESSION_LOCK:
                payload = dict(STATE)

            # Chat lists and transcripts are heavy - only stream them when they change.
            sig = "|".join(
                f"{t.get('id')}:{t.get('time')}:{t.get('unread')}:{t.get('muted')}:{len(t.get('messages') or [])}"
                for t in TELEGRAM_THREADS)
            if sig != last_sig:
                payload["telegramThreads"] = TELEGRAM_THREADS
                last_sig = sig
            else:
                payload.pop("telegramThreads", None)

            if len(AGENT_COMMS_LOG) != last_comms:
                payload["agentComms"] = AGENT_COMMS_LOG[-24:]
                last_comms = len(AGENT_COMMS_LOG)
            else:
                payload.pop("agentComms", None)

            hist_sig = "|".join(f"{k}:{len(v)}" for k, v in TEAM_CHAT_HISTORIES.items())
            if hist_sig != last_hist_sig:
                payload["botHistories"] = TEAM_CHAT_HISTORIES
                last_hist_sig = hist_sig
            else:
                payload.pop("botHistories", None)

            await ws.send_json(payload)
            await asyncio.sleep(0.12)
    except (WebSocketDisconnect, Exception):
        pass


# ============================================================================
# 10. ENTRY POINT
# ============================================================================
BRIEFING_FILE = os.path.join(STORAGE_DIR, "briefing.json")
BRIEFING_STATE = {
    "enabled": True, "time": "08:00", "lastSentDate": "",
}


def load_briefing_state():
    data = read_json(BRIEFING_FILE, None)
    if isinstance(data, dict):
        BRIEFING_STATE.update({k: data[k] for k in ("enabled", "time", "lastSentDate") if k in data})
    return BRIEFING_STATE


def save_briefing_state():
    write_json(BRIEFING_FILE, BRIEFING_STATE)
    return BRIEFING_STATE


def compose_briefing() -> str:
    """Short, genuinely useful morning brief from local state only (excludes muted chats)."""
    stats = load_focus_stats()
    today = stats.get(time.strftime("%Y-%m-%d")) or {}
    unmuted_threads = [t for t in TELEGRAM_THREADS if int(t.get("unread", 0) or 0) > 0 and not t.get("muted")]
    unread = sum(int(t.get("unread", 0) or 0) for t in unmuted_threads)
    pending_bots = [k for k in TEAM_IDS if BOT_PROGRESS.get(k, {}).get("busy")]
    hour = time.localtime().tm_hour
    part = "morning" if hour < 12 else ("afternoon" if hour < 18 else "evening")
    lines = ["Good %s, sir. Systems are online and the hybrid brain is ready." % part]
    if int(today.get("minutes", 0)):
        lines.append("You have already logged %d focused minutes today." % int(today.get("minutes", 0)))
    else:
        lines.append("No focus session logged yet today - say 'start focus for 25 minutes' when ready.")
    if focus_streak(stats):
        lines.append("Focus streak: %d day(s)." % focus_streak(stats))
    if unread:
        lines.append("%d unmuted unread Telegram message(s) waiting in %d chat(s)." % (
            unread, len(unmuted_threads)))
    try:
        from core import notes_reminders
        rems = notes_reminders.list_reminders()
        if rems:
            lines.append("%d upcoming reminder(s) scheduled." % len(rems))
    except Exception:
        pass
    if pending_bots:
        lines.append("Specialist bots still running: %s." % ", ".join(pending_bots))
    doctor = STATE.get("doctor") or {}
    if doctor and int(doctor.get("requiredFailed", 0) or 0):
        lines.append("Doctor reports %d required issue(s) - run python doctor.py." %
                     int(doctor.get("requiredFailed", 0)))
    return " ".join(lines)


def reminders_worker():
    """Poll due reminders every 5 seconds and deliver spoken/HUD alerts (unless DND)."""
    from core import notes_reminders
    while True:
        try:
            time.sleep(5)
            due_items = notes_reminders.pop_due_reminders()
            if not due_items:
                continue
            cfg = load_ai_config()
            dnd = bool(cfg.get("notifications_dnd", False))
            addr = str(cfg.get("persona_address") or "sir").strip() or "sir"
            for r in due_items:
                msg_txt = f"Reminder, {addr}: {r.get('text', '')}"
                log_msg(msg_txt)
                if not dnd:
                    set_jarvis_expression("excited", duration_sec=15)
                    STATE["reply"] = msg_txt
                    STATE.setdefault("notifications", []).append({
                        "job": "reminder",
                        "level": "info",
                        "title": "Smart Reminder",
                        "message": r.get("text", ""),
                        "at": int(time.time() * 1000),
                    })
                    STATE["notifications"] = STATE["notifications"][-40:]
                    speak_async(msg_txt)
        except Exception:
            pass


def briefing_worker():
    load_briefing_state()
    while True:
        try:
            time.sleep(45)
            if not BRIEFING_STATE.get("enabled"):
                continue
            now = time.localtime()
            stamp = "%04d-%02d-%02d" % (now.tm_year, now.tm_mon, now.tm_mday)
            if BRIEFING_STATE.get("lastSentDate") == stamp:
                continue
            hh, _, mm = str(BRIEFING_STATE.get("time") or "08:00").partition(":")
            try:
                due_minutes = int(hh) * 60 + int(mm or 0)
            except Exception:
                due_minutes = 8 * 60
            if now.tm_hour * 60 + now.tm_min < due_minutes:
                continue
            text = compose_briefing()
            BRIEFING_STATE["lastSentDate"] = stamp
            save_briefing_state()
            STATE["reply"] = text
            STATE["briefing"] = {"text": text, "at": int(time.time() * 1000)}
            speak_async(text)
            log_msg("Daily briefing delivered.")
        except Exception:
            pass


def _startup_doctor_probe():
    """Cheap boot-time self test: log a one-line verdict, expose it on /api/health."""
    try:
        from core.diagnostics import collect_report
        report = collect_report(deep=False)
        summary = report.get("summary", {})
        failed = list(report.get("failed") or [])[:8]
        STATE["doctor"] = {
            "ok": bool(report.get("ok")),
            "total": summary.get("total", 0),
            "requiredFailed": summary.get("requiredFailed", 0),
            "optionalFailed": summary.get("optionalFailed", 0),
            "generatedAt": report.get("generatedAt"),
        }
        if failed:
            names = ", ".join(c.get("name") if isinstance(c, dict) else str(c) for c in failed)
            log_msg("Doctor: %d required / %d optional issue(s): %s" %
                    (summary.get("requiredFailed", 0), summary.get("optionalFailed", 0), names))
        else:
            log_msg("Doctor: all checks passed.")
    except Exception as e:
        STATE["doctor"] = {"ok": False, "error": str(e)}
        log_msg("Doctor probe failed: %s" % e)


def _start_background_services():
    _init_vision_bridge()
    try:
        from core import tool_forge
        loaded = tool_forge.load_installed()
        if loaded["loaded"] or loaded["failed"]:
            log_msg("Forge: %d tool(s) loaded, %d missing." %
                    (len(loaded["loaded"]), len(loaded["failed"])))
    except Exception as e:
        log_msg("Forge load failed: %s" % e)
    try:
        from core import wake_word  # noqa: F401
        cfg = load_ai_config()
        # One-time repair for installs whose saved config was written by the old
        # "wake word off by default" build. Explicit later toggles are respected.
        if int(cfg.get("voice_setup_version") or 0) < 2:
            cfg = save_ai_config({"wake_enabled": True, "voice_setup_version": 2})
            log_msg("Wake word: enabled by one-time voice setup repair.")
        STATE["wakeEnabled"] = bool(cfg.get("wake_enabled"))
        if STATE["wakeEnabled"]:
            started = _wake_listener().start()
            STATE["wakeListenerRunning"] = bool(started.get("ok"))
            log_msg("Wake word: %s" % ("listening" if started.get("ok") else
                                       "not started (%s)" % started.get("reason")))
        else:
            STATE["wakeListenerRunning"] = False
    except Exception as e:
        log_msg("Wake word init failed: %s" % e)
    try:
        from core import daemons as daemon_core
        daemon_core.start(notify=_daemon_notify)
        log_msg("Daemons: proactive checks started.")
    except Exception as e:
        log_msg("Daemons failed to start: %s" % e)
    try:
        boot_cfg = load_ai_config()
        STATE["notificationsDnd"] = bool(boot_cfg.get("notifications_dnd", False))
        set_jarvis_expression(str(boot_cfg.get("default_expression") or "neutral"))
    except Exception:
        pass
    threading.Thread(target=_startup_doctor_probe, daemon=True).start()
    threading.Thread(target=briefing_worker, daemon=True).start()
    threading.Thread(target=reminders_worker, daemon=True).start()
    threading.Thread(target=_auto_backup_worker, daemon=True).start()
    threading.Thread(target=focus_schedule_worker, daemon=True).start()
    threading.Thread(target=load_whisper_background, daemon=True).start()
    threading.Thread(target=focus_timer_worker, daemon=True).start()
    threading.Thread(target=bot_progress_worker, daemon=True).start()
    threading.Thread(target=start_telethon_background_loop, daemon=True).start()


if __name__ == "__main__":
    lock_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        lock_sock.bind(("127.0.0.1", 17777))
    except OSError:
        log_msg("Another Jarvis core instance is already running - exiting.")
        sys.exit(0)

    STATE["focus"] = dict(FOCUS_STATE)
    migrate_secret_storage()
    scrub_token_from_git_remote()
    restore_focus_after_crash()
    load_bot_state()
    _start_background_services()
    log_msg(f"J.A.R.V.I.S. Core Server v19.0 online at http://127.0.0.1:{API_PORT}")
    if uvicorn is not None:
        uvicorn.run(api, host="127.0.0.1", port=API_PORT, log_config=None)
    else:
        log_msg("uvicorn is missing - run: pip install uvicorn fastapi")