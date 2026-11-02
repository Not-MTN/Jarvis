"""
J.A.R.V.I.S. OS - recurring focus schedule
==========================================
Weekly study/work blocks plus optional automatic Pomodoro cycling.

`storage\\focus_schedule.json` layout:

    {
      "blocks": [
        {"id": "b1", "label": "Exam Lock", "goal": "Linear algebra",
         "days": [0,1,2,3,4], "start": "09:00", "end": "11:00",
         "minutes": 50, "level": "deep", "enabled": true}
      ],
      "autoPomodoro": {"enabled": false, "workMin": 25, "breakMin": 5, "cycles": 4},
      "lastFired": {"b1": "2026-11-02"}
    }

Day indexes follow Python's `time.localtime().tm_wday` (Monday = 0).
Everything is timezone-local, no network, no dependencies.
"""

import os
import time
import json
import uuid

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
STORAGE_DIR = os.path.join(ROOT_DIR, "storage")
SCHEDULE_FILE = os.path.join(STORAGE_DIR, "focus_schedule.json")

DEFAULTS = {
    "blocks": [],
    "autoPomodoro": {"enabled": False, "workMin": 25, "breakMin": 5, "cycles": 4},
    "lastFired": {},
}

VALID_LEVELS = ("light", "standard", "deep")


def _read_json(path, fallback):
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else fallback
    except Exception:
        return fallback


def _write_json(path, data):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        os.replace(tmp, path)
        return True
    except Exception:
        return False


def _minutes_of(hhmm: str) -> int:
    try:
        hour, _, minute = str(hhmm).partition(":")
        return int(hour) * 60 + int(minute or 0)
    except Exception:
        return -1


def _normalize_block(item) -> dict:
    """Validate one block and give it a stable id (None when invalid)."""
    if not isinstance(item, dict):
        return None
    start, end = str(item.get("start") or "09:00"), str(item.get("end") or "10:00")
    if _minutes_of(start) < 0 or _minutes_of(end) <= _minutes_of(start):
        return None
    days = [int(d) for d in (item.get("days") or []) if str(d).isdigit() and 0 <= int(d) <= 6]
    try:
        minutes = max(5, min(240, int(item.get("minutes") or 50)))
    except Exception:
        minutes = 50
    return {
        "id": str(item.get("id") or uuid.uuid4().hex[:8]),
        "label": str(item.get("label") or "Deep Study")[:48],
        "goal": str(item.get("goal") or "")[:140],
        "days": sorted(set(days)) or list(range(7)),
        "start": start,
        "end": end,
        "minutes": minutes,
        "level": item.get("level") if item.get("level") in VALID_LEVELS else "standard",
        "enabled": bool(item.get("enabled", True)),
    }


def load() -> dict:
    data = _read_json(SCHEDULE_FILE, {})
    out = {"blocks": [], "autoPomodoro": dict(DEFAULTS["autoPomodoro"]),
           "lastFired": dict(data.get("lastFired") or {})}
    blocks = data.get("blocks")
    if isinstance(blocks, list):
        for item in blocks:
            block = _normalize_block(item)
            if block:
                out["blocks"].append(block)
    pomo = data.get("autoPomodoro")
    if isinstance(pomo, dict):
        out["autoPomodoro"] = {
            "enabled": bool(pomo.get("enabled", False)),
            "workMin": max(5, min(180, int(pomo.get("workMin") or 25))),
            "breakMin": max(1, min(60, int(pomo.get("breakMin") or 5))),
            "cycles": max(1, min(12, int(pomo.get("cycles") or 4))),
        }
    return out


def save(data: dict) -> dict:
    clean = {
        "blocks": data.get("blocks") or [],
        "autoPomodoro": data.get("autoPomodoro") or dict(DEFAULTS["autoPomodoro"]),
        "lastFired": data.get("lastFired") or {},
    }
    _write_json(SCHEDULE_FILE, clean)
    return load()


def due_block(now=None) -> dict:
    """Return the block that should start right now, or an empty dict."""
    now = now or time.localtime()
    data = load()
    minutes_now = now.tm_hour * 60 + now.tm_min
    stamp = time.strftime("%Y-%m-%d", now)
    for block in data["blocks"]:
        if not block["enabled"] or now.tm_wday not in block["days"]:
            continue
        if data["lastFired"].get(block["id"]) == stamp:
            continue
        if _minutes_of(block["start"]) <= minutes_now < _minutes_of(block["end"]):
            return block
    return {}


def mark_fired(block_id: str, now=None) -> dict:
    now = now or time.localtime()
    data = load()
    data.setdefault("lastFired", {})[block_id] = time.strftime("%Y-%m-%d", now)
    # keep the map small
    if len(data["lastFired"]) > 60:
        for key in list(sorted(data["lastFired"]))[:30]:
            data["lastFired"].pop(key, None)
    return save(data)


def add_block(block: dict) -> dict:
    """Append a validated block (invalid input is ignored) and return the schedule."""
    clean = _normalize_block(block)
    data = load()
    if clean:
        data["blocks"].append(clean)
    return save(data)


def remove_block(block_id: str) -> dict:
    data = load()
    data["blocks"] = [b for b in data["blocks"] if b["id"] != block_id]
    data.get("lastFired", {}).pop(block_id, None)
    return save(data)


def set_auto_pomodoro(enabled=None, work_min=None, break_min=None, cycles=None) -> dict:
    data = load()
    pomo = data["autoPomodoro"]
    if enabled is not None:
        pomo["enabled"] = bool(enabled)
    if work_min:
        pomo["workMin"] = max(5, min(180, int(work_min)))
    if break_min:
        pomo["breakMin"] = max(1, min(60, int(break_min)))
    if cycles:
        pomo["cycles"] = max(1, min(12, int(cycles)))
    return save(data)


def upcoming(limit: int = 5) -> list:
    """Next block occurrences in the coming seven days."""
    data = load()
    now = time.localtime()
    out = []
    for offset in range(0, 7):
        day = time.localtime(time.mktime(now) + offset * 86400)
        for block in data["blocks"]:
            if not block["enabled"] or day.tm_wday not in block["days"]:
                continue
            stamp = time.strftime("%Y-%m-%d", day)
            label = time.strftime("%a %d %b", day)
            out.append({"id": block["id"], "label": block["label"], "when": "%s %s" % (label, block["start"]),
                        "date": stamp, "minutes": block["minutes"]})
    out.sort(key=lambda item: (item["date"], item["when"]))
    return out[:limit]
