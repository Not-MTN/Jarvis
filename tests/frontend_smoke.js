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
  const { hudBounds } = require(path.join(HUD, 'hud-geometry.js'));

  check(Shared.normalizeHex('#f00') === '#FF0000' && Shared.hexToRgb('#f00').join(',') === '255,0,0', 'Accent parsing supports shorthand red and preserves zero channels');
  check(Shared.normalizeHex('#000000') === '#000000' && Shared.hexToRgb('#000000').join(',') === '0,0,0', 'Black remains black instead of acquiring cyan channels');
  check(Shared.normalizeHex('not-a-color', '#38BDF8') === '#38BDF8' && Shared.normalizeHex('url(evil)') === '#00F0FF', 'Invalid theme colors safely fall back to the preset');
  const displays = [
    { workArea: { x: 0, y: 0, width: 1920, height: 1040 } },
    { workArea: { x: 0, y: 0, width: 1280, height: 720 } }, // e.g. 1920×1080 at 150% scaling
    { workArea: { x: -1280, y: 30, width: 800, height: 480 } },
    { bounds: { x: 2000, y: -200, width: 1024, height: 768 }, workAreaSize: { width: 1024, height: 728 } }
  ];
  for (const display of displays) {
    const a = display.workArea || { ...display.bounds, ...display.workAreaSize };
    for (const position of ['top-center', 'top-left', 'top-right', 'bottom-center']) {
      const b = hudBounds(display, position);
      check(b.x >= a.x && b.y >= a.y && b.x + b.width <= a.x + a.width && b.y + b.height <= a.y + a.height,
        `HUD window fits logical work area ${a.width}×${a.height} at ${position}`);
      if (position === 'bottom-center') check(b.y + b.height === a.y + a.height, 'Bottom HUD window anchors to the work-area bottom');
    }
  }
  check(hudBounds(displays[1], 'top-center').width === 1280 && hudBounds(displays[2], 'top-center').height === 480,
    'High-DPI and short displays resize the window instead of overflowing');

  check(Shared.SKINS.length === 24, 'Shared exposes 24 avatar skins');
  check(Shared.EXPRESSIONS.length === 17, 'Shared exposes 17 expressions');
  check(Shared.EMPTY_FILLS.length === 7, 'Shared exposes 7 empty-song fillers');
  check(Shared.EMPTY_FILLS.some((f) => f.id === 'clock'), 'Clock/date is an empty-song filler option');
  check(Boolean(Shared.SKIN_BY_ID.classic), 'Classic avatar is available');
  check(Shared.skinColor('classic') === '#00F0FF', 'Classic avatar keeps its cyan visor');
  check(Shared.skinColor('__proto__') === '#00F0FF' && Shared.avatarSvg('constructor', null, 68, { uid: 'unknown' }).includes('data-skin="classic"'), 'Unknown or prototype-like skin IDs safely fall back to classic');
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

  // Each catalogue item must be a complete robot, not just a recoloured face.
  const anatomy = ['.robot-helmet', '.robot-crest', '.skin-antenna', '.robot-ear-pods',
    '.robot-visor', '.robot-torso', '.robot-waist', '.robot-chest', '.avatar-arm-left',
    '.avatar-arm-right', '.avatar-face-rig'];
  const robots = Shared.SKINS.map((skin) => {
    const svg = Shared.avatarSvg(skin.id, skin.color, 96, { uid: `contract_${skin.id}` });
    const dom = new JSDOM(svg, { contentType: 'image/svg+xml' });
    return { skin, svg, dom, document: dom.window.document };
  });
  check(robots.every(({ skin, document }) => {
    const root = document.documentElement;
    return root.getAttribute('data-skin') === skin.id && root.getAttribute('viewBox') === '0 0 64 68' &&
      anatomy.every((selector) => document.querySelector(selector)) && document.querySelectorAll('.avatar-face-rig').length === 1;
  }), 'All 24 skins retain the full helmet, visor, fins, pods, floating torso, chest and two arms');
  const shellPalettes = robots.map(({ document }) => [...document.querySelector('radialGradient[id^="shell_"]').children]
    .map((stop) => stop.getAttribute('stop-color')).join(','));
  const glassPalettes = robots.map(({ document }) => [...document.querySelector('radialGradient[id^="glass_"]').children]
    .map((stop) => stop.getAttribute('stop-color')).join(','));
  check(new Set(shellPalettes).size === 24 && new Set(glassPalettes).size === 24, 'Every skin has its own shaded shell and visor materials');
  check(robots.every(({ document }) => document.querySelectorAll('radialGradient, linearGradient').length >= 8 &&
    document.querySelector('.skin-visor-shine') && document.querySelector('.avatar-pupil')), 'Every skin has layered lighting, glass reflection and illuminated eyes');
  check(robots.every(({ document }) =>
    document.querySelector('.avatar-arm-left > .avatar-arm-motion') &&
    document.querySelector('.avatar-arm-right > .avatar-arm-motion') &&
    document.querySelector('.avatar-head > .avatar-expression-head > .avatar-head-motion') &&
    document.querySelector('.avatar-reaction > .avatar-expression-body > .avatar-body-motion')),
  'Every skin has independent hand gestures, expression poses and gaze-compatible head/body groups');
  check(robots.every(({ document }) => document.documentElement.dataset.motion === 'auto'), 'Live avatars run companion motion by default');
  robots.forEach(({ dom }) => dom.window.close());
  const hoverAvatar = Shared.avatarSvg('classic', null, 96, { motion: 'hover' });
  const offAvatar = Shared.avatarSvg('classic', null, 96, { motion: 'off' });
  const invalidMotion = Shared.avatarSvg('classic', null, 96, { motion: 'hover\" onload=\"alert(1)' });
  check(hoverAvatar.includes('data-motion=\"hover\"') && offAvatar.includes('data-motion=\"off\"') &&
    invalidMotion.includes('data-motion=\"auto\"') && !invalidMotion.includes('onload='), 'Motion mode is explicit and rejects unsafe values');

  // Inspect the parsed stylesheet as well as the model: every expression must
  // have a pose, and gallery/reduced-motion rules must not regress silently.
  const motionCss = fs.readFileSync(path.join(HUD, 'avatar-motion.css'), 'utf8');
  const cssDom = new JSDOM(`<style>${motionCss}</style>`);
  const cssRules = [...cssDom.window.document.styleSheets[0].cssRules];
  const expressionRules = new Map(cssRules.filter((r) => /^\.skin-svg-bot\[data-expression=\"[a-z]+\"\]$/.test(r.selectorText || ''))
    .map((r) => [r.selectorText.match(/data-expression=\"([^\"]+)\"/)[1], r]));
  check(Shared.EXPRESSIONS.every((e) => expressionRules.has(e.id)), 'All 17 expressions define a dedicated companion pose');
  check(new Set([...expressionRules.values()].map((r) => r.style.getPropertyValue('--pose-right-arm'))).size >= 15,
    'Expression poses give the hands a variety of silhouettes');
  check(expressionRules.get('speaking').style.getPropertyValue('--motion-mouth').includes('companionMouthTalk') &&
    expressionRules.get('speaking').style.getPropertyValue('--motion-right-arm').includes('companionRightTalk') &&
    expressionRules.get('celebrating').style.getPropertyValue('--motion-body').includes('companionJoyBounce'),
  'Speaking gestures and moves its mouth; celebration bounces');
  const playRule = cssRules.find((r) => r.selectorText === '.skin-svg-bot, .skin-svg-bot *');
  check(playRule && playRule.style.getPropertyPriority('animation-play-state') === 'important' &&
    motionCss.includes('.skin-card:focus-visible') && motionCss.includes('.expr-card:focus-visible'),
  'Gallery animations stay paused until hover or keyboard focus despite animation shorthands');
  const reduceMedia = cssRules.find((r) => r.conditionText && r.conditionText.includes('prefers-reduced-motion'));
  check(reduceMedia && [...reduceMedia.cssRules].some((r) => r.style && r.style.getPropertyValue('animation') === 'none' && r.style.getPropertyPriority('animation') === 'important') &&
    motionCss.includes('body.reduce-motion .skin-svg-bot') && motionCss.includes('[data-motion=\"off\"]'),
  'OS, in-app and explicit motion-off preferences stop avatar animations');
  cssDom.window.close();
  const sharedOpts = { uid: 'same_contract', expr: 'wink' };
  check(Shared.avatarSvg('neko', null, 96, sharedOpts) === Shared.skinSvg('neko', null, 96, sharedOpts) &&
    Shared.skinSvg('neko', null, 96, sharedOpts) === Shared.faceRigSvg('neko', null, 96, sharedOpts), 'All avatar entry points render the same model and expression');
  const faceless = Shared.skinSvg('classic', null, 96, { uid: 'faceless', face: false });
  check(faceless.includes('robot-torso') && faceless.includes('robot-visor') && !faceless.includes('class="avatar-face-rig"'), 'Face-free canvas base still contains the complete 3D-styled robot');
  check(Shared.skinSvg('classic', null, 96, { uid: 'legacy_dizzy', eyes: 'dizzy' }).includes('data-expression="dizzy"'), 'Legacy dizzy-eye option remains compatible with the shared robot');
  const firstAutoId = Shared.avatarSvg('classic', null, 96).match(/id="shell_([^"]+)"/)[1];
  const secondAutoId = Shared.avatarSvg('classic', null, 96).match(/id="shell_([^"]+)"/)[1];
  check(firstAutoId !== secondAutoId, 'Automatically generated SVG paint-server IDs are unique across avatars');
  const parameterStyles = Shared.EXPRESSIONS.map((e) => Shared.avatarSvg('classic', null, 96, { expr: e.id, uid: 'same_expr' }).match(/style="overflow:visible;([^"]+)/)[1]);
  check(new Set(parameterStyles).size === Shared.EXPRESSIONS.length, 'All 17 expressions have distinct facial parameters even with the same SVG ID');
  const sleepySvg = Shared.avatarSvg('classic', null, 96, { expr: 'sleepy', uid: 'sleepy_lids' });
  const sleepyDoc = new JSDOM(sleepySvg, { contentType: 'image/svg+xml' });
  const sleepyLids = [...sleepyDoc.window.document.querySelectorAll('.avatar-lid')];
  check(sleepyLids.length === 2 && sleepyLids.every((lid) => Number(lid.getAttribute('opacity')) === Shared.FACE_PARAMS.sleepy.lid), 'Sleepy expression animates both visor eyelids');
  sleepyDoc.window.close();
  check(Shared.faceMouthPath(2.6, 0) === 'M31.4,31 Q34.2,31.83 37,31' && Shared.faceMouthPath(0, 1).startsWith('M32.5,31'), 'Shared mouth paths stay within the new visor');
  const staticAvatar = Shared.avatarSvg('classic', Shared.skinColor('classic'), 240, { uid: 'static' });
  const inlineFallback = Shared.avatarSvg('classic', Shared.skinColor('classic'), 60, { uid: 'static_compact' });
  const normalizeLineEndings = (text) => text.replace(/\r\n/g, '\n');
  const readNormalized = (file) => normalizeLineEndings(fs.readFileSync(file, 'utf8'));
  check(normalizeLineEndings('first\r\nsecond') === 'first\nsecond',
    'Fallback comparisons support Windows and Unix line endings');
  check(readNormalized(path.join(HUD, 'avatar-classic.svg')).trim() === staticAvatar &&
    readNormalized(path.join(HUD, 'index.html')).includes(inlineFallback), 'Offline SVG and inline HUD fallbacks match the shared classic model');
  const expectedHeadFallback = Shared.avatarSvg('classic', Shared.skinColor('classic'), 240, { uid: 'static_head' })
    .replace('<g class="robot-arms">', '<g class="robot-arms" display="none">')
    .replace('<g class="robot-torso">', '<g class="robot-torso" display="none">');
  const headFallback = readNormalized(path.join(HUD, 'avatar-classic-head.svg')).trim();
  check(headFallback === expectedHeadFallback, 'Head-only image fallback is generated from the current classic model');
  const headFallbackDoc = new JSDOM(headFallback, { contentType: 'image/svg+xml' });
  check(['.robot-arms', '.robot-torso'].every((sel) => headFallbackDoc.window.document.querySelector(sel).getAttribute('display') === 'none') &&
    Boolean(headFallbackDoc.window.document.querySelector('.avatar-face-rig')), 'Head-only image fallback hides both body groups but keeps the expressive face');
  headFallbackDoc.window.close();

  const previousImage = global.Image;
  const loadedSvgs = [], drawCalls = [];
  try {
    global.Image = class TestImage {
      constructor() { this.complete = true; this.naturalWidth = 136; }
      set src(value) { loadedSvgs.push(decodeURIComponent(value.split(',').slice(1).join(','))); }
    };
    const ctx = makeCtx({});
    ctx.drawImage = (...args) => drawCalls.push(args.slice(1));
    Shared.SKINS.forEach((skin) => Shared.drawAvatar(ctx, { skin: skin.id, width: 96, height: 96, expr: 'wink', reducedMotion: true }));
    check(loadedSvgs.length === 24 && loadedSvgs.every((svg) => svg.includes('robot-torso') && svg.includes('robot-chest') && !svg.includes('class="avatar-face-rig"') && svg.includes('data-motion="off"')), 'Canvas avatars decode the same static face-free robot model for all 24 skins');
    check(drawCalls.length === 24 && drawCalls.every((args) => args.join(',') === '-2,0,68,68'), 'Canvas avatars align the face with the letterboxed SVG model');
  } finally {
    if (previousImage === undefined) delete global.Image; else global.Image = previousImage;
  }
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

// The voice pipeline is exercised with deterministic PCM and mocked responses,
// not a physical microphone or a real speech-to-text service.
async function testVoiceErrorSignals() {
  const Voice = require(path.join(HUD, 'voice-engine.js'));
  const statuses = [], results = [];
  const engine = new Voice.Engine({ onStatus: (message, tone) => statuses.push({ message, tone }), onResult: result => results.push(result) });
  engine.active = true;
  engine.mode = 'handsfree';
  engine.json = async () => ({ ok: true, heard: false, engine: 'no_engine' });
  await engine._shipPcm(new Float32Array(6000), true);
  check(statuses.some(s => s.tone === 'err' && /speech-to-text/i.test(s.message)), 'A no-engine PCM response emits a real voice error cue');
  check(results.length === 1 && results[0].engine === 'no_engine', 'Voice diagnostics still receive the no-engine result');
  engine.lastShipAt = 0;
  engine.json = async () => { throw new Error('network down'); };
  await engine._shipPcm(new Float32Array(6000), true);
  check(statuses.some(s => s.tone === 'err' && /upload failed/i.test(s.message)), 'A failed PCM upload emits a voice error');
  engine.lastShipAt = 0;
  let finishUpload, uploads = 0;
  engine.json = () => { uploads++; return new Promise(resolve => { finishUpload = resolve; }); };
  const pendingUpload = engine._shipPcm(new Float32Array(6000), true);
  engine.lastShipAt = 0;
  await engine._shipPcm(new Float32Array(6000), true);
  check(uploads === 1, 'Only one voice utterance is in flight per voice engine');
  finishUpload({ ok: true, heard: false, engine: 'silence' });
  await pendingUpload;
  engine.lastShipAt = 0;
  engine.json = async () => { const e = new Error('aborted'); e.name = 'AbortError'; throw e; };
  await engine._shipPcm(new Float32Array(6000), true);
  check(statuses.some(s => /timed out.*may still finish/i.test(s.message)), 'A voice timeout warns that the server might still finish the command');
  engine.json = async () => ({ ok: false, error: 'cannot answer' });
  const countBeforeRouteError = results.length;
  await engine._routeTranscript('test command', 'mock recognition');
  check(statuses.some(s => s.tone === 'err' && /cannot answer/i.test(s.message)), 'An explicit transcript routing failure is not reported as a successful result');
  check(results.length === countBeforeRouteError, 'Failed transcript routing does not emit a false successful result');
  engine.stop();

  let finishHost;
  const hostEvents = [];
  const host = new Voice.Engine({ onStatus: (message, tone) => hostEvents.push({ message, tone }) });
  host.active = true; host.mode = 'handsfree';
  host.json = () => new Promise(resolve => { finishHost = resolve; });
  host._startHostLoop('handsfree');
  check(host.status().active && !host.status().captureConfirmed, 'A host-mic request is not treated as confirmed capture before it succeeds');
  finishHost({ ok: true, heard: false, engine: 'silence' });
  await sleep(10);
  check(host.status().captureConfirmed && hostEvents.some(e => e.tone === 'ok'), 'A successful host-mic recording confirms listening');
  host.stop();

  const cancelled = new Voice.Engine({ onStatus: (message, tone) => hostEvents.push({ message, tone }) });
  cancelled.active = true; cancelled.mode = 'wake';
  cancelled.json = () => new Promise(resolve => { finishHost = resolve; });
  cancelled._startHostLoop('wake');
  cancelled.stop();
  const countBeforeLateResult = hostEvents.length;
  finishHost({ ok: true, heard: false, engine: 'silence' });
  await sleep(10);
  check(!cancelled.status().captureConfirmed && hostEvents.length === countBeforeLateResult, 'A late host response cannot revive a stopped voice session');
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
    if (url.startsWith('http://jarvis.test/')) {
      const file = path.resolve(ROOT, '.' + decodeURIComponent(new URL(url).pathname));
      if (!file.startsWith(ROOT + path.sep)) return null;
      try { return Promise.resolve(fs.readFileSync(file)); } catch (_) { return null; }
    }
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

  // Timers belong to the jsdom window so close() also stops recurring RAFs.
  window.requestAnimationFrame = (cb) => window.setTimeout(() => cb(window.performance.now()), 0);
  window.cancelAnimationFrame = (id) => window.clearTimeout(id);
  window.requestIdleCallback = (cb) => window.setTimeout(() => cb({ didTimeout: false, timeRemaining: () => 10 }), 0);
  window.cancelIdleCallback = (id) => window.clearTimeout(id);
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
    if (u.includes('/api/reminders')) return jsonResponse({ ok: true, reminders: state.reminders || [] });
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
      proto.status = function status() {
        state.voiceInstance = this;
        return state.voiceStatus || { mode: 'idle', path: null, active: false };
      };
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
    // Legacy pages need a non-opaque origin for their shared localStorage.
    url: relativePath.startsWith('ui/') ? 'http://jarvis.test/' + relativePath : 'file://' + file,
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
  includes($('avatarHeadImg').getAttribute('src'), 'avatar-classic-head.svg', 'Compact image fallback uses the head-only model');
  const persistentAvatar = $('avatarLive').querySelector('svg');
  check(Boolean(persistentAvatar), 'Morphing avatar upgrades the static fallback to an inline gallery SVG');
  const avatarPartOpacity = (part) => window.getComputedStyle($('avatarLive').querySelector(part)).opacity;
  check(avatarPartOpacity('.robot-arms') === '0' && avatarPartOpacity('.robot-torso') === '0', 'Compact island hides the avatar arms and torso');
  includes(window.getComputedStyle(persistentAvatar).transform, 'translateY(24%) scale(1.12)', 'Compact island frames and centers the complete head');
  // Exercise the static and image-only recovery paths without replacing the rig.
  const savedAvatarNodes = [...$('avatarLive').childNodes];
  const wasAvatarReady = $('avatarArt').classList.contains('avatar-ready');
  $('avatarArt').classList.remove('avatar-ready');
  check(window.getComputedStyle($('avatarHeadImg')).display === 'none' && window.getComputedStyle($('avatarArtImg')).display === 'none', 'Inline fallback does not double-paint the image fallbacks before JavaScript upgrades it');
  $('avatarLive').replaceChildren();
  check(window.getComputedStyle($('avatarHeadImg')).display === 'block' && window.getComputedStyle($('avatarArtImg')).display === 'none', 'Image-only compact fallback shows the head');
  $('islandShell').classList.add('expanded');
  check(window.getComputedStyle($('avatarHeadImg')).display === 'none' && window.getComputedStyle($('avatarArtImg')).display === 'block', 'Image-only expanded fallback shows the full body');
  $('islandShell').classList.remove('expanded');
  $('avatarLive').replaceChildren(...savedAvatarNodes);
  $('avatarArt').classList.toggle('avatar-ready', wasAvatarReady);
  check($('avatarLive').querySelector('svg').getAttribute('data-skin') === 'classic', 'HUD opens with Sentinel Prime as the default avatar');
  check($('avatarLive').querySelector('svg').dataset.motion === 'auto', 'HUD companion uses automatic expression gestures');
  check(Boolean($('avatarLive').querySelector('.skin-blush')) && Boolean($('avatarLive').querySelector('.skin-eye')), 'Live HUD avatar keeps addressable face details');
  const shellMaterial = persistentAvatar.querySelector('radialGradient[id^="shell_"] stop').getAttribute('stop-color');
  for (const [input, normalized, rgb] of [['#ff0000', '#FF0000', '255, 0, 0'], ['#000', '#000000', '0, 0, 0'], ['#f0a', '#FF00AA', '255, 0, 170']]) {
    window.dispatchIpc('ui-settings-update', { customAccentHex: input });
    check(document.documentElement.style.getPropertyValue('--accent') === normalized && document.documentElement.style.getPropertyValue('--accent-rgb') === rgb,
      `HUD applies the exact ${normalized} theme and RGB channels`);
    check($('avatarLive').querySelector('svg') === persistentAvatar && persistentAvatar.style.getPropertyValue('--skin-glow') === normalized,
      `HUD recolors the live LEDs for ${normalized} without replacing the rig`);
    check(persistentAvatar.querySelector('radialGradient[id^="shell_"] stop').getAttribute('stop-color') === shellMaterial,
      `HUD preserves the skin's material palette for ${normalized}`);
  }
  window.dispatchIpc('ui-settings-update', { themePreset: 'ocean_deep', customAccentHex: 'invalid' });
  check(document.documentElement.style.getPropertyValue('--accent') === '#38BDF8' && persistentAvatar.style.getPropertyValue('--skin-glow') === '#38BDF8', 'Invalid custom accent falls back to the selected theme in the HUD');
  window.dispatchIpc('ui-settings-update', { themePreset: 'stark_cyan', customAccentHex: '#00F0FF' });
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
  check($('avatarLive').querySelector('svg') === persistentAvatar && avatarPartOpacity('.robot-arms') === '1' && avatarPartOpacity('.robot-torso') === '1', 'Opening reveals the full body on the same live avatar');
  check(window.getComputedStyle(persistentAvatar).transform === 'none', 'Expanded HUD returns to full-body framing');
  $('islandBar').click();
  await sleep(10);
  check(!$('islandShell').classList.contains('expanded'), 'Clicking the compact island again collapses the HUD');
  check($('avatarLive').querySelector('svg') === persistentAvatar && avatarPartOpacity('.robot-arms') === '0' && avatarPartOpacity('.robot-torso') === '0', 'Collapsing returns the same avatar to head-only mode');

  $('drawerToggleBtn').click();
  await sleep(20);
  check($('islandShell').classList.contains('expanded'), 'HUD can open its command deck');
  check(window.getComputedStyle($('deckDrawer')).display === 'grid', 'Open HUD uses the two-column avatar/deck layout');
  includes(window.getComputedStyle($('deckDrawer')).gridTemplateColumns, 'var(--deck-avatar-col)', 'Single avatar rail adapts to the expanded-avatar setting');
  const expandedWidth = window.getComputedStyle($('avatarOrbBtn')).width;
  const expandedLeft = window.getComputedStyle($('avatarOrbBtn')).left;
  check(Boolean($('avatarArt').querySelector('img')) && expandedWidth === 'var(--deck-rig-size)', 'One avatar morphs to the adjustable expanded size');
  $('islandShell').classList.add('fit-compact');
  check(window.getComputedStyle($('avatarOrbBtn')).left === expandedLeft && window.getComputedStyle($('avatarOrbBtn')).width === expandedWidth && !window.getComputedStyle($('avatarOrbBtn')).transform.includes('0.78'), 'Narrow island scaling does not shrink or misplace the expanded avatar');
  $('islandShell').classList.remove('fit-compact');
  window.dispatchIpc('ui-settings-update', { showDeckAvatar: false });
  check(window.getComputedStyle($('avatarOrbBtn')).display === 'none' && window.getComputedStyle(document.querySelector('.deck-nav')).gridColumn === '1', `Hiding the deck avatar removes it without covering the expanded controls (display=${window.getComputedStyle($('avatarOrbBtn')).display}, column=${window.getComputedStyle(document.querySelector('.deck-nav')).gridColumn})`);
  window.dispatchIpc('ui-settings-update', { showDeckAvatar: true, showIslandAvatar: false });
  check(window.getComputedStyle($('avatarOrbBtn')).display !== 'none', 'Expanded avatar visibility is independent of the compact avatar setting');
  window.dispatchIpc('ui-settings-update', { showIslandAvatar: true });
  window.dispatchIpc('ui-settings-update', { avatarSkin: 'stark_mk85' });
  await sleep(20);
  check($('avatarLive').querySelector('svg').getAttribute('data-skin') === 'stark_mk85', 'Equipped gallery skin updates the single morphing avatar');
  check(avatarPartOpacity('.robot-arms') === '1' && avatarPartOpacity('.robot-torso') === '1', 'Changing skins while expanded keeps the full body visible');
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
  const lyricTextNode = $('lyricOrTitleText').firstChild;
  await sleep(260);
  check($('lyricOrTitleText').firstChild === lyricTextNode, 'Identical playback ticks do not restart or blank the lyric marquee');
  includes(text('deckTrack'), 'Sunflower', 'Music deck shows the song name');
  check(text('islandTrackName') === 'Sunflower' && text('islandTailLabel') === 'NOW PLAYING' && text('islandTailTitle').includes('remaining'), 'The track replaces the clock/date; the right readout shows playback without repeating the name');
  check(text('islandExtraLabel') === 'ARTIST' && text('islandExtraText') === 'Post Malone', 'The wide middle readout uses the artist when there is no next lyric');
  check(!$('islandTailProgress').hidden && parseFloat($('islandTailProgressFill').style.width) > 0 && text('islandTailTime').includes('2:38'), 'The compact readout shows real playback progress');
  window.dispatchIpc('ui-settings-update', { islandShowProgress: false, marqueeSpeed: 21 });
  check($('islandTailProgress').hidden && document.documentElement.style.getPropertyValue('--marquee-speed') === '21s', 'Progress visibility and text scroll duration are customizable');
  window.dispatchIpc('ui-settings-update', { islandShowProgress: true, marqueeSpeed: 13, islandRightContent: 'activity' });
  check(text('islandTailLabel') === 'JARVIS' && text('islandTailTitle') === text('assistantState'), `Right-side readout can show assistant activity instead of music (${text('islandTailTitle')})`);
  window.dispatchIpc('ui-settings-update', { islandRightContent: 'smart' });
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

  // No lyrics -> song once in the header plus a truthful message; empty track -> chosen filler.
  window.dispatchIpc('spotify-tick', {
    connected: true, state: 'playing', active: true, playing: true, is_playing: true,
    title: 'No Lyrics Track', track: 'No Lyrics Track', artist: 'Test Artist',
    position: 4, position_sec: 4, duration: 120, duration_sec: 120,
    lyrics: [], hasLyrics: false, updatedAtMs: Date.now(), source: 'test'
  });
  await sleep(30);
  check(text('islandTrackName') === 'No Lyrics Track' && text('lyricOrTitleText') === 'No synced lyrics available' && !text('islandTailTitle').includes('No Lyrics Track'), 'Without lyrics the Island shows the song only once');
  window.dispatchIpc('ui-settings-update', { islandHeaderContent: 'clock' });
  check($('islandTrackName').hidden && text('islandTailTitle').includes('No Lyrics Track') && text('lyricOrTitleText') === 'No synced lyrics available', 'Clock-header mode moves the song title to the right without duplication');
  window.dispatchIpc('ui-settings-update', { islandRightContent: 'off' });
  check(text('lyricOrTitleText').includes('No Lyrics Track'), 'The song remains visible if both its header and right readout are hidden');
  window.dispatchIpc('ui-settings-update', { islandHeaderContent: 'track', islandRightContent: 'smart', islandCenterContent: 'activity' });
  check(text('islandExtraLabel') === 'JARVIS' && text('islandExtraText') === text('assistantState'), 'The extra middle context can show assistant activity');
  window.dispatchIpc('ui-settings-update', { islandCenterContent: 'smart' });
  check(!$('islandShell').classList.contains('lyrics-active'), 'Island leaves lyrics-active mode when no lyrics exist');

  // A delayed lyric response must not replace the next track, and rendering
  // the music deck must not re-fetch the same lyric on every Spotify tick.
  const normalFetch = window.fetch;
  let finishOldLyrics;
  let newLyricsRequests = 0;
  window.fetch = (url, opts) => {
    if (String(url).includes('track_name=RaceOld')) return new Promise(resolve => { finishOldLyrics = resolve; });
    if (String(url).includes('track_name=RaceNew')) { newLyricsRequests++; return Promise.resolve(jsonResponse({ syncedLyrics: '[00:00.00] Correct new line\n[00:10.00] Next new line' })); }
    return normalFetch(url, opts);
  };
  const raceTrack = title => ({ connected: true, active: true, playing: true, title, artist: 'Test', position: 1, duration: 90, lyrics: [], updatedAtMs: Date.now() });
  window.dispatchIpc('spotify-tick', raceTrack('RaceOld'));
  window.dispatchIpc('spotify-tick', raceTrack('RaceNew'));
  await sleep(160);
  finishOldLyrics(jsonResponse({ syncedLyrics: '[00:00.00] Stale old song line' }));
  window.dispatchIpc('spotify-tick', raceTrack('RaceNew'));
  window.dispatchIpc('spotify-tick', raceTrack('RaceNew'));
  await sleep(160);
  check(text('lyricOrTitleText').includes('Correct new line') && !text('lyricOrTitleText').includes('Stale old song line'), 'A late old-track lyric response cannot overwrite the current song');
  check(text('islandExtraLabel') === 'UP NEXT' && text('islandExtraText') === 'Next new line', 'The wide middle area previews the actual next synchronized lyric');
  check(newLyricsRequests === 1, 'Rendering the expanded music deck does not repeatedly fetch lyrics for the same track');
  window.fetch = normalFetch;

  state.sockets[0].emit({ mode: 'idle', wakeEnabled: true, conversationMode: false });
  window.dispatchIpc('spotify-tick', { connected: false, state: 'offline', reason: 'daemon_not_running', updatedAtMs: Date.now() });
  window.dispatchIpc('ui-settings-update', { emptySongFill: 'clock', reducedMotion: true });
  await sleep(30);
  check(document.body.classList.contains('reduce-motion'), 'Reduced-motion setting applies to the HUD');
  includes(text('lyricOrTitleText'), 'Standby', 'Clock/date/system-pulse filler uses the real assistant state, not the wake setting');
  includes(text('spLinkState'), 'Spotify not connected', 'Offline Spotify link is reported honestly');
  check(text('islandTailLabel') === 'JARVIS' && text('islandTailTitle') === 'Standby' && $('islandTailProgress').hidden, 'No song switches the smart readout to real assistant activity');
  window.dispatchIpc('ui-settings-update', { emptySongFill: 'custom', emptySongText: 'Take a breath and keep going.' });
  check(text('lyricOrTitleText') === 'Take a breath and keep going.', 'A custom no-song message appears immediately');
  window.dispatchIpc('ui-settings-update', { emptySongFill: 'none' });
  check(text('lyricOrTitleText') === '', 'Minimal no-song mode truly clears the message');
  state.reminders = [{ text: 'Review the plan', dueAt: Date.now() + 60000, done: false }];
  window.dispatchIpc('ui-settings-update', { emptySongFill: 'agenda' });
  await sleep(20);
  includes(text('lyricOrTitleText'), 'Review the plan', 'The no-song reminder option reads real reminder data instead of a hard-coded empty agenda');
  window.dispatchIpc('spotify-tick', { connected: true, active: true, title: 'Paused Song', artist: 'Artist', playing: false, position: 10, duration: 80, updatedAtMs: Date.now() });
  check(text('islandTailLabel') === 'PAUSED' && text('islandTailTitle') === 'Playback paused' && text('islandTrackName') === 'Paused Song', 'Paused music is labeled as paused without repeating the song title');
  window.dispatchIpc('ui-settings-update', { emptySongFill: 'clock' });

  const clockChip = document.querySelector('.chip[data-fill="clock"]');
  check(Boolean(clockChip), 'Clock empty-song filler chip exists');
  clockChip.click();
  await sleep(20);
  check(state.ipcCalls.some((c) => c.channel === 'save-ui-settings' && c.payload && c.payload.emptySongFill === 'clock'), 'Clicking a filler chip saves that choice');
  check(clockChip.classList.contains('active'), 'Selected filler chip is highlighted');
  check(document.querySelectorAll('.chip[data-fill]').length === 7, 'HUD offers all seven filler choices once');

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
  check(text('islandTrackName') === 'Sunflower' && text('lyricOrTitleText') === 'Lyrics hidden', 'Lyrics toggle OFF keeps one song title and explains that lyrics are hidden');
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
  check(window.getComputedStyle($('islandDate')).display === 'none', 'Narrow playing island hides the date before higher-priority content');
  check(window.getComputedStyle($('islandClock')).display === 'none', 'Narrow playing island hides the clock before higher-priority content');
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

  // Emulate a timed studio selection while an automatic track reaction is
  // still active; a fresh explicit selection should take effect immediately.
  const realMatchMedia = window.matchMedia;
  try {
    const socket = state.sockets[0];
    const avatarNode = $('avatarLive').querySelector('svg');
    socket.emit({ mode: 'idle', conversationMode: false, expression: 'surprised', expressionUntil: window.Date.now() + 8000 });
    check(avatarNode.dataset.expression === 'surprised', 'A new timed studio expression immediately interrupts an older track reaction');
    socket.emit({ notificationsDnd: true });
    check(avatarNode.dataset.expression === 'cool', 'DND activation still triggers a fresh reaction');
    const selectedUntil = window.Date.now() + 8000;
    socket.emit({ notificationsDnd: true, expression: 'wink', expressionUntil: selectedUntil });
    socket.emit({ notificationsDnd: true, expression: 'wink', expressionUntil: selectedUntil });
    check(avatarNode.dataset.expression === 'wink', 'Repeated DND state heartbeats do not restart old reactions over a selected expression');
    socket.emit({ notificationsDnd: false });
    socket.emit({ expression: 'neutral', expressionUntil: window.Date.now() + 8000 });
    check(avatarNode.dataset.expression === 'neutral', 'Timed neutral is respected even during playback');
    socket.emit({ mode: 'speaking', conversationMode: true });
    check(avatarNode.dataset.expression === 'speaking' && $('islandShell').dataset.assistantState === 'speaking', 'Hands-free replies use the speaking pose and cue, not listening');
    socket.emit({ mode: 'thinking', conversationMode: true });
    check(avatarNode.dataset.expression === 'thinking' && $('islandShell').dataset.assistantState === 'thinking', 'Hands-free thinking uses its own pose and cue');
    socket.emit({ mode: 'listening', conversationMode: true });
    check($('islandShell').dataset.assistantState === 'idle' && text('assistantState') === 'Hands-free enabled', 'A mode toggle without an open capture path does not claim the microphone is listening');
    state.voiceStatus = { active: true, mode: 'handsfree', path: 'test microphone' };
    socket.emit({ mode: 'idle', conversationMode: true });
    check(avatarNode.dataset.expression === 'listening' && $('islandShell').dataset.assistantState === 'listening', 'An open hands-free capture path returns to listening when idle');
    state.voiceStatus = null;
    socket.emit({ mode: 'idle', conversationMode: false, expression: 'sad', expressionUntil: window.Date.now() - 1 });
    check(avatarNode.dataset.expression === 'happy', 'Expired timed expressions return to the music-derived mood');

    // A disconnected core must not leave a timed expression stuck when the
    // music is paused; use the configured default until a new state arrives.
    window.dispatchIpc('ui-settings-update', { defaultExpression: 'cool' });
    window.dispatchIpc('spotify-tick', { connected: true, is_playing: false, title: 'Sunflower', artist: 'Post Malone', volume: 75 });
    socket.emit({ expression: 'sad', expressionUntil: window.Date.now() + 8000 });
    socket.emit({ expression: 'sad', expressionUntil: window.Date.now() - 1 });
    check(avatarNode.dataset.expression === 'cool', 'Expired timed expressions fall back to the configured mood without music');
    window.dispatchIpc('ui-settings-update', { defaultExpression: 'neutral' });
    window.dispatchIpc('spotify-tick', { connected: true, state: 'playing', active: true, playing: true, is_playing: true, title: 'Sunflower', artist: 'Post Malone', volume: 75, bpm: 118 });
    socket.emit({ expression: 'neutral', expressionUntil: window.Date.now() + 8000 });

    window.matchMedia = (q) => ({ matches: q.includes('prefers-reduced-motion'), media: q, addListener() {}, removeListener() {}, addEventListener() {}, removeEventListener() {} });
    socket.emit({ expression: 'sleepy', expressionUntil: window.Date.now() + 8000 });
    check([...avatarNode.querySelectorAll('.avatar-lid')].every((lid) => Number(lid.getAttribute('opacity')) === window.JarvisShared.FACE_PARAMS.sleepy.lid),
      'OS reduced motion applies facial changes immediately without JS interpolation');
    const oldGaze = $('avatarArt').style.getPropertyValue('--eye-x');
    window.dispatchEvent(new window.MouseEvent('mousemove', { clientX: 700, clientY: 300 }));
    window.dispatchIpc('fast-tick', { lookX: 1, lookY: 1 });
    socket.emit({ expression: 'wink', expressionUntil: window.Date.now() + 8000 });
    await sleep(20);
    check($('avatarArt').style.getPropertyValue('--eye-x') === oldGaze, 'OS reduced motion also stops pointer and IPC gaze movement');
    window.matchMedia = realMatchMedia;
    window.dispatchEvent(new window.MouseEvent('mousemove', { clientX: 950, clientY: 500 }));
    window.matchMedia = (q) => ({ matches: q.includes('prefers-reduced-motion'), media: q, addListener() {}, removeListener() {}, addEventListener() {}, removeEventListener() {} });
    await sleep(20);
    check($('avatarArt').style.getPropertyValue('--eye-x') === oldGaze, 'Enabling reduced motion cancels a queued gaze update');
    socket.emit({ expression: 'neutral', expressionUntil: 0 });
  } finally {
    window.matchMedia = realMatchMedia;
  }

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

// ---------------------------------------------------------------- activity cues
async function testHudActivityCues() {
  const { dom, state } = await loadPage('hud_app/index.html');
  const { window } = dom;
  const $ = (id) => window.document.getElementById(id);
  try {
    const socket = state.sockets[0];
    socket.emit({ mode: 'idle', wakeEnabled: false, conversationMode: false, expression: 'neutral', expressionUntil: Date.now() + 10000 });
    check($('islandShell').dataset.assistantState === 'idle' && $('assistantState').textContent === 'Standby', 'A connected, inactive core shows Standby');
    check($('assistantState').getAttribute('aria-live') === 'polite' && !$('islandBar').contains($('assistantState')), 'Activity is announced accessibly in the expanded deck without cluttering the island');
    check(state.voiceInstance && typeof state.voiceInstance.opts.onStatus === 'function', 'Mock voice engine exposes the real status callback');
    state.voiceStatus = { active: true, mode: 'handsfree', path: 'Host microphone (server)', captureConfirmed: false };
    socket.emit({ mode: 'listening', wakeEnabled: false, conversationMode: true });
    check($('assistantState').textContent === 'Hands-free enabled', 'A host capture attempt does not claim listening before the microphone succeeds');
    state.voiceStatus.captureConfirmed = true;
    socket.emit({ mode: 'listening', conversationMode: true });
    check($('assistantState').textContent === 'Listening', 'A confirmed host capture shows listening');
    state.voiceStatus = { active: true, mode: 'wake', path: 'test capture' };
    socket.emit({ mode: 'idle', wakeEnabled: true, conversationMode: false });
    check($('islandShell').dataset.assistantState === 'listening' && $('assistantState').textContent === 'Wake listening', 'An active wake capture is identified as wake listening');
    check($('avatarLive').querySelector('svg').dataset.expression === 'neutral', 'Wake-word standby does not hide a deliberately selected mood');
    socket.emit({ mode: 'thinking', conversationMode: true });
    check($('islandShell').dataset.assistantState === 'thinking' && $('avatarOrbBtn').getAttribute('aria-label').includes('Thinking'), 'Thinking overrides an active capture in both visual and accessible cues');
    socket.emit({ mode: 'speaking' });
    check($('islandShell').dataset.assistantState === 'speaking' && $('assistantState').textContent === 'Speaking', 'Speaking overrides an active capture');
    state.voiceInstance.opts.onStatus('Voice upload failed', 'err');
    check($('islandShell').dataset.assistantState === 'error' && $('assistantState').textContent === 'Needs attention', 'A real voice error callback takes priority over speaking');
    state.voiceInstance.opts.onStatus('Continuous listening stopped.', 'info');
    check($('islandShell').dataset.assistantState === 'error', 'A subsequent informational callback does not erase an error');
    state.voiceInstance.opts.onStatus('Microphone recovered', 'ok');
    check($('islandShell').dataset.assistantState === 'speaking', 'A successful voice callback clears the error and restores the current state');
    socket.onclose();
    check($('islandShell').dataset.assistantState === 'offline' && $('assistantState').textContent === 'Core offline', 'Disconnect overrides stale speaking/listening state');
    check($('avatarLive').querySelector('svg').dataset.expression === 'confused', 'Offline core uses the existing concerned expression');
    state.voiceStatus = null;
    await sleep(1700);
    const reconnected = state.sockets[state.sockets.length - 1];
    check(reconnected !== socket && $('islandShell').dataset.assistantState === 'connecting', 'Reconnection does not claim an old mode before receiving state');
    reconnected.emit({ mode: 'idle', wakeEnabled: false, conversationMode: false });
    check($('islandShell').dataset.assistantState === 'idle' && $('assistantState').textContent === 'Standby', 'Fresh state restores Standby after reconnection');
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
  check([...document.querySelectorAll('#exprGrid .expr-card svg')].every((svg) => svg.dataset.motion === 'hover') &&
    $('exprPreview').querySelector('svg').dataset.motion === 'auto', 'Expression thumbnails pause until interaction while the large preview moves');
  const unchangedCard = document.querySelector('#exprGrid .expr-card[data-id="happy"] svg');
  window.ccPreviewExpr('speaking');
  check(document.querySelector('#exprGrid .expr-card[data-id="happy"] svg') === unchangedCard &&
    $('exprPreview').querySelector('svg').dataset.expression === 'speaking', 'Preview changes preserve unchanged thumbnail DOM and its animation state');
  window.ccOnState({ mode: 'thinking', expression: 'neutral' }); window.ccRenderFaces(false);
  check($('miniReactor').querySelector('svg').dataset.expression === 'thinking', 'Control Center live avatar responds to thinking mode');
  window.ccOnState({ mode: 'speaking', conversationMode: true }); window.ccRenderFaces(false);
  check($('miniReactor').querySelector('svg').dataset.expression === 'speaking' && $('sbExprTxt').textContent === 'speaking', 'Control Center displays speaking gestures during hands-free replies');
  window.ccOnState({ mode: 'idle', conversationMode: false, expression: 'sad', expressionUntil: window.Date.now() - 1 }); window.ccRenderFaces(false);
  check($('miniReactor').querySelector('svg').dataset.expression === 'neutral' && $('sbExprTxt').textContent === 'neutral', 'Control Center drops expired expressions even if the core is offline');
  window.ccOnState({ mode: 'idle', expression: 'neutral', expressionUntil: 0 }); window.ccRenderFaces(false);
  check($('miniReactor').querySelector('svg').getAttribute('data-skin') === 'classic', 'Control Center opens with Sentinel Prime');

  const inlineScript = [...document.querySelectorAll('script:not([src])')].map((s) => s.textContent).join('\n');
  const unwired = buttonCoverage(document, inlineScript);
  check(unwired.length === 0, `Every Control Center button has a handler (${unwired.slice(0, 5).join(', ')})`);
  cssContainmentChecks(window, document, 'control.html');

  check(typeof window.switchTab === 'function', 'Control Center exposes tab switching');
  window.setTgAuthUI({ qr_url: 'tg://login?token=preview_test_value', connected: true, authorized: false });
  const qr = $('appTgQrImg');
  check(qr.src.startsWith('data:image/gif;base64,') && !qr.classList.contains('hidden'), 'Telegram login QR is generated locally rather than sent to a third-party service');
  window.setTgAuthUI({ authorized: true });
  check(!qr.hasAttribute('src') && qr.classList.contains('hidden'), 'Successful Telegram authorization clears the transient QR');
  window.switchTab('ui');
  await sleep(30);
  const cards = document.querySelectorAll('#skinGalleryGrid .skin-card');
  check(cards.length === 24, 'HUD Studio lists all 24 Shared skins');
  check(document.querySelectorAll('#skinGalleryGrid .skin-card svg').length === 24, 'Every settings avatar is the exact gallery SVG');
  check([...cards].every((card) => card.querySelector('svg').dataset.motion === 'hover'), 'All 24 skin gallery avatars animate only on interaction');
  const paintIds = [...document.querySelectorAll('svg [id]')].map((element) => element.id);
  check(new Set(paintIds).size === paintIds.length, 'Simultaneous gallery and expression avatars do not collide in SVG paint-server IDs');
  check([...cards].map((c) => c.dataset.skin).join(',') === window.JarvisShared.SKINS.map((s) => s.id).join(','), 'Settings gallery order matches the single Shared catalog');
  check(document.querySelector('#skinGalleryGrid .skin-card.active'), 'Equipped avatar is highlighted');
  check(cards[0].dataset.skin === 'classic', 'Classic avatar is first and available to restore');
  includes(text('equippedSkinLbl'), 'classic', 'HUD Studio shows the equipped classic avatar');

  const ccLive = $('miniReactor').querySelector('svg');
  const ccCard = document.querySelector('#exprGrid .expr-card[data-id="happy"] svg');
  const ccMaterial = cards[1].querySelector('radialGradient[id^="shell_"] stop').getAttribute('stop-color');
  window.dispatchIpc('ui-settings-update', { customAccentHex: '#ff0000' });
  check(document.documentElement.style.getPropertyValue('--accent-rgb') === '255, 0, 0', 'Control Center keeps zero RGB channels for a red accent');
  check($('miniReactor').querySelector('svg') === ccLive && document.querySelector('#exprGrid .expr-card[data-id="happy"] svg') === ccCard,
    'A color-only theme change preserves live and expression-preview rigs');
  check([...document.querySelectorAll('#skinGalleryGrid .skin-svg-bot, #miniReactor .skin-svg-bot, #exprGrid .skin-svg-bot')].every(svg => svg.style.getPropertyValue('--skin-glow') === '#FF0000'),
    'All Control Center skin and expression previews match the active theme');
  check(cards[1].querySelector('radialGradient[id^="shell_"] stop').getAttribute('stop-color') === ccMaterial, 'Theme changes leave the skin material palette intact');
  window.dispatchIpc('ui-settings-update', { customAccentHex: '#000000' });
  check(document.documentElement.style.getPropertyValue('--accent-rgb') === '0, 0, 0' && ccLive.style.getPropertyValue('--skin-glow') === '#000000', 'Control Center preserves a black theme');
  window.dispatchIpc('ui-settings-update', { customAccentHex: '#00F0FF' });

  check([...cards].every((card) => card.getAttribute('role') === 'button' && card.getAttribute('tabindex') === '0'), 'Every gallery skin is keyboard accessible');
  cards[1].dispatchEvent(new window.KeyboardEvent('keydown', { key: 'Enter', bubbles: true }));
  await sleep(30);
  check(state.ipcCalls.some((c) => c.channel === 'save-ui-settings' && c.payload && c.payload.avatarSkin === cards[1].dataset.skin), 'Equipping a skin saves it through Electron settings');
  includes(text('equippedSkinLbl'), cards[1].dataset.skin, 'Equipped skin label updates immediately');
  check(cards[1].getAttribute('aria-pressed') === 'true' && cards[0].getAttribute('aria-pressed') === 'false', 'Gallery exposes its equipped skin to assistive technology');

  const restore = document.querySelector('button[onclick="ccRestoreClassicAvatar()"]');
  check(Boolean(restore), 'Restore classic avatar button exists');
  restore.click();
  await sleep(30);
  includes(text('equippedSkinLbl'), 'classic', 'Restore classic avatar button works');
  check(state.ipcCalls.some((c) => c.channel === 'save-ui-settings' && c.payload && c.payload.avatarSkin === 'classic'), 'Restore classic avatar saves the setting');

  const fillSelect = $('emptyFillSelect');
  check(Boolean(fillSelect), 'Control Center has one empty-song filler selector');
  check(document.querySelectorAll('#emptyFillSelect').length === 1, 'Empty-song filler setting is not duplicated');
  check([...fillSelect.options].map((o) => o.value).join(',') === 'status,quote,focus,agenda,clock,custom,none', 'Settings expose all seven empty-song fillers');
  const clockOption = [...fillSelect.options].find((o) => o.value === 'clock');
  check(Boolean(clockOption), 'Control Center offers the clock/date filler');
  fillSelect.value = 'clock';
  fillSelect.dispatchEvent(new window.Event('change'));
  await sleep(120);

  check(state.ipcCalls.some((c) => c.channel === 'save-ui-settings' && c.payload && c.payload.emptySongFill === 'clock'), 'Changing the filler selector saves that choice');
  check($('opSlider').value === '95' && $('glowSlider').value === '38', 'Granular settings sync from saved UI settings');

  const studioGrid = $('islandStudioGrid');
  check(Boolean(studioGrid) && studioGrid.dataset.built === 'true', 'Control Center builds the full Dynamic Island/HUD studio');
  for (const key of ['islandLyricsEnabled', 'islandStableWidth', 'islandHeaderContent', 'islandCenterContent', 'islandRightContent', 'islandShowProgress', 'marqueeSpeed', 'islandMaxWidth', 'expandedWidth', 'deckAvatarSize', 'rhythmBpm', 'flowCount', 'eyeTracking', 'dizzyPokes', 'showDeckAvatar']) {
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
  $('studio_islandHeaderContent').value = 'clock';
  $('studio_islandHeaderContent').dispatchEvent(new window.Event('change'));
  $('studio_islandCenterContent').value = 'artist';
  $('studio_islandCenterContent').dispatchEvent(new window.Event('change'));
  $('studio_islandRightContent').value = 'activity';
  $('studio_islandRightContent').dispatchEvent(new window.Event('change'));
  $('studio_islandShowProgress').checked = false;
  $('studio_islandShowProgress').dispatchEvent(new window.Event('change'));
  $('studio_marqueeSpeed').value = '21';
  $('studio_marqueeSpeed').dispatchEvent(new window.Event('input'));
  $('emptySongText').value = 'Build something wonderful.';
  $('emptySongText').dispatchEvent(new window.Event('input'));
  fillSelect.value = 'custom';
  fillSelect.dispatchEvent(new window.Event('change'));
  await sleep(140);
  const studioPatch = state.ipcCalls.slice(beforeStudioPatch)
    .filter((c) => c.channel === 'save-ui-settings')
    .map((c) => c.payload || {})
    .find((p) => p.islandMaxWidth === 980 && p.islandLyricsEnabled === false && p.lyricAlign === 'center' && p.islandHeaderContent === 'clock' && p.islandCenterContent === 'artist' && p.islandRightContent === 'activity' && p.islandShowProgress === false && p.marqueeSpeed === 21 && p.emptySongFill === 'custom' && p.emptySongText === 'Build something wonderful.');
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

// ------------------------------------------------------------- legacy skin views
async function testLegacySkinViews() {
  const galleryPage = await loadPage('ui/index.html');
  const islandPage = await loadPage('ui/island.html');
  const gallery = galleryPage.dom.window;
  const island = islandPage.dom.window;
  try {
    check(galleryPage.state.errors.length === 0 && islandPage.state.errors.length === 0, 'Legacy gallery and island load without script errors');
    const cards = [...gallery.document.querySelectorAll('#skins-grid > [data-skin]')];
    check(cards.length === 24 && cards.every((card) => card.querySelector('.robot-torso') && card.querySelector('.robot-visor')), 'Legacy gallery displays all 24 complete shared robot skins');
    check(cards.every((card) => card.querySelector('svg').dataset.motion === 'hover') &&
      island.document.querySelector('#avatar-canvas svg').dataset.motion === 'auto',
    'Legacy gallery limits animation to interaction while its island stays lively');
    const legacyAvatar = island.document.querySelector('#avatar-canvas svg');
    check(['.robot-arms', '.robot-torso'].every((sel) => island.getComputedStyle(legacyAvatar.querySelector(sel)).display === 'none') &&
      island.getComputedStyle(legacyAvatar).transform.includes('translateY(24%)'), 'Legacy compact island also frames only the head');
    const nova = cards.find((card) => card.dataset.skin === 'nova');
    nova.dispatchEvent(new gallery.KeyboardEvent('keydown', { key: 'Enter', bubbles: true }));
    await sleep(20);
    check(gallery.localStorage.getItem('jarvis_skin_id') === 'nova' && nova.getAttribute('aria-pressed') === 'true', 'Legacy gallery equips a skin by keyboard and saves its stable ID');
    check(galleryPage.state.fetches.some((f) => f.url === '/api/skin' && f.body.skinId === 'nova'), 'Legacy gallery sends the selected skin to the same-origin API');
    island.dispatchEvent(new island.StorageEvent('storage', { key: 'jarvis_skin_id', newValue: 'nova' }));
    check(island.document.querySelector('#avatar-canvas svg').dataset.skin === 'nova', 'An open legacy island updates when the gallery selection changes');
    island.cycleSkin();
    const cycled = island.localStorage.getItem('jarvis_skin_id');
    check(island.localStorage.getItem('jarvis_skin') === String(island.JarvisShared.SKINS.findIndex(s => s.id === cycled)), 'Cycling a legacy skin keeps the numeric compatibility index in sync');
    gallery.dispatchEvent(new gallery.StorageEvent('storage', { key: 'jarvis_skin_id', newValue: cycled }));
    check(gallery.document.querySelector(`#skins-grid > [data-skin="${cycled}"]`).getAttribute('aria-pressed') === 'true', 'Legacy gallery reflects skins cycled from the island');
  } finally {
    gallery.close();
    island.close();
  }
}

// ------------------------------------------------- Phase 5 HUD hardening
function testHudHardening() {
  const mainJs = fs.readFileSync(path.join(HUD, 'main.js'), 'utf8');
  check((mainJs.match(/sandbox: true/g) || []).length >= 2, 'main.js: both windows run sandboxed');
  check(!/sandbox: false/.test(mainJs), 'main.js: no unsandboxed window remains');
  check((mainJs.match(/nodeIntegration: false/g) || []).length >= 2, 'main.js: nodeIntegration stays off');
  check(/logMainError\('uncaughtException'\)|logMainError\("uncaughtException"\)|uncaughtException[^\n]*logMainError/.test(mainJs),
    'main.js: uncaught exceptions are logged, not swallowed');

  const control = fs.readFileSync(path.join(HUD, 'control.html'), 'utf8');
  check(/function jsStr\(s\)/.test(control), 'control.html: jsStr helper is defined');
  check(!/'\$\{(?:esc|ccEsc)\(/.test(control),
    'control.html: no HTML-only escaping inside JS string handler arguments');
  check((control.match(/jsStr\(/g) || []).length >= 10, 'control.html: handler arguments use jsStr');
  // jsStr behaviour, extracted and exercised directly.
  const escSrc = control.match(/function esc\(s\) \{[\s\S]*?\n\}/)[0];
  const jsStrSrc = control.match(/function jsStr\(s\) \{[\s\S]*?\n\}/)[0];
  const make = new Function(`${escSrc}\n${jsStrSrc}\nreturn jsStr;`);
  const jsStr = make();
  const payload = `x');alert(1);//`;
  const encoded = jsStr(payload);
  check(!encoded.includes(`');`), 'jsStr: quote breakout is neutralised');
  check(encoded.includes("\\'") || encoded.includes('&#39;'), 'jsStr: quote is escaped for the JS string');
  check(jsStr('a\\b') .includes('\\\\'), 'jsStr: backslashes are doubled');
  check(!jsStr('<b>').includes('<'), 'jsStr: angle brackets cannot break out');

  // Phase 5 follow-ups: Spotify honesty, auto-collapse + pin, hit-testing.
  const index = fs.readFileSync(path.join(HUD, 'index.html'), 'utf8');
  check(index.includes('id="hudPinBtn"'), 'index.html: pin button exists');
  check(/hudPinned: false/.test(index) && /hudPinned = Boolean/.test(mainJs),
    'pin setting defaults off and is sanitised in main');
  check(/function maybeAutoCollapse\(\)/.test(index), 'index.html: auto-collapse check exists');
  check(/uiSettings\.hudPinned\) return/.test(index), 'auto-collapse honours the pin');
  check(/save-ui-settings', \{ hudPinned/.test(index), 'pin choice is persisted');
  check(/ResizeObserver/.test(index) && /mouseleave/.test(index),
    'hit region refreshes on resize and pointer leave');
  check(index.includes("winsdk_missing: 'Install winsdk"), 'HUD explains missing winsdk honestly');
  check(/spotify-daemon-spawn/.test(mainJs), 'main.js: Spotify daemon spawn errors are logged');
  check(/EXPECTED_SPOTIFY_DAEMON_VERSION = 5/.test(mainJs) && /spotify-daemon-stale/.test(mainJs)
    && /tasklist \/FI/.test(mainJs),
    'main.js: stale pre-update Spotify daemon is restarted (identity-checked)');
  check(/wedgedSinceMs > 90000/.test(mainJs) && /payload\.reason === 'smtc_timeout'/.test(mainJs),
    'main.js: wedged SMTC daemon is restarted after a sustained timeout');
  check(/hudAutoCollapseSec: 20/.test(mainJs) && /hudAutoCollapseSec: 20/.test(index),
    'auto-collapse default is 20s in shell and renderer');
  check(/if \(ev && inside\) noteHudInteraction\(\)/.test(index),
    'parked pointer does not count as HUD interaction');
  const shared = fs.readFileSync(path.join(HUD, 'jarvis-shared.js'), 'utf8');
  check(/daemonVersion: toNumber\(r\.daemonVersion/.test(shared),
    'jarvis-shared: daemon version is normalised for staleness checks');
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
    testHudHardening();
    testStaticIpcContract();
    await testVoiceErrorSignals();
    await testHud();
    await testHudActivityCues();
    await testControlCenter();
    await testLegacySkinViews();
    console.log(`frontend smoke: ${results.length} checks passed`);
    for (const line of results) console.log('  ✓ ' + line);
  } catch (err) {
    console.error('frontend smoke FAILED:', err && (err.stack || err.message || err));
    process.exitCode = 1;
  }
})();
