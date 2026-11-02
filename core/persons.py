"""
J.A.R.V.I.S. OS - Persons & Friends (v19.5)
============================================
Learn your persons and friends from Telegram interactions.

Stores: storage/persons.json
{
  "persons": [
    {"id": "123", "name": "Alice", "username": "alice", "kind": "friend|family|work", "priority": "high", "notify": true, "seen": 12, "lastAt": 123456789}
  ],
  "friends": ["Alice", "Bob"]  # quick list
}

Features:
- Auto-learn from frequent Telegram chats (if you chat often, mark as person)
- Manual tagging via API: POST /api/persons {action: "add|update|remove", name, kind, priority, notify}
- Notification filtering: only notify for important persons when enabled
"""
import json
import os
import time
import threading

from core.paths import get_storage_dir

PERSONS_FILE = os.path.join(get_storage_dir(), "persons.json")
_LOCK = threading.Lock()
_CACHE = {"loaded": False, "data": None}

DEFAULT = {"persons": [], "friends": [], "version": 1}

def _resolve_file():
    return os.path.join(get_storage_dir(), "persons.json")

def _read_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return default

def _write_json(path, payload):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2, ensure_ascii=False)
        os.replace(tmp, path)
        return True
    except Exception:
        return False

def _load(force=False):
    global PERSONS_FILE
    PERSONS_FILE = _resolve_file()
    with _LOCK:
        if _CACHE["loaded"] and not force:
            return _CACHE["data"] or dict(DEFAULT)
        data = _read_json(PERSONS_FILE, None)
        if not isinstance(data, dict):
            data = dict(DEFAULT)
        # Ensure keys
        data.setdefault("persons", [])
        data.setdefault("friends", [])
        data.setdefault("version", 1)
        _CACHE["data"] = data
        _CACHE["loaded"] = True
        return dict(data)

def _save(data):
    global PERSONS_FILE
    PERSONS_FILE = _resolve_file()
    with _LOCK:
        _CACHE["data"] = dict(data)
        _CACHE["loaded"] = True
    return _write_json(PERSONS_FILE, data)

def list_persons():
    d = _load()
    return d.get("persons", [])

def add_person(name: str, username: str = "", kind: str = "friend", priority: str = "normal", notify: bool = True, chat_id: str = ""):
    name = str(name or "").strip()
    if not name:
        return {"ok": False, "error": "name required"}
    data = _load()
    # Check exists
    for p in data["persons"]:
        if p.get("name", "").lower() == name.lower() or (chat_id and p.get("chat_id") == chat_id):
            # update
            p.update({"username": username or p.get("username", ""), "kind": kind, "priority": priority, "notify": bool(notify), "updatedAt": int(time.time()*1000)})
            _save(data)
            return {"ok": True, "person": p, "updated": True}
    entry = {
        "id": chat_id or str(int(time.time()*1000)),
        "name": name,
        "username": username,
        "kind": kind,
        "priority": priority,
        "notify": bool(notify),
        "chat_id": chat_id,
        "seen": 1,
        "firstSeenAt": int(time.time()*1000),
        "lastAt": int(time.time()*1000),
        "createdAt": int(time.time()*1000),
    }
    data["persons"].append(entry)
    # Also add to friends if kind is friend
    if kind in ("friend", "family", "close") and name not in data["friends"]:
        data["friends"].append(name)
    _save(data)
    return {"ok": True, "person": entry}

def update_person(name: str, **fields):
    data = _load()
    for p in data["persons"]:
        if p.get("name", "").lower() == str(name).lower() or p.get("id") == name or p.get("chat_id") == name:
            for k, v in fields.items():
                if k in ("kind", "priority", "notify", "username", "chat_id"):
                    p[k] = v
            p["updatedAt"] = int(time.time()*1000)
            _save(data)
            return {"ok": True, "person": p}
    return {"ok": False, "error": "not found"}

def remove_person(name: str):
    data = _load()
    before = len(data["persons"])
    data["persons"] = [p for p in data["persons"] if p.get("name", "").lower() != str(name).lower() and p.get("id") != name and p.get("chat_id") != name]
    if name in data.get("friends", []):
        data["friends"] = [f for f in data["friends"] if f.lower() != str(name).lower()]
    _save(data)
    return {"ok": True, "removed": before != len(data["persons"])}

def learn_from_chat(chat_id: str, name: str, username: str = ""):
    """Called when user interacts with a Telegram chat frequently."""
    data = _load()
    for p in data["persons"]:
        if p.get("chat_id") == chat_id or p.get("name", "").lower() == str(name).lower():
            p["seen"] = int(p.get("seen", 0)) + 1
            p["lastAt"] = int(time.time()*1000)
            # Auto-promote to friend if seen > 5 times
            if p["seen"] >= 5 and p.get("kind") == "unknown":
                p["kind"] = "friend"
                if name not in data["friends"]:
                    data["friends"].append(name)
            _save(data)
            return p
    # New person unknown
    entry = {
        "id": chat_id,
        "name": name,
        "username": username,
        "kind": "unknown",
        "priority": "normal",
        "notify": True,
        "chat_id": chat_id,
        "seen": 1,
        "firstSeenAt": int(time.time()*1000),
        "lastAt": int(time.time()*1000),
        "createdAt": int(time.time()*1000),
    }
    data["persons"].append(entry)
    _save(data)
    return entry

def is_important(name: str, chat_id: str = "") -> bool:
    data = _load()
    for p in data["persons"]:
        if (chat_id and p.get("chat_id") == chat_id) or p.get("name", "").lower() == str(name).lower():
            # Important if priority high or kind friend/family or notify True
            if p.get("priority") == "high" or p.get("kind") in ("friend", "family", "close") or p.get("notify"):
                return True
            return False
    # If unknown, not important
    return False

def should_notify(chat_id: str, sender: str, chat_title: str) -> bool:
    """Check if we should notify for this incoming message."""
    # If persons system empty, default to notify (backward compat)
    data = _load()
    if not data.get("persons"):
        return True
    # Check if chat is marked notify
    for p in data["persons"]:
        if p.get("chat_id") == chat_id or p.get("name", "").lower() == str(chat_title).lower() or p.get("name", "").lower() == str(sender).lower():
            return bool(p.get("notify", True))
    # Also check friends list
    if chat_title in data.get("friends", []) or sender in data.get("friends", []):
        return True
    # If no person matches, check global telegram notification prefs
    try:
        from core.server import load_ai_config
        cfg = load_ai_config()
        # If telegram_notify_only_important is enabled, only notify for important
        if str(cfg.get("telegram_notify_only_important", "")).lower() in ("1", "true", "yes"):
            return False
        # If per-chat prefs exist
        prefs_raw = cfg.get("telegram_notify_chats", "")
        if prefs_raw:
            try:
                import json as _j
                prefs = _j.loads(prefs_raw) if isinstance(prefs_raw, str) else prefs_raw
                if isinstance(prefs, dict):
                    if chat_id in prefs:
                        return bool(prefs[chat_id])
                    if chat_title in prefs:
                        return bool(prefs[chat_title])
                # If prefs exist and chat not in list, don't notify (user wants filtered)
                if prefs:
                    return False
            except Exception:
                pass
    except Exception:
        pass
    # Default: notify if no restrictive setting
    return True

def get_stats():
    data = _load()
    return {
        "total": len(data.get("persons", [])),
        "friends": len(data.get("friends", [])),
        "byKind": {k: len([p for p in data["persons"] if p.get("kind")==k]) for k in set(p.get("kind") for p in data["persons"])},
        "important": len([p for p in data["persons"] if p.get("priority")=="high" or p.get("kind") in ("friend","family")]),
    }

def reset_cache():
    with _LOCK:
        _CACHE["loaded"] = False
        _CACHE["data"] = None

def set_notify(chat_id: str, enabled: bool):
    data = _load()
    for p in data["persons"]:
        if p.get("chat_id") == chat_id or p.get("id") == chat_id:
            p["notify"] = bool(enabled)
            _save(data)
            return {"ok": True}
    # Create entry if not exists
    entry = {"id": chat_id, "name": chat_id, "chat_id": chat_id, "kind": "unknown", "priority": "normal", "notify": bool(enabled), "seen": 0, "createdAt": int(time.time()*1000)}
    data["persons"].append(entry)
    _save(data)
    return {"ok": True}
