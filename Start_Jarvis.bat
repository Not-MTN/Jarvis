@echo off
setlocal
title J.A.R.V.I.S. // Startup
set "JARVIS_ROOT=%~dp0"
set "JARVIS_HOME=%JARVIS_ROOT%"
cd /d "%JARVIS_ROOT%"
set "JARVIS_VENV=%JARVIS_ROOT%venv"
if exist "%JARVIS_ROOT%.venv\Scripts\python.exe" set "JARVIS_VENV=%JARVIS_ROOT%.venv"
if /i "%~1"=="--setup" goto setup
:launch
set "JARVIS_PY=%JARVIS_VENV%\Scripts\python.exe"
if not exist "%JARVIS_PY%" set "JARVIS_PY=python"
set "JARVIS_PYW=%JARVIS_VENV%\Scripts\pythonw.exe"
if not exist "%JARVIS_PYW%" set "JARVIS_PYW=%JARVIS_PY%"
"%JARVIS_PY%" -c "import fastapi, uvicorn, requests, numpy, psutil" >nul 2>&1
if errorlevel 1 goto setup_hint
set "ELECTRON=%JARVIS_ROOT%hud_app\node_modules\electron\dist\electron.exe"
if not exist "%ELECTRON%" goto setup_hint
if not exist "%JARVIS_ROOT%storage" mkdir "%JARVIS_ROOT%storage"
where ollama >nul 2>&1
if not errorlevel 1 start "Jarvis Ollama" /min ollama serve
start "Jarvis Core" /min "%JARVIS_PYW%" "%JARVIS_ROOT%core\server.py"
start "Jarvis Spotify" /min "%JARVIS_PYW%" "%JARVIS_ROOT%services\spotify\spotify_daemon.py"
start "Jarvis HUD" "%ELECTRON%" "%JARVIS_ROOT%hud_app"
rem Probe actual availability after launching, not before services can bind.
"%JARVIS_PY%" "%JARVIS_ROOT%tools\startup_report.py"
exit /b %errorlevel%

:setup
if not exist "%JARVIS_VENV%\Scripts\python.exe" (
    python -m venv "%JARVIS_VENV%"
    if errorlevel 1 goto setup_failed
)
"%JARVIS_VENV%\Scripts\python.exe" -m pip install -r "%JARVIS_ROOT%requirements.txt"
if errorlevel 1 goto setup_failed
call npm ci --prefix "%JARVIS_ROOT%hud_app"
if errorlevel 1 goto setup_failed
goto launch

:setup_hint
echo Jarvis cannot start: Python core dependencies or Electron are missing.
echo Install Python 3.11+ and Node.js, then run Start_Jarvis.bat --setup.
exit /b 1

:setup_failed
echo Setup failed. Check the Python or npm error above, then rerun --setup.
exit /b 1
