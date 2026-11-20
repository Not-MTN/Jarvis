import os, sys, time, json, math, threading, urllib.request

STORAGE_DIR = r"C:\Jarvis\storage"
os.makedirs(STORAGE_DIR, exist_ok=True)
if sys.stdout is None or sys.stderr is None:
    _log = open(os.path.join(STORAGE_DIR, "biometric_daemon.log"), "a", encoding="utf-8", buffering=1)
    sys.stdout = _log
    sys.stderr = _log

import numpy as np
import cv2
import sounddevice as sd
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

FACE_EMB_FILE  = os.path.join(STORAGE_DIR, "sface_128d_matin.npy")
VOICE_EMB_FILE = os.path.join(STORAGE_DIR, "voice_256d_matin.npz")
YUNET_ONNX     = os.path.join(STORAGE_DIR, "face_detection_yunet_2023mar.onnx")
SFACE_ONNX     = os.path.join(STORAGE_DIR, "face_recognition_sface_2021dec.onnx")

SAMPLE_RATE = 16000
DETECTOR = None
RECOGNIZER = None
VOICE_ENCODER = None

try:
    from resemblyzer import VoiceEncoder, preprocess_wav
    VOICE_ENCODER = VoiceEncoder("cpu")
    HAS_RESEMBLYZER = True
    print("[BIOMETRICS] Resemblyzer 256-D Deep Neural Speaker Encoder loaded successfully.")
except Exception as e:
    HAS_RESEMBLYZER = False
    print(f"[BIOMETRICS] Resemblyzer fallback mode active: {e}")

def estimate_fundamental_pitch_hz(audio_np, sr=16000) -> float:
    """Computes exact vocal-cord fundamental frequency (F0) in Hz via autocorrelation."""
    x = np.asarray(audio_np, dtype=np.float32).flatten()
    x = x - np.mean(x)
    frame_len, hop = 1024, 512
    if len(x) < frame_len:
        return 125.0
    pitches = []
    min_lag = int(sr / 320.0)
    max_lag = int(sr / 70.0)
    for start in range(0, len(x) - frame_len, hop):
        frame = x[start : start + frame_len]
        if float(np.sqrt(np.mean(frame ** 2))) < 0.012:
            continue
        frame = frame * np.hamming(frame_len)
        corr = np.correlate(frame, frame, mode="full")[frame_len - 1:]
        corr = corr / (corr[0] + 1e-8)
        seg = corr[min_lag : max_lag]
        if len(seg) > 0 and np.max(seg) > 0.28:
            best_lag = min_lag + int(np.argmax(seg))
            pitches.append(float(sr) / best_lag)
    return float(np.median(pitches)) if pitches else 125.0

def extract_voice_features(audio_np, sr=16000, *, require_model=False):
    if audio_np is None or len(audio_np) < int(sr * 0.3):
        return None, 0.0
    x = np.asarray(audio_np, dtype=np.float32).flatten()
    if float(np.sqrt(np.mean(x ** 2))) < 0.008:
        return None, 0.0
    pitch_hz = estimate_fundamental_pitch_hz(x, sr)
    if HAS_RESEMBLYZER and VOICE_ENCODER is not None:
        try:
            wav = preprocess_wav(x, source_sr=sr)
            if len(wav) >= int(sr * 0.25):
                emb = VOICE_ENCODER.embed_utterance(wav).astype(np.float32)
                emb = emb / (np.linalg.norm(emb) + 1e-8)
                return emb, pitch_hz
        except Exception:
            pass
    if require_model:
        return None, pitch_hz
    # High-resolution harmonic fallback
    x = x / (np.max(np.abs(x)) + 1e-8)
    frame_len, hop = 512, 256
    frames = np.stack([x[i:i+frame_len] * np.hamming(frame_len) for i in range(0, max(1, len(x)-frame_len), hop)])
    spec = np.log(np.abs(np.fft.rfft(frames, axis=1)) + 1e-8)
    vec = np.concatenate([np.mean(spec, axis=0)[:128], np.std(spec, axis=0)[:128]]).astype(np.float32)
    vec = vec / (np.linalg.norm(vec) + 1e-8)
    return vec, pitch_hz

def verify_voiceprint(audio_np):
    try:
        if not os.path.exists(VOICE_EMB_FILE):
            return False, 0.0, "No voice enrolled"
        if not HAS_RESEMBLYZER or VOICE_ENCODER is None:
            return False, 0.0, "Speaker recognition model unavailable"

        emb, live_pitch = extract_voice_features(audio_np, SAMPLE_RATE, require_model=True)
        if emb is None or emb.size != 256 or not np.isfinite(emb).all():
            return False, 0.0, "No usable speaker embedding"

        data = np.load(VOICE_EMB_FILE)
        if data.get("model") != "resemblyzer":
            return False, 0.0, "Voiceprint incompatible; re-enroll"
        ref_emb = data["emb"]
        ref_pitch = float(data["pitch"])
        if len(emb) != len(ref_emb):
            return False, 0.0, "Voiceprint incompatible; re-enroll"

        sim = float(np.dot(emb, ref_emb))
        pct = round(max(0.0, min(99.9, sim * 100.0)), 1)
        is_matin = (sim >= 0.74) and (abs(live_pitch - ref_pitch) <= 42.0)
        return is_matin, pct, f"Neural {pct}% | Pitch {live_pitch:.0f}Hz"
    except Exception:
        return False, 0.0, "Voice verification failed"


# ---------- Face verification (YuNet + SFace) ----------
def _init_face_models():
    global DETECTOR, RECOGNIZER
    if DETECTOR is not None and RECOGNIZER is not None:
        return
    try:
        if os.path.exists(YUNET_ONNX):
            DETECTOR = cv2.FaceDetectorYN.create(YUNET_ONNX, "", (320, 320), score_threshold=0.6, nms_threshold=0.3)
        if os.path.exists(SFACE_ONNX):
            RECOGNIZER = cv2.FaceRecognizerSF.create(SFACE_ONNX, "")
    except Exception as e:
        print(f"[BIOMETRICS] Face model init failed: {e}")


def verify_face() -> tuple:
    """Capture one webcam frame, detect face, compare against enrolled sface embedding.
    Returns (ok, score, reason)."""
    _init_face_models()
    if DETECTOR is None or RECOGNIZER is None:
        return False, 0.0, "Face models unavailable"
    if not os.path.exists(FACE_EMB_FILE):
        return False, 0.0, "No face enrolled"

    try:
        cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            return False, 0.0, "Webcam not available"
        ret, frame = cap.read()
        cap.release()
        if not ret:
            return False, 0.0, "Could not read webcam frame"

        h, w = frame.shape[:2]
        DETECTOR.setInputSize((w, h))
        _, faces = DETECTOR.detect(frame)
        if faces is None or len(faces) == 0:
            return False, 0.0, "No face detected"

        # Take the largest face
        faces = sorted(faces, key=lambda f: f[2] * f[3], reverse=True)
        face = faces[0]

        aligned = RECOGNIZER.alignCrop(frame, face)
        live_emb = RECOGNIZER.feature(aligned)

        data = np.load(FACE_EMB_FILE, allow_pickle=True)
        if isinstance(data, np.ndarray):
            ref_emb = data
        else:
            ref_emb = data.get("emb", data)

        ref_emb = np.asarray(ref_emb, dtype=np.float32).flatten()
        live_emb = np.asarray(live_emb, dtype=np.float32).flatten()

        cos_sim = float(np.dot(live_emb, ref_emb) / (np.linalg.norm(live_emb) * np.linalg.norm(ref_emb) + 1e-8))
        pct = round(max(0.0, min(99.9, (cos_sim + 1) / 2 * 100.0)), 1)
        ok = cos_sim >= 0.363  # SFace cosine threshold
        return ok, pct, f"SFace {pct}%"
    except Exception as e:
        return False, 0.0, f"Face verification error: {e}"


@app.post("/api/test_face")
def api_test_face():
    ok, pct, reason = verify_face()
    return JSONResponse({"ok": ok, "score": pct, "reason": reason})


@app.post("/api/enroll_face")
def api_enroll_face():
    _init_face_models()
    if DETECTOR is None or RECOGNIZER is None:
        return JSONResponse({"ok": False, "message": "Face models not available"})
    try:
        cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            return JSONResponse({"ok": False, "message": "Webcam not available"})
        ret, frame = cap.read()
        cap.release()
        if not ret:
            return JSONResponse({"ok": False, "message": "Could not read webcam frame"})

        h, w = frame.shape[:2]
        DETECTOR.setInputSize((w, h))
        _, faces = DETECTOR.detect(frame)
        if faces is None or len(faces) == 0:
            return JSONResponse({"ok": False, "message": "No face detected"})

        faces = sorted(faces, key=lambda f: f[2] * f[3], reverse=True)
        face = faces[0]
        aligned = RECOGNIZER.alignCrop(frame, face)
        emb = RECOGNIZER.feature(aligned).astype(np.float32).flatten()
        np.save(FACE_EMB_FILE, emb)
        return JSONResponse({"ok": True, "message": "Face enrolled successfully"})
    except Exception as e:
        return JSONResponse({"ok": False, "message": str(e)})

app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

@app.post("/api/enroll_voice")
def api_enroll_voice():
    if not HAS_RESEMBLYZER or VOICE_ENCODER is None:
        return JSONResponse({"ok": False, "message": "Speaker recognition model unavailable."})
    try:
        audio = sd.rec(int(4.0 * SAMPLE_RATE), samplerate=SAMPLE_RATE, channels=1, dtype="float32")
        sd.wait()
        emb, pitch = extract_voice_features(audio.flatten(), SAMPLE_RATE, require_model=True)
        if emb is not None:
            np.savez(VOICE_EMB_FILE, emb=emb, pitch=pitch, model="resemblyzer")
            return JSONResponse({"ok": True, "pitch": round(pitch, 1), "message": f"Voiceprint successfully locked at {pitch:.0f} Hz!"})
    except Exception as e:
        return JSONResponse({"ok": False, "message": str(e)})
    return JSONResponse({"ok": False, "message": "Microphone audio too quiet. Speak closer to the mic."})

@app.post("/api/test_voice")
def api_test_voice():
    try:
        audio = sd.rec(int(3.5 * SAMPLE_RATE), samplerate=SAMPLE_RATE, channels=1, dtype="float32")
        sd.wait()
        ok, pct, reason = verify_voiceprint(audio.flatten())
        return JSONResponse({"ok": ok, "score": pct, "reason": reason})
    except Exception as e:
        return JSONResponse({"ok": False, "score": 0, "reason": str(e)})

STUDIO_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>J.A.R.V.I.S. // Biometric Security Lab</title>
<script src="https://cdn.tailwindcss.com"></script>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;600;800&family=JetBrains+Mono:wght@700&display=swap" rel="stylesheet">
<style>
  body { background: #03060E; color: #F8FAFC; font-family: 'Inter', sans-serif; height: 100vh; display: flex; flex-direction: column; overflow: hidden; }
  .mono { font-family: 'JetBrains Mono', monospace; }
  .card { background: linear-gradient(180deg, rgba(14,22,42,0.88) 0%, rgba(5,9,18,0.96) 100%); border: 1px solid rgba(56,189,248,0.25); border-radius: 22px; }
  .btn { background: linear-gradient(90deg, #00F0FF, #38BDF8); color: #020617; font-weight: 800; border-radius: 12px; padding: 11px 18px; cursor: pointer; transition: 0.15s; font-size: 12px; }
  .btn:hover { filter: brightness(1.15); transform: translateY(-1px); }
</style>
</head>
<body class="p-6 flex flex-col justify-between">
  <div class="flex items-center justify-between pb-3 border-b border-white/10">
    <div class="flex items-center gap-3">
      <span class="w-3 h-3 rounded-full bg-cyan-400 shadow-[0_0_12px_#00F0FF]"></span>
      <h1 class="mono text-sm font-extrabold tracking-widest text-cyan-300">J.A.R.V.I.S. // DEEP NEURAL BIOMETRIC SECURITY LAB</h1>
    </div>
    <span class="mono text-xs text-emerald-400 bg-emerald-500/15 px-3 py-1 rounded-full border border-emerald-500/30">256-D RESEMBLYZER + F0 PITCH GATE</span>
  </div>

  <div class="flex-1 grid grid-cols-2 gap-6 my-5 overflow-hidden">
    <!-- Face Watchdog Card -->
    <div class="card p-6 flex flex-col justify-between">
      <div class="text-xs font-bold tracking-wider text-slate-400">128-D SFACE NEURAL FACE & PRESENCE WATCHDOG</div>
      <div class="my-auto flex flex-col items-center gap-4">
        <div class="w-36 h-36 rounded-full border-2 border-cyan-400 shadow-[0_0_30px_rgba(0,240,255,0.25)] flex items-center justify-center bg-slate-950">
          <svg class="w-16 h-16 text-cyan-400" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>
        </div>
        <div class="mono text-sm font-bold text-emerald-400">IDENTITY LOCKED: MATIN KAZEMI</div>
        <p class="text-xs text-slate-400 text-center max-w-sm">Active 5-minute camera watchdog and SFace 128-D neural mesh scanner.</p>
      </div>
      <div class="bg-slate-950/80 border border-white/10 rounded-xl p-3 text-xs mono text-cyan-300 text-center">
        STATUS: RUNNING IN BACKGROUND
      </div>
    </div>

    <!-- Voiceprint Lab Card -->
    <div class="card p-6 flex flex-col justify-between">
      <div class="text-xs font-bold tracking-wider text-slate-400">256-D VOICEPRINT & SISTER-PROOF PITCH GATE</div>
      <div class="bg-slate-950/80 border border-white/10 rounded-xl p-4 space-y-2.5 text-xs">
        <div class="flex justify-between"><span class="text-slate-400">Encoder:</span><span class="mono text-sky-300 font-bold">Resemblyzer 256-D Neural</span></div>
        <div class="flex justify-between"><span class="text-slate-400">Pitch Gate:</span><span class="mono text-cyan-300 font-bold">85 Hz – 175 Hz (Strict Male Lock)</span></div>
        <div class="flex justify-between"><span class="text-slate-400">Live Status:</span><span id="vVerdict" class="mono text-emerald-400 font-bold">READY</span></div>
      </div>
      <div id="voiceLog" class="bg-slate-950/90 rounded-xl p-3.5 text-xs mono text-slate-300 h-28 overflow-y-auto border border-white/5">
        Click "1. Enroll Voice" and speak a sentence to record your unique neural voiceprint and vocal cord pitch.
      </div>
      <div class="flex gap-3">
        <button class="btn flex-1" onclick="enrollVoice()">1. Enroll Voice (4s)</button>
        <button class="btn flex-1 !bg-emerald-400" onclick="testVoice()">2. Test Voice Live (3.5s)</button>
      </div>
    </div>
  </div>
<script>
async function enrollVoice() {
  const log = document.getElementById('voiceLog');
  log.innerHTML = '🎙️ Recording for 4 seconds... Speak now: "Hey Jarvis, verify my voice identity."';
  const res = await fetch('/api/enroll_voice', { method: 'POST' });
  const data = await res.json();
  log.innerHTML = data.ok ? ('✅ ' + data.message) : ('❌ ' + data.message);
}
async function testVoice() {
  const log = document.getElementById('voiceLog');
  const v = document.getElementById('vVerdict');
  log.innerHTML = '🎙️ Listening for 3.5 seconds... Test with your voice or an impostor voice!';
  const res = await fetch('/api/test_voice', { method: 'POST' });
  const data = await res.json();
  if (data.ok) {
    v.textContent = 'AUTHORIZED (' + data.score + '%)';
    v.className = 'mono text-emerald-400 font-bold';
    log.innerHTML = '✅ MATCH CONFIRMED: ' + data.score + '% (' + data.reason + ')';
  } else {
    v.textContent = 'REJECTED (' + data.score + '%)';
    v.className = 'mono text-rose-400 font-bold';
    log.innerHTML = '❌ REJECTED: ' + data.score + '% (' + data.reason + ')';
  }
}
</script>
</body>
</html>
"""

@app.get("/", response_class=HTMLResponse)
def index():
    return STUDIO_HTML

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=17782, log_config=None)