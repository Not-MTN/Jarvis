@echo off
title J.A.R.V.I.S. // Bootloader & Dependency Sync
echo [1/3] Stopping previous Jarvis processes...
taskkill /F /T /IM electron.exe >nul 2>&1
taskkill /F /T /IM pythonw.exe >nul 2>&1
taskkill /F /T /IM python.exe >nul 2>&1

echo [2/3] Verifying Telethon MTProto library...
if exist "C:\Jarvis\venv\Scripts\python.exe" (
    "C:\Jarvis\venv\Scripts\python.exe" -m pip install telethon --quiet
    start "" "C:\Jarvis\venv\Scripts\pythonw.exe" "C:\Jarvis\core\server.py"
    start "" "C:\Jarvis\venv\Scripts\pythonw.exe" "C:\Jarvis\services\spotify\spotify_daemon.py"
) else (
    python -m pip install telethon --quiet
    start "" pythonw "C:\Jarvis\core\server.py"
    start "" pythonw "C:\Jarvis\services\spotify\spotify_daemon.py"
)

echo [3/3] Launching J.A.R.V.I.S. HUD & Master Control Center...
timeout /t 2 /nobreak >nul
cd /d "C:\Jarvis\hud_app"
if exist "C:\Jarvis\hud_app\node_modules\electron\dist\electron.exe" (
    start "" "C:\Jarvis\hud_app\node_modules\electron\dist\electron.exe" "C:\Jarvis\hud_app" --control-center
) else (
    start "" cmd /c "npm start -- --control-center"
)