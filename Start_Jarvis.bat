@echo off
setlocal
title J.A.R.V.I.S. // Startup
set "JARVIS_ROOT=%~dp0"
set "JARVIS_HOME=%JARVIS_ROOT%"
cd /d "%JARVIS_ROOT%"
set "JARVIS_VENV=%JARVIS_ROOT%venv"
if exist "%JARVIS_ROOT%.venv\Scripts\python.exe" set "JARVIS_VENV=%JARVIS_ROOT%.venv"
if /i "%~1"=="--enable-startup" goto enable_startup
if /i "%~1"=="--disable-startup" goto disable_startup
if /i "%~1"=="--setup" goto setup
:launch
set "JARVIS_PY=%JARVIS_VENV%\Scripts\python.exe"
if not exist "%JARVIS_PY%" set "JARVIS_PY=python"
set "JARVIS_PYW=%JARVIS_VENV%\Scripts\pythonw.exe"
if not exist "%JARVIS_PYW%" set "JARVIS_PYW=%JARVIS_PY%"
"%JARVIS_PY%" -c "import fastapi, python_multipart, uvicorn, requests, numpy, psutil" >nul 2>&1
if errorlevel 1 goto setup_hint
set "ELECTRON=%JARVIS_ROOT%hud_app\node_modules\electron\dist\electron.exe"
if not exist "%ELECTRON%" goto setup_hint
if not exist "%JARVIS_ROOT%storage" mkdir "%JARVIS_ROOT%storage"
call :agent_reach
"%JARVIS_PY%" "%JARVIS_ROOT%tools\start_ollama.py"
if errorlevel 1 echo Continuing without local Ollama.
set "JARVIS_OLLAMA_BOOT_CHECKED=1"
start "Jarvis Core" /min "%JARVIS_PYW%" "%JARVIS_ROOT%core\server.py"
start "Jarvis Spotify" /min "%JARVIS_PYW%" "%JARVIS_ROOT%services\spotify\spotify_daemon.py"
start "Jarvis HUD" "%ELECTRON%" "%JARVIS_ROOT%hud_app"
rem Probe actual availability after launching, not before services can bind.
"%JARVIS_PY%" "%JARVIS_ROOT%tools\startup_report.py"
exit /b %errorlevel%

:agent_reach
rem Reuse the user's installation, including one in the Jarvis Python venv.
set "PATH=%JARVIS_VENV%\Scripts;%PATH%"
where agent-reach.exe >nul 2>&1
if not errorlevel 1 goto agent_reach_check
rem Keep third-party dependencies separate from the Jarvis runtime.
set "REACH_ENV=%JARVIS_ROOT%storage\agent-reach-venv"
if exist "%REACH_ENV%\Scripts\agent-reach.exe" goto agent_reach_local
if not exist "%REACH_ENV%\Scripts\python.exe" (
    "%JARVIS_PY%" -m venv "%REACH_ENV%" > "%JARVIS_ROOT%storage\agent_reach_install.log" 2>&1
    if errorlevel 1 goto agent_reach_unavailable
)
echo Installing Agent Reach for Jarvis...
"%REACH_ENV%\Scripts\python.exe" -m pip --disable-pip-version-check --retries 1 --timeout 15 install "agent-reach @ https://codeload.github.com/Panniantong/Agent-Reach/tar.gz/c70ae6da5d39bc90e09ad2ae0575ccc89f31e284" >> "%JARVIS_ROOT%storage\agent_reach_install.log" 2>&1
if errorlevel 1 goto agent_reach_unavailable
:agent_reach_local
set "PATH=%REACH_ENV%\Scripts;%PATH%"
:agent_reach_check
rem Agent Reach is a CLI, not a daemon. Check it at boot; searches launch it on demand.
"%JARVIS_PY%" "%JARVIS_ROOT%tools\agent_reach_startup.py"
if errorlevel 1 echo Agent Reach check did not pass. See storage\agent_reach_doctor.log. Jarvis will still start.
exit /b 0

:agent_reach_unavailable
echo Agent Reach could not be installed. See storage\agent_reach_install.log. Jarvis will still start.
exit /b 0

:setup
if not exist "%JARVIS_VENV%\Scripts\python.exe" (
    python -m venv "%JARVIS_VENV%"
    if errorlevel 1 goto setup_failed
)
"%JARVIS_VENV%\Scripts\python.exe" -m pip install -r "%JARVIS_ROOT%requirements.txt"
if errorlevel 1 goto setup_failed
echo Installing Chromium for Jarvis browser tools...
"%JARVIS_VENV%\Scripts\python.exe" -m playwright install chromium
if errorlevel 1 echo Chromium install failed. Agent Reach browsing still works; rerun --setup to retry.
call npm ci --prefix "%JARVIS_ROOT%hud_app"
if errorlevel 1 goto setup_failed
call :startup_shortcut enable
if errorlevel 1 echo Could not register Windows sign-in startup. Try --enable-startup separately.
goto launch

:setup_hint
echo Jarvis cannot start: Python core dependencies or Electron are missing.
echo Install Python 3.11+ and Node.js, then run Start_Jarvis.bat --setup.
exit /b 1

:setup_failed
echo Setup failed. Check the Python or npm error above, then rerun --setup.
exit /b 1

:enable_startup
call :startup_shortcut enable
exit /b %errorlevel%

:disable_startup
call :startup_shortcut disable
exit /b %errorlevel%

:startup_shortcut
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File "%JARVIS_ROOT%tools\windows_startup.ps1" -Mode %~1
exit /b %errorlevel%
