"""
J.A.R.V.I.S. OS - wake word
===========================
Always-on listening, politely.

The HUD already transcribes push-to-talk phrases. This module adds the *ambient*
case: keep the microphone open, detect speech with a cheap energy gate, transcribe
only the phrase-sized snippet with the local Whisper model, and react when the
transcript contains the wake phrase ("jarvis" by default).

Design rules
------------
* **Privacy:** the configured transcriber may fall back to cloud services.
  Keep wake listening disabled if ambient speech must not leave the machine.
* **Cheap when idle.** 50 ms RMS windows; the model is touched only when someone
  actually speaks, so an idle listener costs ~0 % CPU.
* **Fuzzy, not gullible.** One edit of tolerance per word ("jarvus", "jervis") but
  a minimum word length, so "service" does not wake the house.
* **Testable without a microphone.** `feed_audio()` accepts float32 chunks and
  `process_transcript()` is pure, so every rule below is unit-tested.
"""

import re
import threading
import time

SAMPLE_RATE = 16000
BLOCK_MS = 50
PRE_ROLL_MS = 250
SPEECH_START_MS = 150
SPEECH_END_MS = 650
MIN_UTTERANCE_MS = 400
MAX_UTTERANCE_MS = 9000
WAKE_COOLDOWN_MS = 1500

DEFAULT_PHRASE = "jarvis"
DEFAULT_SENSITIVITY = 0.5

_PUNCT = re.compile(r"[^a-z0-9\s']+")


def normalise(text: str) -> str:
    low = _PUNCT.sub(" ", str(text or "").lower())
    return re.sub(r"\s+", " ", low).strip()


def _edit_distance(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a or not b:
        return max(len(a), len(b))
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def word_matches(word: str, target: str, tolerance: int = 1) -> bool:
    word, target = normalise(word), normalise(target)
    if not word or not target:
        return False
    if word == target:
        return True
    if len(target) < 4:
        return False
    return _edit_distance(word, target) <= tolerance


def split_phrase(phrase: str) -> list:
    return [w for w in normalise(phrase).split(" ") if w]


def match_transcript(transcript: str, phrase: str = DEFAULT_PHRASE,
                     tolerance: int = 1) -> dict:
    """(matched, index, command) for a spoken sentence."""
    words = normalise(transcript).split(" ")
    wanted = split_phrase(phrase) or [DEFAULT_PHRASE]
    if not words or not wanted:
        return {"matched": False, "index": -1, "command": "", "phrase": phrase}
    for start in range(0, len(words) - len(wanted) + 1):
        window = words[start:start + len(wanted)]
        if all(word_matches(w, t, tolerance) for w, t in zip(window, wanted)):
            command = " ".join(words[start + len(wanted):]).strip()
            return {"matched": True, "index": start, "command": command, "phrase": phrase}
    return {"matched": False, "index": -1, "command": "", "phrase": phrase}


def energy_threshold(sensitivity: float) -> float:
    """0.0 (strict) .. 1.0 (very sensitive) -> RMS gate."""
    try:
        value = max(0.0, min(1.0, float(sensitivity)))
    except Exception:
        value = DEFAULT_SENSITIVITY
    return max(0.004, 0.02 - 0.016 * value)


def _rms(chunk) -> float:
    try:
        n = len(chunk)
        if not n:
            return 0.0
        total = 0.0
        for value in chunk:
            total += float(value) * float(value)
        return (total / n) ** 0.5
    except Exception:
        return 0.0


class Listener:
    """Ambient microphone listener with an injectable transcriber."""

    def __init__(self, transcribe=None, on_wake=None, phrase=DEFAULT_PHRASE,
                 sensitivity=DEFAULT_SENSITIVITY, should_ignore=None,
                 is_conversation_mode=None):
        self.transcribe = transcribe
        self.on_wake = on_wake
        self.phrase = phrase or DEFAULT_PHRASE
        self.sensitivity = sensitivity
        self.should_ignore = should_ignore
        self.is_conversation_mode = is_conversation_mode
        self._lock = threading.Lock()
        self._thread = None
        self._work_lock = threading.Lock()
        self._generation = 0
        with self._lock:
            self._generation += 1
            self._stop = False
        self._buffer = []
        self._preroll = []
        self._preroll_samples = 0
        self._speech_ms = 0
        self._silence_ms = 0
        self._recording = False
        self._last_wake = 0.0
        self._stats = {
            "state": "idle",
            "utterances": 0,
            "transcripts": 0,
            "wakes": 0,
            "droppedWhileBusy": 0,
            "lastHeard": "",
            "lastCommand": "",
            "lastWakeAt": 0,
            "error": "",
            "device": "",
        }

    # ------------------------------------------------------------------ status
    def status(self) -> dict:
        import sys
        with self._lock:
            stats = dict(self._stats)
        # Check dependencies
        deps = {}
        try:
            import sounddevice
            deps["sounddevice"] = True
        except Exception as e:
            deps["sounddevice"] = f"missing: {e}"
        try:
            import faster_whisper
            deps["faster_whisper"] = True
        except Exception as e:
            deps["faster_whisper"] = f"missing: {e}"
        try:
            import soundfile
            deps["soundfile"] = True
        except Exception as e:
            deps["soundfile"] = f"missing: {e}"
        stats.update({
            "phrase": self.phrase,
            "sensitivity": self.sensitivity,
            "threshold": round(energy_threshold(self.sensitivity), 4),
            "running": bool(self._thread and self._thread.is_alive()),
            "available": bool(self.transcribe),
            "dependencies": deps,
            "install_hint": "pip install faster-whisper sounddevice soundfile" if not all(v is True for v in deps.values()) else "",
        })
        return stats

    def _set(self, **kwargs):
        with self._lock:
            self._stats.update(kwargs)

    # ------------------------------------------------------------- transcript
    def process_transcript(self, text: str) -> dict:
        """Handle one transcript: wake when the phrase is present (or hands-free mode is active)."""
        text = str(text or "").strip()
        if not text:
            return {"matched": False}
        with self._lock:
            self._stats["transcripts"] += 1
            self._stats["lastHeard"] = text[:240]
        result = match_transcript(text, self.phrase)
        if not result["matched"]:
            if callable(self.is_conversation_mode):
                try:
                    if self.is_conversation_mode():
                        result = {"matched": True, "phrase": "(hands-free)", "command": text, "distance": 0}
                except Exception:
                    pass
            if not result["matched"]:
                return result
        now = time.time()
        if (now - self._last_wake) * 1000 < WAKE_COOLDOWN_MS:
            return {**result, "cooldown": True}
        self._last_wake = now
        with self._lock:
            self._stats["wakes"] += 1
            self._stats["lastCommand"] = result["command"][:240]
            self._stats["lastWakeAt"] = int(now * 1000)
        if callable(self.on_wake):
            try:
                self.on_wake(text, result["command"])
            except Exception as e:
                self._set(error="on_wake failed: %s" % e)
        return result

    # ------------------------------------------------------------------- audio
    def feed_audio(self, chunk, sample_rate=SAMPLE_RATE, defer_processing=False) -> dict:
        """Push one float32 audio chunk through the energy gate (no mic needed)."""
        block_ms = 1000.0 * len(chunk) / float(sample_rate or SAMPLE_RATE)
        loud = _rms(chunk) > energy_threshold(self.sensitivity)
        events = {"speech": loud, "utterance": None}
        # Keep a short rolling lead-in, including the initial speech frames.
        # Otherwise the energy gate cuts the first 150 ms off the wake word.
        was_recording = self._recording
        if not was_recording:
            self._preroll.append(chunk)
            self._preroll_samples += len(chunk)
            limit = max(1, int((sample_rate or SAMPLE_RATE) * PRE_ROLL_MS / 1000))
            while self._preroll and self._preroll_samples > limit:
                excess = self._preroll_samples - limit
                first = self._preroll[0]
                if len(first) <= excess:
                    self._preroll_samples -= len(self._preroll.pop(0))
                else:
                    self._preroll[0] = first[excess:]
                    self._preroll_samples -= excess
        if loud:
            self._speech_ms += block_ms
            self._silence_ms = 0
            if not self._recording and self._speech_ms >= SPEECH_START_MS:
                self._recording = True
                self._buffer = self._preroll
                self._preroll = []
                self._preroll_samples = 0
        else:
            self._silence_ms += block_ms
            if not self._recording:
                self._speech_ms = 0
        if self._recording:
            # The trigger chunk is already included in the pre-roll.
            if was_recording:
                self._buffer.append(chunk)
            buffered_ms = 1000.0 * sum(len(c) for c in self._buffer) / float(sample_rate or SAMPLE_RATE)
            finished = (not loud and self._silence_ms >= SPEECH_END_MS) or buffered_ms >= MAX_UTTERANCE_MS
            if finished:
                audio = self._buffer
                self._buffer = []
                self._recording = False
                self._speech_ms = 0
                self._silence_ms = 0
                if buffered_ms >= MIN_UTTERANCE_MS:
                    events["utterance"] = audio
                    if defer_processing:
                        self._submit_utterance(audio)
                    else:
                        self._handle_utterance(audio)
        return events

    def _submit_utterance(self, chunks):
        # One bounded worker; never queue old ambient speech for later execution.
        if not self._work_lock.acquire(blocking=False):
            with self._lock:
                self._stats["droppedWhileBusy"] += 1
            return
        with self._lock:
            generation = self._generation
        def process():
            try:
                self._handle_utterance(chunks, generation=generation)
            finally:
                self._work_lock.release()
        try:
            threading.Thread(target=process, name="jarvis-wake-process", daemon=True).start()
        except Exception:
            self._work_lock.release()
            raise

    def _handle_utterance(self, chunks, generation=None):
        with self._lock:
            self._stats["utterances"] += 1
        if not callable(self.transcribe):
            return
        started = time.monotonic()
        try:
            text = self.transcribe(chunks)
        except Exception as e:
            self._set(error="transcribe failed: %s" % e)
            return
        finally:
            # Timing only, never content: lets users verify wake latency.
            self._set(lastTranscribeMs=int((time.monotonic() - started) * 1000))
        if text:
            if generation is not None:
                with self._lock:
                    if self._stop or generation != self._generation:
                        return
            self.process_transcript(text)

    # ---------------------------------------------------------------- lifecycle
    def start(self) -> dict:
        if self._thread and self._thread.is_alive():
            if self._stop:
                return {"ok": False, "reason": "listener_stopping", "hint": "Wait a moment and try again."}
            return {"ok": True, "alreadyRunning": True}
        if not callable(self.transcribe):
            self._set(state="unavailable", error="no transcriber configured")
            return {"ok": False, "reason": "no_transcriber",
                    "hint": "Install faster-whisper (pip install faster-whisper) and a microphone."}
        try:
            import sounddevice  # noqa: F401
        except Exception as e:
            self._set(state="unavailable", error="sounddevice missing: %s" % e)
            return {"ok": False, "reason": "no_audio_input",
                    "hint": "pip install sounddevice (and check the microphone in Windows)."}
        self._stop = False
        self._buffer = []
        self._preroll = []
        self._preroll_samples = 0
        self._speech_ms = self._silence_ms = 0
        self._recording = False
        self._thread = threading.Thread(target=self._capture_loop, name="jarvis-wake", daemon=True)
        self._thread.start()
        self._set(state="listening", error="")
        return {"ok": True, "started": True}

    def stop(self) -> dict:
        with self._lock:
            self._stop = True
            self._generation += 1
        self._set(state="stopped")
        return {"ok": True, "stopped": True}

    def _capture_loop(self):
        try:
            import sounddevice as sd
            try:
                self._set(device=str(sd.query_devices(kind="input").get("name", ""))[:80])
            except Exception:
                pass
            block = int(SAMPLE_RATE * BLOCK_MS / 1000)
            with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="float32",
                                blocksize=block) as stream:
                while not self._stop:
                    data, _overflow = stream.read(block)
                    if callable(self.should_ignore):
                        try:
                            if self.should_ignore():
                                continue
                        except Exception:
                            pass
                    self.feed_audio([float(x[0]) for x in data], defer_processing=True)
        except Exception as e:
            self._set(state="error", error="microphone error: %s" % e)


_DEFAULT = {"listener": None, "transcribe": None, "on_wake": None}


def configure(transcribe=None, on_wake=None, phrase=None, sensitivity=None,
              should_ignore=None, is_conversation_mode=None) -> Listener:
    """Create (or reconfigure) the singleton listener."""
    global _DEFAULT
    listener = _DEFAULT.get("listener")
    if listener is None:
        listener = Listener(transcribe=transcribe, on_wake=on_wake,
                            phrase=phrase or DEFAULT_PHRASE,
                            sensitivity=DEFAULT_SENSITIVITY if sensitivity is None else sensitivity,
                            should_ignore=should_ignore,
                            is_conversation_mode=is_conversation_mode)
        _DEFAULT["listener"] = listener
    else:
        if callable(transcribe):
            listener.transcribe = transcribe
        if callable(on_wake):
            listener.on_wake = on_wake
        if phrase:
            listener.phrase = phrase
        if sensitivity is not None:
            listener.sensitivity = sensitivity
        if callable(should_ignore):
            listener.should_ignore = should_ignore
        if callable(is_conversation_mode):
            listener.is_conversation_mode = is_conversation_mode
    # Auto-detect missing dependencies and set helpful error
    if not callable(listener.transcribe):
        try:
            import faster_whisper, sounddevice, soundfile
        except Exception as dep_err:
            listener._set(state="unavailable", error=f"Missing dependency: {dep_err}. Run: pip install faster-whisper sounddevice soundfile")
    return listener


def listener() -> Listener:
    return configure()


def status() -> dict:
    return listener().status()


def start() -> dict:
    return listener().start()


def stop() -> dict:
    return listener().stop()


def simulate(transcript: str) -> dict:
    """Testing / HUD helper: run a transcript as if the microphone heard it."""
    return listener().process_transcript(transcript)
