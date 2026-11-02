"""
J.A.R.V.I.S. OS - Important Persons Registry & Notification Filter (v19.7)
==========================================================================
Maintains storage/persons.json — a curated list of people + chats the user
cares about, explicit mute lists, and multi-layer notification filtering
(DND, Quiet Hours, Telegram server-side mute, Channels/Groups, silent posts).
"""

import json
import os
import re
import threading
import time

from core.paths import get_storage_dir

_DEFAULT_PERSONS_FILE = os.path.join(get_storage_dir(), "persons.json")
PERSONS_FILE = _DEFAULT_PERSONS_FILE
_LAST_STORAGE = get_storage_dir()

_LOCK = threading.Lock()
_CACHE = None
_CACHE_MTIME = 0.0


def _resolve_file() -> str:
    """Resolve persons.json dynamically while respecting test monkeypatches."""
    global PERSONS_FILE, _DEFAULT_PERSONS_FILE, _LAST_STORAGE
    cur_storage = get_storage_dir()
    if cur_storage != _LAST_STORAGE:
        if PERSONS_FILE == _DEFAULT_PERSONS_FILE:
            PERSONS_FILE = os.path.join(cur_storage, "persons.json")
        _DEFAULT_PERSONS_FILE = os.path.join(cur_storage, "persons.json")
        _LAST_STORAGE = cur_storage
    return PERSONS_FILE


def reset_cache():
    """Drop in-memory cache so subsequent reads re-load from disk."""
    global _CACHE, _CACHE_MTIME
    with _LOCK:
        _CACHE = None
        _CACHE_MTIME = 0.0


def _default() -> dict:
    return {"persons": [], "muted_ids": [], "updated": int(time.time())}


def _norm_key(val: str) -> str:
    return str(val or "").strip().lower()


def _load(force: bool = False) -> dict:
    global _CACHE, _CACHE_MTIME
    target_file = _resolve_file()
    with _LOCK:
        try:
            mt = os.path.getmtime(target_file)
        except Exception:
            mt = 0.0
        if not force and _CACHE is not None and mt == _CACHE_MTIME:
            return _CACHE
        if os.path.exists(target_file):
            try:
                with open(target_file, "r", encoding="utf-8") as fh:
                    data = json.load(fh)
                if isinstance(data, dict) and isinstance(data.get("persons"), list):
                    if not isinstance(data.get("muted_ids"), list):
                        data["muted_ids"] = []
                    _CACHE = data
                    _CACHE_MTIME = mt
                    return data
            except Exception:
                pass
        _CACHE = _default()
        _CACHE_MTIME = mt
        return _CACHE


def _save(data: dict) -> bool:
    global _CACHE, _CACHE_MTIME
    target_file = _resolve_file()
    with _LOCK:
        try:
            os.makedirs(os.path.dirname(target_file) or ".", exist_ok=True)
            data["updated"] = int(time.time())
            if not isinstance(data.get("muted_ids"), list):
                data["muted_ids"] = []
            tmp = target_file + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(data, fh, indent=2, ensure_ascii=False)
            os.replace(tmp, target_file)
            _CACHE = data
            try:
                _CACHE_MTIME = os.path.getmtime(target_file)
            except Exception:
                _CACHE_MTIME = time.time()
            return True
        except Exception as exc:
            print(f"[Persons] Save failed: {exc}")
            return False


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", (name or "").lower()).strip("_")


def _load_runtime_cfg() -> dict:
    cfg_path = os.path.join(get_storage_dir(), "ai_config.json")
    try:
        with open(cfg_path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
            return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _in_quiet_hours(cfg: dict) -> bool:
    if not cfg.get("quiet_hours_enabled", False):
        return False
    try:
        start_h = int(cfg.get("quiet_hours_start", 23)) % 24
        end_h = int(cfg.get("quiet_hours_end", 7)) % 24
    except Exception:
        return False
    now_h = time.localtime().tm_hour
    if start_h == end_h:
        return False
    if start_h < end_h:
        return start_h <= now_h < end_h
    return now_h >= start_h or now_h < end_h


def _matches_person(p: dict, key: str) -> bool:
    k = _norm_key(key)
    if not k:
        return False
    k_u = k.lstrip("@")
    for field in ("id", "chat_id", "name"):
        fv = _norm_key(p.get(field))
        if fv and fv == k:
            return True
    uv = _norm_key(p.get("username")).lstrip("@")
    if uv and uv == k_u:
        return True
    if _slug(p.get("name") or "") == _slug(key) and _slug(key):
        return True
    return False


# ------------------------------------------------------------------ CRUD API

def list_persons() -> list:
    return list(_load().get("persons", []))


def list_muted_ids() -> list:
    return list(_load().get("muted_ids", []))


def add_person(name: str, username: str = "", kind: str = "friend",
               priority: str = "normal", notify: bool = True, chat_id: str = "",
               notes: str = "", aliases=None) -> dict:
    name = (name or "").strip()
    if not name:
        return {"ok": False, "error": "name required"}
    data = _load(force=True)
    slug = _slug(name) or f"p_{int(time.time())}"
    muted_set = {_norm_key(x) for x in data.get("muted_ids", []) if _norm_key(x)}

    for p in data["persons"]:
        if _slug(p.get("name", "")) == slug or (chat_id and str(p.get("chat_id")) == str(chat_id)):
            p["name"] = name
            p["kind"] = kind or p.get("kind", "friend")
            p["priority"] = priority or p.get("priority", "normal")
            if chat_id:
                p["chat_id"] = str(chat_id)
            if username:
                p["username"] = username.lstrip("@")
            if notes:
                p["notes"] = notes
            p["notify"] = bool(notify)
            for mk in (_norm_key(p.get("id")), _norm_key(p.get("chat_id")), _norm_key(p.get("name"))):
                if not mk:
                    continue
                if notify:
                    muted_set.discard(mk)
                else:
                    muted_set.add(mk)
            if aliases is not None:
                p["aliases"] = [a.strip() for a in aliases if a and a.strip()]
            data["muted_ids"] = sorted(muted_set)
            _save(data)
            return {"ok": True, "person": p, "updated": True}

    entry = {
        "id": str(chat_id) if chat_id else slug,
        "name": name,
        "kind": kind or "friend",
        "priority": priority or "normal",
        "chat_id": str(chat_id) if chat_id else "",
        "username": (username or "").lstrip("@"),
        "notes": notes or "",
        "notify": bool(notify),
        "aliases": [a.strip() for a in (aliases or []) if a and a.strip()],
        "added": int(time.time()),
        "messages_seen": 1,
        "seen": 1,
    }
    for mk in (_norm_key(entry["id"]), _norm_key(entry["chat_id"]), _norm_key(entry["name"])):
        if not mk:
            continue
        if notify:
            muted_set.discard(mk)
        else:
            muted_set.add(mk)
    data["muted_ids"] = sorted(muted_set)
    data["persons"].append(entry)
    _save(data)
    return {"ok": True, "person": entry, "updated": False}


def remove_person(person_id: str) -> dict:
    data = _load(force=True)
    before = len(data["persons"])
    data["persons"] = [
        p for p in data["persons"]
        if not _matches_person(p, person_id)
    ]
    removed = before - len(data["persons"])
    _save(data)
    return {"ok": True, "removed": removed}


def update_person(person_id: str, **patch) -> dict:
    data = _load(force=True)
    muted_set = {_norm_key(x) for x in data.get("muted_ids", []) if _norm_key(x)}
    for p in data["persons"]:
        if _matches_person(p, person_id):
            for k in ("name", "kind", "chat_id", "username", "notes", "notify", "aliases", "force_notify"):
                if k in patch and patch[k] is not None:
                    p[k] = patch[k]
            for mk in (_norm_key(p.get("id")), _norm_key(p.get("chat_id")), _norm_key(p.get("name"))):
                if not mk:
                    continue
                if p.get("notify", True):
                    muted_set.discard(mk)
                else:
                    muted_set.add(mk)
            data["muted_ids"] = sorted(muted_set)
            _save(data)
            return {"ok": True, "person": p}
    return {"ok": False, "error": "not found"}


# --------------------------------------------------------------- Matching API

def _match_entry(p: dict, chat_id: str, sender: str, chat_title: str) -> bool:
    cid = str(chat_id or "").strip()
    if cid and p.get("chat_id") and str(p["chat_id"]) == cid:
        return True
    s_low = (sender or "").lower().strip()
    t_low = (chat_title or "").lower().strip()
    uname = (p.get("username") or "").lower().lstrip("@")
    if uname and (uname == s_low.lstrip("@") or uname in s_low):
        return True
    names = [p.get("name", "")] + list(p.get("aliases") or [])
    for n in names:
        nl = (n or "").lower().strip()
        if not nl:
            continue
        if nl == s_low or nl == t_low:
            return True
        if len(nl) >= 4 and (nl in s_low or nl in t_low):
            return True
    return False


def is_muted(chat_id: str = "", sender: str = "", chat_title: str = "",
             tg_muted: bool = False) -> bool:
    """Return True if this chat/sender is muted locally or on Telegram."""
    data = _load()
    muted_set = {_norm_key(x) for x in data.get("muted_ids", []) if _norm_key(x)}
    for probe in (_norm_key(chat_id), _norm_key(chat_title), _norm_key(sender)):
        if probe and probe in muted_set:
            return True

    cfg = _load_runtime_cfg()
    chat_map = cfg.get("telegram_notify_chats") or {}
    if isinstance(chat_map, dict) and str(chat_id or "") in chat_map:
        if not bool(chat_map[str(chat_id)]):
            return True

    force_allowed = False
    for p in data.get("persons", []):
        if _match_entry(p, chat_id, sender, chat_title):
            if not bool(p.get("notify", True)):
                return True
            if bool(p.get("force_notify", False)):
                force_allowed = True

    if tg_muted and cfg.get("tg_respect_muted", True) and not force_allowed:
        return True
    return False


def _find_entry(chat_id: str = "", sender: str = "", chat_title: str = "") -> dict | None:
    data = _load()
    for p in data.get("persons", []):
        if _match_entry(p, chat_id, sender, chat_title):
            return p
    cfg = _load_runtime_cfg()
    for friend in (cfg.get("friends") or []):
        fl = str(friend or "").lower().strip()
        if fl and (fl in (sender or "").lower() or fl in (chat_title or "").lower()):
            return {"name": friend, "kind": "friend", "notify": True}
    return None


def is_important(name: str = "", chat_id: str = "", chat_title: str = "") -> bool:
    """Return True if this contact/chat is marked important or notify-enabled."""
    data = _load()
    for p in data.get("persons", []):
        if _match_entry(p, chat_id, name, chat_title or name):
            if p.get("priority") == "high" or p.get("kind") in ("friend", "family", "close") or p.get("notify"):
                return True
            return False
    return False


def annotate_importance(threads: list) -> list:
    """Flag Telegram threads as ``important`` in one pass (for UI filters).

    A thread is important when it matches a contact with ``priority == "high"``,
    a close relationship kind (friend / family / close), a configured friend
    name, or when the chat is pinned in Telegram. ``notify`` / ``force_notify``
    are deliberately ignored: unmuting a chat must not promote it to
    "important".
    """
    data = _load()
    cfg = _load_runtime_cfg()
    friends = [str(f or "").lower().strip() for f in (cfg.get("friends") or []) if str(f or "").strip()]
    persons_list = data.get("persons", [])
    for t in threads or []:
        if not isinstance(t, dict):
            continue
        cid = str(t.get("chat_id") or t.get("id") or "")
        name = str(t.get("name") or "")
        imp = False
        matched = False
        for p in persons_list:
            if _match_entry(p, cid, name, name):
                matched = True
                imp = (p.get("priority") == "high"
                       or p.get("kind") in ("friend", "family", "close"))
                break
        if not matched and name:
            low = name.lower()
            imp = any(f in low for f in friends)
        t["important"] = bool(imp or t.get("pinned"))
    return threads


def should_notify(chat_id: str = "", sender: str = "", chat_title: str = "",
                  tg_muted: bool = False, is_channel: bool = False,
                  is_group: bool = False, silent: bool = False) -> bool:
    """Decide whether an incoming message should trigger a HUD popup or voice alert.

    Strict mute-first priority:
      1. Global Do-Not-Disturb or active Quiet Hours -> False
      2. Explicit local mute in persons.json / muted_ids / telegram_notify_chats -> False
      3. Silent Telegram broadcast -> False (unless force_notify)
      4. Telegram server-side muted chat/group/channel -> False (when tg_respect_muted=True, default True)
      5. Broadcast Channels -> False by default (tg_mute_channels=True) unless force_notify
      6. Groups -> False when tg_mute_groups=True unless force_notify
      7. Matched important person with notify=True -> True
      8. If telegram_notify_only_important=True -> False for unknown contacts
      9. Otherwise -> True
    """
    cfg = _load_runtime_cfg()
    if cfg.get("notifications_dnd", False):
        return False
    if _in_quiet_hours(cfg):
        return False

    data = _load()
    muted_set = {_norm_key(x) for x in data.get("muted_ids", []) if _norm_key(x)}
    for probe in (_norm_key(chat_id), _norm_key(chat_title), _norm_key(sender)):
        if probe and probe in muted_set:
            return False

    chat_map = cfg.get("telegram_notify_chats") or {}
    if isinstance(chat_map, dict) and str(chat_id or "") in chat_map:
        if not bool(chat_map[str(chat_id)]):
            return False

    entry = _find_entry(chat_id, sender, chat_title)
    if entry is not None and not bool(entry.get("notify", True)):
        return False

    force_notify = bool(entry.get("force_notify", False)) if entry else False

    if silent and cfg.get("tg_mute_silent", True) and not force_notify:
        return False

    if tg_muted and cfg.get("tg_respect_muted", True) and not force_notify:
        return False

    if is_channel and cfg.get("tg_mute_channels", True) and not force_notify:
        return False

    if is_group and cfg.get("tg_mute_groups", False) and not force_notify:
        return False

    if entry is not None:
        return bool(entry.get("notify", True))

    if cfg.get("telegram_notify_only_important", False):
        return False

    if isinstance(chat_map, dict) and str(chat_id or "") in chat_map:
        return bool(chat_map[str(chat_id)])

    return True


def learn_from_chat(chat_id: str, name: str, username: str = "",
                    tg_muted: bool = False, kind_hint: str = "unknown") -> None:
    """Auto-record contacts we interact with, preserving any mute settings."""
    if not name or not chat_id:
        return
    data = _load()
    muted_set = {_norm_key(x) for x in data.get("muted_ids", []) if _norm_key(x)}
    cid_s = str(chat_id)

    for p in data["persons"]:
        if str(p.get("chat_id")) == cid_s or _slug(p.get("name", "")) == _slug(name):
            p["messages_seen"] = int(p.get("messages_seen", 0)) + 1
            if not p.get("chat_id"):
                p["chat_id"] = cid_s
            if username and not p.get("username"):
                p["username"] = username.lstrip("@")
            if tg_muted and not p.get("force_notify", False):
                p["tg_muted"] = True
            _save(data)
            return

    # Do not auto-enable notifications for broadcast channels or Telegram-muted chats
    is_chan = str(kind_hint or "").lower() == "channel"
    already_muted = (
        tg_muted
        or is_chan
        or _norm_key(cid_s) in muted_set
        or _norm_key(name) in muted_set
    )
    data["persons"].append({
        "id": _slug(name) or f"c_{cid_s}",
        "name": name,
        "kind": "channel" if is_chan else "unknown",
        "chat_id": cid_s,
        "username": (username or "").lstrip("@"),
        "notes": "auto-learned from Telegram",
        "notify": not already_muted,
        "tg_muted": bool(tg_muted),
        "aliases": [],
        "added": int(time.time()),
        "messages_seen": 1,
    })
    _save(data)


def set_notify(target: str, enabled: bool, chat_title: str = "") -> dict:
    """Toggle notifications for a person or chat by chat_id, person id, name, or username."""
    key = str(target or "").strip()
    if not key:
        return {"ok": False, "error": "target required"}

    data = _load(force=True)
    muted_set = {_norm_key(x) for x in data.get("muted_ids", []) if _norm_key(x)}
    matched_entries = []

    for p in data["persons"]:
        if _matches_person(p, key) or (chat_title and _matches_person(p, chat_title)):
            p["notify"] = bool(enabled)
            if enabled:
                p["force_notify"] = True
            else:
                p["force_notify"] = False
            matched_entries.append(p)
            for mk in (_norm_key(p.get("id")), _norm_key(p.get("chat_id")), _norm_key(p.get("name"))):
                if not mk:
                    continue
                if enabled:
                    muted_set.discard(mk)
                else:
                    muted_set.add(mk)

    for probe in (_norm_key(key), _norm_key(chat_title)):
        if not probe:
            continue
        if enabled:
            muted_set.discard(probe)
        else:
            muted_set.add(probe)

    if not matched_entries:
        display_name = (chat_title or key).strip()
        is_id_like = bool(re.match(r"^-?\d+$", key))
        entry = {
            "id": _slug(display_name) or f"c_{key}",
            "name": display_name if not is_id_like or chat_title else f"Chat {key}",
            "kind": "chat",
            "chat_id": key if is_id_like else "",
            "username": "",
            "notes": "",
            "notify": bool(enabled),
            "force_notify": bool(enabled),
            "aliases": [],
            "added": int(time.time()),
            "messages_seen": 0,
        }
        data["persons"].append(entry)
        matched_entries.append(entry)

    data["muted_ids"] = sorted(muted_set)
    _save(data)
    return {"ok": True, "person": matched_entries[0], "updated_count": len(matched_entries)}


def get_stats() -> dict:
    ps = list_persons()
    by_kind = {}
    for p in ps:
        k = p.get("kind", "unknown")
        by_kind[k] = by_kind.get(k, 0) + 1
    muted = sum(1 for p in ps if not p.get("notify", True))
    return {
        "total": len(ps),
        "by_kind": by_kind,
        "notify_enabled": sum(1 for p in ps if p.get("notify", True)),
        "muted_count": max(muted, len(list_muted_ids())),
    }
