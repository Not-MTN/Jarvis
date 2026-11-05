import os, sys, json, re, time, base64, difflib, ctypes, urllib.parse, webbrowser, subprocess, shutil, tempfile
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

if pyautogui is not None:
    pyautogui.FAILSAFE = False
# Windows-only desktop APIs: stay importable elsewhere (tests, routing) and
# fail only if a Windows-only action is actually attempted.
user32 = ctypes.windll.user32 if sys.platform.startswith("win") else None

if pygame is not None:
    try:
        pygame.mixer.init()
    except Exception:
        pass

if sys.platform.startswith("win"):
    STORAGE_DIR = r"C:\Jarvis\storage"
else:
    STORAGE_DIR = os.path.join(tempfile.gettempdir(), "jarvis_brain")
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

# Local-only helper kept for screen analysis fallback. General questions do
# NOT come here any more; route_intent defers them to the server cascade.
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
            del CONVERSATION_HISTORY[:-12]  # keep only the recent context window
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

    # No PC-control intent matched: defer to the server's hybrid cascade
    # (query_smart_hybrid_llm), which has the provider order, circuit
    # breaker, deadline and stats. This used to call a private Ollama-only
    # fallback that shadowed the cascade and, with Ollama stopped, returned
    # a canned non-answer that blocked cloud providers from ever trying.
    return None
