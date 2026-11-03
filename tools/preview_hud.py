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
  `;
  (document.head || document.documentElement).appendChild(previewStyle);

  const STORAGE_KEY = 'jarvis-preview-settings';
  const defaultSettings = {
    avatarSkin: 'classic', skinSchemaVersion: 2, emptySongFill: 'status',
    reducedMotion: false, hudPosition: 'top-center', hudOpacity: 0.95,
    glowIntensity: 0.38, pillHeight: 54, lyricFontSize: 13.5,
    borderWidth: 1.5, vinylSpeed: 6.5, floatingNotes: true,
    chameleonSync: true, customAccentHex: '#00F0FF', fontScale: 1,
    themePreset: 'stark_cyan', eyeTracking: true
  };
  let settings = { ...defaultSettings };
  try {
    settings = { ...settings, ...JSON.parse(localStorage.getItem(STORAGE_KEY) || '{}') };
  } catch (_) {}
  const lyrics = [
    { t: 0,  text: 'Needless to say, I keep her in check' },
    { t: 8,  text: 'She was all bad news to me' },
    { t: 16, text: 'But I was straight lanin’, yeah' },
    { t: 24, text: 'And she was all in my head' },
    { t: 32, text: 'Sunflower, just you and me' },
    { t: 40, text: 'We’re made for each other, apparently' }
  ];
  const startedAt = Date.now();
  function spotify() {
    const position = ((Date.now() - startedAt) / 1000) % 158;
    let idx = 0;
    for (let i = 0; i < lyrics.length; i++) if (position + 0.15 >= lyrics[i].t) idx = i;
    return {
      connected: true, state: 'playing', active: true, playing: true, is_playing: true,
      title: 'Sunflower', track: 'Sunflower', artist: 'Post Malone',
      cover_url: '__COVER__', position: position, position_sec: position,
      duration: 158, duration_sec: 158, lyrics: lyrics,
      current_lyric: lyrics[idx].text, currentLyric: lyrics[idx].text,
      currentLyricIndex: idx, hasLyrics: true,
      updatedAtMs: Date.now(), source: 'preview-mock', reason: ''
    };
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
    if (ev.key !== STORAGE_KEY || !ev.newValue) return;
    try {
      settings = { ...defaultSettings, ...JSON.parse(ev.newValue) };
      publishSettings();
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
    send: () => {},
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
    if (u.includes('/api/status')) return jsonResponse({ ok: true, state: { mode: 'idle', wakeEnabled: true, conversationMode: false }, spotify: spotify(), focus: {}, telegramAuth: false, progress: {} });
    if (u.includes('/api/expressions')) return jsonResponse({ ok: true, expressions: [{ id: 'neutral', label: 'Calm Standby', icon: '◉', color: '#00F0FF', description: 'Attentive visor.' }] });
    if (u.includes('/api/lyrics')) return jsonResponse({ ok: true, lyrics: [] });
    if (u.includes('/api/audio_phrase')) return jsonResponse({ ok: true, text: '', reply: '', heard: false });
    if (u.includes('/api/voice/transcribe_text')) return jsonResponse({ ok: true, reply: 'At your service, sir. (preview mode)' });
    if (u.includes('/api/voice/listen_once')) return jsonResponse({ ok: true, text: '', reply: '' });
    return jsonResponse({ ok: true });
  };
  window.WebSocket = class {
    constructor(url) { this.url = String(url); this.readyState = 1; this.OPEN = 1; this.onopen = null; this.onmessage = null; this.onclose = null; this.onerror = null; setTimeout(() => { if (this.onopen) this.onopen({}); }, 0); }
    addEventListener() {} removeEventListener() {} send() {} close() {}
  };
  window.WebSocket.OPEN = 1;
  Object.defineProperty(navigator, 'mediaDevices', {
    configurable: true,
    value: { getUserMedia: async () => { throw new Error('Preview mode: no microphone'); }, enumerateDevices: async () => [] }
  });
  window.SpeechRecognition = undefined;
  window.webkitSpeechRecognition = undefined;

  window.addEventListener('load', () => {
    setTimeout(() => window.dispatchIpc('ui-settings-update', settings), 120);
    setTimeout(() => window.dispatchIpc('spotify-tick', spotify()), 320);
    setInterval(() => window.dispatchIpc('spotify-tick', spotify()), 1000);
  });
})();
</script>
""".replace("__COVER__", COVER_URI)


class PreviewHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(HUD), **kwargs)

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
