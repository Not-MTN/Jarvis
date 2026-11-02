import os, sys, time, json, re, ctypes, ctypes.wintypes, psutil, threading, pyautogui, urllib.request, urllib.parse, asyncio, base64, ssl
from datetime import datetime, timezone

pyautogui.FAILSAFE = False
STORAGE_DIR = r"C:\Jarvis\storage"
os.makedirs(STORAGE_DIR, exist_ok=True)
if sys.stdout is None or sys.stderr is None:
    _log = open(os.path.join(STORAGE_DIR, "spotify_daemon.log"), "a", encoding="utf-8", buffering=1)
    sys.stdout = _log
    sys.stderr = _log

STATUS_FILE = os.path.join(STORAGE_DIR, "spotify_status.json")
ACTION_FILE = os.path.join(STORAGE_DIR, "spotify_action.json")
COVER_PATH  = os.path.join(STORAGE_DIR, "cover_cache.jpg")

SSL_CTX = ssl.create_default_context()
SSL_CTX.check_hostname = False
SSL_CTX.verify_mode = ssl.CERT_NONE

user32 = ctypes.windll.user32
WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.wintypes.BOOL, ctypes.wintypes.HWND, ctypes.wintypes.LPARAM)

cached_track_key = ""
cached_cover_data_url = ""
cached_duration = 210
cached_lyrics = []
cached_plain_lyrics = ""
fallback_pos = 0.0
last_tick_ts = time.time()
spotify_vol_pct = 75
fetching_key = ""

try:
    from winsdk.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as MediaManager
    HAS_WINSDK = True
except Exception:
    HAS_WINSDK = False

def get_spotify_pids():
    pids = set()
    for proc in psutil.process_iter(['pid', 'name']):
        try:
            if proc.info['name'] and proc.info['name'].lower() == 'spotify.exe':
                pids.add(proc.info['pid'])
        except Exception:
            pass
    return pids

def get_spotify_hwnd():
    spotify_pids = get_spotify_pids()
    if not spotify_pids:
        return None

    target_hwnd = None
    def enum_cb(hwnd, _lparam):
        nonlocal target_hwnd
        if user32.IsWindow(hwnd) and user32.IsWindowVisible(hwnd):
            pid = ctypes.wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value in spotify_pids and user32.GetWindowTextLengthW(hwnd) > 0:
                buff = ctypes.create_unicode_buffer(64)
                user32.GetClassNameW(hwnd, buff, 64)
                if "Chrome_WidgetWin" in buff.value:
                    target_hwnd = hwnd
                    return False
        return True

    user32.EnumWindows(WNDENUMPROC(enum_cb), 0)
    return target_hwnd

def set_spotify_internal_volume(target_pct):
    global spotify_vol_pct
    target_pct = max(0, min(100, int(target_pct)))
    spotify_vol_pct = target_pct
    try:
        from pycaw.pycaw import AudioUtilities, ISimpleAudioVolume
        for session in AudioUtilities.GetAllSessions():
            if session.Process and session.Process.name().lower() == "spotify.exe":
                session._ctl.QueryInterface(ISimpleAudioVolume).SetMasterVolume(target_pct / 100.0, None)
    except Exception:
        pass

def parse_lrc_lines(lrc_text):
    lines = []
    pattern = re.compile(r"\[(\d+):(\d+(?:\.\d+)?)\](.*)")
    for raw_line in (lrc_text or "").splitlines():
        m = pattern.match(raw_line.strip())
        if m:
            mins = int(m.group(1))
            secs = float(m.group(2))
            txt = m.group(3).strip()
            if txt:
                lines.append({"time": round(mins * 60.0 + secs, 2), "text": txt})
    lines.sort(key=lambda x: x["time"])
    return lines

def plain_to_timed_lines(plain_text, duration_sec):
    raw_lines = [l.strip() for l in (plain_text or "").splitlines() if l.strip() and not l.strip().startswith("[")]
    if not raw_lines:
        return []
    total_dur = max(45.0, float(duration_sec or 180.0) - 8.0)
    step = max(2.2, total_dur / max(1, len(raw_lines)))
    return [{"time": round(i * step, 2), "text": line} for i, line in enumerate(raw_lines)]

def http_get_json(url, timeout=4.0):
    try:
        import requests
        r = requests.get(url, headers={"User-Agent": "Mozilla/5.0 JarvisHUD/10.0"}, timeout=timeout)
        if r.status_code == 200:
            return r.json()
    except Exception:
        pass
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 JarvisHUD/10.0"})
        with urllib.request.urlopen(req, timeout=timeout, context=SSL_CTX) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None

def fetch_metadata_background(artist, track, key, target_dur):
    global cached_cover_data_url, cached_duration, cached_lyrics, cached_plain_lyrics
    clean_track = re.sub(r"\s*[\(\[\-].*?(?:remaster|feat|ft\.|version|edit|mix|live|mono|stereo).*$", "", track, flags=re.I).strip() or track.split(" - ")[0].strip()
    clean_artist = artist.split(",")[0].split("&")[0].strip() or artist.strip()

    for q_str in [f"{clean_artist} {clean_track}", f"{artist} {track}", clean_track]:
        if not q_str.strip():
            continue
        try:
            q = urllib.parse.quote(q_str)
            data = http_get_json(f"https://itunes.apple.com/search?term={q}&entity=song&limit=1", timeout=3.5)
            if isinstance(data, dict) and data.get("resultCount", 0) > 0:
                item = data["results"][0]
                art_url = item.get("artworkUrl100", "").replace("100x100bb.jpg", "512x512bb.jpg")
                dur = max(30, int(item.get("trackTimeMillis", 210000) / 1000))
                if target_dur <= 0:
                    cached_duration = dur
                if art_url:
                    req_img = urllib.request.Request(art_url, headers={"User-Agent": "Mozilla/5.0"})
                    with urllib.request.urlopen(req_img, timeout=3.5, context=SSL_CTX) as img_resp:
                        img_bytes = img_resp.read()
                        with open(COVER_PATH, "wb") as f:
                            f.write(img_bytes)
                        b64 = base64.b64encode(img_bytes).decode("ascii")
                        cached_cover_data_url = f"data:image/jpeg;base64,{b64}"
                break
        except Exception:
            pass

    eff_dur = target_dur if target_dur > 20 else cached_duration
    new_lyrics = []
    new_plain = ""

    if clean_artist and clean_track:
        exact_url = f"https://lrclib.net/api/get?artist_name={urllib.parse.quote(clean_artist)}&track_name={urllib.parse.quote(clean_track)}&duration={int(eff_dur)}"
        exact_data = http_get_json(exact_url, timeout=3.5)
        if isinstance(exact_data, dict):
            if exact_data.get("syncedLyrics"):
                new_lyrics = parse_lrc_lines(exact_data["syncedLyrics"])
            if exact_data.get("plainLyrics"):
                new_plain = exact_data["plainLyrics"].strip()

    if not new_lyrics:
        for query in [f"{clean_artist} {clean_track}", f"{artist} {track}", clean_track]:
            if not query.strip():
                continue
            items = http_get_json(f"https://lrclib.net/api/search?q={urllib.parse.quote(query)}", timeout=4.0)
            if isinstance(items, list) and len(items) > 0:
                synced_candidates = [it for it in items if it.get("syncedLyrics")]
                if synced_candidates:
                    synced_candidates.sort(key=lambda it: abs(float(it.get("duration") or eff_dur) - float(eff_dur)))
                    for best in synced_candidates:
                        parsed = parse_lrc_lines(best["syncedLyrics"])
                        if parsed:
                            new_lyrics = parsed
                            break
                if not new_plain:
                    for it in items:
                        if it.get("plainLyrics"):
                            new_plain = it["plainLyrics"].strip()
                            break
                if new_lyrics:
                    break

    if not new_lyrics and new_plain:
        new_lyrics = plain_to_timed_lines(new_plain, eff_dur)
    if not new_lyrics:
        new_lyrics = [{"time": 0.0, "text": f"♫ {track} • {artist}"}]

    if key == cached_track_key:
        cached_lyrics = new_lyrics
        cached_plain_lyrics = new_plain

def get_spotify_win32_title():
    spotify_pids = get_spotify_pids()
    if not spotify_pids:
        return None, False

    found_title = None
    is_paused = False

    def enum_cb(hwnd, _lparam):
        nonlocal found_title, is_paused
        if user32.IsWindow(hwnd):
            pid = ctypes.wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value in spotify_pids:
                length = user32.GetWindowTextLengthW(hwnd)
                if length > 0:
                    buff = ctypes.create_unicode_buffer(length + 1)
                    user32.GetWindowTextW(hwnd, buff, length + 1)
                    t = buff.value.strip()
                    if t in ["Spotify", "Spotify Free", "Spotify Premium"]:
                        is_paused = True
                    elif (" - " in t or " – " in t) and not t.startswith("Spotify") and t not in ["GDI+ Window", "Default IME", "MSCTFIME UI", "Chrome Legacy Window"]:
                        found_title = t.replace(" – ", " - ")
                        return False
        return True

    user32.EnumWindows(WNDENUMPROC(enum_cb), 0)
    return found_title, is_paused

async def get_spotify_session():
    if not HAS_WINSDK:
        return None
    try:
        mgr = await MediaManager.request_async()
        for s in mgr.get_sessions():
            sid = (s.source_app_user_model_id or "").lower()
            if "spotify" in sid:
                return s
        cur = mgr.get_current_session()
        if cur:
            return cur
    except Exception:
        pass
    return None

async def execute_action(act):
    global fallback_pos
    s = await get_spotify_session()
    atype = act.get("type")
    if atype == "seek":
        pos_sec = float(act.get("position", 0))
        fallback_pos = pos_sec
        if s:
            try:
                await s.try_change_playback_position_async(int(pos_sec * 10_000_000))
            except Exception:
                pass
    elif atype == "volume":
        set_spotify_internal_volume(act.get("value", 75))
    elif atype in ["shuffle", "repeat", "like"]:
        hwnd = get_spotify_hwnd()
        if hwnd:
            prev = user32.GetForegroundWindow()
            user32.SetForegroundWindow(hwnd)
            time.sleep(0.025)
            if atype == "shuffle": pyautogui.hotkey("ctrl", "s")
            elif atype == "repeat": pyautogui.hotkey("ctrl", "r")
            elif atype == "like": pyautogui.hotkey("alt", "shift", "b")
            time.sleep(0.015)
            if prev and prev != hwnd:
                user32.SetForegroundWindow(prev)

def compute_current_lyric(pos_sec):
    if not cached_lyrics:
        if cached_plain_lyrics:
            first_line = cached_plain_lyrics.splitlines()[0] if cached_plain_lyrics.splitlines() else ""
            return first_line, 0
        return "", -1
    idx = 0
    adjusted_pos = pos_sec + 0.15
    for i, item in enumerate(cached_lyrics):
        if adjusted_pos >= item["time"]:
            idx = i
        else:
            break
    return cached_lyrics[idx]["text"], idx

async def poll_media():
    global cached_track_key, cached_duration, fallback_pos, last_tick_ts, fetching_key, cached_lyrics
    now = time.time()
    dt = max(0.0, now - last_tick_ts)
    last_tick_ts = now

    win_title, is_paused = get_spotify_win32_title()
    s = await get_spotify_session()

    if s:
        try:
            props = await s.try_get_media_properties_async()
            tl = s.get_timeline_properties()
            pb = s.get_playback_info()
            if props and props.title:
                artist = (props.artist or "Spotify").strip()
                track = (props.title or "").strip()
                playing = (pb.playback_status == 4) if pb else True
                dur = float(tl.end_time.total_seconds()) if (tl and tl.end_time) else float(cached_duration)
                if dur <= 0:
                    dur = float(cached_duration)
                else:
                    cached_duration = int(dur)

                key = f"{artist}::{track}"
                if key != cached_track_key:
                    cached_track_key = key
                    fallback_pos = 0.0
                    cached_lyrics = []
                    if fetching_key != key:
                        fetching_key = key
                        threading.Thread(target=fetch_metadata_background, args=(artist, track, key, dur), daemon=True).start()

                smtc_pos = float(tl.position.total_seconds()) if (tl and tl.position) else 0.0
                if playing and tl and getattr(tl, "last_updated_time", None):
                    try:
                        now_utc = datetime.now(timezone.utc)
                        elapsed = (now_utc - tl.last_updated_time).total_seconds()
                        if 0.0 <= elapsed < 300.0:
                            smtc_pos = min(dur, smtc_pos + elapsed)
                    except Exception:
                        pass

                if smtc_pos > 0 and abs(smtc_pos - fallback_pos) > 0.6:
                    fallback_pos = smtc_pos
                elif playing:
                    fallback_pos = min(dur, fallback_pos + dt)

                cur_line, cur_idx = compute_current_lyric(fallback_pos)
                return {
                    "active": True,
                    "playing": playing,
                    "artist": artist,
                    "track": track,
                    "cover_url": cached_cover_data_url,
                    "position": round(fallback_pos, 2),
                    "duration": int(dur),
                    "updatedAtMs": int(time.time() * 1000),
                    "volume": spotify_vol_pct,
                    "currentLyric": cur_line,
                    "currentLyricIndex": cur_idx,
                    "lyrics": cached_lyrics
                }
        except Exception:
            pass

    if win_title and " - " in win_title:
        parts = win_title.split(" - ", 1)
        artist, track = parts[0].strip(), parts[1].strip()
        key = f"{artist}::{track}"
        if key != cached_track_key:
            cached_track_key = key
            fallback_pos = 0.0
            cached_lyrics = []
            if fetching_key != key:
                fetching_key = key
                threading.Thread(target=fetch_metadata_background, args=(artist, track, key, cached_duration), daemon=True).start()
        else:
            fallback_pos = min(float(cached_duration), fallback_pos + dt)

        cur_line, cur_idx = compute_current_lyric(fallback_pos)
        return {
            "active": True,
            "playing": True,
            "artist": artist,
            "track": track,
            "cover_url": cached_cover_data_url,
            "position": round(fallback_pos, 2),
            "duration": int(cached_duration),
            "updatedAtMs": int(time.time() * 1000),
            "volume": spotify_vol_pct,
            "currentLyric": cur_line,
            "currentLyricIndex": cur_idx,
            "lyrics": cached_lyrics
        }

    if is_paused and cached_track_key and "::" in cached_track_key:
        artist, track = cached_track_key.split("::", 1)
        cur_line, cur_idx = compute_current_lyric(fallback_pos)
        return {
            "active": True,
            "playing": False,
            "artist": artist,
            "track": track,
            "cover_url": cached_cover_data_url,
            "position": round(fallback_pos, 2),
            "duration": int(cached_duration),
            "updatedAtMs": int(time.time() * 1000),
            "volume": spotify_vol_pct,
            "currentLyric": cur_line,
            "currentLyricIndex": cur_idx,
            "lyrics": cached_lyrics
        }

    return {
        "active": False,
        "playing": False,
        "artist": "",
        "track": "Spotify Ready",
        "cover_url": "",
        "position": 0,
        "duration": 0,
        "updatedAtMs": int(time.time() * 1000),
        "volume": spotify_vol_pct,
        "currentLyric": "",
        "currentLyricIndex": -1,
        "lyrics": []
    }

def safe_write_status(st):
    payload = json.dumps(st)
    for _ in range(3):
        try:
            with open(STATUS_FILE, "w", encoding="utf-8") as f:
                f.write(payload)
            return
        except Exception:
            time.sleep(0.02)

async def main():
    print("[SPOTIFY DAEMON] Online and linked.")
    while True:
        try:
            if os.path.exists(ACTION_FILE):
                try:
                    with open(ACTION_FILE, "r", encoding="utf-8") as f:
                        act = json.load(f)
                    os.remove(ACTION_FILE)
                    await execute_action(act)
                except Exception:
                    pass
            st = await poll_media()
            safe_write_status(st)
        except Exception:
            pass
        await asyncio.sleep(0.22)

if __name__ == "__main__":
    asyncio.run(main())