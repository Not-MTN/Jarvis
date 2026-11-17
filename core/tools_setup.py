"""
J.A.R.V.I.S. OS - First-time setup wizard
==========================================
Guided onboarding: enroll voice/face, connect Gmail/Vercel, configure API keys.

Setup steps are tracked in storage/setup.json. Each step has a status:
pending / in_progress / done / skipped.

Jarvis can:
  * Check setup status ("what's left to set up?")
  * Run a setup step ("enroll my voice", "connect Gmail")
  * Mark the wizard complete
"""

import os
import json
import time

from core.tool_registry import tool

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
STORAGE_DIR = os.path.join(ROOT_DIR, "storage")
SETUP_FILE = os.path.join(STORAGE_DIR, "setup.json")
_CACHE = None

# Canonical setup steps in order
SETUP_STEPS = [
    {"id": "ollama", "label": "Ollama (local AI)",
     "check": lambda: _check_ollama()},
    {"id": "biometrics_voice", "label": "Voice enrollment",
     "check": lambda: _check_biometrics("voice")},
    {"id": "biometrics_face", "label": "Face enrollment",
     "check": lambda: _check_biometrics("face")},
    {"id": "gmail", "label": "Gmail connection",
     "check": lambda: _check_connected("gmail")},
    {"id": "vercel", "label": "Vercel connection",
     "check": lambda: _check_connected("vercel")},
    {"id": "ai_keys", "label": "AI API keys (OpenRouter/Gemini/Groq)",
     "check": lambda: _check_ai_keys()},
]


def _ensure_dirs():
    os.makedirs(STORAGE_DIR, exist_ok=True)


def _load():
    global _CACHE
    if _CACHE is not None:
        return _CACHE
    try:
        with open(SETUP_FILE, "r", encoding="utf-8") as f:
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
        with open(SETUP_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
    except Exception:
        pass


def _check_ollama():
    try:
        import requests
        r = requests.get("http://127.0.0.1:11434/api/tags", timeout=3)
        return r.status_code == 200
    except Exception:
        return False


def _check_biometrics(kind):
    bio_dir = os.path.join(ROOT_DIR, "storage", "biometrics")
    if kind == "voice":
        return os.path.exists(os.path.join(bio_dir, "voiceprint.json"))
    if kind == "face":
        return os.path.exists(os.path.join(bio_dir, "face_embedding.json"))
    return False


def _check_connected(app):
    try:
        from core.server import load_ai_config
        cfg = load_ai_config()
        if app == "gmail":
            return bool(cfg.get("gmail_access_token"))
        if app == "vercel":
            return bool(cfg.get("vercel_token"))
    except Exception:
        pass
    return False


def _check_ai_keys():
    try:
        from core.server import load_ai_config
        cfg = load_ai_config()
        return bool(cfg.get("openai_api_key") or cfg.get("openrouter_api_key")
                    or cfg.get("gemini_api_key") or cfg.get("groq_api_key"))
    except Exception:
        return False


@tool(name="setup_status", category="setup", permission="safe",
      description="Check first-time setup progress.",
      parameters={"type": "object", "properties": {}})
def setup_status():
    data = _load()
    steps = []
    done = 0
    for step in SETUP_STEPS:
        sid = step["id"]
        stored = data.get(sid, {})
        status = stored.get("status", "done" if step["check"]() else "pending")
        if status == "done":
            done += 1
        steps.append({
            "id": sid,
            "label": step["label"],
            "status": status,
            "note": stored.get("note", ""),
        })
    total = len(SETUP_STEPS)
    return {"ok": True, "steps": steps, "done": done, "total": total,
            "percent": int(round(100 * done / total)) if total else 100,
            "message": "Setup %d%% complete, sir." % (int(round(100 * done / total)) if total else 100)}


@tool(name="setup_step", category="setup", permission="safe",
      description="Mark a setup step as done, in progress, or skipped.",
      parameters={"type": "object", "properties": {
          "step_id": {"type": "string", "description": "Setup step ID (ollama, biometrics_voice, biometrics_face, gmail, vercel, ai_keys)"},
          "status": {"type": "string", "description": "'done', 'in_progress', 'skipped', or 'pending'"},
          "note": {"type": "string", "description": "Optional note"}},
          "required": ["step_id", "status"]})
def setup_step(step_id, status, note=""):
    data = _load()
    data[step_id] = {
        "status": status,
        "note": note,
        "updated_at": time.time(),
    }
    _save(data)
    return {"ok": True, "step_id": step_id, "status": status,
            "message": "Setup step %s marked %s, sir." % (step_id, status)}


@tool(name="setup_wizard", category="setup", permission="safe",
      description="Run the full setup wizard check and return next steps.",
      parameters={"type": "object", "properties": {}})
def setup_wizard():
    result = setup_status()
    pending = [s for s in result["steps"] if s["status"] == "pending"]
    if not pending:
        result["message"] = "Setup is complete, sir. Jarvis is ready."
    else:
        result["message"] = "Next step: " + pending[0]["label"] + ", sir."
    return result
