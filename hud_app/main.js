const { app, BrowserWindow, ipcMain, screen, shell, globalShortcut, Tray, Menu, session, systemPreferences } = require('electron');
const fs = require('node:fs');
const path = require('node:path');
const { exec, execSync, spawn } = require('node:child_process');
const http = require('node:http');
const Shared = require('./jarvis-shared.js');
const { hudBounds } = require('./hud-geometry.js');

process.on('uncaughtException', () => {});
process.on('unhandledRejection', () => {});

// Allow WebAudio microphone capture & Focus ambient soundscapes without gesture deadlock.
try {
  app.commandLine.appendSwitch('autoplay-policy', 'no-user-gesture-required');
} catch {}

// ---------- portable JARVIS_HOME resolution (matches core/paths.py) ----------
function resolveJarvisHome() {
  const envHome = (process.env.JARVIS_HOME || '').trim();
  if (envHome) return path.resolve(envHome);
  if (process.platform === 'win32' && fs.existsSync('C:\\Jarvis\\core\\server.py')) {
    return 'C:\\Jarvis';
  }
  return path.resolve(__dirname, '..');
}

const JARVIS_HOME = resolveJarvisHome();
const STORAGE_DIR = path.join(JARVIS_HOME, 'storage');
const API_TOKEN_FILE = path.join(STORAGE_DIR, 'api_token.txt');
const UI_SETTINGS_FILE = path.join(STORAGE_DIR, 'ui_settings.json');
const SPOTIFY_STATUS_FILE = path.join(STORAGE_DIR, 'spotify_status.json');
const SPOTIFY_ACTION_FILE = path.join(STORAGE_DIR, 'spotify_action.json');

let API_TOKEN = '';
let API_TOKEN_MTIME = 0;

function refreshApiToken(force = false) {
  try {
    const st = fs.statSync(API_TOKEN_FILE);
    if (force || !API_TOKEN || st.mtimeMs !== API_TOKEN_MTIME) {
      API_TOKEN = fs.readFileSync(API_TOKEN_FILE, 'utf8').trim();
      API_TOKEN_MTIME = st.mtimeMs;
    }
  } catch {
    if (force) API_TOKEN = '';
  }
  return API_TOKEN;
}

function apiHeaders(extra) {
  refreshApiToken(false);
  const headers = Object.assign({}, extra || {});
  if (API_TOKEN) headers['X-Jarvis-Token'] = API_TOKEN;
  return headers;
}
refreshApiToken(true);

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
  // Every renderer HTTP + WebSocket request to the local API receives X-Jarvis-Token automatically.
  try {
    const filter = {
      urls: [
        'http://127.0.0.1:17780/*',
        'http://localhost:17780/*',
        'ws://127.0.0.1:17780/*',
        'ws://localhost:17780/*'
      ]
    };
    session.defaultSession.webRequest.onBeforeSendHeaders(filter, (details, callback) => {
      callback({ requestHeaders: apiHeaders(details.requestHeaders) });
    });
  } catch {}
}

function installMediaPermissions() {
  // Ensure microphone / WebAudio capture works seamlessly inside both Electron windows.
  try {
    const allowed = new Set([
      'media',
      'audioCapture',
      'microphone',
      'notifications',
      'clipboard-read',
      'clipboard-sanitized-write'
    ]);
    session.defaultSession.setPermissionCheckHandler((_wc, permission) => allowed.has(permission));
    session.defaultSession.setPermissionRequestHandler((_wc, permission, callback) => {
      callback(allowed.has(permission));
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

let uiSettings = {
  hudOpacity: 0.95,
  glowIntensity: 0.38,
  pillHeight: 76,
  lyricFontSize: 15,
  borderWidth: 1.5,
  vinylSpeed: 6.5,
  pillRadius: 999,
  hudPosition: 'top-center',
  hudDisplay: 0,
  voiceSpeedPct: 8,
  micGain: 1.25,
  highContrast: false,
  reducedMotion: false,
  chameleonSync: false,
  themePreset: 'stark_cyan',
  customAccentHex: '#00F0FF',
  avatarSkin: 'classic',
  skinSchemaVersion: 2,
  emptySongFill: 'status',
  emptySongText: 'At your service.',
  islandHeaderContent: 'track',
  islandCenterContent: 'smart',
  islandRightContent: 'smart',
  islandShowProgress: true,
  marqueeSpeed: 13,
  defaultExpression: 'neutral',
  autoExpressions: true,
  eyeTracking: true,
  dndMode: false,
  hideMutedChats: false,
  autoSpeakChat: false,
  fontScale: 1.0,
  floatingNotes: true,
  hudVisible: true,
  hudAlwaysOnTop: true,
  hudPinPreferenceSet: false,
  hudAutoHide: false,
  hudIdleDim: true,
  hudIdleSeconds: 10,
  hudCompact: true,
  hudConversationMode: false,
  islandLyricsEnabled: true,
  islandStableWidth: true,
  islandMaxWidth: 1190,
  islandMinWidth: 520,
  expandedWidth: 1080,
  avatarSize: 60,
  deckAvatarSize: 210,
  coverSize: 44,
  flowHeight: 34,
  flowCount: 7,
  showIslandAvatar: true,
  showIslandCover: true,
  showIslandFlows: true,
  showIslandClock: true,
  showIslandDate: true,
  showDeckAvatar: true,
  islandBlur: 24,
  islandGap: 10,
  islandPadding: 10,
  lyricAlign: 'left',
  clock24Hour: false,
  dateFormat: 'short',
  rhythmSync: true,
  rhythmBpm: 0,
  flowSensitivity: 1,
  dizzyPokes: 5
};

function sanitizeSettings(raw) {
  const s = { ...uiSettings, ...(raw || {}) };
  s.hudOpacity = Math.max(0.65, Math.min(1.0, Number(s.hudOpacity) || 0.95));
  s.glowIntensity = Math.max(0.08, Math.min(0.9, Number(s.glowIntensity) || 0.38));
  s.pillHeight = Math.max(44, Math.min(90, Number(s.pillHeight) || 76));
  s.lyricFontSize = Math.max(11, Math.min(18, Number(s.lyricFontSize) || 15));
  s.borderWidth = Math.max(1, Math.min(3.5, Number(s.borderWidth) || 1.5));
  s.vinylSpeed = Math.max(2, Math.min(14, Number(s.vinylSpeed) || 6.5));
  s.pillRadius = Number(s.pillRadius) || 999;
  s.voiceSpeedPct = Math.max(-25, Math.min(50, Number(s.voiceSpeedPct) ?? 8));
  s.micGain = Math.max(0.25, Math.min(4.0, Number(s.micGain) || 1.25));
  s.fontScale = Math.max(0.85, Math.min(1.25, Number(s.fontScale) || 1.0));
  s.hudDisplay = Math.max(0, Math.floor(Number(s.hudDisplay) || 0));
  s.avatarSkin = Shared.SKIN_BY_ID[s.avatarSkin] ? s.avatarSkin : 'classic';
  s.emptySongFill = Shared.EMPTY_FILLS.some(f => f.id === s.emptySongFill) ? s.emptySongFill : 'status';
  s.emptySongText = String(s.emptySongText == null ? 'At your service.' : s.emptySongText).replace(/[\r\n\t]+/g, ' ').slice(0, 160);
  s.islandHeaderContent = ['track', 'clock'].includes(s.islandHeaderContent) ? s.islandHeaderContent : 'track';
  s.islandCenterContent = ['smart', 'next', 'artist', 'activity', 'off'].includes(s.islandCenterContent) ? s.islandCenterContent : 'smart';
  s.islandRightContent = ['smart', 'activity', 'track', 'off'].includes(s.islandRightContent) ? s.islandRightContent : 'smart';
  s.islandShowProgress = s.islandShowProgress !== false;
  s.skinSchemaVersion = 2;
  s.highContrast = Boolean(s.highContrast);
  s.reducedMotion = Boolean(s.reducedMotion);
  s.chameleonSync = Boolean(s.chameleonSync);
  s.autoExpressions = s.autoExpressions !== false;
  s.eyeTracking = s.eyeTracking !== false;
  s.dndMode = Boolean(s.dndMode);
  s.hideMutedChats = Boolean(s.hideMutedChats);
  s.autoSpeakChat = Boolean(s.autoSpeakChat);
  const clamp = (v, lo, hi, fallback) => {
    const n = Number(v);
    return Math.max(lo, Math.min(hi, Number.isFinite(n) ? n : fallback));
  };
  s.islandLyricsEnabled = s.islandLyricsEnabled !== false;
  s.islandStableWidth = s.islandStableWidth !== false;
  s.islandMaxWidth = clamp(s.islandMaxWidth, 560, 1400, 1190);
  s.islandMinWidth = clamp(s.islandMinWidth, 320, 900, 520);
  s.expandedWidth = clamp(s.expandedWidth, 820, 1400, 1080);
  s.avatarSize = clamp(s.avatarSize, 36, 96, 60);
  s.deckAvatarSize = clamp(s.deckAvatarSize, 120, 320, 210);
  s.coverSize = clamp(s.coverSize, 24, 84, 44);
  s.flowHeight = clamp(s.flowHeight, 18, 64, 34);
  s.flowCount = Math.round(clamp(s.flowCount, 3, 9, 7));
  s.islandBlur = clamp(s.islandBlur, 0, 48, 24);
  s.islandGap = clamp(s.islandGap, 2, 24, 10);
  s.islandPadding = clamp(s.islandPadding, 2, 28, 10);
  s.marqueeSpeed = clamp(s.marqueeSpeed, 5, 30, 13);
  s.flowSensitivity = clamp(s.flowSensitivity, 0.2, 2, 1);
  s.rhythmBpm = clamp(s.rhythmBpm, 0, 200, 0);
  s.dizzyPokes = Math.round(clamp(s.dizzyPokes, 2, 12, 5));
  s.showIslandAvatar = s.showIslandAvatar !== false;
  s.showIslandCover = s.showIslandCover !== false;
  s.showIslandFlows = s.showIslandFlows !== false;
  s.showIslandClock = s.showIslandClock !== false;
  s.showIslandDate = s.showIslandDate !== false;
  s.showDeckAvatar = s.showDeckAvatar !== false;
  s.rhythmSync = s.rhythmSync !== false;
  s.clock24Hour = Boolean(s.clock24Hour);
  s.lyricAlign = ['left', 'center', 'right'].includes(s.lyricAlign) ? s.lyricAlign : 'left';
  s.dateFormat = ['short', 'numeric', 'weekday', 'none'].includes(s.dateFormat) ? s.dateFormat : 'short';
  return s;
}

function loadUiSettings() {
  try {
    if (fs.existsSync(UI_SETTINGS_FILE)) {
      const raw = JSON.parse(fs.readFileSync(UI_SETTINGS_FILE, 'utf-8'));
      // One-time restore: the previous build replaced the classic reactor with
      // the Mark LXXXV gallery default. Later explicit selections are preserved.
      if (Number(raw && raw.skinSchemaVersion) < 2) {
        raw.avatarSkin = 'classic';
        raw.skinSchemaVersion = 2;
        try {
          fs.writeFileSync(UI_SETTINGS_FILE, JSON.stringify(raw, null, 2), 'utf-8');
        } catch {}
      }
      if (!raw.hudPinPreferenceSet) raw.hudAlwaysOnTop = true;
      uiSettings = sanitizeSettings(raw);
    }
  } catch {}
  return uiSettings;
}

function hudDisplay() {
  const displays = screen.getAllDisplays();
  if (!displays.length) return screen.getPrimaryDisplay();
  const index = Math.min(Math.max(0, Number(uiSettings.hudDisplay) || 0), displays.length - 1);
  return displays[index];
}

let hudPassThrough = false;
let hudPointerOver = false;
function toggleHudPassThrough() {
  if (!mainWindow || mainWindow.isDestroyed()) return;
  hudPassThrough = !hudPassThrough;
  updateHudPointerMode();
  mainWindow.setOpacity(hudPassThrough ? 0.30 : 1);
}
function updateHudPointerMode() {
  if (hudPassThrough || !hudPointerOver) mainWindow.setIgnoreMouseEvents(true, { forward: true });
  else mainWindow.setIgnoreMouseEvents(false);
}

let hudLayout = { expanded: false, notification: false };
function currentHudBounds(position) {
  return hudBounds(hudDisplay(), position, { ...hudLayout, compact: uiSettings.hudCompact, expandedWidth: uiSettings.expandedWidth });
}

function applyHudPosition(posMode) {
  if (!mainWindow || mainWindow.isDestroyed()) return;
  mainWindow.setBounds(currentHudBounds(posMode), false);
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
  const previousHudVisible = uiSettings.hudVisible;
  uiSettings = sanitizeSettings({ ...uiSettings, ...patch });
  if (typeof patch?.hudAlwaysOnTop === 'boolean') uiSettings.hudPinPreferenceSet = true;
  try {
    fs.mkdirSync(STORAGE_DIR, { recursive: true });
    fs.writeFileSync(UI_SETTINGS_FILE, JSON.stringify(uiSettings, null, 2), 'utf-8');
  } catch {}
  if (patch && (patch.hudPosition !== undefined || patch.hudDisplay !== undefined || patch.hudCompact !== undefined || patch.expandedWidth !== undefined)) {
    applyHudPosition(uiSettings.hudPosition);
  }
  const cfgSync = {};
  if (patch && patch.voiceSpeedPct !== undefined) cfgSync.voice_speed_pct = uiSettings.voiceSpeedPct;
  if (patch && patch.micGain !== undefined) cfgSync.mic_gain = uiSettings.micGain;
  if (patch && patch.dndMode !== undefined) cfgSync.notifications_dnd = uiSettings.dndMode;
  if (patch && patch.hideMutedChats !== undefined) cfgSync.hide_muted_chats = uiSettings.hideMutedChats;
  if (patch && patch.autoSpeakChat !== undefined) cfgSync.auto_speak_chat = uiSettings.autoSpeakChat;
  if (patch && patch.autoExpressions !== undefined) cfgSync.auto_expressions = uiSettings.autoExpressions;
  if (patch && patch.defaultExpression !== undefined) cfgSync.default_expression = uiSettings.defaultExpression;
  if (Object.keys(cfgSync).length > 0) {
    safePostRequest('/api/options', cfgSync);
  }
  updateEffectiveThemeAccent();
  if (mainWindow && !mainWindow.isDestroyed()) {
    mainWindow.webContents.send('ui-settings-update', uiSettings);
    if (patch && patch.hudAlwaysOnTop !== undefined) mainWindow.setAlwaysOnTop(Boolean(uiSettings.hudAlwaysOnTop), 'floating');
    if (patch && patch.hudVisible !== undefined && Boolean(patch.hudVisible) !== Boolean(previousHudVisible)) {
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
  const candidates = [
    path.join(JARVIS_HOME, 'venv', 'Scripts', 'pythonw.exe'),
    path.join(JARVIS_HOME, 'venv', 'Scripts', 'python.exe'),
    path.join(JARVIS_HOME, '.venv', 'Scripts', 'pythonw.exe'),
    path.join(JARVIS_HOME, '.venv', 'Scripts', 'python.exe'),
    path.join(JARVIS_HOME, 'venv', 'bin', 'python'),
    path.join(JARVIS_HOME, '.venv', 'bin', 'python')
  ];
  for (const p of candidates) {
    try { if (fs.existsSync(p)) return p; } catch {}
  }
  return process.platform === 'win32' ? 'pythonw' : 'python3';
}

function getCoreLaunch() {
  // Packaged install: the PyInstaller core ships in resources/jarvis-core.
  const candidates = [
    path.join(process.resourcesPath || '', 'jarvis-core', 'jarvis-core.exe'),
    path.join(process.resourcesPath || '', 'jarvis-core', 'jarvis-core')
  ];
  for (const exe of candidates) {
    try { if (exe && fs.existsSync(exe)) return { cmd: exe, args: [] }; } catch {}
  }
  const serverScript = path.join(JARVIS_HOME, 'core', 'server.py');
  const resolved = fs.existsSync(serverScript) ? serverScript : 'C:\\Jarvis\\core\\server.py';
  return { cmd: getPythonwPath(), args: [resolved] };
}

function spawnSpotifyDaemonNow() {
  if (isQuittingApp) return;
  lastSpotifySpawnTs = Date.now();
  try {
    const spDaemon = path.join(JARVIS_HOME, 'services', 'spotify', 'spotify_daemon.py');
    if (fs.existsSync(spDaemon)) {
      spawn(getPythonwPath(), [spDaemon], {
        cwd: JARVIS_HOME,
        env: { ...process.env, JARVIS_HOME },
        detached: true,
        stdio: 'ignore',
        windowsHide: true
      });
    }
  } catch {}
}

let lastSpotifySig = '';
let lastSpotifyEmit = 0;

async function readSpotifyStatus() {
  try {
    const [raw, stat] = await Promise.all([
      fs.promises.readFile(SPOTIFY_STATUS_FILE, 'utf-8'),
      fs.promises.stat(SPOTIFY_STATUS_FILE)
    ]);
    const parsed = JSON.parse(raw);
    return Shared.normalizeSpotify(parsed, { mtimeMs: stat.mtimeMs });
  } catch {
    return Shared.normalizeSpotify(null, { fresh: false });
  }
}

function sendSpotifyTick(payload) {
  const sig = [payload.state, payload.title, payload.artist, payload.current_lyric,
               payload.cover_url, payload.reason, payload.updatedAtMs].join('|');
  const now = Date.now();
  if (sig === lastSpotifySig && now - lastSpotifyEmit < 1000) return;
  lastSpotifySig = sig;
  lastSpotifyEmit = now;
  if (mainWindow && !mainWindow.isDestroyed()) mainWindow.webContents.send('spotify-tick', payload);
  if (controlWindow && !controlWindow.isDestroyed()) controlWindow.webContents.send('spotify-tick', payload);
}

async function pollSpotifyFileAsync() {
  if (isQuittingApp) return;
  const payload = await readSpotifyStatus();
  sendSpotifyTick(payload);
  if (!payload.daemonFresh && Date.now() - lastSpotifySpawnTs > 6000) {
    spawnSpotifyDaemonNow();
  }
}

function ensureBackendDaemons() {
  if (isQuittingApp) return;
  // Batch launches already run the Ollama startup helper. Keep the direct
  // Electron entry point usable too, without crashing if Ollama is not installed.
  const ollReq = http.get('http://127.0.0.1:11434/api/tags', { timeout: 1500 }, res => res.resume());
  ollReq.on('error', () => {
    if (isQuittingApp || process.env.JARVIS_OLLAMA_BOOT_CHECKED === '1') return;
    const child = spawn('ollama', ['serve'], { detached: true, stdio: 'ignore', windowsHide: true });
    child.on('error', () => {});
    child.unref();
  });
  ollReq.on('timeout', () => ollReq.destroy());
  try {
    let needsSpotifyRestart = !fs.existsSync(SPOTIFY_STATUS_FILE);
    if (!needsSpotifyRestart) {
      const stat = fs.statSync(SPOTIFY_STATUS_FILE);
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
      spawn(core.cmd, core.args, {
        cwd: JARVIS_HOME,
        env: { ...process.env, JARVIS_HOME },
        detached: true,
        stdio: 'ignore',
        windowsHide: true
      });
    } catch {}
  });
}

function hexToRgbObj(hexStr) {
  const hex = Shared.normalizeHex(hexStr);
  const [r, g, b] = Shared.hexToRgb(hex);
  return { r, g, b, hex };
}

function updateEffectiveThemeAccent() {
  if (!uiSettings.chameleonSync && uiSettings.customAccentHex) {
    cachedAccent = hexToRgbObj(uiSettings.customAccentHex);
    return;
  }
  try {
    if (typeof systemPreferences.getAccentColor === 'function') {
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
      return;
    }
  } catch {}
  cachedAccent = hexToRgbObj(uiSettings.customAccentHex || '#00F0FF');
}

let mainWindow = null;
let controlWindow = null;
let tray = null;

function fullShutdownAndQuit() {
  isQuittingApp = true;
  try {
    safePostRequest('/api/shutdown', { confirm: 'SHUTDOWN' });
  } catch {}
  try {
    if (tray) {
      tray.destroy();
      tray = null;
    }
  } catch {}
  setTimeout(() => {
    try {
      if (process.platform === 'win32') {
        execSync('taskkill /F /T /IM pythonw.exe /IM python.exe >nul 2>&1');
      }
    } catch {}
    try {
      if (controlWindow && !controlWindow.isDestroyed()) controlWindow.destroy();
      if (mainWindow && !mainWindow.isDestroyed()) mainWindow.destroy();
    } catch {}
    app.quit();
    setTimeout(() => { try { process.exit(0); } catch {} }, 300);
  }, 2500);
}

app.on('before-quit', () => {
  isQuittingApp = true;
});

function openControlCenterApp(initialTab) {
  if (controlWindow && !controlWindow.isDestroyed()) {
    if (controlWindow.isMinimized()) controlWindow.restore();
    controlWindow.show();
    controlWindow.focus();
    if (initialTab) {
      controlWindow.webContents.send('switch-control-tab', initialTab);
    }
    return;
  }

  const icoPath = path.join(JARVIS_HOME, 'jarvis.ico');
  controlWindow = new BrowserWindow({
    width: 1340,
    height: 830,
    y: 56,
    minWidth: 1040,
    minHeight: 660,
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
  controlWindow.webContents.once('did-finish-load', () => {
    if (controlWindow && !controlWindow.isDestroyed()) {
      controlWindow.webContents.send('ui-settings-update', uiSettings);
      if (initialTab) {
        controlWindow.webContents.send('switch-control-tab', initialTab);
      }
    }
  });
  controlWindow.on('closed', () => {
    controlWindow = null;
  });
}

function createHudWindow() {
  const bounds = currentHudBounds(uiSettings.hudPosition);
  const icoPath = path.join(JARVIS_HOME, 'jarvis.ico');

  mainWindow = new BrowserWindow({
    ...bounds,
    show: false,
    frame: false,
    transparent: true,
    alwaysOnTop: Boolean(uiSettings.hudAlwaysOnTop),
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
  mainWindow.setAlwaysOnTop(Boolean(uiSettings.hudAlwaysOnTop), 'floating');
  mainWindow.setVisibleOnAllWorkspaces(true, { visibleOnFullScreen: false });
  mainWindow.setIgnoreMouseEvents(true, { forward: true });
  mainWindow.loadFile(path.join(__dirname, 'index.html'));

  mainWindow.webContents.once('did-finish-load', () => {
    applyHudPosition(uiSettings.hudPosition);
    if (uiSettings.hudVisible) mainWindow.showInactive();
    mainWindow.webContents.send('ui-settings-update', uiSettings);
  });

  if (fs.existsSync(icoPath)) {
    try {
      tray = new Tray(icoPath);
      tray.setToolTip('J.A.R.V.I.S. // Click to Open Control Center');
      tray.on('click', () => openControlCenterApp());
      tray.setContextMenu(Menu.buildFromTemplate([
        { label: 'Open J.A.R.V.I.S. Control Center (Alt+J)', click: () => openControlCenterApp() },
        { label: 'Toggle Hands-Free Talk Mode (F8)', click: () => { if (mainWindow) mainWindow.webContents.send('f8-pressed'); } },
        { label: 'Push-to-Talk Utterance (F9)', click: () => { if (mainWindow) mainWindow.webContents.send('ptt-pressed'); } },
        { label: 'Stop Speaking Immediately (Esc)', click: () => safePostRequest('/api/stop_speaking', {}) },
        { label: 'Toggle Do Not Disturb', click: () => saveUiSettings({ dndMode: !uiSettings.dndMode }) },
        { label: 'Toggle Island Click-Through (Ctrl+Alt+P)', click: toggleHudPassThrough },
        { label: 'Show / Hide Dynamic Island (Ctrl+Alt+H)', click: () => saveUiSettings({ hudVisible: !uiSettings.hudVisible }) },
        { label: 'Relink Spotify Daemon', click: () => spawnSpotifyDaemonNow() },
        { type: 'separator' },
        { label: 'Quit J.A.R.V.I.S. Completely', click: () => fullShutdownAndQuit() }
      ]));
    } catch {}
  }

  let lastCx = 0, lastCy = 0;
  setInterval(() => {
    if (isQuittingApp || !mainWindow || mainWindow.isDestroyed()) return;
    if (!mainWindow.isVisible()) return;
    const cursor = screen.getCursorScreenPoint();
    const moved = cursor.x !== lastCx || cursor.y !== lastCy;
    lastCx = cursor.x; lastCy = cursor.y;
    const bounds = mainWindow.getBounds();
    const centerX = bounds.x + bounds.width / 2;
    const centerY = bounds.y + 38;
    const lookX = Math.max(-1, Math.min(1, (cursor.x - centerX) / 450));
    const lookY = Math.max(-1, Math.min(1, (cursor.y - centerY) / 350));
    const tickPayload = { lookX, lookY, cursorX: cursor.x, cursorY: cursor.y, winX: bounds.x, winY: bounds.y, accent: cachedAccent };
    mainWindow.webContents.send('fast-tick', tickPayload);
    if (moved && uiSettings.eyeTracking !== false && controlWindow && !controlWindow.isDestroyed()) {
      controlWindow.webContents.send('fast-tick', tickPayload);
    }
  }, 33);

  setInterval(() => {
    if (isQuittingApp) return;
    pollSpotifyFileAsync();
    updateEffectiveThemeAccent();
  }, 240);
}

ipcMain.on('hud-layout', (event, layout) => {
  if (!mainWindow || mainWindow.isDestroyed() || event.sender !== mainWindow.webContents) return;
  hudLayout = { expanded: layout?.expanded === true, notification: layout?.notification === true };
  applyHudPosition(uiSettings.hudPosition);
});

ipcMain.on('set-ignore-mouse', (event, ignore) => {
  if (!mainWindow || mainWindow.isDestroyed() || event.sender !== mainWindow.webContents) return;
  hudPointerOver = ignore === false;
  updateHudPointerMode();
});

ipcMain.on('open-control-app', (_event, initialTab) => openControlCenterApp(initialTab));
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

ipcMain.handle('get-spotify-status', async () => readSpotifyStatus());

ipcMain.handle('relink-spotify', async () => {
  spawnSpotifyDaemonNow();
  try { if (process.platform === 'win32') exec('start spotify:'); } catch {}
  await new Promise(resolve => setTimeout(resolve, 1200));
  const spotify = await readSpotifyStatus();
  const label = Shared.spotifyLabel(spotify);
  return {
    ok: spotify.connected,
    spotify,
    connected: spotify.connected,
    state: spotify.state,
    message: label.text + (label.detail ? ' — ' + label.detail : '')
  };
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
      timeout: 25000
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
  if (!clean) return { ok: false, reply: '' };
  return new Promise((resolve) => {
    safePostRequest('/api/chat_sync', { command: clean, sessionId: 'main' }, (res) => {
      resolve({
        ok: Boolean(res && res.ok === true && res.reply),
        reply: (res && res.reply) ? res.reply : 'Jarvis did not return a result. Check that the core is running.',
        expression: res && res.expression ? res.expression : 'neutral'
      });
    });
  });
});

ipcMain.on('media-control', (_event, payload) => {
  const act = payload && payload.action;
  if (act === 'volume' || act === 'seek' || act === 'shuffle' || act === 'repeat' || act === 'like') {
    try {
      fs.mkdirSync(STORAGE_DIR, { recursive: true });
      fs.writeFileSync(SPOTIFY_ACTION_FILE, JSON.stringify({
        type: act,
        value: payload.value ?? 75,
        position: payload.position ?? 0,
        ts: Date.now() / 1000
      }), 'utf-8');
    } catch {}
  } else {
    safePostRequest('/api/media', { action: act || 'toggle', extra: payload || {} });
  }
});

ipcMain.on('system-action', (_event, act) => {
  if (act === 'lock') {
    if (process.platform === 'win32') exec('rundll32.exe user32.dll,LockWorkStation');
  } else if (act === 'control-app') {
    openControlCenterApp();
  } else if (act === 'stop-speaking') {
    safePostRequest('/api/stop_speaking', {});
  } else if (act === 'relink-spotify') {
    spawnSpotifyDaemonNow();
  } else if (act === 'studio') {
    shell.openExternal('http://127.0.0.1:17780/studio');
  } else if (act === 'quit') {
    fullShutdownAndQuit();
  }
});

app.whenReady().then(async () => {
  installMediaPermissions();
  installApiTokenInjector();
  refreshApiToken(true);
  if (process.platform === 'darwin') {
    try { await systemPreferences.askForMediaAccess('microphone'); } catch {}
  }
  createHudWindow();
  // Refit when a monitor's work area / DPI changes or a display disappears.
  for (const event of ['display-metrics-changed', 'display-added', 'display-removed']) {
    screen.on(event, () => applyHudPosition(uiSettings.hudPosition));
  }
  if (process.argv.includes('--control-center')) {
    setTimeout(() => openControlCenterApp(), 400);
  }
  setTimeout(() => {
    ensureBackendDaemons();
    scheduleDaemonCheck();
  }, 2500);

  // ---------- adaptive daemon polling ----------
  // When the user is idle, check backend daemons less often (30s instead of 5s)
  // to save CPU. When active, check every 5s.
  let daemonCheckTimer = null;
  function scheduleDaemonCheck() {
    if (daemonCheckTimer) { clearTimeout(daemonCheckTimer); daemonCheckTimer = null; }
    if (isQuittingApp) return;
    const idleSec = (Date.now() - lastActivity) / 1000;
    const intervalMs = idleSec >= 60 ? 30000 : 5000;
    daemonCheckTimer = setTimeout(() => {
      if (!isQuittingApp) {
        ensureBackendDaemons();
        scheduleDaemonCheck();
      }
    }, intervalMs);
  }

  // ---------- idle dim / auto-hide ----------
  // Activity is pinged from the renderer via ipcRenderer 'ui-activity' (DOM events).
  let lastActivity = Date.now();
  ipcMain.on('ui-activity', () => { lastActivity = Date.now(); });
  setInterval(() => {
    if (isQuittingApp || !mainWindow || mainWindow.isDestroyed()) return;
    const idleSec = (Date.now() - lastActivity) / 1000;
    if (uiSettings.hudIdleDim) {
      mainWindow.webContents.send('ui-idle-state', { idle: idleSec >= uiSettings.hudIdleSeconds, idleSec });
    }
    if (uiSettings.hudAutoHide && idleSec >= Math.max(30, Number(uiSettings.hudIdleSeconds) * 3) && uiSettings.hudVisible) {
      mainWindow.hide();
      saveUiSettings({ hudVisible: false });
    }
  }, 1000);

  try {
    // Route voice hotkeys to exactly ONE window: the focused Control Center wins,
    // otherwise the HUD. Sending to both made F8 toggle Hands-Free twice (net: no
    // change) and made F9 record the same utterance in two windows.
    const voiceHotkeyTarget = () => {
      if (controlWindow && !controlWindow.isDestroyed() && controlWindow.isVisible() && controlWindow.isFocused()) {
        return controlWindow;
      }
      if (mainWindow && !mainWindow.isDestroyed()) return mainWindow;
      return null;
    };
    globalShortcut.register('F8', () => {
      const target = voiceHotkeyTarget();
      if (target) target.webContents.send('f8-pressed');
    });
    globalShortcut.register('F9', () => {
      const target = voiceHotkeyTarget();
      if (target) target.webContents.send('ptt-pressed');
    });
    globalShortcut.register('Control+Alt+M', () => {
      moveHudToNextDisplay();
    });
    globalShortcut.register('Alt+J', () => {
      openControlCenterApp();
    });
    globalShortcut.register('Control+Alt+H', () => {
      if (!mainWindow || mainWindow.isDestroyed()) return;
      if (uiSettings.hudVisible) {
        mainWindow.hide();
        saveUiSettings({ hudVisible: false });
      } else {
        mainWindow.showInactive();
        saveUiSettings({ hudVisible: true });
      }
    });
    globalShortcut.register('Control+Alt+P', toggleHudPassThrough);
    globalShortcut.register('Control+Alt+C', () => {
      if (!mainWindow || mainWindow.isDestroyed()) return;
      saveUiSettings({ hudCompact: !uiSettings.hudCompact });
      mainWindow.webContents.send('ui-compact-toggle', { compact: uiSettings.hudCompact });
    });
  } catch {};
});
app.on('will-quit', () => {
  try { globalShortcut.unregisterAll(); } catch {}
});
