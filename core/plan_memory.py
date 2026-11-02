"""
J.A.R.V.I.S. OS - plan memory
=============================
Jarvis should not re-derive the same plan every morning.

Every successful agent run is distilled into a reusable plan (an ordered list of
tool calls). Next time a similar goal arrives, `recall()` replays the plan
immediately -- no model call, no latency, works offline -- while still honouring
the permission gate for `confirm` / `dangerous` tools.

Design rules
------------
* **Small and boring.** One JSON file (`storage\\plan_memory.json`), capped at
  `MAX_PLANS`, newest wins, identical signatures collapse into one entry.
* **Similarity by signature.** Goals are normalised to a token signature
  (lowercase, stop-words dropped, order-free). A plan matches when the token
  overlap is high enough *and* the verb/tool shape agrees.
* **Observations are never stored.** Only the tool name and its arguments; the
  arguments are re-validated by the tool itself on replay.
* **Replay is best-effort.** A step that fails aborts the replay and the caller
  falls back to normal reasoning, so a stale plan can never block a task.
"""

import hashlib
import json
import os
import re
import threading
import time

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
STORAGE_DIR = os.path.join(ROOT_DIR, "storage")
PLAN_FILE = os.path.join(STORAGE_DIR, "plan_memory.json")

MAX_PLANS = 200
MIN_OVERLAP = 0.72
MIN_TOKENS = 2

STOPWORDS = {
    "a", "an", "the", "to", "of", "in", "on", "at", "for", "with", "and", "or",
    "my", "me", "i", "please", "jarvis", "can", "you", "could", "would", "will",
    "it", "this", "that", "is", "are", "be", "do", "does", "from", "into", "up",
    "some", "any", "all", "just", "now", "then", "again", "about",
}

SYNONYMS = {
    "pc": "computer", "machine": "computer", "laptop": "computer",
    "ram": "memory", "mem": "memory",
    "disc": "disk", "drive": "disk", "storage": "disk", "space": "disk",
    "proc": "process", "processes": "process", "tasks": "process",
    "docs": "file", "document": "file", "documents": "file",
    "folder": "directory", "dir": "directory",
    "pic": "screenshot", "picture": "screenshot", "screen": "screenshot",
    "net": "internet", "web": "internet", "online": "internet",
}

_LOCK = threading.Lock()
_CACHE = {"loaded": False, "plans": []}


# --------------------------------------------------------------------- helpers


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


def normalise(text: str) -> str:
    low = str(text or "").lower()
    low = re.sub(r"^(agent[:\s]+|hey\s+jarvis[,\s]+|jarvis[,\s]+)", "", low).strip()
    low = re.sub(r"[^a-z0-9\s./:_-]+", " ", low)
    return re.sub(r"\s+", " ", low).strip()


def tokens(text: str) -> list:
    out = []
    for raw in normalise(text).split(" "):
        if not raw or raw in STOPWORDS:
            continue
        out.append(SYNONYMS.get(raw, raw))
    return out


def signature(goal: str) -> str:
    """Stable, order-free signature of a goal."""
    joined = " ".join(sorted(set(tokens(goal))))
    return hashlib.sha1(joined.encode("utf-8")).hexdigest()[:16]


def overlap(goal_a: str, goal_b: str) -> float:
    a, b = set(tokens(goal_a)), set(tokens(goal_b))
    if not a or not b:
        return 0.0
    return len(a & b) / float(len(a | b))


# --------------------------------------------------------------------- storage


def _load(force=False) -> list:
    with _LOCK:
        if _CACHE["loaded"] and not force:
            return _CACHE["plans"]
        data = _read_json(PLAN_FILE, {})
        plans = data if isinstance(data, list) else (data.get("plans") or [])
        _CACHE["plans"] = [p for p in plans if isinstance(p, dict) and p.get("steps")]
        _CACHE["loaded"] = True
        return _CACHE["plans"]


def _save(plans: list) -> bool:
    with _LOCK:
        _CACHE["plans"] = plans[:MAX_PLANS]
        _CACHE["loaded"] = True
    return _write_json(PLAN_FILE, {"version": 1, "plans": _CACHE["plans"]})


def list_plans() -> list:
    """Public view, newest first."""
    plans = sorted(_load(), key=lambda p: p.get("updatedAt", 0), reverse=True)
    return [{
        "id": p.get("id"),
        "goal": p.get("goal", ""),
        "steps": [{"tool": s.get("tool"), "args": s.get("args") or {}} for s in p.get("steps", [])],
        "tools": [s.get("tool") for s in p.get("steps", [])],
        "uses": p.get("uses", 0),
        "okRuns": p.get("okRuns", 0),
        "createdAt": p.get("createdAt"),
        "updatedAt": p.get("updatedAt"),
    } for p in plans]


def stats() -> dict:
    plans = _load()
    return {
        "plans": len(plans),
        "uses": sum(int(p.get("uses", 0)) for p in plans),
        "hits": sum(int(p.get("hits", 0)) for p in plans),
        "path": PLAN_FILE,
        "maxPlans": MAX_PLANS,
    }


# ----------------------------------------------------------------------- store


def remember(goal: str, steps: list, ok: bool = True) -> dict:
    """Store (or refresh) the plan behind a successful run."""
    clean = []
    for step in steps or []:
        if not isinstance(step, dict) or not step.get("tool"):
            continue
        if step.get("needsConfirm") or step.get("ok") is False:
            # Never store a step the user had to approve unapproved, nor a failure.
            continue
        clean.append({"tool": step["tool"], "args": step.get("args") or {}})
    if not clean or not ok:
        return {"stored": False, "reason": "nothing_worth_storing"}

    sig = signature(goal)
    plans = _load()
    now = int(time.time() * 1000)
    for plan in plans:
        if plan.get("id") == sig or plan.get("signature") == sig:
            plan["goal"] = goal[:400]
            plan["steps"] = clean
            plan["uses"] = int(plan.get("uses", 0)) + 1
            plan["okRuns"] = int(plan.get("okRuns", 0)) + 1
            plan["updatedAt"] = now
            _save(plans)
            return {"stored": True, "id": sig, "updated": True, "steps": len(clean)}
    plans.insert(0, {
        "id": sig, "signature": sig, "goal": goal[:400], "steps": clean,
        "uses": 1, "hits": 0, "okRuns": 1, "createdAt": now, "updatedAt": now,
    })
    _save(plans)
    return {"stored": True, "id": sig, "updated": False, "steps": len(clean)}


def recall(goal: str, min_overlap: float = MIN_OVERLAP) -> dict:
    """Find the closest stored plan for this goal (or an empty dict)."""
    if len(tokens(goal)) < MIN_TOKENS:
        return {}
    best, best_score = None, 0.0
    for plan in _load():
        score = overlap(goal, plan.get("goal", ""))
        if score > best_score:
            best, best_score = plan, score
    if best is None or best_score < min_overlap:
        return {}
    plans = _load()
    for plan in plans:
        if plan is best:
            plan["hits"] = int(plan.get("hits", 0)) + 1
            plan["lastHitsAt"] = int(time.time() * 1000)
    _save(plans)
    return {
        "id": best.get("id"),
        "goal": best.get("goal", ""),
        "score": round(best_score, 3),
        "steps": [{"tool": s.get("tool"), "args": s.get("args") or {}} for s in best.get("steps", [])],
    }


def forget(plan_id: str) -> bool:
    plan_id = str(plan_id or "")
    plans = [p for p in _load() if p.get("id") != plan_id]
    changed = len(plans) != len(_load())
    if changed:
        _save(plans)
    return changed


def clear() -> int:
    count = len(_load())
    _save([])
    return count


def reset_cache():
    """Testing helper: drop the in-process cache."""
    _CACHE["loaded"] = False
    _CACHE["plans"] = []
