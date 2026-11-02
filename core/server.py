import os, sys, io, html, shutil, sqlite3, asyncio, time, json, math, socket, ctypes, threading, subprocess, webbrowser, urllib.parse, urllib.request, re, base64
import xml.etree.ElementTree as ET

STORAGE_DIR   = r"C:\Jarvis\storage"
TTS_CACHE_DIR = os.path.join(STORAGE_DIR, "tts_cache")
CREATIONS_DIR = r"C:\Jarvis\creations"
BACKUP_DIR    = os.path.join(STORAGE_DIR, "backups")
os.makedirs(TTS_CACHE_DIR, exist_ok=True)
os.makedirs(CREATIONS_DIR, exist_ok=True)
os.makedirs(BACKUP_DIR, exist_ok=True)

LOG_FILE = os.path.join(STORAGE_DIR, "server_debug.log")
_log_handle = open(LOG_FILE, "a", encoding="utf-8", buffering=1)
sys.stdout = _log_handle
sys.stderr = _log_handle

import numpy as np
import requests, psutil, pyautogui, pyperclip
from PIL import ImageGrab
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

pyautogui.FAILSAFE = False
user32 = ctypes.windll.user32
VK_MEDIA_NEXT_TRACK = 0xB0
VK_MEDIA_PREV_TRACK = 0xB1
VK_MEDIA_PLAY_PAUSE = 0xB3

SPOTIFY_STATUS  = os.path.join(STORAGE_DIR, "spotify_status.json")
AI_CONFIG_FILE  = os.path.join(STORAGE_DIR, "ai_config.json")
MEMORY_FILE     = os.path.join(STORAGE_DIR, "neural_memory.json")
TG_THREADS_FILE = os.path.join(STORAGE_DIR, "telegram_threads.json")
TG_SESSION_PATH = os.path.join(STORAGE_DIR, "jarvis_tg_user")
OLLAMA_BASE     = "http://127.0.0.1:11434"
OLLAMA_URL      = f"{OLLAMA_BASE}/api/chat"

def log_msg(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)

# ============================================================================
# 1. FOCUS SHIELD STUDIO (400ms ACTIVE BLOCKER + GOALS + XP)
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
    "sessionsCompleted": 0,
    "xp": 120,
    "blockDistractions": True,
    "blockNotifications": True,
    "customKeywords": "youtube, tiktok, instagram, reddit, twitter, netflix, twitch, discord, steam",
    "blockedCount": 0,
    "lastBlocked": "",
    "blockedLog": []
}

DISTRACTING_PROCS = {
    "discord.exe", "steam.exe", "riotclientservices.exe", "epicgameslauncher.exe",
    "whatsapp.exe", "robloxplayerbeta.exe", "valorant-win64-shipping.exe", "cs2.exe"
}

DEFAULT_BLOCKED_TITLES = [
    "youtube", "tiktok", "instagram", "netflix", "twitch", "reddit", "twitter",
    "x.com", "facebook", "pinterest", "9gag", "kick.com", "disney+", "prime video",
    "discord", "steam", "poki", "crazygames", "chess.com", "roblox", "fortnite",
    "valorant", "counter-strike", "sponsored", "ad -", "popup"
]

LAST_BLOCK_ACTION_TS = 0.0

def set_windows_notifications_enabled(enabled: bool):
    val = 1 if enabled else 0
    cmd = f'reg add "HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\PushNotifications" /v ToastEnabled /t REG_DWORD /d {val} /f'
    subprocess.Popen(cmd, shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def push_focus_block_event(item_name: str):
    FOCUS_STATE["blockedCount"] += 1
    FOCUS_STATE["lastBlocked"] = item_name
    entry = {"ts": time.strftime("%H:%M:%S"), "item": item_name}
    FOCUS_STATE["blockedLog"] = ([entry] + FOCUS_STATE.get("blockedLog", []))[:15]
    STATE["focus"] = dict(FOCUS_STATE)

def enforce_focus_shield():
    global LAST_BLOCK_ACTION_TS
    if not FOCUS_STATE["active"] or FOCUS_STATE["paused"] or not FOCUS_STATE["blockDistractions"]:
        return

    for proc in psutil.process_iter(['name']):
        try:
            pname = (proc.info['name'] or "").lower()
            if pname in DISTRACTING_PROCS:
                proc.terminate()
                push_focus_block_event(f"App: {pname}")
        except Exception:
            pass

    try:
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return
        buff = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buff, length + 1)
        win_title = buff.value.strip()
        title_low = win_title.lower()

        if any(safe in title_low for safe in ["j.a.r.v.i.s", "jarvis", "visual studio code", "command prompt", "powershell"]):
            return

        custom_kws = [k.strip().lower() for k in (FOCUS_STATE.get("customKeywords") or "").split(",") if k.strip()]
        all_triggers = set(DEFAULT_BLOCKED_TITLES + custom_kws)

        matched_kw = next((kw for kw in all_triggers if kw and kw in title_low), None)
        if matched_kw and (time.time() - LAST_BLOCK_ACTION_TS) > 1.1:
            LAST_BLOCK_ACTION_TS = time.time()
            push_focus_block_event(f"{matched_kw.upper()} ({win_title[:26]})")
            if any(b in title_low for b in ["chrome", "edge", "brave", "firefox", "opera", "youtube", "instagram", "tiktok", "reddit", "netflix", "twitch"]):
                pyautogui.hotkey("ctrl", "w")
                time.sleep(0.06)
            user32.ShowWindow(hwnd, 6)
            alert_msg = f"Focus Shield blocked {matched_kw.upper()}. Keep studying '{FOCUS_STATE.get('goal','your goal')}', sir!"
            STATE["reply"] = alert_msg
            speak_async(alert_msg)
    except Exception:
        pass

def start_focus_timer(minutes: float = 25, mode: str = "study", label: str = "Deep Study", goal: str = "", block_distractions: bool = True, block_notifications: bool = True, custom_keywords: str = "") -> dict:
    secs = max(10, int(float(minutes) * 60))
    FOCUS_STATE.update({
        "active": True, "paused": False, "mode": mode,
        "label": label or ("Deep Work" if mode == "work" else "Deep Study"),
        "goal": goal or FOCUS_STATE.get("goal") or "Deep Focus Session",
        "totalSec": secs, "remainingSec": secs,
        "blockDistractions": bool(block_distractions),
        "blockNotifications": bool(block_notifications)
    })
    if custom_keywords:
        FOCUS_STATE["customKeywords"] = custom_keywords
    if FOCUS_STATE["blockNotifications"]:
        set_windows_notifications_enabled(False)
    STATE["focus"] = dict(FOCUS_STATE)
    msg = f"Focus Shield locked in: {FOCUS_STATE['label']} ({int(minutes)}m) for '{FOCUS_STATE['goal']}'. Distractions and notifications blocked, sir."
    STATE["reply"] = msg
    speak_async(msg)
    return FOCUS_STATE

def control_focus_timer(action: str, extra_mins: int = 5) -> dict:
    if action == "pause":
        FOCUS_STATE["paused"] = not FOCUS_STATE["paused"]
        STATE["reply"] = "Focus timer paused, sir." if FOCUS_STATE["paused"] else "Focus timer resumed, sir."
    elif action == "add_time":
        add_s = int(extra_mins) * 60
        FOCUS_STATE["totalSec"] += add_s
        FOCUS_STATE["remainingSec"] += add_s
        STATE["reply"] = f"Added {extra_mins} minutes to your Focus session, sir."
    elif action in ["stop", "reset"]:
        FOCUS_STATE["active"] = False
        FOCUS_STATE["paused"] = False
        FOCUS_STATE["remainingSec"] = FOCUS_STATE["totalSec"]
        set_windows_notifications_enabled(True)
        STATE["reply"] = "Focus Mode deactivated. Notifications and apps unlocked, sir."
    STATE["focus"] = dict(FOCUS_STATE)
    return FOCUS_STATE

def focus_timer_worker():
    last_sec_tick = time.time()
    while True:
        time.sleep(0.4)
        try:
            if FOCUS_STATE["active"] and not FOCUS_STATE["paused"]:
                enforce_focus_shield()
                now = time.time()
                if now - last_sec_tick >= 1.0:
                    elapsed_s = int(now - last_sec_tick)
                    last_sec_tick = now
                    FOCUS_STATE["remainingSec"] = max(0, FOCUS_STATE["remainingSec"] - elapsed_s)
                    if FOCUS_STATE["remainingSec"] == 0:
                        FOCUS_STATE["active"] = False
                        FOCUS_STATE["sessionsCompleted"] += 1
                        FOCUS_STATE["xp"] = FOCUS_STATE.get("xp", 100) + 50
                        FOCUS_STATE["cycle"] = (FOCUS_STATE.get("cycle", 1) % 4) + 1
                        set_windows_notifications_enabled(True)
                        done_msg = f"Sir, your {FOCUS_STATE['label']} session is complete! You earned 50 Focus XP."
                        STATE["reply"] = done_msg
                        speak_async(done_msg)
                    STATE["focus"] = dict(FOCUS_STATE)
            else:
                last_sec_tick = time.time()
        except Exception:
            pass

# ============================================================================
# 2. REAL TELETHON MTPROTO USER CLIENT (PHONE CODE + INSTANT QR LOGIN!)
# ============================================================================
TG_API_ID   = 2040
TG_API_HASH = "b18441a1ff607e10a989891a5462e627"

AVATAR_PALETTE = ["#38BDF8", "#EC4899", "#A855F7", "#10B981", "#F59E0B", "#6366F1", "#EF4444", "#14B8A6"]

try:
    from telethon import TelegramClient, events
    from telethon.errors import SessionPasswordNeededError
    HAS_TELETHON = True
except Exception as _te:
    HAS_TELETHON = False
    log_msg(f"Telethon import note: {_te}")

TG_LOOP = asyncio.new_event_loop()
TG_CLIENT = None
TG_AUTH_STATE = {
    "installed": HAS_TELETHON,
    "connected": False,
    "authorized": False,
    "phone": "",
    "qr_url": "",
    "needs_2fa": False,
    "user_name": "",
    "status": "Click 'QR Login' (fastest) or enter your phone number (+country code) and click 'Send Code'."
}

def load_tg_threads() -> list:
    if os.path.exists(TG_THREADS_FILE):
        try:
            with open(TG_THREADS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list) and len(data) > 0:
                    return data
        except Exception:
            pass
    return []

def save_tg_threads(threads: list):
    try:
        with open(TG_THREADS_FILE, "w", encoding="utf-8") as f:
            json.dump(threads, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

TELEGRAM_THREADS = load_tg_threads()
TELEGRAM_MESSAGES = []

def run_tg_coro(coro, timeout=22):
    if not HAS_TELETHON:
        raise RuntimeError("Telethon not installed yet. Run C:\\Jarvis\\Start_Jarvis.bat.")
    fut = asyncio.run_coroutine_threadsafe(coro, TG_LOOP)
    return fut.result(timeout=timeout)

async def _ensure_tg_connected():
    global TG_CLIENT
    if TG_CLIENT is None:
        cfg = load_ai_config()
        custom_id = int(cfg.get("telegram_api_id") or TG_API_ID)
        custom_hash = (cfg.get("telegram_api_hash") or TG_API_HASH).strip()
        TG_CLIENT = TelegramClient(
            TG_SESSION_PATH,
            custom_id,
            custom_hash,
            device_model="Jarvis Desktop Workstation",
            system_version="Windows 10",
            app_version="4.16.8 x64",
            lang_code="en",
            system_lang_code="en-US",
            loop=TG_LOOP
        )
    if not TG_CLIENT.is_connected():
        await TG_CLIENT.connect()
    TG_AUTH_STATE["connected"] = True
    return TG_CLIENT

async def _async_sync_dialogs(limit=75):
    global TELEGRAM_THREADS
    client = await _ensure_tg_connected()
    if not await client.is_user_authorized():
        return TELEGRAM_THREADS
    me = await client.get_me()
    TG_AUTH_STATE["authorized"] = True
    TG_AUTH_STATE["qr_url"] = ""
    TG_AUTH_STATE["user_name"] = f"{me.first_name or ''} (@{me.username or me.id})".strip()
    TG_AUTH_STATE["status"] = f"Connected: {TG_AUTH_STATE['user_name']}"
    STATE["tgAuth"] = dict(TG_AUTH_STATE)

    dialogs = await client.get_dialogs(limit=limit)
    old_map = {str(t.get("chat_id") or t.get("id")): t.get("messages", []) for t in TELEGRAM_THREADS}
    new_threads = []

    for idx, d in enumerate(dialogs):
        cid = str(d.id)
        name = (d.name or "").strip() or "Saved Messages"
        if d.id == me.id:
            name = "Saved Messages"
        kind = "Channel" if (d.is_channel and not d.is_group) else ("Group Chat" if d.is_group else "Personal DM")
        last_txt = ""
        last_ts = ""
        if d.message:
            last_txt = d.message.message or ("[Sticker / Media]" if d.message.media else "")
            if d.message.date:
                last_ts = d.message.date.astimezone().strftime("%I:%M %p").lstrip("0")

        cached_msgs = old_map.get(cid, [])
        if not cached_msgs and last_txt:
            is_out = bool(getattr(d.message, "out", False))
            cached_msgs = [{"ts": last_ts, "from": "You" if is_out else name, "text": last_txt, "direction": "out" if is_out else "in"}]

        new_threads.append({
            "id": cid,
            "chat_id": cid,
            "name": name,
            "avatarColor": AVATAR_PALETTE[idx % len(AVATAR_PALETTE)],
            "type": kind,
            "time": last_ts,
            "unread": d.unread_count or 0,
            "messages": cached_msgs
        })

    TELEGRAM_THREADS = new_threads
    save_tg_threads(TELEGRAM_THREADS)
    STATE["telegramThreads"] = TELEGRAM_THREADS
    return TELEGRAM_THREADS

async def _async_load_chat_history(chat_id_str: str, limit: int = 50):
    client = await _ensure_tg_connected()
    if not await client.is_user_authorized():
        th = next((t for t in TELEGRAM_THREADS if str(t["id"]) == str(chat_id_str)), None)
        return th.get("messages", []) if th else []
    try:
        peer_id = int(chat_id_str)
    except Exception:
        th = next((t for t in TELEGRAM_THREADS if str(t["id"]) == str(chat_id_str) or t["name"].lower() == str(chat_id_str).lower()), None)
        if th and str(th.get("chat_id", "")).lstrip("-").isdigit():
            peer_id = int(th["chat_id"])
        else:
            return th.get("messages", []) if th else []

    msgs = await client.get_messages(peer_id, limit=limit)
    formatted = []
    for m in reversed(msgs):
        txt = m.message or ""
        if not txt and m.media:
            txt = "[Sticker / Photo / Voice / Media]"
        if not txt:
            continue
        is_out = bool(getattr(m, "out", False))
        sender_name = "You" if is_out else ""
        if not is_out:
            try:
                s_ent = await m.get_sender()
                sender_name = getattr(s_ent, "first_name", None) or getattr(s_ent, "title", None) or "User"
            except Exception:
                sender_name = "User"
        ts_str = m.date.astimezone().strftime("%I:%M %p").lstrip("0") if m.date else ""
        formatted.append({
            "id": m.id,
            "ts": ts_str,
            "from": sender_name,
            "text": txt,
            "direction": "out" if is_out else "in"
        })

    for th in TELEGRAM_THREADS:
        if str(th["id"]) == str(chat_id_str) or str(th.get("chat_id")) == str(peer_id):
            th["messages"] = formatted
            th["unread"] = 0
            break
    try:
        await client.send_read_acknowledge(peer_id)
    except Exception:
        pass
    save_tg_threads(TELEGRAM_THREADS)
    STATE["telegramThreads"] = TELEGRAM_THREADS
    return formatted

async def _async_send_tg_message(target_id_or_name: str, text: str) -> tuple[bool, str]:
    target_str = str(target_id_or_name or "").strip()
    if not text:
        return False, "Empty message."

    client = await _ensure_tg_connected()
    if await client.is_user_authorized():
        target_th = None
        for th in TELEGRAM_THREADS:
            if str(th["id"]) == target_str or str(th.get("chat_id")) == target_str or th["name"].lower() == target_str.lower():
                target_th = th
                break
        if not target_th:
            for th in TELEGRAM_THREADS:
                if target_str.lower() in th["name"].lower():
                    target_th = th
                    break

        peer = int(target_th["chat_id"]) if (target_th and str(target_th.get("chat_id", "")).lstrip("-").isdigit()) else (int(target_str) if target_str.lstrip("-").isdigit() else target_str)
        await client.send_message(peer, text)
        if target_th and str(target_th.get("chat_id", "")).lstrip("-").isdigit():
            await _async_load_chat_history(str(target_th["chat_id"]), limit=45)
        else:
            await _async_sync_dialogs(limit=65)
        return True, f"Sent to {target_th['name'] if target_th else target_str} on Telegram."

    # Fallback to Bot API if only Bot Token is configured
    cfg = load_ai_config()
    bot_token = clean_api_key(cfg.get("telegram_bot_token", ""))
    cid = target_str if target_str.lstrip("-").isdigit() else cfg.get("telegram_chat_id", "")
    if bot_token and cid:
        r = requests.post(f"https://api.telegram.org/bot{bot_token}/sendMessage", json={"chat_id": cid, "text": text}, timeout=8)
        if r.status_code == 200:
            return True, f"Sent via Telegram Bot to {cid}."
    return False, "Click 'QR Login' or 'Send Code' at the top of the Telegram panel to link your personal Telegram account."

def start_telethon_background_loop():
    if not HAS_TELETHON:
        return
    asyncio.set_event_loop(TG_LOOP)

    async def _init_client():
        try:
            client = await _ensure_tg_connected()
            if await client.is_user_authorized():
                TG_AUTH_STATE["authorized"] = True
                await _async_sync_dialogs(limit=75)
                log_msg(f"Telethon Personal Account ONLINE: {TG_AUTH_STATE['user_name']}")
            else:
                STATE["tgAuth"] = dict(TG_AUTH_STATE)

            @client.on(events.NewMessage())
            async def _on_new_msg(event):
                try:
                    chat = await event.get_chat()
                    sender = await event.get_sender()
                    cid = str(event.chat_id)
                    chat_title = getattr(chat, "title", None) or getattr(chat, "first_name", None) or "Saved Messages"
                    sender_name = getattr(sender, "first_name", None) or getattr(sender, "title", None) or chat_title
                    txt = event.raw_text or ("[Sticker / Media]" if event.media else "")
                    if not txt:
                        return
                    is_out = bool(event.out)
                    kind = "Group Chat" if event.is_group else ("Channel" if event.is_channel else "Personal DM")
                    ts_now = time.strftime("%I:%M %p").lstrip("0")

                    target_th = next((t for t in TELEGRAM_THREADS if str(t.get("chat_id")) == cid), None)
                    if not target_th:
                        target_th = {
                            "id": cid, "chat_id": cid, "name": chat_title,
                            "avatarColor": AVATAR_PALETTE[len(TELEGRAM_THREADS) % len(AVATAR_PALETTE)],
                            "type": kind, "time": ts_now, "unread": 0, "messages": []
                        }
                        TELEGRAM_THREADS.insert(0, target_th)
                    else:
                        TELEGRAM_THREADS.remove(target_th)
                        TELEGRAM_THREADS.insert(0, target_th)

                    target_th["time"] = ts_now
                    if not is_out:
                        target_th["unread"] = target_th.get("unread", 0) + 1
                    target_th.setdefault("messages", []).append({
                        "id": event.id, "ts": ts_now,
                        "from": "You" if is_out else sender_name,
                        "text": txt, "direction": "out" if is_out else "in"
                    })
                    target_th["messages"] = target_th["messages"][-50:]
                    save_tg_threads(TELEGRAM_THREADS)
                    STATE["telegramThreads"] = TELEGRAM_THREADS

                    notif_entry = {"id": int(time.time()*1000) + event.id, "ts": ts_now, "chat_title": chat_title, "from": sender_name, "chat_id": cid, "text": txt, "direction": "out" if is_out else "in"}
                    if not is_out:
                        STATE["tgNotification"] = notif_entry
                        STATE["reply"] = f"Telegram [{chat_title}] {sender_name}: \"{txt[:70]}\""

                    if txt.lower().startswith(("jarvis ", "/jarvis ", "!jarvis ")):
                        cmd_q = re.sub(r"^(/jarvis|!jarvis|jarvis)\s+", "", txt, flags=re.I).strip()
                        if cmd_q:
                            ans = route_jarvis_command(cmd_q, media_fn=trigger_media)
                            await client.send_message(int(cid), f"🤖 J.A.R.V.I.S.: {ans}")
                except Exception as e:
                    log_msg(f"Telethon event error: {e}")
        except Exception as e:
            log_msg(f"Telethon init error: {e}")

    TG_LOOP.run_until_complete(_init_client())
    TG_LOOP.run_forever()

# ============================================================================
# 3. GITHUB REPO + ARENA AI LIVE AUTO-SYNC ENGINE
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

def run_git_cmd(args: list) -> tuple[bool, str]:
    try:
        p = subprocess.run(["git"] + args, cwd=r"C:\Jarvis", capture_output=True, text=True, timeout=25)
        out = (p.stdout or "") + "\n" + (p.stderr or "")
        return (p.returncode == 0), out.strip()
    except Exception as e:
        return False, str(e)

def github_init_and_push_repo(repo_name="jarvis-os", commit_msg="J.A.R.V.I.S. OS Full Sync") -> dict:
    cfg = load_ai_config()
    token = clean_api_key(cfg.get("github_token", ""))
    user  = (cfg.get("github_username") or "").strip()
    if not token or not user:
        return {"ok": False, "message": "Enter your GitHub Username and Personal Access Token (ghp_...) first."}

    gitignore_path = r"C:\Jarvis\.gitignore"
    with open(gitignore_path, "w", encoding="utf-8") as f:
        f.write(GITIGNORE_CONTENT)

    # Create repository on GitHub if it doesn't exist yet
    headers = {"Accept": "application/vnd.github+json", "Authorization": f"Bearer {token}", "User-Agent": "JarvisOS/17.0"}
    try:
        requests.post("https://api.github.com/user/repos", headers=headers, json={"name": repo_name, "private": True, "description": "J.A.R.V.I.S. AI Operating System"}, timeout=10)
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
        return {"ok": True, "message": f"Pushed C:\\Jarvis to {clean_url}!", "repoUrl": clean_url}
    return {"ok": False, "message": f"Git push output: {out[:200]}", "repoUrl": clean_url}

def github_pull_latest() -> dict:
    ok, out = run_git_cmd(["pull", "--rebase", "origin", "main"])
    return {"ok": ok, "message": out or "Already up to date."}

def build_arena_ai_prompt_bundle(user_task: str = "") -> str:
    """Packages Jarvis's architecture & key files into a ready-to-paste Arena AI prompt."""
    bundle = [
        "# J.A.R.V.I.S. Desktop OS — Codebase Context for Arena AI",
        "Architecture:",
        "- `C:\\Jarvis\\core\\server.py`: FastAPI backend on port 17780 (WebSocket `/ws`, Telethon MTProto Telegram, 6 Bots, Focus Shield, 3D Memory Graph).",
        "- `C:\\Jarvis\\hud_app\\main.js`: Electron main process (top Dynamic Island window `index.html` + Master Control Center `control.html`).",
        "- `C:\\Jarvis\\hud_app\\index.html`: Top Dynamic Island + Command Deck HUD.",
        "- `C:\\Jarvis\\hud_app\\control.html`: 8-Tab Master Control Center App.",
        "\nWhen returning code upgrades, wrap each updated file with:",
        "`### FILE: C:\\Jarvis\\path\\to\\file.ext` followed by a codeblock so Jarvis's Arena Patch Applier can install and push it automatically.\n",
        f"USER UPGRADE REQUEST:\n{user_task or 'Improve and polish the requested module.'}"
    ]
    return "\n".join(bundle)

def apply_arena_ai_response_patch(raw_response: str) -> dict:
    """Parses `### FILE: C:\\Jarvis\\...` blocks or targeted file patches from Arena AI, backs up originals, writes updates, and pushes to GitHub."""
    pattern = re.compile(r"###\s*FILE:\s*(C:\\Jarvis\\[^\r\n`]+)\s*\r?\n```[a-zA-Z0-9_-]*\r?\n([\s\S]*?)```", re.I)
    matches = pattern.findall(raw_response or "")
    updated_files = []
    for fpath, code_body in matches:
        fpath = fpath.strip()
        if os.path.exists(fpath):
            bname = os.path.basename(fpath) + f".{int(time.time())}.bak"
            shutil.copy2(fpath, os.path.join(BACKUP_DIR, bname))
        os.makedirs(os.path.dirname(fpath), exist_ok=True)
        with open(fpath, "w", encoding="utf-8") as f:
            f.write(code_body.strip() + "\n")
        updated_files.append(fpath)

    if updated_files:
        run_git_cmd(["add", "-A"])
        run_git_cmd(["commit", "-m", f"Applied Arena AI patch to {len(updated_files)} files"])
        run_git_cmd(["push", "origin", "main"])
        return {"ok": True, "message": f"Applied Arena AI patch to: {', '.join(updated_files)} & pushed to GitHub!", "files": updated_files}
    return {"ok": False, "message": "No `### FILE: C:\\Jarvis\\...` codeblocks found in pasted text."}

# ============================================================================
# 4. 3D MEMORY GRAPH, HYBRID AI & 6 SHORT-NAMED BOTS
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
        {"id": "study", "label": "SOPHIA (Professor)", "group": "team", "importance": 8, "detail": "First-Principles Feynman Study Tutor Bot"}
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
        {"source": "jarvis", "target": "study", "relation": "commands"}
    ]
}

def load_memory_graph() -> dict:
    if os.path.exists(MEMORY_FILE):
        try:
            with open(MEMORY_FILE, "r", encoding="utf-8") as f:
                d = json.load(f)
                clean_nodes = [n for n in d.get("nodes", []) if not re.match(r"^(Art|Build|Coding|Study|Research|Finance|Idea):", n.get("label", ""))]
                if len(clean_nodes) >= 5:
                    valid_ids = {n["id"] for n in clean_nodes}
                    clean_links = [l for l in d.get("links", []) if l.get("source") in valid_ids and l.get("target") in valid_ids]
                    return {"nodes": clean_nodes, "links": clean_links}
        except Exception:
            pass
    with open(MEMORY_FILE, "w", encoding="utf-8") as f:
        json.dump(CORE_MEMORY, f, indent=2)
    return dict(CORE_MEMORY)

def add_memory_node(label: str, group="fact", detail="", connect_to="matin", importance=9) -> dict:
    mem = load_memory_graph()
    nid = re.sub(r"[^a-z0-9_]", "_", label.lower())[:26] or f"n_{int(time.time())}"
    existing = next((n for n in mem["nodes"] if n["id"] == nid), None)
    if existing:
        existing["detail"] = detail or existing["detail"]
    else:
        mem["nodes"].append({"id": nid, "label": label[:34], "group": group, "importance": importance, "detail": detail or label})
    for tid in [t.strip() for t in connect_to.split(",") if t.strip()]:
        if any(n["id"] == tid for n in mem["nodes"]):
            if not any(l["source"] == tid and l["target"] == nid for l in mem["links"]):
                mem["links"].append({"source": tid, "target": nid, "relation": "linked"})
    with open(MEMORY_FILE, "w", encoding="utf-8") as f:
        json.dump(mem, f, indent=2)
    return mem

def delete_memory_node(node_id: str) -> dict:
    mem = load_memory_graph()
    if node_id not in ["matin", "jarvis"]:
        mem["nodes"] = [n for n in mem["nodes"] if n["id"] != node_id]
        mem["links"] = [l for l in mem["links"] if l["source"] != node_id and l["target"] != node_id]
        with open(MEMORY_FILE, "w", encoding="utf-8") as f:
            json.dump(mem, f, indent=2)
    return mem

def get_memory_context_string() -> str:
    mem = load_memory_graph()
    return " | ".join([f"{n['label']}: {n.get('detail','')}" for n in mem.get("nodes", [])[:10]])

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
    "ollama_model": "qwen2.5:7b"
}

def clean_api_key(raw_key: str) -> str:
    k = str(raw_key or "").strip().strip('"').strip("'")
    if k.lower().startswith("bearer "): k = k[7:].strip()
    return k

def load_ai_config() -> dict:
    cfg = dict(DEFAULT_AI_CONFIG)
    if os.path.exists(AI_CONFIG_FILE):
        try:
            with open(AI_CONFIG_FILE, "r", encoding="utf-8") as f:
                for k, v in json.load(f).items():
                    if k.endswith("_key") or k.endswith("_token"):
                        cfg[k] = clean_api_key(v)
                    elif v is not None:
                        cfg[k] = v
        except Exception:
            pass
    return cfg

def save_ai_config(new_cfg: dict) -> dict:
    cfg = load_ai_config()
    for k in DEFAULT_AI_CONFIG:
        if k in new_cfg and new_cfg[k] is not None:
            val = str(new_cfg[k]).strip()
            cfg[k] = clean_api_key(val) if (k.endswith("_key") or k.endswith("_token")) else val
    with open(AI_CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
    return cfg

def is_ollama_port_open() -> bool:
    try:
        with socket.create_connection(("127.0.0.1", 11434), timeout=0.08):
            return True
    except Exception:
        return False

def call_single_provider(prov: str, cfg: dict, full_msgs: list, system_prompt: str, messages: list, max_tokens=2400) -> tuple[bool, str, str]:
    ua = {"User-Agent": "JarvisOS/18.0", "Content-Type": "application/json"}
    try:
        if prov == "openrouter" and cfg.get("openrouter_api_key"):
            key = clean_api_key(cfg["openrouter_api_key"])
            headers = {**ua, "Authorization": f"Bearer {key}", "HTTP-Referer": "http://127.0.0.1:17780", "X-Title": "Jarvis"}
            models_to_try = [
                "deepseek/deepseek-chat",
                "anthropic/claude-3.5-sonnet",
                "google/gemini-2.5-flash",
                "meta-llama/llama-3.3-70b-instruct",
                "openai/gpt-4o",
                "google/gemini-2.0-flash-001"
            ]
            for m_name in models_to_try:
                try:
                    r = requests.post("https://openrouter.ai/api/v1/chat/completions", headers=headers, json={"model": m_name, "messages": full_msgs, "temperature": 0.35, "max_tokens": max_tokens}, timeout=12.0)
                    if r.status_code == 200 and "choices" in r.json():
                        txt = re.sub(r"<think>.*?</think>", "", r.json()["choices"][0]["message"]["content"], flags=re.DOTALL).strip()
                        if txt:
                            return True, txt, f"CLOUD // {m_name.split('/')[-1].upper()}"
                except Exception:
                    continue

        elif prov == "groq" and cfg.get("groq_api_key"):
            key = clean_api_key(cfg["groq_api_key"])
            r = requests.post("https://api.groq.com/openai/v1/chat/completions", headers={**ua, "Authorization": f"Bearer {key}"}, json={"model": "llama-3.3-70b-versatile", "messages": full_msgs, "temperature": 0.3, "max_tokens": max_tokens}, timeout=7.0)
            if r.status_code == 200 and "choices" in r.json():
                return True, r.json()["choices"][0]["message"]["content"].strip(), "GROQ // LLAMA-3.3-70B"

        elif prov == "gemini" and cfg.get("gemini_api_key"):
            key = clean_api_key(cfg["gemini_api_key"])
            gem_txt = f"System: {system_prompt}\n\n" + "\n".join([f"{m['role']}: {m['content']}" for m in messages])
            for gm in ["gemini-2.5-flash", "gemini-2.0-flash"]:
                r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{gm}:generateContent?key={key}", headers=ua, json={"contents": [{"parts": [{"text": gem_txt}]}]}, timeout=8.0)
                if r.status_code == 200 and "candidates" in r.json():
                    return True, r.json()["candidates"][0]["content"]["parts"][0]["text"].strip(), f"GEMINI // {gm.upper()}"

        elif prov == "nvidia_nim" and cfg.get("nvidia_nim_key"):
            key = clean_api_key(cfg["nvidia_nim_key"])
            r = requests.post("https://integrate.api.nvidia.com/v1/chat/completions", headers={**ua, "Authorization": f"Bearer {key}"}, json={"model": "nvidia/llama-3.1-nemotron-70b-instruct", "messages": full_msgs, "temperature": 0.35, "max_tokens": max_tokens}, timeout=9.0)
            if r.status_code == 200 and "choices" in r.json():
                return True, r.json()["choices"][0]["message"]["content"].strip(), "NVIDIA // NEMOTRON"

        elif prov == "openai" and cfg.get("openai_api_key"):
            key = clean_api_key(cfg["openai_api_key"])
            r = requests.post("https://api.openai.com/v1/chat/completions", headers={**ua, "Authorization": f"Bearer {key}"}, json={"model": "gpt-4o", "messages": full_msgs, "temperature": 0.3, "max_tokens": max_tokens}, timeout=9.0)
            if r.status_code == 200 and "choices" in r.json():
                return True, r.json()["choices"][0]["message"]["content"].strip(), "OPENAI // GPT-4O"

        elif prov == "ollama" and is_ollama_port_open():
            model_name = cfg.get("ollama_model") or "qwen2.5:7b"
            r = requests.post(OLLAMA_URL, json={"model": model_name, "messages": full_msgs, "stream": False, "keep_alive": "24h"}, timeout=8.0)
            if r.status_code == 200:
                ans = re.sub(r"<think>.*?</think>", "", r.json().get("message", {}).get("content", ""), flags=re.DOTALL).strip()
                if ans: return True, ans, f"LOCAL // {model_name.upper()}"
    except Exception:
        pass
    return False, "", ""

def universal_agent_reach(query_or_url: str) -> str:
    q = (query_or_url or "").strip()
    if not q: return ""
    findings = []
    url_m = re.search(r"(https?://\S+)", q)
    if url_m:
        try:
            req = urllib.request.Request(f"https://r.jina.ai/{url_m.group(1)}", headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=4.5) as resp:
                findings.append("[Webpage Content]:\n" + resp.read().decode("utf-8", errors="ignore")[:3200])
        except Exception:
            pass
        return "\n".join(findings)

    clean_q = re.sub(r"\b(hey jarvis|jarvis|please|search|research|explain|tell me about)\b", "", q, flags=re.I).strip(" ?.,")[:80]
    if clean_q:
        try:
            nq = urllib.parse.quote(clean_q)
            req = urllib.request.Request(f"https://news.google.com/rss/search?q={nq}&hl=en-US&gl=US&ceid=US:en", headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=2.5) as resp:
                for item in ET.fromstring(resp.read()).findall(".//item")[:4]:
                    t = item.findtext("title") or ""
                    if t: findings.append(f"[Live News]: {t}")
        except Exception:
            pass
    return "\n".join(findings)[:2800]

def query_smart_hybrid_llm(user_prompt: str, system_prompt: str, messages: list, force_cloud=True, mode_override="", max_tokens=2400) -> tuple[str, str]:
    cfg = load_ai_config()
    tg_summary = " | ".join([f"{t['name']}: {t['messages'][-1]['text']}" for t in TELEGRAM_THREADS[:10] if t.get("messages")])
    full_sys = (
        f"{system_prompt}\n"
        f"User Memory: {get_memory_context_string()}\n"
        f"Active Telegram Chats: {tg_summary}\n"
        "CRITICAL RULE: Never introduce yourself with a generic greeting when given a task—immediately execute the task, solve the problem, or answer the question with deep, expert intelligence."
    )
    low = user_prompt.lower()
    enriched = list(messages)

    if any(w in low for w in ["latest", "news", "price", "score", "weather", "today", "2026", "http://", "https://", "research", "who won"]):
        reach_ctx = universal_agent_reach(user_prompt)
        if reach_ctx and enriched:
            last_m = dict(enriched[-1])
            last_m["content"] = f"{last_m['content']}\n\n[LIVE WEB DATA]:\n{reach_ctx}"
            enriched[-1] = last_m

    full_msgs = [{"role": "system", "content": full_sys}] + enriched
    cascade = ["openrouter", "groq", "gemini", "nvidia_nim", "openai", "ollama"]
    if mode_override == "ollama":
        cascade = ["ollama", "openrouter"]

    for prov in cascade:
        ok, text, label = call_single_provider(prov, cfg, full_msgs, full_sys, enriched, max_tokens=max_tokens)
        if ok and text:
            STATE["aiProviderBadge"] = label
            return text, label

    return "At your service, sir. All systems operational.", "HYBRID READY"

# ============================================================================
# 5. 6 SHORT-NAMED MASTER BOTS (ATLAS, NOVA, PRISM, QUANT, ORACLE, SOPHIA)
# ============================================================================
AGENT_COMMS_LOG = []
TEAM_CHAT_HISTORIES = {k: [] for k in ["coding", "idea", "image", "finance", "research", "study"]}
ACTIVE_BOT_STEERING = {k: [] for k in ["coding", "idea", "image", "finance", "research", "study"]}
BOT_PROGRESS = {
    k: {"busy": False, "pct": 0, "stage": "Standby", "task": "", "lastOutput": ""}
    for k in ["coding", "idea", "image", "finance", "research", "study"]
}
LATEST_BUILD_HTML = "<!DOCTYPE html><html><body style='background:#03060E;color:#00F0FF;font-family:sans-serif;display:flex;align-items:center;justify-content:center;height:100vh;'><h1>ATLAS // 3D & Game Sandbox Ready — Ask ATLAS to build any 3D site or game!</h1></body></html>"

TEAM_BOTS = {
    "coding": {
        "id": "coding",
        "shortName": "ATLAS",
        "botName": "ATLAS // 3D & Code Architect",
        "color": "#00F0FF",
        "voice": "en-US-ChristopherNeural",
        "persona": "You are ATLAS, Matin's Principal 3D WebGL, Game Engine & Full-Stack Coding Bot. Never give generic introductions—always write complete, working code or technical architecture immediately.",
        "subAgents": [("3D Architect", "Design 3D scene & physics."), ("Principal Engineer", "Write full HTML5/Three.js code."), ("QA Lead", "Verify controls & performance.")]
    },
    "idea": {
        "id": "idea",
        "shortName": "NOVA",
        "botName": "NOVA // Venture & Strategy",
        "color": "#FACC15",
        "voice": "en-US-GuyNeural",
        "persona": "You are NOVA, Matin's Startup & Product Strategy Bot. Immediately deliver sharp, original product wedges, monetization models, and execution roadmaps.",
        "subAgents": [("Strategist", "Formulate product wedges."), ("VC Critic", "Stress-test unit economics."), ("Director", "Deliver 30-60-90 day roadmap.")]
    },
    "image": {
        "id": "image",
        "shortName": "PRISM",
        "botName": "PRISM // 4K Visual Art",
        "color": "#EC4899",
        "voice": "en-GB-SoniaNeural",
        "persona": "You are PRISM, Matin's Digital Art Director and Flux 4K Prompt Alchemist.",
        "subAgents": [("Cinematographer", "Define lens & lighting."), ("Flux Alchemist", "Craft 4K diffusion prompt.")]
    },
    "finance": {
        "id": "finance",
        "shortName": "QUANT",
        "botName": "QUANT // Wall Street & Crypto",
        "color": "#10B981",
        "voice": "en-US-EricNeural",
        "persona": "You are QUANT, Matin's Quantitative Hedge Fund Strategist analyzing macro liquidity, crypto, equities, valuation, and asymmetric setups.",
        "subAgents": [("Macro Analyst", "Analyze market drivers."), ("Risk Modeler", "Evaluate valuation & risk."), ("CIO", "Deliver bull/base/bear thesis.")]
    },
    "research": {
        "id": "research",
        "shortName": "ORACLE",
        "botName": "ORACLE // Deep Web Intelligence",
        "color": "#A855F7",
        "voice": "en-AU-WilliamNeural",
        "persona": "You are ORACLE, Matin's Principal Research Director with Universal Agent Reach across the web, papers, YouTube, and social media.",
        "subAgents": [("Harvester", "Extract live web data."), ("Fact-Checker", "Verify claims."), ("Lead", "Compile executive briefing.")]
    },
    "study": {
        "id": "study",
        "shortName": "SOPHIA",
        "botName": "SOPHIA // Feynman Professor",
        "color": "#3B82F6",
        "voice": "en-GB-LibbyNeural",
        "persona": "You are SOPHIA, Matin's MIT/Oxford Professor Bot who teaches advanced math, physics, CS, or science from first principles with crystal clarity.",
        "subAgents": [("Lecturer", "Derive core theory."), ("Intuition Builder", "Create real-world analogy."), ("Quizmaster", "Provide 2 active-recall questions.")]
    }
}

def extract_html_if_present(text: str) -> str:
    m = re.search(r"```(?:html)?\s*\n(<!DOCTYPE html[\s\S]*?</html>)\s*```", text, re.I)
    if m: return m.group(1).strip()
    idx = text.lower().find("<!doctype html")
    if idx != -1 and "</html>" in text.lower():
        return text[idx : text.lower().rfind("</html>") + 7].strip()
    return ""

def set_bot_progress(team_id: str, busy: bool, pct: int, stage: str):
    BOT_PROGRESS[team_id]["busy"] = busy
    BOT_PROGRESS[team_id]["pct"] = pct
    BOT_PROGRESS[team_id]["stage"] = stage
    STATE["botProgress"] = dict(BOT_PROGRESS)

def interact_with_active_bot(team_id: str, user_msg: str) -> str:
    bot = TEAM_BOTS.get(team_id, TEAM_BOTS["coding"])
    prog = BOT_PROGRESS.get(team_id, {})
    low = user_msg.lower()

    if any(k in low for k in ["how much", "progress", "status", "are you done", "how far", "what step", "report"]):
        if prog.get("busy"):
            rep = f"{bot['shortName']}: I am at {prog['pct']}% completion ({prog['stage']}), sir."
        elif prog.get("pct") == 100:
            rep = f"{bot['shortName']}: Mission is 100% complete, sir. Ready for your next instruction."
        else:
            rep = f"{bot['shortName']} standing by, sir."
        STATE["reply"] = rep
        speak_async(rep, bot["voice"])
        return rep

    if prog.get("busy"):
        ACTIVE_BOT_STEERING.setdefault(team_id, []).append(user_msg)
        steer_entry = {"ts": time.strftime("%H:%M:%S"), "team": bot["botName"], "color": "#FACC15", "agent": f"{bot['shortName']} // LIVE STEERING", "model": "MID-FLIGHT OVERRIDE", "text": f"Adapting live to: \"{user_msg}\""}
        AGENT_COMMS_LOG.append(steer_entry)
        STATE["agentComms"] = AGENT_COMMS_LOG[-24:]
        TEAM_CHAT_HISTORIES.setdefault(team_id, []).append({"role": "user", "content": f"[Live Steering]: {user_msg}"})
        rep = f"{bot['shortName']} copy that! Adapting work at {prog['pct']}% to include: {user_msg}."
        STATE["reply"] = rep
        speak_async(rep, bot["voice"])
        return rep

    threading.Thread(target=run_team_bot_mission, args=(team_id, user_msg, "smart", False, "hd", "Cyberpunk Neon", True), daemon=True).start()
    rep = f"{bot['shortName']} executing your task now, sir."
    STATE["reply"] = rep
    speak_async(rep, bot["voice"])
    return rep

def run_team_bot_mission(team_id: str, user_msg: str, exec_mode="smart", run_sub_swarm=False, img_quality="hd", img_style="Cyberpunk Neon", speak_out=True) -> dict:
    global AGENT_COMMS_LOG, LATEST_BUILD_HTML
    bot = TEAM_BOTS.get(team_id, TEAM_BOTS["coding"])
    hist = TEAM_CHAT_HISTORIES.setdefault(team_id, [])

    if BOT_PROGRESS[team_id]["busy"]:
        interact_with_active_bot(team_id, user_msg)
        return {"ok": True, "steered": True, "bot": bot, "history": hist[-18:], "comms": AGENT_COMMS_LOG[-24:]}

    ACTIVE_BOT_STEERING[team_id] = []
    hist.append({"role": "user", "content": user_msg})
    set_bot_progress(team_id, True, 20, "Analyzing & Gathering Intelligence")

    def push_step(agent_name, model_lbl, text, html_prev="", img_url=""):
        entry = {"ts": time.strftime("%H:%M:%S"), "teamId": team_id, "team": bot["botName"], "color": bot["color"], "agent": agent_name, "model": model_lbl, "text": text}
        AGENT_COMMS_LOG.append(entry)
        STATE["agentComms"] = AGENT_COMMS_LOG[-24:]
        hist.append({"role": "assistant", "agent": agent_name, "model": model_lbl, "content": text, "htmlPreview": html_prev, "imageUrl": img_url})
        STATE["botHistories"] = TEAM_CHAT_HISTORIES

    try:
        if team_id == "image":
            set_bot_progress(team_id, True, 50, "Crafting 4K Diffusion Prompt")
            alch_sys = f"{bot['persona']} Output ONLY a vivid, comma-separated English prompt (max 55 words) for Flux 4K."
            enhanced, m_lbl = query_smart_hybrid_llm(user_msg, alch_sys, [{"role": "user", "content": f"Style: {img_style}. Subject: {user_msg}"}], force_cloud=True)
            if ACTIVE_BOT_STEERING.get(team_id):
                enhanced += ", " + ", ".join(ACTIVE_BOT_STEERING[team_id])
            enhanced = re.sub(r'["\n\r]', ' ', enhanced or f"{user_msg}, {img_style}, 8k masterpiece").strip()
            set_bot_progress(team_id, True, 85, "Rendering 4K Artwork")
            dims = {"draft": (512, 512), "hd": (1024, 1024), "ultra": (1536, 1536)}.get(img_quality, (1024, 1024))
            seed = int(time.time()) % 999999
            img_url = f"https://image.pollinations.ai/prompt/{urllib.parse.quote(enhanced + ', ' + img_style)}?width={dims[0]}&height={dims[1]}&seed={seed}&nologo=true&model=flux"
            reply_txt = f"Rendered {img_quality.upper()} ({dims[0]}x{dims[1]}) artwork.\nPrompt: {enhanced}"
            push_step("PRISM • Flux 4K Engine", m_lbl, reply_txt, img_url=img_url)
            set_bot_progress(team_id, False, 100, "Complete")
            STATE["reply"] = f"PRISM: Artwork rendered, sir."
            if speak_out: speak_async(STATE["reply"], bot["voice"])
            return {"ok": True, "bot": bot, "reply": reply_txt, "imageUrl": img_url, "history": hist[-18:], "comms": AGENT_COMMS_LOG[-24:]}

        low_msg = user_msg.lower()
        wants_build = team_id == "coding" and any(k in low_msg for k in ["3d", "landing page", "website", "game", "build", "create", "design", "app", "three.js", "shader", "arcade", "play"])
        if wants_build:
            set_bot_progress(team_id, True, 45, "Writing Three.js 3D / 60FPS Game Code")
            push_step("ATLAS • Principal Engineer", "COMPILING", f"Building complete interactive HTML5 + Three.js 3D / Game for '{user_msg}'...")
            steer_extra = ("\nLIVE USER MODIFICATIONS: " + " | ".join(ACTIVE_BOT_STEERING[team_id])) if ACTIVE_BOT_STEERING.get(team_id) else ""
            build_sys = (
                f"{bot['persona']}\n"
                "Write a COMPLETE, single-file HTML5 application (`<!DOCTYPE html><html>...</html>`) inside ```html ... ```.\n"
                "- For 3D Landing Pages: include `<script src=\"https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js\"></script>` and `<script src=\"https://cdn.tailwindcss.com\"></script>`. Build an interactive Three.js 3D canvas background behind glassmorphic hero cards and glowing CTAs.\n"
                "- For Games: build a 60FPS playable game with WASD/Arrow/Mouse controls, particle explosions, score HUD, and Restart button."
            )
            raw_out, m_used = query_smart_hybrid_llm(user_msg + steer_extra, build_sys, [{"role": "user", "content": f"Build complete runnable HTML5 code now for: {user_msg}{steer_extra}"}], force_cloud=True, max_tokens=3200)
            set_bot_progress(team_id, True, 90, "Mounting Live Sandbox")
            html_code = extract_html_if_present(raw_out)
            saved_path = ""
            if html_code:
                LATEST_BUILD_HTML = html_code
                fname = f"atlas_{int(time.time())}.html"
                saved_path = os.path.join(CREATIONS_DIR, fname)
                with open(saved_path, "w", encoding="utf-8") as f: f.write(html_code)
                summary_txt = f"Interactive 3D / Game Build Compiled ({len(html_code)} bytes) & mounted in live preview and at http://127.0.0.1:17779!"
                push_step("ATLAS • Principal Engineer", m_used, summary_txt, html_prev=html_code)
            else:
                push_step("ATLAS • Principal Engineer", m_used, raw_out)
            set_bot_progress(team_id, False, 100, "Complete")
            STATE["reply"] = f"ATLAS: Interactive 3D build is live in the viewport, sir."
            if speak_out: speak_async(STATE["reply"], bot["voice"])
            return {"ok": True, "bot": bot, "reply": raw_out, "htmlPreview": html_code, "savedPath": saved_path, "history": hist[-18:], "comms": AGENT_COMMS_LOG[-24:]}

        set_bot_progress(team_id, True, 60, f"Synthesizing {bot['shortName']} Master Solution")
        steer_extra = ("\nLIVE USER STEERING: " + " | ".join(ACTIVE_BOT_STEERING[team_id])) if ACTIVE_BOT_STEERING.get(team_id) else ""
        sys_p = (
            f"{bot['persona']} Execute the user's request directly and thoroughly (do NOT just introduce yourself!). "
            "Cover all key angles with concrete facts, numbers, code, or strategy:"
        )
        out_txt, m_used = query_smart_hybrid_llm(user_msg + steer_extra, sys_p, hist[-6:] + [{"role": "user", "content": user_msg + steer_extra}], force_cloud=True, mode_override=exec_mode)
        out_txt = out_txt or "Task complete, sir."
        push_step(bot["shortName"], m_used, out_txt)
        set_bot_progress(team_id, False, 100, "Complete")
        short_spoken = re.sub(r"[*`#_\-]", "", out_txt).split("\n")[0][:180]
        STATE["reply"] = f"{bot['shortName']}: {short_spoken}"
        if speak_out:
            speak_async(short_spoken, bot["voice"])
        return {"ok": True, "bot": bot, "reply": out_txt, "history": hist[-18:], "comms": AGENT_COMMS_LOG[-24:]}
    finally:
        BOT_PROGRESS[team_id]["busy"] = False
        STATE["botProgress"] = dict(BOT_PROGRESS)

defjarvis_auto_reply = jarvis_auto_reply_telegram

# ============================================================================
# 6. FASTAPI ENDPOINTS (TELEGRAM QR + PHONE AUTH, GITHUB SYNC & ARENA AI)
# ============================================================================
api = FastAPI()
api.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

@api.get("/api/health")
def get_health(): return JSONResponse({"ok": True, "mode": STATE["mode"], "aiBadge": STATE["aiProviderBadge"]})

@api.get("/", response_class=HTMLResponse)
@api.get("/studio", response_class=HTMLResponse)
def get_studio_sandbox():
    return HTMLResponse(LATEST_BUILD_HTML)

@api.post("/api/shutdown")
def post_shutdown():
    stop_speaking_immediately()
    set_windows_notifications_enabled(True)
    threading.Timer(0.1, lambda: os._exit(0)).start()
    return JSONResponse({"ok": True})

@api.post("/api/stop_speaking")
def post_stop_speaking():
    stop_speaking_immediately()
    STATE["reply"] = "Speech stopped, sir."
    return JSONResponse({"ok": True})

@api.post("/api/switch_persona")
def post_switch_persona(payload: dict):
    target = payload.get("persona", "jarvis")
    STATE["activePersona"] = target
    if target == "jarvis":
        STATE["reply"] = "Switched comms to J.A.R.V.I.S. Master Mind. Bots continue in background, sir."
    elif target in TEAM_BOTS:
        STATE["activeBotLink"] = target
        STATE["reply"] = f"Direct comms linked to {TEAM_BOTS[target]['shortName']}, sir."
    return JSONResponse({"ok": True, "activePersona": target})

@api.get("/api/focus")
def get_focus(): return JSONResponse({"ok": True, "focus": FOCUS_STATE})

@api.post("/api/focus")
def post_focus(payload: dict):
    act = payload.get("action", "start")
    if act == "start":
        st = start_focus_timer(
            payload.get("minutes", 25),
            payload.get("mode", "study"),
            payload.get("label", "Deep Study"),
            payload.get("goal", ""),
            payload.get("blockDistractions", True),
            payload.get("blockNotifications", True),
            payload.get("customKeywords", "")
        )
    else:
        st = control_focus_timer(act, int(payload.get("extraMinutes", 5)))
    return JSONResponse({"ok": True, "focus": st})

@api.post("/api/conversation_mode")
def post_conv_mode(payload: dict = None):
    global CONVERSATION_MODE_ACTIVE, CONTINUOUS_SESSION_ACTIVE
    CONVERSATION_MODE_ACTIVE = not CONVERSATION_MODE_ACTIVE if payload is None or "enable" not in payload else bool(payload["enable"])
    if not CONVERSATION_MODE_ACTIVE:
        CONTINUOUS_SESSION_ACTIVE = False
    STATE["conversationMode"] = CONVERSATION_MODE_ACTIVE
    STATE["continuousSession"] = CONTINUOUS_SESSION_ACTIVE
    STATE["mode"] = "listening" if CONVERSATION_MODE_ACTIVE else "idle"
    STATE["reply"] = "Conversation Mode ON — speak freely without wake words, sir." if CONVERSATION_MODE_ACTIVE else "Conversation Mode OFF."
    if CONVERSATION_MODE_ACTIVE:
        play_cached_phrase("conv_on")
    else:
        stop_speaking_immediately()
    return JSONResponse({"ok": True, "conversationMode": CONVERSATION_MODE_ACTIVE})

@api.get("/api/ai_config")
def get_ai_cfg(): return JSONResponse({"ok": True, "config": load_ai_config()})

@api.post("/api/ai_config")
def post_ai_cfg(payload: dict):
    return JSONResponse({"ok": True, "config": save_ai_config(payload)})

@api.get("/api/team_bots")
def get_team_bots(): return JSONResponse({"ok": True, "bots": TEAM_BOTS, "histories": TEAM_CHAT_HISTORIES, "comms": AGENT_COMMS_LOG[-24:], "progress": BOT_PROGRESS})

@api.post("/api/team_dispatch")
def post_team_dispatch(payload: dict):
    tid = payload.get("team", "coding")
    prompt = payload.get("prompt", "")
    STATE["activePersona"] = tid
    STATE["activeBotLink"] = tid
    if payload.get("asyncStream", False):
        threading.Thread(target=run_team_bot_mission, args=(tid, prompt, payload.get("mode", "smart"), bool(payload.get("swarm", False)), payload.get("quality", "hd"), payload.get("style", "Cyberpunk Neon"), True), daemon=True).start()
        return JSONResponse({"ok": True, "streaming": True})
    return JSONResponse(run_team_bot_mission(tid, prompt, payload.get("mode", "smart"), bool(payload.get("swarm", False)), payload.get("quality", "hd"), payload.get("style", "Cyberpunk Neon"), True))

@api.post("/api/workflow_run")
def post_workflow_run(payload: dict):
    steps = payload.get("steps", ["idea", "coding"])
    goal = payload.get("goal", "")
    ctx = f"WORKFLOW GOAL: {goal}\n"
    out_steps = []
    last_html = ""
    for st in steps:
        t0 = time.time()
        if st in TEAM_BOTS:
            res = run_team_bot_mission(st, ctx, exec_mode="smart", run_sub_swarm=False, speak_out=False)
            if res.get("htmlPreview"): last_html = res["htmlPreview"]
            ctx += f"\n\n[{TEAM_BOTS[st]['botName']}]:\n{res.get('reply','')}"
            out_steps.append({"step": TEAM_BOTS[st]["botName"], "color": TEAM_BOTS[st]["color"], "ms": int((time.time()-t0)*1000), "output": res.get("reply","")})
    return JSONResponse({"ok": True, "steps": out_steps, "htmlPreview": last_html})

@api.get("/api/memory")
def get_memory(): return JSONResponse({"ok": True, "memory": load_memory_graph()})

@api.post("/api/memory_add")
def post_memory_add(payload: dict):
    return JSONResponse({"ok": True, "memory": add_memory_node(payload.get("label", "Fact"), payload.get("group", "fact"), payload.get("detail", ""), payload.get("connectTo", "matin"))})

@api.post("/api/memory_delete")
def post_memory_delete(payload: dict):
    return JSONResponse({"ok": True, "memory": delete_memory_node(payload.get("id", ""))})

@api.post("/api/git_sync")
def post_git_sync(payload: dict):
    act = payload.get("action", "push")
    if act == "init_and_push":
        return JSONResponse(github_init_and_push_repo(payload.get("repoName", "jarvis-os"), payload.get("commitMsg", "Jarvis OS Sync")))
    elif act == "pull":
        return JSONResponse(github_pull_latest())
    elif act == "export_arena":
        prompt_txt = build_arena_ai_prompt_bundle(payload.get("task", ""))
        pyperclip.copy(prompt_txt)
        return JSONResponse({"ok": True, "message": "Copied full Jarvis codebase prompt to clipboard! Paste (Ctrl+V) in Arena AI.", "prompt": prompt_txt})
    elif act == "apply_arena":
        return JSONResponse(apply_arena_ai_response_patch(payload.get("patch", "")))
    return JSONResponse({"ok": False, "message": "Unknown git_sync action."})

@api.post("/api/telegram_qr_login")
def post_tg_qr_login():
    async def _start_qr():
        client = await _ensure_tg_connected()
        if await client.is_user_authorized():
            await _async_sync_dialogs(limit=75)
            return {"ok": True, "authorized": True, "status": TG_AUTH_STATE["status"], "threads": TELEGRAM_THREADS}
        qr_login = await client.qr_login()
        TG_AUTH_STATE["qr_url"] = qr_login.url
        TG_AUTH_STATE["status"] = "Scan this QR Code with your phone: Telegram -> Settings -> Devices -> Link Desktop Device"
        STATE["tgAuth"] = dict(TG_AUTH_STATE)

        async def _wait_scan():
            try:
                await qr_login.wait(timeout=120)
                TG_AUTH_STATE["qr_url"] = ""
                await _async_sync_dialogs(limit=75)
            except Exception as e:
                log_msg(f"QR wait ended: {e}")

        asyncio.create_task(_wait_scan())
        return {"ok": True, "qr_url": qr_login.url, "status": TG_AUTH_STATE["status"]}
    try:
        return JSONResponse(run_tg_coro(_start_qr(), timeout=15))
    except Exception as e:
        return JSONResponse({"ok": False, "status": f"QR Login error: {e}"})

@api.post("/api/telegram_auth_send_code")
def post_tg_send_code(payload: dict):
    raw_phone = (payload.get("phone") or "").strip().replace(" ", "").replace("-", "")
    if raw_phone and not raw_phone.startswith("+"):
        raw_phone = "+" + raw_phone
    if not raw_phone:
        return JSONResponse({"ok": False, "status": "Enter your phone number with country code (e.g. +98912... or +905...)."})

    async def _send():
        client = await _ensure_tg_connected()
        res = await client.send_code_request(raw_phone)
        TG_AUTH_STATE["phone"] = raw_phone
        TG_AUTH_STATE["phone_code_hash"] = res.phone_code_hash
        code_type = type(res.type).__name__
        where = "inside your Telegram App (check the 'Telegram' service chat on your phone!)" if "App" in code_type else f"via {code_type}"
        TG_AUTH_STATE["status"] = f"Code sent {where}! Enter the 5-digit code and click Verify."
        STATE["tgAuth"] = dict(TG_AUTH_STATE)
        return {"ok": True, "status": TG_AUTH_STATE["status"]}
    try:
        return JSONResponse(run_tg_coro(_send(), timeout=18))
    except Exception as e:
        err_str = f"Telegram error: {e} — Tip: Click 'QR Login' right next to Send Code to link immediately without waiting for a code!"
        TG_AUTH_STATE["status"] = err_str
        STATE["tgAuth"] = dict(TG_AUTH_STATE)
        return JSONResponse({"ok": False, "status": err_str})

@api.post("/api/telegram_auth_sign_in")
def post_tg_sign_in(payload: dict):
    raw_phone = (payload.get("phone") or TG_AUTH_STATE.get("phone") or "").strip().replace(" ", "").replace("-", "")
    if raw_phone and not raw_phone.startswith("+"):
        raw_phone = "+" + raw_phone
    code = (payload.get("code") or "").strip()
    pwd  = (payload.get("password") or "").strip()
    async def _signin():
        client = await _ensure_tg_connected()
        try:
            if code:
                await client.sign_in(phone=raw_phone, code=code, phone_code_hash=TG_AUTH_STATE.get("phone_code_hash"))
            elif pwd:
                await client.sign_in(password=pwd)
        except SessionPasswordNeededError:
            if pwd:
                await client.sign_in(password=pwd)
            else:
                TG_AUTH_STATE["needs_2fa"] = True
                TG_AUTH_STATE["status"] = "2FA Password required! Type your Telegram 2FA Cloud Password in the 2FA box and click Verify again."
                STATE["tgAuth"] = dict(TG_AUTH_STATE)
                return {"ok": False, "needs_2fa": True, "status": TG_AUTH_STATE["status"]}
        threads = await _async_sync_dialogs(limit=75)
        return {"ok": True, "authorized": True, "status": TG_AUTH_STATE["status"], "threads": threads}
    try:
        return JSONResponse(run_tg_coro(_signin(), timeout=25))
    except Exception as e:
        return JSONResponse({"ok": False, "status": f"Sign-in error: {e}"})

@api.get("/api/telegram_inbox")
def get_tg_inbox():
    try:
        if TG_AUTH_STATE.get("authorized"):
            run_tg_coro(_async_sync_dialogs(limit=75), timeout=12)
    except Exception:
        pass
    return JSONResponse({"ok": True, "auth": TG_AUTH_STATE, "threads": TELEGRAM_THREADS, "inbox": TELEGRAM_MESSAGES[-35:]})

@api.post("/api/telegram_select")
def post_tg_select(payload: dict):
    tid = str(payload.get("threadId", ""))
    msgs = []
    try:
        msgs = run_tg_coro(_async_load_chat_history(tid, limit=50), timeout=12) or []
    except Exception as e:
        log_msg(f"History load error: {e}")
    return JSONResponse({"ok": True, "threadId": tid, "messages": msgs, "threads": TELEGRAM_THREADS})

@api.post("/api/telegram_test")
def post_tg_test():
    try:
        if TG_AUTH_STATE.get("authorized"):
            threads = run_tg_coro(_async_sync_dialogs(limit=75), timeout=15)
            return JSONResponse({"ok": True, "status": f"Synced {len(threads)} live chats & groups from {TG_AUTH_STATE['user_name']}!", "threads": threads, "auth": TG_AUTH_STATE})
    except Exception as e:
        return JSONResponse({"ok": False, "status": str(e)})
    return JSONResponse({"ok": False, "status": "Click 'QR Login' or enter your phone number and click 'Send Code' to link your personal Telegram account."})

@api.post("/api/telegram")
def post_telegram(payload: dict):
    rec = str(payload.get("recipient", ""))
    msg = (payload.get("message") or "").strip()
    try:
        ok, status = run_tg_coro(_async_send_tg_message(rec, msg), timeout=12)
    except Exception as e:
        ok, status = False, str(e)
    return JSONResponse({"ok": ok, "reply": status, "threads": TELEGRAM_THREADS})

@api.post("/api/telegram_ai_reply")
def post_tg_ai_reply(payload: dict = None):
    p = payload or {}
    return JSONResponse(jarvis_auto_reply_telegram(str(p.get("threadId", "")), p.get("instruction", "")))

@api.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await ws.accept()
    try:
        while True:
            await ws.send_json(STATE)
            await asyncio.sleep(0.12)
    except Exception:
        pass

@api.post("/api/audio_phrase")
def post_audio_phrase(payload: dict):
    b64 = payload.get("pcm_b64", "")
    force_ex = bool(payload.get("force_execute", False))
    if b64:
        try:
            audio_16k = np.frombuffer(base64.b64decode(b64), dtype=np.float32).copy()
            threading.Thread(target=handle_pcm_utterance, args=(audio_16k, force_ex), daemon=True).start()
        except Exception:
            pass
    return JSONResponse({"ok": True})

@api.post("/api/chat_sync")
def post_chat_sync(payload: dict):
    cmd = payload.get("command", "").strip()
    if not cmd: return JSONResponse({"ok": False, "reply": ""})
    reply = route_jarvis_command(cmd, media_fn=trigger_media)
    STATE["reply"] = reply
    persona = STATE.get("activePersona", "jarvis")
    voice = TEAM_BOTS[persona]["voice"] if persona in TEAM_BOTS else "en-GB-RyanNeural"
    speak_async(reply, voice)
    return JSONResponse({"ok": True, "reply": reply})

@api.post("/api/command")
def post_command(payload: dict):
    cmd = payload.get("command", "").strip()
    if cmd: execute_command_async(cmd)
    return JSONResponse({"ok": True, "reply": f"Processing: {cmd}..."})

@api.post("/api/media")
def post_media(payload: dict):
    trigger_media(payload.get("action", "toggle"))
    return JSONResponse({"ok": True})

if __name__ == "__main__":
    lock_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try: lock_sock.bind(("127.0.0.1", 17777))
    except socket.error: sys.exit(0)
    threading.Thread(target=load_whisper_background, daemon=True).start()
    threading.Thread(target=focus_timer_worker, daemon=True).start()
    threading.Thread(target=start_telethon_background_loop, daemon=True).start()
    threading.Thread(target=lambda: uvicorn.run(api, host="127.0.0.1", port=17779, log_config=None), daemon=True).start()
    log_msg("J.A.R.V.I.S. Core Server v18.0 (Telethon QR + Phone + GitHub Sync) online at http://127.0.0.1:17780 & 17779")
    uvicorn.run(api, host="127.0.0.1", port=17780, log_config=None)