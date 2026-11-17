"""
Sample Jarvis Plugin: Notes
Quick note-taking plugin demonstrating auto-registration.
"""

import os
import json
import time

from core.tool_registry import tool

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
NOTES_DIR = os.path.join(ROOT_DIR, "creations", "notes")


def _ensure():
    os.makedirs(NOTES_DIR, exist_ok=True)


@tool(name="notes_write", category="plugin", permission="safe",
      description="Write a quick note (sample plugin).",
      parameters={"type": "object", "properties": {
          "title": {"type": "string", "description": "Note title"},
          "content": {"type": "string", "description": "Note content"}},
          "required": ["title", "content"]})
def notes_write(title, content):
    _ensure()
    path = os.path.join(NOTES_DIR, title.replace(" ", "_") + ".json")
    data = {"title": title, "content": content, "created_at": time.time()}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    return {"ok": True, "path": path, "message": "Note saved, sir."}


@tool(name="notes_list", category="plugin", permission="safe",
      description="List all notes (sample plugin).",
      parameters={"type": "object", "properties": {}})
def notes_list():
    _ensure()
    notes = []
    for fn in os.listdir(NOTES_DIR):
        if fn.endswith(".json"):
            try:
                with open(os.path.join(NOTES_DIR, fn), "r", encoding="utf-8") as f:
                    d = json.load(f)
                notes.append(d)
            except Exception:
                continue
    notes.sort(key=lambda n: n.get("created_at", 0), reverse=True)
    return {"ok": True, "notes": notes, "count": len(notes),
            "message": "%d note(s), sir." % len(notes)}
