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
_add_cuda_paths()

import numpy as np
_orig_load = np.load
def _safe_load(*args, **kwargs):
    kwargs["allow_pickle"] = True
    return _orig_load(*args, **kwargs)
np.load = _safe_load

import sounddevice as sd
import soundfile as sf
from faster_whisper import WhisperModel
from kokoro_onnx import Kokoro
import edge_tts

AUDIO_DIR = r"C:\Jarvis\storage\audio"
os.makedirs(AUDIO_DIR, exist_ok=True)

class JarvisVoiceEngine:
    def __init__(self, whisper_size="small", device="cuda", compute_type="float16"):
        print(f"[Voice] Loading Faster-Whisper ({whisper_size}) on RTX 4060 GPU...")
        try:
            self.stt = WhisperModel(whisper_size, device=device, compute_type=compute_type)
        except Exception as e:
            print(f"[Voice Warning] CUDA STT failed ({e}), CPU fallback...")
            self.stt = WhisperModel(whisper_size, device="cpu", compute_type="int8")
            
        print("[Voice] Initializing TTS engines...")
        self.tts_kokoro = Kokoro(r"C:\Jarvis\core\kokoro-v0_19.onnx", r"C:\Jarvis\core\voices-v1.0.bin")

    def is_persian(self, text: str) -> bool:
        return bool(re.search(r"[\u0600-\u06FF]", text))

    def record_and_transcribe(self, duration: int = 5, sample_rate: int = 16000) -> str:
        print(f"[*] Listening for {duration} seconds... (SPEAK NOW)")
        audio_data = sd.rec(int(duration * sample_rate), samplerate=sample_rate, channels=1, dtype="float32")
        sd.wait()
        
        max_vol = float(np.max(np.abs(audio_data)))
        print(f"[*] Mic Input Level: {max_vol:.4f}")
        if max_vol < 0.01:
            print("[!] Warning: Audio volume extremely low. Check microphone gain/device.")
        
        temp_wav = os.path.join(AUDIO_DIR, "input_temp.wav")
        sf.write(temp_wav, audio_data, sample_rate)
        
        segments, info = self.stt.transcribe(
            temp_wav,
            beam_size=5,
            vad_filter=True,
            vad_parameters=dict(min_silence_duration_ms=500)
        )
        text = " ".join([s.text for s in segments]).strip()
        print(f"[*] Detected language: {info.language} (probability: {info.language_probability:.2f})")
        return text

    async def _speak_persian(self, text: str, voice="fa-IR-FaridNeural"):
        out_mp3 = os.path.join(AUDIO_DIR, "persian_out.mp3")
        communicate = edge_tts.Communicate(text, voice)
        await communicate.save(out_mp3)
        data, sr = sf.read(out_mp3)
        sd.play(data, sr)
        sd.wait()

    def speak(self, text: str):
        if not text:
            return
        print(f"[Jarvis Speaking]: {text}")
        if self.is_persian(text):
            asyncio.run(self._speak_persian(text))
        else:
            samples, sample_rate = self.tts_kokoro.create(text, voice="am_adam", speed=1.1, lang="en-us")
            sd.play(samples, sample_rate)
            sd.wait()

if __name__ == "__main__":
    v = JarvisVoiceEngine()
    res = v.record_and_transcribe(duration=4)
    print(f"Heard: '{res}'")
