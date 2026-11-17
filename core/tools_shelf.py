"""
J.A.R.V.I.S. OS - File shelf
=============================
Drag-and-drop file storage. Files land in creations/shelf/ and can be
listed, downloaded, deleted, or sent to the document Q&A pipeline.

Endpoints:
  POST   /api/shelf/upload     - upload one or more files (multipart)
  GET    /api/shelf/list       - list shelf files
  DELETE /api/shelf/delete/{name} - delete a shelf file
  POST   /api/shelf/ingest     - ingest a shelf file into document memory
"""

import os
import json
import time

from core.tool_registry import tool

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SHELF_DIR = os.path.join(ROOT_DIR, "creations", "shelf")
SHELF_INDEX = os.path.join(SHELF_DIR, "_index.json")


def _ensure_dirs():
    os.makedirs(SHELF_DIR, exist_ok=True)


def _load_index():
    try:
        with open(SHELF_INDEX, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _save_index(index):
    try:
        with open(SHELF_INDEX, "w", encoding="utf-8") as f:
            json.dump(index, f, indent=2)
    except Exception:
        pass


@tool(name="shelf_list", category="shelf", permission="safe",
      description="List files on the Jarvis shelf.",
      parameters={"type": "object", "properties": {}})
def shelf_list():
    _ensure_dirs()
    index = _load_index()
    files = []
    for name, meta in index.items():
        path = os.path.join(SHELF_DIR, name)
        if os.path.exists(path):
            files.append({
                "name": name,
                "size": os.path.getsize(path),
                "uploaded_at": meta.get("uploaded_at", 0),
                "ingested": meta.get("ingested", False),
            })
    files.sort(key=lambda f: f["uploaded_at"], reverse=True)
    return {"ok": True, "files": files, "count": len(files),
            "message": "Shelf listing, sir."}


@tool(name="shelf_upload_url", category="shelf", permission="safe",
      description="Get the shelf upload endpoint URL for the frontend.",
      parameters={"type": "object", "properties": {}})
def shelf_upload_url():
    return {"ok": True, "url": "/api/shelf/upload",
            "message": "Shelf upload endpoint, sir."}


@tool(name="shelf_delete", category="shelf", permission="confirm",
      confirm_hint="delete a shelf file",
      description="Delete a file from the Jarvis shelf.",
      parameters={"type": "object", "properties": {
          "name": {"type": "string", "description": "Filename to delete"}},
          "required": ["name"]})
def shelf_delete(name):
    _ensure_dirs()
    path = os.path.join(SHELF_DIR, name)
    if not os.path.exists(path):
        return {"ok": False, "error": "not_found", "message": "File not on shelf: " + name}
    index = _load_index()
    os.remove(path)
    index.pop(name, None)
    _save_index(index)
    return {"ok": True, "name": name,
            "message": "Removed %s from the shelf, sir." % name}


@tool(name="shelf_ingest", category="shelf", permission="confirm",
      confirm_hint="ingest a shelf file into Jarvis memory",
      description="Ingest a shelf file into Jarvis document memory (RAG).",
      parameters={"type": "object", "properties": {
          "name": {"type": "string", "description": "Filename on the shelf"},
          "label": {"type": "string", "description": "Human-readable label"}},
          "required": ["name"]})
def shelf_ingest(name, label=""):
    from core import tools_docs
    _ensure_dirs()
    path = os.path.join(SHELF_DIR, name)
    if not os.path.exists(path):
        return {"ok": False, "error": "not_found", "message": "File not on shelf: " + name}
    result = tools_docs.document_ingest(file_path=path, label=label or name)
    if result.get("ok"):
        index = _load_index()
        index[name] = index.get(name, {})
        index[name]["ingested"] = True
        index[name]["ingested_at"] = time.time()
        _save_index(index)
    return result
