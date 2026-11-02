"""
J.A.R.V.I.S. OS - proactive daemons
===================================
The difference between an assistant and a butler: Jarvis notices things before you
ask. A small, boring scheduler watches a handful of signals on this PC and speaks up
only when something is actually wrong.

Design rules
------------
* **Quiet by default.** Five checks, none of them chatty. A finding must be new
  (6 h cooldown per check) before it is announced.
* **Quiet hours.** Between `quietStart` and `quietEnd` nothing is announced; findings
  are buffered and delivered as one short digest afterwards.
* **No secrets, no network surprises.** Checks read local state (`shutil`, `storage`),
  the connectivity probe and `git` only. Every probe has a hard timeout.
* **Everything is inspectable.** `GET /api/daemons` returns the schedule, the last
  result of every check and the deferred queue; `POST /api/daemons/run` runs one now.
"""

import json
import os
import shutil
import subprocess
import threading
import time

try:
    from core.paths import get_base_dir, get_storage_dir, get_backup_dir
    ROOT_DIR = get_base_dir()
    STORAGE_DIR = get_storage_dir()
    BACKUP_DIR = get_backup_dir()
    CONFIG_FILE = os.path.join(STORAGE_DIR, "daemons.json")
    STATE_FILE = os.path.join(STORAGE_DIR, "daemon_state.json")
except Exception:
    ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    STORAGE_DIR = os.path.join(ROOT_DIR, "storage")
    CONFIG_FILE = os.path.join(STORAGE_DIR, "daemons.json")
    STATE_FILE = os.path.join(STORAGE_DIR, "daemon_state.json")
    BACKUP_DIR = os.path.join(STORAGE_DIR, "backups")

DEFAULTS = {
    "enabled": True,
    "intervalMin": 15,
    "quietStart": 23,
    "quietEnd": 8,
    "cooldownHours": 6,
    "jobs": {},
    "delivery": {"hud": True, "telegram": False, "webhook": ""},
    "digestHour": 8,
}

_LOCK = threading.Lock()
_RUNTIME = {"started": False, "thread": None, "stop": False, "lastTick": 0,
            "notifications": 0, "notify": None}


# ------------------------------------------------------------------ plumbing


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


def load_config() -> dict:
    cfg = dict(DEFAULTS)
    raw = _read_json(CONFIG_FILE, {})
    if isinstance(raw, dict):
        for key, value in raw.items():
            if key not in ("jobs",):
                cfg[key] = value
        jobs = raw.get("jobs")
        cfg["jobs"] = jobs if isinstance(jobs, dict) else {}
        # Ensure delivery dict exists
        if "delivery" not in cfg or not isinstance(cfg.get("delivery"), dict):
            cfg["delivery"] = dict(DEFAULTS["delivery"])
        else:
            # merge defaults
            for dk, dv in DEFAULTS["delivery"].items():
                cfg["delivery"].setdefault(dk, dv)
        if "digestHour" not in cfg:
            cfg["digestHour"] = DEFAULTS["digestHour"]
    return cfg

def save_config(payload: dict = None):
    # Extended to handle delivery/digestHour (v19.5)
    payload = payload or {}
    cfg = load_config()
    for key in ("enabled", "intervalMin", "quietStart", "quietEnd", "cooldownHours", "digestHour"):
        if key in payload:
            cfg[key] = payload[key]
    if "jobs" in payload and isinstance(payload["jobs"], dict):
        cfg.setdefault("jobs", {})
        cfg["jobs"].update(payload["jobs"])
    if "delivery" in payload and isinstance(payload["delivery"], dict):
        cfg.setdefault("delivery", {})
        cfg["delivery"].update(payload["delivery"])
    # Also handle direct telegram/delivery booleans
    if "telegram" in payload:
        cfg.setdefault("delivery", {})
        cfg["delivery"]["telegram"] = bool(payload["telegram"])
    _write_json(CONFIG_FILE, cfg)
    return cfg



def save_config(payload: dict) -> dict:
    cfg = load_config()
    for key in ("enabled", "quietStart", "quietEnd", "cooldownHours"):
        if key in (payload or {}):
            cfg[key] = payload[key]
    if "intervalMin" in (payload or {}):
        try:
            cfg["intervalMin"] = max(1, min(240, int(payload["intervalMin"])))
        except Exception:
            pass
    jobs = payload.get("jobs") if isinstance(payload, dict) else None
    if isinstance(jobs, dict):
        cfg["jobs"].update({str(k): bool(v) for k, v in jobs.items()})
    for key in ("quietStart", "quietEnd"):
        try:
            cfg[key] = max(0, min(23, int(cfg[key])))
        except Exception:
            cfg[key] = DEFAULTS[key]
    _write_json(CONFIG_FILE, cfg)
    return cfg


def load_state() -> dict:
    state = _read_json(STATE_FILE, {})
    return state if isinstance(state, dict) else {}


def save_state(state: dict) -> None:
    _write_json(STATE_FILE, state)


def in_quiet_hours(cfg=None, now=None) -> bool:
    cfg = cfg or load_config()
    hour = (now or time.localtime()).tm_hour if now is None else _hour_of(now)
    start, end = int(cfg.get("quietStart", 23)), int(cfg.get("quietEnd", 8))
    if start == end:
        return False
    if start < end:
        return start <= hour < end
    return hour >= start or hour < end  # wraps midnight


def _hour_of(now):
    if hasattr(now, "tm_hour"):
        return now.tm_hour
    return time.localtime(now).tm_hour


# ---------------------------------------------------------------------- jobs


def _job_disk():
    usage = shutil.disk_usage(ROOT_DIR)
    free_gb = usage.free / (1024.0 ** 3)
    pct = usage.used / float(usage.total or 1) * 100
    if usage.free < 10 * 1024 ** 3 or pct > 92:
        return {"level": "warning", "title": "Disk is filling up",
                "message": "Only %.1f GB free (%.0f%% used). Want me to clear old backups?"
                           % (free_gb, pct)}
    return None


def _job_backup():
    if not os.path.isdir(BACKUP_DIR):
        return None
    zips = [os.path.join(BACKUP_DIR, n) for n in os.listdir(BACKUP_DIR) if n.endswith(".zip")]
    if not zips:
        return {"level": "warning", "title": "No backups yet",
                "message": "storage\\backups is empty. Say 'create a backup' and I will snapshot now."}
    newest = max(os.path.getmtime(p) for p in zips)
    age_h = (time.time() - newest) / 3600.0
    if age_h > 30:
        return {"level": "info", "title": "Backup is stale",
                "message": "The newest backup is %.0f hours old." % age_h}
    return None


def _job_update():
    try:
        out = subprocess.run(["git", "-C", ROOT_DIR, "rev-list", "--count", "HEAD..@{u}"],
                             capture_output=True, text=True, timeout=8)
        behind = int((out.stdout or "0").strip() or 0)
    except Exception:
        return None
    if behind > 0:
        return {"level": "info", "title": "Update available",
                "message": "%d commit(s) behind origin. Say 'update jarvis' when convenient." % behind}
    return None


def _job_internet():
    try:
        from core.tools_web import has_internet
    except Exception:
        return None
    online = has_internet()
    state = load_state()
    previous = state.get("online")
    state["online"] = online
    save_state(state)
    if previous is False and online:
        return {"level": "info", "title": "Back online",
                "message": "The connection is back; cloud routing is available again."}
    return None


def _job_memory():
    total = 0
    path = os.path.join(STORAGE_DIR, "memory.json")
    data = _read_json(path, {})
    if isinstance(data, dict):
        total = len(data.get("memories") or data.get("items") or [])
    elif isinstance(data, list):
        total = len(data)
    if total >= 500:
        return {"level": "info", "title": "Memory is getting large",
                "message": "%d memories stored. Say 'prune memory' to keep the sharpest ones." % total}
    return None


def _job_eval():
    # Nightly eval: only notify on failure
    try:
        from tools.eval_suite import load_goals, run_one
        import json as _json
        goals = load_goals()
        fails = []
        for item in goals[:5]:  # sample 5 for quick check
            goal = item.get("goal") if isinstance(item, dict) else str(item)
            expected = item.get("expectedTools") if isinstance(item, dict) else []
            forbid = item.get("forbid") if isinstance(item, dict) else []
            res = run_one(goal, expected or [], forbid or [], mode="rules")
            if not res.get("passed"):
                fails.append(goal)
        if fails:
            return {"level": "warning", "title": "Nightly eval failed", "message": f"{len(fails)} goal(s) failed: {', '.join(fails[:2])}"}
    except Exception as e:
        return {"level": "error", "title": "Eval harness error", "message": str(e)}
    return None

def _job_digest():
    # Morning brief digest: summarize last 24h findings
    try:
        cfg = load_config()
        hour = int(cfg.get("digestHour", 8))
        now_h = time.localtime().tm_hour
        if now_h != hour:
            return None
        # Only once per day - check state
        state = load_state()
        last = state.get("lastDigest")
        today = time.strftime("%Y-%m-%d")
        if last == today:
            return None
        state["lastDigest"] = today
        save_state(state)
        # Collect deferred + recent findings
        findings = []
        for job_id, res in (state.get("lastResult") or {}).items():
            finding = res.get("finding")
            if finding:
                findings.append(f"{job_id}: {finding.get('title')}")
        if not findings:
            return None
        return {"level": "info", "title": "Morning brief", "message": " | ".join(findings[:5])}
    except Exception:
        return None

JOBS = {
    "disk": {"title": "Disk space guard", "everyMin": 30, "run": _job_disk,
             "description": "Warns below 10 GB free or above 92% used."},
    "backup": {"title": "Backup freshness", "everyMin": 120, "run": _job_backup,
               "description": "Nudges when the newest backup is older than 30 hours."},
    "update": {"title": "Update watcher", "everyMin": 360, "run": _job_update,
               "description": "Checks how many commits behind origin/main you are."},
    "internet": {"title": "Connection watcher", "everyMin": 10, "run": _job_internet,
                 "description": "Announces when the network comes back online."},
    "memory": {"title": "Memory janitor", "everyMin": 720, "run": _job_memory,
               "description": "Suggests pruning once memory grows past 500 entries."},
    "eval": {"title": "Nightly eval", "everyMin": 720, "run": _job_eval,
             "description": "Replays eval suite; only notifies on failure."},
    "digest": {"title": "Morning digest", "everyMin": 60, "run": _job_digest,
               "description": "Summarises last 24h findings at digestHour."},
}


def _enabled(cfg: dict, job_id: str) -> bool:
    overrides = cfg.get("jobs") or {}
    return bool(overrides.get(job_id, True))


def _due(cfg: dict, job_id: str, state: dict, now=None) -> bool:
    if not cfg.get("enabled", True) or not _enabled(cfg, job_id):
        return False
    now = now or time.time()
    last = float((state.get("lastRun") or {}).get(job_id, 0))
    every = float(JOBS[job_id].get("everyMin", cfg.get("intervalMin", 15))) * 60
    return (now - last) >= every


def _cooldown_over(cfg: dict, job_id: str, state: dict, now=None) -> bool:
    now = now or time.time()
    last = float((state.get("lastFinding") or {}).get(job_id, 0))
    return (now - last) >= float(cfg.get("cooldownHours", 6)) * 3600


def _notify(level: str, title: str, message: str, job_id: str = "", deferred=False):
    # Multi-channel delivery (v19.5): local HUD + Telegram + webhook, isolated
    cfg = {}
    try:
        cfg = load_config()
    except Exception:
        pass
    delivery = cfg.get("delivery") or {}

    # Local HUD callback (always try)
    callback = _RUNTIME.get("notify")
    if callable(callback):
        try:
            callback({"level": level, "title": title, "message": message,
                      "job": job_id, "deferred": bool(deferred),
                      "at": int(time.time() * 1000)})
        except Exception:
            pass

    # Telegram delivery if enabled
    if delivery.get("telegram"):
        try:
            # Try via server's telegram sender if available
            import core.server as srv
            # Use bot or personal client; try bot first
            sent = False
            if hasattr(srv, "send_via_telegram"):
                try:
                    srv.send_via_telegram(f"[{title}] {message}")
                    sent = True
                except Exception:
                    pass
            if not sent and hasattr(srv, "TG_CLIENT"):
                pass  # placeholder - local HUD already covers
        except Exception:
            pass

    # Webhook delivery if configured
    webhook = str(delivery.get("webhook") or "").strip()
    if webhook:
        try:
            import requests
            requests.post(webhook, json={"level": level, "title": title, "message": message, "job": job_id, "at": int(time.time()*1000)}, timeout=3)
        except Exception:
            pass

    _RUNTIME["notifications"] = int(_RUNTIME.get("notifications", 0)) + 1
    # Metrics
    try:
        from core import metrics as _m
        _m.record_daemon(job_id, level)
    except Exception:
        pass



def run_job(job_id: str, force=True) -> dict:
    """Execute one check. `force=False` respects enable/interval/quiet rules."""
    job = JOBS.get(job_id)
    if not job:
        return {"ok": False, "error": "unknown_job", "job": job_id}
    cfg = load_config()
    state = load_state()
    state.setdefault("lastRun", {})
    started = time.time()
    try:
        finding = job["run"]()
    except Exception as e:
        finding = {"level": "error", "title": job["title"], "message": "check failed: %s" % e}
    ms = int((time.time() - started) * 1000)
    state["lastRun"][job_id] = time.time()
    state.setdefault("lastResult", {})[job_id] = {
        "at": int(time.time() * 1000), "ms": ms,
        "finding": finding, "ok": finding is None or finding.get("level") != "error",
    }
    announced = False
    if finding and finding.get("level") != "error" and _cooldown_over(cfg, job_id, state):
        state.setdefault("lastFinding", {})[job_id] = time.time()
        quiet = in_quiet_hours(cfg)
        if quiet and finding.get("level") != "critical":
            state.setdefault("deferred", []).append({
                "job": job_id, "title": finding.get("title"), "message": finding.get("message"),
                "level": finding.get("level"), "at": int(time.time() * 1000),
            })
            state["deferred"] = state["deferred"][-25:]
        else:
            _notify(finding.get("level", "info"), finding.get("title", job["title"]),
                    finding.get("message", ""), job_id)
            announced = True
    save_state(state)
    return {"ok": True, "job": job_id, "finding": finding, "announced": announced,
            "quiet": in_quiet_hours(cfg), "ms": ms}


def tick(now=None) -> dict:
    """Run every due job once (called by the worker thread and by tests)."""
    cfg = load_config()
    state = load_state()
    ran = []
    for job_id in JOBS:
        if _due(cfg, job_id, state, now=now):
            ran.append(job_id)
            run_job(job_id)
    return {"ran": ran, "quiet": in_quiet_hours(cfg)}


def flush_deferred() -> dict:
    """Deliver buffered findings as a single digest once quiet hours end."""
    state = load_state()
    queued = state.get("deferred") or []
    if not queued:
        return {"flushed": 0}
    for item in queued:
        _notify(item.get("level", "info"), item.get("title", "Jarvis"),
                item.get("message", ""), item.get("job", ""), deferred=True)
    state["deferred"] = []
    save_state(state)
    return {"flushed": len(queued)}


def status() -> dict:
    cfg = load_config()
    state = load_state()
    return {
        "enabled": bool(cfg.get("enabled", True)),
        "intervalMin": cfg.get("intervalMin", 15),
        "quietStart": cfg.get("quietStart", 23),
        "quietEnd": cfg.get("quietEnd", 8),
        "quietNow": in_quiet_hours(cfg),
        "cooldownHours": cfg.get("cooldownHours", 6),
        "delivery": cfg.get("delivery", {}),
        "digestHour": cfg.get("digestHour", 8),
        "jobs": [{
            "id": job_id,
            "title": spec["title"],
            "description": spec["description"],
            "everyMin": spec.get("everyMin"),
            "enabled": _enabled(cfg, job_id),
            "lastRun": (state.get("lastRun") or {}).get(job_id),
            "lastResult": (state.get("lastResult") or {}).get(job_id),
        } for job_id, spec in JOBS.items()],
        "deferred": len(state.get("deferred") or []),
        "notifications": int(_RUNTIME.get("notifications", 0)),
        "running": bool(_RUNTIME.get("thread") and _RUNTIME["thread"].is_alive()),
        "lastTick": _RUNTIME.get("lastTick", 0),
    }


def _worker(tick_seconds=60):
    while not _RUNTIME.get("stop"):
        try:
            cfg = load_config()
            if cfg.get("enabled", True):
                if not in_quiet_hours(cfg):
                    flush_deferred()
                tick()
            _RUNTIME["lastTick"] = int(time.time() * 1000)
        except Exception:
            pass
        for _ in range(max(5, int(tick_seconds))):
            if _RUNTIME.get("stop"):
                return
            time.sleep(1)


def start(notify=None) -> dict:
    _RUNTIME["notify"] = notify
    if _RUNTIME.get("thread") and _RUNTIME["thread"].is_alive():
        return {"started": False, "reason": "already_running"}
    _RUNTIME["stop"] = False
    _RUNTIME["thread"] = threading.Thread(target=_worker, name="jarvis-daemons", daemon=True)
    _RUNTIME["thread"].start()
    _RUNTIME["started"] = True
    return {"started": True}


def stop() -> dict:
    _RUNTIME["stop"] = True
    return {"stopped": True}
