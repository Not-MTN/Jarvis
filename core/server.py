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
