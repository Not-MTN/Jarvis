"""
J.A.R.V.I.S. OS - Conversation Memory
======================================
Persist chat history across sessions. Stores user messages and Jarvis
responses so Jarvis remembers past conversations.

Endpoints:
  GET    /api/memory/history   - get conversation history
  POST   /api/memory/add       - add a turn (user + assistant)
  DELETE /api/memory/clear     - clear all history
"""

import os
import json
import time

from core.tool_registry import tool

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
STORAGE_DIR = os.path.join(ROOT_DIR, "storage")
MEMORY_FILE = os.path.join(STORAGE_DIR, "conversation_memory.json")
_MAX_TURNS = 200
_CACHE = None


def _ensure_dirs():
    os.makedirs(STORAGE_DIR, exist_ok=True)


def _load():
    global _CACHE
    if _CACHE is not None:
        return _CACHE
    try:
        with open(MEMORY_FILE, "r", encoding="utf-8") as f:
            _CACHE = json.load(f)
    except Exception:
        _CACHE = []
    if not isinstance(_CACHE, list):
        _CACHE = []
    return _CACHE


def _save(data):
    global _CACHE
    _CACHE = data
    _ensure_dirs()
    try:
        with open(MEMORY_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
    except Exception:
        pass


@tool(name="memory_history", category="memory", permission="safe",
      description="Get conversation history.",
      parameters={"type": "object", "properties": {
          "limit": {"type": "integer", "description": "Max recent turns (default 50)"}},
          "required": []})
def memory_history(limit=50):
    data = _load()
    recent = list(reversed(data[-int(limit):]))
    return {"ok": True, "history": recent, "count": len(data),
            "message": "Conversation history, sir."}


@tool(name="memory_add", category="memory", permission="safe",
      description="Add a conversation turn.",
      parameters={"type": "object", "properties": {
          "user": {"type": "string", "description": "User message"},
          "assistant": {"type": "string", "description": "Jarvis response"}},
          "required": ["user", "assistant"]})
def memory_add(user, assistant):
    data = _load()
    data.append({
        "user": user,
        "assistant": assistant,
        "timestamp": time.time(),
    })
    if len(data) > _MAX_TURNS:
        data = data[-_MAX_TURNS:]
    _save(data)
    return {"ok": True, "count": len(data),
            "message": "Conversation remembered, sir."}


@tool(name="memory_clear", category="memory", permission="confirm",
      confirm_hint="clear all conversation history",
      description="Clear all conversation memory.",
      parameters={"type": "object", "properties": {}})
def memory_clear():
    global _CACHE
    _CACHE = []
    _save([])
    return {"ok": True, "message": "Conversation memory cleared, sir."}
