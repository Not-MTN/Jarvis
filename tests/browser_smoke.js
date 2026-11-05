/*
 * Real Chromium layout/paint smoke test, using the repository's deliberately
 * mocked preview bridge. This is NOT a packaged Electron, microphone, Spotify,
 * GPU-driver or Windows hardware test.
 *
 * CHROME_PATH=/path/to/chrome npm run test:browser
 * The preview server starts on a temporary local port and is stopped afterwards.
 */
'use strict';

const assert = require('node:assert/strict');
const { spawn, spawnSync } = require('node:child_process');
const fs = require('node:fs');
const net = require('node:net');
const path = require('node:path');
const { chromium } = require('playwright-core');

const ROOT = path.resolve(__dirname, '..');
const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
let checks = 0;
function check(value, message) { assert.ok(value, message); checks++; }

function chromePath() {
  if (process.env.CHROME_PATH) return process.env.CHROME_PATH;
  const candidates = process.platform === 'win32'
    ? [path.join(process.env.PROGRAMFILES || 'C:\\Program Files', 'Google/Chrome/Application/chrome.exe'),
       path.join(process.env['PROGRAMFILES(X86)'] || 'C:\\Program Files (x86)', 'Microsoft/Edge/Application/msedge.exe')]
    : process.platform === 'darwin'
      ? ['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge']
      : ['chromium', 'chromium-browser', 'google-chrome', 'google-chrome-stable'].map(name => {
          const result = spawnSync('which', [name], { encoding: 'utf8' });
          return result.status === 0 ? result.stdout.trim() : '';
        });
  const found = candidates.find(candidate => candidate && fs.existsSync(candidate));
  if (!found) throw new Error('Set CHROME_PATH to an installed Chromium, Chrome or Edge executable.');
  return found;
}

async function unusedPort() {
  const server = net.createServer();
  await new Promise((resolve, reject) => server.once('error', reject).listen(0, '127.0.0.1', resolve));
  const port = server.address().port;
  await new Promise(resolve => server.close(resolve));
  return port;
}
async function startPreview(port) {
  const python = process.env.PYTHON || (process.platform === 'win32' ? 'python' : 'python3');
  const child = spawn(python, ['-u', 'tools/preview_hud.py'], {
    cwd: ROOT, env: { ...process.env, PORT: String(port) }, stdio: ['ignore', 'pipe', 'pipe']
  });
  await new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error('Preview server did not start')), 15000);
    child.once('error', err => { clearTimeout(timer); reject(err); });
    child.once('exit', code => { clearTimeout(timer); reject(new Error(`Preview server exited ${code}`)); });
    child.stdout.on('data', data => {
      if (String(data).includes('Jarvis HUD preview:')) { clearTimeout(timer); resolve(); }
    });
    child.stderr.on('data', data => process.stderr.write(data));
  });
  return child;
}

// The preview supplies its own WebSocket and voice bridge. Intercept their
// constructors so the test can deliver deterministic mode/error events.
function installPreviewHooks() {
  let Socket = window.WebSocket;
  Object.defineProperty(window, 'WebSocket', {
    configurable: true,
    get: () => Socket,
    set: Next => {
      Socket = class extends Next {
        constructor(...args) { super(...args); window.__jarvisTestSocket = this; }
      };
    }
  });
  let Voice = window.JarvisVoice;
  Object.defineProperty(window, 'JarvisVoice', {
    configurable: true,
    get: () => Voice,
    set: next => {
      const Engine = next.Engine;
      next.Engine = class extends Engine {
        constructor(...args) { super(...args); window.__jarvisTestVoice = this; }
      };
      Voice = next;
    }
  });
}
async function openHud(browser, base, viewport, scale) {
  const context = await browser.newContext({ viewport, deviceScaleFactor: scale, reducedMotion: 'reduce' });
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.addInitScript(installPreviewHooks);
  await page.goto(base + '/', { waitUntil: 'domcontentloaded' });
  await page.waitForSelector('#avatarLive svg[data-avatar-base]');
  await page.waitForFunction(() => document.querySelector('#islandShell').dataset.assistantState === 'idle');
  return { context, page, errors };
}
async function assertReachable(page, selector, description) {
  const locator = page.locator(selector);
  await locator.scrollIntoViewIfNeeded();
  const info = await locator.evaluate(element => {
    const r = element.getBoundingClientRect();
    const x = (r.left + r.right) / 2, y = (r.top + r.bottom) / 2;
    const hit = document.elementFromPoint(x, y);
    return { x, y, w: r.width, h: r.height, width: innerWidth, height: innerHeight,
      hit: Boolean(hit && (hit === element || element.contains(hit))) };
  });
  check(info.w > 0 && info.h > 0 && info.x >= 0 && info.x <= info.width && info.y >= 0 && info.y <= info.height && info.hit,
    `${description} must be reachable without being covered: ${JSON.stringify(info)}`);
}

async function testThemesAndActivity(browser, base) {
  const { context, page, errors } = await openHud(browser, base, { width: 1440, height: 620 }, 1);
  try {
    const result = await page.evaluate(() => {
      const fail = [];
      const ids = window.JarvisShared.SKINS.map(s => s.id);
      const colorInputs = [['#f00', '#FF0000', 'rgb(255, 0, 0)'], ['#000', '#000000', 'rgb(0, 0, 0)'], ['#A855F7', '#A855F7', 'rgb(168, 85, 247)']];
      for (const expanded of [false, true]) {
        if (expanded) document.querySelector('#islandBar').click();
        for (const id of ids) {
          window.dispatchIpc('ui-settings-update', { avatarSkin: id, reducedMotion: true });
          const svg = document.querySelector('#avatarLive svg');
          const material = svg.querySelector('radialGradient[id^="shell_"] stop').getAttribute('stop-color');
          const body = getComputedStyle(svg.querySelector('.robot-torso')).opacity;
          if (body !== (expanded ? '1' : '0')) fail.push(`${id}: incorrect compact/expanded body`);
          for (const [input, hex, rgb] of colorInputs) {
            window.dispatchIpc('ui-settings-update', { customAccentHex: input });
            if (document.querySelector('#avatarLive svg') !== svg) fail.push(`${id}: color replaced the rig`);
            if (svg.style.getPropertyValue('--skin-glow') !== hex || getComputedStyle(svg.querySelector('.robot-visor')).stroke !== rgb || getComputedStyle(svg.querySelector('.avatar-pupil')).stroke !== rgb) fail.push(`${id}: LED did not match ${hex}`);
            if (svg.querySelector('radialGradient[id^="shell_"] stop').getAttribute('stop-color') !== material) fail.push(`${id}: material changed`);
          }
        }
      }
      window.dispatchIpc('ui-settings-update', { avatarSkin: 'classic', customAccentHex: '#00F0FF', reducedMotion: true });
      return { skins: ids.length, fail };
    });
    check(result.skins === 24 && result.fail.length === 0, `All 24 materials, two framings and red/black/purple LEDs: ${result.fail.join('; ')}`);
    check(await page.locator('#islandBar button').count() === 1, 'Compact island still has exactly one button');
    check(await page.locator('#islandBar #assistantState').count() === 0, 'Activity badge remains outside the compact island');

    // An actual theme choice in Control Center travels through the mock IPC /
    // storage bridge to the already-open HUD without reconstructing the rig.
    await page.evaluate(() => { window.__beforeTheme = document.querySelector('#avatarLive svg'); });
    const cc = await context.newPage();
    cc.on('pageerror', error => errors.push(error.message));
    await cc.goto(base + '/control.html', { waitUntil: 'domcontentloaded' });
    await cc.waitForSelector('#skinGalleryGrid .skin-svg-bot', { state: 'attached' });
    await cc.evaluate(() => window.ccSetTheme('arc_gold'));
    await page.waitForFunction(() => document.querySelector('#avatarLive svg').style.getPropertyValue('--skin-glow') === '#FACC15');
    const sync = await page.evaluate(() => ({
      same: window.__beforeTheme === document.querySelector('#avatarLive svg'),
      rgb: getComputedStyle(document.querySelector('#avatarLive .avatar-pupil')).stroke,
      accent: document.documentElement.style.getPropertyValue('--accent')
    }));
    check(sync.same && sync.rgb === 'rgb(250, 204, 21)' && sync.accent === '#FACC15', 'Control Center theme synchronizes to the existing HUD rig');
    check(await cc.locator('#skinGalleryGrid .skin-svg-bot').count() === 24, 'Control Center displays all 24 skins');
    check(await cc.evaluate(() => [...document.querySelectorAll('#skinGalleryGrid .skin-svg-bot')].every(s => s.style.getPropertyValue('--skin-glow') === '#FACC15')), 'All gallery LEDs follow the same theme');
    await cc.close();

    const emit = payload => page.evaluate(data => window.__jarvisTestSocket.onmessage({ data: JSON.stringify(data) }), payload);
    await emit({ mode: 'listening', conversationMode: true, wakeEnabled: false, expression: 'neutral', expressionUntil: Date.now() + 10000 });
    check(await page.locator('#assistantState').textContent() === 'Hands-free enabled', 'Enabled hands-free without capture does not pretend to listen');
    await emit({ mode: 'thinking' });
    check(await page.locator('#islandShell').getAttribute('data-assistant-state') === 'thinking', 'Thinking gets its own state');
    await emit({ mode: 'speaking' });
    check(await page.locator('#islandShell').getAttribute('data-assistant-state') === 'speaking', 'Speaking overrides hands-free');
    await page.evaluate(() => window.__jarvisTestVoice.opts.onStatus('Mock voice failure', 'err'));
    check(await page.locator('#islandShell').getAttribute('data-assistant-state') === 'error', 'Voice errors have an accessible attention cue');
    await page.evaluate(() => window.__jarvisTestVoice.opts.onStatus('Mock voice recovery', 'ok'));
    check(await page.locator('#islandShell').getAttribute('data-assistant-state') === 'speaking', 'Voice recovery restores the current state');
    await page.evaluate(() => window.__jarvisTestSocket.onclose());
    check(await page.locator('#islandShell').getAttribute('data-assistant-state') === 'offline', 'Disconnect takes precedence over stale state');
    await page.waitForFunction(() => document.querySelector('#islandShell').dataset.assistantState === 'idle', null, { timeout: 5000 });
    check(await page.locator('#assistantState').textContent() === 'Standby', 'Reconnect replaces stale state');
    check(await page.evaluate(() => getComputedStyle(document.querySelector('#avatarLive .avatar-arm-motion')).animationName === 'none'), 'OS reduced motion disables avatar gestures');
    check(errors.length === 0, `No renderer errors: ${errors.join('; ')}`);
  } finally { await context.close(); }
}

async function testCompactContent(browser, base) {
  const { context, page, errors } = await openHud(browser, base, { width: 1000, height: 185 }, 1);
  try {
    await page.waitForFunction(() => document.querySelector('#islandShell').classList.contains('has-tail') && document.querySelector('#islandShell').classList.contains('has-extra'));
    const playing = await page.evaluate(() => {
      const line = document.querySelector('#lyricOrTitle').getBoundingClientRect();
      const extra = document.querySelector('#islandExtra').getBoundingClientRect();
      const tail = document.querySelector('#islandTail').getBoundingClientRect();
      return { label: document.querySelector('#islandTailLabel').textContent,
        title: document.querySelector('#islandTrackName').textContent,
        nextLabel: document.querySelector('#islandExtraLabel').textContent,
        next: document.querySelector('#islandExtraText').textContent,
        remaining: document.querySelector('#islandTailTitle').textContent,
        progress: !document.querySelector('#islandTailProgress').hidden,
        separated: line.right <= extra.left && extra.right <= tail.left };
    });
    check(playing.label === 'NOW PLAYING' && playing.title === 'Sunflower' && playing.nextLabel === 'UP NEXT' && playing.next.includes('She was') && playing.remaining.includes('remaining') && playing.progress && playing.separated,
      `The wide reserve shows the song, next lyric and progress without overlaps: ${JSON.stringify(playing)}`);
    await page.evaluate(() => window.dispatchIpc('spotify-tick', { connected: true, active: true, playing: true,
      title: 'No Lyrics Song', artist: 'Example Artist', duration: 120, position: 3, lyrics: [], updatedAtMs: Date.now() }));
    check(await page.locator('#islandTrackName').textContent() === 'No Lyrics Song' && await page.locator('#lyricOrTitleText').textContent() === 'No synced lyrics available' &&
      await page.locator('#islandExtraText').textContent() === 'Example Artist' && !(await page.locator('#islandTailTitle').textContent()).includes('No Lyrics Song'),
      'A song without lyrics has one title, a clear explanation and useful artist/progress context');
    await page.evaluate(() => window.dispatchIpc('ui-settings-update', { islandHeaderContent: 'clock' }));
    check(await page.locator('#islandTrackName').isHidden() && (await page.locator('#islandTailTitle').textContent()).includes('No Lyrics Song') && await page.locator('#lyricOrTitleText').textContent() === 'No synced lyrics available',
      'The optional clock/date header moves the song to the right without duplicating it');
    await page.evaluate(() => window.dispatchIpc('ui-settings-update', { islandHeaderContent: 'track' }));
    await page.evaluate(async () => {
      await window.jarvisIpc.invoke('save-ui-settings', { emptySongFill: 'custom', emptySongText: 'Your own quiet message.' });
      window.jarvisIpc.send('media-control', { action: 'pause' });
    });
    await page.waitForFunction(() => document.querySelector('#islandTailLabel').textContent === 'PAUSED');
    check(await page.locator('#lyricOrTitleText').textContent() === 'Your own quiet message.', 'Paused playback displays the chosen custom idle message');
    await page.evaluate(() => window.dispatchIpc('spotify-tick', { connected: false, state: 'offline' }));
    check(await page.locator('#islandTailLabel').textContent() === 'JARVIS' && await page.locator('#islandTailTitle').textContent() === 'Standby', 'No track displays the real assistant state');
    await page.evaluate(() => window.dispatchIpc('ui-settings-update', { islandRightContent: 'off', islandStableWidth: false }));
    await page.waitForFunction(() => !document.querySelector('#islandShell').classList.contains('has-tail'));
    check(await page.locator('#islandTail').isHidden(), 'The right-side readout can be turned off');
    await page.evaluate(() => window.dispatchIpc('ui-settings-update', { emptySongFill: 'none' }));
    check(await page.locator('#lyricOrTitleText').textContent() === '', 'Minimal idle mode shows no message');
    await page.evaluate(() => window.dispatchIpc('ui-settings-update', { emptySongFill: 'agenda' }));
    await page.waitForFunction(() => document.querySelector('#lyricOrTitleText').textContent === 'No pending reminders.');
    check(true, 'The reminder filler uses the preview reminder response');
    check(errors.length === 0, `Compact content has no renderer errors: ${errors.join('; ')}`);
  } finally { await context.close(); }

  const narrow = await browser.newContext({ viewport: { width: 360, height: 640 }, deviceScaleFactor: 2 });
  const p = await narrow.newPage();
  try {
    await p.goto(base + '/', { waitUntil: 'domcontentloaded' });
    await p.waitForSelector('#avatarLive svg[data-avatar-base]');
    await p.evaluate(() => {
      const dispatch = window.dispatchIpc;
      // Keep the preview's unrelated Sunflower heartbeat from replacing the
      // synthetic long lyric while the HUD's own playback timer runs.
      window.dispatchIpc = (channel, payload) => {
        if (channel === 'spotify-tick' && payload && payload.source === 'preview-mock') return;
        dispatch(channel, payload);
      };
      window.dispatchIpc('spotify-tick', {
        connected: true, active: true, playing: true, title: 'Long Song', artist: 'Artist',
        position: 0, duration: 120, lyrics: [{ t: 0, text: 'A very long line that should remain visible and scroll smoothly across the narrow island' }],
        current_lyric: 'A very long line that should remain visible and scroll smoothly across the narrow island', updatedAtMs: Date.now()
      });
    });
    await p.waitForFunction(() => document.querySelector('#lyricOrTitle').classList.contains('marquee'));
    const before = await p.evaluate(() => {
      const line = document.querySelector('#lyricOrTitle');
      return { text: line.textContent, distance: parseFloat(line.style.getPropertyValue('--marquee-distance')),
        width: line.getBoundingClientRect().width, tailHidden: getComputedStyle(document.querySelector('#islandTail')).display === 'none' };
    });
    check(before.text.startsWith('♪ A very long') && before.distance > 0 && before.width > 0 && before.tailHidden,
      `Narrow lyric starts visible, gets a real scrolling distance and hides the secondary readout: ${JSON.stringify(before)}`);
    const node = p.locator('#lyricOrTitleText');
    await node.evaluate(el => { window.__lyricTextNode = el.firstChild; });
    await p.waitForTimeout(300);
    check(await node.evaluate(el => el.firstChild === window.__lyricTextNode), 'Playback ticks leave unchanged lyrics and their animation intact');
    await p.evaluate(() => window.dispatchIpc('spotify-tick', { connected: true, active: true, playing: true,
      title: 'Narrow Track', artist: 'Artist', position: 0, duration: 90, lyrics: [], updatedAtMs: Date.now() }));
    check(await p.locator('#islandTrackName').isVisible() && await p.locator('#islandTrackName').textContent() === 'Narrow Track' && await p.locator('#lyricOrTitleText').textContent() === 'No synced lyrics available',
      'Narrow islands retain one song title even when the side context is hidden');
    await p.evaluate(() => window.dispatchIpc('ui-settings-update', { islandHeaderContent: 'clock', islandRightContent: 'off' }));
    check(await p.locator('#islandTrackName').isHidden() && (await p.locator('#lyricOrTitleText').textContent()).includes('Narrow Track'),
      'A narrow clock-only island still shows the song when the right readout is off');
  } finally { await narrow.close(); }
}

async function testLayouts(browser, base) {
  const sizes = [
    [1440, 620, 1], [1280, 720, 1.5], [1024, 600, 2],
    [800, 480, 1.25], [480, 480, 1], [360, 640, 2]
  ];
  for (const [width, height, scale] of sizes) {
    const { context, page, errors } = await openHud(browser, base, { width, height }, scale);
    try {
      await page.waitForFunction(() => document.querySelector('#islandShell').dataset.fitDebug);
      const compact = await page.evaluate(() => {
        const shell = document.querySelector('#islandShell').getBoundingClientRect();
        const ids = ['avatarOrbBtn', 'miniVinyl', 'islandFlows', 'islandTrackName', 'lyricOrTitle', 'islandExtra', 'islandTail'];
        const boxes = ids.map(id => ({ id, element: document.getElementById(id) })).filter(({ element }) => {
          const r = element.getBoundingClientRect(); return getComputedStyle(element).display !== 'none' && r.width > 0 && r.height > 0;
        }).map(({ id, element }) => ({ id, rect: element.getBoundingClientRect().toJSON() }));
        const overlap = (a, b) => a.left < b.right - 1 && a.right > b.left + 1 && a.top < b.bottom - 1 && a.bottom > b.top + 1;
        const conflicts = [];
        for (let i = 0; i < boxes.length; i++) for (let j = i + 1; j < boxes.length; j++) if (overlap(boxes[i].rect, boxes[j].rect)) conflicts.push(boxes[i].id + '/' + boxes[j].id);
        return { shell: shell.toJSON(), boxes, conflicts };
      });
      check(compact.shell.left >= 0 && compact.shell.right <= width && compact.conflicts.length === 0 && compact.boxes.every(({ rect }) => rect.left >= compact.shell.left - 1 && rect.right <= compact.shell.right + 1),
        `${width}×${height}: compact content fits without overlaps: ${JSON.stringify(compact)}`);
      await page.locator('#islandBar').click({ position: { x: width > 600 ? 400 : 200, y: 5 } });
      await page.waitForSelector('#islandShell.expanded');
      await page.waitForFunction(() => {
        const shell = document.querySelector('#islandShell');
        const target = Math.min(parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--expanded-w')) || 1080, innerWidth - 32);
        const button = document.querySelector('#avatarOrbBtn').getBoundingClientRect();
        const rail = document.querySelector('#deckAvatarPanel').getBoundingClientRect();
        return Math.abs(shell.getBoundingClientRect().width - target) < 2 && button.left >= rail.left - 2 && button.right <= rail.right + 2 && getComputedStyle(document.querySelector('#avatarLive .robot-torso')).opacity === '1';
      });
      const geometry = await page.evaluate(() => {
        const shell = document.querySelector('#islandShell').getBoundingClientRect();
        const button = document.querySelector('#avatarOrbBtn').getBoundingClientRect();
        const rail = document.querySelector('#deckAvatarPanel').getBoundingClientRect();
        const overlap = (a, b) => a.left < b.right - 1 && a.right > b.left + 1 && a.top < b.bottom - 1 && a.bottom > b.top + 1;
        const tabs = [...document.querySelectorAll('.deck-tab')].map(e => e.getBoundingClientRect());
        const actions = [...document.querySelectorAll('.deck-window-actions button')].map(e => e.getBoundingClientRect());
        return { shell: { left: shell.left, right: shell.right, top: shell.top, bottom: shell.bottom },
          avatarInRail: button.left >= rail.left - 2 && button.right <= rail.right + 2,
          tabOverlap: tabs.some(tab => actions.some(action => overlap(tab, action))),
          body: getComputedStyle(document.querySelector('#avatarLive .robot-torso')).opacity };
      });
      check(geometry.shell.left >= 0 && geometry.shell.right <= width && geometry.shell.top >= 0 && geometry.shell.bottom <= height,
        `${width}×${height}@${scale}: expanded shell fits viewport: ${JSON.stringify(geometry)}`);
      check(geometry.avatarInRail && geometry.body === '1', `${width}×${height}: full avatar stays in its rail: ${JSON.stringify(geometry)}`);
      check(!geometry.tabOverlap, `${width}×${height}: tabs and window actions do not overlap`);
      for (const [pane, targets] of [
        ['comms', ['#hudChatInput', '#hudSendBtn']],
        ['music', ['#deckPlayBtn', '#relinkSpBtn', '#deckSeekSlider', '#deckVolSlider']],
        ['telegram', ['#hudTgInput', '#hudTgSendBtn']],
        ['focus', ['#deckFocusGoal', '#focusPauseBtn']]
      ]) {
        await page.locator(`.deck-tab[data-pane="${pane}"]`).click();
        for (const target of targets) await assertReachable(page, target, `${width}×${height} ${pane} ${target}`);
      }
      check(errors.length === 0, `${width}×${height}: no renderer errors: ${errors.join('; ')}`);
    } finally { await context.close(); }
  }
  console.log('Responsive layouts:', sizes.map(([w, h, s]) => `${w}×${h}@${s}x`).join(', '));
}

async function testControlNavigation(browser, base) {
  const context = await browser.newContext({ viewport: { width: 1040, height: 720 }, reducedMotion: 'reduce' });
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  try {
    await page.goto(base + '/control.html', { waitUntil: 'domcontentloaded' });
    const tabs = ['dash', 'voice', 'bots', 'workflow', 'apps', 'notify', 'notes', 'focus', 'memory', 'image', 'expr', 'ui', 'options', 'vault'];
    for (const tab of tabs) {
      await page.locator('#nav_' + tab).click();
      check(await page.locator('#view_' + tab).isVisible() && await page.locator('#nav_' + tab).getAttribute('aria-current') === 'page',
        `Control Center ${tab} workspace opens from its actual sidebar button`);
    }
    await page.locator('#nav_bots').click();
    await page.evaluate(() => {
      botHistories[activeBotId] = [{ role: 'assistant', content: '<img src=x onerror=alert(1)>' }];
      renderBotChatHistory();
    });
    check(await page.locator('#botChatFeed img').count() === 0 && (await page.locator('#botChatFeed').textContent()).includes('<img src=x'),
      'Specialist output renders untrusted markup as text');
    check(await page.locator('#botLiveIframe').getAttribute('sandbox') === 'allow-scripts',
      'Generated specialist preview runs in an isolated sandbox');

    await page.locator('#nav_image').click();
    await page.evaluate(() => {
      const realFetch = window.fetch;
      window.fetch = (url, ...args) => String(url).includes('/api/team_dispatch')
        ? Promise.resolve(new Response(JSON.stringify({ok: true, reply: 'Request prepared', imageUrl: 'https://image.pollinations.ai/test'}), {status: 200, headers: {'Content-Type': 'application/json'}}))
        : realFetch(url, ...args);
      document.querySelector('#imgPromptInp').value = 'test image';
    });
    await page.locator('#btnGenImg').click();
    await page.waitForFunction(() => document.querySelector('#generatedImgView').getAttribute('src') === 'https://image.pollinations.ai/test');
    await page.evaluate(() => document.querySelector('#generatedImgView').dispatchEvent(new Event('error')));
    check((await page.locator('#imgPromptLog').textContent()).includes('failed to load') && await page.locator('#generatedImgView').isHidden(),
      'Image load failure is visible instead of reporting success');
    await page.locator('#nav_apps').click();
    const draftResult = await page.evaluate(async () => {
      appSelectedThreadId = 'security-test';
      const inp = document.querySelector('#tgMsgInp'); inp.value = '';
      const previousFetch = window.fetch;
      let sent = false;
      window.fetch = (url, ...args) => {
        if (String(url).endsWith('/api/telegram_ai_reply'))
          return Promise.resolve(new Response(JSON.stringify({ ok: true, draft: 'Please review me', sent: false }), { status: 200, headers: { 'Content-Type': 'application/json' } }));
        if (String(url).endsWith('/api/telegram')) sent = true;
        return previousFetch(url, ...args);
      };
      await jarvisAutoReplyApp();
      window.fetch = previousFetch;
      return { text: inp.value, sent, label: document.querySelector('#tgAuthStatusLbl').textContent };
    });
    check(draftResult.text === 'Please review me' && !draftResult.sent && draftResult.label.includes('Review'),
      'Telegram AI reply fills a draft without sending it');
    const outboundCredentials = [];
    page.on('request', request => { if (/fake-preview-qr-token/.test(request.url())) outboundCredentials.push(request.url()); });
    await page.evaluate(() => {
      const realFetch = window.fetch;
      window.fetch = (url, ...args) => String(url).includes('/api/telegram_qr_login')
        ? Promise.resolve(new Response(JSON.stringify({ ok: true, qr_url: 'tg://login?token=fake-preview-qr-token', auth: { connected: true, authorized: false } }), { headers: { 'Content-Type': 'application/json' } }))
        : realFetch(url, ...args);
    });
    await page.locator('button[onclick="tgQrLogin()"]').click();
    await page.waitForFunction(() => document.querySelector('#appTgQrImg').naturalWidth > 0);
    check((await page.locator('#appTgQrImg').getAttribute('src')).startsWith('data:image/') && outboundCredentials.length === 0,
      'Telegram QR renders locally in a browser without sending the login URL to an image service');
    await page.evaluate(() => setTgAuthUI({ authorized: true }));
    check(await page.locator('#appTgQrImg').isHidden() && await page.locator('#appTgQrImg').getAttribute('src') === null,
      'Completing Telegram authorization clears the transient QR');

    await page.locator('#nav_memory').click();
    await page.waitForFunction(() => document.querySelector('#threeMemoryStage canvas, #threeMemoryStage .memory-fallback-node'));
    check(await page.evaluate(() => typeof window.THREE === 'object'), 'The 3D library loads locally without a CDN');
    check(await page.locator('#threeMemoryStage canvas, #threeMemoryStage .memory-fallback-node').count() > 0, 'Memory graph renders or offers its accessible fallback');
    if (await page.locator('#threeMemoryStage canvas').count()) {
      await page.waitForFunction(() => nodeMeshes3D.length > 0 && document.querySelectorAll('#threeMemoryLabels .holo-label-3d').length > 0);
      const target = await page.evaluate(() => {
        const mesh = nodeMeshes3D.find(n => n.userData.id === 'example');
        const v = new THREE.Vector3(); mesh.getWorldPosition(v); v.project(camera3D);
        const rect = renderer3D.domElement.getBoundingClientRect();
        return { x: rect.left + (v.x * .5 + .5) * rect.width, y: rect.top + (-v.y * .5 + .5) * rect.height };
      });
      await page.mouse.click(target.x, target.y);
      await page.waitForFunction(() => document.querySelector('#memInspector').textContent.includes('Example project'));
      check((await page.locator('#memInspector').textContent()).includes('Mock data for the preview'), 'A real WebGL sphere selects and inspects the correct memory');
      await page.locator('button[onclick="reset3DGraphPositions()"]').click();
      await page.locator('button[onclick="reset3DGraphCamera()"]').click();
      check((await page.locator('#memInspector').textContent()).includes('Layout reset'), 'WebGL memory reset and recenter controls are reachable');
    }

    await page.locator('button[title="Diagnostics, logs, audit, backups, daemons"]').click();
    await page.waitForTimeout(2400);
    check(await page.locator('#doctorPanel').isVisible(), 'The startup doctor cannot close the Operations panel while the user is using it');
    const ops = ['Doctor', 'AI', 'Logs', 'Audit', 'Backups', 'Schedule', 'Agent', 'Daemons', 'Policy', 'Browser', 'Metrics', 'Persons', 'Custom'];
    for (const name of ops) {
      const selector = '#opsTab' + name;
      await assertReachable(page, selector, `Operations ${name} tab`);
      await page.locator(selector).click();
      check(await page.locator(selector).getAttribute('aria-pressed') === 'true', `Operations ${name} tab is selectable and identified as active`);
    }
    await assertReachable(page, '#doctorPanel .ops-heading button', 'Operations Close');
    await page.keyboard.press('Escape');
    check(await page.locator('#doctorPanel').isHidden(), 'Escape closes the Operations panel');
    check(errors.length === 0, `Control Center navigation has no renderer errors: ${errors.join('; ')}`);
  } finally { await context.close(); }

  // Explicitly disable WebGL to exercise the accessible list fallback and
  // ensure user-supplied memory labels/details are never interpreted as HTML.
  const fallbackContext = await browser.newContext({ viewport: { width: 1200, height: 800 } });
  const fallback = await fallbackContext.newPage();
  try {
    await fallback.addInitScript(() => {
      const original = HTMLCanvasElement.prototype.getContext;
      HTMLCanvasElement.prototype.getContext = function(kind, ...args) {
        return String(kind).includes('webgl') ? null : original.call(this, kind, ...args);
      };
    });
    await fallback.goto(base + '/control.html', { waitUntil: 'domcontentloaded' });
    await fallback.locator('#nav_memory').click();
    await fallback.waitForSelector('#threeMemoryStage .memory-fallback-node');
    check(await fallback.locator('#threeMemoryStage').textContent().then(text => text.includes('accessible memory list')), 'Missing WebGL falls back to an accessible list');
    await fallback.locator('#memLabelInp').fill('<img src=x onerror=alert(1)>');
    await fallback.locator('#memDetailInp').fill('<script>unsafe detail</script>');
    await fallback.locator('button[onclick="addMemoryNodeUI()"]').click();
    await fallback.waitForFunction(() => [...document.querySelectorAll('.memory-fallback-node')].some(b => b.textContent.includes('<img')));
    const untrusted = fallback.locator('.memory-fallback-node').filter({ hasText: '<img' });
    await untrusted.click();
    check(await fallback.locator('#memInspector').locator('img, script').count() === 0 && (await fallback.locator('#memInspector').textContent()).includes('<script>unsafe detail</script>'),
      'Untrusted memory text is displayed as text, not executed as markup');
    await fallback.locator('#memInspector button').click();
    await fallback.waitForFunction(() => ![...document.querySelectorAll('.memory-fallback-node')].some(b => b.textContent.includes('<img')));
    check((await fallback.locator('#memInspector').textContent()).includes('Memory deleted'), 'Deleting a selected node refreshes the graph and inspector');
    await fallback.evaluate(() => {
      const realFetch = window.fetch;
      window.fetch = (url, ...args) => String(url).includes('/api/memory_add') ? Promise.reject(new Error('simulated offline')) : realFetch(url, ...args);
    });
    await fallback.locator('#memLabelInp').fill('Unsaved memory');
    await fallback.locator('#memDetailInp').fill('Keep my text');
    await fallback.locator('button[onclick="addMemoryNodeUI()"]').click();
    await fallback.waitForFunction(() => document.querySelector('#memInspector').textContent.includes('not saved'));
    check(await fallback.locator('#memLabelInp').inputValue() === 'Unsaved memory' && await fallback.locator('#memDetailInp').inputValue() === 'Keep my text',
      'A failed memory save preserves the draft and reports the failure');
  } finally { await fallbackContext.close(); }
}

(async () => {
  let preview, browser;
  try {
    const port = await unusedPort();
    preview = await startPreview(port);
    browser = await chromium.launch({ executablePath: chromePath(), headless: true,
      args: ['--no-sandbox', '--disable-dev-shm-usage', '--disable-gpu'] });
    const base = `http://127.0.0.1:${port}`;
    console.log(`Browser: ${browser.version()} (mocked preview; no real microphone or Spotify)`);
    await testThemesAndActivity(browser, base);
    await testLayouts(browser, base);
    await testCompactContent(browser, base);
    await testControlNavigation(browser, base);
    console.log(`browser smoke: ${checks} checks passed`);
  } catch (err) {
    console.error('browser smoke FAILED:', err && (err.stack || err.message || err));
    process.exitCode = 1;
  } finally {
    if (browser) await browser.close();
    if (preview) preview.kill();
  }
})();
