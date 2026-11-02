const { app, BrowserWindow, ipcMain, screen, shell, globalShortcut, Tray, Menu, session, systemPreferences } = require('electron');
const fs = require('node:fs');
const path = require('node:path');
const { exec, execSync, spawn } = require('node:child_process');
const http = require('node:http');

process.on('uncaughtException', () => {});
process.on('unhandledRejection', () => {});

// ---------- local API token (created by core/server.py on first boot) ----------
const API_TOKEN_FILE = 'C:\\Jarvis\\storage\\api_token.txt';
let API_TOKEN = '';
function refreshApiToken() {
  try { API_TOKEN = fs.readFileSync(API_TOKEN_FILE, 'utf8').trim(); } catch { API_TOKEN = ''; }
  return API_TOKEN;
}
function apiHeaders(extra) {
  if (!API_TOKEN) refreshApiToken();
  const headers = Object.assign({}, extra || {});
  if (API_TOKEN) headers['X-Jarvis-Token'] = API_TOKEN;
  return headers;
}
refreshApiToken();

function hardenWindow(win) {
  if (!win || !win.webContents) return;
  try {
    win.webContents.setWindowOpenHandler(({ url }) => {
      if (/^https?:\/\/(127\.0\.0\.1|localhost)/.test(url) || url.startsWith('file:')) return { action: 'allow' };
      try { shell.openExternal(url); } catch {}
      return { action: 'deny' };
    });
    win.webContents.on('will-navigate', (event, url) => {
      const isLocal = url.startsWith('file:') || /^https?:\/\/(127\.0\.0\.1|localhost)([:/]|$)/.test(url);
      if (!isLocal) {
        event.preventDefault();
        try { shell.openExternal(url); } catch {}
      }
    });
  } catch {}
}

function installApiTokenInjector() {
  // Every renderer request to the local API gets the token, without exposing it to page JS.
  try {
    const filter = { urls: ['http://127.0.0.1:17780/*', 'http://localhost:17780/*', 'ws://127.0.0.1:17780/*'] };
    session.defaultSession.webRequest.onBeforeSendHeaders(filter, (details, callback) => {
      callback({ requestHeaders: apiHeaders(details.requestHeaders) });
    });
  } catch {}
}

let isQuittingApp = false;

const gotTheLock = app.requestSingleInstanceLock();
if (!gotTheLock) {
  app.quit();
  process.exit(0);
}

app.on('second-instance', (_event, commandLine) => {
  if (mainWindow && !mainWindow.isDestroyed()) {
    mainWindow.showInactive();
  }
  if (commandLine.some(arg => arg.includes('--control-center'))) {
    openControlCenterApp();
  }
});

const UI_SETTINGS_FILE = 'C:\\Jarvis\\storage\\ui_settings.json';
let uiSettings = {
  hudOpacity: 0.95,
  glowIntensity: 0.35,
  pillHeight: 52,
  lyricFontSize: 13.5,
  borderWidth: 1.5,
  vinylSpeed: 6.5,
  pillRadius: 999,
  hudPosition: 'top-center',
  hudDisplay: 0,
  voiceSpeedPct: 8,
  highContrast: false,
  chameleonSync: true,
  customAccentHex: '#00F0FF',
  avatarSkin: 'stark_mk85',
  floatingNotes: true,
  hudVisible: true
};

function sanitizeSettings(raw) {
  const s = { ...uiSettings, ...(raw || {}) };
  s.hudOpacity = Math.max(0.65, Math.min(1.0, Number(s.hudOpacity) || 0.95));
  s.glowIntensity = Math.max(0.1, Math.min(0.85, Number(s.glowIntensity) || 0.35));
  s.pillHeight = Math.max(44, Math.min(64, Number(s.pillHeight) || 52));
  s.lyricFontSize = Math.max(11, Math.min(17, Number(s.lyricFontSize) || 13.5));
  s.borderWidth = Math.max(1, Math.min(3.5, Number(s.borderWidth) || 1.5));
  s.vinylSpeed = Math.max(2, Math.min(14, Number(s.vinylSpeed) || 6.5));
  s.pillRadius = Number(s.pillRadius) || 999;
  s.voiceSpeedPct = Math.max(-20, Math.min(40, Number(s.voiceSpeedPct) ?? 8));
  s.hudDisplay = Math.max(0, Math.floor(Number(s.hudDisplay) || 0));
  return s;
}

function loadUiSettings() {
  try {
    if (fs.existsSync(UI_SETTINGS_FILE)) {
      uiSettings = sanitizeSettings(JSON.parse(fs.readFileSync(UI_SETTINGS_FILE, 'utf-8')));
    }
  } catch {}
  uiSettings.hudVisible = true;
  return uiSettings;
}

function hudDisplay() {
  const displays = screen.getAllDisplays();
  if (!displays.length) return screen.getPrimaryDisplay();
  const index = Math.min(Math.max(0, Number(uiSettings.hudDisplay) || 0), displays.length - 1);
  return displays[index];
}

function applyHudPosition(posMode) {
  if (!mainWindow || mainWindow.isDestroyed()) return;
  const display = hudDisplay();
  const bounds = display.bounds || display.workArea || { x: 0, y: 0, width: 1920, height: 1080 };
  const { width: screenW, height: screenH } = display.workAreaSize || { width: bounds.width, height: bounds.height };
  let x = bounds.x + Math.round((screenW - WIN_W) / 2);
  let y = bounds.y;
  if (posMode === 'top-left') x = bounds.x + 16;
  else if (posMode === 'top-right') x = bounds.x + Math.max(0, screenW - WIN_W - 16);
  else if (posMode === 'bottom-center') y = bounds.y + Math.max(0, screenH - 125);
  mainWindow.setPosition(x, y);
}

function moveHudToNextDisplay() {
  const displays = screen.getAllDisplays();
  if (displays.length < 2) {
    applyHudPosition(uiSettings.hudPosition);
    return;
  }
  const next = ((Number(uiSettings.hudDisplay) || 0) + 1) % displays.length;
  saveUiSettings({ hudDisplay: next });
  applyHudPosition(uiSettings.hudPosition);
  if (mainWindow && !mainWindow.isDestroyed()) {
    mainWindow.webContents.send('ui-settings-update', uiSettings);
  }
}

function saveUiSettings(patch) {
  uiSettings = sanitizeSettings({ ...uiSettings, ...patch });
  try {
    fs.mkdirSync('C:\\Jarvis\\storage', { recursive: true });
    fs.writeFileSync(UI_SETTINGS_FILE, JSON.stringify(uiSettings, null, 2), 'utf-8');
  } catch {}
  if (patch && patch.hudPosition) {
    applyHudPosition(uiSettings.hudPosition);
  }
  if (patch && patch.voiceSpeedPct !== undefined) {
    safePostRequest('/api/ai_config', { voice_speed_pct: uiSettings.voiceSpeedPct });
  }
  if (mainWindow && !mainWindow.isDestroyed()) {
    mainWindow.webContents.send('ui-settings-update', uiSettings);
    if (patch && patch.hudVisible !== undefined) {
      if (uiSettings.hudVisible) mainWindow.showInactive();
      else mainWindow.hide();
    }
  }
  if (controlWindow && !controlWindow.isDestroyed()) {
    controlWindow.webContents.send('ui-settings-update', uiSettings);
  }
  return uiSettings;
}

loadUiSettings();

let lastSpotifySpawnTs = 0;
let cachedAccent = { r: 0, g: 240, b: 255, hex: '#00f0ff' };

function getPythonwPath() {
  const venvPyw = 'C:\\Jarvis\\venv\\Scripts\\pythonw.exe';
  const venvPy = 'C:\\Jarvis\\venv\\Scripts\\python.exe';
  if (fs.existsSync(venvPyw)) return venvPyw;
  if (fs.existsSync(venvPy)) return venvPy;
  return 'pythonw';
}

function getCoreLaunch() {
  // Packaged install: the PyInstaller core ships in resources/jarvis-core.
  const candidates = [
    path.join(process.resourcesPath || '', 'jarvis-core', 'jarvis-core.exe'),
    path.join(process.resourcesPath || '', 'jarvis-core', 'jarvis-core')
  ];
  for (const exe of candidates) {
    try { if (exe && fs.existsSync(exe)) return { cmd: exe, args: [] }; } catch { }
  }
  return { cmd: getPythonwPath(), args: ['C:\\Jarvis\\core\\server.py'] };
}

function spawnSpotifyDaemonNow() {
  if (isQuittingApp) return;
  lastSpotifySpawnTs = Date.now();
  try {
    spawn(getPythonwPath(), ['C:\\Jarvis\\services\\spotify\\spotify_daemon.py'], { detached: true, stdio: 'ignore', windowsHide: true });
  } catch {}
}

async function pollSpotifyFileAsync() {
  if (isQuittingApp) return;
  try {
    const spFile = 'C:\\Jarvis\\storage\\spotify_status.json';
    const raw = await fs.promises.readFile(spFile, 'utf-8');
    if (raw && raw.trim().startsWith('{')) {
      const parsed = JSON.parse(raw);
      if (mainWindow && !mainWindow.isDestroyed()) {
        mainWindow.webContents.send('spotify-tick', parsed);
      }
      if (controlWindow && !controlWindow.isDestroyed()) {
        controlWindow.webContents.send('spotify-tick', parsed);
      }
    }
  } catch {}
}

function ensureBackendDaemons() {
  if (isQuittingApp) return;
  try {
    const spFile = 'C:\\Jarvis\\storage\\spotify_status.json';
    let needsSpotifyRestart = !fs.existsSync(spFile);
    if (!needsSpotifyRestart) {
      const stat = fs.statSync(spFile);
      if (Date.now() - stat.mtimeMs > 5000) needsSpotifyRestart = true;
    }
    if (needsSpotifyRestart && Date.now() - lastSpotifySpawnTs > 6000) {
      spawnSpotifyDaemonNow();
    }
  } catch {}

  const req = http.get('http://127.0.0.1:17780/api/health', { headers: apiHeaders() }, (res) => { res.resume(); });
  req.on('error', () => {
    if (isQuittingApp) return;
    try {
      const core = getCoreLaunch();
      spawn(core.cmd, core.args, { detached: true, stdio: 'ignore', windowsHide: true });
    } catch {}
  });
}

function hexToRgbObj(hexStr) {
  const h = (hexStr || '#00F0FF').replace('#', '');
  const r = parseInt(h.slice(0, 2), 16) || 0;
  const g = parseInt(h.slice(2, 4), 16) || 240;
  const b = parseInt(h.slice(4, 6), 16) || 255;
  return { r, g, b, hex: '#' + h.slice(0, 6) };
}

function updateEffectiveThemeAccent() {
  if (!uiSettings.chameleonSync && uiSettings.customAccentHex) {
    cachedAccent = hexToRgbObj(uiSettings.customAccentHex);
    return;
  }
  try {
    const rawHex = systemPreferences.getAccentColor() || '00f0ffff';
    let r = parseInt(rawHex.slice(0, 2), 16);
    let g = parseInt(rawHex.slice(2, 4), 16);
    let b = parseInt(rawHex.slice(4, 6), 16);
    const maxC = Math.max(r, g, b, 1);
    if (maxC < 145) {
      const scale = 215 / maxC;
      r = Math.min(255, Math.round(r * scale));
      g = Math.min(255, Math.round(g * scale));
      b = Math.min(255, Math.round(b * scale));
    }
    const hex = '#' + [r, g, b].map(x => x.toString(16).padStart(2, '0')).join('');
    cachedAccent = { r, g, b, hex };
  } catch {}
}

let mainWindow = null;
let controlWindow = null;
let tray = null;
const WIN_W = 1440;
const WIN_H = 580;

// GRACEFUL SHUTDOWN - Preserves Telegram session + prevents corruption
function fullShutdownAndQuit() {
  isQuittingApp = true;
  try {
    // Graceful: ask core to disconnect Telegram + flush session to disk
    safePostRequest('/api/shutdown', { confirm: 'SHUTDOWN' });
  } catch {}
  try {
    if (tray) {
      tray.destroy();
      tray = null;
    }
  } catch {}
  // Give core 2.5s to gracefully disconnect Telethon and save session
  setTimeout(() => {
    try {
      // Only force-kill if still running after graceful window
      execSync('taskkill /F /T /IM pythonw.exe /IM python.exe >nul 2>&1');
    } catch {}
    try {
      if (controlWindow && !controlWindow.isDestroyed()) controlWindow.destroy();
      if (mainWindow && !mainWindow.isDestroyed()) mainWindow.destroy();
    } catch {}
    app.quit();
    // process.exit only after windows closed
    setTimeout(() => { try { process.exit(0); } catch {} }, 300);
  }, 2500);
}

app.on('before-quit', () => {
  isQuittingApp = true;
  // Don't force-kill here - let fullShutdownAndQuit handle graceful sequence
  // This prevents session corruption from abrupt SIGKILL during normal window close
});

function openControlCenterApp() {
  if (controlWindow && !controlWindow.isDestroyed()) {
    if (controlWindow.isMinimized()) controlWindow.restore();
    controlWindow.show();
    controlWindow.focus();
    return;
  }

  const icoPath = 'C:\\Jarvis\\jarvis.ico';
  controlWindow = new BrowserWindow({
    width: 1260,
    height: 780,
    y: 78,
    minWidth: 1020,
    minHeight: 650,
    frame: false,
    transparent: false,
    backgroundColor: '#03060E',
    icon: fs.existsSync(icoPath) ? icoPath : undefined,
    title: 'J.A.R.V.I.S. // Master Control Center',
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      nodeIntegration: false,
      contextIsolation: true,
      sandbox: false,
      webSecurity: true,
      backgroundThrottling: false
    }
  });

  hardenWindow(controlWindow);
  controlWindow.loadFile(path.join(__dirname, 'control.html'));
  controlWindow.on('closed', () => {
    controlWindow = null;
  });
}

function createHudWindow() {
  const primaryDisplay = screen.getPrimaryDisplay();
  const { width: screenW } = primaryDisplay.workAreaSize;
  const winX = Math.round((screenW - WIN_W) / 2);
  const icoPath = 'C:\\Jarvis\\jarvis.ico';

  mainWindow = new BrowserWindow({
    x: winX,
    y: 0,
    width: WIN_W,
    height: WIN_H,
    show: true,
    frame: false,
    transparent: true,
    alwaysOnTop: true,
    resizable: false,
    skipTaskbar: true,
    icon: fs.existsSync(icoPath) ? icoPath : undefined,
    hasShadow: false,
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      nodeIntegration: false,
      contextIsolation: true,
      sandbox: false,
      webSecurity: true,
      backgroundThrottling: false
    }
  });

  hardenWindow(mainWindow);
  mainWindow.setAlwaysOnTop(true, 'screen-saver');
  mainWindow.setVisibleOnAllWorkspaces(true, { visibleOnFullScreen: true });
  mainWindow.setIgnoreMouseEvents(true, { forward: true });
  mainWindow.loadFile(path.join(__dirname, 'index.html'));

  mainWindow.webContents.once('did-finish-load', () => {
    applyHudPosition(uiSettings.hudPosition);
    mainWindow.showInactive();
    mainWindow.webContents.send('ui-settings-update', uiSettings);
  });

  if (fs.existsSync(icoPath)) {
    try {
      tray = new Tray(icoPath);
      tray.setToolTip('J.A.R.V.I.S. // Click to Open Control Center');
      tray.on('click', () => openControlCenterApp());
      tray.setContextMenu(Menu.buildFromTemplate([
        { label: 'Open J.A.R.V.I.S. Control Center (Alt+J)', click: () => openControlCenterApp() },
        { label: 'Stop Speaking Immediately (Esc)', click: () => safePostRequest('/api/stop_speaking', {}) },
        { label: 'Show Dynamic Island HUD', click: () => saveUiSettings({ hudVisible: true }) },
        { label: 'Relink Spotify Daemon', click: () => spawnSpotifyDaemonNow() },
        { type: 'separator' },
        { label: 'Quit J.A.R.V.I.S. Completely', click: () => fullShutdownAndQuit() }
      ]));
    } catch {}
  }

  let lastCx = 0, lastCy = 0;
  setInterval(() => {
    if (isQuittingApp || !mainWindow || mainWindow.isDestroyed()) return;
    const cursor = screen.getCursorScreenPoint();
    if (Math.abs(cursor.x - lastCx) < 2 && Math.abs(cursor.y - lastCy) < 2) return;
    lastCx = cursor.x; lastCy = cursor.y;
    const bounds = mainWindow.getBounds();
    const centerX = bounds.x + bounds.width / 2;
    const centerY = bounds.y + 38;
    const lookX = Math.max(-1, Math.min(1, (cursor.x - centerX) / 450));
    const lookY = Math.max(-1, Math.min(1, (cursor.y - centerY) / 350));
    mainWindow.webContents.send('fast-tick', { lookX, lookY, cursorX: cursor.x, cursorY: cursor.y, winX: bounds.x, winY: bounds.y, accent: cachedAccent });
  }, 33);

  setInterval(() => {
    if (isQuittingApp) return;
    pollSpotifyFileAsync();
    updateEffectiveThemeAccent();
  }, 240);
}

ipcMain.on('set-ignore-mouse', (_event, ignore) => {
  if (!mainWindow || mainWindow.isDestroyed()) return;
  if (ignore) {
    mainWindow.setIgnoreMouseEvents(true, { forward: true });
  } else {
    mainWindow.setIgnoreMouseEvents(false);
  }
});

ipcMain.on('open-control-app', () => openControlCenterApp());
ipcMain.on('control-window-act', (_event, act) => {
  if (!controlWindow || controlWindow.isDestroyed()) return;
  if (act === 'min') controlWindow.minimize();
  else if (act === 'max') {
    if (controlWindow.isMaximized()) controlWindow.unmaximize();
    else controlWindow.maximize();
  } else if (act === 'close') controlWindow.close();
});

ipcMain.handle('get-ui-settings', async () => uiSettings);
ipcMain.handle('save-ui-settings', async (_event, patch) => saveUiSettings(patch));

ipcMain.handle('relink-spotify', async () => {
  spawnSpotifyDaemonNow();
  try { exec('start spotify:'); } catch {}
  return { ok: true, message: 'Spotify Daemon restarted and linked!' };
});

function safePostRequest(pathStr, payload, callback) {
  try {
    const dataToSend = JSON.stringify(payload || {});
    const req = http.request({
      hostname: '127.0.0.1',
      port: 17780,
      path: pathStr,
      method: 'POST',
      headers: apiHeaders({
        'Content-Type': 'application/json',
        'Content-Length': Buffer.byteLength(dataToSend)
      }),
      timeout: 5000
    }, (res) => {
      let body = '';
      res.on('data', chunk => { body += chunk; });
      res.on('end', () => {
        try { if (callback) callback(JSON.parse(body || '{}')); }
        catch { if (callback) callback({ ok: true }); }
      });
    });
    req.on('error', (err) => {
      if (!isQuittingApp) ensureBackendDaemons();
      if (callback) callback({ ok: false, error: err.message });
    });
    req.write(dataToSend);
    req.end();
  } catch (err) {
    if (callback) callback({ ok: false, error: err.message });
  }
}

ipcMain.handle('jarvis-chat', async (_event, userPrompt) => {
  const clean = (userPrompt || '').trim();
  return new Promise((resolve) => {
    safePostRequest('/api/command', { command: clean }, (res) => {
      resolve({ ok: true, reply: (res && res.reply) ? res.reply : 'Processing command, sir...' });
    });
  });
});

ipcMain.on('media-control', (_event, payload) => {
  const act = payload.action;
  if (act === 'volume' || act === 'seek' || act === 'shuffle' || act === 'repeat' || act === 'like') {
    try {
      fs.writeFileSync('C:\\Jarvis\\storage\\spotify_action.json', JSON.stringify({
        type: act,
        value: payload.value ?? 75,
        position: payload.position ?? 0
      }), 'utf-8');
    } catch {}
  } else if (act === 'next') {
    exec(`powershell -Command "(New-Object -ComObject WScript.Shell).SendKeys([char]176)"`);
  } else if (act === 'prev') {
    exec(`powershell -Command "$w = New-Object -ComObject WScript.Shell; $w.SendKeys([char]177); Start-Sleep -Milliseconds 60; $w.SendKeys([char]177)"`);
  } else if (act === 'toggle') {
    exec(`powershell -Command "(New-Object -ComObject WScript.Shell).SendKeys([char]179)"`);
  } else if (act === 'mute') {
    exec(`powershell -Command "(New-Object -ComObject WScript.Shell).SendKeys([char]173)"`);
  }
});

ipcMain.on('system-action', (_event, act) => {
  if (act === 'lock') {
    exec('rundll32.exe user32.dll,LockWorkStation');
  } else if (act === 'control-app') {
    openControlCenterApp();
  } else if (act === 'stop-speaking') {
    safePostRequest('/api/stop_speaking', {});
  } else if (act === 'relink-spotify') {
    spawnSpotifyDaemonNow();
  } else if (act === 'biometrics') {
    shell.openExternal('http://127.0.0.1:17782');
  } else if (act === 'studio') {
    shell.openExternal('http://127.0.0.1:17779');
  } else if (act === 'quit') {
    fullShutdownAndQuit();
  }
});

app.whenReady().then(async () => {
  installApiTokenInjector();
  refreshApiToken();
  createHudWindow();
  if (process.argv.includes('--control-center')) {
    setTimeout(() => openControlCenterApp(), 400);
  }
  setTimeout(() => {
    ensureBackendDaemons();
    setInterval(ensureBackendDaemons, 5000);
  }, 3000);

  try {
    globalShortcut.register('F8', () => {
      if (mainWindow) mainWindow.webContents.send('f8-pressed');
    });
    globalShortcut.register('Control+Alt+M', () => {
      moveHudToNextDisplay();
    });
    globalShortcut.register('Alt+J', () => {
      openControlCenterApp();
    });
  } catch {}
});