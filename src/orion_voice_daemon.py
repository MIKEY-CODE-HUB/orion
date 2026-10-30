#!/usr/bin/env python3
"""
Orion Ambient Voice Assistant
Continuous single-stream listener with dynamic ambient noise calibration,
pre-speech buffer, and acoustic feedback cancellation.
"""
import os
import sys
import time
from datetime import datetime
from collections import deque
from pathlib import Path
import sounddevice as sd
import numpy as np
import speech_recognition as sr

# Add scripts directory to path
sys.path.insert(0, str(Path(__file__).parent))
from singleton import ensure_single_instance
import orion_core

# Ensure single instance lock
lock = ensure_single_instance("voice_daemon")

SAMPLE_RATE = 16000
CHUNK_DURATION = 0.4  # seconds
CHUNK_SIZE = int(SAMPLE_RATE * CHUNK_DURATION)

recognizer = sr.Recognizer()

print("=" * 60, flush=True)
print(f"  ORION VOICE ASSISTANT ONLINE (PID: {os.getpid()})", flush=True)
print("  Listening for: 'Hello Orion', 'Hey Orion', 'Orion', 'Jarvis'", flush=True)
print("=" * 60, flush=True)

def transcribe_pcm(pcm_bytes):
    try:
        audio_data = sr.AudioData(pcm_bytes, SAMPLE_RATE, 2)
        return recognizer.recognize_google(audio_data).strip()
    except sr.UnknownValueError:
        return ""
    except Exception as e:
        return ""

def calibrate_ambient_noise(stream):
    print("Calibrating ambient acoustics...", flush=True)
    samples = []
    for _ in range(3):
        data, _ = stream.read(CHUNK_SIZE)
        samples.append(np.sqrt(np.mean(data**2)))
    amb = float(np.mean(samples))
    thresh = max(0.015, amb * 1.6)
    print(f"Calibration complete: Ambient={amb:.5f}, Trigger Threshold={thresh:.5f}", flush=True)
    return thresh

def process_command(text):
    lower = text.lower()
    wake_triggers = ["hello orion", "hey orion", "hi orion", "yo orion", "orion", "jarvis"]
    
    # Check if triggered
    triggered = any(wt in lower for wt in wake_triggers)
    if not triggered:
        return False, None

    # Strip wake word to extract command
    cmd = lower
    for wt in wake_triggers:
        if wt in cmd:
            cmd = cmd.split(wt, 1)[-1].strip(" ,.?!")

    return True, cmd

def main_loop():
    with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="float32", blocksize=CHUNK_SIZE) as stream:
        speech_thresh = calibrate_ambient_noise(stream)
        pre_buffer = deque(maxlen=3)  # Store ~1.2s pre-speech buffer
        
        print("\nOrion is actively listening on Mac microphone. Speak to Orion anytime, Sir...", flush=True)

        while True:
            try:
                # If Orion is speaking, ignore mic and wait
                if orion_core.is_orion_speaking():
                    time.sleep(0.3)
                    pre_buffer.clear()
                    continue

                chunk, _ = stream.read(CHUNK_SIZE)
                rms = np.sqrt(np.mean(chunk**2))

                # Check if voice speech detected
                if rms > speech_thresh and not orion_core.is_orion_speaking():
                    # Speech started: gather utterance chunks
                    utterance = list(pre_buffer) + [chunk]
                    silent_chunks = 0
                    max_chunks = 18  # ~7 seconds max

                    while silent_chunks < 3 and len(utterance) < max_chunks:
                        if orion_core.is_orion_speaking():
                            utterance = []
                            break
                        next_chunk, _ = stream.read(CHUNK_SIZE)
                        utterance.append(next_chunk)
                        nxt_rms = np.sqrt(np.mean(next_chunk**2))
                        if nxt_rms < speech_thresh:
                            silent_chunks += 1
                        else:
                            silent_chunks = 0

                    pre_buffer.clear()

                    if not utterance:
                        continue

                    # Transcribe utterance
                    full_np = np.concatenate(utterance, axis=0)
                    pcm = (full_np.flatten() * 32767).clip(-32768, 32767).astype(np.int16).tobytes()
                    text = transcribe_pcm(pcm)

                    if text:
                        print(f"[{datetime.now().strftime('%H:%M:%S')}] Heard: '{text}'", flush=True)
                        is_wake, cmd = process_command(text)

                        if is_wake:
                            if not cmd:
                                # Sir said "Hello Orion" alone
                                print("  Acknowledging Sir...", flush=True)
                                orion_core.speak("Yes, Sir?")
                                
                                # Listen for Sir's command from the same stream
                                cmd_chunks = []
                                s_count = 0
                                for _ in range(15):
                                    c, _ = stream.read(CHUNK_SIZE)
                                    cmd_chunks.append(c)
                                    if np.sqrt(np.mean(c**2)) < speech_thresh:
                                        s_count += 1
                                    else:
                                        s_count = 0
                                    if s_count >= 3 and len(cmd_chunks) > 4:
                                        break
                                
                                cmd_np = np.concatenate(cmd_chunks, axis=0)
                                cmd_pcm = (cmd_np.flatten() * 32767).clip(-32768, 32767).astype(np.int16).tobytes()
                                cmd = transcribe_pcm(cmd_pcm)

                            if cmd:
                                print(f"  Executing Command: '{cmd}'", flush=True)
                                reply = orion_core.handle_command(cmd)
                                print(f"  Orion: {reply}", flush=True)
                                orion_core.speak(reply)
                            else:
                                orion_core.speak("I am standing by, Sir.")

                else:
                    pre_buffer.append(chunk)

            except Exception as e:
                time.sleep(0.5)

if __name__ == "__main__":
    main_loop()
