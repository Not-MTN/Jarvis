"""
J.A.R.V.I.S. OS - portable path resolver (v19.5)
================================================
Centralises every storage/creations path behind JARVIS_HOME.

Setting JARVIS_HOME (e.g. ``--portable data`` or ``set JARVIS_HOME=D:\\JarvisStick\\data``)
moves *all* persistent data: api_token.txt, audit.log, plan_memory, metrics, etc.
When unset the classic layout is used: ``C:\\Jarvis`` when it exists, otherwise
the repository root (``.. / storage``).

Design
------
* One module, no scattered ``os.environ`` checks.
* All helpers read the env-var *live* so tests can ``monkeypatch.setenv``
  and then reload callers, or call ``refresh()``.
* Back-compat: legacy callers that imported ``core.server.STORAGE_DIR`` keep working;
  they import the constant that is kept in sync via ``get_*`` functions.
"""
import os

_PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

def _jarvis_home() -> str:
    env = os.environ.get("JARVIS_HOME") or os.environ.get("JARVIS_PORTABLE_HOME") or ""
    env = env.strip()
    if env:
        return os.path.abspath(env)
    if os.path.isdir(r"C:\Jarvis"):
        return r"C:\Jarvis"
    return _PROJECT_ROOT

def get_base_dir() -> str:
    return _jarvis_home()

def get_storage_dir() -> str:
    return os.path.join(_jarvis_home(), "storage")

def get_creations_dir() -> str:
    return os.path.join(_jarvis_home(), "creations")

def get_backup_dir() -> str:
    return os.path.join(get_storage_dir(), "backups")

def get_capture_dir() -> str:
    return os.path.join(get_storage_dir(), "captures")

def get_tts_cache_dir() -> str:
    return os.path.join(get_storage_dir(), "tts_cache")

def get_tg_media_dir() -> str:
    return os.path.join(get_storage_dir(), "tg_media")

# Convenience: ensure dirs exist
def ensure_dirs():
    for d in (get_storage_dir(), get_tts_cache_dir(), get_creations_dir(), get_backup_dir(), get_capture_dir(), get_tg_media_dir()):
        try:
            os.makedirs(d, exist_ok=True)
        except Exception:
            pass

# Legacy constants (computed at import, refreshed on demand)
BASE_DIR = get_base_dir()
STORAGE_DIR = get_storage_dir()
CREATIONS_DIR = get_creations_dir()
BACKUP_DIR = get_backup_dir()
CAPTURE_DIR = get_capture_dir()
TTS_CACHE_DIR = get_tts_cache_dir()

def refresh():
    """Recompute legacy constants after JARVIS_HOME changes (used in tests)."""
    global BASE_DIR, STORAGE_DIR, CREATIONS_DIR, BACKUP_DIR, CAPTURE_DIR, TTS_CACHE_DIR
    BASE_DIR = get_base_dir()
    STORAGE_DIR = get_storage_dir()
    CREATIONS_DIR = get_creations_dir()
    BACKUP_DIR = get_backup_dir()
    CAPTURE_DIR = get_capture_dir()
    TTS_CACHE_DIR = get_tts_cache_dir()
    return {
        "BASE_DIR": BASE_DIR,
        "STORAGE_DIR": STORAGE_DIR,
        "CREATIONS_DIR": CREATIONS_DIR,
        "BACKUP_DIR": BACKUP_DIR,
        "CAPTURE_DIR": CAPTURE_DIR,
        "TTS_CACHE_DIR": TTS_CACHE_DIR,
    }
