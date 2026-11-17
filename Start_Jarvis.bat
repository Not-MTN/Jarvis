@echo off
setlocal
title J.A.R.V.I.S. // Bootloader & Dependency Sync

rem Portable launcher: resolve every path from this script's own folder.
set "JARVIS_ROOT=%~dp0"
set "JARVIS_HOME=%JARVIS_ROOT%"
set "JARVIS_VENV=%JARVIS_ROOT%venv"
if exist "%JARVIS_ROOT%.venv\Scripts\python.exe" set "JARVIS_VENV=%JARVIS_ROOT%.venv"
set "JARVIS_PY=%JARVIS_VENV%\Scripts\python.exe"
if not exist "%JARVIS_PY%" set "JARVIS_PY=python"
set "JARVIS_PYW=%JARVIS_VENV%\Scripts\pythonw.exe"
if not exist "%JARVIS_PYW%" set "JARVIS_PYW=pythonw"

echo [1/4] Checking for already-running Jarvis components...
rem Jarvis core, HUD and Spotify daemon each use their own single-instance lock.
rem Never kill every Python or Electron process: other applications may use them.

echo [2/4] Running boot doctor (self-check)...
"%JARVIS_PY%" "%JARVIS_ROOT%doctor.py" --quiet --fast
if errorlevel 1 (
    if not exist "%JARVIS_ROOT%storage" mkdir "%JARVIS_ROOT%storage"
    echo      [!] Doctor found issues - writing "%JARVIS_ROOT%storage\doctor_last.json"
    "%JARVIS_PY%" "%JARVIS_ROOT%doctor.py" --json --fast > "%JARVIS_ROOT%storage\doctor_last.json" 2>nul
    echo      [!] Run "%JARVIS_PY%" "%JARVIS_ROOT%doctor.py" to see the full report.
)

echo [3/4] Verifying Telethon MTProto library...
"%JARVIS_PY%" -m pip install telethon --quiet

echo [3/5] Starting Ollama brain in background (if installed)...
where ollama >nul 2>&1
if not errorlevel 1 (
    start "" ollama serve
    timeout /t 2 /nobreak >nul
) else (
    echo      [!] Ollama not found on PATH - Jarvis will fall back to cloud models / rule planner.
)

start "" "%JARVIS_PYW%" "%JARVIS_ROOT%core\server.py"
start "" "%JARVIS_PYW%" "%JARVIS_ROOT%services\spotify\spotify_daemon.py"

echo [4/4] Launching J.A.R.V.I.S. HUD & Master Control Center...
timeout /t 2 /nobreak >nul
cd /d "%JARVIS_ROOT%hud_app"
if exist "%JARVIS_ROOT%hud_app\node_modules\electron\dist\electron.exe" (
    start "" "%JARVIS_ROOT%hud_app\node_modules\electron\dist\electron.exe" "%JARVIS_ROOT%hud_app" --control-center
) else (
    start "" cmd /c "npm start -- --control-center"
)
endlocal
