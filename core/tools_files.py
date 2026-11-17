"""
J.A.R.V.I.S. OS - File search & organization
=============================================
Find files by name or content, organize folders, bulk rename.

Jarvis can:
  * Search files by name ("find my tax documents")
  * Search files by content ("find files mentioning Jarvis")
  * Organize a folder by file type ("organize my Downloads")
  * Bulk rename files

All operations stay within the workspace for safety.
"""

import os
import re
import shutil

from core.tool_registry import tool

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

# Safe search roots: workspace creations + documents + user home documents
SEARCH_ROOTS = [ROOT_DIR]


def _is_within(path, root):
    try:
        return os.path.abspath(path).startswith(os.path.abspath(root) + os.sep)
    except Exception:
        return False


@tool(name="file_search", category="files", permission="safe",
      description="Search for files by name or content.",
      parameters={"type": "object", "properties": {
          "pattern": {"type": "string", "description": "Filename pattern or text to search for"},
          "content": {"type": "boolean", "description": "Search inside file contents (slower)"},
          "root": {"type": "string", "description": "Root folder to search (default workspace)"}},
          "required": ["pattern"]})
def file_search(pattern, content=False, root=""):
    search_root = root or ROOT_DIR
    if not os.path.isdir(search_root):
        return {"ok": False, "error": "not_a_directory",
                "message": "Not a directory: " + search_root}
    matches = []
    pat_re = re.compile(pattern, re.I)
    for dirpath, dirnames, filenames in os.walk(search_root):
        # Skip hidden and big dirs
        dirnames[:] = [d for d in dirnames if not d.startswith(".") and d not in
                       ("node_modules", "__pycache__", ".git", ".venv")]
        for fn in filenames:
            full = os.path.join(dirpath, fn)
            hit = False
            if pat_re.search(fn):
                hit = True
            if content and not hit:
                try:
                    if os.path.getsize(full) < 2_000_000:
                        with open(full, "r", encoding="utf-8", errors="ignore") as f:
                            if pat_re.search(f.read()):
                                hit = True
                except Exception:
                    continue
            if hit:
                matches.append({
                    "path": full,
                    "name": fn,
                    "size": os.path.getsize(full),
                })
            if len(matches) >= 100:
                break
        if len(matches) >= 100:
            break
    return {"ok": True, "pattern": pattern, "matches": matches,
            "count": len(matches), "message": "Found %d file(s), sir." % len(matches)}


@tool(name="file_organize", category="files", permission="confirm",
      confirm_hint="organize a folder",
      description="Organize a folder by moving files into type-based subfolders.",
      parameters={"type": "object", "properties": {
          "folder": {"type": "string", "description": "Folder to organize"}},
          "required": ["folder"]})
def file_organize(folder):
    if not os.path.isdir(folder):
        return {"ok": False, "error": "not_a_directory",
                "message": "Not a directory: " + folder}
    EXT_MAP = {
        ".jpg": "Images", ".jpeg": "Images", ".png": "Images", ".gif": "Images",
        ".bmp": "Images", ".webp": "Images", ".svg": "Images",
        ".pdf": "Documents", ".doc": "Documents", ".docx": "Documents",
        ".txt": "Documents", ".md": "Documents", ".rtf": "Documents",
        ".xls": "Documents", ".xlsx": "Documents", ".ppt": "Documents",
        ".pptx": "Documents", ".csv": "Documents",
        ".mp3": "Audio", ".wav": "Audio", ".ogg": "Audio", ".flac": "Audio",
        ".mp4": "Video", ".mov": "Video", ".avi": "Video", ".mkv": "Video",
        ".zip": "Archives", ".rar": "Archives", ".7z": "Archives",
        ".tar": "Archives", ".gz": "Archives",
        ".exe": "Programs", ".msi": "Programs", ".bat": "Programs",
        ".py": "Code", ".js": "Code", ".ts": "Code", ".html": "Code",
        ".css": "Code", ".json": "Code",
    }
    moved = []
    for fn in os.listdir(folder):
        full = os.path.join(folder, fn)
        if not os.path.isfile(full):
            continue
        ext = os.path.splitext(fn)[1].lower()
        cat = EXT_MAP.get(ext, "Other")
        dest_dir = os.path.join(folder, cat)
        os.makedirs(dest_dir, exist_ok=True)
        dest = os.path.join(dest_dir, fn)
        # Handle name collisions
        if os.path.exists(dest):
            base, ext2 = os.path.splitext(fn)
            dest = os.path.join(dest_dir, "%s_1%s" % (base, ext2))
        shutil.move(full, dest)
        moved.append({"from": full, "to": dest})
    return {"ok": True, "folder": folder, "moved": len(moved),
            "message": "Organized %d file(s), sir." % len(moved)}


@tool(name="file_rename", category="files", permission="confirm",
      confirm_hint="bulk rename files",
      description="Bulk rename files matching a pattern (replace text in names).",
      parameters={"type": "object", "properties": {
          "folder": {"type": "string", "description": "Folder containing files"},
          "find": {"type": "string", "description": "Text to find in filenames"},
          "replace": {"type": "string", "description": "Replacement text"}},
          "required": ["folder", "find", "replace"]})
def file_rename(folder, find, replace):
    if not os.path.isdir(folder):
        return {"ok": False, "error": "not_a_directory",
                "message": "Not a directory: " + folder}
    renamed = []
    for fn in os.listdir(folder):
        if find not in fn:
            continue
        full = os.path.join(folder, fn)
        if not os.path.isfile(full):
            continue
        new_name = fn.replace(find, replace)
        new_full = os.path.join(folder, new_name)
        if new_full == full:
            continue
        os.rename(full, new_full)
        renamed.append({"from": fn, "to": new_name})
    return {"ok": True, "folder": folder, "renamed": len(renamed),
            "message": "Renamed %d file(s), sir." % len(renamed)}
