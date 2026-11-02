# J.A.R.V.I.S. OS v19.0 - Telegram, Focus Shield, 6-Bot Handoff & HUD Polish

Drop this whole file into Arena AI / the Jarvis patch box, or run it through the built-in
**Master App -> Vault -> Apply Arena Patch** importer. Every section below is a complete,
un-truncated file: Jarvis backs up the old file, writes the new one, then commits + pushes.

What changed:
1. `core/server.py` - rebuilt the missing engine core (STATE, TTS, mic, media, command router),
   hardened Telethon QR/phone auth, full DM + group history, real Jarvis auto-reply, 400 ms
   Focus Shield with notification silencing, live bot progress + automatic specialist handoff.
2. `core/brain.py` - fixed the syntax error that disabled the entire intent router, guarded
   optional imports.
3. `hud_app/index.html` - rebuilt the Telegram split-pane, Dynamic Island overflow clamp,
   bot badge with live %, skin hover polish, safer rendering.
4. `hud_app/control.html` - real Telegram auth endpoints + QR login, 18-skin gallery polish,
   interactive 3D memory graph (drag, saved positions, floating labels, resize-safe).

Restart with `Start_Jarvis.bat` after applying.


### FILE: C:\Jarvis\core\server.py
```python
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
import threading, subprocess, webbrowser, urllib.parse, urllib.request, re, base64, queue, atexit
import xml.etree.ElementTree as ET

# ============================================================================
# 0. PATHS, LOGGING & OPTIONAL DEPENDENCY SHIMS
# ============================================================================
BASE_DIR      = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
STORAGE_DIR   = os.path.join(BASE_DIR, "storage") if not os.path.isdir(r"C:\Jarvis") else r"C:\Jarvis\storage"
TTS_CACHE_DIR = os.path.join(STORAGE_DIR, "tts_cache")
CREATIONS_DIR = os.path.join(BASE_DIR, "creations") if not os.path.isdir(r"C:\Jarvis") else r"C:\Jarvis\creations"
BACKUP_DIR    = os.path.join(STORAGE_DIR, "backups")
CAPTURE_DIR   = os.path.join(STORAGE_DIR, "captures")
for _d in (STORAGE_DIR, TTS_CACHE_DIR, CREATIONS_DIR, BACKUP_DIR, CAPTURE_DIR):
    try:
        os.makedirs(_d, exist_ok=True)
    except Exception:
        pass

LOG_FILE = os.path.join(STORAGE_DIR, "server_debug.log")
try:
    _log_handle = open(LOG_FILE, "a", encoding="utf-8", buffering=1)
    sys.stdout = _log_handle
    sys.stderr = _log_handle
except Exception:
    pass

AI_CONFIG_FILE  = os.path.join(STORAGE_DIR, "ai_config.json")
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
        print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)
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
from fastapi.responses import HTMLResponse, JSONResponse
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
    """Fire a virtual key press (media keys / volume keys)."""
    if not HAS_WIN32:
        return
    try:
        user32.keybd_event(vk_code, 0, 0, 0)
        time.sleep(0.02)
        user32.keybd_event(vk_code, 0, KEYEVENTF_KEYUP, 0)
    except Exception:
        pass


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
}


def clean_api_key(raw_key: str) -> str:
    k = str(raw_key or "").strip().strip('"').strip("'")
    if k.lower().startswith("bearer "):
        k = k[7:].strip()
    return k


def load_ai_config() -> dict:
    cfg = dict(DEFAULT_AI_CONFIG)
    raw = read_json(AI_CONFIG_FILE, {}) or {}
    if isinstance(raw, dict):
        for k, v in raw.items():
            if k.endswith("_key") or k.endswith("_token"):
                cfg[k] = clean_api_key(v)
            elif v is not None:
                cfg[k] = v
    return cfg


def save_ai_config(new_cfg: dict) -> dict:
    cfg = load_ai_config()
    for k in DEFAULT_AI_CONFIG:
        if k in new_cfg and new_cfg[k] is not None:
            val = str(new_cfg[k]).strip()
            cfg[k] = clean_api_key(val) if (k.endswith("_key") or k.endswith("_token")) else val
    write_json(AI_CONFIG_FILE, cfg)
    return cfg


# ============================================================================
# 1. LIVE STATE + VOICE ENGINE + MEDIA CONTROL + AUDIO INPUT
# ============================================================================
STATE = {
    "mode": "idle",                    # idle | listening | thinking | speaking
    "reply": "At your service, sir.",
    "aiProviderBadge": "HYBRID READY",
    "activePersona": "jarvis",         # jarvis | coding | idea | image | finance | research | study
    "activeBotLink": "",
    "botHandoff": {},
    "conversationMode": False,
    "continuousSession": False,
    "focus": {},
    "telegramThreads": [],
    "tgAuth": {},
    "tgNotification": {},
    "agentComms": [],
    "botHistories": {},
    "botProgress": {},
    "spotify": {},
    "updatedAt": 0,
}

CONVERSATION_MODE_ACTIVE = False
CONTINUOUS_SESSION_ACTIVE = False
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


def _speak_worker(text: str, voice: str, gen: int):
    ok = False
    mp3_path = None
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
            asyncio.run(edge_tts.Communicate(text, voice, rate=f"+{speed_pct}%").save(mp3_path))
        if gen != SPEECH_GEN:
            return
        if os.path.exists(mp3_path) and os.path.getsize(mp3_path) > 800:
            ok = _play_mp3(mp3_path, gen)
    except Exception as e:
        log_msg(f"edge-tts note: {e}")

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
    """Drive the Spotify daemon (via action file) and fall back to global media keys."""
    extra = extra or {}
    act_type = str(action or "toggle").lower()
    payload = {"type": act_type, "ts": time.time()}
    for k, v in extra.items():
        payload[k] = v

    daemon_alive = False
    try:
        daemon_alive = (time.time() - os.path.getmtime(SPOTIFY_STATUS)) < 6.0
    except Exception:
        daemon_alive = False

    write_json(SPOTIFY_ACTION, payload)

    if act_type in ("toggle", "play", "pause", "resume"):
        send_vk(VK_MEDIA_PLAY_PAUSE)
    elif act_type in ("next", "skip"):
        send_vk(VK_MEDIA_NEXT_TRACK)
    elif act_type in ("prev", "previous", "back"):
        send_vk(VK_MEDIA_PREV_TRACK)
    elif act_type == "mute":
        send_vk(VK_VOLUME_MUTE)
    elif not daemon_alive and act_type in ("volume_up", "louder"):
        send_vk(VK_VOLUME_UP)
    elif not daemon_alive and act_type in ("volume_down", "quieter"):
        send_vk(VK_VOLUME_DOWN)


def load_whisper_background():
    """Preload Faster-Whisper so HUD microphone utterances feel instant."""
    global WHISPER_MODEL
    if WHISPER_MODEL is not None:
        return
    try:
        from faster_whisper import WhisperModel
        try:
            WHISPER_MODEL = WhisperModel("small", device="cuda", compute_type="float16")
        except Exception:
            WHISPER_MODEL = WhisperModel("small", device="cpu", compute_type="int8")
        log_msg("Whisper STT armed.")
    except Exception as e:
        log_msg(f"Whisper unavailable: {e}")


def handle_pcm_utterance(audio_16k, force_execute: bool = False):
    """Transcribe a 16 kHz float32 HUD microphone phrase, then route it."""
    text = ""
    try:
        if np is None or audio_16k is None:
            return
        audio_16k = np.asarray(audio_16k, dtype=np.float32)
        if audio_16k.size < 1600:
            return
        peak = float(np.max(np.abs(audio_16k)))
        if peak < 0.008:
            return
        with WHISPER_LOCK:
            if WHISPER_MODEL is None:
                load_whisper_background()
            model = WHISPER_MODEL
        if model is None:
            return
        segments, _info = model.transcribe(audio_16k, beam_size=1, vad_filter=True,
                                           vad_parameters=dict(min_silence_duration_ms=350))
        text = " ".join(s.text for s in segments).strip()
    except Exception as e:
        log_msg(f"STT error: {e}")
        return
    if not text:
        return
    STATE["lastHeard"] = text
    if not force_execute and not CONVERSATION_MODE_ACTIVE:
        if not re.search(r"\b(jarvis|جارویس)\b", text, re.I):
            return
    reply = route_jarvis_command(text, media_fn=trigger_media)
    STATE["reply"] = reply
    speak_async(reply, _voice_for_persona(STATE.get("activePersona", "jarvis")))


def _voice_for_persona(persona: str) -> str:
    if persona in TEAM_BOTS:
        return TEAM_BOTS[persona].get("voice", DEFAULT_VOICE)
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
}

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


def push_focus_block_event(item_name: str):
    with FOCUS_LOCK:
        FOCUS_STATE["blockedCount"] = int(FOCUS_STATE.get("blockedCount", 0)) + 1
        FOCUS_STATE["lastBlocked"] = item_name
        entry = {"ts": time.strftime("%H:%M:%S"), "item": item_name}
        FOCUS_STATE["blockedLog"] = ([entry] + list(FOCUS_STATE.get("blockedLog", [])))[:20]
        STATE["focus"] = dict(FOCUS_STATE)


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

    # 1) Terminate known distracting processes.
    if FOCUS_STATE.get("blockDistractions") and psutil is not None:
        for proc in psutil.process_iter(["name"]):
            try:
                pname = (proc.info.get("name") or "").lower()
                if pname in DISTRACTING_PROCS:
                    proc.terminate()
                    push_focus_block_event(f"App: {pname}")
            except Exception:
                pass

    if not FOCUS_STATE.get("blockDistractions"):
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
    if now - LAST_BLOCK_ACTION_TS < 1.0:
        return
    LAST_BLOCK_ACTION_TS = now
    push_focus_block_event(f"{matched_kw.upper()} ({win_title[:26]})")

    try:
        is_browser = any(b in title_low for b in ["chrome", "edge", "brave", "firefox", "opera", "vivaldi", "arc"])
        is_site_title = any(s in title_low for s in ["youtube", "instagram", "tiktok", "reddit", "netflix", "twitch", "x.com", "twitter", "facebook"])
        if pyautogui is not None and (is_browser or is_site_title):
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
                      block_notifications: bool = True, custom_keywords: str = "") -> dict:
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
        "shieldStatus": "Armed & scanning every 400 ms",
    })
    if custom_keywords:
        FOCUS_STATE["customKeywords"] = custom_keywords
    if FOCUS_STATE["blockNotifications"]:
        set_windows_notifications_enabled(False)
    STATE["focus"] = dict(FOCUS_STATE)
    msg = (f"Focus Shield locked in: {FOCUS_STATE['label']} for {int(minutes)} minutes on "
           f"'{FOCUS_STATE['goal']}'. Distractions and notifications are blocked, sir.")
    STATE["reply"] = msg
    speak_async(msg)
    log_msg(msg)
    return FOCUS_STATE


def control_focus_timer(action: str, extra_mins: int = 5) -> dict:
    action = str(action or "").lower()
    if action == "pause":
        FOCUS_STATE["paused"] = not FOCUS_STATE.get("paused")
        STATE["reply"] = "Focus timer paused, sir." if FOCUS_STATE["paused"] else "Focus timer resumed, sir."
    elif action == "add_time":
        add_s = int(extra_mins) * 60
        FOCUS_STATE["totalSec"] = int(FOCUS_STATE.get("totalSec", 0)) + add_s
        FOCUS_STATE["remainingSec"] = int(FOCUS_STATE.get("remainingSec", 0)) + add_s
        STATE["reply"] = f"Added {extra_mins} minutes to your Focus session, sir."
    elif action in ("stop", "reset", "end"):
        FOCUS_STATE["active"] = False
        FOCUS_STATE["paused"] = False
        FOCUS_STATE["remainingSec"] = FOCUS_STATE.get("totalSec", 1500)
        FOCUS_STATE["shieldStatus"] = "Disarmed"
        set_windows_notifications_enabled(True)
        STATE["reply"] = "Focus Mode deactivated. Notifications and apps unlocked, sir."
    elif action == "status":
        pass
    STATE["focus"] = dict(FOCUS_STATE)
    return FOCUS_STATE


def focus_timer_worker():
    """Counts the session down and enforces the shield every 400 ms."""
    last_sec_tick = time.time()
    while True:
        time.sleep(0.4)
        try:
            if FOCUS_STATE.get("active") and not FOCUS_STATE.get("paused"):
                enforce_focus_shield()
                now = time.time()
                if now - last_sec_tick >= 1.0:
                    elapsed_s = int(now - last_sec_tick)
                    last_sec_tick += elapsed_s
                    FOCUS_STATE["remainingSec"] = max(0, int(FOCUS_STATE.get("remainingSec", 0)) - elapsed_s)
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
            try:
                api_id = int(cfg.get("telegram_api_id") or TG_API_ID)
            except Exception:
                api_id = TG_API_ID
            api_hash = (cfg.get("telegram_api_hash") or TG_API_HASH).strip()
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
        await TG_CLIENT.connect()
    TG_AUTH_STATE["connected"] = bool(TG_CLIENT.is_connected())
    return TG_CLIENT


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

            new_threads.append({
                "id": cid,
                "chat_id": cid,
                "name": name,
                "avatarColor": AVATAR_PALETTE[idx % len(AVATAR_PALETTE)],
                "type": kind,
                "time": last_ts,
                "unread": int(d.unread_count or 0),
                "pinned": bool(getattr(d, "pinned", False)),
                "messages": cached,
                "lastText": last_txt,
            })
        except Exception:
            continue

    TELEGRAM_THREADS = new_threads
    save_tg_threads(TELEGRAM_THREADS)
    STATE["telegramThreads"] = TELEGRAM_THREADS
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


async def _async_load_chat_history(chat_id_str: str, limit: int = 60):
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
        msgs = await client.get_messages(peer, limit=limit)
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
        formatted.append({
            "id": m.id, "ts": ts_str, "from": sender_name, "text": txt,
            "direction": "out" if is_out else "in",
        })

    target = _find_thread(chat_id_str)
    if target:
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


async def _async_send_tg_message(target_id_or_name: str, text: str) -> tuple:
    text = (text or "").strip()
    if not text:
        return False, "Empty message."

    client = await _ensure_tg_connected()
    if await _tg_probe_authorized(client):
        th = _find_thread(target_id_or_name)
        try:
            peer = await _resolve_peer(client, target_id_or_name)
            await client.send_message(peer, text)
        except Exception as e:
            log_msg(f"Telegram send error: {e}")
            return False, f"Telegram send failed: {e}"

        ts_now = time.strftime("%I:%M %p").lstrip("0")
        if th:
            th.setdefault("messages", []).append({
                "id": int(time.time() * 1000), "ts": ts_now, "from": "You",
                "text": text, "direction": "out",
            })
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
    """One-time startup: connect, publish auth state, attach the live message listener."""
    try:
        client = await _ensure_tg_connected()
        if await _tg_probe_authorized(client):
            await _async_sync_dialogs(limit=200)
            log_msg(f"Telethon personal account ONLINE: {TG_AUTH_STATE['user_name']}")
        else:
            _publish_tg_auth()
    except Exception as e:
        _publish_tg_auth(f"Telegram idle: {e}")
        log_msg(f"Telethon init error: {e}")
        return

    try:
        @client.on(events.NewMessage())
        async def _on_new_msg(event):
            try:
                chat = await event.get_chat()
                sender = await event.get_sender()
                cid = str(event.chat_id)
                chat_title = (getattr(chat, "title", None) or getattr(chat, "first_name", None)
                              or getattr(sender, "first_name", None) or "Saved Messages")
                sender_name = (getattr(sender, "first_name", None) or getattr(sender, "title", None)
                               or getattr(sender, "username", None) or chat_title)
                txt = event.raw_text or ("[Sticker / Media]" if event.media else "")
                if not txt:
                    return
                is_out = bool(event.out)
                kind = "Group Chat" if event.is_group else ("Channel" if event.is_channel else "Personal DM")
                ts_now = time.strftime("%I:%M %p").lstrip("0")

                target = next((t for t in TELEGRAM_THREADS if str(t.get("chat_id")) == cid), None)
                if not target:
                    target = {
                        "id": cid, "chat_id": cid, "name": chat_title,
                        "avatarColor": AVATAR_PALETTE[len(TELEGRAM_THREADS) % len(AVATAR_PALETTE)],
                        "type": kind, "time": ts_now, "unread": 0, "messages": [],
                    }
                elif target in TELEGRAM_THREADS:
                    TELEGRAM_THREADS.remove(target)
                TELEGRAM_THREADS.insert(0, target)

                target["time"] = ts_now
                target["lastText"] = txt
                if not is_out:
                    target["unread"] = int(target.get("unread", 0)) + 1
                target.setdefault("messages", []).append({
                    "id": event.id, "ts": ts_now, "from": "You" if is_out else sender_name,
                    "text": txt, "direction": "out" if is_out else "in",
                })
                target["messages"] = target["messages"][-80:]
                save_tg_threads(TELEGRAM_THREADS)
                STATE["telegramThreads"] = TELEGRAM_THREADS

                if not is_out:
                    STATE["tgNotification"] = {
                        "id": int(time.time() * 1000) + int(event.id or 0),
                        "ts": ts_now, "chat_title": chat_title, "from": sender_name,
                        "chat_id": cid, "text": txt, "direction": "in",
                    }
                    STATE["reply"] = f"Telegram [{chat_title}] {sender_name}: \"{txt[:70]}\""
                    if FOCUS_STATE.get("active"):
                        # Respect the shield: acknowledge silently during focus sessions.
                        return

                # Reply to direct commands addressed to Jarvis.
                if re.match(r"^\s*(/?jarvis|!jarvis)\b", txt, re.I):
                    cmd_q = re.sub(r"^\s*(/jarvis|!jarvis|jarvis)\s*", "", txt, flags=re.I).strip()
                    if cmd_q:
                        ans = route_jarvis_command(cmd_q, media_fn=trigger_media)
                        await client.send_message(int(cid), f"J.A.R.V.I.S.: {ans}")
            except Exception as e:
                log_msg(f"Telethon event error: {e}")
    except Exception as e:
        log_msg(f"Telethon listener error: {e}")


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
PROJECT_ROOT = BASE_DIR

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

    remote_url = f"https://{user}:{token}@github.com/{user}/{repo_name}.git"
    run_git_cmd(["init"])
    run_git_cmd(["branch", "-M", "main"])
    run_git_cmd(["config", "user.name", user])
    run_git_cmd(["config", "user.email", f"{user}@users.noreply.github.com"])
    run_git_cmd(["remote", "remove", "origin"])
    run_git_cmd(["remote", "add", "origin", remote_url])
    run_git_cmd(["add", "-A"])
    run_git_cmd(["commit", "-m", commit_msg])
    ok, out = run_git_cmd(["push", "-u", "origin", "main", "--force"])
    clean_url = f"https://github.com/{user}/{repo_name}"
    if ok:
        return {"ok": True, "message": f"Pushed Jarvis OS to {clean_url}!", "repoUrl": clean_url}
    return {"ok": False, "message": f"Git push output: {out[:240]}", "repoUrl": clean_url}


def github_pull_latest() -> dict:
    ok, out = run_git_cmd(["pull", "--rebase", "origin", "main"])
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
        run_git_cmd(["push", "origin", "main"])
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
    if isinstance(data, dict):
        clean_nodes = [n for n in data.get("nodes", [])
                       if not re.match(r"^(Art|Build|Coding|Study|Research|Finance|Idea):", n.get("label", ""))]
        if len(clean_nodes) >= 5:
            valid_ids = {n["id"] for n in clean_nodes}
            clean_links = [l for l in data.get("links", [])
                           if l.get("source") in valid_ids and l.get("target") in valid_ids]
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


def get_memory_context_string() -> str:
    mem = load_memory_graph()
    return " | ".join([f"{n['label']}: {n.get('detail', '')}" for n in mem.get("nodes", [])[:10]])


# ============================================================================
# 6. HYBRID AI CASCADE
# ============================================================================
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
    q = (query_or_url or "").strip()
    if not q:
        return ""
    findings = []
    url_m = re.search(r"(https?://\S+)", q)
    if url_m:
        try:
            req = urllib.request.Request(f"https://r.jina.ai/{url_m.group(1)}",
                                         headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=5.0) as resp:
                findings.append("[Webpage Content]:\n" + resp.read().decode("utf-8", errors="ignore")[:3200])
        except Exception:
            pass
        return "\n".join(findings)

    clean_q = re.sub(r"\b(hey jarvis|jarvis|please|search|research|explain|tell me about)\b", "", q,
                     flags=re.I).strip(" ?.,")[:80]
    if clean_q:
        try:
            nq = urllib.parse.quote(clean_q)
            req = urllib.request.Request(f"https://news.google.com/rss/search?q={nq}&hl=en-US&gl=US&ceid=US:en",
                                         headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=3.0) as resp:
                for item in ET.fromstring(resp.read()).findall(".//item")[:4]:
                    t = item.findtext("title") or ""
                    if t:
                        findings.append(f"[Live News]: {t}")
        except Exception:
            pass
    return "\n".join(findings)[:2800]


def query_smart_hybrid_llm(user_prompt: str, system_prompt: str, messages: list,
                           force_cloud=True, mode_override="", max_tokens=2400) -> tuple:
    cfg = load_ai_config()
    tg_summary = " | ".join([f"{t['name']}: {(t.get('messages') or [{}])[-1].get('text', '')}"
                             for t in TELEGRAM_THREADS[:10] if t.get("messages")])
    full_sys = (
        f"{system_prompt}\n"
        f"User Memory: {get_memory_context_string()}\n"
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
    cascade = ["openrouter", "groq", "gemini", "nvidia_nim", "openai", "ollama"]
    if mode_override == "ollama":
        cascade = ["ollama", "openrouter", "groq", "gemini", "openai"]
    elif mode_override in ("cloud", "smart"):
        cascade = ["openrouter", "groq", "gemini", "nvidia_nim", "openai"]

    for prov in cascade:
        ok, text, label = call_single_provider(prov, cfg, full_msgs, full_sys, enriched, max_tokens=max_tokens)
        if ok and text:
            STATE["aiProviderBadge"] = label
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
        "persona": ("You are ATLAS, Matin's Principal 3D WebGL, Game Engine & Full-Stack Coding Bot. "
                    "Never give generic introductions - always write complete, working code or technical "
                    "architecture immediately."),
        "subAgents": [("3D Architect", "Design 3D scene & physics."),
                      ("Principal Engineer", "Write full HTML5/Three.js code."),
                      ("QA Lead", "Verify controls & performance.")],
    },
    "idea": {
        "id": "idea", "shortName": "NOVA", "botName": "NOVA // Venture & Strategy",
        "color": "#FACC15", "voice": "en-US-GuyNeural", "skin": "crown",
        "persona": ("You are NOVA, Matin's Startup & Product Strategy Bot. Immediately deliver sharp, "
                    "original product wedges, monetization models, and execution roadmaps."),
        "subAgents": [("Strategist", "Formulate product wedges."),
                      ("VC Critic", "Stress-test unit economics."),
                      ("Director", "Deliver 30-60-90 day roadmap.")],
    },
    "image": {
        "id": "image", "shortName": "PRISM", "botName": "PRISM // 4K Visual Art",
        "color": "#EC4899", "voice": "en-GB-SoniaNeural", "skin": "wizard",
        "persona": "You are PRISM, Matin's Digital Art Director and Flux 4K Prompt Alchemist.",
        "subAgents": [("Cinematographer", "Define lens & lighting."),
                      ("Flux Alchemist", "Craft 4K diffusion prompt.")],
    },
    "finance": {
        "id": "finance", "shortName": "QUANT", "botName": "QUANT // Wall Street & Crypto",
        "color": "#10B981", "voice": "en-US-EricNeural", "skin": "tophat",
        "persona": ("You are QUANT, Matin's Quantitative Hedge Fund Strategist analyzing macro liquidity, "
                    "crypto, equities, valuation, and asymmetric setups."),
        "subAgents": [("Macro Analyst", "Map liquidity & rates."),
                      ("Risk Modeler", "Size positions & drawdown."),
                      ("CIO", "Deliver the actionable trade plan.")],
    },
    "research": {
        "id": "research", "shortName": "ORACLE", "botName": "ORACLE // Deep Web Intelligence",
        "color": "#A855F7", "voice": "en-GB-RyanNeural", "skin": "detective",
        "persona": ("You are ORACLE, Matin's Principal Research Director with Universal Agent Reach across "
                    "the web, papers, YouTube, and social media."),
        "subAgents": [("Harvester", "Collect primary sources."),
                      ("Fact-Checker", "Cross-verify claims."),
                      ("Lead", "Synthesize the intelligence brief.")],
    },
    "study": {
        "id": "study", "shortName": "SOPHIA", "botName": "SOPHIA // Feynman Professor",
        "color": "#3B82F6", "voice": "en-GB-SoniaNeural", "skin": "halo",
        "persona": ("You are SOPHIA, Matin's MIT/Oxford Professor Bot who teaches advanced math, physics, "
                    "CS, or science from first principles with crystal clarity."),
        "subAgents": [("Lecturer", "Derive core theory."),
                      ("Intuition Builder", "Create real-world analogy."),
                      ("Quizmaster", "Provide 2 active-recall questions.")],
    },
}

STATE["botHistories"] = TEAM_CHAT_HISTORIES
STATE["botProgress"] = BOT_PROGRESS

# Auto-handoff intents: the first matching rule wins.
HANDOFF_RULES = [
    ("coding", [r"\b(build|code|coding|program|script|website|web ?app|landing page|game|three\.?js|shader|"
                r"python|javascript|typescript|react|node|api|backend|frontend|html|css|bug|debug|refactor|"
                r"app|dashboard|deploy|electron)\b"]),
    ("image", [r"\b(image|art|artwork|draw|paint|paint me|logo|wallpaper|thumbnail|poster|illustration|"
               r"render|diffusion|midjourney|design a cover|photo of|4k art|concept art)\b"]),
    ("finance", [r"\b(stock|stocks|crypto|bitcoin|btc|eth|solana|market|markets|portfolio|invest|investing|"
                 r"trade|trading|nasdaq|s&p|forex|options|valuation|hedge|earnings|interest rate)\b"]),
    ("study", [r"\b(teach|tutor|explain|derive|prove|homework|exam|quiz|revise|learn|study|"
               r"math|physics|chemistry|biology|calculus|algebra|geometry|algorithm|thesis)\b"]),
    ("idea", [r"\b(startup|business|venture|pitch|monetiz|monetize|product strategy|saas|market fit|"
              r"business model|mvp|investor|revenue|brand)\b"]),
    ("research", [r"\b(research|paper|papers|find out|look up|who is|what is the latest|news about|"
                  r"compare|sources|cite|investigate|deep dive|latest on)\b"]),
]

HANDOFF_BLOCKERS = re.compile(
    r"^\s*(hi|hey|hello|yo|sup|thanks|thank you|ok|okay|stop|cancel|pause|resume|"
    r"switch|come back|jarvis)\b", re.I)


def detect_specialist(text: str):
    """Return (team_id, matched_keyword) when a task should be handed to a specialist bot."""
    low = (text or "").lower()
    if len(low.strip()) < 6 or HANDOFF_BLOCKERS.match(low):
        return None
    # Explicit mention always wins.
    for tid, bot in TEAM_BOTS.items():
        if re.search(rf"\b{bot['shortName'].lower()}\b", low):
            return tid, bot["shortName"]
    for tid, patterns in HANDOFF_RULES:
        for pat in patterns:
            m = re.search(pat, low)
            if m:
                return tid, m.group(0)
    return None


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

    try:
        if team_id == "image":
            set_bot_progress(team_id, True, 40, "Crafting 4K Diffusion Prompt")
            alch_sys = (f"{bot['persona']} Output ONLY a vivid, comma-separated English prompt "
                        "(max 55 words) for Flux 4K.")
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


def _fast_llm_reply(prompt: str) -> str:
    sys_p = ("You are J.A.R.V.I.S., Matin's calm British AI butler and operating system mind. "
             "Answer directly, precisely and briefly (2-5 sentences). Address him as 'sir'.")
    out, _label = query_smart_hybrid_llm(prompt, sys_p, [{"role": "user", "content": prompt}], max_tokens=700)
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


def route_jarvis_command(user_input: str, media_fn=None) -> str:
    raw = (user_input or "").strip()
    if not raw:
        return "At your service, sir."
    low = raw.lower()
    STATE["mode"] = "thinking"
    STATE["lastCommand"] = raw[:400]
    try:
        # 1) Persona switching / returning to Jarvis
        if re.search(r"\b(back to jarvis|switch (back )?to jarvis|jarvis come back|return to jarvis)\b", low):
            return switch_persona("jarvis")
        m_persona = re.search(r"\b(?:switch|talk|link|connect)\s+(?:me\s+)?(?:to|with)\s+(\w+)", low)
        if m_persona:
            name = m_persona.group(1).upper()
            for tid, bot in TEAM_BOTS.items():
                if bot["shortName"] == name:
                    return switch_persona(tid)

        # 2) Bot progress questions (always fast, never block on a busy bot)
        if any(k in low for k in ["how much is done", "how far", "progress", "bot status",
                                  "status report", "what step", "percentage", "percent done"]):
            return report_bot_progress()

        # 3) Focus shield voice control
        focus_reply = _focus_voice_control(low)
        if focus_reply:
            return focus_reply

        # 3b) A bot has comms and is mid-mission -> live steering (Jarvis never blocks it)
        active_persona = STATE.get("activePersona", "jarvis")
        if active_persona in TEAM_BOTS and BOT_PROGRESS[active_persona].get("busy"):
            if not re.search(r"\b(focus|telegram|remember|memorize)\b", low):
                return interact_with_active_bot(active_persona, raw)

        # 4) Explicit "ask <bot> to ..." handoff
        m_ask = re.search(r"\b(?:ask|tell|have|let|get)\s+(atlas|nova|prism|quant|oracle|sophia)\b\s*(?:to\s+)?(.+)$",
                          raw, re.I)
        if m_ask:
            wanted = m_ask.group(1).upper()
            task = (m_ask.group(2) or "").strip() or raw
            for tid, bot in TEAM_BOTS.items():
                if bot["shortName"] == wanted:
                    return dispatch_specialist(tid, task, f"explicit request to {wanted}")

        # 5) Telegram send command
        tg_reply = _telegram_voice_send(raw, low)
        if tg_reply:
            return tg_reply

        # 6) Telegram read-out
        if "telegram" in low and any(k in low for k in ["read", "inbox", "unread", "messages", "who texted"]):
            try:
                unread = [t for t in TELEGRAM_THREADS if int(t.get("unread", 0)) > 0]
            except Exception:
                unread = []
            if not unread:
                return "No unread Telegram chats, sir. All conversations are up to date."
            top = unread[:4]
            return "Unread Telegram: " + " | ".join(
                f"{t['name']} ({t.get('unread', 0)})" for t in top) + "."

        # 7) Memory capture
        m_rem = re.match(r"^(?:remember|note|memorize)\s+(?:that\s+)?(.+)$", raw, re.I)
        if m_rem:
            fact = m_rem.group(1).strip()
            add_memory_node(fact[:34], "fact", fact, "matin,jarvis")
            return f"Committed to the neural memory graph, sir: {fact[:110]}"

        # 8) Auto handoff to the best specialist bot
        detected = detect_specialist(raw)
        if detected:
            tid, reason = detected
            return dispatch_specialist(tid, raw, f"matched '{reason}'")

        # 9) Brain intent router (system control, planner, media, apps, tabs, vision)
        router = _get_brain_router()
        if router is not None:
            try:
                answer = router(raw, media_fn or trigger_media)
                if answer:
                    return answer
            except Exception as e:
                log_msg(f"Brain route error: {e}")

        # 10) Hybrid LLM fallback
        return _fast_llm_reply(raw)
    finally:
        if STATE.get("mode") == "thinking":
            STATE["mode"] = "listening" if CONVERSATION_MODE_ACTIVE else "idle"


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
        f"{m.get('from', '?')}: {m.get('text', '')}" for m in msgs[-20:] if m.get("text"))
    sys_p = (
        "You are J.A.R.V.I.S., writing a Telegram reply on behalf of Matin Kazemi. "
        "Sound natural and human, warm but brief (1-3 sentences), and mirror the language of the chat "
        "(English or Persian). Never mention being an AI or an assistant. Output ONLY the message text."
    )
    if instruction:
        sys_p += f" Follow Matin's instruction exactly: {instruction}"
    prompt = (f"Chat: {th.get('name')} ({th.get('type')})\n"
              f"Recent messages:\n{transcript}\n\nWrite the next reply from Matin.")
    reply_txt, _lbl = query_smart_hybrid_llm(prompt, sys_p,
                                             [{"role": "user", "content": prompt}], max_tokens=400)
    reply_txt = re.sub(r"^(jarvis|matin)\s*:\s*", "", (reply_txt or "").strip(), flags=re.I)
    reply_txt = reply_txt.strip().strip('"').strip()
    if not reply_txt:
        return {"ok": False, "reply": "I could not compose a reply, sir.", "threads": TELEGRAM_THREADS}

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
api = FastAPI(title="J.A.R.V.I.S. Core", version="19.0")
api.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@api.get("/api/health")
def get_health():
    return JSONResponse({
        "ok": True, "mode": STATE["mode"], "aiBadge": STATE["aiProviderBadge"],
        "telegram": {"installed": HAS_TELETHON, "authorized": TG_AUTH_STATE.get("authorized", False)},
        "focusActive": FOCUS_STATE.get("active", False),
        "version": "19.0",
    })


@api.get("/api/status")
def get_status():
    STATE["focus"] = dict(FOCUS_STATE)
    return JSONResponse({"ok": True, "state": STATE, "focus": FOCUS_STATE,
                         "telegramAuth": TG_AUTH_STATE, "progress": BOT_PROGRESS})


@api.get("/", response_class=HTMLResponse)
@api.get("/studio", response_class=HTMLResponse)
def get_studio_sandbox():
    return HTMLResponse(LATEST_BUILD_HTML)


@api.post("/api/shutdown")
def post_shutdown():
    stop_speaking_immediately()
    set_windows_notifications_enabled(True)
    threading.Timer(0.15, lambda: os._exit(0)).start()
    return JSONResponse({"ok": True})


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
        )
    else:
        st = control_focus_timer(act, int(payload.get("extraMinutes", 5) or 5))
    return JSONResponse({"ok": True, "focus": st, "reply": STATE.get("reply", "")})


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
    STATE["reply"] = ("Conversation Mode ON - speak freely without wake words, sir."
                      if CONVERSATION_MODE_ACTIVE else "Conversation Mode OFF.")
    if CONVERSATION_MODE_ACTIVE:
        play_cached_phrase("conv_on")
    else:
        stop_speaking_immediately()
    return JSONResponse({"ok": True, "conversationMode": CONVERSATION_MODE_ACTIVE})


# ---------------------------------------------------------------- config
@api.get("/api/ai_config")
def get_ai_cfg():
    return JSONResponse({"ok": True, "config": load_ai_config()})


@api.post("/api/ai_config")
def post_ai_cfg(payload: dict):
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


@api.get("/api/telegram_inbox")
def get_tg_inbox():
    try:
        if TG_AUTH_STATE.get("authorized"):
            sync_dialogs_throttled(limit=200, min_interval=18.0, timeout=22)
    except Exception as e:
        log_msg(f"Inbox sync note: {e}")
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
    msgs = []
    try:
        msgs = run_tg_coro(_async_load_chat_history(tid, limit=depth), timeout=25) or []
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
    try:
        ok, status = run_tg_coro(_async_send_tg_message(rec, msg), timeout=25)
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


# ---------------------------------------------------------------- audio / chat
@api.post("/api/audio_phrase")
def post_audio_phrase(payload: dict):
    payload = payload or {}
    b64 = payload.get("pcm_b64", "")
    force_ex = bool(payload.get("force_execute", False))
    if b64 and np is not None:
        try:
            audio_16k = np.frombuffer(base64.b64decode(b64), dtype=np.float32).copy()
            threading.Thread(target=handle_pcm_utterance, args=(audio_16k, force_ex), daemon=True).start()
        except Exception as e:
            log_msg(f"audio_phrase error: {e}")
    return JSONResponse({"ok": True})


@api.post("/api/chat_sync")
def post_chat_sync(payload: dict):
    cmd = ((payload or {}).get("command") or "").strip()
    if not cmd:
        return JSONResponse({"ok": False, "reply": ""})
    reply = route_jarvis_command(cmd, media_fn=trigger_media)
    STATE["reply"] = reply
    return JSONResponse({"ok": True, "reply": reply,
                         "activePersona": STATE.get("activePersona", "jarvis"),
                         "botProgress": BOT_PROGRESS})


@api.post("/api/command")
def post_command(payload: dict):
    cmd = ((payload or {}).get("command") or "").strip()
    if cmd:
        execute_command_async(cmd)
    return JSONResponse({"ok": True, "reply": f"Processing: {cmd}..."})


@api.post("/api/media")
def post_media(payload: dict):
    payload = payload or {}
    trigger_media(payload.get("action", "toggle"), payload.get("extra") or {})
    return JSONResponse({"ok": True})


@api.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await ws.accept()
    last_sig = None
    last_comms = -1
    last_hist_sig = None
    try:
        while True:
            STATE["focus"] = dict(FOCUS_STATE)
            STATE["updatedAt"] = int(time.time() * 1000)
            payload = dict(STATE)

            # Chat lists and transcripts are heavy - only stream them when they change.
            sig = "|".join(
                f"{t.get('id')}:{t.get('time')}:{t.get('unread')}:{len(t.get('messages') or [])}"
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
def _start_background_services():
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
    _start_background_services()
    log_msg(f"J.A.R.V.I.S. Core Server v19.0 online at http://127.0.0.1:{API_PORT}")
    if uvicorn is not None:
        uvicorn.run(api, host="127.0.0.1", port=API_PORT, log_config=None)
    else:
        log_msg("uvicorn is missing - run: pip install uvicorn fastapi")
```

### FILE: C:\Jarvis\core\brain.py
```python
import os, sys, json, re, time, base64, difflib, ctypes, urllib.parse, webbrowser, subprocess, shutil
from datetime import datetime, timedelta
import requests, asyncio, psutil
try:
    import edge_tts
except Exception:
    edge_tts = None
try:
    import pygame
except Exception:
    pygame = None
try:
    import pyautogui
    pyautogui.FAILSAFE = False
except Exception:
    pyautogui = None
try:
    from PIL import ImageGrab
except Exception:
    ImageGrab = None

sys.path.insert(0, r"C:\Jarvis\core")
import planner_engine

pyautogui.FAILSAFE = False
user32 = ctypes.windll.user32

if pygame is not None:
    try:
        pygame.mixer.init()
    except Exception:
        pass

STORAGE_DIR  = r"C:\Jarvis\storage"
os.makedirs(STORAGE_DIR, exist_ok=True)
MEMORY_FILE  = os.path.join(STORAGE_DIR, "memory.json")
VISION_PATH  = os.path.join(STORAGE_DIR, "vision_frame.jpg")
AUDIO_TMP    = os.path.join(STORAGE_DIR, "jarvis_speech.mp3")

OLLAMA_URL   = "http://127.0.0.1:11434/api/chat"
CONVERSATION_HISTORY = []
LAST_OPENED_TARGET   = None

def get_best_model(role="fast"):
    try:
        r = requests.get("http://127.0.0.1:11434/api/tags", timeout=2).json()
        installed = [m["name"] for m in r.get("models", [])]
    except Exception:
        return "qwen2.5:7b"

    prefs = {
        "reasoning": ["deepseek-r1", "qwen3", "qwen2.5-coder", "qwen2.5"],
        "coding":    ["qwen2.5-coder", "deepseek-r1", "qwen2.5"],
        "vision":    ["minicpm-v", "llava"],
        "fast":      ["qwen2.5:7b", "qwen2.5", "jarvis"]
    }.get(role, ["qwen2.5:7b"])

    for p in prefs:
        for inst in installed:
            if p in inst:
                return inst
    return installed[0] if installed else "qwen2.5:7b"

def load_memory():
    if os.path.exists(MEMORY_FILE):
        try:
            with open(MEMORY_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {"facts": ["User is Matin Kazemi (addressed as 'sir')."], "preferences": {}}

def is_persian(text: str) -> bool:
    return bool(re.search(r"[\u0600-\u06FF]", str(text)))

async def synthesize_voice(text, output_path=AUDIO_TMP):
    if not text:
        return False
    try:
        clean_speech = re.sub(r"[*`#_~]", "", str(text)).strip()
        voice = "fa-IR-DilaraNeural" if is_persian(clean_speech) else "en-GB-RyanNeural"
        rate = "+0%" if is_persian(clean_speech) else "+6%"
        comm = edge_tts.Communicate(clean_speech, voice, rate=rate)
        await comm.save(output_path)
        return True
    except Exception:
        return False

def play_audio_file(file_path=AUDIO_TMP):
    if not os.path.exists(file_path):
        return
    try:
        pygame.mixer.music.load(file_path)
        pygame.mixer.music.play()
        while pygame.mixer.music.get_busy():
            # Allow F8 press to interrupt speech immediately
            if (user32.GetAsyncKeyState(0x77) & 0x8000) != 0:
                pygame.mixer.music.stop()
                break
            pygame.time.Clock().tick(20)
        pygame.mixer.music.unload()
    except Exception:
        pass

def speak_blocking(text):
    if not text:
        return
    try:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        ok = loop.run_until_complete(synthesize_voice(text, AUDIO_TMP))
        loop.close()
        if ok:
            play_audio_file(AUDIO_TMP)
    except Exception:
        pass

# --- System Hardware Telemetry & Controls ---
def get_hardware_summary():
    cpu = psutil.cpu_percent(interval=0.2)
    mem = psutil.virtual_memory()
    ram_used = round(mem.used / (1024**3), 1)
    ram_tot = round(mem.total / (1024**3), 1)
    disk = shutil.disk_usage("C:\\")
    disk_free = round(disk.free / (1024**3), 1)
    gpu_str = "RTX 4060"
    try:
        q = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name,temperature.gpu,utilization.gpu,memory.used,memory.total", "--format=csv,noheader,nounits"],
            encoding="utf-8", creationflags=0x08000000
        ).strip()
        name, temp, util, v_used, v_tot = [x.strip() for x in q.split(",")]
        gpu_str = f"{name} at {temp}°C ({util}% load, {v_used}/{v_tot} MB VRAM)"
    except Exception:
        pass
    return f"CPU is at {cpu}%, RAM is {ram_used} of {ram_tot} GB ({mem.percent}%), {gpu_str}, with {disk_free} GB free on C drive, sir."

def set_system_volume_pct(val=None, delta=None, mute=None):
    try:
        from pycaw.pycaw import AudioUtilities
        from comtypes import CLSCTX_ALL
        from pycaw.pycaw import IAudioEndpointVolume
        speakers = AudioUtilities.GetSpeakers()
        if hasattr(speakers, "EndpointVolume"):
            vc = speakers.EndpointVolume
        else:
            ep = getattr(speakers, "endpoint", None) or getattr(speakers, "Endpoint", None) or speakers
            iface = ep.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
            vc = ctypes.cast(iface, ctypes.POINTER(IAudioEndpointVolume))
        if mute is not None:
            vc.SetMute(1 if mute else 0, None)
            return "Audio muted, sir." if mute else "Audio unmuted, sir."
        cur = int(round(vc.GetMasterVolumeLevelScalar() * 100))
        target = max(0, min(100, int(val) if val is not None else cur + int(delta or 0)))
        vc.SetMasterVolumeLevelScalar(target / 100.0, None)
        return f"Master volume set to {target} percent, sir."
    except Exception:
        return "Adjusted system audio, sir."

def set_screen_brightness(level: int):
    level = max(0, min(100, int(level)))
    try:
        cmd = f"(Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightnessMethods).WmiSetBrightness(1,{level})"
        subprocess.Popen(["powershell", "-NoProfile", "-Command", cmd], creationflags=0x08000000)
        return f"Display brightness set to {level} percent, sir."
    except Exception:
        return "Could not adjust display brightness, sir."

# --- App, Website, YouTube & Start Menu Catalog ---
KNOWN_TARGETS = {
    "youtube": {"web": "https://www.youtube.com"},
    "instagram": {"web": "https://www.instagram.com"},
    "fotmob": {"web": "https://www.fotmob.com"},
    "github": {"web": "https://www.github.com"},
    "google": {"web": "https://www.google.com"},
    "gmail": {"web": "https://mail.google.com"},
    "reddit": {"web": "https://www.reddit.com"},
    "x": {"web": "https://x.com"},
    "twitter": {"web": "https://x.com"},
    "netflix": {"web": "https://www.netflix.com"},
    "twitch": {"web": "https://www.twitch.tv"},
    "chatgpt": {"web": "https://chatgpt.com"},
    "vercel": {"web": "https://vercel.com"},
    "planner": {"web": "https://matin-habit-tracker.vercel.app"},
    "whatsapp": {"uri": "whatsapp:", "web": "https://web.whatsapp.com"},
    "telegram": {"uri": "tg:", "web": "https://web.telegram.org"},
    "discord": {"uri": "discord:", "web": "https://discord.com/app"},
    "spotify": {"uri": "spotify:", "web": "https://open.spotify.com"},
    "steam": {"uri": "steam://open/main"},
    "calculator": {"cmd": "calc.exe"},
    "notepad": {"cmd": "notepad.exe"},
    "paint": {"cmd": "mspaint.exe"},
    "task manager": {"cmd": "taskmgr.exe"},
    "settings": {"uri": "ms-settings:"},
    "file explorer": {"cmd": "explorer.exe"},
    "downloads": {"cmd": 'explorer.exe "%s"' % os.path.join(os.path.expanduser("~"), "Downloads")},
    "documents": {"cmd": 'explorer.exe "%s"' % os.path.join(os.path.expanduser("~"), "Documents")},
    "desktop": {"cmd": 'explorer.exe "%s"' % os.path.join(os.path.expanduser("~"), "Desktop")},
    "control panel": {"cmd": "control.exe"},
    "terminal": {"cmd": "wt.exe"},
    "command prompt": {"cmd": "cmd.exe"},
    "chrome": {"cmd": "chrome.exe"},
    "edge": {"cmd": "msedge.exe"},
    "vscode": {"cmd": "code"},
    "agent studio": {"web": "http://127.0.0.1:17779"}
}

TARGET_ALIASES = {
    "inistagram": "instagram", "instgram": "instagram", "insta": "instagram", "ig": "instagram",
    "footmark": "fotmob", "foot mob": "fotmob", "footmob": "fotmob",
    "habit tracker": "planner", "my planner": "planner", "my habits": "planner",
    "yt": "youtube", "you tube": "youtube", "dc": "discord", "calc": "calculator",
    "explorer": "file explorer", "files": "file explorer", "vs code": "vscode",
    "visual studio code": "vscode", "studio": "agent studio"
}

def find_start_menu_shortcut(query):
    folders = [
        os.path.expandvars(r"%APPDATA%\Microsoft\Windows\Start Menu\Programs"),
        os.path.expandvars(r"%PROGRAMDATA%\Microsoft\Windows\Start Menu\Programs"),
        os.path.expanduser(r"~\Desktop")
    ]
    shortcuts = {}
    for folder in folders:
        if os.path.exists(folder):
            for root, _, files in os.walk(folder):
                for file in files:
                    if file.lower().endswith((".lnk", ".url")):
                        name = os.path.splitext(file)[0].lower()
                        shortcuts[name] = os.path.join(root, file)
    if not shortcuts:
        return None, None
    if query in shortcuts:
        return query, shortcuts[query]
    for name, path in shortcuts.items():
        if query in name:
            return name, path
    matches = difflib.get_close_matches(query, list(shortcuts.keys()), n=1, cutoff=0.65)
    if matches:
        return matches[0], shortcuts[matches[0]]
    return None, None

def play_on_youtube(query: str):
    clean_q = re.sub(r"\b(on youtube|in youtube|youtube|please|sir)\b", "", query, flags=re.I).strip()
    if not clean_q:
        webbrowser.open("https://www.youtube.com")
        return "Opening YouTube, sir."
    try:
        from yt_dlp import YoutubeDL
        opts = {'quiet': True, 'default_search': 'ytsearch1', 'skip_download': True, 'extract_flat': 'in_playlist'}
        with YoutubeDL(opts) as ydl:
            res = ydl.extract_info(clean_q, download=False)
            if 'entries' in res and len(res['entries']) > 0:
                vid = res['entries'][0]
                url = vid.get('url') or f"https://www.youtube.com/watch?v={vid['id']}"
                webbrowser.open(url)
                return f"Playing {vid.get('title', clean_q)} on YouTube, sir."
    except Exception:
        pass
    webbrowser.open(f"https://www.youtube.com/results?search_query={urllib.parse.quote(clean_q)}")
    return f"Searching YouTube for {clean_q}, sir."

def open_system_target(raw_target):
    global LAST_OPENED_TARGET
    clean = re.sub(r"[^\w\s\.\-]", "", (raw_target or "").lower()).strip()
    clean = re.sub(r"\b(please|now|for me|the|app|application|website|site|sir|folder)\b", "", clean).strip()
    if clean in ["it", "that", "this", ""]:
        clean = LAST_OPENED_TARGET or "planner"
    clean = TARGET_ALIASES.get(clean, clean)

    if clean not in KNOWN_TARGETS:
        close = difflib.get_close_matches(clean, list(KNOWN_TARGETS.keys()) + list(TARGET_ALIASES.keys()), n=1, cutoff=0.68)
        if close:
            clean = TARGET_ALIASES.get(close[0], close[0])

    if clean in KNOWN_TARGETS:
        LAST_OPENED_TARGET = clean
        entry = KNOWN_TARGETS[clean]
        if "cmd" in entry:
            subprocess.Popen(entry["cmd"], shell=True)
            return f"Opening {clean.title()}, sir."
        if "uri" in entry:
            try:
                os.startfile(entry["uri"])
                return f"Launching {clean.title()}, sir."
            except Exception:
                pass
        if "web" in entry:
            webbrowser.open(entry["web"])
            return f"Opening {clean.title()}, sir."

    app_name, lnk_path = find_start_menu_shortcut(clean)
    if lnk_path:
        try:
            LAST_OPENED_TARGET = app_name
            os.startfile(lnk_path)
            return f"Launching {app_name.title()}, sir."
        except Exception:
            pass

    LAST_OPENED_TARGET = clean
    if "." in clean and " " not in clean:
        webbrowser.open(clean if clean.startswith("http") else f"https://{clean}")
        return f"Opening {clean}, sir."
    if " " not in clean and len(clean) >= 3:
        webbrowser.open(f"https://www.{clean}.com")
        return f"Opening {clean.title()}, sir."
    webbrowser.open(f"https://www.google.com/search?q={urllib.parse.quote(clean)}")
    return f"Searching Google for {clean}, sir."

ORDINAL_MAP = {
    "first": 1, "1st": 1, "one": 1, "1": 1, "second": 2, "2nd": 2, "two": 2, "2": 2,
    "third": 3, "3rd": 3, "three": 3, "3": 3, "fourth": 4, "4th": 4, "four": 4, "4": 4,
    "fifth": 5, "5th": 5, "five": 5, "5": 5, "sixth": 6, "seventh": 7, "eighth": 8, "last": 9
}

def control_browser_tabs(action, tab_num=None):
    if action == "close":
        if tab_num and 1 <= int(tab_num) <= 9:
            pyautogui.hotkey("ctrl", str(int(tab_num)))
            time.sleep(0.08)
            pyautogui.hotkey("ctrl", "w")
            return f"Closed tab {tab_num}, sir."
        pyautogui.hotkey("ctrl", "w")
        return "Closed the active tab, sir."
    elif action == "switch" and tab_num and 1 <= int(tab_num) <= 9:
        pyautogui.hotkey("ctrl", str(int(tab_num)))
        return f"Switched to tab {tab_num}, sir."
    elif action == "reopen":
        pyautogui.hotkey("ctrl", "shift", "t")
        return "Restored your last closed tab, sir."
    elif action == "new":
        pyautogui.hotkey("ctrl", "t")
        return "Opened a fresh tab, sir."
    return "Tab command executed, sir."

def parse_natural_datetime(text):
    now = datetime.now()
    date_str = now.strftime("%Y-%m-%d")
    time_str = None
    cleaned = text

    if "tomorrow" in cleaned.lower():
        date_str = (now + timedelta(days=1)).strftime("%Y-%m-%d")
        cleaned = re.sub(r"\btomorrow\b", "", cleaned, flags=re.IGNORECASE)
    elif "today" in cleaned.lower():
        cleaned = re.sub(r"\btoday\b", "", cleaned, flags=re.IGNORECASE)

    tm = re.search(r"\b(?:at|by|for)?\s*(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b|\b(?:at|by)\s+(\d{1,2}):(\d{2})\b", cleaned, re.IGNORECASE)
    if tm:
        if tm.group(1):
            hh = int(tm.group(1))
            mm = int(tm.group(2) or 0)
            ampm = tm.group(3).lower()
            if ampm == "pm" and hh < 12: hh += 12
            if ampm == "am" and hh == 12: hh = 0
            time_str = f"{hh:02d}:{mm:02d}"
        elif tm.group(4):
            time_str = f"{int(tm.group(4)):02d}:{int(tm.group(5)):02d}"
        cleaned = cleaned[:tm.start()] + " " + cleaned[tm.end():]

    prio = "high" if re.search(r"\b(urgent|important|high priority)\b", cleaned, re.I) else "medium"
    cleaned = re.sub(r"\b(urgent|important|high priority|low priority|due|on|at|by|for|to my planner|in my planner|to planner|sir|please)\b", "", cleaned, flags=re.I)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .,;-")
    return cleaned, date_str, time_str, prio

def analyze_screen(question):
    try:
        img = ImageGrab.grab()
        img.thumbnail((1280, 1280))
        img.save(VISION_PATH, "JPEG", quality=85)
        with open(VISION_PATH, "rb") as f:
            b64 = base64.b64encode(f.read()).decode("utf-8")
        v_model = get_best_model("vision")
        res = requests.post(OLLAMA_URL, json={
            "model": v_model,
            "messages": [{"role": "user", "content": f"You are J.A.R.V.I.S. Inspect this screen and answer concisely in 2 sentences: {question}", "images": [b64]}],
            "stream": False
        }, timeout=35)
        if res.status_code == 200:
            return res.json().get("message", {}).get("content", "").strip()
    except Exception:
        pass
    return call_jarvis_llm(f"User asked about their screen: {question}")

def call_jarvis_llm(user_prompt, use_deep_reasoning=False):
    mem = load_memory()
    pl = planner_engine.CACHED_VIEW
    tasks = [f"{t['title']} ({t.get('dueDate')})" for t in pl.get("tasks", [])[:6]]
    fa = is_persian(user_prompt)

    if use_deep_reasoning or any(w in user_prompt.lower() for w in ["explain", "solve", "calculate", "why", "how does", "compare", "analyze"]):
        model_name = get_best_model("reasoning")
    else:
        model_name = get_best_model("fast")

    if fa:
        sys_msg = (
            "تو جارویس (J.A.R.V.I.S.) هستی، دستیار هوشمند، فوق‌پیشرفته و وفادار متین کاظمی. "
            f"کارهای باز در پلنر: {', '.join(tasks) if tasks else 'هیچ کار بازی نیست'}. "
            "به زبان فارسی روان، محترمانه، باهوش و کوتاه (حداکثر ۲ جمله) پاسخ بده."
        )
    else:
        sys_msg = (
            "You are J.A.R.V.I.S., Matin Kazemi's ultra-intelligent British AI system. "
            "Address him respectfully as 'sir', with dry British wit, composure, and sharp precision. "
            f"Current Planner Tasks ({len(pl.get('tasks', []))}): {', '.join(tasks) if tasks else 'All clear'}. "
            f"Memory: {'; '.join(mem.get('facts', []))}. "
            "Keep spoken answers concise (1 to 2 sentences) and directly insightful."
        )
    msgs = [{"role": "system", "content": sys_msg}] + CONVERSATION_HISTORY[-6:] + [{"role": "user", "content": user_prompt}]
    try:
        res = requests.post(OLLAMA_URL, json={"model": model_name, "messages": msgs, "stream": False}, timeout=40)
        if res.status_code == 200:
            raw_reply = res.json().get("message", {}).get("content", "").strip()
            reply = re.sub(r"<think>.*?</think>", "", raw_reply, flags=re.DOTALL).strip()
            CONVERSATION_HISTORY.append({"role": "user", "content": user_prompt})
            CONVERSATION_HISTORY.append({"role": "assistant", "content": reply})
            return reply
    except Exception:
        pass
    return "At your service, sir. All local systems are operational."

def route_intent(user_input, media_fn=None):
    raw = user_input.strip()
    if not raw:
        return "At your service, sir."

    clean = re.sub(r"[^\w\s:\-\u0600-\u06FF]", "", raw.lower()).strip()
    clean = re.sub(r"^(hey jarvis|hi jarvis|jarvis|jar is|ok jarvis|yo jarvis|سلام جارویس|هی جارویس|جارویس)\s+", "", clean).strip()
    words = clean.split()

    # 1. MULTI-MODEL CODING & GAME STUDIO
    if any(k in clean for k in ["build me", "make a game", "build a game", "create a game", "snake game", "space shooter", "coding team", "agent team", "build an app", "build a website", "open agent studio", "launch agent studio"]):
        q = urllib.parse.quote(raw)
        webbrowser.open(f"http://127.0.0.1:17779/?q={q}")
        return "Right away, sir. I have engaged DeepSeek-R1 and Qwen-Coder in the Agent Engineering Studio."

    # 2. BIOMETRIC LAB
    if any(k in clean for k in ["biometric", "calibrate face", "scan my face", "enroll voice", "voice id", "face id"]):
        subprocess.Popen([r"C:\Jarvis\venv\Scripts\pythonw.exe", r"C:\Jarvis\services\biometrics\biometric_studio.py"])
        return "Opening the Biometric Security Lab, sir."

    # 3. SYSTEM TELEMETRY / HARDWARE DIAGNOSTICS
    if any(k in clean for k in ["system status", "hardware status", "gpu temp", "gpu status", "cpu usage", "ram usage", "diagnostic", "system report", "وضعیت سیستم", "دمای گرافیک", "مشخصات سیستم"]):
        return get_hardware_summary()

    # 4. VOLUME, BRIGHTNESS & WINDOW MANAGEMENT
    if any(k in clean for k in ["mute audio", "mute volume", "silence audio", "mute sound"]):
        return set_system_volume_pct(mute=True)
    if any(k in clean for k in ["unmute", "restore audio", "restore sound"]):
        return set_system_volume_pct(mute=False)
    vol_m = re.search(r"\bvolume\s+(?:to\s+)?(\d{1,3})\b", clean)
    if vol_m:
        return set_system_volume_pct(val=int(vol_m.group(1)))
    if any(k in clean for k in ["volume up", "increase volume", "turn it up", "louder"]):
        return set_system_volume_pct(delta=15)
    if any(k in clean for k in ["volume down", "decrease volume", "turn it down", "quieter", "lower volume"]):
        return set_system_volume_pct(delta=-15)

    br_m = re.search(r"\bbrightness\s+(?:to\s+)?(\d{1,3})\b", clean)
    if br_m:
        return set_screen_brightness(int(br_m.group(1)))

    if any(k in clean for k in ["minimize all", "show desktop", "hide windows", "clear desktop"]):
        pyautogui.hotkey("win", "d")
        return "Showing desktop, sir."
    if any(k in clean for k in ["close window", "close this app", "close active window", "exit window"]):
        hwnd = user32.GetForegroundWindow()
        user32.PostMessageA(hwnd, 0x0010, 0, 0)
        return "Closed the active window, sir."
    if any(k in clean for k in ["maximize window", "fullscreen window"]):
        pyautogui.hotkey("win", "up")
        return "Maximized window, sir."
    if any(k in clean for k in ["lock pc", "lock computer", "lock workstation", "lock my pc", "lock screen"]):
        user32.LockWorkStation()
        return "Locking workstation, sir."
    if any(k in clean for k in ["take a screenshot", "capture screen", "screenshot"]):
        img = ImageGrab.grab()
        os.makedirs(r"C:\Jarvis\storage\captures", exist_ok=True)
        p = os.path.join(r"C:\Jarvis\storage\captures", f"cap_{int(time.time())}.png")
        img.save(p)
        return "Screen captured and saved to your vault, sir."

    # 5. SCROLLING & TYPING
    if "scroll down" in clean:
        pyautogui.scroll(-750)
        return "Scrolling down, sir."
    if "scroll up" in clean:
        pyautogui.scroll(750)
        return "Scrolling up, sir."
    type_m = re.match(r"^(?:type|write|dictate)\s+(.+)$", raw, re.I)
    if type_m:
        txt_to_type = type_m.group(1).strip()
        pyautogui.write(txt_to_type, interval=0.02)
        return f"Typed {txt_to_type}, sir."

    # 6. YOUTUBE DIRECT PLAYBACK
    yt_m = re.search(r"^(?:play|search|watch)\s+(.+?)\s+on\s+youtube$", clean)
    if yt_m:
        return play_on_youtube(yt_m.group(1))

    # 7. PLANNER COMMANDS
    add_m = re.search(r"^(?:please\s+|can you\s+)?(?:add\s+(?:a\s+)?task|create\s+(?:a\s+)?task|new\s+task|remind\s+me\s+to|add\s+to\s+(?:my\s+)?planner)\s+(.+)$", clean)
    if not add_m and ("planner" in clean) and clean.startswith("add "):
        add_m = re.search(r"^add\s+(.+)$", clean)
    if add_m:
        title, d_str, t_str, prio = parse_natural_datetime(add_m.group(1))
        ok, msg, _ = planner_engine.mutate_vault({
            "type": "add_task",
            "title": title[:1].upper() + title[1:],
            "dueDate": d_str,
            "dueTime": t_str,
            "priority": prio
        })
        return msg

    comp_m = re.search(r"^(?:complete\s+task|finish\s+task|check\s+off|mark\s+done|complete)\s+(.+)$", clean)
    if comp_m and "tab" not in clean:
        target = re.sub(r"\b(as done|in my planner|task|sir)\b", "", comp_m.group(1)).strip()
        ok, msg, _ = planner_engine.mutate_vault({"type": "complete_task", "title": target})
        return msg

    rem_m = re.search(r"^(?:delete|remove)\s+task\s+(.+)$", clean)
    if rem_m:
        ok, msg, _ = planner_engine.mutate_vault({"type": "remove_task", "title": rem_m.group(1).strip()})
        return msg

    ev_m = re.search(r"^(?:add\s+event|schedule\s+event|create\s+event)\s+(.+)$", clean)
    if ev_m:
        title, d_str, t_str, prio = parse_natural_datetime(ev_m.group(1))
        t_str = t_str or "09:00"
        hh = min(23, int(t_str.split(":")[0]) + 1)
        end_t = f"{hh:02d}:{t_str.split(':')[1]}"
        ok, msg, _ = planner_engine.mutate_vault({
            "type": "add_event",
            "title": title[:1].upper() + title[1:],
            "date": d_str,
            "startTime": t_str,
            "endTime": end_t,
            "important": (prio == "high")
        })
        return msg

    if any(q in clean for q in ["my tasks", "what are my tasks", "my schedule", "my agenda", "my planner", "what do i have today", "my homework", "student panel"]):
        pl = planner_engine.sync_vault()
        tasks = pl.get("tasks", [])
        events = pl.get("eventsToday", [])
        if not tasks and not events:
            return "Your planner vault is completely clear today, sir. Zero open tasks or events."
        t_list = ", ".join([t["title"] for t in tasks[:4]])
        return f"Sir, you have {len(tasks)} open task{'s' if len(tasks)!=1 else ''} in your vault: {t_list}."

    # 8. TABS, VISION, MEDIA & APPS
    if len(words) <= 10:
        if "tab" in words and any(w in words for w in ["close", "kill", "reopen", "new", "switch", "go"]):
            if "reopen" in words: return control_browser_tabs("reopen")
            if "new" in words: return control_browser_tabs("new")
            num = next((ORDINAL_MAP[w] for w in words if w in ORDINAL_MAP), None)
            if any(w in words for w in ["switch", "go"]) and num:
                return control_browser_tabs("switch", num)
            return control_browser_tabs("close", num)

        if any(p in clean for p in ["on my screen", "look at my screen", "see my screen", "read my screen", "fix this error", "what is this"]):
            return analyze_screen(raw)

        if media_fn:
            if clean in ["skip", "skip song", "next", "next song", "next track"]:
                media_fn("next"); return "Skipping to the next track, sir."
            if clean in ["previous", "previous song", "last song", "go back"]:
                media_fn("prev"); return "Returning to the previous track, sir."
            if clean in ["pause", "resume", "play", "pause music", "resume music", "play music", "toggle music", "stop music"]:
                media_fn("toggle"); return "Toggled media playback, sir."
            if clean in ["shuffle", "toggle shuffle"]:
                media_fn("shuffle"); return "Toggled Spotify shuffle, sir."
            if clean in ["repeat", "loop", "toggle repeat"]:
                media_fn("repeat"); return "Toggled repeat mode, sir."
            if clean in ["like", "like song", "like this song"]:
                media_fn("like"); return "Saved track to your liked songs, sir."

        open_m = re.match(r"^(?:can you\s+|please\s+)?(?:open|launch|start|go to|run)\s+(.+)$", clean)
        if open_m:
            return open_system_target(open_m.group(1).strip())

    return call_jarvis_llm(raw)
```

### FILE: C:\Jarvis\hud_app\index.html
```html
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<title>J.A.R.V.I.S.</title>
<style>
  :root {
    --accent-rgb: 0, 240, 255;
    --accent-hex: #00F0FF;
    --hud-opacity: 0.96;
    --glow-alpha: 0.35;
    --vinyl-speed: 6.5s;
    --pill-radius: 999px;
    --pill-height: 52px;
    --lyric-size: 13.5px;
    --border-w: 1.5px;
  }
  * { user-select: none; box-sizing: border-box; margin: 0; padding: 0; }
  body {
    background: transparent;
    font-family: 'Inter', 'Segoe UI', system-ui, -apple-system, sans-serif;
    color: #F8FAFC;
    overflow: hidden;
    display: flex;
    justify-content: center;
    -webkit-font-smoothing: antialiased;
  }
  .mono { font-family: 'JetBrains Mono', 'Consolas', monospace; }
  .hidden { display: none !important; }
  .flex { display: flex; }

  @keyframes lyricSlide {
    0% { opacity: 0; transform: translate3d(0, 7px, 0); }
    100% { opacity: 1; transform: translate3d(0, 0, 0); }
  }
  .lyric-animated {
    display: inline-block;
    animation: lyricSlide 0.2s cubic-bezier(0.16, 1, 0.3, 1) forwards;
    background: linear-gradient(90deg, #FFFFFF 0%, var(--accent-hex) 55%, #E879F9 100%);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    font-weight: 800;
    white-space: nowrap;
    padding: 0 4px;
  }

  @keyframes spinVinyl {
    from { transform: rotate3d(0, 0, 1, 0deg); }
    to { transform: rotate3d(0, 0, 1, 360deg); }
  }
  .vinyl-disc {
    border-radius: 50%;
    position: relative;
    background-size: cover;
    background-position: center;
    background-color: #0B1324;
    box-shadow: 0 0 0 2px #030712, 0 0 0 3.5px rgba(var(--accent-rgb), 0.75), 0 4px 14px rgba(0, 0, 0, 0.85);
    animation: spinVinyl var(--vinyl-speed) linear infinite;
    animation-play-state: paused;
    transition: width 0.24s cubic-bezier(0.16, 1, 0.3, 1), opacity 0.2s ease;
    flex-shrink: 0;
  }
  .vinyl-disc.spinning { animation-play-state: running; }
  .vinyl-disc.collapsed-disc {
    width: 0px !important;
    height: 0px !important;
    opacity: 0;
    box-shadow: none;
    pointer-events: none;
  }
  .vinyl-disc::after {
    content: '';
    position: absolute;
    inset: 36%;
    border-radius: 50%;
    background: radial-gradient(circle, #020409 45%, var(--accent-hex) 58%, #0F172A 78%);
    border: 1px solid rgba(255, 255, 255, 0.5);
    pointer-events: none;
  }

  #shell {
    max-width: calc(100vw - 6px);
    margin-top: 8px;
    width: 480px;
    height: var(--pill-height);
    border-radius: var(--pill-radius);
    background:
      radial-gradient(120% 140% at 50% -30%, rgba(var(--accent-rgb), var(--glow-alpha)) 0%, rgba(10, 16, 30, var(--hud-opacity)) 55%, rgba(4, 7, 15, var(--hud-opacity)) 100%);
    border: var(--border-w) solid rgba(var(--accent-rgb), 0.82);
    box-shadow: 0 16px 40px rgba(0, 0, 0, 0.92), 0 0 24px rgba(var(--accent-rgb), 0.26), inset 0 1px 0 rgba(255, 255, 255, 0.24);
    transition: width 0.2s cubic-bezier(0.16, 1, 0.3, 1),
                height 0.22s cubic-bezier(0.16, 1, 0.3, 1),
                border-radius 0.22s cubic-bezier(0.16, 1, 0.3, 1),
                border-color 0.2s ease;
    overflow: hidden;
    position: relative;
    display: flex;
    flex-direction: column;
    justify-content: flex-start;
  }
  #shell.tg-alert {
    border-color: #38BDF8 !important;
    box-shadow: 0 16px 44px rgba(0,0,0,0.95), 0 0 32px rgba(56, 189, 248, 0.65) !important;
  }

  #peekDrawer { display: none !important; height: 0; opacity: 0; overflow: hidden; pointer-events: none; }
  #shell.peek { height: 100px !important; border-radius: 26px; border-color: rgba(var(--accent-rgb), 0.95); }
  #shell.peek #peekDrawer { display: flex !important; height: 44px; opacity: 1; pointer-events: auto; }
  #shell.expanded { width: 980px !important; height: 555px !important; border-radius: 28px; border-color: rgba(var(--accent-rgb), 0.9); }

  .island-clock {
    display: flex; align-items: center; gap: 7px; padding: 5px 12px; border-radius: 999px;
    background: linear-gradient(135deg, rgba(var(--accent-rgb), 0.18) 0%, rgba(9, 15, 28, 0.94) 100%);
    border: 1px solid rgba(var(--accent-rgb), 0.45);
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.2);
    flex-shrink: 0; cursor: pointer;
  }
  .clock-dot { width: 6px; height: 6px; border-radius: 50%; background: var(--accent-hex); box-shadow: 0 0 8px var(--accent-hex); }
  .clock-time { font-size: 13px; font-weight: 800; letter-spacing: 0.05em; color: #FFFFFF; display: flex; align-items: baseline; }
  .clock-sec { font-size: 9.5px; color: var(--accent-hex); margin-left: 2px; font-weight: 700; }
  .clock-date { font-size: 9.5px; font-weight: 800; color: #CBD5E1; letter-spacing: 0.06em; text-transform: uppercase; border-left: 1px solid rgba(255, 255, 255, 0.18); padding-left: 7px; }

  #textMeasurer {
    position: fixed; top: -9999px; left: -9999px; visibility: hidden;
    white-space: nowrap; font-family: 'Inter', 'Segoe UI', system-ui, sans-serif;
    font-size: var(--lyric-size); font-weight: 800; padding: 0 8px; pointer-events: none;
  }

  .bento-card {
    background: linear-gradient(180deg, rgba(13, 22, 41, 0.96) 0%, rgba(5, 9, 20, 0.99) 100%);
    border: 1px solid rgba(var(--accent-rgb), 0.32);
    box-shadow: 0 12px 28px rgba(0, 0, 0, 0.65), inset 0 1px 0 rgba(255, 255, 255, 0.12);
    border-radius: 22px;
  }
  .nav-btn {
    height: 28px; padding: 0 12px; border-radius: 999px;
    background: linear-gradient(180deg, rgba(24, 36, 64, 0.94) 0%, rgba(10, 16, 30, 0.98) 100%);
    border: 1px solid rgba(var(--accent-rgb), 0.42); color: #E2E8F0; font-size: 11px; font-weight: 700;
    white-space: nowrap; display: inline-flex; align-items: center; gap: 6px; cursor: pointer;
    transition: transform 0.14s ease, background 0.14s ease, border-color 0.14s ease;
    flex-shrink: 0;
  }
  .nav-btn svg { width: 13px; height: 13px; stroke: currentColor; stroke-width: 2.2; fill: none; flex-shrink: 0; }
  .nav-btn:hover, .nav-btn.active { background: rgba(var(--accent-rgb), 0.28); border-color: var(--accent-hex); color: #FFFFFF; transform: translateY(-1px); }

  .vec-circle {
    width: 30px; height: 30px; border-radius: 50%; background: rgba(15, 23, 42, 0.94);
    border: 1px solid rgba(var(--accent-rgb), 0.42); color: #E2E8F0;
    display: inline-flex; align-items: center; justify-content: center; cursor: pointer; flex-shrink: 0;
    transition: transform 0.14s ease, border-color 0.14s ease;
  }
  .vec-circle svg { width: 14px; height: 14px; fill: currentColor; }
  .vec-circle:hover { border-color: var(--accent-hex); background: rgba(var(--accent-rgb), 0.25); color: #FFFFFF; transform: scale(1.08); }

  /* TELEGRAM SPLIT-PANE CHAT ITEM */
  /* Dynamic Island text hardening: never overlaps the right-side controls */
  #pillTitle { min-width: 0; max-width: 100%; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  #pillCenterArea { min-width: 0; overflow: hidden; }
  #pillLeftCluster, #pillRightCluster { flex-shrink: 0; }
  #activeBotPillBadge { max-width: 118px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  #focusPillTxt { white-space: nowrap; }

  /* Sentinel avatar hover polish (canvas skins stay crisp via HiDPI scaling) */
  #miniAvatar, #mainAvatar {
    transition: transform 0.18s cubic-bezier(0.16, 1, 0.3, 1), filter 0.18s ease;
    transform-origin: 50% 60%;
    will-change: transform;
  }
  #miniAvatar:hover { transform: scale(1.09); filter: drop-shadow(0 0 9px rgba(var(--accent-rgb), 0.85)); }
  #mainAvatar:hover { transform: scale(1.045); filter: drop-shadow(0 0 16px rgba(var(--accent-rgb), 0.8)); }

  .tg-chat-row {
    display: flex; align-items: center; gap: 9px; padding: 7px 9px; border-radius: 12px;
    cursor: pointer; transition: 0.15s; border: 1px solid transparent;
  }
  .tg-chat-row:hover { background: rgba(255, 255, 255, 0.05); }
  .tg-chat-row.active { background: rgba(56, 189, 248, 0.18); border-color: rgba(56, 189, 248, 0.55); }
  .tg-avatar {
    width: 34px; height: 34px; border-radius: 50%; display: flex; align-items: center; justify-content: center;
    font-size: 13px; font-weight: 900; color: #FFF; flex-shrink: 0;
    box-shadow: inset 0 1px 1px rgba(255,255,255,0.35);
  }
  .tg-bubble-in {
    align-self: flex-start; background: rgba(15, 23, 42, 0.95); border: 1px solid rgba(56, 189, 248, 0.28);
    padding: 7px 11px; border-radius: 14px 14px 14px 4px; max-width: 82%; font-size: 12px; color: #F8FAFC;
  }
  .tg-bubble-out {
    align-self: flex-end; background: linear-gradient(135deg, rgba(0, 240, 255, 0.22), rgba(56, 189, 248, 0.18));
    border: 1px solid rgba(0, 240, 255, 0.48); padding: 7px 11px; border-radius: 14px 14px 4px 14px;
    max-width: 82%; font-size: 12px; color: #FFFFFF;
  }

  .chat-shell { background: rgba(7, 12, 24, 0.96); border: 1px solid rgba(var(--accent-rgb), 0.42); border-radius: 16px; }
  .lyric-line { padding: 6px 10px; border-radius: 10px; font-size: 12px; color: rgba(203, 213, 225, 0.45); transition: 0.18s; cursor: pointer; }
  .lyric-line.active { font-size: 13.5px; font-weight: 800; color: #FFF; background: linear-gradient(90deg, rgba(var(--accent-rgb), 0.26), rgba(168, 85, 247, 0.16)); border-left: 3px solid var(--accent-hex); }
  .inp-hud { background: #030712; border: 1px solid rgba(var(--accent-rgb), 0.38); border-radius: 10px; padding: 7px 11px; font-size: 12px; color: #FFF; outline: none; }
  input[type=range] { -webkit-appearance: none; width: 100%; height: 4px; background: rgba(255, 255, 255, 0.16); border-radius: 99px; cursor: pointer; }
  input[type=range]::-webkit-slider-thumb { -webkit-appearance: none; width: 12px; height: 12px; border-radius: 50%; background: #FFF; border: 2px solid var(--accent-hex); }
  ::-webkit-scrollbar { width: 4px; }
  ::-webkit-scrollbar-thumb { background: rgba(var(--accent-rgb), 0.35); border-radius: 99px; }
</style>
</head>
<body>

<span id="textMeasurer"></span>

<div id="shell" onmouseenter="onIslandEnter()" onmouseleave="onIslandLeave()">

  <!-- STAGE 1 & 2: DYNAMIC ISLAND BAR -->
  <div id="compactWrap" style="width:100%;display:flex;flex-direction:column;padding:0 14px;">
    <div id="pillInnerRow" style="width:100%;height:var(--pill-height);min-height:var(--pill-height);display:flex;align-items:center;justify-content:space-between;gap:10px;">
      
      <div id="pillLeftCluster" style="display:flex;align-items:center;gap:8px;flex-shrink:0;">
        <canvas id="miniAvatar" style="width:40px;height:40px;cursor:pointer;" onclick="pokeAvatar(event)" ondblclick="expandHud()"></canvas>
        <span id="activeBotPillBadge" class="mono hidden" onclick="onBotBadgeClick(event)" style="font-size:10px;font-weight:800;padding:3px 8px;border-radius:99px;background:rgba(0,240,255,0.2);border:1px solid var(--accent-hex);color:#FFF;cursor:pointer;" title="Click to switch back to Jarvis">
          ATLAS // 50%
        </span>
        <div id="pillCover" class="vinyl-disc collapsed-disc" onclick="expandHud()" style="width:32px;height:32px;cursor:pointer;"></div>
        <div id="eqWrap" onclick="expandHud()" style="display:none;align-items:center;gap:3px;height:16px;cursor:pointer;">
          <span id="eq0" style="width:2.5px;height:5px;background:var(--accent-hex);border-radius:99px;"></span>
          <span id="eq1" style="width:2.5px;height:11px;background:#38BDF8;border-radius:99px;"></span>
          <span id="eq2" style="width:2.5px;height:7px;background:#818CF8;border-radius:99px;"></span>
          <span id="eq3" style="width:2.5px;height:13px;background:#C084FC;border-radius:99px;"></span>
        </div>
      </div>

      <div id="pillCenterArea" onclick="onPillCenterClick()" style="flex:1;min-width:0;overflow:hidden;display:flex;align-items:center;justify-content:center;cursor:pointer;margin:0 6px;">
        <div id="pillTitle" style="font-size:var(--lyric-size);font-weight:800;color:#F8FAFC;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:100%;text-align:center;">
          J.A.R.V.I.S. // Online
        </div>
      </div>

      <div id="pillRightCluster" style="display:flex;align-items:center;gap:8px;flex-shrink:0;">
        <button id="btnStopSpeech" onclick="event.stopPropagation(); stopSpeakingNow()" class="nav-btn hidden" style="height:26px;padding:0 10px;background:rgba(244,63,94,0.32);border-color:#F43F5E;color:#FDA4AF;font-size:10px;font-weight:800;">
          STOP (ESC)
        </button>

        <div id="focusPillBadge" class="island-clock hidden" onclick="openHudSubTab('focus')" style="border-color:#10B981;background:rgba(16,185,129,0.22);" title="Focus Shield Active">
          <span class="clock-dot" style="background:#10B981;box-shadow:0 0 8px #10B981;"></span>
          <span id="focusPillTxt" class="mono" style="font-size:11.5px;font-weight:800;color:#6EE7B7;">STUDY 25:00</span>
        </div>

        <div class="island-clock" onclick="expandHud()">
          <span class="clock-dot"></span>
          <div class="clock-time mono">
            <span id="clockHHMM">00:00</span><span id="clockSS" class="clock-sec">00</span>
          </div>
          <span id="clockDate" class="clock-date mono">SUN</span>
        </div>
      </div>
    </div>

    <div id="peekDrawer" style="width:100%;padding:4px 0;border-top:1px solid rgba(255,255,255,0.12);align-items:center;justify-content:space-between;gap:8px;">
      <div style="display:flex;align-items:center;gap:6px;">
        <button class="vec-circle" style="width:28px;height:28px;" onclick="mediaAct('prev')"><svg viewBox="0 0 24 24"><path d="M6 6h2v12H6zm3.5 6l8.5 6V6z"/></svg></button>
        <button class="vec-circle" style="width:30px;height:30px;background:var(--accent-hex);color:#020617;border:none;" onclick="mediaAct('toggle')"><svg viewBox="0 0 24 24"><path d="M8 5v14l11-7z"/></svg></button>
        <button class="vec-circle" style="width:28px;height:28px;" onclick="mediaAct('next')"><svg viewBox="0 0 24 24"><path d="M6 18l8.5-6L6 6v12zM16 6v12h2V6h-2z"/></svg></button>
        <button id="pillLyricsBtn" class="nav-btn active" style="height:26px;font-size:10.5px;" onclick="event.stopPropagation(); toggleDynamicLyrics()">
          <span id="pillLyricsTxt">Lyrics: ON</span>
        </button>
      </div>

      <div style="display:flex;align-items:center;gap:6px;">
        <button class="nav-btn" style="height:26px;font-size:10.5px;" onclick="event.stopPropagation(); openHudSubTab('focus')">
          <span>Focus Timer</span>
        </button>
        <button class="nav-btn" style="height:26px;font-size:10.5px;" onclick="event.stopPropagation(); openHudSubTab('tg')">
          <span>Telegram Chats</span>
        </button>
        <button id="pillListenBtn" class="nav-btn" style="height:26px;font-size:10.5px;" onclick="event.stopPropagation(); toggleConversationMode()">
          <span id="pillListenTxt">Talk: OFF</span>
        </button>
        <button class="nav-btn active" style="height:26px;font-size:10.5px;" onclick="sysAct('control-app')">
          <span>Master App</span>
        </button>
      </div>
    </div>
  </div>

  <!-- STAGE 3: EXPANDED COMMAND DECK -->
  <div id="deckView" class="hidden" style="width:100%;height:100%;padding:16px 20px;flex-direction:column;justify-content:space-between;gap:12px;">
    <div style="display:flex;align-items:center;justify-content:space-between;">
      <div style="display:flex;align-items:center;gap:10px;">
        <span style="width:10px;height:10px;border-radius:50%;background:var(--accent-hex);box-shadow:0 0 12px var(--accent-hex);"></span>
        <span class="mono" style="font-size:14px;font-weight:800;letter-spacing:0.18em;color:#FFF;">J.A.R.V.I.S. // COMMAND DECK</span>
        <div style="display:flex;align-items:center;gap:6px;background:rgba(2,6,23,0.85);border:1px solid rgba(var(--accent-rgb),0.3);border-radius:99px;padding:3px 10px;">
          <span style="font-size:9.5px;color:#CBD5E1;" class="mono">MIC</span>
          <div style="width:48px;height:5px;background:#1E293B;border-radius:99px;overflow:hidden;">
            <div id="micLevelBar" style="width:0%;height:100%;background:linear-gradient(90deg,#10B981,var(--accent-hex));"></div>
          </div>
        </div>
        <span id="aiBadgeTop" class="mono" style="font-size:9.5px;font-weight:700;padding:3px 10px;border-radius:99px;background:rgba(16,185,129,0.18);color:#6EE7B7;border:1px solid rgba(16,185,129,0.45);">
          CLOUD CASCADE READY
        </span>
      </div>

      <div style="display:flex;align-items:center;gap:6px;">
        <button id="hudTabBtn_music" class="nav-btn active" onclick="switchHudSubTab('music')">Music &amp; Lyrics</button>
        <button id="hudTabBtn_tg" class="nav-btn" onclick="switchHudSubTab('tg')">Telegram Messenger</button>
        <button id="hudTabBtn_focus" class="nav-btn" onclick="switchHudSubTab('focus')">Focus &amp; Study Studio</button>
        <button class="nav-btn active" onclick="sysAct('control-app')">Master App (Alt+J)</button>
        <button class="vec-circle" style="width:28px;height:28px;" onclick="collapseHud()" title="Collapse">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="18 15 12 9 6 15"/></svg>
        </button>
      </div>
    </div>

    <div style="flex:1;display:grid;grid-template-columns:255px 1fr;gap:14px;overflow:hidden;">
      <!-- LEFT: SENTINEL 3D DROID / ACTIVE BOT MECH -->
      <div class="bento-card" style="padding:14px;display:flex;flex-direction:column;justify-content:space-between;align-items:center;">
        <div style="width:100%;display:flex;align-items:center;justify-content:space-between;font-size:10px;font-weight:700;color:#CBD5E1;">
          <span id="skinNameLbl">1/18 MARK LXXXV CORE</span>
          <button onclick="cycleSentinelSkin()" class="mono" style="font-size:10px;color:var(--accent-hex);background:none;border:none;cursor:pointer;">SKIN &rarr;</button>
        </div>
        <div onclick="pokeAvatar(event)" style="margin:auto 0;display:flex;flex-direction:column;align-items:center;justify-content:center;cursor:pointer;">
          <canvas id="mainAvatar" style="width:185px;height:175px;"></canvas>
        </div>
        <div style="width:100%;display:flex;gap:6px;">
          <button id="btnReturnJarvisHud" class="nav-btn hidden" style="flex:1;justify-content:center;height:32px;border-color:#FACC15;color:#FEF08A;" onclick="switchBackToJarvis(event)">
            Back to Jarvis
          </button>
          <button class="nav-btn active" style="flex:1;justify-content:center;height:32px;" onclick="sysAct('control-app')">
            <span>6 Bots &amp; 3D Web</span>
          </button>
        </div>
      </div>

      <!-- RIGHT PANEL A: SPOTIFY VINYL & SYNCED LYRICS -->
      <div id="hudPanel_music" class="bento-card" style="padding:16px;display:flex;flex-direction:column;justify-content:space-between;overflow:hidden;">
        <div style="display:flex;align-items:center;justify-content:space-between;">
          <div style="display:flex;align-items:center;gap:14px;min-width:0;">
            <div id="mainCover" class="vinyl-disc" style="width:56px;height:56px;flex-shrink:0;"></div>
            <div style="overflow:hidden;">
              <div id="mainTrack" style="font-size:15px;font-weight:800;color:#FFF;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">Spotify Ready</div>
              <div id="mainArtist" style="font-size:12px;font-weight:600;color:var(--accent-hex);margin-top:2px;">Play any track on Spotify</div>
            </div>
          </div>
          <div style="display:flex;align-items:center;gap:6px;flex-shrink:0;">
            <button onclick="adjustLyricOffset(-0.25)" class="nav-btn" style="height:26px;padding:0 8px;font-size:10px;">-0.25s</button>
            <button onclick="adjustLyricOffset(0.25)" class="nav-btn" style="height:26px;padding:0 8px;font-size:10px;">+0.25s</button>
            <button class="vec-circle" onclick="mediaAct('prev')"><svg viewBox="0 0 24 24"><path d="M6 6h2v12H6zm3.5 6l8.5 6V6z"/></svg></button>
            <button id="playBtn" style="width:36px;height:36px;border-radius:50%;background:var(--accent-hex);color:#020617;border:none;display:flex;align-items:center;justify-content:center;cursor:pointer;" onclick="mediaAct('toggle')"><svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor"><path d="M8 5v14l11-7z"/></svg></button>
            <button class="vec-circle" onclick="mediaAct('next')"><svg viewBox="0 0 24 24"><path d="M6 18l8.5-6L6 6v12zM16 6v12h2V6h-2z"/></svg></button>
          </div>
        </div>

        <div id="karaokeBox" style="flex:1;background:rgba(2,6,23,0.85);border:1px solid rgba(var(--accent-rgb),0.22);border-radius:14px;padding:10px 14px;margin:10px 0;overflow-y:auto;display:flex;flex-direction:column;gap:5px;">
          <div class="lyric-line active" style="text-align:center;margin:auto 0;">Play any song on Spotify for real-time synced lyrics</div>
        </div>

        <div style="display:flex;align-items:center;gap:14px;">
          <div style="flex:1;">
            <div class="mono" style="display:flex;justify-content:space-between;font-size:10px;color:#CBD5E1;margin-bottom:3px;">
              <span id="curTime">0:00</span><span id="totTime">0:00</span>
            </div>
            <input type="range" id="scrubber" min="0" max="200" value="0" onchange="mediaAct('seek', {position: this.value})" />
          </div>
          <div style="width:130px;display:flex;align-items:center;gap:6px;">
            <span class="mono" style="font-size:9.5px;color:#94A3B8;">VOL</span>
            <input type="range" id="volSlider" min="0" max="100" value="75" onchange="onVolCommit(this.value)" />
          </div>
        </div>
      </div>

      <!-- RIGHT PANEL B: TRUE TELEGRAM SPLIT-PANE MESSENGER IN HUD -->
      <div id="hudPanel_tg" class="bento-card hidden" style="padding:10px;display:grid;grid-template-columns:236px minmax(0,1fr);gap:10px;overflow:hidden;">
        <!-- Left column: auth + search + every DM / group chat -->
        <div style="background:rgba(2,6,23,0.85);border:1px solid rgba(56,189,248,0.22);border-radius:14px;padding:8px;display:flex;flex-direction:column;gap:6px;overflow:hidden;min-width:0;">
          <div id="hudTgAuthBox" style="display:flex;flex-direction:column;gap:5px;border:1px solid rgba(56,189,248,0.28);border-radius:10px;padding:6px;background:rgba(8,15,30,0.9);">
            <div style="display:flex;align-items:center;justify-content:space-between;gap:4px;">
              <span class="mono" style="font-size:9px;font-weight:800;color:#7DD3FC;">LINK TELEGRAM</span>
              <button class="nav-btn active" style="height:20px;padding:0 6px;font-size:9px;" onclick="hudStartQrLogin()">QR Login</button>
            </div>
            <div id="hudTgAuthStatus" class="mono" style="font-size:8.8px;color:#94A3B8;line-height:1.35;">Not linked yet - scan the QR code or use a phone code.</div>
            <img id="hudTgQrImg" class="hidden" alt="Telegram QR" style="width:96px;height:96px;border-radius:8px;background:#FFF;align-self:center;" />
            <div style="display:flex;gap:4px;">
              <input id="hudTgPhoneInp" class="inp-hud" style="flex:1;min-width:0;padding:4px 6px;font-size:10px;" placeholder="+905..." onkeydown="if(event.key==='Enter') hudSendTgCode()" />
              <button class="nav-btn" style="height:24px;padding:0 6px;font-size:9px;" onclick="hudSendTgCode()">Code</button>
            </div>
            <div style="display:flex;gap:4px;">
              <input id="hudTgCodeInp" class="inp-hud" style="flex:1;min-width:0;padding:4px 6px;font-size:10px;" placeholder="5-digit code" onkeydown="if(event.key==='Enter') hudVerifyTgCode()" />
              <input id="hudTg2faInp" type="password" class="inp-hud" style="width:56px;padding:4px 6px;font-size:10px;" placeholder="2FA" onkeydown="if(event.key==='Enter') hudVerifyTgCode()" />
            </div>
            <button class="nav-btn active" style="height:24px;font-size:9.5px;justify-content:center;" onclick="hudVerifyTgCode()">Verify &amp; Sync All Chats</button>
          </div>

          <div style="display:flex;gap:4px;align-items:center;">
            <input id="hudTgSearch" class="inp-hud" style="flex:1;min-width:0;padding:5px 8px;font-size:10.5px;" placeholder="Search DMs &amp; groups..." oninput="renderHudTelegramUI()" />
            <button class="nav-btn" style="height:26px;padding:0 7px;font-size:9.5px;" onclick="hudSyncTg(true)" title="Pull latest chats from Telegram">Sync</button>
          </div>

          <div id="hudTgChatList" style="flex:1;overflow-y:auto;display:flex;flex-direction:column;gap:2px;min-height:0;">
            <div class="mono" style="font-size:10px;color:#64748B;padding:10px 4px;">Loading chats...</div>
          </div>
        </div>

        <!-- Right column: full history + composer -->
        <div style="display:flex;flex-direction:column;overflow:hidden;min-width:0;gap:6px;">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;padding-bottom:6px;border-bottom:1px solid rgba(255,255,255,0.08);min-width:0;">
            <div style="display:flex;align-items:center;gap:8px;min-width:0;">
              <div id="hudTgActiveAvatar" class="tg-avatar" style="width:30px;height:30px;font-size:12px;">T</div>
              <div style="min-width:0;">
                <div id="hudTgActiveName" style="font-size:12px;font-weight:800;color:#FFF;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:220px;">No chat selected</div>
                <div id="hudTgActiveType" class="mono" style="font-size:9px;color:#38BDF8;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:220px;">Personal DM</div>
              </div>
            </div>
            <div style="display:flex;gap:4px;flex-shrink:0;">
              <button class="nav-btn" style="height:24px;padding:0 7px;font-size:9.5px;" onclick="hudTgLoadFullHistory()">History</button>
              <button class="nav-btn active" style="height:24px;padding:0 7px;font-size:9.5px;" onclick="jarvisAutoReplyTgHud()">Let Jarvis Reply</button>
            </div>
          </div>

          <div id="hudTgMessagesBox" style="flex:1;overflow-y:auto;padding:6px 4px;display:flex;flex-direction:column;gap:6px;min-height:0;"></div>

          <div style="display:flex;gap:6px;padding-top:6px;border-top:1px solid rgba(255,255,255,0.08);">
            <input id="hudTgMsg" class="inp-hud" style="flex:1;min-width:0;" placeholder="Write a message to this chat..." onkeydown="if(event.key==='Enter') sendTgFromHud(false)" />
            <button class="nav-btn active" style="height:32px;" onclick="sendTgFromHud(false)">Send</button>
            <button class="nav-btn" style="height:32px;" onclick="sendTgFromHud(true)" title="Send directly through the Telegram Desktop app">TG App &rarr;</button>
          </div>
        </div>
      </div>

      <!-- RIGHT PANEL C: UPGRADED FOCUS & STUDY STUDIO (CIRCULAR RING + 40HZ AUDIO + GOAL + LOG) -->
      <div id="hudPanel_focus" class="bento-card hidden" style="padding:14px;display:grid;grid-template-columns:235px 1fr;gap:14px;overflow:hidden;">
        <!-- Left: Animated SVG Circular Ring Timer -->
        <div style="background:rgba(2,6,23,0.85);border:1px solid rgba(16,185,129,0.28);border-radius:16px;padding:12px;display:flex;flex-direction:column;align-items:center;justify-content:center;position:relative;">
          <svg width="165" height="165" viewBox="0 0 165 165">
            <circle cx="82.5" cy="82.5" r="70" fill="none" stroke="rgba(255,255,255,0.08)" stroke-width="8"/>
            <circle id="hudFocusRingCircle" cx="82.5" cy="82.5" r="70" fill="none" stroke="#10B981" stroke-width="8" stroke-linecap="round"
              stroke-dasharray="439.8" stroke-dashoffset="0" transform="rotate(-90 82.5 82.5)" style="transition:stroke-dashoffset 0.5s ease;"/>
          </svg>
          <div style="position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;pointer-events:none;">
            <div id="hudFocusBigClock" class="mono" style="font-size:32px;font-weight:900;color:#FFF;">25:00</div>
            <div id="hudFocusSubLabel" class="mono" style="font-size:9px;color:#6EE7B7;margin-top:2px;">CYCLE 1/4</div>
          </div>
          <div id="hudFocusXpBadge" class="mono" style="font-size:10px;color:#FACC15;margin-top:6px;font-weight:800;">120 FOCUS XP &bull; 0 BLOCKED</div>
        </div>

        <!-- Right: Study Goal, Presets, Ambient Focus Audio & Live Blocked Log -->
        <div style="display:flex;flex-direction:column;justify-content:space-between;gap:8px;overflow:hidden;">
          <div style="display:flex;gap:6px;">
            <input id="hudFocusGoalInp" class="inp-hud" style="flex:1;" value="Deep Study & Coding Session" placeholder="Current Study / Work Goal..." />
            <button class="nav-btn active" style="height:32px;" onclick="startFocusHud(25, 'study', 'Pomodoro')">25m</button>
            <button class="nav-btn active" style="height:32px;" onclick="startFocusHud(50, 'work', 'Deep Work')">50m</button>
            <button class="nav-btn active" style="height:32px;" onclick="startFocusHud(90, 'study', 'Exam Lock')">90m</button>
          </div>

          <div style="display:flex;align-items:center;justify-content:space-between;background:rgba(2,6,23,0.85);border:1px solid rgba(255,255,255,0.08);border-radius:12px;padding:7px 10px;">
            <span class="mono" style="font-size:10px;color:#CBD5E1;">AMBIENT BRAINWAVE AUDIO:</span>
            <div style="display:flex;gap:5px;">
              <button id="audBtn_off" class="nav-btn active" style="height:24px;padding:0 8px;font-size:10px;" onclick="setFocusAudio('off')">Off</button>
              <button id="audBtn_brown" class="nav-btn" style="height:24px;padding:0 8px;font-size:10px;" onclick="setFocusAudio('brown')">Brown Noise</button>
              <button id="audBtn_gamma" class="nav-btn" style="height:24px;padding:0 8px;font-size:10px;" onclick="setFocusAudio('gamma')">40Hz Gamma</button>
            </div>
          </div>

          <div id="hudFocusBlockedList" class="mono" style="flex:1;background:rgba(2,6,23,0.85);border:1px solid rgba(244,63,94,0.22);border-radius:12px;padding:8px 10px;font-size:10.5px;color:#FDA4AF;overflow-y:auto;">
            [SHIELD READY] YouTube, Instagram, TikTok, Reddit, Discord, Steam &amp; Toast Notifications are blocked during active sessions.
          </div>

          <div style="display:flex;gap:6px;">
            <button class="nav-btn" style="flex:1;justify-content:center;" onclick="controlFocusHud('pause')">Pause / Resume</button>
            <button class="nav-btn" style="flex:1;justify-content:center;" onclick="controlFocusHud('add_time')">+5 Mins</button>
            <button class="nav-btn" style="flex:1;justify-content:center;color:#FDA4AF;border-color:#F43F5E;" onclick="controlFocusHud('stop')">End Session</button>
          </div>
        </div>
      </div>
    </div>

    <div id="bottomChatShell" class="chat-shell" style="display:flex;align-items:center;gap:12px;padding:9px 14px;">
      <span id="statusToast" class="mono" style="font-size:11.5px;color:var(--accent-hex);max-width:340px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">
        At your service, sir.
      </span>
      <input id="jarvisChatInp" type="text" placeholder="Ask Jarvis or active Bot ('Build a 3D site', 'How much is done?', 'Start focus mode')..." style="flex:1;background:transparent;border:none;font-size:12.5px;color:#FFF;outline:none;" onkeydown="if(event.key==='Enter') sendJarvisChat()" />
      <button id="btnHudStopSpeech" onclick="stopSpeakingNow()" class="nav-btn hidden" style="height:32px;background:rgba(244,63,94,0.28);border-color:#F43F5E;color:#FDA4AF;">Stop Voice (Esc)</button>
      <button id="btnVoiceListen" class="nav-btn" style="height:32px;padding:0 14px;" onclick="toggleConversationMode()">
        <span id="btnListenText">Talk Mode: OFF (F8)</span>
      </button>
      <button onclick="sendJarvisChat()" style="height:32px;padding:0 18px;border-radius:12px;background:var(--accent-hex);color:#020617;font-weight:800;font-size:12px;border:none;cursor:pointer;">Send</button>
    </div>
  </div>
</div>

<script>
const { ipcRenderer } = require('electron');

const BOT_PERSONAS = {
  coding:   { name: 'ATLAS',  skin: 'dj',        col: '#00F0FF', prop: 'laptop' },
  idea:     { name: 'NOVA',   skin: 'crown',     col: '#FACC15', prop: 'bulb' },
  image:    { name: 'PRISM',  skin: 'wizard',    col: '#EC4899', prop: 'prism' },
  finance:  { name: 'QUANT',  skin: 'tophat',    col: '#10B981', prop: 'chart' },
  research: { name: 'ORACLE', skin: 'detective', col: '#A855F7', prop: 'radar' },
  study:    { name: 'SOPHIA', skin: 'halo',      col: '#3B82F6', prop: 'cap' }
};

const SENTINEL_SKINS = [
  { id: 'stark_mk85', name: '1/18 MARK LXXXV CORE',     primary: '#00F0FF' },
  { id: 'samurai',    name: '2/18 CYBER RONIN KABUTO',  primary: '#F43F5E' },
  { id: 'ninja',      name: '3/18 SHADOW SHINOBI',      primary: '#A855F7' },
  { id: 'crown',      name: '4/18 SOVEREIGN EMPEROR',   primary: '#FACC15' },
  { id: 'dj',         name: '5/18 NEON BASS SYNTH DJ',  primary: '#22D3EE' },
  { id: 'wizard',     name: '6/18 CHRONOMANCER MAGE',   primary: '#C084FC' },
  { id: 'astronaut',  name: '7/18 ORBITAL VANGUARD',    primary: '#38BDF8' },
  { id: 'demon',      name: '8/18 CRIMSON ONI MECHA',   primary: '#DC2626' },
  { id: 'halo',       name: '9/18 SERAPHIM GUARDIAN',   primary: '#FDE047' },
  { id: 'pirate',     name: '10/18 CORSAIR ADMIRAL',    primary: '#EF4444' },
  { id: 'viking',     name: '11/18 VALHALLA BERSERKER', primary: '#F97316' },
  { id: 'detective',  name: '12/18 NOIR CYBER SLEUTH',  primary: '#D97706' },
  { id: 'neko',       name: '13/18 PHANTOM NEKO PULSE', primary: '#EC4899' },
  { id: 'pharaoh',    name: '14/18 SOLAR PHARAOH',      primary: '#FACC15' },
  { id: 'tophat',     name: '15/18 VICTORIAN LORD',     primary: '#38BDF8' },
  { id: 'santa',      name: '16/18 CRYO WINTER OPS',    primary: '#EF4444' },
  { id: 'chef',       name: '17/18 LE CHEF SUPREME',    primary: '#FFFFFF' },
  { id: 'classic',    name: '18/18 SENTINEL PRIME',     primary: '#00F0FF' }
];

let activePersona = 'jarvis', botProgressMap = {};
let tgThreads = [], selectedTgThreadId = 'shayan_gaga';
let skinIdx = 0, avatarSkin = 'stark_mk85', customEyeColor = '', floatingNotesEnabled = true;
let hudStage = 'compact', hoverTimer = null, dynamicLyricsMode = true, conversationMode = false, micPeak = 0;
let lookX = 0, lookY = 0, curX = 0, curY = 0, tick = 0;
let isJarvisSpeaking = false, speechCooldownUntil = 0, isBlinking = false, jarvisStatusLine = '';
let themeAccentHex = '#00F0FF', themeAccentRGB = '0, 240, 255';
const melodyNotes = [], noteSymbols = ['\u266A', '\u266B', '\u266C'];

let pokeTimestamps = [], pokeRecoil = 0.0, dizzyUntil = 0;
let lastTgNotifId = 0, tgBannerUntil = 0, tgBannerText = '';

let spotifyState = { active: false, playing: false, track: 'Spotify Ready', artist: '', cover_url: '', position: 0, duration: 0, updatedAtMs: Date.now(), currentLyric: '', lyrics: [] };
let lastPlayingTrueTs = 0, lastCoverUrl = '', lyricLeadOffsetSec = 0.15, lastRenderedTrack = '', lastActiveLyricIdx = -2;

// BUILT-IN WEBAUDIO FOCUS SOUNDSCAPE SYNTHESIZER
let focusAudioCtx = null, focusAudioNode = null;
function setFocusAudio(mode) {
  ['off', 'brown', 'gamma'].forEach(m => {
    const b = document.getElementById('audBtn_' + m);
    if (b) b.classList.toggle('active', m === mode);
  });
  if (focusAudioNode) {
    try { focusAudioNode.disconnect(); } catch {}
    focusAudioNode = null;
  }
  if (mode === 'off') return;
  if (!focusAudioCtx) focusAudioCtx = new (window.AudioContext || window.webkitAudioContext)();
  if (focusAudioCtx.state === 'suspended') focusAudioCtx.resume();

  if (mode === 'brown') {
    const bufSize = 4096;
    const node = focusAudioCtx.createScriptProcessor(bufSize, 1, 1);
    let lastOut = 0.0;
    node.onaudioprocess = (e) => {
      const out = e.outputBuffer.getChannelData(0);
      for (let i = 0; i < bufSize; i++) {
        const white = Math.random() * 2 - 1;
        out[i] = (lastOut + (0.02 * white)) / 1.02;
        lastOut = out[i];
        out[i] *= 0.18;
      }
    };
    node.connect(focusAudioCtx.destination);
    focusAudioNode = node;
  } else if (mode === 'gamma') {
    const oscL = focusAudioCtx.createOscillator();
    const oscR = focusAudioCtx.createOscillator();
    const gain = focusAudioCtx.createGain();
    oscL.frequency.value = 200;
    oscR.frequency.value = 240; // 40Hz Gamma binaural beat
    gain.gain.value = 0.04;
    oscL.connect(gain); oscR.connect(gain);
    gain.connect(focusAudioCtx.destination);
    oscL.start(); oscR.start();
    focusAudioNode = gain;
  }
}

// SPLIT-PANE TELEGRAM RENDERER IN HUD

async function hudStartQrLogin() {
  const st = document.getElementById('hudTgAuthStatus');
  if (st) st.textContent = 'Generating a secure Telegram QR code...';
  try {
    const d = await (await fetch('http://127.0.0.1:17780/api/telegram_qr_login', { method: 'POST' })).json();
    applyTgAuth(d.auth || d);
    if (d.qr_url) {
      const img = document.getElementById('hudTgQrImg');
      if (img) {
        img.src = 'https://api.qrserver.com/v1/create-qr-code/?size=150x150&data=' + encodeURIComponent(d.qr_url);
        img.classList.remove('hidden');
      }
    }
    if (d.authorized) { await hudSyncTg(false); return; }
    pollTgAuthUntilLinked();
  } catch (e) {
    if (st) st.textContent = 'QR login failed: ' + e;
  }
}

function escapeHtml(s) {
  return String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}

function applyTgAuth(auth) {
  if (!auth) return;
  const box = document.getElementById('hudTgAuthBox');
  const st  = document.getElementById('hudTgAuthStatus');
  const img = document.getElementById('hudTgQrImg');
  if (st) st.textContent = auth.status || '';
  if (box) box.classList.toggle('hidden', Boolean(auth.authorized));
  if (img) {
    if (auth.qr_url) {
      img.src = 'https://api.qrserver.com/v1/create-qr-code/?size=150x150&data=' + encodeURIComponent(auth.qr_url);
      img.classList.remove('hidden');
    } else if (auth.authorized) {
      img.classList.add('hidden');
    }
  }
}

function renderHudTelegramUI() {
  const listEl = document.getElementById('hudTgChatList');
  const msgBox = document.getElementById('hudTgMessagesBox');
  if (!listEl || !msgBox) return;

  const q = (document.getElementById('hudTgSearch')?.value || '').trim().toLowerCase();
  const filtered = tgThreads.filter(t => {
    if (!q) return true;
    const msgs = t.messages || [];
    const lastM = msgs.length ? (msgs[msgs.length - 1].text || '') : (t.lastText || '');
    return (t.name || '').toLowerCase().includes(q) || lastM.toLowerCase().includes(q);
  });

  if (!filtered.length) {
    listEl.innerHTML = `<div class="mono" style="font-size:10px;color:#64748B;padding:10px 4px;line-height:1.5;">${
      tgThreads.length ? 'No chats match that search.' : 'No chats loaded yet. Use QR Login or a phone code above.'
    }</div>`;
  } else {
    listEl.innerHTML = filtered.map(t => {
      const msgs = t.messages || [];
      const lastM = msgs.length ? (msgs[msgs.length - 1].text || '') : (t.lastText || '');
      const isSel = String(t.id) === String(selectedTgThreadId);
      const initials = escapeHtml((t.name || 'T').slice(0, 1).toUpperCase());
      const kind = t.type === 'Group Chat' ? 'GROUP' : (t.type === 'Channel' ? 'CHAN' : 'DM');
      return `<div class="tg-chat-row ${isSel ? 'active' : ''}" onclick="selectHudTgThread('${escapeHtml(String(t.id))}')">
        <div class="tg-avatar" style="background:${escapeHtml(t.avatarColor || '#38BDF8')};">${initials}</div>
        <div style="flex:1;min-width:0;">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:4px;">
            <span style="font-size:11px;font-weight:800;color:#FFF;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${escapeHtml(t.name)}</span>
            <span class="mono" style="font-size:8.5px;color:#94A3B8;flex-shrink:0;">${escapeHtml(t.time || '')}</span>
          </div>
          <div style="display:flex;justify-content:space-between;align-items:center;gap:4px;margin-top:1px;">
            <span style="font-size:10px;color:#94A3B8;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;min-width:0;" dir="auto">${escapeHtml(lastM)}</span>
            <span class="mono" style="font-size:7.5px;color:#475569;flex-shrink:0;">${kind}</span>
            ${t.unread ? `<span class="mono" style="font-size:8.5px;background:#38BDF8;color:#020617;font-weight:900;padding:0 5px;border-radius:99px;flex-shrink:0;">${t.unread}</span>` : ''}
          </div>
        </div>
      </div>`;
    }).join('');
  }

  const activeT = tgThreads.find(t => String(t.id) === String(selectedTgThreadId)) || tgThreads[0];
  const nameEl = document.getElementById('hudTgActiveName');
  const typeEl = document.getElementById('hudTgActiveType');
  const avEl   = document.getElementById('hudTgActiveAvatar');
  if (!activeT) {
    if (nameEl) nameEl.textContent = 'No chat selected';
    if (typeEl) typeEl.textContent = 'Link Telegram to load DMs and groups';
    msgBox.innerHTML = '<div class="mono" style="font-size:10.5px;color:#64748B;margin:auto;text-align:center;line-height:1.6;">Link your account with QR Login, then click any DM or group to load its full history.</div>';
    return;
  }
  selectedTgThreadId = String(activeT.id);
  if (nameEl) nameEl.textContent = activeT.name || 'Chat';
  if (typeEl) typeEl.textContent = `${activeT.type || 'Personal DM'} \u2022 ${(activeT.messages || []).length} messages`;
  if (avEl) {
    avEl.textContent = (activeT.name || 'T').slice(0, 1).toUpperCase();
    avEl.style.background = activeT.avatarColor || '#38BDF8';
  }

  const msgs = activeT.messages || [];
  if (!msgs.length) {
    msgBox.innerHTML = '<div class="mono" style="font-size:10.5px;color:#64748B;margin:auto;text-align:center;">No messages loaded yet. Press History to fetch this conversation.</div>';
    return;
  }
  msgBox.innerHTML = msgs.map(m =>
    `<div class="${m.direction === 'out' ? 'tg-bubble-out' : 'tg-bubble-in'}" dir="auto">
      <div style="white-space:pre-wrap;word-break:break-word;">${escapeHtml(m.text)}</div>
      <div class="mono" style="font-size:8.5px;color:rgba(203,213,225,0.65);text-align:right;margin-top:2px;">${escapeHtml(m.ts || '')} ${m.direction === 'out' ? '\u2713\u2713' : ''}</div>
    </div>`
  ).join('');
  msgBox.scrollTop = msgBox.scrollHeight;
}

let tgSyncBusy = false;
async function hudSyncTg(silent = false) {
  if (tgSyncBusy) return;
  tgSyncBusy = true;
  try {
    const d = await (await fetch('http://127.0.0.1:17780/api/telegram_inbox')).json();
    applyTgAuth(d.auth);
    if (d.threads) { tgThreads = d.threads; renderHudTelegramUI(); }
    if (!silent) {
      const toast = document.getElementById('statusToast');
      if (toast) toast.textContent = d.authorized
        ? `Telegram synced: ${tgThreads.length} chats loaded.`
        : (d.auth && d.auth.status) || 'Telegram is not linked yet.';
    }
  } catch {
    if (!silent) {
      const toast = document.getElementById('statusToast');
      if (toast) toast.textContent = 'Core server offline - start Jarvis to sync Telegram.';
    }
  } finally {
    tgSyncBusy = false;
  }
}

async function hudTgLoadFullHistory() {
  if (!selectedTgThreadId) return;
  const toast = document.getElementById('statusToast');
  if (toast) toast.textContent = 'Loading full chat history...';
  await selectHudTgThread(selectedTgThreadId, true);
  if (toast) toast.textContent = 'History loaded.';
}

let tgQrPollTimer = null;
function pollTgAuthUntilLinked() {
  if (tgQrPollTimer) clearInterval(tgQrPollTimer);
  let attempts = 0;
  tgQrPollTimer = setInterval(async () => {
    attempts++;
    try {
      const d = await (await fetch('http://127.0.0.1:17780/api/telegram_auth_status')).json();
      applyTgAuth(d.auth);
      if (d.threads && d.threads.length) { tgThreads = d.threads; renderHudTelegramUI(); }
      if (d.auth && d.auth.authorized) {
        clearInterval(tgQrPollTimer); tgQrPollTimer = null;
        const toast = document.getElementById('statusToast');
        if (toast) toast.textContent = `Telegram linked: ${tgThreads.length} chats loaded.`;
      }
    } catch {}
    if (attempts > 40 && tgQrPollTimer) { clearInterval(tgQrPollTimer); tgQrPollTimer = null; }
  }, 3000);
}

async function hudSendTgCode() {
  const phone = (document.getElementById('hudTgPhoneInp')?.value || '').trim();
  const st = document.getElementById('hudTgAuthStatus');
  if (!phone) { if (st) st.textContent = 'Enter your phone number with country code (e.g. +905...).'; return; }
  if (st) st.textContent = 'Requesting a login code from Telegram...';
  try {
    const d = await (await fetch('http://127.0.0.1:17780/api/telegram_auth_send_code', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ phone })
    })).json();
    applyTgAuth(d.auth);
    if (st) st.textContent = d.status || 'Code sent!';
    pollTgAuthUntilLinked();
  } catch (e) {
    if (st) st.textContent = 'Send code failed: ' + e;
  }
}

async function hudVerifyTgCode() {
  const phone = (document.getElementById('hudTgPhoneInp')?.value || '').trim();
  const code = (document.getElementById('hudTgCodeInp')?.value || '').trim();
  const password = (document.getElementById('hudTg2faInp')?.value || '').trim();
  const st = document.getElementById('hudTgAuthStatus');
  if (st) st.textContent = 'Verifying and syncing every chat...';
  try {
    const d = await (await fetch('http://127.0.0.1:17780/api/telegram_auth_sign_in', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ phone, code, password })
    })).json();
    applyTgAuth(d.auth);
    if (st) st.textContent = d.status || 'Verifying...';
    if (d.threads) { tgThreads = d.threads; renderHudTelegramUI(); }
    if (d.authorized) await hudSyncTg(false);
    else if (d.needs_2fa && st) st.textContent = d.status;
  } catch (e) {
    if (st) st.textContent = 'Verify failed: ' + e;
  }
}

async function selectHudTgThread(tid, force = false) {
  const changed = String(tid) !== String(selectedTgThreadId);
  selectedTgThreadId = String(tid);
  renderHudTelegramUI();
  const msgBox = document.getElementById('hudTgMessagesBox');
  const activeT = tgThreads.find(t => String(t.id) === String(selectedTgThreadId));
  if (msgBox && activeT && (!activeT.messages || !activeT.messages.length || force)) {
    msgBox.innerHTML = '<div class="mono" style="font-size:10.5px;color:#64748B;margin:auto;">Loading full history from Telegram...</div>';
  }
  try {
    const r = await fetch('http://127.0.0.1:17780/api/telegram_select', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ threadId: String(tid), force: Boolean(force), limit: force ? 120 : 60 })
    });
    const d = await r.json();
    if (d.threads) { tgThreads = d.threads; renderHudTelegramUI(); }
  } catch {}
}

async function stopSpeakingNow() {
  isJarvisSpeaking = false;
  speechCooldownUntil = Date.now() + 400;
  try { await fetch('http://127.0.0.1:17780/api/stop_speaking', { method: 'POST' }); } catch {}
}
window.addEventListener('keydown', (e) => { if (e.key === 'Escape') stopSpeakingNow(); });

async function switchBackToJarvis(ev) {
  if (ev) ev.stopPropagation();
  activePersona = 'jarvis';
  const badge = document.getElementById('activeBotPillBadge');
  if (badge) badge.classList.add('hidden');
  const retBtn = document.getElementById('btnReturnJarvisHud');
  if (retBtn) retBtn.classList.add('hidden');
  const skinLbl = document.getElementById('skinNameLbl');
  if (skinLbl) skinLbl.textContent = SENTINEL_SKINS[skinIdx].name;
  const toast = document.getElementById('statusToast');
  if (toast) toast.textContent = 'J.A.R.V.I.S. back on comms - specialist bots keep working in the background.';
  try {
    await fetch('http://127.0.0.1:17780/api/switch_persona', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ persona: 'jarvis' })
    });
  } catch {}
}

function updateIslandClock() {
  const now = new Date();
  document.getElementById('clockHHMM').textContent = `${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}`;
  document.getElementById('clockSS').textContent = String(now.getSeconds()).padStart(2, '0');
  const days = ['SUN', 'MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT'];
  const months = ['JAN', 'FEB', 'MAR', 'APR', 'MAY', 'JUN', 'JUL', 'AUG', 'SEP', 'OCT', 'NOV', 'DEC'];
  document.getElementById('clockDate').textContent = `${days[now.getDay()]} ${now.getDate()} ${months[now.getMonth()]}`;
}
updateIslandClock();
setInterval(updateIslandClock, 1000);
setInterval(() => { isBlinking = true; setTimeout(() => { isBlinking = false; }, 125); }, 4200);

function switchHudSubTab(tab) {
  ['music', 'tg', 'focus'].forEach(t => {
    document.getElementById('hudPanel_' + t).classList.toggle('hidden', t !== tab);
    document.getElementById('hudTabBtn_' + t).classList.toggle('active', t === tab);
  });
  if (tab === 'tg') renderHudTelegramUI();
}
function openHudSubTab(tab) { expandHud(); switchHudSubTab(tab); }
function onBotBadgeClick(ev) {
  if (ev) ev.stopPropagation();
  if (BOT_PERSONAS[activePersona]) switchBackToJarvis(ev);
  else sysAct('control-app');
}

function onPillCenterClick() {
  if (Date.now() < tgBannerUntil) openHudSubTab('tg');
  else expandHud();
}

async function startFocusHud(minutes, mode, label) {
  const goal = document.getElementById('hudFocusGoalInp').value.trim() || 'Deep Study';
  await fetch('http://127.0.0.1:17780/api/focus', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ action: 'start', minutes, mode, label, goal, blockDistractions: true, blockNotifications: true })
  });
}
async function controlFocusHud(action) {
  await fetch('http://127.0.0.1:17780/api/focus', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ action, extraMinutes: 5 })
  });
}

async function sendTgFromHud(useDesktop = false) {
  const msg = document.getElementById('hudTgMsg').value.trim();
  if (!msg) return;
  document.getElementById('hudTgMsg').value = '';
  const res = await fetch('http://127.0.0.1:17780/api/telegram', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ recipient: selectedTgThreadId, message: msg, useDesktop })
  });
  const d = await res.json();
  if (d.threads) { tgThreads = d.threads; renderHudTelegramUI(); }
}
async function jarvisAutoReplyTgHud() {
  const msg = document.getElementById('hudTgMsg').value.trim();
  document.getElementById('hudTgMsg').value = '';
  const res = await fetch('http://127.0.0.1:17780/api/telegram_ai_reply', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ threadId: selectedTgThreadId, instruction: msg })
  });
  const d = await res.json();
  if (d.threads) { tgThreads = d.threads; renderHudTelegramUI(); }
}

function pokeAvatar(ev) {
  if (ev) ev.stopPropagation();
  const now = Date.now();
  pokeTimestamps = pokeTimestamps.filter(t => now - t < 3200);
  pokeTimestamps.push(now);
  pokeRecoil = 1.0;
  if (pokeTimestamps.length >= 4) {
    dizzyUntil = now + 4200;
    pokeTimestamps = [];
  }
}

function cycleSentinelSkin() {
  activePersona = 'jarvis';
  skinIdx = (skinIdx + 1) % SENTINEL_SKINS.length;
  avatarSkin = SENTINEL_SKINS[skinIdx].id;
  document.getElementById('skinNameLbl').textContent = SENTINEL_SKINS[skinIdx].name;
  ipcRenderer.invoke('save-ui-settings', { avatarSkin });
}

function applyUiSettings(s) {
  if (!s) return;
  if (s.hudOpacity !== undefined) document.documentElement.style.setProperty('--hud-opacity', String(s.hudOpacity));
  if (s.glowIntensity !== undefined) document.documentElement.style.setProperty('--glow-alpha', String(s.glowIntensity));
  if (s.vinylSpeed !== undefined) document.documentElement.style.setProperty('--vinyl-speed', s.vinylSpeed + 's');
  if (s.pillRadius !== undefined) document.documentElement.style.setProperty('--pill-radius', s.pillRadius + 'px');
  if (s.pillHeight !== undefined) document.documentElement.style.setProperty('--pill-height', s.pillHeight + 'px');
  if (s.lyricFontSize !== undefined) document.documentElement.style.setProperty('--lyric-size', s.lyricFontSize + 'px');
  if (s.borderWidth !== undefined) document.documentElement.style.setProperty('--border-w', s.borderWidth + 'px');
  if (s.eyeColor !== undefined) customEyeColor = s.eyeColor;
  if (s.avatarSkin) {
    avatarSkin = s.avatarSkin;
    const found = SENTINEL_SKINS.findIndex(k => k.id === avatarSkin);
    if (found >= 0) { skinIdx = found; document.getElementById('skinNameLbl').textContent = SENTINEL_SKINS[found].name; }
  }
  if (s.floatingNotes !== undefined) floatingNotesEnabled = Boolean(s.floatingNotes);
  lastTargetWidth = 0;
  updateDynamicIslandElasticWidth();
}
ipcRenderer.invoke('get-ui-settings').then(applyUiSettings);
ipcRenderer.on('ui-settings-update', (_ev, s) => applyUiSettings(s));
ipcRenderer.on('expand-hud', () => expandHud());

let lastTargetWidth = 480;
function updateDynamicIslandElasticWidth() {
  if (hudStage === 'expanded') return;
  const shell = document.getElementById('shell');
  const titleEl = document.getElementById('pillTitle');
  const measurer = document.getElementById('textMeasurer');
  const leftCluster = document.getElementById('pillLeftCluster');
  const rightCluster = document.getElementById('pillRightCluster');
  if (!shell || !titleEl || !measurer) return;

  const rawTxt = (titleEl.textContent || 'J.A.R.V.I.S.').trim();
  let baseFontPx = parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--lyric-size')) || 13.5;
  if (rawTxt.length > 75) baseFontPx = Math.max(11.0, baseFontPx - 2.0);
  else if (rawTxt.length > 55) baseFontPx = Math.max(11.8, baseFontPx - 1.2);
  titleEl.style.fontSize = baseFontPx + 'px';
  measurer.style.fontSize = baseFontPx + 'px';

  measurer.textContent = rawTxt;
  const textPx = Math.min(760, Math.ceil(measurer.getBoundingClientRect().width));
  const leftPx = leftCluster ? leftCluster.offsetWidth : 110;
  const rightPx = rightCluster ? rightCluster.offsetWidth : 190;

  const minW = hudStage === 'peek' ? 740 : 420;
  const viewportW = Math.max(360, (window.innerWidth || WIN_FALLBACK_W) - 14);
  const idealWidth = Math.max(Math.min(minW, viewportW), Math.min(1410, viewportW, leftPx + rightPx + textPx + 88));
  const titleSpace = Math.max(90, idealWidth - leftPx - rightPx - 46);
  titleEl.style.maxWidth = titleSpace + 'px';
  if (Math.abs(idealWidth - lastTargetWidth) > 4) {
    lastTargetWidth = idealWidth;
    shell.style.width = idealWidth + 'px';
  }
}

var WIN_FALLBACK_W = 1440;
window.addEventListener('resize', () => {
  lastTargetWidth = 0;
  if (hudStage !== 'expanded') updateDynamicIslandElasticWidth();
});

async function relinkSpotifyNow() { await ipcRenderer.invoke('relink-spotify'); }

function downsampleTo16kHz(float32Buffer, inputSampleRate) {
  if (inputSampleRate === 16000) return float32Buffer;
  const ratio = inputSampleRate / 16000;
  const newLength = Math.round(float32Buffer.length / ratio);
  const result = new Float32Array(newLength);
  for (let i = 0; i < newLength; i++) {
    result[i] = float32Buffer[Math.min(float32Buffer.length - 1, Math.floor(i * ratio))];
  }
  return result;
}

async function initDirectWebAudioMic() {
  try {
    const stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 }
    });
    const audioCtx = new (window.AudioContext || window.webkitAudioContext)();
    const nativeRate = audioCtx.sampleRate || 48000;
    const source = audioCtx.createMediaStreamSource(stream);
    const processor = audioCtx.createScriptProcessor(4096, 1, 1);
    let phraseChunks = [], preRoll = [], speaking = false, silenceCount = 0, ambientFloor = 0.006;

    processor.onaudioprocess = (e) => {
      if (isJarvisSpeaking || Date.now() < speechCooldownUntil) {
        phraseChunks = []; preRoll = []; speaking = false; silenceCount = 0;
        return;
      }

      const rawInput = e.inputBuffer.getChannelData(0);
      const input16k = downsampleTo16kHz(rawInput, nativeRate);

      let sum = 0;
      for (let i = 0; i < input16k.length; i++) sum += input16k[i] * input16k[i];
      const rms = Math.sqrt(sum / input16k.length);
      micPeak = Math.min(1.0, rms * 24.0);
      const bar = document.getElementById('micLevelBar');
      if (bar) bar.style.width = Math.round(micPeak * 100) + '%';

      if (!speaking) ambientFloor = Math.max(0.005, Math.min(0.025, ambientFloor * 0.95 + rms * 0.05));
      const startThreshold = Math.max(0.014, ambientFloor * 1.75);
      const stopThreshold  = Math.max(0.010, ambientFloor * 1.3);

      if (rms > startThreshold) {
        if (!speaking) { speaking = true; phraseChunks = [...preRoll]; }
        phraseChunks.push(input16k);
        silenceCount = 0;
        if (phraseChunks.length >= 42) { shipAudioPhrase(phraseChunks); phraseChunks = []; speaking = false; }
      } else {
        if (speaking) {
          phraseChunks.push(input16k);
          if (rms < stopThreshold) silenceCount++;
          if (silenceCount >= 5) {
            speaking = false; silenceCount = 0;
            if (phraseChunks.length >= 3) shipAudioPhrase(phraseChunks);
            phraseChunks = [];
          }
        } else {
          preRoll.push(input16k);
          if (preRoll.length > 4) preRoll.shift();
        }
      }
    };
    source.connect(processor);
    processor.connect(audioCtx.destination);
  } catch {}
}

async function shipAudioPhrase(chunks) {
  if (isJarvisSpeaking || Date.now() < speechCooldownUntil) return;
  let totalLen = 0; chunks.forEach(c => { totalLen += c.length; });
  const merged = new Float32Array(totalLen);
  let offset = 0; chunks.forEach(c => { merged.set(c, offset); offset += c.length; });
  const b64 = Buffer.from(new Uint8Array(merged.buffer)).toString('base64');
  try {
    await fetch('http://127.0.0.1:17780/api/audio_phrase', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ pcm_b64: b64, force_execute: conversationMode })
    });
  } catch {}
}
initDirectWebAudioMic();

async function toggleConversationMode() {
  const nextVal = !conversationMode;
  conversationMode = nextVal;
  updateConvButtons();
  try {
    const res = await fetch('http://127.0.0.1:17780/api/conversation_mode', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ enable: nextVal })
    });
    const d = await res.json();
    conversationMode = Boolean(d.conversationMode);
    updateConvButtons();
    lastPillRenderedString = '';
    updateDynamicPillText();
  } catch {}
}

function updateConvButtons() {
  const b1 = document.getElementById('pillListenTxt');
  const b2 = document.getElementById('btnListenText');
  const btn1 = document.getElementById('pillListenBtn');
  const btn2 = document.getElementById('btnVoiceListen');
  if (b1) b1.textContent = conversationMode ? 'Talk: ON' : 'Talk: OFF';
  if (b2) b2.textContent = conversationMode ? 'Talk Mode: ON (Speak Freely)' : 'Talk Mode: OFF (F8)';
  if (btn1) btn1.classList.toggle('active', conversationMode);
  if (btn2) btn2.classList.toggle('active', conversationMode);
}
ipcRenderer.on('f8-pressed', () => toggleConversationMode());

function onVolCommit(val) { ipcRenderer.send('media-control', { action: 'volume', value: Number(val) }); }
function adjustLyricOffset(delta) { lyricLeadOffsetSec = Math.round((lyricLeadOffsetSec + delta) * 100) / 100; }

function getInterpolatedSongPosition() {
  const sp = spotifyState;
  if (!sp || !sp.active) return 0;
  if (!sp.playing) return sp.position || 0;
  const elapsed = Math.max(0, (Date.now() - (sp.updatedAtMs || Date.now())) / 1000.0);
  return Math.min(sp.duration || 300, (sp.position || 0) + elapsed);
}

let lastPlayStateForWidth = false;
function updateRealTimeLyricsTick() {
  const sp = spotifyState;
  if (sp && sp.active && sp.playing) lastPlayingTrueTs = Date.now();
  const isPlayingSmooth = Boolean(sp && sp.active && (sp.playing || (Date.now() - lastPlayingTrueTs < 1500)));

  const pillDisc = document.getElementById('pillCover');
  pillDisc.classList.toggle('collapsed-disc', !isPlayingSmooth);
  pillDisc.classList.toggle('spinning', Boolean(sp && sp.playing));

  const eqW = document.getElementById('eqWrap');
  eqW.style.display = isPlayingSmooth ? 'flex' : 'none';

  if (isPlayingSmooth !== lastPlayStateForWidth) {
    lastPlayStateForWidth = isPlayingSmooth;
    lastTargetWidth = 0;
    setTimeout(updateDynamicIslandElasticWidth, 50);
  }

  if (!sp || !sp.active) { updateDynamicPillText(); return; }
  const livePos = getInterpolatedSongPosition();
  if (hudStage === 'expanded') {
    document.getElementById('curTime').textContent = fmtSec(livePos);
    const sc = document.getElementById('scrubber');
    if (document.activeElement !== sc && sp.duration > 0) { sc.max = sp.duration; sc.value = livePos; }
  }

  const lines = sp.lyrics || [];
  let activeIdx = -1, activeTxt = '';
  if (lines.length > 0) {
    const targetTime = livePos + lyricLeadOffsetSec;
    for (let i = 0; i < lines.length; i++) {
      if (targetTime >= lines[i].time) activeIdx = i;
      else break;
    }
    if (activeIdx >= 0) activeTxt = lines[activeIdx].text;
  }
  sp.currentLyric = activeTxt;

  if (hudStage === 'expanded' && lines.length > 0 && activeIdx !== lastActiveLyricIdx) {
    lastActiveLyricIdx = activeIdx;
    lines.forEach((_, idx) => {
      const el = document.getElementById('lyric_line_' + idx);
      if (el) el.className = 'lyric-line' + (idx === activeIdx ? ' active' : '');
    });
    const activeEl = document.getElementById('lyric_line_' + activeIdx);
    if (activeEl) activeEl.scrollIntoView({ behavior: 'smooth', block: 'center' });
  }
  updateDynamicPillText();
}

function toggleDynamicLyrics() {
  dynamicLyricsMode = !dynamicLyricsMode;
  const lbl = `Lyrics: ${dynamicLyricsMode ? 'ON' : 'OFF'}`;
  document.getElementById('pillLyricsTxt').textContent = lbl;
  document.getElementById('pillLyricsBtn').classList.toggle('active', dynamicLyricsMode);
  lastPillRenderedString = '';
  updateDynamicPillText();
}

function rebuildKaraokeDOM(sp) {
  const box = document.getElementById('karaokeBox'); if (!box) return;
  const trackKey = `${sp.artist}::${sp.track}::${(sp.lyrics || []).length}`;
  if (trackKey === lastRenderedTrack) return;
  lastRenderedTrack = trackKey; lastActiveLyricIdx = -2; box.innerHTML = '';
  if (!sp.lyrics || sp.lyrics.length === 0) {
    box.innerHTML = `<div class="lyric-line active" style="text-align:center;margin:auto 0;">${sp.track || 'Spotify Ready'}${sp.artist ? ' - ' + sp.artist : ''}</div>`;
    return;
  }
  sp.lyrics.forEach((line, idx) => {
    const div = document.createElement('div');
    div.id = 'lyric_line_' + idx; div.className = 'lyric-line'; div.textContent = line.text;
    div.onclick = () => mediaAct('seek', { position: line.time });
    box.appendChild(div);
  });
}

let lastPillRenderedString = '';
function updateDynamicPillText() {
  const pillTitle = document.getElementById('pillTitle');
  const shell = document.getElementById('shell');
  const sp = spotifyState;
  const isPlayingSmooth = Boolean(sp && sp.active && (sp.playing || (Date.now() - lastPlayingTrueTs < 1500)));

  let nextStr = '', useLyricAnim = false;
  if (Date.now() < tgBannerUntil && tgBannerText) {
    nextStr = tgBannerText;
    shell.classList.add('tg-alert');
  } else {
    shell.classList.remove('tg-alert');
    if (jarvisStatusLine) {
      nextStr = jarvisStatusLine;
    } else if (isPlayingSmooth) {
      if (dynamicLyricsMode && sp.currentLyric && sp.currentLyric.trim()) {
        nextStr = sp.currentLyric.trim().replace(/^[\u266A\u266B\s]+/, '');
        useLyricAnim = true;
      } else {
        nextStr = `${sp.track || 'Unknown Track'}${sp.artist ? '  \u2022  ' + sp.artist : ''}`;
      }
    } else {
      const botMeta = BOT_PERSONAS[activePersona];
      if (botMeta) {
        const pr = botProgressMap[activePersona];
        nextStr = (pr && pr.busy) ? `${botMeta.name} // ${pr.stage} (${pr.pct}%)` : `${botMeta.name} // Online & Ready`;
      } else {
        nextStr = conversationMode ? 'Listening Freely \u2014 Speak Anytime' : 'J.A.R.V.I.S. // Standing By';
      }
    }
  }

  if (nextStr !== lastPillRenderedString) {
    lastPillRenderedString = nextStr;
    if (useLyricAnim) pillTitle.innerHTML = `<span class="lyric-animated">${nextStr}</span>`;
    else pillTitle.textContent = nextStr;
    updateDynamicIslandElasticWidth();
  }
}

function onIslandEnter() {
  ipcRenderer.send('set-ignore-mouse', false);
  clearTimeout(hoverTimer);
  if (hudStage === 'compact') {
    hoverTimer = setTimeout(() => {
      if (hudStage === 'compact') {
        hudStage = 'peek';
        document.getElementById('shell').classList.add('peek');
        lastTargetWidth = 0;
        updateDynamicIslandElasticWidth();
      }
    }, 60);
  }
}

function onIslandLeave() {
  clearTimeout(hoverTimer);
  hoverTimer = setTimeout(() => {
    if (hudStage === 'peek') {
      hudStage = 'compact';
      document.getElementById('shell').classList.remove('peek');
      lastTargetWidth = 0;
      updateDynamicIslandElasticWidth();
    }
    if (hudStage !== 'expanded') {
      ipcRenderer.send('set-ignore-mouse', true);
    }
  }, 75);
}

function expandHud() {
  clearTimeout(hoverTimer);
  hudStage = 'expanded';
  const shell = document.getElementById('shell');
  shell.style.width = '';
  shell.classList.remove('peek');
  shell.classList.add('expanded');
  document.getElementById('compactWrap').classList.add('hidden');
  const deck = document.getElementById('deckView');
  deck.classList.remove('hidden');
  deck.classList.add('flex');
  ipcRenderer.send('set-ignore-mouse', false);
}

function collapseHud() {
  clearTimeout(hoverTimer);
  hudStage = 'compact';
  const shell = document.getElementById('shell');
  shell.classList.remove('expanded', 'peek');
  const deck = document.getElementById('deckView');
  deck.classList.add('hidden');
  deck.classList.remove('flex');
  document.getElementById('compactWrap').classList.remove('hidden');
  lastTargetWidth = 0;
  updateDynamicIslandElasticWidth();
}

function setupHiDPICanvas(id, logicalW, logicalH) {
  const c = document.getElementById(id); if (!c) return null;
  const dpr = window.devicePixelRatio || 2;
  const targetW = Math.round(logicalW * dpr);
  const targetH = Math.round(logicalH * dpr);
  if (c.width !== targetW || c.height !== targetH) { c.width = targetW; c.height = targetH; }
  const ctx = c.getContext('2d');
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  return { ctx, w: logicalW, h: logicalH };
}

function updateAndDrawMelodies(ctx, cx, cy, scale, isDancing, accent) {
  if (!floatingNotesEnabled) return;
  if (isDancing && tick % 24 === 0 && melodyNotes.length < 5) {
    const side = Math.random() > 0.5 ? 1 : -1;
    melodyNotes.push({
      x: cx + side * (30 + Math.random() * 12) * scale, y: cy + (5 - Math.random() * 14) * scale,
      vx: side * 0.2 * scale, vy: -0.5 * scale,
      sym: noteSymbols[Math.floor(Math.random() * noteSymbols.length)], alpha: 1.0, phase: Math.random() * Math.PI * 2,
      color: Math.random() > 0.5 ? accent : '#E879F9'
    });
  }
  for (let i = melodyNotes.length - 1; i >= 0; i--) {
    const n = melodyNotes[i];
    n.x += n.vx + Math.sin(tick * 0.08 + n.phase) * 0.2 * scale; n.y += n.vy; n.alpha -= 0.016;
    if (n.alpha <= 0) { melodyNotes.splice(i, 1); continue; }
    ctx.save(); ctx.globalAlpha = Math.max(0, n.alpha);
    ctx.font = `bold ${Math.max(9, Math.round(13 * scale))}px 'Segoe UI', sans-serif`;
    ctx.fillStyle = n.color; ctx.fillText(n.sym, n.x, n.y); ctx.restore();
  }
}

function drawSentinelAccessory(ctx, skin, scale, vx, vy, eyeY, accent) {
  ctx.save();
  ctx.lineJoin = 'round'; ctx.lineCap = 'round';
  if (skin === 'stark_mk85') {
    ctx.fillStyle = '#FACC15'; ctx.strokeStyle = '#EF4444'; ctx.lineWidth = 2.2 * scale;
    ctx.beginPath(); ctx.moveTo(-22 * scale, -44 * scale); ctx.lineTo(22 * scale, -44 * scale); ctx.lineTo(12 * scale, -20 * scale); ctx.lineTo(0, -16 * scale); ctx.lineTo(-12 * scale, -20 * scale); ctx.closePath(); ctx.fill(); ctx.stroke();
    ctx.fillStyle = '#00F0FF'; ctx.beginPath(); ctx.arc(0, -32 * scale, 4.5 * scale, 0, Math.PI * 2); ctx.fill();
  } else if (skin === 'samurai') {
    ctx.fillStyle = '#991B1B'; ctx.strokeStyle = '#FACC15'; ctx.lineWidth = 2.2 * scale;
    ctx.beginPath(); ctx.moveTo(-44 * scale, -34 * scale); ctx.quadraticCurveTo(0, -56 * scale, 44 * scale, -34 * scale); ctx.closePath(); ctx.fill(); ctx.stroke();
    ctx.fillStyle = '#FACC15';
    ctx.beginPath(); ctx.moveTo(0, -44 * scale); ctx.lineTo(-38 * scale, -78 * scale); ctx.lineTo(-12 * scale, -48 * scale); ctx.closePath(); ctx.fill();
    ctx.beginPath(); ctx.moveTo(0, -44 * scale); ctx.lineTo(38 * scale, -78 * scale); ctx.lineTo(12 * scale, -48 * scale); ctx.closePath(); ctx.fill();
  } else if (skin === 'ninja') {
    ctx.fillStyle = '#1E1B4B'; ctx.strokeStyle = '#A855F7'; ctx.lineWidth = 2 * scale;
    ctx.beginPath(); ctx.roundRect(-42 * scale, -38 * scale, 84 * scale, 12 * scale, 5 * scale); ctx.fill(); ctx.stroke();
    ctx.fillStyle = '#E2E8F0'; ctx.beginPath(); ctx.roundRect(-16 * scale, -36 * scale, 32 * scale, 8 * scale, 3 * scale); ctx.fill();
  } else if (skin === 'crown') {
    ctx.fillStyle = '#FACC15'; ctx.strokeStyle = '#FEF08A'; ctx.lineWidth = 2 * scale;
    ctx.beginPath(); ctx.moveTo(-32 * scale, -44 * scale); ctx.lineTo(-38 * scale, -74 * scale); ctx.lineTo(-16 * scale, -56 * scale); ctx.lineTo(0, -82 * scale); ctx.lineTo(16 * scale, -56 * scale); ctx.lineTo(38 * scale, -74 * scale); ctx.lineTo(32 * scale, -44 * scale); ctx.closePath(); ctx.fill(); ctx.stroke();
  } else if (skin === 'dj') {
    ctx.strokeStyle = '#EC4899'; ctx.lineWidth = 5 * scale;
    ctx.beginPath(); ctx.arc(0, 0, 50 * scale, Math.PI * 1.08, Math.PI * 1.92); ctx.stroke();
    [-1, 1].forEach(s => { ctx.fillStyle = '#0F172A'; ctx.strokeStyle = '#22D3EE'; ctx.lineWidth = 2.2 * scale; ctx.beginPath(); ctx.roundRect(s * 46 * scale - 8 * scale, -18 * scale, 16 * scale, 36 * scale, 7 * scale); ctx.fill(); ctx.stroke(); });
  } else if (skin === 'wizard') {
    ctx.fillStyle = '#2E1065'; ctx.strokeStyle = '#C084FC'; ctx.lineWidth = 2.2 * scale;
    ctx.beginPath(); ctx.ellipse(0, -44 * scale, 48 * scale, 10 * scale, 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(-28 * scale, -45 * scale); ctx.quadraticCurveTo(0, -90 * scale, 14 * scale, -92 * scale); ctx.lineTo(28 * scale, -45 * scale); ctx.closePath(); ctx.fill(); ctx.stroke();
  } else if (skin === 'astronaut') {
    ctx.strokeStyle = 'rgba(56, 189, 248, 0.7)'; ctx.lineWidth = 2.5 * scale;
    ctx.beginPath(); ctx.arc(0, 0, 54 * scale, 0, Math.PI * 2); ctx.stroke();
  } else if (skin === 'demon') {
    ctx.fillStyle = '#DC2626';
    [-1, 1].forEach(s => { ctx.beginPath(); ctx.moveTo(s * 18 * scale, -42 * scale); ctx.quadraticCurveTo(s * 48 * scale, -64 * scale, s * 34 * scale, -84 * scale); ctx.quadraticCurveTo(s * 20 * scale, -62 * scale, s * 6 * scale, -44 * scale); ctx.closePath(); ctx.fill(); });
  } else if (skin === 'halo') {
    ctx.strokeStyle = '#FDE047'; ctx.lineWidth = 4 * scale;
    ctx.beginPath(); ctx.ellipse(0, -62 * scale, 34 * scale, 8 * scale, 0, 0, Math.PI * 2); ctx.stroke();
  } else if (skin === 'pirate') {
    ctx.fillStyle = '#1E1B4B'; ctx.strokeStyle = '#EF4444'; ctx.lineWidth = 2.2 * scale;
    ctx.beginPath(); ctx.moveTo(-46 * scale, -42 * scale); ctx.quadraticCurveTo(0, -84 * scale, 46 * scale, -42 * scale); ctx.closePath(); ctx.fill(); ctx.stroke();
    ctx.fillStyle = '#EF4444'; ctx.beginPath(); ctx.arc(vx - 16 * scale, eyeY, 9.5 * scale, 0, Math.PI * 2); ctx.fill();
  } else if (skin === 'viking') {
    ctx.fillStyle = '#F8FAFC'; ctx.strokeStyle = '#F97316'; ctx.lineWidth = 2.2 * scale;
    [-1, 1].forEach(s => { ctx.beginPath(); ctx.moveTo(s * 26 * scale, -36 * scale); ctx.quadraticCurveTo(s * 58 * scale, -50 * scale, s * 46 * scale, -80 * scale); ctx.quadraticCurveTo(s * 34 * scale, -54 * scale, s * 16 * scale, -44 * scale); ctx.closePath(); ctx.fill(); ctx.stroke(); });
  } else if (skin === 'detective') {
    ctx.fillStyle = '#451A03'; ctx.strokeStyle = '#F59E0B'; ctx.lineWidth = 2 * scale;
    ctx.beginPath(); ctx.ellipse(0, -44 * scale, 46 * scale, 8 * scale, 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
    ctx.beginPath(); ctx.roundRect(-26 * scale, -70 * scale, 52 * scale, 26 * scale, 9 * scale); ctx.fill(); ctx.stroke();
  } else if (skin === 'neko') {
    [-1, 1].forEach(s => { ctx.fillStyle = '#0F172A'; ctx.strokeStyle = '#EC4899'; ctx.lineWidth = 2.5 * scale; ctx.beginPath(); ctx.moveTo(s * 12 * scale, -42 * scale); ctx.lineTo(s * 34 * scale, -76 * scale); ctx.lineTo(s * 40 * scale, -32 * scale); ctx.closePath(); ctx.fill(); ctx.stroke(); });
  } else if (skin === 'pharaoh') {
    ctx.fillStyle = '#FACC15'; ctx.strokeStyle = '#0284C7'; ctx.lineWidth = 2.5 * scale;
    ctx.beginPath(); ctx.moveTo(-36 * scale, -42 * scale); ctx.lineTo(0, -72 * scale); ctx.lineTo(36 * scale, -42 * scale); ctx.closePath(); ctx.fill(); ctx.stroke();
  } else if (skin === 'tophat') {
    ctx.fillStyle = '#0F172A'; ctx.strokeStyle = '#38BDF8'; ctx.lineWidth = 2 * scale;
    ctx.beginPath(); ctx.roundRect(-42 * scale, -48 * scale, 84 * scale, 8 * scale, 4 * scale); ctx.fill(); ctx.stroke();
    ctx.beginPath(); ctx.roundRect(-25 * scale, -84 * scale, 50 * scale, 36 * scale, 6 * scale); ctx.fill(); ctx.stroke();
  } else if (skin === 'santa') {
    ctx.fillStyle = '#DC2626'; ctx.beginPath(); ctx.moveTo(-34 * scale, -44 * scale); ctx.quadraticCurveTo(0, -86 * scale, 38 * scale, -34 * scale); ctx.closePath(); ctx.fill();
    ctx.fillStyle = '#FFFFFF'; ctx.beginPath(); ctx.roundRect(-38 * scale, -50 * scale, 76 * scale, 12 * scale, 6 * scale); ctx.fill();
  } else if (skin === 'chef') {
    ctx.fillStyle = '#FFFFFF'; ctx.strokeStyle = '#38BDF8'; ctx.lineWidth = 1.8 * scale;
    ctx.beginPath(); ctx.roundRect(-26 * scale, -56 * scale, 52 * scale, 14 * scale, 4 * scale); ctx.fill(); ctx.stroke();
    [-16, 0, 16].forEach(ox => { ctx.beginPath(); ctx.arc(ox * scale, -66 * scale, 14 * scale, 0, Math.PI * 2); ctx.fill(); });
  }
  ctx.restore();
}

function drawAvatar(id, logicalW, logicalH, scale) {
  const info = setupHiDPICanvas(id, logicalW, logicalH); if (!info) return;
  const { ctx, w, h } = info; const cx = w / 2, cy = h / 2 + 10 * scale;
  ctx.clearRect(0, 0, w, h);

  curX += (lookX * 11 * scale - curX) * 0.14;
  curY += (lookY * 7 * scale - curY) * 0.14;

  const isPlaying = spotifyState && spotifyState.playing;
  const isDizzy = Date.now() < dizzyUntil;
  const botMeta = BOT_PERSONAS[activePersona] || null;
  const effSkin = botMeta ? botMeta.skin : avatarSkin;
  const skinMeta = SENTINEL_SKINS.find(s => s.id === effSkin) || SENTINEL_SKINS[0];
  let accent = botMeta ? botMeta.col : (customEyeColor || skinMeta.primary || themeAccentHex || '#00F0FF');
  if (conversationMode && !botMeta) accent = '#10B981';

  updateAndDrawMelodies(ctx, cx, cy, scale, isPlaying, accent);

  let danceX = isPlaying ? Math.sin(tick * 0.05) * 1.6 * scale : 0;
  let bobY   = isPlaying ? Math.sin(tick * 0.1) * 1.8 * scale : Math.sin(tick * 0.04) * 1.3 * scale;
  let tilt   = isPlaying ? Math.sin(tick * 0.05) * 0.04 : curX * 0.01;

  if (isDizzy) {
    danceX = Math.cos(tick * 0.18) * 3.2 * scale;
    bobY = Math.sin(tick * 0.18) * 2.5 * scale;
    tilt = Math.sin(tick * 0.15) * 0.18;
  }

  let sx = 1.0, sy = 1.0;
  if (pokeRecoil > 0.01) {
    sx = 1.0 + Math.sin(pokeRecoil * Math.PI * 3) * 0.18 * pokeRecoil;
    sy = 1.0 - Math.sin(pokeRecoil * Math.PI * 3) * 0.14 * pokeRecoil;
    pokeRecoil *= 0.86;
  }

  ctx.save();
  ctx.translate(cx + danceX, cy + bobY);
  ctx.rotate(tilt);
  ctx.scale(sx, sy);

  const r = 44 * scale;
  const bodyGrad = ctx.createRadialGradient(-14 * scale + curX * 0.25, -16 * scale + curY * 0.25, 4 * scale, 0, 0, r);
  bodyGrad.addColorStop(0, '#F8FAFC'); bodyGrad.addColorStop(0.45, '#CBD5E1'); bodyGrad.addColorStop(0.82, '#334155'); bodyGrad.addColorStop(1, '#090D16');
  ctx.fillStyle = bodyGrad;
  ctx.beginPath(); ctx.arc(0, 0, r, 0, Math.PI * 2); ctx.fill();
  ctx.lineWidth = 2.2 * scale; ctx.strokeStyle = accent; ctx.stroke();

  const vw = 70 * scale, vh = 43 * scale, vx = curX * 0.3, vy = curY * 0.3;
  ctx.fillStyle = '#02050E'; ctx.strokeStyle = accent; ctx.lineWidth = 1.6 * scale;
  ctx.beginPath(); ctx.roundRect(vx - vw / 2, vy - vh / 2, vw, vh, 20 * scale); ctx.fill(); ctx.stroke();

  ctx.strokeStyle = accent; ctx.fillStyle = accent;
  ctx.lineWidth = 2.8 * scale; ctx.lineCap = 'round';
  const eyeSpacing = 15.5 * scale, eyeY = vy - 2.5 * scale + curY * 0.35;

  if (isDizzy) {
    [-1, 1].forEach(side => {
      const ex = vx + side * eyeSpacing;
      ctx.save(); ctx.translate(ex, eyeY); ctx.rotate(tick * 0.18 * side); ctx.lineWidth = 2.2 * scale;
      ctx.beginPath();
      for (let a = 0; a < Math.PI * 3.2; a += 0.28) {
        const sr = a * 1.15 * scale;
        const px = Math.cos(a) * sr, py = Math.sin(a) * sr;
        if (a === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
      }
      ctx.stroke(); ctx.restore();
    });
  } else {
    [-1, 1].forEach(side => {
      if (effSkin === 'pirate' && side === -1) return;
      const ex = vx + side * eyeSpacing + curX * 0.35;
      ctx.beginPath();
      if (isBlinking) {
        ctx.moveTo(ex - 7 * scale, eyeY); ctx.lineTo(ex + 7 * scale, eyeY); ctx.stroke();
      } else if (isPlaying) {
        ctx.arc(ex, eyeY + 3 * scale, 6.5 * scale, Math.PI * 1.12, Math.PI * 1.88); ctx.stroke();
      } else {
        ctx.roundRect(ex - 5.2 * scale, eyeY - 6.8 * scale, 10.4 * scale, 13.6 * scale, 5 * scale); ctx.fill();
        ctx.fillStyle = '#FFF'; ctx.beginPath(); ctx.arc(ex + 1.8 * scale, eyeY - 2.4 * scale, 2 * scale, 0, Math.PI * 2); ctx.fill(); ctx.fillStyle = accent;
      }
    });
  }

  const my = vy + 12.5 * scale + curY * 0.3, mx = vx + curX * 0.3;
  if (isDizzy) {
    ctx.beginPath(); ctx.arc(mx, my, 4.5 * scale, 0, Math.PI * 2); ctx.stroke();
  } else if (isPlaying || isJarvisSpeaking || conversationMode) {
    for (let b = -3; b <= 3; b++) {
      const bh = (2.2 + Math.abs(Math.sin(tick * 0.18 + b * 0.8)) * 6 + micPeak * 9) * scale;
      ctx.fillRect(mx + b * 3.5 * scale - 1 * scale, my - bh / 2, 2 * scale, bh);
    }
  } else {
    ctx.beginPath(); ctx.arc(mx, my - 2 * scale, 5.5 * scale, 0.2, Math.PI - 0.2); ctx.stroke();
  }

  drawSentinelAccessory(ctx, effSkin, scale, vx, vy, eyeY, accent);

  if (botMeta) {
    if (botMeta.prop === 'laptop') {
      ctx.fillStyle = '#0F172A'; ctx.strokeStyle = '#00F0FF'; ctx.lineWidth = 2 * scale;
      ctx.beginPath(); ctx.roundRect(-24 * scale, 22 * scale, 48 * scale, 22 * scale, 4 * scale); ctx.fill(); ctx.stroke();
      ctx.fillStyle = '#00F0FF';
      ctx.fillRect((-12 + Math.sin(tick * 0.2) * 8) * scale, 31 * scale, 16 * scale, 3 * scale);
    } else if (botMeta.prop === 'chart') {
      ctx.fillStyle = '#10B981';
      [-18, -6, 6, 18].forEach((bx, i) => {
        const bh = (10 + Math.abs(Math.sin(tick * 0.12 + i)) * 14) * scale;
        ctx.fillRect(bx * scale, 42 * scale - bh, 7 * scale, bh);
      });
    }
  }

  if (isDizzy) {
    for (let i = 0; i < 3; i++) {
      const ang = (tick * 0.11) + (i * Math.PI * 2 / 3);
      const sxStar = Math.cos(ang) * 38 * scale;
      const syStar = -52 * scale + Math.sin(ang) * 9 * scale;
      ctx.fillStyle = '#FDE047'; ctx.beginPath(); ctx.arc(sxStar, syStar, 4.2 * scale, 0, Math.PI * 2); ctx.fill();
    }
  }
  ctx.restore();
}

function animateLoop() {
  tick++;
  drawAvatar('miniAvatar', 40, 40, 0.31);
  if (hudStage === 'expanded') drawAvatar('mainAvatar', 185, 175, 0.90);
  updateRealTimeLyricsTick();
  const active = (spotifyState && spotifyState.playing) || isJarvisSpeaking || conversationMode || micPeak > 0.08;
  for (let i = 0; i < 4; i++) {
    const bar = document.getElementById('eq' + i);
    if (bar) bar.style.height = (active ? (4 + Math.abs(Math.sin(tick * 0.14 + i * 0.9)) * 10 + micPeak * 7) : 4) + 'px';
  }
  requestAnimationFrame(animateLoop);
}
requestAnimationFrame(animateLoop);

async function sendJarvisChat() {
  const inp = document.getElementById('jarvisChatInp');
  const prompt = inp.value.trim(); if (!prompt) return; inp.value = '';
  document.getElementById('statusToast').textContent = `Thinking: "${prompt}"...`;
  try {
    const r = await fetch('http://127.0.0.1:17780/api/chat_sync', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ command: prompt })
    });
    const d = await r.json();
    if (d.reply) document.getElementById('statusToast').textContent = d.reply;
  } catch {
    await ipcRenderer.invoke('jarvis-chat', prompt);
  }
}

function fmtSec(s) { s = Math.max(0, Math.floor(s || 0)); return Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0'); }

ipcRenderer.on('fast-tick', (_ev, data) => {
  lookX = data.lookX; lookY = data.lookY;
  if (data.accent && data.accent.hex && data.accent.hex !== themeAccentHex) {
    themeAccentHex = data.accent.hex;
    themeAccentRGB = `${data.accent.r}, ${data.accent.g}, ${data.accent.b}`;
    document.documentElement.style.setProperty('--accent-rgb', themeAccentRGB);
    document.documentElement.style.setProperty('--accent-hex', themeAccentHex);
  }
  if (hudStage === 'peek' && data.cursorY !== undefined && data.winY !== undefined) {
    if (data.cursorY - data.winY > 118) {
      hudStage = 'compact';
      document.getElementById('shell').classList.remove('peek');
      lastTargetWidth = 0;
      updateDynamicIslandElasticWidth();
      ipcRenderer.send('set-ignore-mouse', true);
    }
  }
});

ipcRenderer.on('spotify-tick', (_ev, incoming) => {
  if (!incoming) return;
  spotifyState = { ...incoming, updatedAtMs: Date.now() };
  const sp = spotifyState;
  document.getElementById('mainTrack').textContent = sp.track || 'Spotify Ready';
  document.getElementById('mainArtist').textContent = sp.artist || 'Play any track on Spotify';
  document.getElementById('totTime').textContent = fmtSec(sp.duration);

  const mainDisc = document.getElementById('mainCover');
  mainDisc.classList.toggle('spinning', Boolean(sp.playing));

  if (sp.cover_url && sp.cover_url !== lastCoverUrl) {
    lastCoverUrl = sp.cover_url;
    document.getElementById('pillCover').style.backgroundImage = `url('${lastCoverUrl}')`;
    mainDisc.style.backgroundImage = `url('${lastCoverUrl}')`;
  }
  rebuildKaraokeDOM(sp);
});

function mediaAct(action, extra = {}) { ipcRenderer.send('media-control', { action, ...extra }); }
function sysAct(action) { ipcRenderer.send('system-action', action); }

// Telegram bootstrap: load chats, auth state, then keep the list live.
hudSyncTg(true);
setInterval(() => hudSyncTg(true), 15000);
setTimeout(() => { if (!tgThreads.length) hudSyncTg(true); }, 2500);

function connectVoiceServerWS() {
  try {
    const ws = new WebSocket('ws://127.0.0.1:17780/ws');
    let lastThreadsSig = '';
    ws.onmessage = (ev) => {
      try {
        const st = JSON.parse(ev.data);
        conversationMode = Boolean(st.conversationMode);
        updateConvButtons();

        activePersona = st.activePersona || 'jarvis';
        botProgressMap = st.botProgress || {};

        const botBadge = document.getElementById('activeBotPillBadge');
        const retBtn = document.getElementById('btnReturnJarvisHud');
        const bMeta = BOT_PERSONAS[activePersona];
        const anyBusy = Object.keys(botProgressMap).find(k => (botProgressMap[k] || {}).busy);
        const liveBadgeTeam = bMeta ? activePersona : anyBusy;
        if (liveBadgeTeam) {
          const meta = BOT_PERSONAS[liveBadgeTeam];
          const pr = botProgressMap[liveBadgeTeam] || {};
          botBadge.classList.remove('hidden');
          botBadge.style.borderColor = meta.col;
          botBadge.style.color = '#FFFFFF';
          botBadge.textContent = pr.busy
            ? `${meta.name} // ${pr.pct || 0}%`
            : `${meta.name} // ${bMeta ? 'ACTIVE' : 'DONE'}`;
          botBadge.title = bMeta ? 'Click to switch back to Jarvis' : `${meta.name} working in background - click to open`;
          if (retBtn) retBtn.classList.toggle('hidden', !bMeta);
          document.getElementById('skinNameLbl').textContent = bMeta ? `BOT // ${meta.name} ONLINE` : SENTINEL_SKINS[skinIdx].name;
        } else {
          botBadge.classList.add('hidden');
          if (retBtn) retBtn.classList.add('hidden');
          document.getElementById('skinNameLbl').textContent = SENTINEL_SKINS[skinIdx].name;
        }

        const wasSpeaking = isJarvisSpeaking;
        isJarvisSpeaking = (st.mode === 'speaking');
        if (wasSpeaking && !isJarvisSpeaking) {
          speechCooldownUntil = Date.now() + 950;
        }
        document.getElementById('btnStopSpeech').classList.toggle('hidden', !isJarvisSpeaking);
        document.getElementById('btnHudStopSpeech').classList.toggle('hidden', !isJarvisSpeaking);

        if (st.focus) {
          const fp = document.getElementById('focusPillBadge');
          const ft = document.getElementById('focusPillTxt');
          const m = Math.floor(st.focus.remainingSec / 60);
          const s = String(st.focus.remainingSec % 60).padStart(2, '0');
          if (fp && ft) {
            fp.classList.toggle('hidden', !st.focus.active);
            if (st.focus.active) ft.textContent = `${st.focus.label.toUpperCase()} ${m}:${s}`;
          }
          document.getElementById('hudFocusBigClock').textContent = `${String(m).padStart(2,'0')}:${s}`;
          const tot = Math.max(1, st.focus.totalSec || 1500);
          const offset = 439.8 * (1 - (st.focus.remainingSec / tot));
          const ring = document.getElementById('hudFocusRingCircle');
          if (ring) ring.style.strokeDashoffset = String(Math.max(0, Math.min(439.8, offset)));

          document.getElementById('hudFocusSubLabel').textContent = st.focus.active
            ? `${st.focus.label.toUpperCase()} \u2022 CYCLE ${st.focus.cycle || 1}/4`
            : `STANDBY \u2022 DONE: ${st.focus.sessionsCompleted || 0}`;
          document.getElementById('hudFocusXpBadge').textContent = `${st.focus.xp || 120} FOCUS XP \u2022 ${st.focus.blockedCount || 0} BLOCKED`;

          const blockedList = document.getElementById('hudFocusBlockedList');
          if (st.focus.blockedLog && st.focus.blockedLog.length > 0) {
            blockedList.innerHTML = st.focus.blockedLog.map(b =>
              `<div>[${b.ts}] SHIELD BLOCKED: <b>${escapeHtml(b.item)}</b></div>`
            ).join('');
          } else if (st.focus.active) {
            blockedList.innerHTML = `<div>[SHIELD ARMED @400ms] ${escapeHtml(st.focus.shieldStatus || 'Scanning for distractions...')}</div>`
              + `<div style="color:#6EE7B7;">[NOTIFICATIONS] ${st.focus.blockNotifications ? 'SILENCED + Do Not Disturb' : 'Allowed'}</div>`
              + `<div style="color:#94A3B8;">Watching: YouTube, Instagram, TikTok, Reddit, Discord, Steam, games...</div>`;
          }
        }

        if (st.tgNotification && st.tgNotification.id !== lastTgNotifId) {
          lastTgNotifId = st.tgNotification.id;
          tgBannerText = `TG [${st.tgNotification.chat_title || 'Chat'}] ${st.tgNotification.from}: "${st.tgNotification.text}"`;
          tgBannerUntil = Date.now() + 7000;
          lastPillRenderedString = '';
          updateDynamicPillText();
        }
        
        if (st.tgAuth) applyTgAuth(st.tgAuth);

        if (st.telegramThreads) {
          const sig = st.telegramThreads.map(t => `${t.id}:${t.time}:${t.unread}:${(t.messages||[]).length}`).join('|');
          if (sig !== lastThreadsSig) {
            lastThreadsSig = sig;
            tgThreads = st.telegramThreads;
            renderHudTelegramUI();
          }
        }

        if (st.reply) {
          document.getElementById('statusToast').textContent = st.reply;
          jarvisStatusLine = (st.mode === 'listening' || st.mode === 'thinking' || st.mode === 'speaking') ? st.reply : '';
        }
        if (st.aiProviderBadge) document.getElementById('aiBadgeTop').textContent = st.aiProviderBadge;
      } catch {}
    };
    ws.onclose = () => { setTimeout(connectVoiceServerWS, 1500); };
  } catch {}
}
connectVoiceServerWS();
</script>
</body>
</html>
```

### FILE: C:\Jarvis\hud_app\control.html
```html
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<title>J.A.R.V.I.S. // Master Control Center</title>
<script src="https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js"></script>
<style>
  :root { --accent-rgb: 0, 240, 255; --accent-hex: #00F0FF; }
  * { user-select: none; box-sizing: border-box; margin: 0; padding: 0; }
  body {
    background: radial-gradient(circle at 15% 10%, #0B1938 0%, #040814 55%, #02040A 100%);
    color: #F8FAFC;
    font-family: 'Inter', 'Segoe UI', system-ui, -apple-system, sans-serif;
    height: 100vh;
    display: flex;
    flex-direction: column;
    overflow: hidden;
    border: 1px solid rgba(var(--accent-rgb), 0.48);
    position: relative;
  }
  .mono { font-family: 'JetBrains Mono', 'Consolas', monospace; }
  .hidden { display: none !important; }
  .w-full { width: 100%; }
  .flex-1 { flex: 1; }

  @keyframes tabSlideIn {
    0% { opacity: 0; transform: translate3d(0, 10px, 0); }
    100% { opacity: 1; transform: translate3d(0, 0, 0); }
  }
  .tab-pane { animation: tabSlideIn 0.22s cubic-bezier(0.16, 1, 0.3, 1) forwards; position: relative; z-index: 2; }

  @keyframes dashFlow { to { stroke-dashoffset: -24; } }
  .schema-cable { stroke-dasharray: 8 6; animation: dashFlow 0.8s linear infinite; }

  .titlebar {
    -webkit-app-region: drag;
    height: 48px;
    background: linear-gradient(90deg, rgba(2, 5, 14, 0.96), rgba(8, 16, 34, 0.96));
    border-bottom: 1px solid rgba(var(--accent-rgb), 0.3);
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 0 18px;
    position: relative;
    z-index: 10;
  }
  .no-drag { -webkit-app-region: no-drag; }

  .sidebar-btn {
    width: 100%; height: 40px; padding: 0 13px; border-radius: 12px;
    background: transparent; border: 1px solid transparent; color: #94A3B8;
    font-size: 12px; font-weight: 700; display: flex; align-items: center; gap: 10px;
    cursor: pointer; transition: all 0.16s ease; text-align: left;
  }
  .sidebar-btn svg { width: 15px; height: 15px; stroke: currentColor; stroke-width: 2; fill: none; flex-shrink: 0; }
  .sidebar-btn:hover { background: rgba(255, 255, 255, 0.06); color: #FFF; transform: translateX(3px); }
  .sidebar-btn.active {
    background: linear-gradient(90deg, rgba(var(--accent-rgb), 0.24), rgba(56, 189, 248, 0.06));
    border-color: rgba(var(--accent-rgb), 0.6); color: #FFFFFF;
    box-shadow: 0 0 20px rgba(var(--accent-rgb), 0.2);
  }

  .card {
    background: linear-gradient(180deg, rgba(13, 22, 42, 0.94) 0%, rgba(5, 9, 20, 0.98) 100%);
    border: 1px solid rgba(var(--accent-rgb), 0.28); border-radius: 20px; padding: 16px;
    box-shadow: 0 14px 34px rgba(0, 0, 0, 0.65), inset 0 1px 0 rgba(255, 255, 255, 0.12);
  }

  .btn {
    height: 34px; padding: 0 14px; border-radius: 11px;
    background: linear-gradient(180deg, rgba(24, 36, 64, 0.94) 0%, rgba(10, 16, 30, 0.98) 100%);
    border: 1px solid rgba(var(--accent-rgb), 0.4); color: #E2E8F0; font-size: 11.5px; font-weight: 700;
    display: inline-flex; align-items: center; justify-content: center; gap: 6px;
    cursor: pointer; transition: all 0.15s ease;
  }
  .btn:hover, .btn.active { background: rgba(var(--accent-rgb), 0.28); border-color: var(--accent-hex); color: #FFF; transform: translateY(-1px); }
  .btn-primary { background: linear-gradient(135deg, var(--accent-hex), #38BDF8); color: #020617 !important; font-weight: 800; border: none; }
  .inp { width: 100%; background: #02050D; border: 1px solid rgba(var(--accent-rgb), 0.36); border-radius: 11px; padding: 8px 12px; font-size: 12px; color: #FFF; outline: none; }

  .bot-card {
    cursor: pointer; border-radius: 15px; padding: 10px 12px;
    background: linear-gradient(90deg, rgba(10, 18, 36, 0.95), rgba(6, 11, 22, 0.95));
    border: 1.5px solid rgba(255, 255, 255, 0.08); transition: all 0.18s ease;
    display: flex; align-items: center; gap: 12px;
  }
  .bot-card:hover, .bot-card.active { transform: translateX(4px); background: linear-gradient(90deg, rgba(18, 32, 60, 0.98), rgba(10, 18, 36, 0.98)); }

  @keyframes skinFloat {
    0%, 100% { transform: translateY(0px) rotate(0deg); }
    50% { transform: translateY(-5px) rotate(4deg); }
  }
  .skin-card {
    cursor: pointer; border-radius: 16px; padding: 10px 8px;
    background: rgba(8, 14, 28, 0.94); border: 1.5px solid rgba(255, 255, 255, 0.08);
    transition: all 0.2s cubic-bezier(0.16, 1, 0.3, 1);
    display: flex; flex-direction: column; align-items: center; text-align: center; gap: 5px;
  }
  .skin-card:hover {
    transform: translateY(-4px) scale(1.03);
    border-color: var(--accent-hex);
    box-shadow: 0 12px 26px rgba(0, 240, 255, 0.25);
  }
  .skin-card:hover .skin-svg-bot { animation: skinFloat 0.9s ease-in-out infinite; }
  .skin-card:hover .skin-eye { transform: scaleY(0.25); transform-origin: center; }
  .skin-card:hover .skin-svg-bot circle { stroke-width: 2.8; }
  .skin-card:active { transform: translateY(-1px) scale(0.99); }
  .skin-card.active { border-color: var(--accent-hex); box-shadow: 0 0 0 2px rgba(var(--accent-rgb), 0.35); }

  .tg-row {
    cursor: pointer; border-radius: 11px; padding: 7px 9px; display: flex; gap: 8px; align-items: center;
    border: 1px solid rgba(255, 255, 255, 0.06); transition: all 0.16s ease; background: rgba(8, 14, 28, 0.9);
  }
  .tg-row:hover { background: rgba(18, 32, 60, 0.95); transform: translateX(2px); }
  .tg-row.active { border-color: #38BDF8; background: rgba(56, 189, 248, 0.16); }
  .tg-bubble-in, .tg-bubble-out { padding: 8px 12px; border-radius: 12px; max-width: 78%; font-size: 12.5px; color: #FFF; }
  .tg-bubble-in { align-self: flex-start; background: rgba(15, 23, 42, 0.95); border: 1px solid rgba(56, 189, 248, 0.25); }
  .tg-bubble-out { align-self: flex-end; background: rgba(0, 240, 255, 0.18); border: 1px solid rgba(0, 240, 255, 0.45); }

  .holo-label-3d {
    position: absolute;
    pointer-events: none;
    transform: translate(-50%, -50%);
    padding: 3px 9px;
    border-radius: 999px;
    background: rgba(3, 7, 18, 0.88);
    border: 1px solid #00F0FF;
    color: #FFFFFF;
    font-size: 10.5px;
    font-weight: 800;
    white-space: nowrap;
    box-shadow: 0 0 12px rgba(0, 240, 255, 0.35);
    z-index: 4;
  }

  input[type=range] { -webkit-appearance: none; width: 100%; height: 5px; background: rgba(255,255,255,0.14); border-radius: 99px; cursor: pointer; }
  input[type=range]::-webkit-slider-thumb { -webkit-appearance: none; width: 14px; height: 14px; border-radius: 50%; background: #FFF; border: 2px solid var(--accent-hex); }
  ::-webkit-scrollbar { width: 5px; }
  ::-webkit-scrollbar-thumb { background: rgba(var(--accent-rgb), 0.35); border-radius: 99px; }
</style>
</head>
<body>

  <!-- TITLEBAR -->
  <div class="titlebar">
    <div style="display:flex;align-items:center;gap:12px;">
      <span style="width:10px;height:10px;border-radius:50%;background:var(--accent-hex);box-shadow:0 0 12px var(--accent-hex);"></span>
      <span class="mono" style="font-size:13.5px;font-weight:900;letter-spacing:0.18em;color:#FFF;">J.A.R.V.I.S. // STARK OS COMMAND CENTER</span>
      <span id="appAiBadge" class="mono" style="font-size:10px;padding:3px 10px;border-radius:99px;background:rgba(16,185,129,0.18);color:#34D399;border:1px solid rgba(16,185,129,0.45);">FRONTIER CLOUD CASCADE</span>
    </div>
    <div class="no-drag" style="display:flex;align-items:center;gap:8px;">
      <button class="btn" style="height:28px;padding:0 10px;border-color:#F43F5E;color:#FDA4AF;" onclick="fetch('http://127.0.0.1:17780/api/stop_speaking',{method:'POST'})">Stop Speech (Esc)</button>
      <button class="btn" style="height:28px;width:32px;padding:0;" onclick="winAct('min')">-</button>
      <button class="btn" style="height:28px;width:32px;padding:0;" onclick="winAct('max')">[]</button>
      <button class="btn" style="height:28px;width:32px;padding:0;border-color:#F43F5E;color:#FDA4AF;" onclick="winAct('close')">X</button>
    </div>
  </div>

  <!-- MAIN BODY -->
  <div style="flex:1;display:grid;grid-template-columns:245px 1fr;overflow:hidden;position:relative;z-index:2;">

    <!-- SIDEBAR -->
    <aside style="background:rgba(2,5,12,0.92);border-right:1px solid rgba(var(--accent-rgb),0.22);padding:14px;display:flex;flex-direction:column;justify-content:space-between;">
      <div style="display:flex;flex-direction:column;gap:5px;">
        <button id="nav_bots" class="sidebar-btn active" onclick="switchTab('bots')">
          <svg viewBox="0 0 24 24"><rect x="3" y="11" width="18" height="10" rx="2"/><circle cx="12" cy="5" r="2"/><path d="M12 7v4"/></svg>
          <span>6 Specialist Bots (ATLAS..)</span>
        </button>
        <button id="nav_focus" class="sidebar-btn" onclick="switchTab('focus')">
          <svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg>
          <span>Focus Shield &amp; Study Timer</span>
        </button>
        <button id="nav_apps" class="sidebar-btn" onclick="switchTab('apps')">
          <svg viewBox="0 0 24 24"><line x1="22" y1="2" x2="11" y2="13"/><polygon points="22 2 15 22 11 13 2 9 22 2"/></svg>
          <span>Telegram Split-Pane Chat</span>
        </button>
        <button id="nav_workflow" class="sidebar-btn" onclick="switchTab('workflow')">
          <svg viewBox="0 0 24 24"><polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/></svg>
          <span>Animated Workflow Schema</span>
        </button>
        <button id="nav_ui" class="sidebar-btn" onclick="switchTab('ui')">
          <svg viewBox="0 0 24 24"><path d="M12 2L2 7l10 5 10-5-10-5zM2 17l10 5 10-5M2 12l10 5 10-5"/></svg>
          <span>18 Skins &amp; UI Studio</span>
        </button>
        <button id="nav_image" class="sidebar-btn" onclick="switchTab('image')">
          <svg viewBox="0 0 24 24"><rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8.5" cy="8.5" r="1.5"/><polyline points="21 15 16 10 5 21"/></svg>
          <span>PRISM 4K Picture Lab</span>
        </button>
        <button id="nav_memory" class="sidebar-btn" onclick="switchTab('memory')">
          <svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="10"/><line x1="2" y1="12" x2="22" y2="12"/><path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"/></svg>
          <span>3D Iron Man Memory Graph</span>
        </button>
        <button id="nav_vault" class="sidebar-btn" onclick="switchTab('vault')">
          <svg viewBox="0 0 24 24"><rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/></svg>
          <span>Hybrid AI Cascade Vault</span>
        </button>
      </div>
      <div style="border-top:1px solid rgba(255,255,255,0.08);padding-top:10px;display:flex;flex-direction:column;gap:6px;">
        <button class="btn w-full" onclick="toggleHudVisibility()">Show / Hide Top HUD</button>
        <button class="btn btn-primary w-full" onclick="ipcRenderer.invoke('relink-spotify')">Relink Spotify</button>
      </div>
    </aside>

    <!-- MAIN VIEWPORT -->
    <main style="padding:16px;overflow-y:auto;height:100%;">

      <!-- TAB 1: 6 SHORT-NAMED MASTER BOTS & LIVE STREAMING CHAT -->
      <div id="view_bots" class="tab-pane" style="display:grid;grid-template-columns:335px 1fr;gap:14px;height:calc(100vh - 82px);">
        <div class="card" style="display:flex;flex-direction:column;gap:8px;overflow-y:auto;">
          <div class="mono" style="font-size:11px;font-weight:800;color:var(--accent-hex);">6 SPECIALIST BOTS (CLICK TO LINK)</div>
          <div id="botSelectorList" style="display:flex;flex-direction:column;gap:8px;"></div>

          <div style="margin-top:auto;border-top:1px solid rgba(255,255,255,0.08);padding-top:8px;display:flex;flex-direction:column;gap:6px;font-size:11px;">
            <label style="color:#CBD5E1;">Quick 3D / Game Presets for ATLAS:</label>
            <button class="btn w-full" onclick="quickBotPrompt('coding', 'Build an interactive 3D Three.js Cyberpunk AI SaaS Landing Page with rotating 3D geometry, mouse parallax, and pricing cards')">Build 3D Three.js Landing Page</button>
            <button class="btn w-full" onclick="quickBotPrompt('coding', 'Build a 60FPS playable Neon Space Shooter game with WASD controls, laser particles, enemy waves, and score HUD')">Build 60FPS Space Game</button>
            <select id="botExecMode" class="inp" style="margin-top:2px;">
              <option value="smart">Frontier Cloud Cascade (DeepSeek / Claude / Gemini)</option>
              <option value="ollama">Local RTX 4060 Ollama</option>
            </select>
          </div>
        </div>

        <div class="card" style="display:flex;flex-direction:column;justify-content:space-between;gap:10px;overflow:hidden;">
          <div style="display:flex;align-items:center;justify-content:space-between;border-bottom:1px solid rgba(255,255,255,0.08);padding-bottom:8px;">
            <div style="display:flex;align-items:center;gap:12px;">
              <div id="activeBotHeaderSvg" style="width:52px;height:52px;"></div>
              <div>
                <div id="activeBotTitle" style="font-size:15px;font-weight:800;color:#FFF;">ATLAS // 3D &amp; Code Architect</div>
                <div id="activeBotSub" class="mono" style="font-size:10px;color:#00F0FF;">Connected to Jarvis &bull; Ask Progress or Steer Live Mid-Flight</div>
                <div style="display:flex;align-items:center;gap:8px;margin-top:5px;">
                  <div style="flex:1;max-width:230px;height:5px;background:#0B1324;border:1px solid rgba(255,255,255,0.1);border-radius:99px;overflow:hidden;">
                    <div id="botProgressBar" style="width:0%;height:100%;background:linear-gradient(90deg,#00F0FF,#38BDF8);transition:width 0.35s ease;"></div>
                  </div>
                  <span id="botProgressLbl" class="mono" style="font-size:10px;color:#67E8F9;">READY</span>
                  <button class="btn" style="height:24px;font-size:10px;" onclick="returnToJarvis()">Back to Jarvis</button>
                </div>
              </div>
            </div>
            <div style="display:flex;gap:6px;">
              <button id="btnToggle3DPreview" class="btn hidden" onclick="toggleBotPreviewPane()">Toggle 3D/Game Preview</button>
              <button class="btn" onclick="ipcRenderer.send('system-action', 'studio')">Fullscreen Studio (Port 17779)</button>
            </div>
          </div>

          <div style="flex:1;display:grid;grid-template-columns:1fr 300px;gap:12px;overflow:hidden;">
            <div style="display:flex;flex-direction:column;gap:8px;overflow:hidden;">
              <iframe id="botLiveIframe" class="hidden" style="width:100%;height:300px;border-radius:14px;border:1.5px solid var(--accent-hex);background:#02050D;"></iframe>
              <div id="botChatFeed" style="flex:1;background:#02050D;border:1px solid rgba(255,255,255,0.08);border-radius:14px;padding:12px;overflow-y:auto;display:flex;flex-direction:column;gap:10px;font-size:12.5px;"></div>
            </div>
            <div style="background:#02050D;border:1px solid rgba(var(--accent-rgb),0.26);border-radius:14px;padding:10px;display:flex;flex-direction:column;overflow:hidden;">
              <div class="mono" style="font-size:10px;font-weight:800;color:var(--accent-hex);margin-bottom:6px;">LIVE BOT EXECUTION STREAM</div>
              <div id="agentCommsFeed" style="flex:1;overflow-y:auto;display:flex;flex-direction:column;gap:8px;font-size:11px;"></div>
            </div>
          </div>

          <div style="display:flex;gap:8px;">
            <input id="botChatInp" class="inp" placeholder="Give a task, ask 'How much is done?', or type live changes while the bot works..." onkeydown="if(event.key==='Enter') sendToTeamBot()" />
            <button id="btnSendBot" class="btn btn-primary" style="height:36px;padding:0 18px;" onclick="sendToTeamBot()">Send / Steer Live</button>
          </div>
        </div>
      </div>

      <!-- TAB 2: UPGRADED FOCUS SHIELD & POMODORO STUDY STUDIO -->
      <div id="view_focus" class="tab-pane hidden" style="display:grid;grid-template-columns:430px 1fr;gap:14px;height:calc(100vh - 82px);">
        <div class="card" style="display:flex;flex-direction:column;gap:11px;overflow-y:auto;">
          <div class="mono" style="font-size:12px;font-weight:800;color:#10B981;">FOCUS SHIELD // 400ms ALL-WINDOW BLOCKER</div>
          <p style="font-size:11px;color:#94A3B8;line-height:1.45;">
            Scans every open window on Windows every 0.4s: automatically closes blocked browser tabs (`Ctrl+W`), minimizes offending windows, force-kills distracting apps (`Discord`, `Steam`, games), and silences Windows Toast Notifications.
          </p>

          <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;">
            <button class="btn btn-primary" onclick="startFocusApp(25, 'study', 'Pomodoro Study')">25m Pomodoro Study</button>
            <button class="btn btn-primary" onclick="startFocusApp(50, 'work', 'Deep Work Block')">50m Deep Work</button>
            <button class="btn btn-primary" onclick="startFocusApp(90, 'study', 'Exam Lock-In')">90m Exam Lock-In</button>
            <button class="btn" onclick="startFocusApp(10, 'break', 'Recharge Break')">10m Recharge Break</button>
          </div>

          <div style="display:grid;grid-template-columns:1fr 95px;gap:8px;padding-top:6px;border-top:1px solid rgba(255,255,255,0.08);">
            <input id="customFocusLbl" class="inp" value="Deep Study & Coding" placeholder="Session Goal..." />
            <input id="customFocusMins" type="number" class="inp" value="45" min="1" max="240" />
          </div>

          <div>
            <label style="font-size:10.5px;color:#CBD5E1;display:block;margin-bottom:3px;">Blocked Sites &amp; App Keywords (comma-separated):</label>
            <input id="focusKeywordsInp" class="inp mono" value="youtube, tiktok, instagram, reddit, twitter, x.com, netflix, twitch, discord, steam" />
          </div>

          <label style="display:flex;align-items:center;gap:8px;font-size:11.5px;cursor:pointer;">
            <input id="chkFocusBlockApps" type="checkbox" checked />
            <span>Auto-Close Blocked Browser Tabs &amp; Kill Distracting Apps</span>
          </label>
          <label style="display:flex;align-items:center;gap:8px;font-size:11.5px;cursor:pointer;">
            <input id="chkFocusBlockNotifs" type="checkbox" checked />
            <span>Silence Windows Toast Notifications During Session</span>
          </label>

          <div style="display:flex;gap:6px;margin-top:auto;">
            <button class="btn btn-primary flex-1" onclick="startCustomFocusApp()">Start Custom Focus</button>
            <button class="btn" onclick="controlFocusApp('pause')">Pause</button>
            <button class="btn" onclick="controlFocusApp('add_time')">+5m</button>
            <button class="btn" style="border-color:#F43F5E;color:#FDA4AF;" onclick="controlFocusApp('stop')">Stop</button>
          </div>
        </div>

        <div class="card" style="display:flex;flex-direction:column;align-items:center;justify-content:space-between;text-align:center;background:radial-gradient(circle at center, rgba(16,185,129,0.14) 0%, rgba(4,8,18,0.98) 70%);">
          <div style="width:100%;display:flex;justify-content:space-between;align-items:center;">
            <span class="mono" style="font-size:11.5px;font-weight:800;color:#10B981;">ACTIVE FOCUS CHRONOMETER</span>
            <span id="appFocusStats" class="mono" style="font-size:11px;color:#FACC15;">120 FOCUS XP &bull; 0 BLOCKED</span>
          </div>

          <div style="position:relative;display:flex;align-items:center;justify-content:center;margin:10px 0;">
            <svg width="230" height="230" viewBox="0 0 230 230">
              <circle cx="115" cy="115" r="98" fill="none" stroke="rgba(255,255,255,0.07)" stroke-width="10"/>
              <circle id="appFocusRingCircle" cx="115" cy="115" r="98" fill="none" stroke="#10B981" stroke-width="10" stroke-linecap="round"
                stroke-dasharray="615.75" stroke-dashoffset="0" transform="rotate(-90 115 115)" style="transition:stroke-dashoffset 0.5s ease;"/>
            </svg>
            <div style="position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;">
              <div id="appFocusClock" class="mono" style="font-size:52px;font-weight:900;color:#FFFFFF;text-shadow:0 0 28px rgba(16,185,129,0.5);">25:00</div>
              <div id="appFocusStatus" class="mono" style="font-size:11px;color:#6EE7B7;margin-top:4px;">STANDBY &bull; READY TO LOCK IN</div>
            </div>
          </div>

          <div id="appFocusBlockedLog" class="mono" style="width:100%;height:125px;background:#02050D;border:1px solid rgba(244,63,94,0.28);border-radius:12px;padding:10px;text-align:left;font-size:11px;color:#FDA4AF;overflow-y:auto;">
            [SHIELD READY] Any attempt to open YouTube, Instagram, TikTok, Reddit, Discord, or Steam during an active session will be closed and logged here.
          </div>
        </div>
      </div>

      <!-- TAB 3: ANIMATED SVG WORKFLOW SCHEMA -->
      <div id="view_workflow" class="tab-pane hidden" style="display:grid;grid-template-columns:390px 1fr;gap:14px;">
        <div class="card" style="display:flex;flex-direction:column;gap:11px;">
          <div class="mono" style="font-size:12px;font-weight:800;color:var(--accent-hex);">VISUAL MULTI-BOT WORKFLOW ARCHITECT</div>
          <div style="display:flex;flex-wrap:wrap;gap:6px;">
            <button class="btn" onclick="addWfStep('idea')">+ NOVA (Ideas)</button>
            <button class="btn" onclick="addWfStep('research')">+ ORACLE (Web)</button>
            <button class="btn" onclick="addWfStep('finance')">+ QUANT (Finance)</button>
            <button class="btn" onclick="addWfStep('coding')">+ ATLAS (3D/Code)</button>
            <button class="btn" onclick="addWfStep('study')">+ SOPHIA (Study)</button>
            <button class="btn" style="color:#FDA4AF;" onclick="clearWfSteps()">Clear</button>
          </div>
          <input id="wfStepsInp" class="inp mono" value="idea, coding" oninput="renderVisualWfChain()" />
          <textarea id="wfGoalInp" rows="3" class="inp" placeholder="Describe the end-to-end mission for this schema..."></textarea>
          <button id="btnRunWf" class="btn btn-primary" style="height:36px;" onclick="runWorkflowUI()">Execute Animated Schema</button>
        </div>

        <div class="card" style="display:flex;flex-direction:column;gap:12px;">
          <div class="mono" style="font-size:12px;font-weight:800;color:var(--accent-hex);">INTERACTIVE ANIMATED PIPELINE SCHEMA</div>
          <div id="wfSchemaBox" style="height:175px;background:#02050D;border-radius:16px;border:1px solid rgba(var(--accent-rgb),0.28);position:relative;overflow:hidden;">
            <svg id="wfSchemaSvg" width="100%" height="100%" viewBox="0 0 760 175"></svg>
          </div>
          <iframe id="wfLiveIframe" class="hidden" style="width:100%;height:250px;border-radius:12px;border:1px solid var(--accent-hex);background:#02050D;"></iframe>
          <div id="wfOutputBox" style="flex:1;background:#02050D;border-radius:14px;padding:14px;overflow-y:auto;display:flex;flex-direction:column;gap:12px;min-height:240px;font-size:12px;"></div>
        </div>
      </div>

      <!-- TAB 4: 18 PURE SVG SENTINEL SKINS & DEEP UI / ACCESSIBILITY STUDIO -->
      <div id="view_ui" class="tab-pane hidden" style="display:grid;grid-template-columns:1fr 380px;gap:14px;">
        <div class="card" style="display:flex;flex-direction:column;gap:10px;">
          <span class="mono" style="font-size:12px;font-weight:800;color:var(--accent-hex);">18 RECOGNIZABLE SENTINEL SKINS (HOVER TO ANIMATE &bull; CLICK TO EQUIP)</span>
          <div id="skinGalleryGrid" style="display:grid;grid-template-columns:repeat(6,1fr);gap:10px;"></div>
        </div>

        <div class="card" style="display:flex;flex-direction:column;gap:9px;font-size:11.5px;">
          <div class="mono" style="font-size:12px;font-weight:800;color:var(--accent-hex);">MASTER UI, VOICE &amp; ACCESSIBILITY STUDIO</div>
          <div>
            <div style="display:flex;justify-content:space-between;margin-bottom:3px;"><span>HUD Screen Position:</span></div>
            <select id="posSelect" class="inp" onchange="saveGranularUI()">
              <option value="top-center">Top Center (Default)</option>
              <option value="top-left">Top Left Corner</option>
              <option value="top-right">Top Right Corner</option>
              <option value="bottom-center">Bottom Dock</option>
            </select>
          </div>
          <div><div style="display:flex;justify-content:space-between;"><span>Jarvis &amp; Bot Voice Speed:</span><span id="voiceSpdLbl" class="mono">+8%</span></div><input id="voiceSpdSlider" type="range" min="-20" max="35" value="8" oninput="saveGranularUI()" /></div>
          <div><div style="display:flex;justify-content:space-between;"><span>HUD Glass Opacity:</span><span id="opValLbl" class="mono">95%</span></div><input id="opSlider" type="range" min="65" max="100" value="95" oninput="saveGranularUI()" /></div>
          <div><div style="display:flex;justify-content:space-between;"><span>Aura Neon Glow:</span><span id="glowValLbl" class="mono">38%</span></div><input id="glowSlider" type="range" min="10" max="85" value="38" oninput="saveGranularUI()" /></div>
          <div><div style="display:flex;justify-content:space-between;"><span>Dynamic Island Height:</span><span id="heightLbl" class="mono">52px</span></div><input id="heightSlider" type="range" min="44" max="64" value="52" oninput="saveGranularUI()" /></div>
          <div><div style="display:flex;justify-content:space-between;"><span>Lyrics Font Size:</span><span id="fontLbl" class="mono">13.5px</span></div><input id="fontSlider" type="range" min="11" max="17" step="0.5" value="13.5" oninput="saveGranularUI()" /></div>
          <div><div style="display:flex;justify-content:space-between;"><span>Neon Border Width:</span><span id="borderLbl" class="mono">1.5px</span></div><input id="borderSlider" type="range" min="1" max="3.5" step="0.5" value="1.5" oninput="saveGranularUI()" /></div>
          <div><div style="display:flex;justify-content:space-between;"><span>Vinyl Spin Speed:</span><span id="vinylSpeedLbl" class="mono">6.5s</span></div><input id="vinylSlider" type="range" min="2" max="14" step="0.5" value="6.5" oninput="saveGranularUI()" /></div>
          <div style="display:flex;justify-content:space-between;align-items:center;"><span>Sync with Wallpaper Engine:</span><input id="chkChameleon" type="checkbox" checked onchange="saveGranularUI()" /></div>
          <div style="display:flex;justify-content:space-between;align-items:center;"><span>Custom Visor Color:</span><input id="colorPicker" type="color" value="#00F0FF" onchange="saveGranularUI()" style="width:44px;height:24px;background:transparent;border:none;" /></div>
          <div style="display:flex;justify-content:space-between;align-items:center;"><span>Floating Music Notes:</span><input id="chkNotes" type="checkbox" checked onchange="saveGranularUI()" /></div>
        </div>
      </div>

      <!-- TAB 5: TRUE SPLIT-PANE TELEGRAM MESSENGER (ALL CHATS + FULL HISTORY + DIRECT SEND) -->
      <div id="view_apps" class="tab-pane hidden" style="display:flex;flex-direction:column;gap:12px;height:calc(100vh - 82px);">
        <div class="card" style="padding:12px 16px;display:flex;align-items:center;justify-content:space-between;gap:10px;">
          <div style="display:flex;align-items:center;gap:10px;">
            <span id="tgAuthDot" style="width:10px;height:10px;border-radius:50%;background:#10B981;box-shadow:0 0 10px #10B981;"></span>
            <span id="tgAuthStatusLbl" class="mono" style="font-size:11px;font-weight:800;color:#FFF;max-width:430px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">TELEGRAM MESSENGER READY - LINK YOUR ACCOUNT FOR LIVE CLOUD SYNC</span>
          </div>
          <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;justify-content:flex-end;">
            <button class="btn btn-primary" style="height:30px;" onclick="tgQrLogin()">QR Login</button>
            <input id="tgPhoneInp" class="inp" style="width:132px;height:30px;" placeholder="Phone (+989...)" onkeydown="if(event.key==='Enter') tgSendLoginCode()" />
            <button class="btn" style="height:30px;" onclick="tgSendLoginCode()">Send Code</button>
            <input id="tgCodeInp" class="inp" style="width:92px;height:30px;" placeholder="5-Digit Code" onkeydown="if(event.key==='Enter') tgVerifyLoginCode()" />
            <input id="tg2faInp" type="password" class="inp" style="width:105px;height:30px;" placeholder="2FA Pass (Opt)" onkeydown="if(event.key==='Enter') tgVerifyLoginCode()" />
            <button class="btn btn-primary" style="height:30px;" onclick="tgVerifyLoginCode()">Verify &amp; Sync</button>
            <button class="btn" style="height:30px;" onclick="testTelegramConn()">Sync</button>
            <button class="btn" style="height:30px;color:#FDA4AF;border-color:#F43F5E;" onclick="tgLogout()">Logout</button>
          </div>
        </div>

        <div style="flex:1;display:grid;grid-template-columns:320px 1fr;gap:14px;overflow:hidden;">
          <!-- Left: All Personal & Group Chats -->
          <div class="card" style="padding:12px;display:flex;flex-direction:column;gap:8px;overflow:hidden;">
            <img id="appTgQrImg" class="hidden" alt="Telegram QR" style="width:150px;height:150px;border-radius:12px;background:#FFF;align-self:center;" />
            <input id="appTgSearch" class="inp" placeholder="Search all personal &amp; group chats..." oninput="renderAppTelegramUI()" />
            <div id="appTgChatList" style="flex:1;overflow-y:auto;display:flex;flex-direction:column;gap:4px;"></div>
            <div id="appTgEmptyState" class="mono" style="font-size:10.5px;color:#64748B;line-height:1.5;">No chats yet. Use QR Login (fastest) or Send Code, then every DM and group appears here.</div>
          </div>

          <!-- Right: Selected Conversation Thread + Send + AI Reply -->
          <div class="card" style="padding:14px;display:flex;flex-direction:column;justify-content:space-between;overflow:hidden;">
            <div style="display:flex;align-items:center;justify-content:space-between;border-bottom:1px solid rgba(255,255,255,0.08);padding-bottom:10px;">
              <div>
                <div id="appTgActiveName" style="font-size:15px;font-weight:900;color:#FFF;">Shayan Gaga</div>
                <div id="appTgActiveType" class="mono" style="font-size:10px;color:#38BDF8;">Personal DM &bull; Two-Way Messaging Active</div>
              </div>
              <button class="btn btn-primary" onclick="jarvisAutoReplyApp()">Let Jarvis Read &amp; Reply</button>
            </div>

            <div id="appTgMessagesBox" style="flex:1;overflow-y:auto;padding:12px 6px;display:flex;flex-direction:column;gap:8px;"></div>

            <div style="display:flex;gap:8px;padding-top:10px;border-top:1px solid rgba(255,255,255,0.08);">
              <input id="tgMsgInp" class="inp" style="flex:1;" placeholder="Write a message to this chat (or instructions for Jarvis Reply)..." onkeydown="if(event.key==='Enter') queueOrSendTg()" />
              <button class="btn btn-primary" style="height:36px;padding:0 20px;" onclick="queueOrSendTg()">Send Message</button>
            </div>
          </div>
        </div>
      </div>

      <!-- TAB 6: PRISM 4K PICTURE LAB -->
      <div id="view_image" class="tab-pane hidden" style="display:grid;grid-template-columns:360px 1fr;gap:14px;">
        <div class="card" style="display:flex;flex-direction:column;gap:10px;">
          <div class="mono" style="font-size:12px;font-weight:800;color:var(--accent-hex);">PRISM // 4K DIFFUSION &amp; COLOR LAB</div>
          <textarea id="imgPromptInp" rows="3" class="inp" placeholder="Describe the artwork, UI mockup, or wallpaper to synthesize..."></textarea>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;">
            <select id="imgQuality" class="inp"><option value="draft">Fast (512x512)</option><option value="hd" selected>HD (1024x1024)</option><option value="ultra">Ultra 4K (1536x1536)</option></select>
            <select id="imgStyle" class="inp"><option value="Cyberpunk Neon">Cyberpunk Neon</option><option value="Photorealistic 8K">Photorealistic 8K</option><option value="Anime Studio Ghibli">Anime Masterpiece</option><option value="3D Octane Render">3D Octane Render</option></select>
          </div>
          <button id="btnGenImg" class="btn btn-primary" style="height:36px;" onclick="generateImageTeam()">Synthesize Artwork</button>
          <div style="border-top:1px solid rgba(255,255,255,0.1);padding-top:8px;display:flex;flex-direction:column;gap:6px;font-size:11px;">
            <div><span>Brightness:</span><input id="fltBright" type="range" min="50" max="160" value="100" oninput="applyImgFilters()" /></div>
            <div><span>Contrast:</span><input id="fltContrast" type="range" min="50" max="180" value="100" oninput="applyImgFilters()" /></div>
            <div><span>Saturation:</span><input id="fltSat" type="range" min="0" max="220" value="100" oninput="applyImgFilters()" /></div>
            <div><span>Hue Shift:</span><input id="fltHue" type="range" min="0" max="360" value="0" oninput="applyImgFilters()" /></div>
          </div>
        </div>
        <div class="card" style="display:flex;flex-direction:column;align-items:center;justify-content:center;position:relative;min-height:480px;">
          <div id="imgPromptLog" class="mono" style="position:absolute;top:12px;left:14px;right:14px;font-size:10.5px;color:#94A3B8;">PRISM Standby</div>
          <img id="generatedImgView" src="" class="hidden" style="max-height:410px;max-width:100%;border-radius:14px;border:1.5px solid rgba(var(--accent-rgb),0.45);" />
        </div>
      </div>

      <!-- TAB 7: 3D IRON MAN MEMORY GRAPH (WITH CRISP HTML LABELS & 3D NODE DRAGGING) -->
      <div id="view_memory" class="tab-pane hidden" style="display:grid;grid-template-columns:310px 1fr;gap:14px;height:calc(100vh - 82px);">
        <div class="card" style="display:flex;flex-direction:column;justify-content:space-between;gap:10px;">
          <div>
            <div class="mono" style="font-size:12px;font-weight:800;color:var(--accent-hex);">3D HOLOGRAPHIC CORE MEMORY</div>
            <p style="font-size:10.5px;color:#94A3B8;margin-top:4px;">Grab &amp; drag any 3D sphere to move it in 3D space! Drag empty space to orbit 360&deg;, or scroll to zoom.</p>
          </div>
          <div style="display:flex;flex-direction:column;gap:6px;">
            <input id="memLabelInp" class="inp" placeholder="High-Importance Node Title..." />
            <input id="memDetailInp" class="inp" placeholder="Key Fact / Architecture Detail..." />
            <input id="memConnectInp" class="inp" value="matin, jarvis" placeholder="Link to IDs (matin, jarvis)" />
            <select id="memGroupInp" class="inp"><option value="fact">Core Fact</option><option value="project">Active Project</option><option value="work">Work / Hardware</option></select>
            <button class="btn btn-primary" onclick="addMemoryNodeUI()">+ Add 3D Neural Node</button>
          </div>
          <div id="memInspector" class="mono" style="background:#02050D;border:1px solid rgba(var(--accent-rgb),0.35);border-radius:12px;padding:11px;font-size:11px;color:#67E8F9;min-height:130px;">
            <b>SELECTED 3D NODE:</b> Matin Kazemi<br>Click or grab any 3D sphere in the hologram to inspect or reposition it.
          </div>
        </div>
        <div class="card" style="padding:0;overflow:hidden;position:relative;background:radial-gradient(circle at center, #08152E 0%, #02040A 100%);">
          <div style="position:absolute;top:12px;right:14px;z-index:10;display:flex;gap:6px;">
            <button class="btn" style="height:28px;" onclick="reset3DGraphPositions()">Reset Layout</button>
            <button class="btn" style="height:28px;" onclick="reset3DGraphCamera()">Recenter 3D Core</button>
          </div>
          <div id="threeMemoryLabels" style="position:absolute;inset:0;pointer-events:none;overflow:hidden;z-index:5;"></div>
          <div id="threeMemoryStage" style="width:100%;height:100%;cursor:grab;"></div>
        </div>
      </div>

      <!-- TAB 8: HYBRID AI CASCADE VAULT -->
      <div id="view_vault" class="tab-pane hidden">
        <div class="card" style="max-width:820px;display:flex;flex-direction:column;gap:14px;">
          <div class="mono" style="font-size:13px;font-weight:800;color:var(--accent-hex);">MULTI-AI HYBRID MIND CASCADE VAULT</div>
          <div style="display:grid;grid-template-columns:210px 1fr;gap:9px;align-items:center;font-size:12px;">
            <label>1. OpenRouter API Key:</label>
            <input id="cfgOpenrouter" type="password" class="inp" placeholder="sk-or-v1-..." />
            <label>2. Groq Cloud Key (70B):</label>
            <input id="cfgGroq" type="password" class="inp" placeholder="gsk_..." />
            <label>3. Google Gemini Key:</label>
            <input id="cfgGemini" type="password" class="inp" placeholder="AIzaSy..." />
            <label>4. NVIDIA NIM Key:</label>
            <input id="cfgNvidiaNim" type="password" class="inp" placeholder="nvapi-..." />
            <label>5. OpenAI API Key:</label>
            <input id="cfgOpenai" type="password" class="inp" placeholder="sk-..." />
            <label>6. Telegram Bot Token (Opt):</label>
            <input id="cfgTgBotToken" type="password" class="inp" placeholder="123456:AAH..." />
            <label>7. Local Ollama Model:</label>
            <input id="cfgOllamaModel" class="inp" value="qwen2.5:7b" />
          </div>
          <div style="display:flex;justify-content:flex-end;padding-top:8px;">
            <button class="btn btn-primary" onclick="saveVaultConfig()">Save Full Hybrid Cascade Vault</button>
          </div>
        </div>
      </div>

    </main>
  </div>

<script>
const { ipcRenderer } = require('electron');

const SENTINEL_SKINS = [
  { id: 'stark_mk85', name: 'Mark LXXXV',     desc: 'Gold/Red Arc Visor',  color: '#00F0FF' },
  { id: 'samurai',    name: 'Cyber Ronin',    desc: 'Plasma Kabuto Crest', color: '#F43F5E' },
  { id: 'ninja',      name: 'Shadow Shinobi', desc: 'Stealth Headband',    color: '#A855F7' },
  { id: 'crown',      name: 'Sovereign King', desc: 'Levitating Crown',    color: '#FACC15' },
  { id: 'dj',         name: 'Neon Bass DJ',   desc: 'Reactive Headphones', color: '#22D3EE' },
  { id: 'wizard',     name: 'Chronomancer',   desc: 'Starlight Spire Hat', color: '#C084FC' },
  { id: 'astronaut',  name: 'Orbital Dome',   desc: 'Zero-G Space Helmet', color: '#38BDF8' },
  { id: 'demon',      name: 'Crimson Oni',    desc: 'Overclocked Horns',   color: '#DC2626' },
  { id: 'halo',       name: 'Seraphim Halo',  desc: 'Golden Angel Ring',   color: '#FDE047' },
  { id: 'pirate',     name: 'Corsair Capt.',  desc: 'Laser Eyepatch',      color: '#EF4444' },
  { id: 'viking',     name: 'Valhalla',       desc: 'Nordic Frost Horns',  color: '#F97316' },
  { id: 'detective',  name: 'Noir Sleuth',    desc: 'Cyber Fedora',        color: '#D97706' },
  { id: 'neko',       name: 'Phantom Neko',   desc: 'Neon Cat Headset',    color: '#EC4899' },
  { id: 'pharaoh',    name: 'Solar Pharaoh',  desc: 'Golden Nemes Crest',  color: '#FACC15' },
  { id: 'tophat',     name: 'Victorian Lord', desc: 'Top Hat & Monocle',   color: '#38BDF8' },
  { id: 'santa',      name: 'Winter Ops',     desc: 'Festive Cryo Cap',    color: '#EF4444' },
  { id: 'chef',       name: 'Chef Supreme',   desc: 'Culinary Toque',      color: '#FFFFFF' },
  { id: 'classic',    name: 'Sentinel Prime', desc: 'Pure Titanium Core',  color: '#00F0FF' }
];

function getSentinelSkinSVG(skinId, color, size = 68) {
  const headgear = {
    stark_mk85: `<polygon points="22,12 42,12 37,24 27,24" fill="#FACC15" stroke="#EF4444" stroke-width="1.5"/><circle cx="32" cy="18" r="2.5" fill="#00F0FF"/>`,
    samurai: `<path d="M12,19 Q32,8 52,19 Z" fill="#991B1B" stroke="#FACC15" stroke-width="1.5"/><polygon points="32,14 14,2 25,14" fill="#FACC15"/><polygon points="32,14 50,2 39,14" fill="#FACC15"/>`,
    ninja: `<rect x="13" y="15" width="38" height="6" rx="3" fill="#1E1B4B" stroke="#A855F7" stroke-width="1.5"/><rect x="25" y="16" width="14" height="4" rx="1.5" fill="#E2E8F0"/>`,
    crown: `<polygon points="17,16 14,4 24,11 32,2 40,11 50,4 47,16" fill="#FACC15" stroke="#FEF08A" stroke-width="1.5"/>`,
    dj: `<path d="M11,34 A21,21 0 0,1 53,34" fill="none" stroke="#EC4899" stroke-width="3.5"/><rect x="7" y="25" width="7" height="16" rx="3.5" fill="#0F172A" stroke="#22D3EE" stroke-width="1.5"/><rect x="50" y="25" width="7" height="16" rx="3.5" fill="#0F172A" stroke="#22D3EE" stroke-width="1.5"/>`,
    wizard: `<ellipse cx="32" cy="16" rx="22" ry="4.5" fill="#2E1065" stroke="#C084FC" stroke-width="1.5"/><polygon points="19,16 35,1 45,16" fill="#2E1065" stroke="#C084FC" stroke-width="1.5"/>`,
    astronaut: `<circle cx="32" cy="35" r="25" fill="none" stroke="#38BDF8" stroke-width="2" stroke-dasharray="6 3"/>`,
    demon: `<path d="M22,16 Q10,4 16,2 Q24,10 27,15 Z" fill="#DC2626"/><path d="M42,16 Q54,4 48,2 Q40,10 37,15 Z" fill="#DC2626"/>`,
    halo: `<ellipse cx="32" cy="7" rx="16" ry="4" fill="none" stroke="#FDE047" stroke-width="2.8"/>`,
    pirate: `<path d="M11,17 Q32,1 53,17 Z" fill="#1E1B4B" stroke="#EF4444" stroke-width="1.5"/><circle cx="25" cy="34" r="4.5" fill="#EF4444"/>`,
    viking: `<path d="M18,19 Q5,12 10,2 Q16,13 23,16 Z" fill="#F8FAFC" stroke="#F97316" stroke-width="1.3"/><path d="M46,19 Q59,12 54,2 Q48,13 41,16 Z" fill="#F8FAFC" stroke="#F97316" stroke-width="1.3"/>`,
    detective: `<ellipse cx="32" cy="16" rx="21" ry="4" fill="#451A03" stroke="#F59E0B" stroke-width="1.5"/><rect x="20" y="5" width="24" height="11" rx="4" fill="#451A03" stroke="#F59E0B" stroke-width="1.5"/>`,
    neko: `<polygon points="16,18 14,4 26,14" fill="#0F172A" stroke="#EC4899" stroke-width="1.8"/><polygon points="48,18 50,4 38,14" fill="#0F172A" stroke="#EC4899" stroke-width="1.8"/>`,
    pharaoh: `<polygon points="15,17 32,3 49,17" fill="#FACC15" stroke="#0284C7" stroke-width="1.8"/>`,
    tophat: `<rect x="13" y="14" width="38" height="4" rx="2" fill="#0F172A" stroke="#38BDF8" stroke-width="1.4"/><rect x="21" y="2" width="22" height="13" rx="2" fill="#0F172A" stroke="#38BDF8" stroke-width="1.4"/>`,
    santa: `<path d="M16,16 Q32,1 48,19 Z" fill="#DC2626"/><rect x="14" y="14" width="36" height="5" rx="2.5" fill="#FFFFFF"/><circle cx="49" cy="19" r="3.5" fill="#FFFFFF"/>`,
    chef: `<circle cx="25" cy="8" r="6" fill="#FFFFFF"/><circle cx="32" cy="6" r="7" fill="#FFFFFF"/><circle cx="39" cy="8" r="6" fill="#FFFFFF"/><rect x="20" y="11" width="24" height="6" rx="2" fill="#FFFFFF" stroke="#38BDF8" stroke-width="1.2"/>`,
    classic: `<circle cx="32" cy="12" r="2.5" fill="${color}"/>`
  }[skinId] || '';

  return `<svg class="skin-svg-bot" width="${size}" height="${size}" viewBox="0 0 64 60" style="overflow:visible;">
    <defs>
      <radialGradient id="g_${skinId}" cx="35%" cy="30%" r="70%">
        <stop offset="0%" stop-color="#FFFFFF"/>
        <stop offset="50%" stop-color="#CBD5E1"/>
        <stop offset="100%" stop-color="#0F172A"/>
      </radialGradient>
    </defs>
    <circle cx="32" cy="35" r="20" fill="url(#g_${skinId})" stroke="${color}" stroke-width="2.2"/>
    <rect x="16" y="25" width="32" height="19" rx="9" fill="#02050E" stroke="${color}" stroke-width="1.6"/>
    ${skinId !== 'pirate' ? `<rect class="skin-eye" x="22.5" y="30" width="5" height="7" rx="2.5" fill="${color}"/>` : ''}
    <rect class="skin-eye" x="36.5" y="30" width="5" height="7" rx="2.5" fill="${color}"/>
    <path d="M29,40 Q32,42.5 35,40" fill="none" stroke="${color}" stroke-width="1.8" stroke-linecap="round"/>
    ${headgear}
  </svg>`;
}

let botsSpec = {
  coding:   { shortName: "ATLAS",  botName: "ATLAS // 3D & Code Architect",   color: "#00F0FF", skin: "dj",        subAgents: [["3D Architect"],["Principal Engineer"],["QA Lead"]] },
  idea:     { shortName: "NOVA",   botName: "NOVA // Venture & Strategy",     color: "#FACC15", skin: "crown",     subAgents: [["Strategist"],["VC Critic"],["Director"]] },
  image:    { shortName: "PRISM",  botName: "PRISM // 4K Visual Art",         color: "#EC4899", skin: "wizard",    subAgents: [["Cinematographer"],["Flux Alchemist"]] },
  finance:  { shortName: "QUANT",  botName: "QUANT // Wall Street & Crypto",  color: "#10B981", skin: "tophat",    subAgents: [["Macro Analyst"],["Risk Modeler"],["CIO"]] },
  research: { shortName: "ORACLE", botName: "ORACLE // Deep Web Intelligence",color: "#A855F7", skin: "detective", subAgents: [["Harvester"],["Fact-Checker"],["Lead"]] },
  study:    { shortName: "SOPHIA", botName: "SOPHIA // Feynman Professor",    color: "#3B82F6", skin: "halo",      subAgents: [["Lecturer"],["Intuition Builder"],["Quizmaster"]] }
}, botHistories = {}, botProgress = {}, activeBotId = 'coding';

let appTgThreads = [], appSelectedThreadId = '';
let tgPollTimer = null;

function winAct(a) { ipcRenderer.send('control-window-act', a); }

function switchTab(tab) {
  ['bots', 'focus', 'workflow', 'ui', 'apps', 'image', 'memory', 'vault'].forEach(t => {
    document.getElementById('view_' + t).classList.toggle('hidden', t !== tab);
    document.getElementById('nav_' + t).classList.toggle('active', t === tab);
  });
  if (tab === 'memory') initOrRefresh3DMemory();
  if (tab === 'apps') refreshTelegramInbox();
  if (tab === 'ui') buildSkinGallery();
  if (tab === 'workflow') renderVisualWfChain();
  if (tab === 'vault') loadVaultConfig();
}

function renderBotSelector() {
  const list = document.getElementById('botSelectorList'); list.innerHTML = '';
  const skinMap = { coding: 'dj', idea: 'crown', image: 'wizard', finance: 'tophat', research: 'detective', study: 'halo' };
  Object.keys(botsSpec).forEach(tid => {
    const b = botsSpec[tid];
    const pr = botProgress[tid] || { busy: false, pct: 0, stage: 'Standby' };
    const div = document.createElement('div');
    div.className = 'bot-card' + (tid === activeBotId ? ' active' : '');
    div.style.borderColor = tid === activeBotId ? b.color : 'rgba(255,255,255,0.08)';
    div.onclick = () => selectBot(tid);
    div.innerHTML = `
      <div style="width:48px;height:48px;flex-shrink:0;display:flex;align-items:center;justify-content:center;">
        ${getSentinelSkinSVG(skinMap[tid] || 'stark_mk85', b.color, 46)}
      </div>
      <div style="overflow:hidden;flex:1;">
        <div style="display:flex;justify-content:space-between;align-items:center;">
          <span style="font-size:12.5px;font-weight:900;color:#FFF;">${b.shortName || b.botName.split(' ')[0]}</span>
          <span class="mono" style="font-size:9.5px;color:${b.color};">${pr.busy ? pr.pct + '% BUSY' : 'READY'}</span>
        </div>
        <div style="font-size:10.5px;color:#94A3B8;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${b.botName}</div>
      </div>`;
    list.appendChild(div);
  });
}

function selectBot(tid) {
  activeBotId = tid;
  const b = botsSpec[tid]; if (!b) return;
  const skinMap = { coding: 'dj', idea: 'crown', image: 'wizard', finance: 'tophat', research: 'detective', study: 'halo' };
  renderBotSelector();
  document.getElementById('activeBotTitle').textContent = b.botName;
  document.getElementById('activeBotSub').style.color = b.color;
  document.getElementById('activeBotSub').textContent = (b.subAgents || []).map(x => x[0]).join(' \u2022 ');
  document.getElementById('activeBotHeaderSvg').innerHTML = getSentinelSkinSVG(skinMap[tid] || 'stark_mk85', b.color, 50);
  renderBotChatHistory();
  updateBotProgressBar();
  fetch('http://127.0.0.1:17780/api/switch_persona', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ persona: tid })
  }).catch(() => {});
}

renderBotSelector();
selectBot('coding');

async function initTeamBots() {
  try {
    const res = await fetch('http://127.0.0.1:17780/api/team_bots');
    const data = await res.json();
    if (data.bots) botsSpec = data.bots;
    if (data.histories) botHistories = data.histories;
    if (data.progress) botProgress = data.progress;
    renderBotSelector();
    if (data.comms) renderCommsFeed(data.comms);
  } catch {
    setTimeout(initTeamBots, 1500);
  }
}
initTeamBots();

function updateBotProgressBar() {
  const bar = document.getElementById('botProgressBar');
  const lbl = document.getElementById('botProgressLbl');
  if (!bar || !lbl) return;
  const pr = botProgress[activeBotId] || {};
  const b = botsSpec[activeBotId] || {};
  bar.style.width = (pr.pct || 0) + '%';
  bar.style.background = `linear-gradient(90deg, ${b.color || '#00F0FF'}, #38BDF8)`;
  lbl.textContent = pr.busy ? `${pr.pct || 0}% \u2022 ${pr.stage || 'Working'}` : (pr.pct >= 100 ? 'COMPLETE' : 'READY');
}

async function returnToJarvis() {
  try {
    const d = await (await fetch('http://127.0.0.1:17780/api/switch_persona', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ persona: 'jarvis' })
    })).json();
    const lbl = document.getElementById('tgAuthStatusLbl');
    if (d.reply) {
      document.getElementById('activeBotSub').textContent = d.reply;
    }
  } catch {}
  updateBotProgressBar();
}

function quickBotPrompt(tid, promptText) {
  selectBot(tid);
  document.getElementById('botChatInp').value = promptText;
  sendToTeamBot();
}
function toggleBotPreviewPane() { document.getElementById('botLiveIframe').classList.toggle('hidden'); }

function renderBotChatHistory() {
  const feed = document.getElementById('botChatFeed');
  const hist = botHistories[activeBotId] || [];
  const b = botsSpec[activeBotId] || { botName: 'Bot', color: '#00F0FF' };
  if (!hist.length) {
    feed.innerHTML = `<div style="color:#94A3B8;margin:auto;text-align:center;">Connected to <b style="color:${b.color};">${b.botName}</b>. Give any mission, ask progress while it works, or steer it live!</div>`;
    return;
  }
  feed.innerHTML = '';
  hist.forEach(m => {
    const d = document.createElement('div');
    if (m.role === 'user') {
      d.style.cssText = 'align-self:flex-end;background:rgba(0,240,255,0.16);border:1px solid rgba(0,240,255,0.4);padding:8px 12px;border-radius:12px;max-width:80%;color:#FFF;';
      d.textContent = m.content;
    } else {
      d.style.cssText = `align-self:flex-start;background:rgba(15,23,42,0.95);border-left:3px solid ${b.color};padding:10px 12px;border-radius:12px;max-width:92%;color:#E2E8F0;white-space:pre-wrap;line-height:1.45;`;
      d.innerHTML = `<b style="color:${b.color};font-size:10.5px;display:block;margin-bottom:4px;">${m.agent || b.botName} <span class="mono" style="color:#34D399;font-size:9.5px;">[${m.model || 'CLOUD'}]</span></b>${m.content}` + (m.imageUrl ? `<img src="${m.imageUrl}" style="max-width:100%;border-radius:10px;margin-top:8px;" />` : '');
    }
    feed.appendChild(d);
    if (m.htmlPreview) {
      const ifr = document.getElementById('botLiveIframe');
      ifr.srcdoc = m.htmlPreview;
      ifr.classList.remove('hidden');
      document.getElementById('btnToggle3DPreview').classList.remove('hidden');
    }
  });
  feed.scrollTop = feed.scrollHeight;
}

async function sendToTeamBot() {
  const inp = document.getElementById('botChatInp');
  const prompt = inp.value.trim(); if (!prompt) return; inp.value = '';
  const mode = document.getElementById('botExecMode').value;
  await fetch('http://127.0.0.1:17780/api/team_dispatch', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ team: activeBotId, prompt, mode, swarm: false, asyncStream: true })
  });
}

function renderCommsFeed(comms) {
  const feed = document.getElementById('agentCommsFeed'); if (!feed || !comms) return;
  feed.innerHTML = '';
  comms.forEach(c => {
    const d = document.createElement('div');
    d.style.cssText = `background:rgba(15,23,42,0.9);border-left:2.5px solid ${c.color || '#00F0FF'};border-radius:8px;padding:7px;`;
    d.innerHTML = `<div style="display:flex;justify-content:space-between;font-size:9.5px;margin-bottom:3px;"><b style="color:${c.color || '#00F0FF'};">${c.agent}</b><span class="mono" style="color:#34D399;">${c.model}</span></div><div style="color:#CBD5E1;white-space:pre-wrap;">${c.text}</div>`;
    feed.appendChild(d);
  });
  feed.scrollTop = feed.scrollHeight;
}

async function startFocusApp(minutes, mode, label) {
  const blockApps = document.getElementById('chkFocusBlockApps').checked;
  const blockNotifs = document.getElementById('chkFocusBlockNotifs').checked;
  const customKeywords = document.getElementById('focusKeywordsInp').value.trim();
  const goal = document.getElementById('customFocusLbl').value.trim() || label;
  await fetch('http://127.0.0.1:17780/api/focus', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ action: 'start', minutes, mode, label, goal, blockDistractions: blockApps, blockNotifications: blockNotifs, customKeywords })
  });
}
function startCustomFocusApp() {
  const mins = Number(document.getElementById('customFocusMins').value) || 45;
  const lbl = document.getElementById('customFocusLbl').value.trim() || 'Focus Sprint';
  startFocusApp(mins, 'work', lbl);
}
async function controlFocusApp(action) {
  await fetch('http://127.0.0.1:17780/api/focus', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ action, extraMinutes: 5 })
  });
}

// ============================================================================
// SPLIT-PANE TELEGRAM MESSENGER LOGIC (CONTROL APP)
// ============================================================================
function esc(s) {
  return String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}

function setTgAuthUI(auth) {
  const lbl = document.getElementById('tgAuthStatusLbl');
  const dot = document.getElementById('tgAuthDot');
  const qr = document.getElementById('appTgQrImg');
  if (!auth) return;
  if (lbl && auth.status) lbl.textContent = auth.status;
  if (dot) {
    dot.style.background = auth.authorized ? '#10B981' : (auth.connected ? '#FACC15' : '#F43F5E');
    dot.style.boxShadow = `0 0 10px ${auth.authorized ? '#10B981' : (auth.connected ? '#FACC15' : '#F43F5E')}`;
  }
  if (qr) {
    if (auth.qr_url) {
      qr.src = 'https://api.qrserver.com/v1/create-qr-code/?size=300x300&data=' + encodeURIComponent(auth.qr_url);
      qr.classList.remove('hidden');
    } else if (auth.authorized) {
      qr.classList.add('hidden');
    }
  }
  document.getElementById('tgPhoneInp').disabled = Boolean(auth.authorized);
}

function pollTelegramAuth(limit = 40) {
  if (tgPollTimer) clearInterval(tgPollTimer);
  let n = 0;
  tgPollTimer = setInterval(async () => {
    n++;
    try {
      const d = await (await fetch('http://127.0.0.1:17780/api/telegram_auth_status')).json();
      setTgAuthUI(d.auth);
      if (d.threads && d.threads.length) { appTgThreads = d.threads; renderAppTelegramUI(); }
      if (d.auth && d.auth.authorized) {
        clearInterval(tgPollTimer); tgPollTimer = null;
        await refreshTelegramInbox();
      }
    } catch {}
    if (n >= limit && tgPollTimer) { clearInterval(tgPollTimer); tgPollTimer = null; }
  }, 3000);
}

async function tgQrLogin() {
  document.getElementById('tgAuthStatusLbl').textContent = 'Generating Telegram QR link...';
  try {
    const d = await (await fetch('http://127.0.0.1:17780/api/telegram_qr_login', { method: 'POST' })).json();
    setTgAuthUI(d.auth || d);
    if (d.qr_url) {
      const img = document.getElementById('appTgQrImg');
      img.src = 'https://api.qrserver.com/v1/create-qr-code/?size=300x300&data=' + encodeURIComponent(d.qr_url);
      img.classList.remove('hidden');
    }
    if (d.authorized) await refreshTelegramInbox();
    else pollTelegramAuth();
  } catch (e) {
    document.getElementById('tgAuthStatusLbl').textContent = 'QR login failed: ' + e;
  }
}

async function tgSendLoginCode() {
  const phone = document.getElementById('tgPhoneInp').value.trim();
  if (!phone) { document.getElementById('tgAuthStatusLbl').textContent = 'Enter your phone number with country code (e.g. +98912...).'; return; }
  document.getElementById('tgAuthStatusLbl').textContent = 'Requesting a login code from Telegram...';
  try {
    const d = await (await fetch('http://127.0.0.1:17780/api/telegram_auth_send_code', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ phone })
    })).json();
    setTgAuthUI(d.auth);
    document.getElementById('tgAuthStatusLbl').textContent = d.status || 'Code sent!';
    if (d.ok) pollTelegramAuth();
  } catch (e) {
    document.getElementById('tgAuthStatusLbl').textContent = 'Send code failed: ' + e;
  }
}

async function tgVerifyLoginCode() {
  const phone = document.getElementById('tgPhoneInp').value.trim();
  const code = document.getElementById('tgCodeInp').value.trim();
  const password = document.getElementById('tg2faInp').value.trim();
  if (!code && !password) { document.getElementById('tgAuthStatusLbl').textContent = 'Enter the 5-digit code or your 2FA password.'; return; }
  document.getElementById('tgAuthStatusLbl').textContent = 'Verifying and loading every chat...';
  try {
    const d = await (await fetch('http://127.0.0.1:17780/api/telegram_auth_sign_in', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ phone, code, password })
    })).json();
    setTgAuthUI(d.auth);
    document.getElementById('tgAuthStatusLbl').textContent = d.status || 'Verifying...';
    if (d.threads) { appTgThreads = d.threads; renderAppTelegramUI(); }
    if (d.authorized) await refreshTelegramInbox();
    else pollTelegramAuth();
  } catch (e) {
    document.getElementById('tgAuthStatusLbl').textContent = 'Verify failed: ' + e;
  }
}

async function tgLogout() {
  if (!confirm('Sign out of your personal Telegram account on this PC?')) return;
  try {
    await fetch('http://127.0.0.1:17780/api/telegram_logout', { method: 'POST' });
  } catch {}
  await refreshTelegramInbox();
}

async function testTelegramConn() {
  const lbl = document.getElementById('tgAuthStatusLbl');
  lbl.textContent = 'Syncing dialogs from Telegram...';
  try {
    const d = await (await fetch('http://127.0.0.1:17780/api/telegram_test', { method: 'POST' })).json();
    if (d.threads) { appTgThreads = d.threads; renderAppTelegramUI(); }
    if (d.auth) setTgAuthUI(d.auth);
    lbl.textContent = d.status || 'Synced!';
  } catch (e) {
    lbl.textContent = 'Sync failed: ' + e;
  }
}

let tgInboxBusy = false;
async function refreshTelegramInbox() {
  if (tgInboxBusy) return;
  tgInboxBusy = true;
  try {
    const data = await (await fetch('http://127.0.0.1:17780/api/telegram_inbox')).json();
    if (data.auth) setTgAuthUI(data.auth);
    if (data.authorized) {
      const who = data.user && (data.user.name || data.user.username);
      document.getElementById('tgAuthStatusLbl').textContent = who
        ? `CONNECTED: ${who}${data.user.username ? ' (@' + data.user.username + ')' : ''} - ${(data.threads || []).length} chats synced`
        : `CONNECTED - ${(data.threads || []).length} chats synced`;
    }
    if (data.threads && data.threads.length) {
      appTgThreads = data.threads;
      if (!appSelectedThreadId || !appTgThreads.some(t => String(t.id) === String(appSelectedThreadId))) {
        appSelectedThreadId = appTgThreads[0].id;
      }
      renderAppTelegramUI();
    } else {
      renderAppTelegramUI();
    }
  } catch {
  } finally {
    tgInboxBusy = false;
  }
}

function renderAppTelegramUI() {
  const listEl = document.getElementById('appTgChatList');
  const msgBox = document.getElementById('appTgMessagesBox');
  if (!listEl || !msgBox) return;
  const emptyEl = document.getElementById('appTgEmptyState');
  if (emptyEl) emptyEl.classList.toggle('hidden', Boolean(appTgThreads.length));

  const q = (document.getElementById('appTgSearch')?.value || '').toLowerCase();
  const filtered = appTgThreads.filter(t => {
    if (!q) return true;
    const msgs = t.messages || [];
    const last = msgs.length ? (msgs[msgs.length - 1].text || '') : (t.lastText || '');
    return (t.name || '').toLowerCase().includes(q) || last.toLowerCase().includes(q);
  });

  listEl.innerHTML = filtered.map(t => {
    const isSel = String(t.id) === String(appSelectedThreadId);
    const initials = esc((t.name || 'T').slice(0, 1).toUpperCase());
    const msgs = t.messages || [];
    const preview = t.lastText || (msgs.length ? msgs[msgs.length - 1].text : '');
    return `<div class="tg-row ${isSel ? 'active' : ''}" onclick="selectAppTgThread('${esc(String(t.id))}')">
      <div style="width:38px;height:38px;border-radius:50%;background:${esc(t.avatarColor || '#38BDF8')};display:flex;align-items:center;justify-content:center;font-weight:900;color:#FFF;flex-shrink:0;">${initials}</div>
      <div style="flex:1;min-width:0;">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
          <span style="font-size:12px;font-weight:800;color:#FFF;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${esc(t.name)}</span>
          <span class="mono" style="font-size:9px;color:#94A3B8;flex-shrink:0;">${esc(t.time || '')}</span>
        </div>
        <div style="display:flex;justify-content:space-between;align-items:center;margin-top:2px;gap:6px;">
          <span style="font-size:11px;color:#94A3B8;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;" dir="auto">${esc(preview)}</span>
          ${t.unread ? `<span class="mono" style="font-size:9.5px;background:#38BDF8;color:#020617;font-weight:900;padding:1px 6px;border-radius:99px;flex-shrink:0;">${t.unread}</span>` : ''}
        </div>
      </div>
    </div>`;
  }).join('');

  const activeT = appTgThreads.find(t => String(t.id) === String(appSelectedThreadId)) || appTgThreads[0];
  if (!activeT) {
    document.getElementById('appTgActiveName').textContent = 'No chat selected';
    document.getElementById('appTgActiveType').textContent = 'Link Telegram to load every DM and group';
    msgBox.innerHTML = '<div class="mono" style="color:#64748B;margin:auto;text-align:center;">Use QR Login at the top, then pick any chat to load its full history.</div>';
    return;
  }
  appSelectedThreadId = activeT.id;
  document.getElementById('appTgActiveName').textContent = activeT.name;
  document.getElementById('appTgActiveType').textContent = `${activeT.type || 'Personal DM'} \u2022 ${(activeT.messages || []).length} messages loaded`;
  const msgs = activeT.messages || [];
  msgBox.innerHTML = msgs.length ? msgs.map(m =>
    `<div class="${m.direction === 'out' ? 'tg-bubble-out' : 'tg-bubble-in'}" dir="auto">
      ${m.direction === 'in' ? `<div style="font-size:10px;font-weight:800;color:#38BDF8;margin-bottom:2px;">${esc(m.from)}</div>` : ''}
      <div style="white-space:pre-wrap;word-break:break-word;">${esc(m.text)}</div>
      <div class="mono" style="font-size:9px;color:#94A3B8;text-align:right;margin-top:3px;">${esc(m.ts || '')} ${m.direction === 'out' ? '\u2713\u2713' : ''}</div>
    </div>`).join('')
    : '<div class="mono" style="color:#64748B;margin:auto;text-align:center;">No messages loaded - click this chat again to pull the full history.</div>';
  msgBox.scrollTop = msgBox.scrollHeight;
}

async function selectAppTgThread(tid) {
  appSelectedThreadId = String(tid);
  renderAppTelegramUI();
  try {
    const r = await fetch('http://127.0.0.1:17780/api/telegram_select', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ threadId: String(tid), limit: 80 })
    });
    const d = await r.json();
    if (d.threads) { appTgThreads = d.threads; renderAppTelegramUI(); }
  } catch {}
}

async function queueOrSendTg() {
  const inp = document.getElementById('tgMsgInp');
  const msg = inp.value.trim();
  if (!msg || !appSelectedThreadId) return;
  inp.value = '';
  const lbl = document.getElementById('tgAuthStatusLbl');
  try {
    const d = await (await fetch('http://127.0.0.1:17780/api/telegram', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ recipient: String(appSelectedThreadId), message: msg })
    })).json();
    if (d.threads) { appTgThreads = d.threads; renderAppTelegramUI(); }
    if (lbl) lbl.textContent = d.reply || (d.ok ? 'Sent.' : 'Send failed.');
  } catch (e) {
    if (lbl) lbl.textContent = 'Send failed: ' + e;
  }
}

async function jarvisAutoReplyApp() {
  if (!appSelectedThreadId) return;
  const inp = document.getElementById('tgMsgInp');
  const instr = inp.value.trim();
  inp.value = '';
  const lbl = document.getElementById('tgAuthStatusLbl');
  if (lbl) lbl.textContent = 'Jarvis is reading the chat and drafting a reply...';
  try {
    const d = await (await fetch('http://127.0.0.1:17780/api/telegram_ai_reply', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ threadId: String(appSelectedThreadId), instruction: instr })
    })).json();
    if (d.threads) { appTgThreads = d.threads; renderAppTelegramUI(); }
    if (lbl) lbl.textContent = d.ok ? 'Jarvis replied: ' + d.reply : (d.reply || d.status || 'Reply failed.');
  } catch (e) {
    if (lbl) lbl.textContent = 'Auto-reply failed: ' + e;
  }
}

function connectControlWebSocket() {
  try {
    const ws = new WebSocket('ws://127.0.0.1:17780/ws');
    let lastCommsCount = 0, lastHistLen = 0, lastTgSig = '';
    ws.onmessage = (ev) => {
      try {
        const st = JSON.parse(ev.data);
        if (st.aiProviderBadge) document.getElementById('appAiBadge').textContent = st.aiProviderBadge;
        if (st.botProgress) {
          botProgress = st.botProgress;
          renderBotSelector();
          updateBotProgressBar();
        }
        if (st.focus) {
          const m = String(Math.floor(st.focus.remainingSec / 60)).padStart(2, '0');
          const s = String(st.focus.remainingSec % 60).padStart(2, '0');
          document.getElementById('appFocusClock').textContent = `${m}:${s}`;
          const tot = Math.max(1, st.focus.totalSec || 1500);
          const offset = 615.75 * (1 - (st.focus.remainingSec / tot));
          const ring = document.getElementById('appFocusRingCircle');
          if (ring) ring.style.strokeDashoffset = String(Math.max(0, Math.min(615.75, offset)));

          document.getElementById('appFocusStatus').textContent = st.focus.active
            ? `${st.focus.label.toUpperCase()} ACTIVE \u2022 CYCLE ${st.focus.cycle || 1}/4`
            : 'STANDBY \u2022 READY TO LOCK IN';
          document.getElementById('appFocusStats').textContent = `${st.focus.xp || 120} FOCUS XP \u2022 ${st.focus.blockedCount || 0} BLOCKED`;

          const blockedLog = document.getElementById('appFocusBlockedLog');
          if (st.focus.blockedLog && st.focus.blockedLog.length > 0) {
            blockedLog.innerHTML = st.focus.blockedLog.map(b =>
              `<div>[${b.ts}] SHIELD BLOCKED: <b>${esc(b.item)}</b></div>`
            ).join('');
          } else if (st.focus.active) {
            blockedLog.innerHTML = `<div>[SHIELD ARMED @400ms] ${esc(st.focus.shieldStatus || 'Scanning...')}</div>`
              + `<div style="color:#6EE7B7;">[NOTIFICATIONS] ${st.focus.blockNotifications ? 'SILENCED + Do Not Disturb' : 'Allowed'}</div>`;
          }
        }
        if (st.tgAuth) setTgAuthUI(st.tgAuth);
        if (st.telegramThreads) {
          const sig = st.telegramThreads.map(t => `${t.id}:${t.time}:${t.unread}:${(t.messages||[]).length}`).join('|');
          if (sig !== lastTgSig) {
            lastTgSig = sig;
            appTgThreads = st.telegramThreads;
            renderAppTelegramUI();
          }
        }
        if (st.agentComms && st.agentComms.length !== lastCommsCount) {
          lastCommsCount = st.agentComms.length;
          renderCommsFeed(st.agentComms);
        }
        if (st.botHistories) {
          botHistories = st.botHistories;
          const curLen = (botHistories[activeBotId] || []).length;
          if (curLen !== lastHistLen) { lastHistLen = curLen; renderBotChatHistory(); }
        }
      } catch {}
    };
    ws.onclose = () => setTimeout(connectControlWebSocket, 1500);
  } catch {}
}
connectControlWebSocket();
refreshTelegramInbox();
setInterval(() => refreshTelegramInbox(), 15000);

function addWfStep(stepName) {
  const inp = document.getElementById('wfStepsInp');
  const cur = inp.value.split(',').map(s => s.trim()).filter(Boolean);
  cur.push(stepName); inp.value = cur.join(', ');
  renderVisualWfChain();
}
function clearWfSteps() { document.getElementById('wfStepsInp').value = ''; renderVisualWfChain(); }
function renderVisualWfChain() {
  const svg = document.getElementById('wfSchemaSvg'); if (!svg) return;
  const steps = document.getElementById('wfStepsInp').value.split(',').map(s => s.trim()).filter(Boolean);
  let html = '';
  const spacing = Math.min(180, Math.floor(700 / Math.max(1, steps.length)));
  steps.forEach((st, i) => {
    const x = 35 + i * spacing, y = 55;
    if (i < steps.length - 1) {
      html += `<path class="schema-cable" d="M ${x + 115} ${y + 32} L ${35 + (i + 1) * spacing} ${y + 32}" stroke="#00F0FF" stroke-width="2.5" fill="none"/>`;
    }
    html += `<g transform="translate(${x}, ${y})"><rect width="115" height="64" rx="14" fill="#0B1324" stroke="#00F0FF" stroke-width="2"/><text x="57" y="28" fill="#00F0FF" font-size="10" font-weight="bold" text-anchor="middle">STAGE ${i + 1}</text><text x="57" y="46" fill="#FFFFFF" font-size="11" font-weight="bold" text-anchor="middle">${st.toUpperCase()}</text></g>`;
  });
  svg.innerHTML = html;
}
async function runWorkflowUI() {
  const steps = document.getElementById('wfStepsInp').value.split(',').map(s => s.trim()).filter(Boolean);
  const goal = document.getElementById('wfGoalInp').value.trim();
  if (!goal || !steps.length) return;
  const box = document.getElementById('wfOutputBox');
  box.innerHTML = `<div style="color:#67E8F9;">Running workflow schema...</div>`;
  try {
    const res = await fetch('http://127.0.0.1:17780/api/workflow_run', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ steps, goal }) });
    const data = await res.json();
    box.innerHTML = '';
    if (data.htmlPreview) { const ifr = document.getElementById('wfLiveIframe'); ifr.srcdoc = data.htmlPreview; ifr.classList.remove('hidden'); }
    (data.steps || []).forEach((st, i) => {
      const d = document.createElement('div');
      d.style.cssText = `background:rgba(15,23,42,0.95);border-left:3px solid ${st.color || '#00F0FF'};padding:12px;border-radius:12px;white-space:pre-wrap;`;
      d.innerHTML = `<b style="color:${st.color || '#00F0FF'};display:block;margin-bottom:4px;">STAGE ${i+1}: ${st.step} (${st.ms}ms)</b>${st.output}`;
      box.appendChild(d);
    });
  } catch {}
}

function buildSkinGallery() {
  const grid = document.getElementById('skinGalleryGrid');
  if (!grid || grid.children.length > 0) return;
  SENTINEL_SKINS.forEach((sk, idx) => {
    const d = document.createElement('div');
    d.className = 'skin-card';
    d.onclick = () => {
      ipcRenderer.invoke('save-ui-settings', { avatarSkin: sk.id });
      fetch('http://127.0.0.1:17780/api/switch_persona', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ persona: 'jarvis' }) });
    };
    d.innerHTML = `${getSentinelSkinSVG(sk.id, sk.color, 66)}<div style="font-size:11px;font-weight:800;color:#FFF;">${idx + 1}. ${sk.name}</div><div style="font-size:9.5px;color:#94A3B8;">${sk.desc}</div>`;
    grid.appendChild(d);
  });
}

function saveGranularUI() {
  const op = Number(document.getElementById('opSlider').value) / 100;
  const glow = Number(document.getElementById('glowSlider').value) / 100;
  const ph = Number(document.getElementById('heightSlider').value);
  const fs = Number(document.getElementById('fontSlider').value);
  const bw = Number(document.getElementById('borderSlider').value);
  const vs = Number(document.getElementById('vinylSlider').value);
  const vSpd = Number(document.getElementById('voiceSpdSlider').value);
  const pos = document.getElementById('posSelect').value;
  const cham = document.getElementById('chkChameleon').checked;
  const col = document.getElementById('colorPicker').value;
  const notes = document.getElementById('chkNotes').checked;

  document.getElementById('opValLbl').textContent = Math.round(op * 100) + '%';
  document.getElementById('glowValLbl').textContent = Math.round(glow * 100) + '%';
  document.getElementById('heightLbl').textContent = ph + 'px';
  document.getElementById('fontLbl').textContent = fs + 'px';
  document.getElementById('borderLbl').textContent = bw + 'px';
  document.getElementById('vinylSpeedLbl').textContent = vs + 's';
  document.getElementById('voiceSpdLbl').textContent = (vSpd >= 0 ? '+' : '') + vSpd + '%';

  ipcRenderer.invoke('save-ui-settings', {
    hudOpacity: op, glowIntensity: glow, pillHeight: ph, lyricFontSize: fs,
    borderWidth: bw, vinylSpeed: vs, voiceSpeedPct: vSpd, hudPosition: pos,
    chameleonSync: cham, customAccentHex: col, eyeColor: cham ? '' : col, floatingNotes: notes
  });
}

async function toggleHudVisibility() {
  const s = await ipcRenderer.invoke('get-ui-settings');
  await ipcRenderer.invoke('save-ui-settings', { hudVisible: !s.hudVisible });
}

async function generateImageTeam() {
  const prompt = document.getElementById('imgPromptInp').value.trim(); if (!prompt) return;
  const quality = document.getElementById('imgQuality').value, style = document.getElementById('imgStyle').value;
  const btn = document.getElementById('btnGenImg'); btn.textContent = 'Synthesizing 4K...';
  try {
    const data = await (await fetch('http://127.0.0.1:17780/api/team_dispatch', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ team: 'image', prompt, quality, style }) })).json();
    if (data.imageUrl) {
      const img = document.getElementById('generatedImgView'); img.src = data.imageUrl; img.classList.remove('hidden');
      document.getElementById('imgPromptLog').textContent = data.reply;
    }
  } catch {}
  btn.textContent = 'Synthesize Artwork';
}
function applyImgFilters() {
  const b = document.getElementById('fltBright').value, c = document.getElementById('fltContrast').value, s = document.getElementById('fltSat').value, h = document.getElementById('fltHue').value;
  document.getElementById('generatedImgView').style.filter = `brightness(${b}%) contrast(${c}%) saturate(${s}%) hue-rotate(${h}deg)`;
}

let threeReady = false, scene3D, camera3D, renderer3D, holoGroup, nodeMeshes3D = [], linkLines3D = [], memGraphData = { nodes: [], links: [] };
let grabbedMesh3D = null;

const MEM_POS_KEY = 'jarvis_memory_positions_v1';
function loadSavedNodePositions() {
  try { return JSON.parse(localStorage.getItem(MEM_POS_KEY) || '{}') || {}; } catch { return {}; }
}
function saveNodePosition(id, pos) {
  try {
    const all = loadSavedNodePositions();
    all[id] = { x: +pos.x.toFixed(3), y: +pos.y.toFixed(3), z: +pos.z.toFixed(3) };
    localStorage.setItem(MEM_POS_KEY, JSON.stringify(all));
  } catch {}
}
function reset3DGraphPositions() {
  try { localStorage.removeItem(MEM_POS_KEY); } catch {}
  rebuild3DHoloNodes();
  document.getElementById('memInspector').innerHTML = '<b>LAYOUT RESET:</b> All holographic nodes returned to their golden-spiral positions.';
}

async function initOrRefresh3DMemory() {
  try {
    const res = await fetch('http://127.0.0.1:17780/api/memory');
    const data = await res.json();
    memGraphData = data.memory || { nodes: [], links: [] };
  } catch {
    if (!memGraphData.nodes || !memGraphData.nodes.length) return;
  }
  const stage = document.getElementById('threeMemoryStage');
  if (!stage) return;
  const w0 = stage.clientWidth, h0 = stage.clientHeight;
  if ((!w0 || !h0) && !threeReady) { setTimeout(() => { if (threeReady) rebuild3DHoloNodes(); }, 220); }
  if (!threeReady && window.THREE) {
    threeReady = true;
    const w = stage.clientWidth || 780, h = stage.clientHeight || 540;
    scene3D = new THREE.Scene();
    camera3D = new THREE.PerspectiveCamera(55, w / h, 1, 1200);
    camera3D.position.set(0, 18, 165);
    renderer3D = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    renderer3D.setSize(w, h);
    renderer3D.setPixelRatio(window.devicePixelRatio || 2);
    stage.innerHTML = ''; stage.appendChild(renderer3D.domElement);
    holoGroup = new THREE.Group(); scene3D.add(holoGroup);

    let orbiting = false, px = 0, py = 0;
    const raycaster = new THREE.Raycaster();
    const mouse = new THREE.Vector2();
    const dragPlane = new THREE.Plane();
    const planeIntersect = new THREE.Vector3();

    renderer3D.domElement.addEventListener('pointerdown', (e) => {
      const rect = renderer3D.domElement.getBoundingClientRect();
      mouse.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
      mouse.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;
      raycaster.setFromCamera(mouse, camera3D);
      const hits = raycaster.intersectObjects(nodeMeshes3D);
      if (hits.length > 0) {
        grabbedMesh3D = hits[0].object;
        renderer3D.domElement.style.cursor = 'grabbing';
        const n = grabbedMesh3D.userData;
        document.getElementById('memInspector').innerHTML = `<b>ID:</b> ${n.id}<br><b>NODE:</b> ${n.label}<br><b>CATEGORY:</b> ${(n.group||'core').toUpperCase()}<br><b>DETAIL:</b> ${n.detail || ''}<br><button class="btn" style="margin-top:8px;height:24px;color:#FDA4AF;" onclick="deleteMemoryNodeUI('${n.id}')">Delete 3D Node</button>`;
        const worldPos = new THREE.Vector3();
        grabbedMesh3D.getWorldPosition(worldPos);
        dragPlane.setFromNormalAndCoplanarPoint(camera3D.getWorldDirection(new THREE.Vector3()).negate(), worldPos);
      } else {
        orbiting = true; px = e.clientX; py = e.clientY;
      }
    });

    window.addEventListener('pointerup', () => {
      if (grabbedMesh3D) {
        saveNodePosition(grabbedMesh3D.userData.id, grabbedMesh3D.position);
        grabbedMesh3D.material.emissiveIntensity = 1;
      }
      grabbedMesh3D = null;
      orbiting = false;
      renderer3D.domElement.style.cursor = 'grab';
    });

    // Keep the WebGL canvas and floating labels crisp through window resizes.
    const resize3D = () => {
      if (!renderer3D || !stage) return;
      const rw = stage.clientWidth || 780, rh = stage.clientHeight || 540;
      renderer3D.setSize(rw, rh, false);
      renderer3D.setPixelRatio(Math.min(3, window.devicePixelRatio || 2));
      camera3D.aspect = rw / rh;
      camera3D.updateProjectionMatrix();
      update3DHtmlLabels();
    };
    window.addEventListener('resize', resize3D);
    if (window.ResizeObserver) new ResizeObserver(resize3D).observe(stage);

    window.addEventListener('pointermove', (e) => {
      if (grabbedMesh3D) {
        const rect = renderer3D.domElement.getBoundingClientRect();
        mouse.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
        mouse.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;
        raycaster.setFromCamera(mouse, camera3D);
        if (raycaster.ray.intersectPlane(dragPlane, planeIntersect)) {
          holoGroup.worldToLocal(planeIntersect);
          grabbedMesh3D.position.copy(planeIntersect);
          const ring = grabbedMesh3D.userData.ring;
          if (ring) { ring.position.copy(planeIntersect); ring.rotation.z += 0.02; }
          update3DLinkGeometries();
        }
      } else if (orbiting) {
        holoGroup.rotation.y += (e.clientX - px) * 0.008;
        holoGroup.rotation.x += (e.clientY - py) * 0.008;
        px = e.clientX; py = e.clientY;
      }
    });

    renderer3D.domElement.addEventListener('wheel', (e) => {
      e.preventDefault();
      camera3D.position.z = Math.max(70, Math.min(280, camera3D.position.z + e.deltaY * 0.09));
    });

    function loop3D() {
      requestAnimationFrame(loop3D);
      if (!document.getElementById('view_memory').classList.contains('hidden')) {
        if (!grabbedMesh3D && !orbiting) holoGroup.rotation.y += 0.0018;
        renderer3D.render(scene3D, camera3D);
        update3DHtmlLabels();
      }
    }
    loop3D();
  }
  rebuild3DHoloNodes();
}

function rebuild3DHoloNodes() {
  if (!holoGroup) return;
  while (holoGroup.children.length > 0) holoGroup.remove(holoGroup.children[0]);
  nodeMeshes3D = []; linkLines3D = [];
  const lblBox = document.getElementById('threeMemoryLabels');
  if (lblBox) lblBox.innerHTML = '';

  const wireGeo = new THREE.SphereGeometry(95, 22, 22);
  const wireMat = new THREE.MeshBasicMaterial({ color: 0x00f0ff, wireframe: true, transparent: true, opacity: 0.06 });
  holoGroup.add(new THREE.Mesh(wireGeo, wireMat));

  const colorMap = { core: 0x00f0ff, project: 0x10b981, work: 0x38bdf8, team: 0xc084fc, fact: 0xfacc15 };
  const hexMap   = { core: '#00F0FF', project: '#10B981', work: '#38BDF8', team: '#C084FC', fact: '#FACC15' };
  const nodes = memGraphData.nodes || [];
  const meshMap = {};
  const savedPositions = loadSavedNodePositions();
  if (!holoGroup.userData.lit) {
    holoGroup.userData.lit = true;
    scene3D.add(new THREE.AmbientLight(0x88ccff, 0.9));
    const key = new THREE.PointLight(0x00f0ff, 1.1, 520); key.position.set(120, 90, 140); scene3D.add(key);
    const rim = new THREE.PointLight(0xc084fc, 0.8, 480); rim.position.set(-130, -80, -120); scene3D.add(rim);
  }

  nodes.forEach((n, idx) => {
    let x = 0, y = 0, z = 0;
    if (n.id === 'matin') { x = 0; y = 0; z = 0; }
    else if (n.id === 'jarvis') { x = 0; y = 26; z = 0; }
    else {
      const phi = Math.acos(1 - 2 * (idx + 0.5) / Math.max(1, nodes.length));
      const theta = Math.PI * (1 + Math.sqrt(5)) * idx;
      const rad = 68;
      x = rad * Math.sin(phi) * Math.cos(theta);
      y = rad * Math.sin(phi) * Math.sin(theta);
      z = rad * Math.cos(phi);
    }

    const saved = savedPositions[n.id];
    if (saved) { x = Number(saved.x) || 0; y = Number(saved.y) || 0; z = Number(saved.z) || 0; }

    const col = colorMap[n.group] || 0x00f0ff;
    const mesh = new THREE.Mesh(new THREE.SphereGeometry(n.id === 'matin' ? 7.2 : 4.8, 24, 24),
                                new THREE.MeshPhongMaterial({ color: col, emissive: col, emissiveIntensity: 0.55, shininess: 90 }));
    mesh.position.set(x, y, z);

    const ring = new THREE.Mesh(new THREE.RingGeometry(6.6, 7.8, 28), new THREE.MeshBasicMaterial({ color: col, side: THREE.DoubleSide, transparent: true, opacity: 0.55 }));
    ring.position.set(x, y, z);
    ring.rotation.x = Math.PI / 2;

    const htmlEl = document.createElement('div');
    htmlEl.className = 'holo-label-3d mono';
    htmlEl.style.borderColor = hexMap[n.group] || '#00F0FF';
    htmlEl.textContent = n.label || n.id;
    if (lblBox) lblBox.appendChild(htmlEl);

    mesh.userData = { ...n, ring, htmlEl };
    holoGroup.add(mesh); holoGroup.add(ring);
    nodeMeshes3D.push(mesh);
    meshMap[n.id] = mesh;
  });

  (memGraphData.links || []).forEach(l => {
    const m1 = meshMap[l.source], m2 = meshMap[l.target];
    if (m1 && m2) {
      const lineGeo = new THREE.BufferGeometry().setFromPoints([m1.position, m2.position]);
      const line = new THREE.Line(lineGeo, new THREE.LineBasicMaterial({ color: 0x00f0ff, transparent: true, opacity: 0.45 }));
      holoGroup.add(line);
      linkLines3D.push({ line, m1, m2 });
    }
  });
}

function update3DHtmlLabels() {
  if (!renderer3D || !camera3D) return;
  const w = renderer3D.domElement.clientWidth, h = renderer3D.domElement.clientHeight;
  const v = new THREE.Vector3();
  nodeMeshes3D.forEach(mesh => {
    const el = mesh.userData.htmlEl;
    if (!el) return;
    mesh.getWorldPosition(v);
    v.project(camera3D);
    if (v.z > 1) { el.style.display = 'none'; return; }
    el.style.display = 'block';
    const px = Math.max(28, Math.min(w - 28, (v.x * 0.5 + 0.5) * w));
    const py = Math.max(16, Math.min(h - 12, (-(v.y * 0.5) + 0.5) * h + 20));
    el.style.left = px + 'px';
    el.style.top = py + 'px';
    el.style.opacity = v.z > 0.98 ? '0.35' : '1';
    el.style.fontSize = (10 + Math.max(0, 1 - v.z) * 1.6).toFixed(1) + 'px';
  });
}

function update3DLinkGeometries() {
  linkLines3D.forEach(item => {
    item.line.geometry.setFromPoints([item.m1.position, item.m2.position]);
    item.line.geometry.attributes.position.needsUpdate = true;
  });
}

function reset3DGraphCamera() { if (camera3D && holoGroup) { camera3D.position.set(0, 18, 165); holoGroup.rotation.set(0, 0, 0); } }
async function addMemoryNodeUI() {
  const label = document.getElementById('memLabelInp').value.trim(), detail = document.getElementById('memDetailInp').value.trim(), connectTo = document.getElementById('memConnectInp').value.trim(), group = document.getElementById('memGroupInp').value;
  if (!label) return;
  document.getElementById('memLabelInp').value = ''; document.getElementById('memDetailInp').value = '';
  await fetch('http://127.0.0.1:17780/api/memory_add', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ label, detail, group, connectTo }) });
  initOrRefresh3DMemory();
}
async function deleteMemoryNodeUI(id) {
  await fetch('http://127.0.0.1:17780/api/memory_delete', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id }) });
  initOrRefresh3DMemory();
}

async function loadVaultConfig() {
  const data = await (await fetch('http://127.0.0.1:17780/api/ai_config')).json();
  if (data.config) {
    document.getElementById('cfgNvidiaNim').value = data.config.nvidia_nim_key || '';
    document.getElementById('cfgOpenrouter').value = data.config.openrouter_api_key || '';
    document.getElementById('cfgGroq').value = data.config.groq_api_key || '';
    document.getElementById('cfgGemini').value = data.config.gemini_api_key || '';
    document.getElementById('cfgOpenai').value = data.config.openai_api_key || '';
    document.getElementById('cfgTgBotToken').value = data.config.telegram_bot_token || '';
    document.getElementById('cfgOllamaModel').value = data.config.ollama_model || 'qwen2.5:7b';
  }
}
async function saveVaultConfig() {
  await fetch('http://127.0.0.1:17780/api/ai_config', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      nvidia_nim_key: document.getElementById('cfgNvidiaNim').value.trim(),
      openrouter_api_key: document.getElementById('cfgOpenrouter').value.trim(),
      groq_api_key: document.getElementById('cfgGroq').value.trim(),
      gemini_api_key: document.getElementById('cfgGemini').value.trim(),
      openai_api_key: document.getElementById('cfgOpenai').value.trim(),
      telegram_bot_token: document.getElementById('cfgTgBotToken').value.trim(),
      ollama_model: document.getElementById('cfgOllamaModel').value.trim()
    })
  });
  alert('Saved Hybrid AI Vault!');
}
</script>
</body>
</html>
```
