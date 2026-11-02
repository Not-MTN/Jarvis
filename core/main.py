import os
import sys

# Ensure root C:\Jarvis is on sys.path
ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import time
from core.brain import JarvisBrainRouter
from core.voice import JarvisVoiceEngine

def main():
    print("\n========================================")
    print("       JARVIS AI OS - ONLINE           ")
    print("========================================\n")
    
    brain = JarvisBrainRouter()
    voice = JarvisVoiceEngine()
    
    voice.speak("Systems online and standing by.")
    
    print("\n[Controls]: Press ENTER to start speaking (5s capture), or type 'exit' to quit.\n")
    
    while True:
        user_input = input("Press [Enter] to talk (or type command): ").strip()
        if user_input.lower() in ["exit", "quit", "q"]:
            voice.speak("Shutting down core systems. Goodbye.")
            break
            
        if user_input:
            prompt_text = user_input
        else:
            prompt_text = voice.record_and_transcribe(duration=5)
            
        if not prompt_text:
            print("[!] No speech detected. Try again.")
            continue
            
        print(f"\n[User]: {prompt_text}")
        
        t0 = time.time()
        response = brain.route(prompt_text)
        latency = time.time() - t0
        
        print(f"[Jarvis] ({latency:.2f}s): {response}\n")
        voice.speak(response)

if __name__ == "__main__":
    main()
