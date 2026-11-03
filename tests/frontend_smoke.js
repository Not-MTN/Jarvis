/* eslint-disable no-console */
/*
 * Offline DOM smoke test for the Electron HUD and Control Center.
 *
 * This does NOT emulate a real GPU, microphone or Electron shell. It does run
 * every renderer script against a jsdom DOM, clicks every static button, and
 * verifies the data/UI contracts that were previously only claimed in prose:
 * Shared avatar, Spotify/lyrics, empty-song filler, voice diagnostics,
 * settings sync, CSS containment and IPC whitelisting.
 *
 * Run with: npm run test:frontend   (requires jsdom in devDependencies)
 */
'use strict';

const assert = require('assert');
const fs = require('fs');
const path = require('path');
const { JSDOM, ResourceLoader, VirtualConsole } = require('jsdom');

const ROOT = path.resolve(__dirname, '..');
const HUD = path.join(ROOT, 'hud_app');
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const results = [];

function check(condition, message) {
  assert.ok(condition, message);
  results.push(message);
}

function includes(haystack, needle, message) {
  check(String(haystack || '').includes(needle), `${message} (expected ${JSON.stringify(needle)}, got ${JSON.stringify(String(haystack || '').slice(0, 180))})`);
}

// ------------------------------------------------------------------ pure modules
function testPureModules() {
  const Shared = require(path.join(HUD, 'jarvis-shared.js'));
  const Voice = require(path.join(HUD, 'voice-engine.js'));

  check(Shared.SKINS.length === 24, 'Shared exposes 24 avatar skins');
  check(Shared.EXPRESSIONS.length === 17, 'Shared exposes 17 expressions');
  check(Shared.EMPTY_FILLS.length === 6, 'Shared exposes 6 empty-song fillers');
  check(Shared.EMPTY_FILLS.some((f) => f.id === 'clock'), 'Clock/date is an empty-song filler option');
  check(Boolean(Shared.SKIN_BY_ID.classic), 'Classic avatar is available');
  check(Shared.skinColor('classic') === '#00F0FF', 'Classic avatar keeps its cyan visor');
  includes(Shared.skinSvg('classic', '#00F0FF', 66), '<svg', 'Shared renders classic avatar SVG');
  const exactAvatar = Shared.avatarSvg('classic', '#00F0FF', 76, { expr: 'listening', uid: 'test' });
  includes(exactAvatar, 'data-skin="classic"', 'Shared avatar SVG identifies the equipped skin');
  includes(exactAvatar, 'data-expression="listening"', 'Shared avatar SVG carries the live expression');
  includes(exactAvatar, 'data-expression="listening"', 'Shared avatar SVG carries the live expression');
  includes(exactAvatar, 'xmlns="http://www.w3.org/2000/svg"', 'Shared avatar SVG is valid as a standalone data URI');
  includes(Shared.skinSvg('classic', '#00F0FF', 66), 'class="skin-eye"', 'Shared avatar eyes are individually addressable');
  includes(Shared.skinSvg('classic', '#00F0FF', 66), 'class="skin-eye"', 'Shared avatar eyes are individually addressable');
  includes(exactAvatar, 'class="skin-blush"', 'Shared avatar keeps cute blush details');
  includes(exactAvatar, 'class="skin-eye-shine"', 'Shared avatar eyes have highlights');
  includes(exactAvatar, 'class="avatar-body"', 'Shared avatar has a separately animatable body group');
  includes(exactAvatar, 'class="avatar-reaction"', 'Shared avatar has a physical reaction group');
  includes(exactAvatar, 'class="avatar-face-rig"', 'Shared avatar keeps one continuously deforming face rig');
  includes(exactAvatar, 'avatar-brow-left', 'Shared face rig has movable brows');
  includes(exactAvatar, 'avatar-eye-left', 'Shared face rig has individually deformable eyes');
  includes(exactAvatar, 'avatar-pupil', 'Shared face rig has scalable pupils');
  check(Object.keys(Shared.FACE_PARAMS).length === Shared.EXPRESSIONS.length, 'Shared exposes parameters for all 17 expressions');
  check(Shared.faceParams('wink').rightEye < 0.2 && Shared.faceParams('surprised').mouthOpen > 1, 'Expressions deform facial features instead of swapping icons');
  check(!exactAvatar.includes('avatar-expression-layer'), 'Shared no longer uses discrete icon-like expression layers');
  check(exactAvatar.includes('avatar-head') && !exactAvatar.includes('skin-sparkles'), 'Shared avatar has a trackable head group without decorative sparkles');
  const dizzyAvatar = Shared.avatarSvg('classic', '#00F0FF', 76, { expr: 'dizzy', uid: 'dizzy-test' });
  check(dizzyAvatar.includes('avatar-dizzy-eye') && dizzyAvatar.includes('avatar-dizzy-stars'), 'Dizzy expression uses spiral eyes and tiny stars');
  const allExprSvgs = Shared.EXPRESSIONS.map(e => Shared.avatarSvg('classic', '#00F0FF', 96, { expr: e.id, uid: 'all_' + e.id }));
  check(new Set(allExprSvgs).size === Shared.EXPRESSIONS.length, 'All 17 expressions render visibly distinct SVG faces');
  check(allExprSvgs.every(svg => svg.includes('skin-eye') && svg.includes('skin-mouth')), 'Every expression keeps addressable eyes and mouth');
  check(dizzyAvatar.includes('data-expression="dizzy"') && dizzyAvatar.includes('avatar-dizzy-eye'), 'Dizzy expression hides normal eyes behind spirals');
  const canonicalRepeat = Shared.normalizeSpotify({ repeat: 'all', active: true, updatedAtMs: Date.now() });
  check(canonicalRepeat.repeat === 'context', 'normalizeSpotify canonicalizes repeat-all state');
  check(Shared.normalizeSpotify({ repeat: 'one', active: true, updatedAtMs: Date.now() }).repeat === 'track', 'normalizeSpotify canonicalizes repeat-one state');

  const now = Date.now();
  const sp = Shared.normalizeSpotify({
    track: 'Sunflower', artist: 'Post Malone', playing: true, active: true,
    cover_url: 'data:image/jpeg;base64,AAA', position_sec: 12.4, duration_sec: 158,
    lyrics: [{ t: 0, text: 'First line' }, { t: 8, text: 'Second line' }],
    current_lyric: 'Second line', updatedAtMs: now, connected: true
  });
  check(sp.state === 'playing' && sp.title === 'Sunflower' && sp.is_playing === true, 'normalizeSpotify accepts the legacy daemon payload');
  check(sp.current_lyric === 'Second line' && sp.hasLyrics === true, 'normalizeSpotify preserves synced lyrics');
  check(sp.cover_url.startsWith('data:image'), 'normalizeSpotify preserves cover art');
  check(Shared.spotifyLabel(sp).text === 'Spotify connected', 'Connected Spotify gets a connected label');
  check(Shared.spotifyLabel(Shared.normalizeSpotify(null, { fresh: false })).text === 'Spotify not connected', 'Offline daemon gets an actionable not-connected label');

  check(typeof Voice.Engine === 'function', 'Voice engine exports Engine');
  check(typeof Voice.float32ToBase64(new Float32Array([0, 1, -1])) === 'string', 'PCM base64 helper works');
  check(Voice.downsample(new Float32Array(48000), 48000).length === 16000, '48 kHz audio downsamples to 16 kHz');
  const engine = new Voice.Engine({});
  check(engine.status().mode === 'off', 'A fresh voice engine starts off');
  engine.stop();
  check(true, 'Voice engine can be stopped without a microphone');
}

// --------------------------------------------------------------------- jsdom rig
function makeCtx(canvas) {
  const store = { canvas };
  return new Proxy(store, {
    get(target, key) {
      if (key in target) return target[key];
      if (typeof key === 'symbol') return undefined;
      if (key === 'measureText') return () => ({ width: 40 });
      if (key === 'createLinearGradient' || key === 'createRadialGradient') return () => ({ addColorStop() {} });
      if (key === 'createPattern') return () => ({});
      if (key === 'getImageData' || key === 'createImageData') return () => ({ data: new Uint8ClampedArray(4), width: 1, height: 1 });
      return () => {};
    },
    set(target, key, value) { target[key] = value; return true; }
  });
}

class Param {
  constructor(value) { this.value = value; }
  setValueAtTime() {} linearRampToValueAtTime() {} exponentialRampToValueAtTime() {} setTargetAtTime() {}
}
class AudioNodeStub {
  constructor() {
    this.gain = new Param(1); this.frequency = new Param(440); this.Q = new Param(1);
    this.pan = new Param(0); this.threshold = new Param(0); this.knee = new Param(0);
    this.ratio = new Param(1); this.attack = new Param(0); this.release = new Param(0);
    this.playbackRate = new Param(1); this.type = 'sine'; this.buffer = null; this.loop = false;
    this.onaudioprocess = null; this.fftSize = 2048;
  }
  connect() {} disconnect() {} start() {} stop() {} getFloatTimeDomainData() {} getByteTimeDomainData() {}
}
class AudioContextStub {
  constructor() { this.sampleRate = 48000; this.currentTime = 0; this.state = 'running'; this.destination = new AudioNodeStub(); }
  createGain() { return new AudioNodeStub(); }
  createOscillator() { return new AudioNodeStub(); }
  createBufferSource() { return new AudioNodeStub(); }
  createBiquadFilter() { return new AudioNodeStub(); }
  createStereoPanner() { return new AudioNodeStub(); }
  createDynamicsCompressor() { return new AudioNodeStub(); }
  createAnalyser() { return new AudioNodeStub(); }
  createMediaStreamSource() { return new AudioNodeStub(); }
  createScriptProcessor() { return new AudioNodeStub(); }
  createWaveShaper() { return new AudioNodeStub(); }
  createDelay() { return new AudioNodeStub(); }
  createConvolver() { return new AudioNodeStub(); }
  createBuffer(_channels, length, rate) {
    return { length, duration: length / rate, getChannelData: () => new Float32Array(length) };
  }
  resume() { return Promise.resolve(); } suspend() { return Promise.resolve(); } close() { return Promise.resolve(); }
}

class LocalLoader extends ResourceLoader {
  fetch(url, options) {
    if (/^(file|data):/i.test(url)) return super.fetch(url, options);
    // Never touch the network in tests; external CDN scripts are irrelevant here.
    return Promise.resolve(Buffer.from('/* external script skipped in offline DOM test */\n'));
  }
}

function jsonResponse(data, status = 200) {
  return {
    ok: status >= 200 && status < 300, status,
    headers: { get: () => 'application/json' },
    json: async () => data,
    text: async () => JSON.stringify(data),
    blob: async () => new Blob([JSON.stringify(data)], { type: 'application/json' }),
    arrayBuffer: async () => new ArrayBuffer(8),
    clone() { return jsonResponse(data, status); }
  };
}

function prepare(window, state) {
  const storage = {};
  Object.defineProperty(window, 'localStorage', {
    configurable: true,
    value: {
      getItem: (k) => (k in storage ? storage[k] : null),
      setItem: (k, v) => { storage[k] = String(v); },
      removeItem: (k) => { delete storage[k]; },
      clear: () => Object.keys(storage).forEach((k) => delete storage[k])
    }
  });

  window.HTMLCanvasElement.prototype.getContext = function getContext() {
    if (!this.__ctx) this.__ctx = makeCtx(this);
    return this.__ctx;
  };
  Object.defineProperty(window.HTMLElement.prototype, 'offsetParent', {
    configurable: true,
    get() { return this.ownerDocument.body; }
  });
  window.Element.prototype.scrollIntoView = function scrollIntoView() {};
  window.Element.prototype.scrollTo = function scrollTo() {};
  window.HTMLElement.prototype.scrollTo = function scrollTo() {};

  let rafs = 0;
  window.requestAnimationFrame = (cb) => {
    setTimeout(() => cb(window.performance.now()), 0);
    return ++rafs;
  };
  window.cancelAnimationFrame = () => {};
  window.requestIdleCallback = (cb) => setTimeout(() => cb({ didTimeout: false, timeRemaining: () => 10 }), 0);
  window.cancelIdleCallback = () => {};
  window.matchMedia = (q) => ({ matches: false, media: q, addListener() {}, removeListener() {}, addEventListener() {}, removeEventListener() {} });
  window.ResizeObserver = class { observe() {} unobserve() {} disconnect() {} };
  window.IntersectionObserver = class { observe() {} unobserve() {} disconnect() {} };
  window.Notification = class {
    static permission = 'granted';
    static requestPermission = async () => 'granted';
    constructor() {} close() {}
  };
  window.alert = () => {};
  window.confirm = () => true;
  window.prompt = () => '';
  window.open = () => null;
  window.AudioContext = AudioContextStub;
  window.webkitAudioContext = AudioContextStub;
  window.HTMLMediaElement.prototype.play = () => Promise.resolve();
  window.HTMLMediaElement.prototype.pause = () => {};
  window.HTMLMediaElement.prototype.load = () => {};
  Object.defineProperty(window.navigator, 'mediaDevices', {
    configurable: true,
    value: { getUserMedia: async () => { throw new Error('test: no real microphone'); }, enumerateDevices: async () => [] }
  });
  Object.defineProperty(window.navigator, 'permissions', {
    configurable: true,
    value: { query: async () => ({ state: 'granted' }) }
  });
  Object.defineProperty(window.navigator, 'clipboard', {
    configurable: true,
    value: { writeText: async () => {}, readText: async () => '' }
  });
  window.SpeechRecognition = undefined;
  window.webkitSpeechRecognition = undefined;
  window.speechSynthesis = { getVoices: () => [], speak() {}, cancel() {}, speaking: false };
  window.SpeechSynthesisUtterance = class { constructor(text) { this.text = text; } };
  window.MediaRecorder = class { constructor() {} start() {} stop() {} };
  if (typeof window.URL.createObjectURL !== 'function') window.URL.createObjectURL = () => 'blob:test';
  if (typeof window.URL.revokeObjectURL !== 'function') window.URL.revokeObjectURL = () => {};

  window.WebSocket = class MockWebSocket {
    constructor(url) {
      this.url = String(url); this.readyState = 1; this.OPEN = 1;
      this.onopen = null; this.onmessage = null; this.onclose = null; this.onerror = null;
      state.sockets.push(this);
      setTimeout(() => { if (this.onopen) this.onopen({}); }, 0);
    }
    addEventListener() {} removeEventListener() {}
    send(data) { state.wsSends.push(String(data)); }
    close() { this.readyState = 3; }
    emit(data) { if (this.onmessage) this.onmessage({ data: JSON.stringify(data) }); }
  };
  window.WebSocket.OPEN = 1;
  window.EventSource = class { constructor() {} close() {} addEventListener() {} };

  const uiSettings = {
    avatarSkin: 'classic', skinSchemaVersion: 2, emptySongFill: 'status',
    reducedMotion: false, hudPosition: 'top-center', hudOpacity: 0.95,
    glowIntensity: 0.38, pillHeight: 76, lyricFontSize: 15,
    borderWidth: 1.5, vinylSpeed: 6.5, customAccentHex: '#00F0FF', fontScale: 1,
    themePreset: 'stark_cyan', eyeTracking: true, islandLyricsEnabled: true,
    islandStableWidth: true, islandMaxWidth: 1190, islandMinWidth: 520, expandedWidth: 1080,
    avatarSize: 60, deckAvatarSize: 210, coverSize: 44, flowHeight: 34,
    flowCount: 7, showIslandAvatar: true, showIslandCover: true,
    showIslandFlows: true, showIslandClock: true, showIslandDate: true,
    showDeckAvatar: true, islandBlur: 24, islandGap: 10, islandPadding: 10,
    lyricAlign: 'left', clock24Hour: false, dateFormat: 'short',
    rhythmSync: true, rhythmBpm: 0, flowSensitivity: 1, dizzyPokes: 5
  };
  const playingSpotify = () => ({
    connected: true, state: 'playing', active: true, playing: true, is_playing: true,
    title: 'Sunflower', track: 'Sunflower', artist: 'Post Malone',
    cover_url: 'data:image/jpeg;base64,AAA', position: 12.4, position_sec: 12.4,
    duration: 158, duration_sec: 158,
    lyrics: [{ t: 0, text: 'First line' }, { t: 8, text: 'Second line' }],
    current_lyric: 'Second line', hasLyrics: true, volume: 75,
    shuffle: false, repeat: 'off', liked: false, bpm: 118,
    updatedAtMs: Date.now(), source: 'test'
  });

  window.fetch = async (url, opts) => {
    const method = (opts && opts.method) || 'GET';
    let body = {};
    try { body = opts && opts.body ? JSON.parse(opts.body) : {}; } catch (_) { body = {}; }
    const entry = { url: String(url), method, body };
    state.fetches.push(entry);
    const u = entry.url;
    if (u.includes('/api/status')) return jsonResponse({ ok: true, state: { mode: 'idle', wakeEnabled: true, conversationMode: false }, spotify: playingSpotify(), focus: {}, telegramAuth: false, progress: {} });
    if (u.includes('/api/wake')) return jsonResponse({ ok: true, enabled: true, wakeEnabled: true, canHear: false, dependenciesReady: false, sttReady: false });
    if (u.includes('/api/voice/diagnose')) return jsonResponse({ ok: false, sttReady: false, ttsReady: true, wakeEnabled: true, problems: ['No local STT engine'], fixes: ['Install faster-whisper or add a Groq/OpenAI key'], wake: { canHear: false }, micDevices: [] });
    if (u.includes('/api/voice/status')) return jsonResponse({ ok: true, wakeEnabled: true, wakePhrase: 'jarvis', conversationMode: false, sttEngines: [], ttsEngines: [], micDevices: [], voices: [] });
    if (u.includes('/api/conversation_mode')) return jsonResponse({ ok: true, conversationMode: Boolean(body.enable) });
    if (u.includes('/api/options')) return jsonResponse({ ok: true, options: { ...body, persona_address: 'sir', response_verbosity: 'balanced' } });
    if (u.includes('/api/expressions')) return jsonResponse({ ok: true, expressions: [{ id: 'neutral', label: 'Calm Standby', icon: '◉', color: '#00F0FF', description: 'Attentive visor.' }] });
    if (u.includes('/api/lyrics')) return jsonResponse({ ok: true, lyrics: [] });
    if (u.includes('/api/audio_phrase')) return jsonResponse({ ok: true, text: '', reply: '', heard: false });
    if (u.includes('/api/voice/transcribe_text')) return jsonResponse({ ok: true, reply: 'At your service.' });
    if (u.includes('/api/voice/listen_once')) return jsonResponse({ ok: true, text: '', reply: '' });
    return jsonResponse({ ok: true });
  };

  const listeners = {};
  window.jarvisIpc = {
    invoke: async (channel, payload) => {
      state.ipcCalls.push({ channel, payload });
      if (channel === 'get-ui-settings') return { ...uiSettings };
      if (channel === 'get-spotify-status') return playingSpotify();
      if (channel === 'save-ui-settings') return { ...uiSettings, ...(payload || {}) };
      if (channel === 'relink-spotify') return { ok: true, message: 'Spotify link refreshed.', spotify: playingSpotify() };
      if (channel === 'jarvis-chat') return { ok: true, reply: 'At your service.' };
      return null;
    },
    send: (channel, payload) => { state.ipcCalls.push({ channel, payload }); },
    on: (channel, cb) => { (listeners[channel] = listeners[channel] || []).push(cb); },
    once: (channel, cb) => { (listeners[channel] = listeners[channel] || []).push(cb); },
    removeListener: () => {}
  };
  window.dispatchIpc = (channel, payload) => (listeners[channel] || []).forEach((cb) => cb({ sender: {} }, payload));

  // External modules assign to window.JarvisShared / window.JarvisVoice. Intercept
  // those assignments so we can count exact gallery-avatar SVGs and neutralize mic capture.
  Object.defineProperty(window, 'JarvisShared', {
    configurable: true,
    get() { return this.__JarvisShared; },
    set(value) {
      const original = value.avatarSvg;
      value.avatarSvg = function countedAvatarSvg(...args) {
        state.sharedSvgs += 1;
        return original.apply(this, args);
      };
      this.__JarvisShared = value;
    }
  });
  Object.defineProperty(window, 'JarvisVoice', {
    configurable: true,
    get() { return this.__JarvisVoice; },
    set(value) {
      const proto = value.Engine.prototype;
      const originalStop = proto.stop;
      proto.requestPermission = async function requestPermission() {
        state.permissionRequests += 1;
        return { ok: true };
      };
      proto.start = async function start(mode) {
        state.voiceStarts.push(mode);
        return { ok: true, path: 'test_browser', mode, reason: 'test' };
      };
      proto.status = function status() { return { mode: 'idle', path: null, active: false }; };
      proto.stop = function countedStop(...args) {
        state.voiceStops += 1;
        return originalStop.apply(this, args);
      };
      this.__JarvisVoice = value;
    }
  });

  window.addEventListener('error', (event) => {
    state.errors.push('error: ' + (event.message || (event.error && event.error.stack) || String(event.error)));
  });
  window.addEventListener('unhandledrejection', (event) => {
    state.errors.push('rejection: ' + ((event.reason && (event.reason.stack || event.reason.message)) || String(event.reason)));
  });
}

async function loadPage(relativePath) {
  const state = {
    errors: [], jsdomErrors: [], fetches: [], ipcCalls: [], wsSends: [], sockets: [],
    sharedSvgs: 0, voiceStarts: [], voiceStops: 0, permissionRequests: 0
  };
  const virtualConsole = new VirtualConsole();
  virtualConsole.on('jsdomError', (err) => {
    if (!/Could not load script/i.test(err.message)) state.jsdomErrors.push(err.message);
  });
  const file = path.join(ROOT, relativePath);
  const dom = await JSDOM.fromFile(file, {
    resources: new LocalLoader(),
    runScripts: 'dangerously',
    pretendToBeVisual: true,
    url: 'file://' + file,
    virtualConsole,
    beforeParse(window) { prepare(window, state); }
  });
  await new Promise((resolve) => {
    if (dom.window.document.readyState === 'complete') resolve();
    else dom.window.addEventListener('load', resolve);
  });
  await sleep(260);
  return { dom, state };
}

function buttonCoverage(document, inlineScript) {
  const unwired = [];
  for (const button of document.querySelectorAll('button')) {
    const hasData = [...button.attributes].some((attr) => attr.name.startsWith('data-'));
    const hasInline = button.hasAttribute('onclick');
    const hasIdReference = button.id && (
      inlineScript.includes(`getElementById('${button.id}')`) ||
      inlineScript.includes(`$id('${button.id}')`) ||
      inlineScript.includes(`#${button.id}`) ||
      inlineScript.includes(`"${button.id}"`) ||
      inlineScript.includes(`'${button.id}'`)
    );
    if (!hasData && !hasInline && !hasIdReference) {
      unwired.push(button.id || button.textContent.trim().slice(0, 30) || button.outerHTML.slice(0, 80));
    }
  }
  return unwired;
}

function cssContainmentChecks(window, document, pageName) {
  const style = (selector) => window.getComputedStyle(document.querySelector(selector));
  if (pageName === 'index.html') {
    for (const selector of ['#islandShell', '.deck-pane', '.music-grid', '.quick-chips', '.island-line', '#deckEmptyFill']) {
      const el = document.querySelector(selector);
      check(Boolean(el), `${pageName}: ${selector} exists`);
      const cs = style(selector);
      check(cs.overflow === 'hidden', `${pageName}: ${selector} clips overflow`);
      check(cs.boxSizing === 'border-box', `${pageName}: ${selector} includes padding in its box`);
    }
    if (process.env.JARVIS_DEBUG_CSS) {
      for (const selector of ['.deck-pane', '.music-grid', '.quick-chips', '#lyricOrTitle']) {
        const cs = style(selector);
        console.log('CSS', selector, JSON.stringify({ minWidth: cs.minWidth, flexWrap: cs.flexWrap, textOverflow: cs.textOverflow, overflow: cs.overflow }));
      }
    }
    check(['0px', '0', 'min(0px'].includes(style('.deck-pane').minWidth) || style('.deck-pane').minWidth.includes('0px'), 'HUD deck pane can shrink without overflowing');
    check(['0px', '0', 'min(0px'].includes(style('.music-grid').minWidth) || style('.music-grid').minWidth.includes('0px'), 'HUD music grid can shrink without overflowing');
    check(style('.quick-chips').flexWrap === 'wrap', 'HUD quick chips wrap instead of escaping their box');
    check(style('#lyricOrTitle').textOverflow === 'ellipsis', 'Island lyric/title line clamps long text');
  } else {
    check(style('body').overflow === 'hidden', 'Control Center body does not scroll out of its window');
    if (process.env.JARVIS_DEBUG_CSS) {
      for (const selector of ['body', '#ccMain', '.row']) {
        const cs = style(selector);
        console.log('CSS', selector, JSON.stringify({ minWidth: cs.minWidth, overflow: cs.overflow, overflowY: cs.overflowY }));
      }
    }
    check(['0px', '0'].includes(style('#ccMain').minWidth) || style('#ccMain').minWidth.includes('0px'), 'Control Center main viewport can shrink without overflow');
    check(['0px', '0'].includes(style('.row').minWidth) || style('.row').minWidth.includes('0px'), 'Control Center rows can shrink without overflow');
  }
}

async function clickAllButtons(window, document, state, pageName) {
  let clicked = 0;
  for (const button of document.querySelectorAll('button')) {
    try { button.click(); clicked += 1; } catch (err) {
      state.errors.push(`click ${button.id || button.textContent.trim().slice(0, 20)}: ${err.message}`);
    }
  }
  await sleep(180);
  check(clicked > 20, `${pageName}: clicked ${clicked} static buttons`);
  check(state.errors.length === 0, `${pageName}: all button clicks are error-free (${state.errors.slice(0, 4).join(' | ')})`);
}

// ------------------------------------------------------------------------ HUD
async function testHud() {
  const { dom, state } = await loadPage('hud_app/index.html');
  const { window } = dom;
  const document = window.document;
  const $ = (id) => document.getElementById(id);
  const text = (id) => ($(id) ? $(id).textContent : '');
  try {

  check(Boolean(window.JarvisShared), 'HUD loads the Shared avatar/Spotify module');
  check(Boolean(window.JarvisVoice), 'HUD loads the voice engine');
  check(state.errors.length === 0 && state.jsdomErrors.length === 0, `HUD scripts load without runtime errors (${state.errors.concat(state.jsdomErrors).slice(0, 3).join(' | ')})`);
  check(state.sharedSvgs > 0, 'HUD renders the exact Shared gallery avatar SVG');
  includes(text('personaTag'), 'JARVIS', 'HUD persona tag renders');

  const inlineScript = [...document.querySelectorAll('script:not([src])')].map((s) => s.textContent).join('\n');
  const unwired = buttonCoverage(document, inlineScript);
  check(unwired.length === 0, `Every HUD button has a handler (${unwired.slice(0, 5).join(', ')})`);
  cssContainmentChecks(window, document, 'index.html');

  check(!$('particleCanvas'), 'Cursor-following particle canvas is removed from the HUD');
  check(!/particleCanvas|AMBIENT PARTICLE FIELD/.test(inlineScript), 'Cursor-following particle script is removed from the HUD');
  check(Boolean($('avatarArt')) && Boolean($('avatarLive')) && Boolean($('avatarOrbBtn')), 'Collapsed Dynamic Island shows the one morphing avatar');
  check(!$('deckAvatarBtn') && !$('deckAvatarArt') && !$('deckAvatarLive'), 'Expanded HUD does not create a second avatar');
  check(document.querySelectorAll('.avatar-svg-host').length === 1, 'Exactly one avatar SVG host exists in the HUD');
  includes($('avatarArtImg').getAttribute('src'), 'avatar-classic.svg', 'Morphing avatar fallback points at the local SVG');
  check(Boolean($('avatarLive').querySelector('svg')), 'Morphing avatar upgrades the static fallback to an inline gallery SVG');
  check($('avatarLive').querySelector('svg').getAttribute('data-skin') === 'classic', 'HUD opens with Sentinel Prime as the default avatar');
  check(Boolean($('avatarLive').querySelector('.skin-blush')) && Boolean($('avatarLive').querySelector('.skin-eye')), 'Live HUD avatar keeps addressable face details');
  check(!$('hudAmbient') && !$('avatarMoodBubble') && !$('hudPulseLine'), 'Expanded HUD strips ambient effects, mood bubble and living cards');
  check(!$('avatarStage') && Boolean(document.querySelector('.avatar-head')), 'Expanded HUD has no stage but keeps a trackable head group');
  check(!document.querySelector('.companion-ribbon') && !document.querySelector('.lyrics-visualizer'), 'Expanded HUD removes companion ribbon and lyric waveform');
  check(!$('islandShell').dataset.pane && !document.querySelector('[data-scene]'), 'Expanded HUD has no scene labels or pane-tinted ambience');
  check($('avatarLive').querySelector('.skin-eye') && !$('avatarLive').querySelector('.skin-sparkles'), 'Morphing avatar keeps expressive eyes but drops sparkles');
  check(!$('deckAvatarName') && !$('deckAvatarHint') && !document.body.textContent.includes('Equipped · Classic'), 'Open HUD removes the text label behind the avatar');

  check(document.querySelectorAll('#islandBar button').length === 1 && Boolean($('avatarOrbBtn')), 'Compact Dynamic Island has only the one morphing avatar button');
  check(document.documentElement.innerHTML.includes('padding: 4px 8px 4px calc(var(--avatar-size) + 8px)'), 'Compact Island reserves its own space for the morphing avatar');
  check(document.documentElement.innerHTML.includes('#islandShell.expanded #miniVinyl { display: none !important; }'), 'Expanded HUD hides the small circular cover, leaving only one avatar');
  check($('avatarOrbBtn').classList.contains('soft-aura'), 'Avatar uses a soft aura instead of a hard profile-picture frame');
  check(document.documentElement.innerHTML.includes('.avatar-wrap::before') && document.documentElement.innerHTML.includes('border: 0;'), 'Avatar frame is replaced by a blurred aura and no circular border');
  check(document.querySelectorAll('.avatar-face-rig').length === 1, 'One persistent face rig drives every expression');
  check(Boolean($('avatarLive').querySelector('.avatar-brow-left')) && Boolean($('avatarLive').querySelector('.avatar-pupil')), 'Live avatar uses deforming brows and pupils');
  for (const kf of ['avatarSoftBreathe', 'avatarSoftMusic', 'faceSettle']) {
    includes(document.documentElement.innerHTML, '@keyframes ' + kf, 'Quiet avatar implements ' + kf);
  }
  includes(document.documentElement.innerHTML, 'animateFaceTo(', 'Expressions interpolate facial parameters over time');
  check(!document.documentElement.innerHTML.includes('scheduleMicroExpression()'), 'Spontaneous random movements are removed');
  check(!document.documentElement.innerHTML.includes('#avatarOrbBtn .skin-svg-bot { animation: avatarAliveStrong'), 'Constant whole-avatar animation is removed');
  for (const id of ['personaTag', 'statusToast', 'micEqBars', 'smartTalkBtn', 'drawerToggleBtn', 'tgBadgePill', 'focusBadgePill']) {
    check(!$('islandBar').querySelector(`#${id}`), `Compact Dynamic Island omits ${id}`);
  }
  for (const id of ['avatarArt', 'miniVinyl', 'islandFlows', 'lyricOrTitleText', 'islandClock', 'islandDate']) {
    check(Boolean($('islandBar').querySelector(`#${id}`)), `Compact Dynamic Island keeps ${id}`);
  }
  check(Boolean($('deckQuickActions')), 'Open HUD has a dedicated row for the moved controls');
  check(!$('pttBtn') && !$('talkModeBtn') && !$('wakeBtn') && !$('deckMicBtn') && !$('voiceFixBtn'), 'Duplicate talk/mic buttons are removed');
  check(!document.querySelector('[data-pane="expressions"]') && !$('pane-expressions'), 'HUD has no manual Expressions & Deck tab or pane');
  check(!$('hudAutoSpeakChk'), 'Redundant Speak checkbox is removed from the chat row');
  for (const id of ['tgBadgePill', 'focusBadgePill', 'smartTalkBtn', 'dndBtn', 'openStudioBtn', 'drawerToggleBtn']) {
    check(Boolean($('deckQuickActions').querySelector(`#${id}`)), `${id} moved into the open HUD`);
  }
  $('avatarOrbBtn').click();
  await sleep(10);
  check(!$('islandShell').classList.contains('expanded'), 'Poking the avatar does not toggle the HUD');
  $('islandBar').click();
  await sleep(10);
  check($('islandShell').classList.contains('expanded'), 'Clicking the compact island opens the HUD');
  $('islandBar').click();
  await sleep(10);
  check(!$('islandShell').classList.contains('expanded'), 'Clicking the compact island again collapses the HUD');

  $('drawerToggleBtn').click();
  await sleep(20);
  check($('islandShell').classList.contains('expanded'), 'HUD can open its command deck');
  check(window.getComputedStyle($('deckDrawer')).display === 'grid', 'Open HUD uses the two-column avatar/deck layout');
  includes(window.getComputedStyle($('deckDrawer')).gridTemplateColumns, '170px', 'Slightly larger single avatar rail replaces the duplicate layout');
  check(Boolean($('avatarArt').querySelector('img')) && window.getComputedStyle($('avatarOrbBtn')).width === '128px', 'One avatar morphs to 128px when the HUD opens');
  window.dispatchIpc('ui-settings-update', { avatarSkin: 'stark_mk85' });
  await sleep(20);
  check($('avatarLive').querySelector('svg').getAttribute('data-skin') === 'stark_mk85', 'Equipped gallery skin updates the single morphing avatar');
  window.dispatchIpc('ui-settings-update', { avatarSkin: 'classic' });
  await sleep(20);

  // Spotify: connected track with synced lyrics renders across island + deck.
  window.dispatchIpc('spotify-tick', {
    connected: true, state: 'playing', active: true, playing: true, is_playing: true,
    title: 'Sunflower', track: 'Sunflower', artist: 'Post Malone',
    cover_url: 'data:image/jpeg;base64,AAA', position: 12.4, position_sec: 12.4,
    duration: 158, duration_sec: 158,
    lyrics: [{ t: 0, text: 'First line' }, { t: 8, text: 'Second line' }],
    current_lyric: 'Second line', hasLyrics: true, updatedAtMs: Date.now(), source: 'test'
  });
  await sleep(30);
  includes(text('lyricOrTitleText'), 'Second line', 'Dynamic Island shows the active real-time lyric');
  includes(text('deckTrack'), 'Sunflower', 'Music deck shows the song name');
  includes(text('spLinkState'), 'Spotify connected', 'Music deck shows a connected Spotify link');
  check($('islandShell').classList.contains('lyrics-active'), 'Dynamic Island enters lyrics-active mode');
  check($('miniVinyl').classList.contains('playing'), 'Song cover becomes a spinning disk');
  check($('islandFlows').classList.contains('on'), 'Flow bars animate while music plays');
  includes($('miniVinyl').style.backgroundImage, 'data:image', 'Island vinyl uses the live cover art');
  includes($('deckArt').style.backgroundImage, 'data:image', 'Deck art uses the live cover art');

  const pillHeight = window.getComputedStyle($('islandShell')).getPropertyValue('--pill-h').trim();
  includes(document.documentElement.innerHTML, '--island-max-w: 1190px', 'Dynamic Island defaults to the user-requested 1190px lyrics-fit ceiling');
  check(pillHeight === '76px', 'Dynamic Island uses a taller readable pill');

  const musicTab = document.querySelector('.deck-tab[data-pane="music"]');
  check(Boolean(musicTab), 'Music deck tab exists');
  musicTab.click();
  window.dispatchIpc('spotify-tick', {
    connected: true, state: 'playing', active: true, playing: true, is_playing: true,
    title: 'Sunflower', track: 'Sunflower', artist: 'Post Malone',
    cover_url: 'data:image/jpeg;base64,AAA', position: 12.4, position_sec: 12.4,
    duration: 158, duration_sec: 158,
    lyrics: [{ t: 0, text: 'First line' }, { t: 8, text: 'Second line' }],
    current_lyric: 'Second line', hasLyrics: true, updatedAtMs: Date.now(), source: 'test'
  });
  await sleep(30);
  includes($('deckLyricsBox').textContent, 'Second line', 'Expanded music deck renders all synced lyric lines');

  // No lyrics -> song name; empty track -> chosen filler.
  window.dispatchIpc('spotify-tick', {
    connected: true, state: 'playing', active: true, playing: true, is_playing: true,
    title: 'No Lyrics Track', track: 'No Lyrics Track', artist: 'Test Artist',
    position: 4, position_sec: 4, duration: 120, duration_sec: 120,
    lyrics: [], hasLyrics: false, updatedAtMs: Date.now(), source: 'test'
  });
  await sleep(30);
  includes(text('lyricOrTitleText'), 'No Lyrics Track', 'Without lyrics the Island shows the song name');
  check(!$('islandShell').classList.contains('lyrics-active'), 'Island leaves lyrics-active mode when no lyrics exist');

  window.dispatchIpc('spotify-tick', { connected: false, state: 'offline', reason: 'daemon_not_running', updatedAtMs: Date.now() });
  window.dispatchIpc('ui-settings-update', { emptySongFill: 'clock', reducedMotion: true });
  await sleep(30);
  check(document.body.classList.contains('reduce-motion'), 'Reduced-motion setting applies to the HUD');
  includes(text('lyricOrTitleText'), 'core listening', 'Clock/date/system-pulse filler fills the empty song space');
  includes(text('spLinkState'), 'Spotify not connected', 'Offline Spotify link is reported honestly');

  const clockChip = document.querySelector('.chip[data-fill="clock"]');
  check(Boolean(clockChip), 'Clock empty-song filler chip exists');
  clockChip.click();
  await sleep(20);
  check(state.ipcCalls.some((c) => c.channel === 'save-ui-settings' && c.payload && c.payload.emptySongFill === 'clock'), 'Clicking a filler chip saves that choice');
  check(clockChip.classList.contains('active'), 'Selected filler chip is highlighted');
  check(document.querySelectorAll('.chip[data-fill]').length === 6, 'HUD offers all six filler choices once');

  const mediaButton = document.querySelector('[data-media="toggle"]');
  check(Boolean(mediaButton), 'Play/pause media button exists');
  mediaButton.click();
  check(state.ipcCalls.some((c) => c.channel === 'media-control' && c.payload && c.payload.action === 'toggle'), 'Media buttons send their action over IPC');

  $('relinkSpBtn').click();
  await sleep(30);
  check(state.ipcCalls.some((c) => c.channel === 'relink-spotify'), 'Relink button calls the Spotify daemon');
  includes(text('spLinkState'), 'Spotify connected', 'Relink refreshes the visible Spotify status');

  // New player, customization, eye-tracking and dizzy behavior — exercise real DOM events.
  window.dispatchIpc('ui-settings-update', { reducedMotion: false, dizzyPokes: 5, islandLyricsEnabled: true, rhythmSync: true });
  window.dispatchIpc('spotify-tick', {
    connected: true, state: 'playing', active: true, playing: true, is_playing: true,
    title: 'Sunflower', track: 'Sunflower', artist: 'Post Malone',
    cover_url: 'data:image/jpeg;base64,AAA', position: 12.4, position_sec: 12.4,
    duration: 158, duration_sec: 158,
    lyrics: [{ t: 0, text: 'First line' }, { t: 8, text: 'Second line' }],
    current_lyric: 'Second line', hasLyrics: true, volume: 75,
    shuffle: false, repeat: 'off', liked: false, bpm: 118,
    updatedAtMs: Date.now(), source: 'test'
  });
  await sleep(30);
  check(Boolean($('islandShell').style.getPropertyValue('--island-fit-w')), 'Fit-to-lyrics computes an island width');
  includes(text('lyricOrTitleText'), 'Second line', 'Lyrics toggle ON shows the active lyric on the island');
  const lyricsBtn = $('islandLyricsToggle');
  check(Boolean(lyricsBtn), 'Expanded HUD exposes a lyrics toggle');
  const beforeLyricsOff = state.ipcCalls.length;
  lyricsBtn.click();
  await sleep(20);
  check(state.ipcCalls.slice(beforeLyricsOff).some((c) => c.channel === 'save-ui-settings' && c.payload && c.payload.islandLyricsEnabled === false), 'Lyrics toggle persists its setting');
  includes(text('lyricOrTitleText'), 'Sunflower', 'Lyrics toggle OFF falls back to the song name');
  check(!$('islandShell').classList.contains('lyrics-active'), 'Lyrics toggle OFF leaves lyrics-active mode');
  lyricsBtn.click();
  await sleep(20);

  const beforeSeek = state.ipcCalls.length;
  $('deckSeekSlider').value = '42';
  $('deckSeekSlider').dispatchEvent(new window.Event('change'));
  await sleep(20);
  check(state.ipcCalls.slice(beforeSeek).some((c) => c.channel === 'media-control' && c.payload && c.payload.action === 'seek' && c.payload.position === 42), 'HUD seek slider sends the exact song minute');

  const beforeVolume = state.ipcCalls.length;
  $('deckVolSlider').value = '33';
  $('deckVolSlider').dispatchEvent(new window.Event('change'));
  await sleep(20);
  check(state.ipcCalls.slice(beforeVolume).some((c) => c.channel === 'media-control' && c.payload && c.payload.action === 'volume' && c.payload.value === 33), 'HUD volume slider sends the exact volume');
  check($('deckVolumeLbl').textContent === '33%', 'Volume label follows the slider');

  const beforePlayer = state.ipcCalls.length;
  $('deckShuffleBtn').click();
  $('deckRepeatBtn').click();
  $('deckLikeBtn').click();
  $('deckPlayBtn').click();
  await sleep(20);
  const playerCalls = state.ipcCalls.slice(beforePlayer).filter((c) => c.channel === 'media-control').map((c) => c.payload && c.payload.action);
  for (const action of ['shuffle', 'repeat', 'like', 'toggle']) {
    check(playerCalls.includes(action), `Player control sends the ${action} action`);
  }
  check($('deckShuffleBtn').classList.contains('active'), 'Shuffle button reflects its toggled state');
  check($('deckLikeBtn').classList.contains('active'), 'Like button reflects its toggled state');
  includes($('deckRepeatBtn').textContent, 'Rep All', 'Repeat button displays the canonical next mode');

  const beforeStudio = state.ipcCalls.length;
  $('openIslandStudioBtn').click();
  await sleep(20);
  check(state.ipcCalls.slice(beforeStudio).some((c) => c.channel === 'open-control-app' && c.payload === 'ui'), 'Studio button opens the Dynamic Island settings tab');
  check(state.ipcCalls.slice(beforeStudio).some((c) => c.channel === 'open-control-app' && c.payload === 'ui'), 'Studio button opens the Dynamic Island settings tab');

  // A narrow viewport must hide low-priority island ornaments instead of overflowing.
  if ($('islandShell').classList.contains('expanded')) $('islandBar').click();
  await sleep(20);
  window.dispatchIpc('ui-settings-update', { islandStableWidth: false });
  Object.defineProperty(window, 'innerWidth', { configurable: true, value: 420 });
  window.dispatchEvent(new window.Event('resize'));
  await sleep(80);
  const fitW = parseInt($('islandShell').style.getPropertyValue('--island-fit-w'), 10);
  check(fitW <= 420 - 16, 'Compact island width stays inside a narrow viewport (' + fitW + 'px)');
  check($('islandShell').classList.contains('fit-hide-date'), 'Narrow island hides the date before higher-priority content');
  check($('islandShell').classList.contains('fit-hide-clock'), 'Narrow island hides the clock before higher-priority content');
  check($('islandShell').classList.contains('fit-hide-flows'), 'Narrow island hides flow bars before cover');
  check($('islandShell').classList.contains('fit-compact'), 'Narrow island shrinks the cover before hiding it');
  check(!$('islandShell').classList.contains('fit-hide-cover') && !$('islandShell').classList.contains('fit-hide-avatar'), 'Narrow island keeps cover and morphing avatar visible');
  check(window.getComputedStyle($('lyricOrTitle')).textOverflow === 'ellipsis', 'Long island text clamps instead of escaping');
  window.dispatchIpc('ui-settings-update', { islandStableWidth: true });
  Object.defineProperty(window, 'innerWidth', { configurable: true, value: 1440 });
  window.dispatchEvent(new window.Event('resize'));
  await sleep(80);
  Object.defineProperty(window, 'innerWidth', { configurable: true, value: 1440 });
  window.dispatchEvent(new window.Event('resize'));
  await sleep(80);

  // Stable width: a short line immediately after a long lyric must not yank the island sideways.
  window.dispatchIpc('ui-settings-update', { islandStableWidth: true, reducedMotion: false });
  window.dispatchIpc('spotify-tick', {
    connected: true, state: 'playing', active: true, playing: true, is_playing: true,
    title: 'Long Lyric Track', track: 'Long Lyric Track', artist: 'Test Artist',
    position: 10, duration: 158, lyrics: [{ t: 0, text: 'A particularly long lyric line that needs a roomy island' }],
    hasLyrics: true, updatedAtMs: Date.now(), source: 'test'
  });
  await sleep(80);
  const wideStableWidth = parseInt($('islandShell').style.getPropertyValue('--island-fit-w'), 10);
  window.dispatchIpc('spotify-tick', {
    connected: true, state: 'playing', active: true, playing: true, is_playing: true,
    title: 'Short', track: 'Short', artist: 'Test Artist',
    position: 11, duration: 158, lyrics: [{ t: 0, text: 'Hi' }],
    hasLyrics: true, updatedAtMs: Date.now(), source: 'test'
  });
  await sleep(80);
  check(parseInt($('islandShell').style.getPropertyValue('--island-fit-w'), 10) === wideStableWidth, 'Stable-width mode prevents left/right jitter between lyric lengths');
  check($('islandShell').dataset.fitDebug.includes('highWater'), 'Island exposes its width-stabilization state');

  window.dispatchIpc('spotify-tick', {
    connected: true, state: 'playing', active: true, playing: true, is_playing: true,
    title: 'Sunflower', track: 'Sunflower', artist: 'Post Malone',
    position: 12.4, duration: 158, lyrics: [{ t: 0, text: 'First line' }],
    hasLyrics: true, bpm: 118, updatedAtMs: Date.now(), source: 'test'
  });
  await sleep(160);
  const firstFlow = $('islandFlows').querySelector('.flow-bar');
  check(Boolean(firstFlow.style.getPropertyValue('--flow-level')), 'Rhythm sync writes live per-bar flow levels');
  check($('islandFlows').classList.contains('rhythm'), 'Rhythm sync disables the generic CSS animation');

  const gazeEvent = new window.MouseEvent('mousemove', { clientX: 900, clientY: 500 });
  window.dispatchEvent(gazeEvent);
  await sleep(20);
  check(Boolean($('avatarArt').style.getPropertyValue('--eye-x')), 'Mouse movement updates the single avatar gaze CSS variable');
  check(Boolean($('avatarArt').style.getPropertyValue('--eye-y')), 'Mouse-following eyes apply vertically too');
  const eyeX = Math.abs(parseFloat($('avatarArt').style.getPropertyValue('--eye-x')) || 0);
  check(eyeX > 1.36 && eyeX <= 3.01, 'Mouse movement uses a stronger but restrained eye offset');
  const headRot = Math.abs(parseFloat($('avatarArt').style.getPropertyValue('--head-rot')) || 0);
  check(Boolean($('avatarArt').style.getPropertyValue('--head-x')) && headRot > 0 && headRot <= 3.61, 'Mouse movement adds a stronger restrained head tilt');
  check(Boolean($('avatarArt').style.getPropertyValue('--body-rot')), 'Mouse movement adds a subtle body lean');
  check($('avatarOrbBtn').classList.contains('music-live'), 'Playing music gives the whole avatar a music-reactive motion');
  check(!document.querySelector('.avatar-stage'), 'Playing music does not light up a character stage');

  for (let i = 0; i < 5; i++) $('avatarOrbBtn').click();
  await sleep(20);
  check($('avatarLive').querySelector('svg').getAttribute('data-expression') === 'dizzy', 'Five pokes make the single avatar dizzy');
  check(Boolean($('avatarLive').querySelector('.avatar-dizzy-eye')), 'Dizzy state draws spiral eyes');
  check(Boolean($('avatarLive').querySelector('.avatar-dizzy-stars')), 'Dizzy state adds tiny stars near the eyes');
  check(!document.documentElement.innerHTML.includes('@keyframes avatarDizzy'), 'Dizzy state no longer spins the whole avatar');
  check(!document.documentElement.innerHTML.includes('@keyframes avatarDance'), 'Eyes-only dizzy keeps the avatar body still and removes dance animation');
  for (const kf of ['avatarSoftBreathe', 'avatarSoftMusic', 'faceSettle']) {
    includes(document.documentElement.innerHTML, '@keyframes ' + kf, 'Quiet avatar implements ' + kf);
  }

  $('smartTalkBtn').click();
  await sleep(60);
  check(state.voiceStarts.includes('handsfree'), 'One smart Talk button starts hands-free conversation');
  check(state.fetches.some((f) => f.url.includes('/api/conversation_mode')), 'Smart Talk button syncs conversation mode with the core');

  await sleep(4300);
  window.dispatchIpc('spotify-tick', { connected: true, is_playing: true, active: true, playing: true, title: 'Celebration', artist: 'Test', liked: true, bpm: 150, volume: 60, duration: 180, position: 10, updatedAtMs: Date.now(), source: 'test' });
  await sleep(20);
  check($('avatarLive').querySelector('svg').getAttribute('data-expression') === 'love', 'Liking a track automatically selects the love expression');
  window.dispatchIpc('ui-settings-update', { reducedMotion: false, dizzyPokes: 5 });
  await sleep(20);
  check($('avatarLive').querySelector('svg').getAttribute('data-expression') !== 'neutral', 'Automatic expression engine reacts to app state without manual selection');

  await clickAllButtons(window, document, state, 'HUD');
  } finally {
    dom.window.close();
  }
}

// ---------------------------------------------------------------- Control Center
async function testControlCenter() {
  const { dom, state } = await loadPage('hud_app/control.html');
  const { window } = dom;
  const document = window.document;
  const $ = (id) => document.getElementById(id);
  const text = (id) => ($(id) ? $(id).textContent : '');
  try {

  check(Boolean(window.JarvisShared), 'Control Center loads the Shared avatar/Spotify module');
  check(Boolean(window.JarvisVoice), 'Control Center loads the voice engine');
  check(state.errors.length === 0 && state.jsdomErrors.length === 0, `Control Center scripts load without runtime errors (${state.errors.concat(state.jsdomErrors).slice(0, 3).join(' | ')})`);
  check(state.sharedSvgs > 0, 'Control Center renders the exact Shared gallery avatar SVG');
  check(Boolean($('miniReactor').querySelector('svg')), 'Sidebar avatar uses the exact gallery SVG');
  check(Boolean($('dashReactor').querySelector('svg')), 'Dashboard avatar uses the exact gallery SVG');
  check(Boolean($('exprPreview').querySelector('svg')), 'Expression Studio avatar uses the exact gallery SVG');
  window.switchTab('expr');
  await sleep(30);
  check(document.querySelectorAll('#exprGrid .expr-card').length === 17, 'Expression Studio lists all 17 Shared expressions');
  check(document.querySelectorAll('#exprGrid .expr-card .avatar-face-rig').length === 17, 'Every expression card uses the persistent face rig');
  check([...document.querySelectorAll('#exprGrid .expr-card')].every(c => c.querySelector('svg').getAttribute('data-expression') === c.dataset.id), 'Each expression card starts on its own facial parameters');
  check($('miniReactor').querySelector('svg').getAttribute('data-skin') === 'classic', 'Control Center opens with Sentinel Prime');

  const inlineScript = [...document.querySelectorAll('script:not([src])')].map((s) => s.textContent).join('\n');
  const unwired = buttonCoverage(document, inlineScript);
  check(unwired.length === 0, `Every Control Center button has a handler (${unwired.slice(0, 5).join(', ')})`);
  cssContainmentChecks(window, document, 'control.html');

  check(typeof window.switchTab === 'function', 'Control Center exposes tab switching');
  window.switchTab('ui');
  await sleep(30);
  const cards = document.querySelectorAll('#skinGalleryGrid .skin-card');
  check(cards.length === 24, 'HUD Studio lists all 24 Shared skins');
  check(document.querySelectorAll('#skinGalleryGrid .skin-card svg').length === 24, 'Every settings avatar is the exact gallery SVG');
  check([...cards].map((c) => c.dataset.skin).join(',') === window.JarvisShared.SKINS.map((s) => s.id).join(','), 'Settings gallery order matches the single Shared catalog');
  check(document.querySelector('#skinGalleryGrid .skin-card.active'), 'Equipped avatar is highlighted');
  check(cards[0].dataset.skin === 'classic', 'Classic avatar is first and available to restore');
  includes(text('equippedSkinLbl'), 'classic', 'HUD Studio shows the equipped classic avatar');

  cards[1].click();
  await sleep(30);
  check(state.ipcCalls.some((c) => c.channel === 'save-ui-settings' && c.payload && c.payload.avatarSkin === cards[1].dataset.skin), 'Equipping a skin saves it through Electron settings');
  includes(text('equippedSkinLbl'), cards[1].dataset.skin, 'Equipped skin label updates immediately');

  const restore = document.querySelector('button[onclick="ccRestoreClassicAvatar()"]');
  check(Boolean(restore), 'Restore classic avatar button exists');
  restore.click();
  await sleep(30);
  includes(text('equippedSkinLbl'), 'classic', 'Restore classic avatar button works');
  check(state.ipcCalls.some((c) => c.channel === 'save-ui-settings' && c.payload && c.payload.avatarSkin === 'classic'), 'Restore classic avatar saves the setting');

  const fillSelect = $('emptyFillSelect');
  check(Boolean(fillSelect), 'Control Center has one empty-song filler selector');
  check(document.querySelectorAll('#emptyFillSelect').length === 1, 'Empty-song filler setting is not duplicated');
  check([...fillSelect.options].map((o) => o.value).join(',') === 'status,quote,focus,agenda,clock,none', 'Settings expose all six empty-song fillers');
  const clockOption = [...fillSelect.options].find((o) => o.value === 'clock');
  check(Boolean(clockOption), 'Control Center offers the clock/date filler');
  fillSelect.value = 'clock';
  fillSelect.dispatchEvent(new window.Event('change'));
  await sleep(120);

  check(state.ipcCalls.some((c) => c.channel === 'save-ui-settings' && c.payload && c.payload.emptySongFill === 'clock'), 'Changing the filler selector saves that choice');
  check($('opSlider').value === '95' && $('glowSlider').value === '38', 'Granular settings sync from saved UI settings');

  const studioGrid = $('islandStudioGrid');
  check(Boolean(studioGrid) && studioGrid.dataset.built === 'true', 'Control Center builds the full Dynamic Island/HUD studio');
  for (const key of ['islandLyricsEnabled', 'islandStableWidth', 'islandMaxWidth', 'expandedWidth', 'deckAvatarSize', 'rhythmBpm', 'flowCount', 'eyeTracking', 'dizzyPokes', 'showDeckAvatar']) {
    check(Boolean($('studio_' + key)), `Island Studio exposes ${key}`);
  }
  check(!$('opNotes') && !$('chkNotes') && !$('chkChameleon'), 'Dead particle and wallpaper-sync toggles are removed from Control Center');
  check(!$('ccCompanionStrip') && Boolean($('studio_islandStableWidth')), 'Control Center omits the companion strip and keeps the stable-width setting');
  const beforeStudioPatch = state.ipcCalls.length;
  $('studio_islandMaxWidth').value = '980';
  $('studio_islandMaxWidth').dispatchEvent(new window.Event('input'));
  $('studio_islandLyricsEnabled').checked = false;
  $('studio_islandLyricsEnabled').dispatchEvent(new window.Event('change'));
  $('studio_lyricAlign').value = 'center';
  $('studio_lyricAlign').dispatchEvent(new window.Event('change'));
  await sleep(140);
  const studioPatch = state.ipcCalls.slice(beforeStudioPatch)
    .filter((c) => c.channel === 'save-ui-settings')
    .map((c) => c.payload || {})
    .find((p) => p.islandMaxWidth === 980 && p.islandLyricsEnabled === false && p.lyricAlign === 'center');
  check(Boolean(studioPatch), 'Island Studio controls persist multiple live settings together');
  check($('studio_val_islandMaxWidth').textContent === '980px', 'Island Studio labels follow the live value');

  window.dispatchIpc('spotify-tick', {
    connected: true, state: 'playing', title: 'Sunflower', artist: 'Post Malone',
    playing: true, is_playing: true, updatedAtMs: Date.now()
  });
  await sleep(20);
  includes(text('vSpotifyState'), 'Spotify connected', 'Control Center shows the canonical Spotify link state');

  window.switchTab('voice');
  await sleep(20);
  const fixButton = document.querySelector('button[onclick="ccFixVoice()"]');
  check(Boolean(fixButton), 'Fix microphone & wake word button exists');
  fixButton.click();
  await sleep(80);
  check(state.voiceStarts.includes('wake'), 'Control Center Fix Voice starts continuous listening');
  includes($('vVoiceDiag').textContent, 'Continuous listening', 'Control Center prints voice diagnostics');
  check(state.fetches.some((f) => f.url.includes('/api/voice/diagnose')), 'Control Center queries voice diagnostics');
  check(state.fetches.some((f) => f.url.includes('/api/options') && f.body && f.body.wake_enabled === true), 'Control Center re-enables wake word in core options');

  const hands = $('vHandsBtn');
  check(Boolean(hands), 'Hands-Free button exists');
  hands.click();
  await sleep(60);
  check(state.voiceStarts.includes('handsfree'), 'Control Center Hands-Free starts the microphone engine');
  check(state.fetches.some((f) => f.url.includes('/api/conversation_mode')), 'Control Center Hands-Free syncs conversation mode with core');
  includes(hands.textContent, 'ON', 'Hands-Free button reflects its active state');

  const relink = document.querySelector('button[onclick="ccRelinkSpotify()"]');
  check(Boolean(relink), 'Control Center Spotify Relink button exists');
  relink.click();
  await sleep(30);
  check(state.ipcCalls.some((c) => c.channel === 'relink-spotify'), 'Control Center Relink calls the Spotify daemon');

  await clickAllButtons(window, document, state, 'Control Center');
  } finally {
    dom.window.close();
  }
}

// ------------------------------------------------------------ static IPC contract
function testStaticIpcContract() {
  const preload = fs.readFileSync(path.join(HUD, 'preload.js'), 'utf8');
  const allowedInvoke = new Set([...preload.matchAll(/'([a-z0-9-]+)'/g)].map((m) => m[1]));
  for (const page of ['index.html', 'control.html']) {
    const html = fs.readFileSync(path.join(HUD, page), 'utf8');
    const invokes = new Set([...html.matchAll(/(?:ipc|ipcRenderer)\.invoke\(\s*['"]([^'"]+)/g)].map((m) => m[1]));
    for (const channel of invokes) check(allowedInvoke.has(channel), `${page}: IPC invoke channel ${channel} is whitelisted`);
    const sends = new Set([...html.matchAll(/(?:ipc|ipcRenderer)\.send\(\s*['"]([^'"]+)/g)].map((m) => m[1]));
    for (const channel of sends) check(allowedInvoke.has(channel), `${page}: IPC send channel ${channel} is whitelisted`);
  }
}

(async function main() {
  try {
    testPureModules();
    testStaticIpcContract();
    await testHud();
    await testControlCenter();
    console.log(`frontend smoke: ${results.length} checks passed`);
    for (const line of results) console.log('  ✓ ' + line);
  } catch (err) {
    console.error('frontend smoke FAILED:', err && (err.stack || err.message || err));
    process.exitCode = 1;
  }
})();
