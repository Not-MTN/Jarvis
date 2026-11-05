/* J.A.R.V.I.S. continuous voice engine.
 * Used by BOTH the Dynamic Island and the Control Center so Hands-Free and the
 * wake word actually open a microphone. A small localStorage lease prevents two
 * Electron windows from capturing and answering the same utterance twice.
 */
(function (root) {
  'use strict';

  const API = 'http://127.0.0.1:17780';
  const LEASE_KEY = 'jarvis_voice_lease_v2';
  const LEASE_TTL_MS = 4000;

  function clamp(v, lo, hi) { return Math.max(lo, Math.min(hi, v)); }
  function escapeRe(s) { return String(s || '').replace(/[.*+?^${}()|[\]\\]/g, '\\$&'); }

  function float32ToBase64(arr) {
    const bytes = new Uint8Array(arr.buffer, arr.byteOffset, arr.byteLength);
    let bin = '';
    for (let i = 0; i < bytes.length; i += 0x8000) {
      bin += String.fromCharCode.apply(null, bytes.subarray(i, Math.min(bytes.length, i + 0x8000)));
    }
    return root.btoa(bin);
  }

  function mergeFloat32(chunks) {
    let len = 0;
    for (const c of chunks) len += c.length;
    const out = new Float32Array(len);
    let at = 0;
    for (const c of chunks) { out.set(c, at); at += c.length; }
    return out;
  }

  function downsample(buf, rate) {
    if (Math.round(rate) === 16000) return new Float32Array(buf);
    const ratio = rate / 16000;
    const out = new Float32Array(Math.floor(buf.length / ratio));
    for (let i = 0; i < out.length; i++) {
      const s = Math.floor(i * ratio), e = Math.min(buf.length, Math.floor((i + 1) * ratio));
      let sum = 0;
      for (let j = s; j < e; j++) sum += buf[j];
      out[i] = sum / Math.max(1, e - s);
    }
    return out;
  }

  class Engine {
    constructor(opts) {
      this.opts = opts || {};
      this.ownerId = `jarvis-${Math.random().toString(36).slice(2)}-${Date.now()}`;
      this.mode = 'off';
      this.active = false;
      this.capturePath = 'off';
      this.captureConfirmed = false;
      this.sessionGeneration = 0;
      this.wakePhrase = 'jarvis';
      this.speechLanguage = 'en';
      this.vadThreshold = 0.011;
      this.micGain = 1.25;
      this.lastShipAt = 0;
      this.shipPending = false;
      this.mic = { ctx: null, stream: null, proc: null, sink: null };
      this.vad = { speaking: false, silence: 0, chunks: [] };
      this.webSpeech = null;
      this.hostTimer = null;
      this.leaseTimer = null;
      this.memLease = null;
    }

    _call(name, ...args) {
      const fn = this.opts[name];
      if (typeof fn === 'function') {
        try { fn(...args); } catch (_) {}
      }
    }

    _readLease() {
      try {
        const raw = root.localStorage && root.localStorage.getItem(LEASE_KEY);
        return raw ? JSON.parse(raw) : this.memLease;
      } catch (_) { return this.memLease; }
    }

    _writeLease(lease) {
      this.memLease = lease;
      try { if (root.localStorage) root.localStorage.setItem(LEASE_KEY, JSON.stringify(lease)); } catch (_) {}
    }

    _acquireLease(mode) {
      const other = this._readLease();
      if (other && other.ownerId !== this.ownerId && (Date.now() - Number(other.ts || 0)) < LEASE_TTL_MS) {
        return { ok: false, reason: 'another_window', owner: other.mode || 'voice' };
      }
      const lease = { ownerId: this.ownerId, mode, ts: Date.now() };
      this._writeLease(lease);
      clearInterval(this.leaseTimer);
      this.leaseTimer = setInterval(() => {
        if (!this.active) return;
        this._writeLease({ ownerId: this.ownerId, mode: this.mode, ts: Date.now() });
      }, 1000);
      return { ok: true };
    }

    _releaseLease() {
      clearInterval(this.leaseTimer);
      this.leaseTimer = null;
      const cur = this._readLease();
      if (!cur || cur.ownerId === this.ownerId) this._writeLease(null);
    }

    async json(path, body, timeoutMs) {
      const ctrl = typeof AbortController !== 'undefined' ? new AbortController() : null;
      const timer = ctrl ? setTimeout(() => ctrl.abort(), timeoutMs || 20000) : null;
      try {
        const init = { method: body === undefined ? 'GET' : 'POST', headers: {} };
        if (body !== undefined) {
          init.headers['Content-Type'] = 'application/json';
          init.body = JSON.stringify(body);
        }
        if (ctrl) init.signal = ctrl.signal;
        const res = await fetch(API + path, init);
        if (!res.ok) throw new Error('HTTP ' + res.status);
        return await res.json();
      } finally { if (timer) clearTimeout(timer); }
    }

    async probe() {
      const out = {
        secureContext: Boolean(root.isSecureContext),
        mediaDevices: Boolean(root.navigator && root.navigator.mediaDevices && root.navigator.mediaDevices.getUserMedia),
        webSpeech: Boolean(root.SpeechRecognition || root.webkitSpeechRecognition),
        coreOnline: false,
        coreSTT: [],
        coreMicDevices: [],
        wakeEnabled: false,
        serverWakeCanHear: false,
        serverWake: {},
        problems: [],
        fixes: []
      };
      try {
        const v = await this.json('/api/voice/status', undefined, 8000);
        out.coreOnline = true;
        out.coreSTT = (v.sttEngines || []).filter(e => e.available).map(e => e.id);
        out.coreMicDevices = v.micDevices || [];
        out.wakeEnabled = Boolean(v.wakeEnabled);
        this.wakePhrase = String(v.wakePhrase || 'jarvis').trim() || 'jarvis';
        this.speechLanguage = v.speechLanguage === 'auto' ? 'auto' : 'en';
        this.micGain = clamp(Number(v.micGain) || 1.25, 0.25, 4);
        this.vadThreshold = clamp(Number(v.vadThreshold) || 0.005, 0.001, 0.08);
      } catch (e) { out.problems.push('Jarvis core is offline or unreachable at 127.0.0.1:17780.'); }
      try {
        out.serverWake = await this.json('/api/wake', undefined, 8000);
        out.serverWakeCanHear = Boolean(out.serverWake.canHear);
      } catch (_) {}
      if (!out.mediaDevices && !out.webSpeech && !out.coreMicDevices.length) {
        out.problems.push('No microphone API is available to the HUD.');
        out.fixes.push('Allow microphone access for J.A.R.V.I.S. in Windows Privacy settings, then relaunch the app.');
      }
      if (!out.coreSTT.length) {
        out.problems.push('No speech-to-text engine is installed. The microphone can open, but speech cannot be transcribed.');
        out.fixes.push('Install a local engine: pip install faster-whisper sounddevice soundfile  — or add a Groq / OpenAI key in Vault.');
      }
      if (!out.wakeEnabled && !out.serverWakeCanHear) {
        out.problems.push('Wake word is disabled in saved settings.');
        out.fixes.push('Turn on Voice & Speech → Wake word, or click “Fix microphone & wake word”.');
      }
      return out;
    }

    async requestPermission() {
      if (!root.navigator || !root.navigator.mediaDevices || !root.navigator.mediaDevices.getUserMedia) {
        return { ok: false, error: 'getUserMedia_unavailable' };
      }
      let stream = null;
      try {
        stream = await root.navigator.mediaDevices.getUserMedia({
          audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true }
        });
        return { ok: true };
      } catch (e) {
        return { ok: false, error: String(e && (e.name || e.message) || 'microphone_blocked') };
      } finally {
        if (stream) stream.getTracks().forEach(t => { try { t.stop(); } catch (_) {} });
      }
    }

    async start(mode) {
      const wanted = mode === 'handsfree' ? 'handsfree' : 'wake';
      this.stop();
      const lease = this._acquireLease(wanted);
      if (!lease.ok) {
        return { ok: false, reason: 'another_window', detail: 'Voice listening is already active in the other Jarvis window.' };
      }
      this.active = true;
      this.mode = wanted;
      const probe = await this.probe();
      this._call('onProbe', probe);
      this._call('onStatus', wanted === 'handsfree' ? 'Opening microphone for Hands-Free…' : 'Opening microphone for wake word…', 'info');

      // Browser Web Speech is the best wake-word fallback: no Python STT package required.
      if (wanted === 'wake' && probe.webSpeech && !probe.serverWakeCanHear) {
        if (this._startWebSpeech(wanted)) return { ok: true, path: this.capturePath, probe };
      }
      if (await this._ensureMic()) {
        this._startWebAudio(wanted);
        return { ok: true, path: this.capturePath, probe };
      }
      if (probe.webSpeech && this._startWebSpeech(wanted)) {
        return { ok: true, path: this.capturePath, probe };
      }
      if (probe.coreOnline && (probe.coreSTT.length || probe.coreMicDevices.length)) {
        this._startHostLoop(wanted);
        return { ok: true, path: this.capturePath, probe };
      }
      this.stop();
      return { ok: false, reason: 'no_capture_path', probe,
               detail: probe.problems[0] || 'No microphone or speech-to-text engine is available.' };
    }

    stop() {
      this.sessionGeneration++;
      this.active = false;
      this.mode = 'off';
      this.capturePath = 'off';
      this.captureConfirmed = false;
      clearInterval(this.leaseTimer); this.leaseTimer = null;
      clearTimeout(this.hostTimer); this.hostTimer = null;
      this.vad = { speaking: false, silence: 0, chunks: [] };
      if (this.webSpeech) {
        try { this.webSpeech.onend = null; this.webSpeech.onerror = null; this.webSpeech.abort(); } catch (_) {}
        this.webSpeech = null;
      }
      if (this.mic.proc) { try { this.mic.proc.onaudioprocess = null; this.mic.proc.disconnect(); } catch (_) {} }
      if (this.mic.sink) { try { this.mic.sink.disconnect(); } catch (_) {} }
      if (this.mic.stream) {
        try { this.mic.stream.getTracks().forEach(t => t.stop()); } catch (_) {}
      }
      if (this.mic.ctx) { try { this.mic.ctx.close(); } catch (_) {} }
      this.mic = { ctx: null, stream: null, proc: null, sink: null };
      this._releaseLease();
      this._call('onStatus', 'Continuous listening stopped.', 'info');
    }

    status() {
      return { active: this.active, mode: this.mode, path: this.capturePath, captureConfirmed: this.captureConfirmed, ownerId: this.ownerId };
    }

    async _ensureMic() {
      if (this.mic.ctx && this.mic.stream) return true;
      if (!root.navigator || !root.navigator.mediaDevices || !root.navigator.mediaDevices.getUserMedia) return false;
      try {
        const stream = await root.navigator.mediaDevices.getUserMedia({
          audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true }
        });
        const Ctx = root.AudioContext || root.webkitAudioContext;
        if (!Ctx) { stream.getTracks().forEach(t => t.stop()); return false; }
        const ctx = new Ctx();
        if (ctx.state === 'suspended') { try { await ctx.resume(); } catch (_) {} }
        const source = ctx.createMediaStreamSource(stream);
        const proc = ctx.createScriptProcessor(4096, 1, 1);
        const sink = ctx.createGain(); sink.gain.value = 0;
        source.connect(proc); proc.connect(sink); sink.connect(ctx.destination);
        this.mic = { ctx, stream, proc, sink };
        return true;
      } catch (e) {
        this._call('onStatus', `Microphone blocked (${(e && e.name) || 'permission'}). Trying another capture path…`, 'warn');
        return false;
      }
    }

    _startWebAudio(mode) {
      const ctx = this.mic.ctx;
      this.capturePath = 'WebAudio → core STT';
      this.captureConfirmed = true;
      this.mic.proc.onaudioprocess = (ev) => {
        if (!this.active) return;
        const raw = ev.inputBuffer.getChannelData(0);
        let sum = 0;
        const scaled = new Float32Array(raw.length);
        for (let i = 0; i < raw.length; i++) {
          const v = clamp(raw[i] * this.micGain, -1, 1);
          scaled[i] = v; sum += v * v;
        }
        const rms = Math.sqrt(sum / Math.max(1, raw.length));
        this._call('onLevel', rms);
        const speakingNow = typeof this.opts.isSpeaking === 'function' && this.opts.isSpeaking();
        if (speakingNow) return; // do not transcribe Jarvis's own TTS
        const pcm = downsample(scaled, ctx.sampleRate);
        const loud = rms > Math.max(0.006, this.vadThreshold * 1.4);
        if (loud) {
          this.vad.speaking = true;
          this.vad.silence = 0;
          this.vad.chunks.push(pcm);
          if (this.vad.chunks.length > 95) this._flushVad(mode);
        } else if (this.vad.speaking) {
          this.vad.chunks.push(pcm);
          this.vad.silence++;
          if (this.vad.silence >= 6) this._flushVad(mode);
        }
      };
      this._call('onStatus', mode === 'handsfree'
        ? 'Hands-Free listening — speak freely, no wake word needed.'
        : `Wake word listening — say “${this.wakePhrase}” followed by your command.`, 'ok');
    }

    _flushVad(mode) {
      const chunks = this.vad.chunks;
      this.vad = { speaking: false, silence: 0, chunks: [] };
      if (!chunks.length) return;
      const pcm = mergeFloat32(chunks);
      if (pcm.length < 16000 * 0.35) return;
      this._shipPcm(pcm, mode === 'handsfree');
    }

    async _shipPcm(pcm, forceExecute) {
      if (!this.active || this.shipPending || Date.now() - this.lastShipAt < 700) return;
      this.lastShipAt = Date.now();
      this.shipPending = true;
      const generation = this.sessionGeneration;
      try {
        const d = await this.json('/api/audio_phrase', {
          pcm_b64: float32ToBase64(pcm), force_execute: Boolean(forceExecute), wait: true
        }, 90000);
        if (!this.active || generation !== this.sessionGeneration) return;
        if (d && (d.ok === false || d.engine === 'no_engine')) {
          this._call('onStatus', d.engine === 'no_engine'
            ? 'No speech-to-text engine is available. Run Mic Check for setup steps.'
            : 'Voice transcription failed: ' + (d.error || 'unknown error'), 'err');
        }
        this._call('onResult', d, this.capturePath);
        if (d && d.ignoredWake) this._call('onHeard', d.text || '', false);
      } catch (e) {
        if (this.active && generation === this.sessionGeneration) {
          const timeout = e && e.name === 'AbortError';
          this._call('onStatus', timeout
            ? 'Voice response timed out. Processing may still finish; check before repeating a command.'
            : 'Voice upload failed: ' + (e && e.message ? e.message : 'core unreachable'), 'err');
        }
      } finally {
        this.shipPending = false;
      }
    }

    _startWebSpeech(mode) {
      const SR = root.SpeechRecognition || root.webkitSpeechRecognition;
      if (!SR) return false;
      try {
        const rec = new SR();
        rec.lang = this.speechLanguage === 'auto' ? ((root.navigator && root.navigator.language) || 'en-US') : 'en-US';
        rec.continuous = true;
        rec.interimResults = false;
        rec.maxAlternatives = 1;
        let errors = 0;
        rec.onstart = () => {
          if (!this.active) return;
          this.captureConfirmed = true;
          this._call('onStatus', mode === 'handsfree'
            ? 'Hands-Free listening via browser speech — speak freely.'
            : `Wake word listening via browser speech — say “${this.wakePhrase}”.`, 'ok');
        };
        rec.onresult = (ev) => {
          for (let i = ev.resultIndex; i < ev.results.length; i++) {
            const r = ev.results[i];
            if (!r.isFinal) continue;
            const text = r[0] && r[0].transcript;
            if (text) this._routeTranscript(String(text), 'Browser Web Speech');
          }
        };
        rec.onerror = (ev) => {
          errors++;
          this.captureConfirmed = false;
          if (ev && (ev.error === 'not-allowed' || ev.error === 'service-not-allowed')) {
            this._call('onStatus', 'Browser speech permission denied. Allow the microphone in Windows Privacy settings.', 'err');
            this.stop();
            return;
          }
          if (this.active && errors < 4) setTimeout(() => { if (this.active) { try { rec.start(); } catch (_) {} } }, 700);
          else if (this.active) {
            this._call('onStatus', 'Browser speech stopped after repeated errors. Check the microphone and try again.', 'err');
            this.stop();
          }
        };
        rec.onend = () => {
          this.captureConfirmed = false;
          if (this.active) {
            this._call('onStatus', 'Browser speech is restarting…', 'info');
            setTimeout(() => { if (this.active) { try { rec.start(); } catch (_) {} } }, 300);
          }
        };
        this.webSpeech = rec;
        this.capturePath = 'Browser Web Speech';
        this.captureConfirmed = false;
        this._call('onStatus', 'Starting browser speech capture…', 'info');
        rec.start();
        return true;
      } catch (_) { return false; }
    }

    _startHostLoop(mode) {
      this.capturePath = 'Host microphone (server)';
      this.captureConfirmed = false;
      const generation = this.sessionGeneration;
      const stillCurrent = () => this.active && this.sessionGeneration === generation;
      const run = async () => {
        if (!stillCurrent()) return;
        try {
          const d = await this.json('/api/voice/listen_once', {
            duration: 4.5, force_execute: mode === 'handsfree'
          }, 70000);
          if (!stillCurrent()) return;
          if (d && d.ok !== false && d.engine !== 'no_engine') {
            const newlyConfirmed = !this.captureConfirmed;
            this.captureConfirmed = true;
            if (newlyConfirmed) this._call('onStatus', mode === 'handsfree'
              ? 'Hands-Free listening through the PC microphone (4.5s windows).'
              : `Wake word listening through the PC microphone — say “${this.wakePhrase}”.`, 'ok');
            if (d.heard) this._call('onResult', d, this.capturePath);
          } else {
            this.captureConfirmed = false;
            this._call('onStatus', d && d.engine === 'no_engine'
              ? 'No speech-to-text engine is available. Run Mic Check for setup steps.'
              : 'Host microphone is not available; retrying.', d && d.engine === 'no_engine' ? 'err' : 'warn');
          }
        } catch (e) {
          if (!stillCurrent()) return;
          this.captureConfirmed = false;
          this._call('onStatus', 'Host microphone retrying…', 'warn');
        }
        if (stillCurrent()) this.hostTimer = setTimeout(run, 350);
      };
      this._call('onStatus', 'Checking the PC microphone…', 'info');
      run();
    }

    async _routeTranscript(text, source) {
      const clean = String(text || '').trim();
      if (!clean || !this.active) return;
      let command = clean;
      if (this.mode === 'wake') {
        const phrase = escapeRe(this.wakePhrase || 'jarvis');
        const hit = new RegExp(`\\b${phrase}\\b`, 'i').test(clean) || /\bjarvis\b/i.test(clean);
        if (!hit) { this._call('onHeard', clean, false); return; }
        command = clean.replace(new RegExp(`^\\s*(?:hey\\s+|ok\\s+|hi\\s+)?(?:${phrase}|jarvis)\\s*[,.:!\\-]?\\s*`, 'i'), '').trim() || clean;
      }
      try {
        const d = await this.json('/api/voice/transcribe_text', {
          text: command, sessionId: 'main', speak: true
        }, 60000);
        if (d && d.ok === false) {
          this._call('onStatus', 'Jarvis could not answer: ' + (d.error || 'unknown error'), 'err');
          return;
        }
        this._call('onResult', { ...d, heard: true, text: clean, engine: 'browser_web_speech' }, source);
      } catch (e) {
        this._call('onStatus', 'Jarvis could not answer: ' + (e && e.message ? e.message : 'core unreachable'), 'err');
      }
    }
  }

  root.JarvisVoice = { Engine, float32ToBase64, downsample };
  if (typeof module !== 'undefined' && module.exports) module.exports = root.JarvisVoice;
})(typeof window !== 'undefined' ? window : globalThis);
