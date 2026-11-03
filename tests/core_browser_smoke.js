/*
 * Isolated Chromium + real FastAPI/WebSocket integration, with a simulated
 * Electron IPC bridge, synthetic Spotify file, and fake audio device/STT.
 * No actual Electron, microphone, Spotify, Telegram, TTS or cloud is tested.
 *
 * PYTHON=/path/to/python CHROME_PATH=/path/to/chrome npm run test:integration
 * Python needs the requirements (including uvicorn[standard] and numpy).
 * The test refuses to run if port 17780 is occupied, uses a temporary
 * JARVIS_HOME, never prints the local API token, and cleans up on exit.
 */
'use strict';

const assert = require('node:assert/strict');
const { spawn, spawnSync } = require('node:child_process');
const fs = require('node:fs');
const net = require('node:net');
const os = require('node:os');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { chromium } = require('playwright-core');

const ROOT = path.resolve(__dirname, '..');
const BASE = 'http://127.0.0.1:17780';
const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
let checks = 0;
function check(value, message) { assert.ok(value, message); checks++; }
function browserPath() {
  if (process.env.CHROME_PATH) return process.env.CHROME_PATH;
  const found = ['chromium', 'chromium-browser', 'google-chrome', 'google-chrome-stable'].map(name => {
    const result = spawnSync('which', [name], { encoding: 'utf8' });
    return result.status === 0 ? result.stdout.trim() : '';
  }).find(Boolean);
  if (!found) throw new Error('Set CHROME_PATH to an installed Chromium executable.');
  return found;
}
async function ensurePortFree() {
  const probe = net.createServer();
  await new Promise((resolve, reject) => probe.once('error', () => reject(new Error('Port 17780 is in use; refusing to touch an existing Jarvis instance.'))).listen(17780, '127.0.0.1', resolve));
  await new Promise(resolve => probe.close(resolve));
}
async function waitForServer(child, home) {
  const tokenFile = path.join(home, 'storage', 'api_token.txt');
  for (let n = 0; n < 200; n++) {
    if (child.exitCode !== null) throw new Error('Isolated core exited before it was ready; check Python dependencies.');
    if (fs.existsSync(tokenFile)) {
      try {
        const response = await fetch(BASE + '/api/health');
        if (response.ok) return fs.readFileSync(tokenFile, 'utf8').trim();
      } catch (_) { /* server is still starting */ }
    }
    await wait(100);
  }
  throw new Error('Isolated core did not become ready.');
}
function installRealCoreBridge(token) {
  const rawFetch = window.fetch.bind(window);
  window.fetch = (input, init = {}) => {
    const url = typeof input === 'string' ? input : input.url;
    if (/^http:\/\/(127\.0\.0\.1|localhost):17780\//.test(url)) {
      const headers = new Headers(init.headers || (input instanceof Request ? input.headers : undefined));
      headers.set('X-Jarvis-Token', token);
      return rawFetch(input, { ...init, headers });
    }
    // The integration test never contacts an external provider.
    if (/^https?:/.test(url)) return Promise.reject(new Error('External network disabled in integration test'));
    return rawFetch(input, init);
  };
  const NativeSocket = window.WebSocket;
  window.WebSocket = function(url, protocols) {
    const target = new URL(String(url));
    if (target.hostname === '127.0.0.1' && target.port === '17780') target.searchParams.set('token', token);
    return protocols === undefined ? new NativeSocket(target) : new NativeSocket(target, protocols);
  };
  window.WebSocket.prototype = NativeSocket.prototype;
  for (const state of ['CONNECTING', 'OPEN', 'CLOSING', 'CLOSED']) window.WebSocket[state] = NativeSocket[state];
  const listeners = {};
  let settings = { reducedMotion: true, avatarSkin: 'classic', islandRightContent: 'smart', islandShowProgress: true };
  const emit = (channel, payload) => (listeners[channel] || []).forEach(fn => fn({}, payload));
  window.jarvisIpc = {
    on: (channel, fn) => { (listeners[channel] ||= []).push(fn); return () => {}; },
    send: () => {},
    invoke: async (channel, value) => {
      if (channel === 'get-ui-settings') return { ...settings };
      if (channel === 'save-ui-settings') { settings = { ...settings, ...value }; emit('ui-settings-update', settings); return { ...settings }; }
      if (channel === 'get-spotify-status') return (await (await window.fetch('http://127.0.0.1:17780/api/media/status')).json()).spotify;
      return {};
    }
  };
  window.jarvisBridge = { isElectron: false, platform: 'test' };
  // In the real app Electron's main process reads the daemon's status file and
  // emits these ticks. Here the simulated bridge polls the real core instead.
  window.__pollRealSpotify = async () => {
    const response = await window.fetch('http://127.0.0.1:17780/api/media/status');
    const data = await response.json();
    emit('spotify-tick', data.spotify);
  };
  setInterval(() => window.__pollRealSpotify().catch(() => {}), 700);
}

(async () => {
  let child, browser, home;
  try {
    await ensurePortFree();
    home = fs.mkdtempSync(path.join(os.tmpdir(), 'jarvis-integration-'));
    const localPython = process.platform === 'win32' ? path.join(ROOT, '.venv', 'Scripts', 'python.exe') : path.join(ROOT, '.venv', 'bin', 'python');
    const python = process.env.PYTHON || (fs.existsSync(localPython) ? localPython : 'python3');
    const pythonPath = [ROOT, process.env.PYTHONPATH || ''].filter(Boolean).join(path.delimiter);
    child = spawn(python, ['-u', 'tests/core_integration_server.py'], {
      cwd: ROOT, env: { ...process.env, JARVIS_HOME: home, PYTHONPATH: pythonPath }, stdio: 'ignore'
    });
    const token = await waitForServer(child, home);
    const headers = { 'X-Jarvis-Token': token };
    const request = async (url, body) => fetch(BASE + url, body === undefined ? { headers } : {
      method: 'POST', headers: { ...headers, 'Content-Type': 'application/json' }, body: JSON.stringify(body)
    });
    check((await fetch(BASE + '/api/status')).status === 401, 'Real core rejects unauthenticated API requests');
    check((await request('/api/status')).ok, 'Real core accepts authenticated API requests');

    const statusPath = path.join(home, 'storage', 'spotify_status.json');
    const syntheticSpotify = { connected: true, active: true, is_playing: true, title: 'Synthetic Song', artist: 'Test Artist',
      position: 3, duration: 160, lyrics: [{ t: 0, text: 'Synthetic lyric, no Spotify account' }], updatedAtMs: Date.now() };
    fs.writeFileSync(statusPath, JSON.stringify(syntheticSpotify));
    browser = await chromium.launch({ executablePath: browserPath(), headless: true, args: ['--no-sandbox', '--disable-dev-shm-usage', '--disable-gpu'] });
    const context = await browser.newContext({ viewport: { width: 1340, height: 830 }, reducedMotion: 'reduce' });
    await context.addInitScript(installRealCoreBridge, token);
    await context.addInitScript(() => {
      const original = HTMLCanvasElement.prototype.getContext;
      HTMLCanvasElement.prototype.getContext = function(kind, ...args) {
        return String(kind).includes('webgl') ? null : original.call(this, kind, ...args);
      };
    });
    const hud = await context.newPage();
    const control = await context.newPage();
    const errors = [];
    hud.on('pageerror', e => errors.push('HUD: ' + e.message));
    control.on('pageerror', e => errors.push('Control: ' + e.message));
    await hud.goto(pathToFileURL(path.join(ROOT, 'hud_app', 'index.html')).href, { waitUntil: 'domcontentloaded' });
    await control.goto(pathToFileURL(path.join(ROOT, 'hud_app', 'control.html')).href, { waitUntil: 'domcontentloaded' });
    await hud.waitForFunction(() => document.querySelector('#islandShell').dataset.assistantState === 'idle');
    await hud.waitForFunction(() => document.querySelector('#islandTrackName').textContent.includes('Synthetic Song'));
    check((await hud.locator('#lyricOrTitleText').textContent()).includes('Synthetic lyric'), 'Actual HUD renders synthetic Spotify data read by the real core');
    check(await hud.locator('#islandTailLabel').textContent() === 'NOW PLAYING', 'Actual HUD displays the playing readout');

    await control.locator('#nav_expr').click();
    await control.locator('#exprGrid [data-id="love"]').click();
    await hud.waitForFunction(() => document.querySelector('#avatarLive svg[data-avatar-base]').getAttribute('data-expression') === 'love');
    check(true, 'Control Center expression selection reaches the HUD through real HTTP and WebSocket');
    await request('/api/expression', { expression: 'sad', durationSec: 1 });
    await hud.waitForFunction(() => document.querySelector('#avatarLive svg[data-avatar-base]').getAttribute('data-expression') === 'sad');
    await hud.waitForFunction(() => document.querySelector('#avatarLive svg[data-avatar-base]').getAttribute('data-expression') !== 'sad', null, { timeout: 6000 });
    check(true, 'A real timed expression expires on the live HUD');

    const pcm = Buffer.from(new Float32Array(1600).buffer).toString('base64');
    const pcmResult = await (await request('/api/audio_phrase', { pcm_b64: pcm, force_execute: true, wait: true })).json();
    check(pcmResult.ok && !pcmResult.heard && pcmResult.engine === 'synthetic_silence', 'Synthetic PCM traverses the real audio endpoint without hardware or cloud STT');
    const listeningRequest = request('/api/voice/listen_once', { duration: 1.5 });
    await hud.waitForFunction(() => document.querySelector('#islandShell').dataset.assistantState === 'listening', null, { timeout: 5000 });
    check(true, 'Confirmed synthetic host capture propagates as listening over the real WebSocket');
    const listeningResult = await (await listeningRequest).json();
    check(listeningResult.ok && !listeningResult.heard, 'Synthetic host capture returns silence');
    await hud.waitForFunction(() => document.querySelector('#islandShell').dataset.assistantState === 'idle', null, { timeout: 5000 });
    check(true, 'The real host-capture endpoint returns the HUD to standby');

    await control.locator('#nav_notes').click();
    await control.locator('#remTextInp').fill('Integration reminder');
    await control.locator('button[onclick="ccAddReminder()"]').click();
    await control.waitForFunction(() => document.body.textContent.includes('Integration reminder'));
    const reminders = await (await request('/api/reminders')).json();
    check(reminders.reminders.some(r => r.text === 'Integration reminder'), 'A Control Center reminder is persisted by the real core');
    fs.writeFileSync(statusPath, JSON.stringify({ connected: true, active: false, playing: false, title: '', updatedAtMs: Date.now() }));
    await wait(250);
    await hud.evaluate(async () => { await window.__pollRealSpotify(); await window.jarvisIpc.invoke('save-ui-settings', { emptySongFill: 'agenda' }); });
    await hud.waitForFunction(() => document.querySelector('#lyricOrTitleText').textContent.includes('Integration reminder'));
    check(true, 'The no-song reminder filler reads the saved reminder from the real API');

    await control.locator('#nav_memory').click();
    await control.waitForSelector('.memory-fallback-node');
    await control.locator('#memLabelInp').fill('Research: Integration note');
    await control.locator('#memDetailInp').fill('Persisted by the actual backend');
    await control.locator('button[onclick="addMemoryNodeUI()"]').click();
    await control.waitForFunction(() => [...document.querySelectorAll('.memory-fallback-node')].some(n => n.textContent.includes('Research: Integration note')));
    await control.locator('.memory-fallback-node').filter({ hasText: 'Research: Integration note' }).click();
    check((await control.locator('#memInspector').textContent()).includes('Persisted by the actual backend'), 'Memory add and selection work against the real core');
    await control.locator('#memInspector button').click();
    await control.waitForFunction(() => ![...document.querySelectorAll('.memory-fallback-node')].some(n => n.textContent.includes('Research: Integration note')));
    check(!(await (await request('/api/memory')).json()).memory.nodes.some(n => n.label === 'Research: Integration note'), 'Memory delete persists on the real core');
    check(errors.length === 0, `No renderer errors during real-core integration: ${errors.join('; ')}`);
    await context.close();
    console.log(`core/browser integration: ${checks} checks passed (real HTTP/WebSocket, synthetic devices and IPC)`);
  } catch (error) {
    console.error('core/browser integration FAILED:', error && (error.stack || error.message || error));
    process.exitCode = 1;
  } finally {
    if (browser) await browser.close();
    if (child && child.exitCode === null) {
      child.kill('SIGTERM');
      await Promise.race([new Promise(resolve => child.once('exit', resolve)), wait(4000)]);
      if (child.exitCode === null) child.kill('SIGKILL');
    }
    if (home) fs.rmSync(home, { recursive: true, force: true });
  }
})();
