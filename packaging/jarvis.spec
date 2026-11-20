# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller spec for the J.A.R.V.I.S. core (FastAPI server).

Built by `packaging/build_windows.ps1`:

    pyinstaller --clean --noconfirm packaging/jarvis.spec

Result: dist/jarvis-core/jarvis-core.exe  -> bundled as resources/jarvis-core
by electron-builder, and preferred by hud_app/main.js at runtime.

The Electron HUD is packaged separately; this binary serves the API on
http://127.0.0.1:17780 and the studio page on /.
"""

import os
import sys

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
sys.path.insert(0, ROOT)

# Everything the server imports lazily (inside functions) must be listed here,
# otherwise the frozen binary fails only once the user clicks that feature.
HIDDEN = [
    "uvicorn", "uvicorn.logging", "uvicorn.loops", "uvicorn.loops.auto",
    "uvicorn.protocols", "uvicorn.protocols.http", "uvicorn.protocols.http.auto",
    "uvicorn.protocols.websockets", "uvicorn.protocols.websockets.auto",
    "uvicorn.lifespan", "uvicorn.lifespan.on",
    "fastapi", "python_multipart", "starlette", "pydantic", "anyio", "httpx", "requests",
    "core.server", "core.verified_actions", "core.web_navigation", "core.desktop_intents", "core.agent_loop", "core.tool_registry", "core.tools_pc",
    "core.tools_web", "core.tools_browser", "core.vision", "core.wake_word",
    "core.daemons", "core.plan_memory", "core.tool_forge", "core.backup",
    "core.logging_utils", "core.memory_index", "core.focus_schedule",
    "core.diagnostics", "core.hybrid_mind", "core.brain", "core.voice",
    "core.planner_engine", "core.persons", "core.expressions", "core.notes_reminders",
    "core.paths", "core.metrics", "core.model_router", "core.tool_policy",
    "tools.os_tools", "tools.screen_tools",
]

# Optional heavy imports: include only if importable in the build environment.
OPTIONAL = ["playwright", "mss", "PIL", "PIL.ImageGrab", "sounddevice", "numpy",
            "faster_whisper", "psutil", "telethon", "pyttsx3", "kokoro"]

for module in OPTIONAL:
    try:
        __import__(module.split(".")[0])
        HIDDEN.append(module)
    except Exception:
        pass

datas = []
for extra in ("ruff.toml", "jarvis.ico"):
    path = os.path.join(ROOT, extra)
    if os.path.exists(path):
        datas.append((path, "."))

a = Analysis(
    [os.path.join(ROOT, "core", "server.py")],
    pathex=[ROOT],
    binaries=[],
    datas=datas,
    hiddenimports=HIDDEN,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["matplotlib", "pandas", "scipy", "tkinter", "PyQt5", "PySide6"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="jarvis-core",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,          # the server logs to storage\server_debug.log
    disable_windowed_traceback=False,
    icon=os.path.join(ROOT, "jarvis.ico"),
    version=os.path.join(SPECPATH, "version_info.txt"),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="jarvis-core",
)
