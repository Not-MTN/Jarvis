"""
J.A.R.V.I.S. OS - Quick Notes & Smart Reminders (v19.7)
=======================================================
Local-first persistent scratchpad notes (pin, search, tags, color accents)
and timed/scheduled reminders with natural-language voice parsing.
"""

import json
import os
import re
import threading
import time
import uuid

from core.paths import get_storage_dir

_DEFAULT_NOTES_FILE = os.path.join(get_storage_dir(), "notes.json")
_DEFAULT_REMINDERS_FILE = os.path.join(get_storage_dir(), "reminders.json")
NOTES_FILE = _DEFAULT_NOTES_FILE
REMINDERS_FILE = _DEFAULT_REMINDERS_FILE
_LAST_STORAGE = get_storage_dir()

_LOCK = threading.Lock()


def _resolve_paths():
    global NOTES_FILE, REMINDERS_FILE, _LAST_STORAGE, _DEFAULT_NOTES_FILE, _DEFAULT_REMINDERS_FILE
    cur_storage = get_storage_dir()
    if cur_storage != _LAST_STORAGE:
        if NOTES_FILE == _DEFAULT_NOTES_FILE:
            NOTES_FILE = os.path.join(cur_storage, "notes.json")
        if REMINDERS_FILE == _DEFAULT_REMINDERS_FILE:
            REMINDERS_FILE = os.path.join(cur_storage, "reminders.json")
        _DEFAULT_NOTES_FILE = os.path.join(cur_storage, "notes.json")
        _DEFAULT_REMINDERS_FILE = os.path.join(cur_storage, "reminders.json")
        _LAST_STORAGE = cur_storage
    return NOTES_FILE, REMINDERS_FILE


def _read_json(path: str, default):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return default


def _write_json(path: str, payload) -> bool:
    try:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2, ensure_ascii=False)
        os.replace(tmp, path)
        return True
    except Exception:
        return False


def reset_cache():
    _resolve_paths()


# ------------------------------------------------------------------ Quick Notes

def list_notes(query: str = "", tag: str = "") -> list:
    notes_path, _ = _resolve_paths()
    with _LOCK:
        raw = _read_json(notes_path, {"notes": []})
    items = list((raw or {}).get("notes") or [])
    q = str(query or "").strip().lower()
    t = str(tag or "").strip().lower()
    if q:
        items = [
            n for n in items
            if q in str(n.get("title") or "").lower()
            or q in str(n.get("content") or "").lower()
            or any(q in str(tg).lower() for tg in (n.get("tags") or []))
        ]
    if t:
        items = [n for n in items if any(t == str(tg).lower() for tg in (n.get("tags") or []))]
    items.sort(key=lambda x: (0 if x.get("pinned") else 1, -int(x.get("updatedAt") or 0)))
    return items


def add_note(title: str = "", content: str = "", tags=None, pinned: bool = False,
             color: str = "#00F0FF") -> dict:
    notes_path, _ = _resolve_paths()
    content_s = str(content or "").strip()
    title_s = str(title or "").strip()
    if not title_s and content_s:
        title_s = content_s.split("\n")[0][:48]
    if not title_s and not content_s:
        return {"ok": False, "error": "title or content required"}
    if isinstance(tags, str):
        tag_list = [x.strip() for x in tags.split(",") if x.strip()]
    elif isinstance(tags, list):
        tag_list = [str(x).strip() for x in tags if str(x).strip()]
    else:
        tag_list = []

    now_ms = int(time.time() * 1000)
    entry = {
        "id": "note_" + uuid.uuid4().hex[:10],
        "title": title_s[:120],
        "content": content_s[:8000],
        "tags": tag_list[:12],
        "pinned": bool(pinned),
        "color": str(color or "#00F0FF")[:16],
        "createdAt": now_ms,
        "updatedAt": now_ms,
    }
    with _LOCK:
        raw = _read_json(notes_path, {"notes": []})
        notes = list((raw or {}).get("notes") or [])
        notes.insert(0, entry)
        _write_json(notes_path, {"notes": notes[:500]})
    return {"ok": True, "note": entry}


def update_note(note_id: str, **patch) -> dict:
    notes_path, _ = _resolve_paths()
    nid = str(note_id or "").strip()
    if not nid:
        return {"ok": False, "error": "id required"}
    with _LOCK:
        raw = _read_json(notes_path, {"notes": []})
        notes = list((raw or {}).get("notes") or [])
        for n in notes:
            if n.get("id") == nid:
                for key in ("title", "content", "color"):
                    if key in patch and patch[key] is not None:
                        n[key] = str(patch[key])[:8000 if key == "content" else 120]
                if "pinned" in patch and patch["pinned"] is not None:
                    n["pinned"] = bool(patch["pinned"])
                if "tags" in patch and patch["tags"] is not None:
                    t = patch["tags"]
                    n["tags"] = [x.strip() for x in t.split(",") if x.strip()] if isinstance(t, str) else [str(x) for x in t]
                n["updatedAt"] = int(time.time() * 1000)
                _write_json(notes_path, {"notes": notes})
                return {"ok": True, "note": n}
    return {"ok": False, "error": "note not found"}


def delete_note(note_id: str) -> dict:
    notes_path, _ = _resolve_paths()
    nid = str(note_id or "").strip()
    with _LOCK:
        raw = _read_json(notes_path, {"notes": []})
        notes = list((raw or {}).get("notes") or [])
        kept = [n for n in notes if n.get("id") != nid]
        removed = len(kept) != len(notes)
        if removed:
            _write_json(notes_path, {"notes": kept})
    return {"ok": True, "removed": removed}


# --------------------------------------------------------------- Smart Reminders

def list_reminders(include_done: bool = False) -> list:
    _, rem_path = _resolve_paths()
    with _LOCK:
        raw = _read_json(rem_path, {"reminders": []})
    items = list((raw or {}).get("reminders") or [])
    if not include_done:
        items = [r for r in items if not r.get("done")]
    items.sort(key=lambda x: int(x.get("dueAt") or 0))
    return items


def _parse_hhmm_to_due_ms(hhmm: str, now_s: float = None) -> int:
    now_s = now_s if now_s is not None else time.time()
    m = re.match(r"^(\d{1,2}):(\d{2})$", str(hhmm or "").strip())
    if not m:
        return 0
    hh, mm = int(m.group(1)), int(m.group(2))
    if not (0 <= hh <= 23 and 0 <= mm <= 59):
        return 0
    lt = time.localtime(now_s)
    target = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, hh, mm, 0, lt.tm_wday, lt.tm_yday, lt.tm_isdst))
    if target <= now_s:
        target += 86400
    return int(target * 1000)


def add_reminder(text: str, due_at_ms=None, in_minutes=None, time_hhmm: str = None,
                 priority: str = "normal") -> dict:
    _, rem_path = _resolve_paths()
    clean = str(text or "").strip()
    if not clean:
        return {"ok": False, "error": "text required"}
    now_ms = int(time.time() * 1000)
    due = 0
    if due_at_ms is not None:
        try:
            due = int(float(due_at_ms))
        except Exception:
            due = 0
    if not due and in_minutes is not None:
        try:
            mins = max(0.1, min(10080.0, float(in_minutes)))
            due = now_ms + int(mins * 60 * 1000)
        except Exception:
            due = 0
    if not due and time_hhmm:
        due = _parse_hhmm_to_due_ms(time_hhmm)
    if not due:
        due = now_ms + 15 * 60 * 1000  # default 15 min

    entry = {
        "id": "rem_" + uuid.uuid4().hex[:10],
        "text": clean[:300],
        "dueAt": due,
        "dueLabel": time.strftime("%H:%M", time.localtime(due / 1000.0)),
        "priority": str(priority or "normal") if str(priority or "") in ("low", "normal", "high") else "normal",
        "done": False,
        "fired": False,
        "createdAt": now_ms,
    }
    with _LOCK:
        raw = _read_json(rem_path, {"reminders": []})
        items = list((raw or {}).get("reminders") or [])
        items.append(entry)
        _write_json(rem_path, {"reminders": items[-300:]})
    return {"ok": True, "reminder": entry}


def complete_reminder(rem_id: str) -> dict:
    _, rem_path = _resolve_paths()
    rid = str(rem_id or "").strip()
    with _LOCK:
        raw = _read_json(rem_path, {"reminders": []})
        items = list((raw or {}).get("reminders") or [])
        for r in items:
            if r.get("id") == rid:
                r["done"] = True
                r["fired"] = True
                r["completedAt"] = int(time.time() * 1000)
                _write_json(rem_path, {"reminders": items})
                return {"ok": True, "reminder": r}
    return {"ok": False, "error": "reminder not found"}


def delete_reminder(rem_id: str) -> dict:
    _, rem_path = _resolve_paths()
    rid = str(rem_id or "").strip()
    with _LOCK:
        raw = _read_json(rem_path, {"reminders": []})
        items = list((raw or {}).get("reminders") or [])
        kept = [r for r in items if r.get("id") != rid]
        removed = len(kept) != len(items)
        if removed:
            _write_json(rem_path, {"reminders": kept})
    return {"ok": True, "removed": removed}


def pop_due_reminders(now_ms: int = None) -> list:
    """Return reminders whose dueAt <= now_ms and mark them fired/done."""
    _, rem_path = _resolve_paths()
    now_ms = int(now_ms if now_ms is not None else time.time() * 1000)
    fired_now = []
    with _LOCK:
        raw = _read_json(rem_path, {"reminders": []})
        items = list((raw or {}).get("reminders") or [])
        changed = False
        for r in items:
            if not r.get("done") and not r.get("fired") and int(r.get("dueAt") or 0) <= now_ms:
                r["fired"] = True
                r["done"] = True
                r["firedAt"] = now_ms
                fired_now.append(dict(r))
                changed = True
        if changed:
            _write_json(rem_path, {"reminders": items})
    return fired_now


def parse_voice_note_or_reminder(raw_text: str, address: str = "sir"):
    """Parse spoken/typed quick note or reminder commands. Returns reply or None."""
    raw = str(raw_text or "").strip()
    low = raw.lower()
    addr = address or "sir"

    # Quick Note creation: "take a note: ...", "add note ...", "write down ..."
    m_note = re.match(
        r"^(?:jarvis\s*,?\s*)?(?:take a note|add (?:a )?note|save (?:a )?note|write down|jot down)\s*[:,-]?\s*(.+)$",
        raw, re.I
    )
    if m_note:
        body = m_note.group(1).strip()
        if body:
            res = add_note(content=body, tags=["voice"])
            if res.get("ok"):
                return f"Saved to your Quick Notes, {addr}: \"{res['note']['title']}\"."

    if re.search(r"^(?:jarvis\s*,?\s*)?(?:read|show|list|what are)\s+my\s+notes\b", low):
        notes = list_notes()[:4]
        if not notes:
            return f"Your Quick Notes scratchpad is empty right now, {addr}."
        summary = " | ".join(f"{n['title']}" for n in notes)
        return f"You have {len(list_notes())} note(s), {addr}. Top notes: {summary}."

    # Reminder creation: "remind me in 15 minutes to ...", "set a timer for 10 min ...", "remind me at 18:30 to ..."
    m_in = re.match(
        r"^(?:jarvis\s*,?\s*)?remind me in\s+(\d+(?:\.\d+)?)\s*(second|seconds|sec|s|minute|minutes|min|m|hour|hours|hr|h)\s+(?:to\s+|that\s+)?(.+)$",
        raw, re.I
    )
    if m_in:
        val = float(m_in.group(1))
        unit = m_in.group(2).lower()
        task = m_in.group(3).strip(" .")
        mins = val / 60.0 if unit.startswith("s") else (val * 60.0 if unit.startswith("h") else val)
        res = add_reminder(task, in_minutes=mins)
        if res.get("ok"):
            return f"Reminder armed for {res['reminder']['dueLabel']}, {addr}: \"{task}\"."

    m_timer = re.match(
        r"^(?:jarvis\s*,?\s*)?(?:set (?:a )?timer|timer)\s+(?:for\s+)?(\d+(?:\.\d+)?)\s*(second|seconds|sec|s|minute|minutes|min|m|hour|hours|hr|h)(?:\s+(?:for|to)\s+(.+))?$",
        raw, re.I
    )
    if m_timer:
        val = float(m_timer.group(1))
        unit = m_timer.group(2).lower()
        label = (m_timer.group(3) or f"{m_timer.group(1)} {unit} timer").strip(" .")
        mins = val / 60.0 if unit.startswith("s") else (val * 60.0 if unit.startswith("h") else val)
        res = add_reminder(label, in_minutes=mins, priority="high")
        if res.get("ok"):
            return f"Timer set for {m_timer.group(1)} {unit} ({res['reminder']['dueLabel']}), {addr}."

    m_at = re.match(
        r"^(?:jarvis\s*,?\s*)?remind me at\s+(\d{1,2}:\d{2})\s+(?:to\s+|that\s+)?(.+)$",
        raw, re.I
    )
    if m_at:
        hhmm = m_at.group(1)
        task = m_at.group(2).strip(" .")
        res = add_reminder(task, time_hhmm=hhmm)
        if res.get("ok"):
            return f"Reminder scheduled for {res['reminder']['dueLabel']}, {addr}: \"{task}\"."

    if re.search(r"^(?:jarvis\s*,?\s*)?(?:what are my|list|read|show)\s+(?:my\s+)?reminders\b", low):
        rems = list_reminders()[:5]
        if not rems:
            return f"No pending reminders, {addr}."
        summary = " | ".join(f"{r['dueLabel']}: {r['text']}" for r in rems)
        return f"Upcoming reminders, {addr}: {summary}."

    return None
