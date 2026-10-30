#!/usr/bin/env python3
"""
Orion Voice Enrollment Script
Calibrates Orion to Sir Mikey's unique voice frequency.
"""
import time
import sounddevice as sd
import numpy as np
from voice_biometrics import enroll_sir_voice
import orion_core

def main():
    print("=" * 55)
    print("  ORION VOICE BIOMETRICS - SIR ENROLLMENT")
    print("=" * 55)
    print("\nPlease prepare to speak into your Mac microphone for 5 seconds.")
    print("Say a sentence like:")
    print('  "Hello Orion, this is Sir Mikey. System online."\n')
    
    input("Press ENTER when you are ready to record...")
    
    sr = 16000
    duration = 5.0
    print("\n[RECORDING] Speak now...")
    recording = sd.rec(int(duration * sr), samplerate=sr, channels=1, dtype="float32")
    sd.wait()
    print("[DONE RECORDING] Analyzing your vocal acoustics...")
    
    ok, msg = enroll_sir_voice(recording, sr)
    print("\n" + msg)
    if ok:
        orion_core.speak("Voice calibration complete. Your vocal signature is registered, Sir.")
        print("\nOrion is now locked to your voice frequency.")
    else:
        print("\nPlease try running the script again in a quiet environment.")

if __name__ == "__main__":
    main()
