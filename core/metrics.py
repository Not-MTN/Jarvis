"""
J.A.R.V.I.S. OS - Metrics & health (v19.5)
===========================================
Record per-tool latency/success (ring buffer, storage/metrics.json),
plan-memory hit rate, daemon alerts, agent runs and cancellations.

GET /api/metrics?window=24h returns aggregates; Metrics tab renders top-10 slowest tools.

Ring buffer: list of events, capped at 2000, persisted in storage/metrics.json
Each event: {at, type, tool, ms, ok, backend, ...}
"""
import json
import os
import threading
import time

from core.paths import get_storage_dir

METRICS_FILE = os.path.join(get_storage_dir(), "metrics.json")
MAX_EVENTS = 2000
_LOCK = threading.Lock()
_CACHE = {"loaded": False, "events": []}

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

def _resolve_file():
    return os.path.join(get_storage_dir(), "metrics.json")

def _load(force=False):
    global METRICS_FILE
    METRICS_FILE = _resolve_file()
    with _LOCK:
        if _CACHE["loaded"] and not force:
            return _CACHE["events"]
        data = _read_json(METRICS_FILE, {})
        evs = []
        if isinstance(data, dict):
            evs = data.get("events") or data.get("metrics") or []
        elif isinstance(data, list):
            evs = data
        _CACHE["events"] = [e for e in evs if isinstance(e, dict)]
        _CACHE["loaded"] = True
        return _CACHE["events"]

def _save(events):
    global METRICS_FILE
    METRICS_FILE = _resolve_file()
    with _LOCK:
        _CACHE["events"] = events[-MAX_EVENTS:]
        _CACHE["loaded"] = True
    return _write_json(METRICS_FILE, {"version": 1, "events": _CACHE["events"], "updatedAt": int(time.time()*1000)})

def record(event_type: str, **kwargs):
    """Append an event. event_type: tool, agent, daemon, plan_hit, cancel, etc."""
    ev = {"at": int(time.time()*1000), "type": str(event_type)}
    ev.update(kwargs)
    events = _load()
    events.append(ev)
    # trim
    if len(events) > MAX_EVENTS:
        events = events[-MAX_EVENTS:]
    _save(events)
    return ev

def record_tool(tool_name: str, ms: int, ok: bool, permission: str = ""):
    return record("tool", tool=tool_name, ms=int(ms), ok=bool(ok), permission=permission)

def record_agent(backend: str, ok: bool, steps: int = 0):
    return record("agent", backend=backend, ok=bool(ok), steps=int(steps))

def record_plan_hit(hit: bool):
    return record("plan_hit", hit=bool(hit))

def record_cancel(run_id: str):
    return record("cancel", runId=run_id)

def record_daemon(job: str, level: str = "info"):
    return record("daemon", job=job, level=level)

def _window_ms(window: str) -> int:
    window = str(window or "24h").lower().strip()
    if window.endswith("h"):
        try:
            return int(window[:-1]) * 3600 * 1000
        except Exception:
            pass
    if window.endswith("d"):
        try:
            return int(window[:-1]) * 86400 * 1000
        except Exception:
            pass
    # default 24h
    return 24 * 3600 * 1000

def aggregates(window="24h"):
    events = _load()
    now = int(time.time()*1000)
    wms = _window_ms(window)
    cutoff = now - wms
    filt = [e for e in events if int(e.get("at", 0)) >= cutoff]

    # per-tool latency/success
    tool_stats = {}
    for e in filt:
        if e.get("type") != "tool":
            continue
        t = str(e.get("tool") or "unknown")
        stat = tool_stats.setdefault(t, {"count":0, "ok":0, "fail":0, "totalMs":0, "maxMs":0, "minMs": 999999})
        stat["count"] += 1
        if e.get("ok"):
            stat["ok"] += 1
        else:
            stat["fail"] += 1
        ms = int(e.get("ms", 0))
        stat["totalMs"] += ms
        stat["maxMs"] = max(stat["maxMs"], ms)
        stat["minMs"] = min(stat["minMs"], ms)

    for t, s in tool_stats.items():
        if s["count"]:
            s["avgMs"] = round(s["totalMs"] / s["count"], 1)
            s["successPct"] = round(100 * s["ok"] / s["count"], 1)
        else:
            s["avgMs"] = 0
            s["successPct"] = 0
        if s["minMs"] == 999999:
            s["minMs"] = 0

    # Sort top slowest
    slowest = sorted(tool_stats.items(), key=lambda x: x[1].get("avgMs", 0), reverse=True)[:10]

    # plan hit rate
    plan_events = [e for e in filt if e.get("type") == "plan_hit"]
    hits = sum(1 for e in plan_events if e.get("hit"))
    plan_hit_rate = round(100 * hits / len(plan_events), 1) if plan_events else 0

    # agent runs
    agent_events = [e for e in filt if e.get("type") == "agent"]
    agent_total = len(agent_events)
    agent_ok = sum(1 for e in agent_events if e.get("ok"))
    cancels = len([e for e in filt if e.get("type") == "cancel"])
    daemons = len([e for e in filt if e.get("type") == "daemon"])

    # 24h sparkline: bucket per hour
    buckets = []
    if wms >= 3600*1000:
        # make hourly buckets for window
        bucket_count = min(24, max(1, wms // (3600*1000)))
        for i in range(bucket_count):
            start = cutoff + i * (wms // bucket_count)
            end = start + (wms // bucket_count)
            cnt = len([e for e in filt if start <= int(e.get("at",0)) < end])
            buckets.append(cnt)
    else:
        buckets = [len(filt)]

    return {
        "window": window,
        "windowMs": wms,
        "totalEvents": len(filt),
        "toolStats": tool_stats,
        "slowestTools": [{"tool": k, **v} for k, v in slowest],
        "planHitRate": plan_hit_rate,
        "planEvents": len(plan_events),
        "agentRuns": agent_total,
        "agentSuccess": agent_ok,
        "cancellations": cancels,
        "daemonAlerts": daemons,
        "sparkline": buckets,
        "generatedAt": now,
    }

def clear():
    _save([])
    return True

def reset_cache():
    with _LOCK:
        _CACHE["loaded"] = False
        _CACHE["events"] = []
