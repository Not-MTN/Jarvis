"""
J.A.R.V.I.S. OS - PC tools
==========================
Everything Jarvis can do *on the machine*: inspect it, search it, read and write
files, drive windows and processes, use the clipboard and speak through toasts.

Every function here is a thin, defensive wrapper: no globals, no side effects at
import time, and paths are validated before they are touched. Destructive powers
are marked `confirm`/`dangerous` in the registry so the agent loop can pause.
"""

import os
import re
import sys
import time
import glob
import json
import shutil
import platform
import subprocess

from core.tool_registry import tool

try:
    import psutil
except Exception:
    psutil = None

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
STORAGE_DIR = os.path.join(ROOT_DIR, "storage")
MAX_READ_BYTES = 400_000
SKIP_DIRS = {"node_modules", ".git", "__pycache__", "venv", ".venv", "AppData",
             "Windows", "$Recycle.Bin", "System Volume Information", ".cache"}
SECRET_HINTS = ("id_rsa", "id_ed25519", "credentials", "secrets", ".env", "api_token",
                "ai_config.json", "login data", "cookies")


def _is_windows() -> bool:
    return sys.platform.startswith("win")


def _looks_secret(path: str) -> bool:
    low = str(path).lower()
    return any(hint in low for hint in SECRET_HINTS)


def _truncate(text: str, limit: int = 6000) -> str:
    text = str(text or "")
    return text if len(text) <= limit else text[:limit] + "\n...[truncated]"


@tool(name="system_info", category="pc", permission="safe",
      description="Report OS, CPU, memory, disks, uptime and battery state of this PC.",
      parameters={"type": "object", "properties": {}, "required": []})
def system_info():
    info = {
        "os": platform.platform(),
        "machine": platform.machine(),
        "python": platform.python_version(),
        "hostname": platform.node(),
        "cwd": os.getcwd(),
        "jarvisRoot": ROOT_DIR,
    }
    if psutil is not None:
        try:
            mem = psutil.virtual_memory()
            info["cpuPercent"] = psutil.cpu_percent(interval=0.2)
            info["cpuCount"] = psutil.cpu_count(logical=True)
            info["memory"] = {"totalGb": round(mem.total / 1e9, 1),
                              "usedPercent": mem.percent}
            info["uptimeHours"] = round((time.time() - psutil.boot_time()) / 3600, 1)
            info["disks"] = [{"mount": p.mountpoint,
                              "freeGb": round(psutil.disk_usage(p.mountpoint).free / 1e9, 1),
                              "percent": psutil.disk_usage(p.mountpoint).percent}
                             for p in psutil.disk_partitions(all=False)][:6]
            battery = getattr(psutil, "sensors_battery", lambda: None)()
            if battery:
                info["battery"] = {"percent": battery.percent, "plugged": battery.power_plugged}
        except Exception as e:
            info["psutilError"] = str(e)
    return info


@tool(name="list_processes", category="pc", permission="safe",
      description="List running processes with pid, name, CPU and memory usage.",
      parameters={"type": "object", "properties": {
          "limit": {"type": "integer", "description": "max rows (default 40)"},
          "filter": {"type": "string", "description": "substring match on process name"}},
          "required": []})
def list_processes(limit=40, filter=""):
    if psutil is None:
        return {"ok": False, "error": "psutil is not installed"}
    rows = []
    needle = str(filter or "").lower()
    for proc in psutil.process_iter(["pid", "name", "cpu_percent", "memory_percent"]):
        try:
            name = proc.info.get("name") or ""
            if needle and needle not in name.lower():
                continue
            rows.append({"pid": proc.info.get("pid"), "name": name,
                         "cpu": round(float(proc.info.get("cpu_percent") or 0), 1),
                         "mem": round(float(proc.info.get("memory_percent") or 0), 1)})
        except Exception:
            continue
    rows.sort(key=lambda r: (-r["cpu"], -r["mem"]))
    return rows[:max(1, min(300, int(limit or 40)))]


@tool(name="search_files", category="pc", permission="safe",
      description="Search files by name fragment across the chosen folder (default: user home).",
      parameters={"type": "object", "properties": {
          "query": {"type": "string", "description": "part of the file name"},
          "root": {"type": "string", "description": "folder to search (optional)"},
          "limit": {"type": "integer", "description": "max results (default 40)"},
          "extensions": {"type": "string", "description": "comma list, e.g. py,md,pdf"}},
          "required": ["query"]})
def search_files(query, root="", limit=40, extensions=""):
    needle = str(query or "").strip().lower()
    if not needle:
        return {"ok": False, "error": "empty query"}
    base = os.path.abspath(os.path.expanduser(root or os.path.expanduser("~")))
    if not os.path.isdir(base):
        return {"ok": False, "error": "folder not found: %s" % base}
    exts = {("." + e.strip().lstrip(".")).lower() for e in str(extensions or "").split(",") if e.strip()}
    hits = []
    budget = 60000
    for dirpath, dirnames, filenames in os.walk(base, topdown=True):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")]
        budget -= len(filenames) + len(dirnames)
        if budget <= 0:
            break
        for name in filenames:
            if needle not in name.lower():
                continue
            if exts and os.path.splitext(name)[1].lower() not in exts:
                continue
            full = os.path.join(dirpath, name)
            try:
                stat = os.stat(full)
                hits.append({"path": full, "sizeKb": round(stat.st_size / 1024, 1),
                             "modified": time.strftime("%Y-%m-%d %H:%M", time.localtime(stat.st_mtime))})
            except Exception:
                continue
            if len(hits) >= max(1, min(200, int(limit or 40))):
                break
        if len(hits) >= max(1, min(200, int(limit or 40))):
            break
    return {"root": base, "count": len(hits), "results": hits}


@tool(name="list_dir", category="pc", permission="safe",
      description="List the contents of a folder with sizes and types.",
      parameters={"type": "object", "properties": {
          "path": {"type": "string", "description": "folder path"},
          "limit": {"type": "integer", "description": "max entries (default 60)"}},
          "required": ["path"]})
def list_dir(path=".", limit=60):
    target = os.path.abspath(os.path.expanduser(str(path or ".")))
    if not os.path.isdir(target):
        return {"ok": False, "error": "not a folder: %s" % target}
    entries = []
    for name in sorted(os.listdir(target))[:max(1, min(500, int(limit or 60)))]:
        full = os.path.join(target, name)
        try:
            is_dir = os.path.isdir(full)
            size = 0 if is_dir else os.path.getsize(full)
        except Exception:
            is_dir, size = False, 0
        entries.append({"name": name, "type": "dir" if is_dir else "file",
                        "sizeKb": round(size / 1024, 1)})
    return {"path": target, "count": len(entries), "entries": entries}


@tool(name="read_text_file", category="pc", permission="safe",
      description="Read a text/code file and return its contents (secrets are hidden unless allowed).",
      parameters={"type": "object", "properties": {
          "path": {"type": "string"},
          "maxLines": {"type": "integer", "description": "default 200"},
          "allowSecrets": {"type": "boolean", "description": "read key/credential files too"}},
          "required": ["path"]})
def read_text_file(path, maxLines=200, allowSecrets=False):
    target = os.path.abspath(os.path.expanduser(str(path or "")))
    # Check the secret guard *before* touching the disk: a refused path must never
    # reveal whether the file exists (and a fresh install has no storage files yet).
    if _looks_secret(target) and not allowSecrets:
        return {"ok": False, "error": "refused: looks like a secret file (pass allowSecrets=true)",
                "path": target}
    if not os.path.isfile(target):
        return {"ok": False, "error": "file not found: %s" % target}
    try:
        if os.path.getsize(target) > MAX_READ_BYTES:
            return {"ok": False, "error": "file too large (>%d bytes)" % MAX_READ_BYTES}
        with open(target, "r", encoding="utf-8", errors="replace") as handle:
            lines = handle.readlines()
    except Exception as e:
        return {"ok": False, "error": str(e)}
    limit = max(1, min(4000, int(maxLines or 200)))
    return {"path": target, "totalLines": len(lines), "shown": min(limit, len(lines)),
            "text": _truncate("".join(lines[:limit]))}


@tool(name="write_text_file", category="pc", permission="confirm",
      confirm_hint="write or overwrite a file on disk",
      description="Create or overwrite a text file. Requires approval.",
      parameters={"type": "object", "properties": {
          "path": {"type": "string"},
          "content": {"type": "string"},
          "append": {"type": "boolean", "description": "append instead of overwrite"}},
          "required": ["path", "content"]})
def write_text_file(path, content, append=False):
    target = os.path.abspath(os.path.expanduser(str(path or "")))
    os.makedirs(os.path.dirname(target) or ".", exist_ok=True)
    mode = "a" if append else "w"
    with open(target, mode, encoding="utf-8") as handle:
        handle.write(str(content or ""))
    return {"ok": True, "path": target, "bytes": os.path.getsize(target)}


@tool(name="launch_app", category="pc", permission="confirm",
      confirm_hint="start an application or open a file/URL",
      description="Launch an application, open a document or a URL with the default handler.",
      parameters={"type": "object", "properties": {
          "target": {"type": "string", "description": "exe name, full path, or URL"},
          "args": {"type": "string", "description": "optional arguments"}},
          "required": ["target"]})
def launch_app(target, args=""):
    target = str(target or "").strip()
    if not target:
        return {"ok": False, "error": "empty target"}
    if _is_windows():
        cmd = 'start "" "%s" %s' % (target, args or "")
        subprocess.Popen(cmd, shell=True)
    elif sys.platform == "darwin":
        subprocess.Popen(["open", target] + ([args] if args else []))
    else:
        subprocess.Popen(["xdg-open", target] + ([args] if args else []))
    return {"ok": True, "launched": target}


@tool(name="kill_process", category="pc", permission="dangerous",
      confirm_hint="terminate a process (unsaved work may be lost)",
      description="Terminate a process by pid or exact name.",
      parameters={"type": "object", "properties": {
          "pid": {"type": "integer"},
          "name": {"type": "string"}}, "required": []})
def kill_process(pid=None, name=""):
    if psutil is None:
        return {"ok": False, "error": "psutil is not installed"}
    killed = []
    for proc in psutil.process_iter(["pid", "name"]):
        try:
            if pid and proc.info.get("pid") != int(pid):
                continue
            if name and (proc.info.get("name") or "").lower() != str(name).lower():
                continue
            if not pid and not name:
                continue
            proc.terminate()
            killed.append({"pid": proc.info.get("pid"), "name": proc.info.get("name")})
        except Exception:
            continue
    return {"ok": bool(killed), "killed": killed}


@tool(name="list_windows", category="pc", permission="safe",
      description="List visible top-level windows (title + owning process).",
      parameters={"type": "object", "properties": {
          "limit": {"type": "integer", "description": "default 40"}}, "required": []})
def list_windows(limit=40):
    if not _is_windows():
        return {"ok": False, "error": "windows_only", "platform": sys.platform}
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    items = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def _enum(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return True
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        name = ""
        try:
            import psutil as _ps
            name = _ps.Process(pid.value).name()
        except Exception:
            pass
        items.append({"hwnd": int(hwnd), "title": buf.value, "pid": pid.value, "process": name})
        return True

    user32.EnumWindows(_enum, 0)
    return items[:max(1, min(200, int(limit or 40)))]


@tool(name="focus_window", category="pc", permission="confirm",
      confirm_hint="bring a window to the foreground",
      description="Focus a window whose title contains the given text.",
      parameters={"type": "object", "properties": {
          "title": {"type": "string"}}, "required": ["title"]})
def focus_window(title):
    if not _is_windows():
        return {"ok": False, "error": "windows_only"}
    import ctypes
    from ctypes import wintypes
    needle = str(title or "").lower()
    found = []
    user32 = ctypes.windll.user32

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def _enum(hwnd, _lparam):
        length = user32.GetWindowTextLengthW(hwnd)
        if length > 0:
            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buf, length + 1)
            if needle and needle in buf.value.lower():
                found.append(hwnd)
        return True

    user32.EnumWindows(_enum, 0)
    if not found:
        return {"ok": False, "error": "no window matching %r" % title}
    user32.ShowWindow(found[0], 9)      # SW_RESTORE
    user32.SetForegroundWindow(found[0])
    return {"ok": True, "focused": int(found[0])}


@tool(name="clipboard_read", category="pc", permission="safe",
      description="Read the current clipboard text.",
      parameters={"type": "object", "properties": {}, "required": []})
def clipboard_read():
    try:
        import pyperclip
        return {"text": pyperclip.paste() or ""}
    except Exception as e:
        return {"ok": False, "error": "clipboard unavailable: %s" % e}


@tool(name="clipboard_write", category="pc", permission="confirm",
      confirm_hint="replace the clipboard contents",
      description="Copy text into the clipboard.",
      parameters={"type": "object", "properties": {
          "text": {"type": "string"}}, "required": ["text"]})
def clipboard_write(text):
    try:
        import pyperclip
        pyperclip.copy(str(text or ""))
        return {"ok": True, "length": len(str(text or ""))}
    except Exception as e:
        return {"ok": False, "error": "clipboard unavailable: %s" % e}


@tool(name="notify", category="pc", permission="safe",
      description="Show a desktop notification / toast for the user.",
      parameters={"type": "object", "properties": {
          "title": {"type": "string"}, "message": {"type": "string"}},
          "required": ["title", "message"]})
def notify(title, message):
    title = str(title or "Jarvis")[:60]
    message = str(message or "")[:400]
    try:
        from core.persons import _load_runtime_cfg, _in_quiet_hours
        cfg = _load_runtime_cfg()
        if cfg.get("notifications_dnd") or _in_quiet_hours(cfg):
            return {"ok": True, "suppressed": True, "reason": "dnd_or_quiet_hours", "title": title}
    except Exception:
        pass
    if not _is_windows():
        return {"ok": False, "error": "notifications are Windows-only here", "title": title}
    script = (
        "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null;"
        "$template = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02);"
        "$texts = $template.GetElementsByTagName('text');"
        "$texts.Item(0).AppendChild($template.CreateTextNode('%s')) | Out-Null;"
        "$texts.Item(1).AppendChild($template.CreateTextNode('%s')) | Out-Null;"
        "$toast = [Windows.UI.Notifications.ToastNotification]::new($template);"
        "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('Jarvis').Show($toast);"
    ) % (title.replace("'", "''"), message.replace("'", "''"))
    subprocess.Popen(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return {"ok": True, "title": title}


@tool(name="screenshot_text", category="pc", permission="safe",
      description="Capture the screen and extract any error text visible on it (needs mss+pillow).",
      parameters={"type": "object", "properties": {}, "required": []})
def screenshot_text():
    try:
        from tools.screen_tools import extract_error_from_screen
    except Exception as e:
        return {"ok": False, "error": "screen tools unavailable: %s" % e,
                "hint": "pip install mss pillow"}
    try:
        return {"ok": True, "findings": _truncate(extract_error_from_screen())}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@tool(name="shell", category="pc", permission="dangerous",
      confirm_hint="run a shell command on this PC",
      description="Execute a shell command and return stdout/stderr (destructive commands blocked).",
      parameters={"type": "object", "properties": {
          "command": {"type": "string"},
          "timeout": {"type": "integer", "description": "seconds, default 30"}},
          "required": ["command"]})
def shell(command, timeout=30):
    cmd = str(command or "").strip()
    if not cmd:
        return {"ok": False, "error": "empty command"}
    blocked = ("format ", "del /f", "del /s", "rmdir /s", "rd /s", "shutdown", "diskpart",
               "reg delete", "bcdedit", "cipher /w", "mkfs", "dd if=", "rm -rf /",
               "rm -fr /", "chmod -r 777 /", "remove-item -recurse /", "> /dev/sd",
               ":(){", "fork bomb")
    low = cmd.lower()
    if any(token in low for token in blocked) or re.search(r"\brm\s+-[rf]{1,2}\s+/(\s|\*|$)", low):
        return {"ok": False, "error": "blocked: destructive command"}
    started = time.time()
    proc = subprocess.run(cmd, shell=True, capture_output=True, text=True,
                          timeout=max(1, min(120, int(timeout or 30))))
    return {"returncode": proc.returncode,
            "stdout": _truncate((proc.stdout or "").strip()),
            "stderr": _truncate((proc.stderr or "").strip()),
            "ms": int((time.time() - started) * 1000)}


@tool(name="disk_usage", category="pc", permission="safe",
      description="Show free/total space for a drive or folder.",
      parameters={"type": "object", "properties": {
          "path": {"type": "string", "description": "default C:\\ on Windows"}},
          "required": []})
def disk_usage(path=""):
    target = path or ("C:\\" if _is_windows() else "/")
    usage = shutil.disk_usage(target)
    return {"path": target, "totalGb": round(usage.total / 1e9, 1),
            "freeGb": round(usage.free / 1e9, 1),
            "usedPercent": round(100 * usage.used / max(1, usage.total), 1)}


@tool(name="note_add", category="pc", permission="safe",
      description="Save a quick note to the user's Jarvis scratchpad.",
      parameters={"type": "object", "properties": {
          "title": {"type": "string"},
          "content": {"type": "string"},
          "pinned": {"type": "boolean"}},
          "required": ["content"]})
def note_add(content, title="", pinned=False):
    from core import notes_reminders
    return notes_reminders.add_note(title=title, content=content, pinned=bool(pinned))


@tool(name="note_list", category="pc", permission="safe",
      description="List or search saved notes in the Jarvis scratchpad.",
      parameters={"type": "object", "properties": {
          "query": {"type": "string"}},
          "required": []})
def note_list(query=""):
    from core import notes_reminders
    return {"notes": notes_reminders.list_notes(query=query)[:25]}


@tool(name="reminder_add", category="pc", permission="safe",
      description="Set a timed reminder (in minutes or HH:MM) in Jarvis.",
      parameters={"type": "object", "properties": {
          "text": {"type": "string"},
          "in_minutes": {"type": "number"},
          "time_hhmm": {"type": "string"}},
          "required": ["text"]})
def reminder_add(text, in_minutes=15, time_hhmm=""):
    from core import notes_reminders
    return notes_reminders.add_reminder(text=text, in_minutes=in_minutes, time_hhmm=time_hhmm or None)


@tool(name="reminder_list", category="pc", permission="safe",
      description="List upcoming active reminders.",
      parameters={"type": "object", "properties": {}, "required": []})
def reminder_list():
    from core import notes_reminders
    return {"reminders": notes_reminders.list_reminders()[:25]}

