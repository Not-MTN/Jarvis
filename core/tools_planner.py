"""
J.A.R.V.I.S. OS - Multi-step planning
======================================
Break complex goals into ordered steps, track progress, and resume.

Plans are stored in storage/plans.json. Each plan has an ordered list of
steps with status: pending / in_progress / done / failed.

Jarvis can:
  * Create a plan ("plan a trip to Tokyo", "research and write a report")
  * Execute the next step of a plan
  * List all plans and their progress
  * Mark steps/plans complete or failed
"""

import os
import json
import time
import uuid

from core.tool_registry import tool

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
STORAGE_DIR = os.path.join(ROOT_DIR, "storage")
PLANS_FILE = os.path.join(STORAGE_DIR, "plans.json")
_CACHE = None


def _ensure_dirs():
    os.makedirs(STORAGE_DIR, exist_ok=True)


def _load():
    global _CACHE
    if _CACHE is not None:
        return _CACHE
    try:
        with open(PLANS_FILE, "r", encoding="utf-8") as f:
            _CACHE = json.load(f)
    except Exception:
        _CACHE = {}
    if not isinstance(_CACHE, dict):
        _CACHE = {}
    return _CACHE


def _save(data):
    global _CACHE
    _CACHE = data
    try:
        with open(PLANS_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
    except Exception:
        pass


def _progress(steps):
    if not steps:
        return 0
    done = sum(1 for s in steps if s.get("status") == "done")
    return int(round(100 * done / len(steps)))


@tool(name="plan_create", category="planner", permission="safe",
      description="Create a multi-step plan for a complex goal.",
      parameters={"type": "object", "properties": {
          "goal": {"type": "string", "description": "The overall goal"},
          "steps": {"type": "array", "items": {"type": "string"},
                    "description": "Ordered list of steps"}},
          "required": ["goal", "steps"]})
def plan_create(goal, steps):
    _ensure_dirs()
    data = _load()
    plan_id = "plan-" + uuid.uuid4().hex[:8]
    plan = {
        "plan_id": plan_id,
        "goal": goal,
        "steps": [{"step_id": "step-%d" % i, "title": s,
                   "status": "pending", "result": None,
                   "created_at": time.time()} for i, s in enumerate(steps)],
        "status": "active",
        "created_at": time.time(),
        "updated_at": time.time(),
    }
    data[plan_id] = plan
    _save(data)
    return {"ok": True, "plan_id": plan_id, "goal": goal,
            "steps": len(steps), "progress": 0,
            "message": "Plan created, sir. %d steps." % len(steps)}


@tool(name="plan_next", category="planner", permission="safe",
      description="Get the next pending step of a plan (does not execute it).",
      parameters={"type": "object", "properties": {
          "plan_id": {"type": "string", "description": "Plan ID"}},
          "required": ["plan_id"]})
def plan_next(plan_id):
    data = _load()
    plan = data.get(plan_id)
    if not plan:
        return {"ok": False, "error": "not_found", "message": "Plan not found."}
    for s in plan["steps"]:
        if s["status"] == "pending":
            s["status"] = "in_progress"
            plan["updated_at"] = time.time()
            _save(data)
            return {"ok": True, "plan_id": plan_id, "step": s,
                    "progress": _progress(plan["steps"]),
                    "message": "Next step: " + s["title"]}
    return {"ok": True, "plan_id": plan_id, "step": None,
            "progress": 100, "message": "All steps complete, sir."}


@tool(name="plan_step_result", category="planner", permission="safe",
      description="Record the result of a plan step (done or failed).",
      parameters={"type": "object", "properties": {
          "plan_id": {"type": "string", "description": "Plan ID"},
          "step_id": {"type": "string", "description": "Step ID"},
          "status": {"type": "string", "description": "'done' or 'failed'"},
          "result": {"type": "string", "description": "Result text or error message"}},
          "required": ["plan_id", "step_id", "status"]})
def plan_step_result(plan_id, step_id, status, result=""):
    data = _load()
    plan = data.get(plan_id)
    if not plan:
        return {"ok": False, "error": "not_found", "message": "Plan not found."}
    for s in plan["steps"]:
        if s["step_id"] == step_id:
            s["status"] = status
            s["result"] = result
            s["completed_at"] = time.time()
            plan["updated_at"] = time.time()
            # Auto-complete plan if all steps done
            if all(x["status"] == "done" for x in plan["steps"]):
                plan["status"] = "completed"
            elif any(x["status"] == "failed" for x in plan["steps"]):
                plan["status"] = "partially_completed"
            _save(data)
            return {"ok": True, "plan_id": plan_id, "step": s,
                    "progress": _progress(plan["steps"]),
                    "message": "Step recorded, sir."}
    return {"ok": False, "error": "step_not_found", "message": "Step not found in plan."}


@tool(name="plan_list", category="planner", permission="safe",
      description="List all plans with progress.",
      parameters={"type": "object", "properties": {}})
def plan_list():
    data = _load()
    plans = []
    for pid, plan in data.items():
        plans.append({
            "plan_id": pid,
            "goal": plan.get("goal", ""),
            "status": plan.get("status", "active"),
            "steps": len(plan.get("steps", [])),
            "progress": _progress(plan.get("steps", [])),
            "created_at": plan.get("created_at", 0),
        })
    plans.sort(key=lambda p: p["created_at"], reverse=True)
    return {"ok": True, "plans": plans, "count": len(plans)}


@tool(name="plan_complete", category="planner", permission="safe",
      description="Mark a plan as completed or abandoned.",
      parameters={"type": "object", "properties": {
          "plan_id": {"type": "string", "description": "Plan ID"},
          "status": {"type": "string", "description": "'completed' or 'abandoned'"}},
          "required": ["plan_id", "status"]})
def plan_complete(plan_id, status):
    data = _load()
    plan = data.get(plan_id)
    if not plan:
        return {"ok": False, "error": "not_found", "message": "Plan not found."}
    plan["status"] = status
    plan["updated_at"] = time.time()
    _save(data)
    return {"ok": True, "plan_id": plan_id, "status": status,
            "message": "Plan marked " + status + ", sir."}
