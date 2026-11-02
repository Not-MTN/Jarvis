"""
J.A.R.V.I.S. OS - storage backups
=================================
Creates and restores timestamped ZIP archives of the *safe* part of `storage\\`:
memory graph, focus stats, telegram thread cache, UI settings, bot state and the
schedules. Secrets (`ai_config.json`, `api_token.txt`, the Telethon session file)
are deliberately excluded so a backup can be moved or shared without leaking keys
unless the caller explicitly opts in.
"""

import os
import io
import json
import time
import shutil
import zipfile

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
STORAGE_DIR = os.path.join(ROOT_DIR, "storage")
BACKUP_DIR = os.path.join(STORAGE_DIR, "backups")

SAFE_FILES = (
    "neural_memory.json",
    "focus_stats.json",
    "focus_session.json",
    "telegram_threads.json",
    "ui_settings.json",
    "bot_state.json",
    "briefing.json",
    "focus_schedule.json",
)
SENSITIVE_FILES = ("ai_config.json", "api_token.txt")
SESSION_SUFFIXES = (".session", ".session-journal")

MAX_BACKUPS = 10


def _safe_name(name: str) -> bool:
    base = os.path.basename(name)
    return base == name and not name.startswith(".")


def create_backup(include_secrets: bool = False, note: str = "") -> dict:
    os.makedirs(BACKUP_DIR, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    path = os.path.join(BACKUP_DIR, "jarvis-storage-%s.zip" % stamp)
    included = []
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in SAFE_FILES:
            src = os.path.join(STORAGE_DIR, name)
            if os.path.isfile(src):
                archive.write(src, arcname=name)
                included.append(name)
        if include_secrets:
            for name in SENSITIVE_FILES:
                src = os.path.join(STORAGE_DIR, name)
                if os.path.isfile(src):
                    archive.write(src, arcname=name)
                    included.append(name)
            for entry in os.listdir(STORAGE_DIR):
                if entry.endswith(SESSION_SUFFIXES):
                    archive.write(os.path.join(STORAGE_DIR, entry), arcname=entry)
                    included.append(entry)
        manifest = {"createdAt": int(time.time() * 1000), "note": note,
                    "files": included, "secrets": bool(include_secrets)}
        archive.writestr("manifest.json", json.dumps(manifest, indent=2))
    prune_backups()
    return {"ok": True, "path": path, "bytes": os.path.getsize(path),
            "files": included, "secrets": bool(include_secrets)}


def list_backups() -> list:
    out = []
    try:
        names = sorted(os.listdir(BACKUP_DIR), reverse=True)
    except Exception:
        return out
    for name in names:
        if not name.endswith(".zip"):
            continue
        full = os.path.join(BACKUP_DIR, name)
        try:
            stat = os.stat(full)
        except Exception:
            continue
        out.append({"name": name, "bytes": stat.st_size,
                    "createdAt": int(stat.st_mtime * 1000)})
    return out


def prune_backups(keep: int = MAX_BACKUPS):
    files = [b for b in list_backups()]
    for entry in files[keep:]:
        try:
            os.remove(os.path.join(BACKUP_DIR, entry["name"]))
        except Exception:
            pass


def restore_backup(name: str, include_secrets: bool = False) -> dict:
    if not _safe_name(name) or not name.endswith(".zip"):
        return {"ok": False, "error": "invalid backup name"}
    path = os.path.join(BACKUP_DIR, name)
    if not os.path.isfile(path):
        return {"ok": False, "error": "backup not found"}
    restored = []
    skipped = []
    try:
        with zipfile.ZipFile(path) as archive:
            for member in archive.namelist():
                if not _safe_name(member):
                    skipped.append(member)
                    continue
                if member == "manifest.json":
                    continue
                allowed = member in SAFE_FILES or (include_secrets and
                                                   (member in SENSITIVE_FILES or member.endswith(SESSION_SUFFIXES)))
                if not allowed:
                    skipped.append(member)
                    continue
                target = os.path.join(STORAGE_DIR, member)
                os.makedirs(os.path.dirname(target), exist_ok=True)
                with archive.open(member) as src, open(target, "wb") as dst:
                    shutil.copyfileobj(src, dst)
                restored.append(member)
    except Exception as e:
        return {"ok": False, "error": str(e), "restored": restored}
    return {"ok": True, "restored": restored, "skipped": skipped}


def maybe_auto_backup(min_hours=24) -> dict:
    """Create at most one automatic backup per `min_hours`."""
    backups = list_backups()
    if backups:
        newest = backups[0]["createdAt"] / 1000.0
        if time.time() - newest < min_hours * 3600:
            return {"ok": True, "skipped": True, "reason": "recent backup exists"}
    result = create_backup(include_secrets=False, note="automatic")
    return result
