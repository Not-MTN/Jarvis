"""Browser preview for the Electron HUD without Windows/Electron/core.

Serves the real ``hud_app/index.html`` and ``hud_app/control.html`` with a tiny
in-page mock of the preload bridge and core API. This is for visual review of
the Dynamic Island, avatar, Spotify/lyrics and voice diagnostics; it is not a
replacement for the real app and never touches a microphone or the network.

Run: python tools/preview_hud.py   (binds 0.0.0.0:8080 by default)
"""

import base64
import os
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HUD = ROOT / "hud_app"
PORT = int(os.environ.get("PORT", "8080"))

COVER_SVG = """<svg xmlns="http://www.w3.org/2000/svg" width="512" height="512" viewBox="0 0 512 512">
<defs><radialGradient id="g" cx="35%" cy="30%"><stop offset="0" stop-color="#FFD166"/><stop offset="0.55" stop-color="#EF476F"/><stop offset="1" stop-color="#073B4C"/></radialGradient></defs>
<rect width="512" height="512" fill="url(#g)"/><circle cx="256" cy="256" r="150" fill="none" stroke="#FFFFFF" stroke-opacity="0.35" stroke-width="16"/><circle cx="256" cy="256" r="42" fill="#02050E"/><circle cx="256" cy="256" r="12" fill="#FFD166"/><text x="256" y="470" text-anchor="middle" font-family="Arial" font-size="34" fill="#FFFFFF">SUNFLOWER</text></svg>"""
COVER_URI = "data:image/svg+xml;base64," + base64.b64encode(COVER_SVG.encode("utf-8")).decode("ascii")

MOCK_SCRIPT = r"""
<script>
/* Offline preview bridge. In the real app this is provided by preload.js. */
(function () {
  // Give the browser preview a dark desktop backdrop. The Electron HUD itself
  // stays transparent; this style exists only so the preview is visually readable.
  const previewStyle = document.createElement('style');
  previewStyle.textContent = `
    html, body {
      background:
        radial-gradient(circle at 50% 0%, rgba(0, 240, 255, 0.10), transparent 38%),
        linear-gradient(rgba(0, 240, 255, 0.025) 1px, transparent 1px),
        linear-gradient(90deg, rgba(0, 240, 255, 0.025) 1px, transparent 1px),
        #020617 !important;
      background-size: auto, 44px 44px, 44px 44px, auto !important;
    }
    #hudRoot { min-height: 100vh; padding: 24px 16px 16px !important; }
    @media (max-height: 520px) { #hudRoot { padding-top: 8px !important; padding-bottom: 8px !important; } }
  `;
  (document.head || document.documentElement).appendChild(previewStyle);

  const STORAGE_KEY = 'jarvis-preview-settings';
  const EXPRESSION_KEY = 'jarvis-preview-expression';
  const previewSockets = new Set();
  let previewExpression = { expression: 'neutral', expressionUntil: 0 };
  let expressionExpiryTimer = 0;
  try {
    const saved = JSON.parse(localStorage.getItem(EXPRESSION_KEY) || 'null');
    if (saved && Number(saved.expressionUntil) > Date.now()) previewExpression = saved;
  } catch (_) {}
  function publishExpression(next) {
    if (!next || typeof next !== 'object') return;
    previewExpression = next;
    clearTimeout(expressionExpiryTimer);
    const deadline = Number(next.expressionUntil) || 0;
    if (deadline) {
      expressionExpiryTimer = setTimeout(() => {
        if (Number(previewExpression.expressionUntil) !== deadline) return;
        // Another preview tab may have selected a newer expression before its
        // storage event reached this one. Never overwrite that newer choice.
        try {
          const latest = JSON.parse(localStorage.getItem(EXPRESSION_KEY) || 'null');
          if (latest && Number(latest.expressionUntil) !== deadline) return;
        } catch (_) {}
        const fallback = { expression: settings.defaultExpression || 'neutral', expressionUntil: 0 };
        try { localStorage.setItem(EXPRESSION_KEY, JSON.stringify(fallback)); } catch (_) {}
        publishExpression(fallback);
      }, Math.max(0, deadline - Date.now()));
    }
    const event = { data: JSON.stringify(next) };
    previewSockets.forEach(socket => { if (socket.onmessage) socket.onmessage(event); });
  }
  const defaultSettings = {
    avatarSkin: 'classic', skinSchemaVersion: 2, emptySongFill: 'status', defaultExpression: 'neutral',
    emptySongText: 'At your service.', islandHeaderContent: 'track', islandCenterContent: 'smart', islandRightContent: 'smart', islandShowProgress: true, marqueeSpeed: 13,
    reducedMotion: false, hudPosition: 'top-center', hudOpacity: 0.95,
    glowIntensity: 0.38, pillHeight: 76, lyricFontSize: 15,
    borderWidth: 1.5, vinylSpeed: 6.5, customAccentHex: '#00F0FF', fontScale: 1,
    themePreset: 'stark_cyan', eyeTracking: true,
    islandLyricsEnabled: true, islandStableWidth: true, islandMaxWidth: 1190, islandMinWidth: 520,
    expandedWidth: 1080, avatarSize: 60, deckAvatarSize: 210, coverSize: 44,
    flowHeight: 34, flowCount: 7, showIslandAvatar: true, showIslandCover: true,
    showIslandFlows: true, showIslandClock: true, showIslandDate: true,
    showDeckAvatar: true, islandBlur: 24, islandGap: 10, islandPadding: 10,
    lyricAlign: 'left', clock24Hour: false, dateFormat: 'short',
    rhythmSync: true, rhythmBpm: 0, flowSensitivity: 1, dizzyPokes: 5
  };
  let settings = { ...defaultSettings };
  try {
    settings = { ...settings, ...JSON.parse(localStorage.getItem(STORAGE_KEY) || '{}') };
  } catch (_) {}
  if (!previewExpression.expressionUntil) previewExpression.expression = settings.defaultExpression || 'neutral';
  const lyrics = [
    { t: 0,  text: 'Needless to say, I keep her in check' },
    { t: 8,  text: 'She was all bad news to me' },
    { t: 16, text: 'But I was straight lanin’, yeah' },
    { t: 24, text: 'And she was all in my head' },
    { t: 32, text: 'Sunflower, just you and me' },
    { t: 40, text: 'We’re made for each other, apparently' }
  ];
  const playback = {
    playing: true, position: 0, startedAt: Date.now(), volume: 75,
    shuffle: false, repeat: 'off', liked: false, bpm: 118
  };
  const previewMemory = {
    nodes: [{ id: 'jarvis', label: 'JARVIS', group: 'core', detail: 'Preview memory node' },
            { id: 'example', label: 'Example project', group: 'project', detail: 'Mock data for the preview' }],
    links: [{ source: 'jarvis', target: 'example' }]
  };
  const TRACK_DURATION = 158;
  function playbackPosition() {
    if (!playback.playing) return playback.position;
    return (playback.position + (Date.now() - playback.startedAt) / 1000) % TRACK_DURATION;
  }
  function commitPlaybackPosition(seconds) {
    playback.position = Math.max(0, Math.min(TRACK_DURATION, Number(seconds) || 0));
    playback.startedAt = Date.now();
  }
  function spotify() {
    const position = playbackPosition();
    let idx = 0;
    for (let i = 0; i < lyrics.length; i++) if (position + 0.15 >= lyrics[i].t) idx = i;
    return {
      connected: true, state: playback.playing ? 'playing' : 'paused',
      active: true, playing: playback.playing, is_playing: playback.playing,
      title: 'Sunflower', track: 'Sunflower', artist: 'Post Malone',
      cover_url: '__COVER__', position: position, position_sec: position,
      duration: TRACK_DURATION, duration_sec: TRACK_DURATION,
      volume: playback.volume, shuffle: playback.shuffle, repeat: playback.repeat,
      liked: playback.liked, bpm: playback.bpm,
      lyrics: lyrics, current_lyric: lyrics[idx].text, currentLyric: lyrics[idx].text,
      currentLyricIndex: idx, hasLyrics: true,
      updatedAtMs: Date.now(), source: 'preview-mock', reason: ''
    };
  }
  function publishSpotify() {
    window.dispatchIpc('spotify-tick', spotify());
  }
  const listeners = {};
  function publishSettings() {
    (listeners['ui-settings-update'] || []).forEach(cb => cb({ sender: {} }, { ...settings }));
  }
  function applySettingsPatch(patch) {
    settings = { ...settings, ...(patch || {}) };
    try { localStorage.setItem(STORAGE_KEY, JSON.stringify(settings)); } catch (_) {}
    publishSettings();
    return { ...settings };
  }
  window.addEventListener('storage', (ev) => {
    if (!ev.newValue) return;
    try {
      if (ev.key === STORAGE_KEY) {
        settings = { ...defaultSettings, ...JSON.parse(ev.newValue) };
        publishSettings();
      } else if (ev.key === EXPRESSION_KEY) {
        publishExpression(JSON.parse(ev.newValue));
      }
    } catch (_) {}
  });
  window.jarvisIpc = {
    invoke: async (channel, payload) => {
      if (channel === 'get-ui-settings') return { ...settings };
      if (channel === 'get-spotify-status') return spotify();
      if (channel === 'save-ui-settings') return applySettingsPatch(payload);
      if (channel === 'relink-spotify') return { ok: true, message: 'Preview: Spotify link refreshed.', spotify: spotify() };
      if (channel === 'jarvis-chat') return { ok: true, reply: 'At your service, sir. (preview mode)' };
      return null;
    },
    send: (channel, payload) => {
      // In preview mode there is no Electron window manager. Navigate within
      // the same preview origin instead of silently ignoring the HUD buttons.
      if (channel === 'open-control-app') {
        if (typeof payload === 'string' && payload) {
          try { localStorage.setItem('jarvis-cc-tab', payload); } catch (_) {}
        }
        window.location.assign('/control.html');
        return;
      }
      if (channel === 'control-window-act' && payload === 'close') {
        window.location.assign('/');
        return;
      }
      if (channel !== 'media-control') return;
      const a = payload && payload.action;
      if (a === 'toggle' || a === 'play' || a === 'pause') {
        commitPlaybackPosition(playbackPosition());
        playback.playing = a === 'play' ? true : a === 'pause' ? false : !playback.playing;
      } else if (a === 'volume') {
        playback.volume = Math.max(0, Math.min(100, Number(payload.value) || 0));
      } else if (a === 'seek') {
        commitPlaybackPosition(payload.position ?? payload.value ?? 0);
      } else if (a === 'shuffle') {
        playback.shuffle = typeof payload.value === 'boolean' ? payload.value : !playback.shuffle;
      } else if (a === 'repeat') {
        const modes = ['off', 'context', 'track'];
        playback.repeat = modes.includes(payload.value)
          ? payload.value
          : modes[(modes.indexOf(playback.repeat) + 1) % modes.length];
      } else if (a === 'like') {
        playback.liked = typeof payload.value === 'boolean' ? payload.value : !playback.liked;
      } else if (a === 'next' || a === 'prev') {
        commitPlaybackPosition(0);
      }
      publishSpotify();
    },
    on: (channel, cb) => { (listeners[channel] = listeners[channel] || []).push(cb); },
    once: (channel, cb) => { (listeners[channel] = listeners[channel] || []).push(cb); },
    removeListener: () => {}
  };
  window.dispatchIpc = (channel, payload) => (listeners[channel] || []).forEach(cb => cb({ sender: {} }, payload));

  const jsonResponse = (data) => ({
    ok: true, status: 200,
    headers: { get: () => 'application/json' },
    json: async () => data,
    text: async () => JSON.stringify(data)
  });
  window.fetch = async (url, opts) => {
    const u = String(url);
    let body = {};
    try { body = opts && opts.body ? JSON.parse(opts.body) : {}; } catch (_) {}
    if (u.includes('/api/wake')) return jsonResponse({ ok: true, enabled: true, wakeEnabled: true, canHear: false, dependenciesReady: false, sttReady: false });
    if (u.includes('/api/voice/diagnose')) return jsonResponse({ ok: false, sttReady: false, ttsReady: true, wakeEnabled: true, problems: ['Preview mode: no real speech-to-text engine'], fixes: ['Install faster-whisper or add a Groq/OpenAI key in the real app'], wake: { canHear: false }, micDevices: [] });
    if (u.includes('/api/voice/status')) return jsonResponse({ ok: true, wakeEnabled: true, wakePhrase: 'jarvis', conversationMode: false, sttEngines: [], ttsEngines: [], micDevices: [], voices: [] });
    if (u.includes('/api/conversation_mode')) return jsonResponse({ ok: true, conversationMode: Boolean(body.enable) });
    if (u.includes('/api/options')) return jsonResponse({ ok: true, options: { ...body, persona_address: 'sir' } });
    if (u.includes('/api/status')) return jsonResponse({ ok: true, state: { mode: 'idle', wakeEnabled: true, conversationMode: false, ...previewExpression }, spotify: spotify(), focus: {}, telegramAuth: false, progress: {} });
    if (u.includes('/api/expressions')) return jsonResponse({ ok: true, current: previewExpression.expression, expressions: [{ id: 'neutral', label: 'Calm Standby', icon: '◉', color: '#00F0FF', description: 'Attentive visor.' }] });
    if (u.includes('/api/expression')) {
      const requested = String(body.expression || body.id || 'neutral').replace(/[^a-zA-Z0-9_-]/g, '');
      const expression = window.JarvisShared && window.JarvisShared.EXPRESSIONS.some(e => e.id === requested) ? requested : 'neutral';
      const duration = Math.max(1, Math.min(3600, Number(body.durationSec) || 25));
      const next = { expression, expressionUntil: Date.now() + duration * 1000 };
      try { localStorage.setItem(EXPRESSION_KEY, JSON.stringify(next)); } catch (_) {}
      publishExpression(next);
      return jsonResponse({ ok: true, ...next });
    }
    if (u.includes('/api/lyrics')) return jsonResponse({ ok: true, lyrics: [] });
    if (u.includes('/api/memory_add')) {
      const id = 'preview_' + Date.now();
      previewMemory.nodes.push({ id, label: String(body.label || 'Fact'), detail: String(body.detail || ''), group: String(body.group || 'fact') });
      return jsonResponse({ ok: true, memory: previewMemory });
    }
    if (u.includes('/api/memory_delete')) {
      previewMemory.nodes = previewMemory.nodes.filter(n => n.id !== body.id);
      previewMemory.links = previewMemory.links.filter(l => l.source !== body.id && l.target !== body.id);
      return jsonResponse({ ok: true, memory: previewMemory });
    }
    if (u.includes('/api/memory')) return jsonResponse({ ok: true, memory: previewMemory });
    if (u.includes('/api/reminders')) return jsonResponse({ ok: true, reminders: [] });
    if (u.includes('/api/audio_phrase')) return jsonResponse({ ok: true, text: '', reply: '', heard: false });
    if (u.includes('/api/voice/transcribe_text')) return jsonResponse({ ok: true, reply: 'At your service, sir. (preview mode)' });
    if (u.includes('/api/voice/listen_once')) return jsonResponse({ ok: true, text: '', reply: '' });
    return jsonResponse({ ok: true });
  };
  window.WebSocket = class {
    constructor(url) {
      this.url = String(url); this.readyState = 1; this.OPEN = 1;
      this.onopen = null; this.onmessage = null; this.onclose = null; this.onerror = null;
      previewSockets.add(this);
      setTimeout(() => {
        if (this.onopen) this.onopen({});
        if (this.onmessage) this.onmessage({ data: JSON.stringify(previewExpression) });
      }, 0);
    }
    addEventListener() {} removeEventListener() {} send() {}
    close() { this.readyState = 3; previewSockets.delete(this); }
  };
  window.WebSocket.OPEN = 1;
  Object.defineProperty(navigator, 'mediaDevices', {
    configurable: true,
    value: { getUserMedia: async () => { throw new Error('Preview mode: no microphone'); }, enumerateDevices: async () => [] }
  });
  window.SpeechRecognition = undefined;
  window.webkitSpeechRecognition = undefined;

  window.addEventListener('load', () => {
    publishExpression(previewExpression);
    setTimeout(() => window.dispatchIpc('ui-settings-update', settings), 120);
    setTimeout(publishSpotify, 320);
    setInterval(publishSpotify, 1000);
  });
})();
</script>
""".replace("__COVER__", COVER_URI)


class PreviewHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(HUD), **kwargs)

    def handle(self):
        try:
            super().handle()
        except (BrokenPipeError, ConnectionResetError):
            # Browser navigation can close an in-flight preview asset request.
            pass

    def end_headers(self):
        # Static avatar/cache-busting assets should never be served stale in preview.
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_GET(self):
        clean = self.path.split("?", 1)[0]
        if clean in ("/", "/index.html", "/control.html"):
            name = "control.html" if clean == "/control.html" else "index.html"
            html = (HUD / name).read_text(encoding="utf-8")
            needle = '<script src="jarvis-shared.js"></script>'
            if needle not in html:
                self.send_error(500, "Shared script tag missing; cannot inject preview bridge")
                return
            html = html.replace(needle, MOCK_SCRIPT + "\n" + needle, 1)
            payload = html.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(payload)
            return
        super().do_GET()

    def log_message(self, fmt, *args):
        # Keep the process log focused on startup and errors.
        if " 404 " in (fmt % args) or " 500 " in (fmt % args):
            super().log_message(fmt, *args)


if __name__ == "__main__":
    server = ThreadingHTTPServer(("0.0.0.0", PORT), PreviewHandler)
    print(f"Jarvis HUD preview: http://0.0.0.0:{PORT}/  (control: /control.html)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
