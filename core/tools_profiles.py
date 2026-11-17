"""
J.A.R.V.I.S. OS - Multi-profile support
=========================================
Multiple voice/face profiles for different users (family members, etc.).

Profiles are stored in storage/profiles.json. Each profile has:
  * id, name, voice_enrolled (bool), face_enrolled (bool)
  * voiceprint_path, face_embedding_path
  * preferences (language, voice, etc.)

Jarvis can:
  * List all profiles
  * Switch active profile
  * Create a new profile
  * Delete a profile
"""

import os
import json
import uuid
import time

from core.tool_registry import tool

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
STORAGE_DIR = os.path.join(ROOT_DIR, "storage")
PROFILES_FILE = os.path.join(STORAGE_DIR, "profiles.json")
ACTIVE_FILE = os.path.join(STORAGE_DIR, "active_profile.json")
_CACHE = None


def _ensure_dirs():
    os.makedirs(STORAGE_DIR, exist_ok=True)


def _load_profiles():
    global _CACHE
    if _CACHE is not None:
        return _CACHE
    try:
        with open(PROFILES_FILE, "r", encoding="utf-8") as f:
            _CACHE = json.load(f)
    except Exception:
        _CACHE = {}
    if not isinstance(_CACHE, dict):
        _CACHE = {}
    return _CACHE


def _save_profiles(data):
    global _CACHE
    _CACHE = data
    try:
        with open(PROFILES_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
    except Exception:
        pass


def _load_active():
    try:
        with open(ACTIVE_FILE, "r", encoding="utf-8") as f:
            return json.load(f).get("active_profile_id")
    except Exception:
        return None


def _save_active(pid):
    try:
        with open(ACTIVE_FILE, "w", encoding="utf-8") as f:
            json.dump({"active_profile_id": pid}, f, indent=2)
    except Exception:
        pass


@tool(name="profile_list", category="profiles", permission="safe",
      description="List all user profiles and the active one.",
      parameters={"type": "object", "properties": {}})
def profile_list():
    data = _load_profiles()
    active = _load_active()
    profiles = []
    for pid, prof in data.items():
        profiles.append({
            "profile_id": pid,
            "name": prof.get("name", "Unknown"),
            "voice_enrolled": prof.get("voice_enrolled", False),
            "face_enrolled": prof.get("face_enrolled", False),
            "active": pid == active,
            "created_at": prof.get("created_at", 0),
        })
    profiles.sort(key=lambda p: p["created_at"], reverse=True)
    return {"ok": True, "profiles": profiles, "active": active,
            "count": len(profiles), "message": "Profile list, sir."}


@tool(name="profile_switch", category="profiles", permission="safe",
      description="Switch the active user profile.",
      parameters={"type": "object", "properties": {
          "profile_id": {"type": "string", "description": "Profile ID to activate"}},
          "required": ["profile_id"]})
def profile_switch(profile_id):
    data = _load_profiles()
    if profile_id not in data:
        return {"ok": False, "error": "not_found", "message": "Profile not found."}
    _save_active(profile_id)
    name = data[profile_id].get("name", profile_id)
    return {"ok": True, "profile_id": profile_id, "name": name,
            "message": "Switched to profile %s, sir." % name}


@tool(name="profile_create", category="profiles", permission="safe",
      description="Create a new user profile.",
      parameters={"type": "object", "properties": {
          "name": {"type": "string", "description": "Profile name"}},
          "required": ["name"]})
def profile_create(name):
    data = _load_profiles()
    pid = "profile-" + uuid.uuid4().hex[:8]
    data[pid] = {
        "profile_id": pid,
        "name": name,
        "voice_enrolled": False,
        "face_enrolled": False,
        "voiceprint_path": None,
        "face_embedding_path": None,
        "preferences": {
            "language": "en",
            "voice": "default",
        },
        "created_at": time.time(),
    }
    _save_profiles(data)
    return {"ok": True, "profile_id": pid, "name": name,
            "message": "Profile %s created, sir." % name}


@tool(name="profile_delete", category="profiles", permission="confirm",
      confirm_hint="delete a user profile",
      description="Delete a user profile.",
      parameters={"type": "object", "properties": {
          "profile_id": {"type": "string", "description": "Profile ID to delete"}},
          "required": ["profile_id"]})
def profile_delete(profile_id):
    data = _load_profiles()
    if profile_id not in data:
        return {"ok": False, "error": "not_found", "message": "Profile not found."}
    name = data[profile_id].get("name", profile_id)
    del data[profile_id]
    _save_profiles(data)
    active = _load_active()
    if active == profile_id:
        _save_active(None)
    return {"ok": True, "profile_id": profile_id, "name": name,
            "message": "Profile %s deleted, sir." % name}


@tool(name="profile_enroll", category="profiles", permission="safe",
      description="Mark a profile as voice/face enrolled.",
      parameters={"type": "object", "properties": {
          "profile_id": {"type": "string", "description": "Profile ID"},
          "voice": {"type": "boolean", "description": "Voice enrolled"},
          "face": {"type": "boolean", "description": "Face enrolled"}},
          "required": ["profile_id"]})
def profile_enroll(profile_id, voice=False, face=False):
    data = _load_profiles()
    if profile_id not in data:
        return {"ok": False, "error": "not_found", "message": "Profile not found."}
    if voice:
        data[profile_id]["voice_enrolled"] = True
    if face:
        data[profile_id]["face_enrolled"] = True
    _save_profiles(data)
    return {"ok": True, "profile_id": profile_id,
            "voice_enrolled": data[profile_id]["voice_enrolled"],
            "face_enrolled": data[profile_id]["face_enrolled"],
            "message": "Profile enrollment updated, sir."}
