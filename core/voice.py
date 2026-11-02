import os
import sys
import re
import site
import asyncio

def _add_cuda_paths():
    for base in site.getsitepackages():
        for sub in ["nvidia/cublas/bin", "nvidia/cudnn/bin"]:
            p = os.path.normpath(os.path.join(base, sub))
            if os.path.isdir(p):
                try:
                    os.add_dll_directory(p)
                    os.environ["PATH"] = p + os.pathsep + os.environ["PATH"]
                except Exception:
                    pass
try:
    _add_cuda_paths()
except Exception:
    pass

import numpy as np
_orig_load = np.load
def _safe_load(*args, **kwargs):
    kwargs["allow_pickle"] = True
    return _orig_load(*args, **kwargs)
np.load = _safe_load

# Optional imports with graceful fallback
try:
    import sounddevice as sd
    HAS_SOUNDDEVICE = True
except Exception as e:
    sd = None
    HAS_SOUNDDEVICE = False

try:
    import soundfile as sf
    HAS_SOUNDFILE = True
except Exception:
    sf = None
    HAS_SOUNDFILE = False

try:
    from faster_whisper import WhisperModel
    HAS_WHISPER = True
except Exception:
    WhisperModel = None
    HAS_WHISPER = False

try:
    from kokoro_onnx import Kokoro
    HAS_KOKORO = True
except Exception:
    Kokoro = None
    HAS_KOKORO = False

try:
    import edge_tts
    HAS_EDGE_TTS = True
except Exception:
    edge_tts = None
    HAS_EDGE_TTS = False

AUDIO_DIR = os.path.join(os.path.expanduser("~"), ".jarvis_audio") if os.name != "nt" else r"C:\Jarvis\storage\audio"
try:
    os.makedirs(AUDIO_DIR, exist_ok=True)
except Exception:
    AUDIO_DIR = os.path.join(os.path.dirname(__file__), "..", "storage", "audio")
    try:
        os.makedirs(AUDIO_DIR, exist_ok=True)
    except Exception:
        pass

class JarvisVoiceEngine:
    def __init__(self, whisper_size="small", device="cuda", compute_type="float16"):
        self.stt = None
        self.tts_kokoro = None
        self.available = False
        print(f"[Voice] Initializing voice engine...")
        # STT - Faster-Whisper with fallback
        if HAS_WHISPER and WhisperModel:
            print(f"[Voice] Loading Faster-Whisper ({whisper_size})...")
            try:
                # Try CUDA first, fallback to CPU
                try:
                    self.stt = WhisperModel(whisper_size, device=device, compute_type=compute_type)
                    print(f"[Voice] Whisper loaded on {device}")
                except Exception as e:
                    print(f"[Voice Warning] CUDA STT failed ({e}), CPU fallback...")
                    self.stt = WhisperModel(whisper_size, device="cpu", compute_type="int8")
                    print(f"[Voice] Whisper loaded on CPU")
            except Exception as e:
                print(f"[Voice] Whisper unavailable: {e} - Install: pip install faster-whisper")
                self.stt = None
        else:
            print(f"[Voice] faster-whisper not installed - STT disabled. Install: pip install faster-whisper")
        
        # TTS - Kokoro with fallback to edge-tts
        if HAS_KOKORO and Kokoro:
            kokoro_model = r"C:\Jarvis\core\kokoro-v0_19.onnx"
            kokoro_voices = r"C:\Jarvis\core\voices-v1.0.bin"
            # Also check relative paths
            alt_model = os.path.join(os.path.dirname(__file__), "kokoro-v0_19.onnx")
            alt_voices = os.path.join(os.path.dirname(__file__), "voices-v1.0.bin")
            if os.path.exists(alt_model):
                kokoro_model = alt_model
            if os.path.exists(alt_voices):
                kokoro_voices = alt_voices
            if os.path.exists(kokoro_model) and os.path.exists(kokoro_voices):
                try:
                    print("[Voice] Loading Kokoro TTS...")
                    self.tts_kokoro = Kokoro(kokoro_model, kokoro_voices)
                    print("[Voice] Kokoro loaded")
                except Exception as e:
                    print(f"[Voice] Kokoro failed: {e}, will use edge-tts fallback")
            else:
                print(f"[Voice] Kokoro model not found at {kokoro_model} - using edge-tts. Download from: https://huggingface.co/hexgrad/Kokoro-82M")
        else:
            if not HAS_KOKORO:
                print(f"[Voice] kokoro-onnx not installed - using edge-tts. Install: pip install kokoro-onnx")
        
        if not HAS_EDGE_TTS:
            print(f"[Voice] edge-tts not installed - TTS limited. Install: pip install edge-tts")
        
        self.available = bool(self.stt or self.tts_kokoro or HAS_EDGE_TTS)
        if self.available:
            print(f"[Voice] Engine ready - STT: {bool(self.stt)}, Kokoro: {bool(self.tts_kokoro)}, edge-tts: {HAS_EDGE_TTS}")

    def is_persian(self, text: str) -> bool:
        return bool(re.search(r"[\u0600-\u06FF]", text))

    def record_and_transcribe(self, duration: int = 5, sample_rate: int = 16000) -> str:
        if not HAS_SOUNDDEVICE or not sd:
            print("[!] sounddevice not installed - cannot record. Install: pip install sounddevice soundfile")
            return ""
        if not self.stt:
            print("[!] Whisper STT not available - cannot transcribe")
            return ""
        print(f"[*] Listening for {duration} seconds... (SPEAK NOW)")
        try:
            audio_data = sd.rec(int(duration * sample_rate), samplerate=sample_rate, channels=1, dtype="float32")
            sd.wait()
            
            max_vol = float(np.max(np.abs(audio_data)))
            print(f"[*] Mic Input Level: {max_vol:.4f}")
            if max_vol < 0.01:
                print("[!] Warning: Audio volume extremely low. Check microphone gain/device.")
            
            temp_wav = os.path.join(AUDIO_DIR, "input_temp.wav")
            if HAS_SOUNDFILE and sf:
                sf.write(temp_wav, audio_data, sample_rate)
            else:
                # Fallback via scipy if needed
                import wave
                with wave.open(temp_wav, 'wb') as wf:
                    wf.setnchannels(1)
                    wf.setsampwidth(2)
                    wf.setframerate(sample_rate)
                    wf.writeframes((audio_data * 32767).astype(np.int16).tobytes())
            
            segments, info = self.stt.transcribe(
                temp_wav,
                beam_size=5,
                vad_filter=True,
                vad_parameters=dict(min_silence_duration_ms=500)
            )
            text = " ".join([s.text for s in segments]).strip()
            print(f"[*] Detected language: {info.language} (probability: {info.language_probability:.2f})")
            return text
        except Exception as e:
            print(f"[!] Recording/transcription failed: {e}")
            return ""

    async def _speak_persian(self, text: str, voice="fa-IR-FaridNeural"):
        if not HAS_EDGE_TTS or not edge_tts:
            print(f"[!] edge-tts not available for Persian TTS")
            return
        out_mp3 = os.path.join(AUDIO_DIR, "persian_out.mp3")
        try:
            communicate = edge_tts.Communicate(text, voice)
            await communicate.save(out_mp3)
            if HAS_SOUNDFILE and sf and HAS_SOUNDDEVICE and sd:
                data, sr = sf.read(out_mp3)
                sd.play(data, sr)
                sd.wait()
            else:
                # Fallback: try pygame or system player
                try:
                    import pygame
                    pygame.mixer.init()
                    pygame.mixer.music.load(out_mp3)
                    pygame.mixer.music.play()
                    while pygame.mixer.music.get_busy():
                        pygame.time.wait(100)
                except Exception:
                    os.startfile(out_mp3) if os.name == "nt" else print(f"[TTS] Saved to {out_mp3}")
        except Exception as e:
            print(f"[!] Persian TTS failed: {e}")

    async def _speak_edge(self, text: str, voice="en-GB-RyanNeural"):
        if not HAS_EDGE_TTS or not edge_tts:
            return False
        out_mp3 = os.path.join(AUDIO_DIR, "edge_out.mp3")
        try:
            communicate = edge_tts.Communicate(text, voice)
            await communicate.save(out_mp3)
            if HAS_SOUNDFILE and sf and HAS_SOUNDDEVICE and sd:
                data, sr = sf.read(out_mp3)
                sd.play(data, sr)
                sd.wait()
            else:
                try:
                    import pygame
                    pygame.mixer.init()
                    pygame.mixer.music.load(out_mp3)
                    pygame.mixer.music.play()
                    while pygame.mixer.music.get_busy():
                        pygame.time.wait(100)
                except Exception:
                    if os.name == "nt":
                        os.startfile(out_mp3)
            return True
        except Exception as e:
            print(f"[!] edge-tts failed: {e}")
            return False

    def speak(self, text: str):
        if not text:
            return
        print(f"[Jarvis Speaking]: {text}")
        # Try Kokoro first for English, edge-tts for Persian or as fallback
        if self.is_persian(text):
            try:
                asyncio.run(self._speak_persian(text))
                return
            except Exception as e:
                print(f"[!] Persian speak failed: {e}")
        else:
            if self.tts_kokoro:
                try:
                    samples, sample_rate = self.tts_kokoro.create(text, voice="am_adam", speed=1.1, lang="en-us")
                    if HAS_SOUNDDEVICE and sd:
                        sd.play(samples, sample_rate)
                        sd.wait()
                        return
                except Exception as e:
                    print(f"[!] Kokoro TTS failed: {e}, falling back to edge-tts")
            # Fallback to edge-tts
            try:
                asyncio.run(self._speak_edge(text))
                return
            except Exception as e:
                print(f"[!] All TTS failed: {e}")

if __name__ == "__main__":
    v = JarvisVoiceEngine()
    res = v.record_and_transcribe(duration=4)
    print(f"Heard: '{res}'")
    if res:
        v.speak(f"You said: {res}")

INSTALL_NOTES = """
=== VOICE INSTALLATION ===
For full voice features, install:

1. Core voice (required for wake word):
   pip install faster-whisper sounddevice soundfile

2. Edge TTS (online, high quality, no GPU needed):
   pip install edge-tts pygame

3. Kokoro (offline, local, optional - needs model files):
   pip install kokoro-onnx
   Download models: https://huggingface.co/hexgrad/Kokoro-82M
   Place kokoro-v0_19.onnx and voices-v1.0.bin in C:\Jarvis\core\

4. For GPU acceleration (optional):
   pip install nvidia-cublas-cu12 nvidia-cudnn-cu12

Test: python -c "from core.wake_word import status; print(status())"
"""
