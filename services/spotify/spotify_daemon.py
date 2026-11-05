"""J.A.R.V.I.S. Spotify link daemon.

Publishes ONE canonical status shape to ``storage/spotify_status.json``. Both
legacy keys (``track``, ``playing``, ``lyrics``) and HUD keys (``title``,
``is_playing``, ``current_lyric``) are written together, because the core API
and the Electron renderers historically disagreed about the contract.

Windows uses SMTC / window-title detection. Other platforms still run, keep the
status file fresh and publish an actionable reason instead of crashing on
``ctypes.windll`` or leaving stale cover art on screen.
"""

import asyncio
import base64
import ctypes
import json
import os
import platform
import re
import socket
import ssl
import sys
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

try:
    from core.paths import get_storage_dir
    STORAGE_DIR = get_storage_dir()
except Exception:
    STORAGE_DIR = os.path.join(ROOT, "storage")

os.makedirs(STORAGE_DIR, exist_ok=True)
STATUS_FILE = os.path.join(STORAGE_DIR, "spotify_status.json")
ACTION_FILE = os.path.join(STORAGE_DIR, "spotify_action.json")
COVER_PATH = os.path.join(STORAGE_DIR, "cover_cache.jpg")
MOCK_FILE = os.environ.get("JARVIS_SPOTIFY_MOCK", "").strip()
IS_WINDOWS = os.name == "nt"
SSL_CTX = ssl.create_default_context()

if sys.stdout is None or sys.stderr is None:
    try:
        _log = open(os.path.join(STORAGE_DIR, "spotify_daemon.log"), "a", encoding="utf-8", buffering=1)
        sys.stdout = _log
        sys.stderr = _log
    except Exception:
        pass

# ---------------------------------------------------------------- optional deps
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
    import requests
except Exception:
    requests = None

HAS_WINSDK = False
MediaManager = None
if IS_WINDOWS:
    try:
        from winsdk.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as MM
        MediaManager = MM
        HAS_WINSDK = True
    except Exception:
        HAS_WINSDK = False

user32 = None
WNDENUMPROC = None
if IS_WINDOWS:
    try:
        import ctypes.wintypes
        user32 = ctypes.windll.user32
        WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.wintypes.BOOL, ctypes.wintypes.HWND, ctypes.wintypes.LPARAM)
    except Exception:
        user32 = None

# ---------------------------------------------------------------- mutable state
cached_track_key = ""
cached_cover_data_url = ""
cached_duration = 210
cached_lyrics = []
cached_plain_lyrics = ""
cached_lyrics_key = ""
fallback_pos = 0.0
last_tick_ts = time.time()
spotify_vol_pct = 75
shuffle_enabled = False
repeat_mode = "off"
liked_track = False
fetching_key = ""
daemon_started_ms = int(time.time() * 1000)
smtc_snapshot = None
smtc_snapshot_ts = 0.0
smtc_last_attempt_ts = 0.0
smtc_last_completed_ts = 0.0
smtc_last_phase = "not_started"
smtc_last_error = ""
smtc_worker_started = False
smtc_lock = threading.Lock()


def log(msg):
    try:
        print(f"[SPOTIFY] {msg}", flush=True)
    except Exception:
        pass


def _num(v, default=0):
    try:
        n = float(v)
        return n if n == n and n not in (float("inf"), float("-inf")) else default
    except Exception:
        return default


# Bump whenever daemon behaviour changes: the Electron shell restarts a
# running daemon whose reported version differs, so updates never leave a
# stale pre-update daemon holding the single-instance lock forever.
DAEMON_VERSION = 5


def canonical_status(*, state="waiting", title="", artist="", playing=False,
                     active=False, cover="", position=0, duration=0, lyrics=None,
                     current_lyric="", lyric_index=-1, reason="", source="spotify-daemon",
                     connected=True, shuffle=None, repeat=None, liked=None, bpm=0):
    """One payload understood by the core API, the HUD, and the Control Center."""
    lyrics = lyrics or []
    title = str(title or "").strip()
    artist = str(artist or "").strip()
    payload = {
        "active": bool(active), "playing": bool(playing), "is_playing": bool(playing),
        "connected": bool(connected), "link_connected": bool(connected),
        "state": state, "track": title, "title": title, "artist": artist,
        "cover_url": str(cover or ""), "coverUrl": str(cover or ""),
        "position": round(_num(position), 2), "position_sec": round(_num(position), 2),
        "duration": int(_num(duration)), "duration_sec": int(_num(duration)),
        "volume": int(_num(spotify_vol_pct, 75)),
        "shuffle": bool(shuffle_enabled if shuffle is None else shuffle),
        "repeat": str(repeat_mode if repeat is None else repeat).lower(),
        "liked": bool(liked_track if liked is None else liked),
        "bpm": int(_num(bpm, 0)),
        "lyrics": lyrics, "currentLyric": str(current_lyric or ""),
        "current_lyric": str(current_lyric or ""),
        "currentLyricIndex": int(lyric_index), "current_lyric_index": int(lyric_index),
        "hasLyrics": bool(lyrics), "lyricsAvailable": bool(lyrics),
        "updatedAtMs": int(time.time() * 1000), "startedAtMs": daemon_started_ms,
        "source": source, "platform": platform.system(),
        "smtc": HAS_WINSDK, "reason": str(reason or ""),
        "smtcPhase": str(smtc_last_phase or ""),
        "smtcLastError": str(smtc_last_error or ""),
        "smtcSnapshotAgeMs": int(max(0.0, (time.time() - smtc_snapshot_ts) * 1000)) if smtc_snapshot_ts else -1,
        "smtcReadAgeMs": int(max(0.0, (time.time() - smtc_last_completed_ts) * 1000)) if smtc_last_completed_ts else -1,
        "daemonPid": os.getpid(), "daemonVersion": DAEMON_VERSION,
    }
    return payload


def safe_write_status(st):
    """Atomic write: Electron polls this file every 240 ms."""
    tmp = STATUS_FILE + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(st, f, ensure_ascii=False)
        os.replace(tmp, STATUS_FILE)
    except Exception as e:
        log(f"status write failed: {e}")


def http_get_json(url, timeout=4.0):
    try:
        if requests is not None:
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


def parse_lrc_lines(lrc_text):
    lines = []
    pattern = re.compile(r"\[(\d+):(\d+(?:\.\d+)?)\](.*)")
    for raw_line in (lrc_text or "").splitlines():
        m = pattern.match(raw_line.strip())
        if m:
            text = m.group(3).strip()
            if text:
                lines.append({"time": round(int(m.group(1)) * 60.0 + float(m.group(2)), 2), "text": text})
    lines.sort(key=lambda x: x["time"])
    return lines


def plain_to_timed_lines(plain_text, duration_sec):
    raw = [l.strip() for l in (plain_text or "").splitlines() if l.strip() and not l.strip().startswith("[")]
    if not raw:
        return []
    total = max(45.0, _num(duration_sec, 180) - 8.0)
    step = max(2.2, total / max(1, len(raw)))
    return [{"time": round(i * step, 2), "text": line} for i, line in enumerate(raw)]


def fetch_metadata_background(artist, track, key, target_dur):
    """Fetch cover + synced lyrics without blocking the 220 ms status loop."""
    global cached_cover_data_url, cached_duration, cached_lyrics, cached_plain_lyrics, cached_lyrics_key
    clean_track = re.sub(r"\s*[\(\[\-].*?(?:remaster|feat|ft\.|version|edit|mix|live|mono|stereo).*$", "", track, flags=re.I).strip() or track.split(" - ")[0].strip()
    clean_artist = (artist.split(",")[0].split("&")[0].strip() or artist.strip())
    if target_dur > 20:
        cached_duration = int(target_dur)

    art_url = ""
    for query in (f"{clean_artist} {clean_track}", f"{artist} {track}", clean_track):
        if not query.strip():
            continue
        data = http_get_json(f"https://itunes.apple.com/search?term={urllib.parse.quote(query)}&entity=song&limit=1", 3.5)
        if isinstance(data, dict) and data.get("resultCount", 0) > 0:
            item = data["results"][0]
            art_url = str(item.get("artworkUrl100") or "").replace("100x100bb.jpg", "512x512bb.jpg")
            if not target_dur or target_dur <= 0:
                cached_duration = max(30, int(_num(item.get("trackTimeMillis"), 210000) / 1000))
            break
    if art_url:
        try:
            req_img = urllib.request.Request(art_url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req_img, timeout=3.5, context=SSL_CTX) as img_resp:
                img_bytes = img_resp.read()
            with open(COVER_PATH, "wb") as f:
                f.write(img_bytes)
            cached_cover_data_url = "data:image/jpeg;base64," + base64.b64encode(img_bytes).decode("ascii")
        except Exception:
            pass

    eff_dur = target_dur if target_dur > 20 else cached_duration
    new_lyrics, new_plain = [], ""
    if clean_artist and clean_track:
        exact = http_get_json(
            f"https://lrclib.net/api/get?artist_name={urllib.parse.quote(clean_artist)}"
            f"&track_name={urllib.parse.quote(clean_track)}&duration={int(eff_dur)}", 3.5)
        if isinstance(exact, dict):
            if exact.get("syncedLyrics"):
                new_lyrics = parse_lrc_lines(exact["syncedLyrics"])
            if exact.get("plainLyrics"):
                new_plain = str(exact["plainLyrics"]).strip()
    if not new_lyrics:
        for query in (f"{clean_artist} {clean_track}", f"{artist} {track}", clean_track):
            items = http_get_json(f"https://lrclib.net/api/search?q={urllib.parse.quote(query)}", 4.0)
            if not isinstance(items, list) or not items:
                continue
            candidates = [it for it in items if it.get("syncedLyrics")]
            candidates.sort(key=lambda it: abs(_num(it.get("duration"), eff_dur) - eff_dur))
            for best in candidates:
                parsed = parse_lrc_lines(best["syncedLyrics"])
                if parsed:
                    new_lyrics = parsed
                    break
            if not new_plain:
                for it in items:
                    if it.get("plainLyrics"):
                        new_plain = str(it["plainLyrics"]).strip()
                        break
            if new_lyrics:
                break
    if not new_lyrics and new_plain:
        new_lyrics = plain_to_timed_lines(new_plain, eff_dur)
    # Never publish a fake "♫ track • artist" line as real lyrics: that made the
    # island think lyrics were triggered when only the song name was available.
    if key == cached_track_key and cached_lyrics_key != key:
        cached_lyrics = new_lyrics
        cached_plain_lyrics = new_plain
        cached_lyrics_key = key
        log(f"metadata ready for {key}: {len(new_lyrics)} lyric lines, cover={bool(cached_cover_data_url)}")


def compute_current_lyric(pos_sec):
    if not cached_lyrics:
        return "", -1
    idx = 0
    adjusted = _num(pos_sec) + 0.15
    for i, item in enumerate(cached_lyrics):
        if adjusted >= item["time"]:
            idx = i
        else:
            break
    return cached_lyrics[idx]["text"], idx


def track_changed(artist, track, duration):
    global cached_track_key, cached_cover_data_url, cached_lyrics, cached_plain_lyrics
    global cached_lyrics_key, fallback_pos, fetching_key, liked_track
    key = f"{artist}::{track}"
    if key == cached_track_key:
        return False
    cached_track_key = key
    liked_track = False
    cached_cover_data_url = ""
    cached_lyrics = []
    cached_plain_lyrics = ""
    cached_lyrics_key = ""
    fetching_key = ""
    fallback_pos = 0.0
    if fetching_key != key:
        fetching_key = key
        threading.Thread(target=fetch_metadata_background,
                         args=(artist, track, key, _num(duration)), daemon=True).start()
    return True


# ---------------------------------------------------------------- platform probes
def get_spotify_pids():
    if psutil is None:
        return set()
    pids = set()
    try:
        for proc in psutil.process_iter(["pid", "name"]):
            name = str(proc.info.get("name") or "").lower()
            if name in ("spotify.exe", "spotify"):
                pids.add(proc.info["pid"])
    except Exception:
        pass
    return pids


def get_spotify_hwnd():
    if not user32 or not WNDENUMPROC:
        return None
    pids = get_spotify_pids()
    if not pids:
        return None
    target = None

    def enum_cb(hwnd, _lparam):
        nonlocal target
        try:
            import ctypes.wintypes
            if user32.IsWindow(hwnd) and user32.IsWindowVisible(hwnd):
                pid = ctypes.wintypes.DWORD()
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                if pid.value in pids and user32.GetWindowTextLengthW(hwnd) > 0:
                    buff = ctypes.create_unicode_buffer(64)
                    user32.GetClassNameW(hwnd, buff, 64)
                    if "Chrome_WidgetWin" in buff.value:
                        target = hwnd
                        return False
        except Exception:
            pass
        return True

    try:
        user32.EnumWindows(WNDENUMPROC(enum_cb), 0)
    except Exception:
        pass
    return target


def get_spotify_win32_title():
    if not user32 or not WNDENUMPROC:
        return None, False
    pids = get_spotify_pids()
    if not pids:
        return None, False
    found, is_paused = None, False

    def enum_cb(hwnd, _lparam):
        nonlocal found, is_paused
        try:
            import ctypes.wintypes
            if user32.IsWindow(hwnd):
                pid = ctypes.wintypes.DWORD()
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                if pid.value in pids:
                    length = user32.GetWindowTextLengthW(hwnd)
                    if length > 0:
                        buff = ctypes.create_unicode_buffer(length + 1)
                        user32.GetWindowTextW(hwnd, buff, length + 1)
                        title = buff.value.strip()
                        if title in ("Spotify", "Spotify Free", "Spotify Premium"):
                            is_paused = True
                        elif (" - " in title or " – " in title) and not title.startswith("Spotify") and title not in ("GDI+ Window", "Default IME", "MSCTFIME UI", "Chrome Legacy Window"):
                            found = title.replace(" – ", " - ")
                            return False
        except Exception:
            pass
        return True

    try:
        user32.EnumWindows(WNDENUMPROC(enum_cb), 0)
    except Exception:
        pass
    return found, is_paused


async def get_spotify_session():
    if not HAS_WINSDK or MediaManager is None:
        return None
    try:
        mgr = await MediaManager.request_async()
        for s in mgr.get_sessions():
            if "spotify" in str(s.source_app_user_model_id or "").lower():
                return s
        # Do NOT fall back to the current session: that may be a browser or
        # video app, and its track would be mislabelled as Spotify.
        return None
    except Exception:
        return None


async def _read_smtc_async():
    """One SMTC snapshot dict, or None when Spotify has no media session."""
    global smtc_last_phase
    if not HAS_WINSDK or MediaManager is None:
        return None
    smtc_last_phase = "request_async"
    mgr = await MediaManager.request_async()
    smtc_last_phase = "sessions"
    target = None
    for s in mgr.get_sessions():
        if "spotify" in str(s.source_app_user_model_id or "").lower():
            target = s
            break
    if target is None:
        return None
    smtc_last_phase = "media_properties"
    props = await target.try_get_media_properties_async()
    smtc_last_phase = "timeline"
    if not props or not props.title:
        return None
    tl = target.get_timeline_properties()
    pb = target.get_playback_info()
    playing = (pb.playback_status == 4) if pb else True
    dur = _num(tl.end_time.total_seconds()) if (tl and tl.end_time) else 0.0
    pos = _num(tl.position.total_seconds()) if (tl and tl.position) else 0.0
    if playing and tl and getattr(tl, "last_updated_time", None):
        try:
            elapsed = (datetime.now(timezone.utc) - tl.last_updated_time).total_seconds()
            if 0.0 <= elapsed < 300.0:
                pos = min(dur, pos + elapsed) if dur > 0 else pos + elapsed
        except Exception:
            pass
    return {"title": str(props.title).strip(),
            "artist": str(props.artist or "Spotify").strip(),
            "playing": bool(playing), "position": pos, "duration": dur}


def _read_smtc_sync():
    """Run the SMTC query on this (worker) thread with its own event loop.

    Awaiting WinRT operations on the daemon's main asyncio loop stalls
    indefinitely on some Windows setups — the completions never fire there,
    which froze the daemon at its "starting_up" write. A fresh STA thread
    with its own loop is the reliable shape for winsdk calls.
    """
    global smtc_last_error
    try:
        ctypes.windll.ole32.CoInitializeEx(None, 0x2)  # COINIT_APARTMENTTHREADED
    except Exception:
        pass
    try:
        return asyncio.run(_read_smtc_async())
    except Exception as e:
        smtc_last_error = str(e)[:160]
        return None
    finally:
        try:
            ctypes.windll.ole32.CoUninitialize()
        except Exception:
            pass


def _fresh_smtc_snapshot(max_age=7.0):
    """Latest completed SMTC snapshot, if it is still recent enough to use."""
    with smtc_lock:
        if smtc_snapshot is None or not smtc_snapshot_ts:
            return None
        if time.time() - smtc_snapshot_ts > max_age:
            return None
        return dict(smtc_snapshot)


def _smtc_timed_out(threshold=12.0):
    """True when the SMTC worker has not completed a read for too long.

    Distinguishes "Spotify simply has no session" (worker completes reads
    that return None) from "the Windows media service is not answering"
    (the worker is stuck inside a call; see smtcPhase for which one).
    """
    if not HAS_WINSDK:
        return False
    now = time.time()
    if smtc_last_completed_ts and now - smtc_last_completed_ts <= threshold:
        return False
    attempt = smtc_last_attempt_ts or (daemon_started_ms / 1000.0)
    return now - attempt > threshold


def _smtc_worker_loop():
    global smtc_snapshot, smtc_snapshot_ts, smtc_last_attempt_ts
    global smtc_last_completed_ts, smtc_last_phase
    while True:
        with smtc_lock:
            smtc_last_attempt_ts = time.time()
        result = _read_smtc_sync()
        with smtc_lock:
            smtc_last_completed_ts = time.time()
            smtc_snapshot = result
            smtc_snapshot_ts = smtc_last_completed_ts if result else 0.0
            smtc_last_phase = "idle"
        time.sleep(0.75)


def ensure_smtc_worker():
    """Start the single background SMTC reader (Windows + winsdk only).

    The status loop must never await Windows media calls directly: one
    wedged SMTC call used to freeze the daemon, and per-poll thread reads
    could pile up and have their late results discarded. One worker thread
    continuously caches the newest snapshot instead; if it wedges, exactly
    one thread is stuck and the status file keeps updating.
    """
    global smtc_worker_started
    if not IS_WINDOWS or not HAS_WINSDK or smtc_worker_started:
        return
    smtc_worker_started = True
    threading.Thread(target=_smtc_worker_loop, daemon=True, name="jarvis-smtc").start()
    log("SMTC worker started")


def set_spotify_internal_volume(target_pct):
    global spotify_vol_pct
    spotify_vol_pct = max(0, min(100, int(_num(target_pct, 75))))
    if not IS_WINDOWS:
        return
    try:
        from pycaw.pycaw import AudioUtilities, ISimpleAudioVolume
        for session in AudioUtilities.GetAllSessions():
            if session.Process and session.Process.name().lower() == "spotify.exe":
                session._ctl.QueryInterface(ISimpleAudioVolume).SetMasterVolume(spotify_vol_pct / 100.0, None)
    except Exception:
        pass


async def execute_action(act):
    global fallback_pos, shuffle_enabled, repeat_mode, liked_track
    atype = str((act or {}).get("type") or "").lower()
    if atype == "seek":
        fallback_pos = max(0.0, _num(act.get("position", act.get("value", 0))))
    elif atype == "volume":
        set_spotify_internal_volume(act.get("value", 75))
    elif atype in ("shuffle", "repeat", "like"):
        requested = act.get("value")
        if atype == "shuffle":
            shuffle_enabled = bool(requested) if requested is not None else not shuffle_enabled
        elif atype == "repeat":
            modes = ["off", "context", "track"]
            if requested in modes:
                repeat_mode = requested
            else:
                repeat_mode = modes[(modes.index(repeat_mode) + 1) % len(modes)]
        else:
            liked_track = bool(requested) if requested is not None else not liked_track
        if pyautogui and IS_WINDOWS:
            hwnd = get_spotify_hwnd()
            if hwnd and user32:
                try:
                    prev = user32.GetForegroundWindow()
                    user32.SetForegroundWindow(hwnd)
                    time.sleep(0.025)
                    if atype == "shuffle":
                        pyautogui.hotkey("ctrl", "s")
                    elif atype == "repeat":
                        pyautogui.hotkey("ctrl", "r")
                    elif atype == "like":
                        pyautogui.hotkey("alt", "shift", "b")
                    if prev and prev != hwnd:
                        user32.SetForegroundWindow(prev)
                except Exception:
                    pass
    elif atype in ("toggle", "play", "pause", "resume", "next", "prev", "previous", "skip", "back"):
        s = await get_spotify_session()
        if not s:
            return
        try:
            if atype in ("toggle", "play", "pause", "resume"):
                await s.try_toggle_play_pause_async() if atype == "toggle" else (
                    await s.try_play_async() if atype in ("play", "resume") else await s.try_pause_async())
            elif atype in ("next", "skip"):
                await s.try_skip_next_async()
            else:
                await s.try_skip_previous_async()
        except Exception:
            pass


def mock_status():
    if not MOCK_FILE or not os.path.isfile(MOCK_FILE):
        return None
    try:
        with open(MOCK_FILE, "r", encoding="utf-8") as f:
            raw = json.load(f)
    except Exception:
        return None
    title = str(raw.get("title") or raw.get("track") or "")
    artist = str(raw.get("artist") or "")
    playing = bool(raw.get("is_playing", raw.get("playing", False)))
    track_changed(artist, title, raw.get("duration", 0))
    lyrics = raw.get("lyrics") or []
    parsed = []
    for i, line in enumerate(lyrics):
        if isinstance(line, dict):
            parsed.append({"time": _num(line.get("time", line.get("t", i * 5))), "text": str(line.get("text") or "")})
        else:
            parsed.append({"time": i * 5.0, "text": str(line)})
    parsed = [x for x in parsed if x["text"]]
    pos = _num(raw.get("position"))
    cur, idx = "", -1
    if parsed:
        idx = 0
        for i, line in enumerate(parsed):
            if pos >= line["time"]:
                idx = i
        cur = parsed[idx]["text"]
    return canonical_status(
        state="playing" if playing and title else "paused" if title else "waiting",
        title=title, artist=artist, playing=playing, active=bool(title),
        cover=raw.get("cover_url") or "", position=pos,
        duration=raw.get("duration", 0), lyrics=parsed,
        current_lyric=cur, lyric_index=idx,
        reason="" if title else "waiting_for_spotify", source="mock",
        shuffle=bool(raw.get("shuffle", shuffle_enabled)),
        repeat=str(raw.get("repeat", repeat_mode)).lower(),
        liked=bool(raw.get("liked", liked_track)),
        bpm=int(_num(raw.get("bpm", raw.get("tempo")), 0)))


async def poll_media():
    global fallback_pos, last_tick_ts
    now = time.time()
    dt = max(0.0, now - last_tick_ts)
    last_tick_ts = now

    mocked = mock_status()
    if mocked is not None:
        return mocked

    if not IS_WINDOWS:
        return canonical_status(
            reason="desktop_spotify_smtc_requires_windows",
            connected=True, state="waiting")

    win_title, is_paused = get_spotify_win32_title()
    ensure_smtc_worker()
    snap = _fresh_smtc_snapshot()

    if snap:
        artist, track = snap["artist"], snap["title"]
        playing = snap["playing"]
        dur = snap["duration"] or cached_duration
        track_changed(artist, track, dur)
        smtc_pos = snap["position"]
        if smtc_pos > 0 and abs(smtc_pos - fallback_pos) > 0.6:
            fallback_pos = smtc_pos
        elif playing:
            fallback_pos = min(dur, fallback_pos + dt)
        cur, idx = compute_current_lyric(fallback_pos)
        return canonical_status(
            state="playing" if playing else "paused", title=track, artist=artist,
            playing=playing, active=True, cover=cached_cover_data_url,
            position=fallback_pos, duration=dur, lyrics=cached_lyrics,
            current_lyric=cur, lyric_index=idx, reason="")

    if win_title and " - " in win_title:
        artist, track = [p.strip() for p in win_title.split(" - ", 1)]
        track_changed(artist, track, cached_duration)
        fallback_pos = min(float(cached_duration), fallback_pos + dt)
        cur, idx = compute_current_lyric(fallback_pos)
        return canonical_status(
            state="playing", title=track, artist=artist, playing=True, active=True,
            cover=cached_cover_data_url, position=fallback_pos, duration=cached_duration,
            lyrics=cached_lyrics, current_lyric=cur, lyric_index=idx,
            reason="winsdk_unavailable_window_title_fallback")

    if is_paused and cached_track_key and "::" in cached_track_key:
        artist, track = cached_track_key.split("::", 1)
        cur, idx = compute_current_lyric(fallback_pos)
        return canonical_status(
            state="paused", title=track, artist=artist, playing=False, active=True,
            cover=cached_cover_data_url, position=fallback_pos, duration=cached_duration,
            lyrics=cached_lyrics, current_lyric=cur, lyric_index=idx, reason="paused")

    # Be honest about *why* nothing was seen: without winsdk there is no SMTC,
    # and modern Spotify builds do not put "Artist - Song" in the window
    # title, so the title fallback usually sees nothing either. A wedged
    # Windows media service is reported separately (smtcPhase names the call
    # it is stuck in).
    if not HAS_WINSDK:
        reason = "winsdk_missing"
    elif _smtc_timed_out():
        reason = "smtc_timeout"
    else:
        reason = "waiting_for_spotify"
    return canonical_status(reason=reason, connected=True, state="waiting")


async def main():
    # Immediately replace any stale status from a previous session.
    safe_write_status(canonical_status(reason="starting_up", connected=True, state="waiting"))
    log(f"online; storage={STORAGE_DIR}; windows={IS_WINDOWS}; winsdk={HAS_WINSDK}")
    ensure_smtc_worker()
    while True:
        try:
            if os.path.exists(ACTION_FILE):
                try:
                    with open(ACTION_FILE, "r", encoding="utf-8") as f:
                        act = json.load(f)
                    os.remove(ACTION_FILE)
                    await asyncio.wait_for(execute_action(act), timeout=6.0)
                except Exception as e:
                    log(f"action failed: {e}")
            try:
                status = await asyncio.wait_for(poll_media(), timeout=6.0)
            except asyncio.TimeoutError:
                # A hung SMTC call must not freeze the daemon on its
                # "starting_up" write forever (seen on Windows).
                log("poll timed out; writing waiting status")
                status = canonical_status(reason="smtc_timeout", connected=True, state="waiting")
            safe_write_status(status)
        except Exception as e:
            log(f"poll failed: {e}")
            safe_write_status(canonical_status(reason=f"daemon_error:{str(e)[:120]}", connected=True, state="waiting"))
        await asyncio.sleep(0.22)


def acquire_daemon_lock(port=17776):
    """Hold a loopback socket while the daemon runs; duplicate launches exit.

    The HUD, the batch launcher and the VBScript can all request the daemon at
    once. A process-owned socket is released by the OS even after a crash, unlike
    a stale PID file. This port is separate from core / planner / studio ports.
    """
    lock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            lock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        lock.bind(("127.0.0.1", int(port)))
    except OSError:
        lock.close()
        return None
    return lock


if __name__ == "__main__":
    instance_lock = acquire_daemon_lock()
    if instance_lock is None:
        log("Another Spotify link daemon is already running; exiting.")
        sys.exit(0)
    try:
        asyncio.run(main())
    finally:
        instance_lock.close()
