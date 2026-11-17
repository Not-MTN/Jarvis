"""
J.A.R.V.I.S. OS - Settings
==========================
Read/write AI config, biometric enrollment, smart home tokens, and system preferences.

Endpoints:
  GET    /api/settings         - full settings snapshot
  GET    /api/settings/{key}   - single setting
  POST   /api/settings/{key}   - set a setting
  POST   /api/settings/reset   - reset to defaults
"""

import os
import json
import time

from core.tool_registry import tool

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
STORAGE_DIR = os.path.join(ROOT_DIR, "storage")
SETTINGS_FILE = os.path.join(STORAGE_DIR, "user_settings.json")
_CACHE = None

DEFAULTS = {
    "theme": "stark_cyan",
    "hud_opacity": 0.95,
    "hud_compact": False,
    "hud_visible": True,
    "conversation_mode": False,
    "security_locked": False,
    "always_on_top": False,
    "voice_sensitivity": 0.5,
    "tts_rate": 1.0,
    "language": "en-GB",
    "auto_ollama": True,
    "adaptive_polling": True,
    "max_retries": 2,
}


def _ensure_dirs():
    os.makedirs(STORAGE_DIR, exist_ok=True)


def _load():
    global _CACHE
    if _CACHE is not None:
        return _CACHE
    data = dict(DEFAULTS)
    try:
        with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
            loaded = json.load(f)
        if isinstance(loaded, dict):
            data.update(loaded)
    except Exception:
        pass
    _CACHE = data
    return data


def _save(data):
    global _CACHE
    _CACHE = data
    _ensure_dirs()
    try:
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
    except Exception:
        pass


@tool(name="settings_get", category="settings", permission="safe",
      description="Get all Jarvis settings.",
      parameters={"type": "object", "properties": {}})
def settings_get():
    return {"ok": True, "settings": _load(), "message": "Settings, sir."}


@tool(name="settings_get_key", category="settings", permission="safe",
      description="Get a single setting value.",
      parameters={"type": "object", "properties": {
          "key": {"type": "string", "description": "Setting key"}},
          "required": ["key"]})
def settings_get_key(key):
    data = _load()
    return {"ok": True, "key": key, "value": data.get(key),
            "message": "Setting %s is %s, sir." % (key, data.get(key))}


@tool(name="settings_set_key", category="settings", permission="safe",
      description="Set a single setting value.",
      parameters={"type": "object", "properties": {
          "key": {"type": "string", "description": "Setting key"},
          "value": {"type": "string", "description": "Setting value"}},
          "required": ["key", "value"]})
def settings_set_key(key, value):
    data = _load()
    data[key] = value
    _save(data)
    return {"ok": True, "key": key, "value": value,
            "message": "Setting %s updated, sir." % key}


@tool(name="settings_reset", category="settings", permission="confirm",
      confirm_hint="reset all settings to defaults",
      description="Reset all settings to factory defaults.",
      parameters={"type": "object", "properties": {}})
def settings_reset():
    global _CACHE
    _CACHE = dict(DEFAULTS)
    _save(_CACHE)
    return {"ok": True, "settings": _CACHE,
            "message": "Settings reset to defaults, sir."}
