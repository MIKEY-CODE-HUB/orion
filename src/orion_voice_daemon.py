#!/usr/bin/env python3
"""
ORION Voice Daemon — Continuous Conversational Listener & Voice State Machine
Features:
- Activation strictly through wake phrases: "Hello Orion" and "Yo Orion"
- Continuous multi-turn conversation session without repeating wake phrases
- Explicit standby exit ("we're done for now", "be quiet", "go to standby")
- Dynamic time-based greeting on session activation (Mac local time)
- Multilingual / Hinglish speech recognition (en-IN + en-US fallback)
- Acoustic feedback cancellation with self-deafen and interruption handling
- Zero unsolicited greetings on Mac wake or service restart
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
import subprocess

# Add scripts directory to path
SCRIPTS_DIR = Path.home() / ".openjarvis/scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from singleton import ensure_single_instance
import orion_core
import orion_session

# Ensure strictly one voice daemon runs
lock = ensure_single_instance("voice_daemon")

SAMPLE_RATE = 16000
CHUNK_DURATION = 0.1  # 100ms chunks for rapid 1-2s conversational responsiveness
CHUNK_SIZE = int(SAMPLE_RATE * CHUNK_DURATION)

recognizer = sr.Recognizer()

print("=" * 65, flush=True)
print(f"  ORION AUTONOMOUS VOICE SYSTEM ONLINE (PID: {os.getpid()})", flush=True)
print("  Wake Phrases: 'Hello Orion', 'Yo Orion', 'Hey Orion', 'Orion'", flush=True)
print("  Standby Phrases: 'We're done for now', 'Be quiet', 'Go to standby'", flush=True)
print("  Mode: Ultra-Low Latency Continuous Conversational Listener", flush=True)
print("=" * 65, flush=True)

def transcribe_pcm(pcm_bytes):
    """
    Multilingual speech recognition.
    Uses 'en-IN' to natively recognize Indian English, Hindi words, and Hinglish phonetics,
    with fallback to 'en-US'.
    """
    try:
        audio_data = sr.AudioData(pcm_bytes, SAMPLE_RATE, 2)
        try:
            text = recognizer.recognize_google(audio_data, language="en-IN").strip()
            if text:
                return text
        except Exception:
            pass
        return recognizer.recognize_google(audio_data, language="en-US").strip()
    except sr.UnknownValueError:
        return ""
    except Exception:
        return ""

def calibrate_ambient_noise(stream):
    """Calibrate dynamic acoustic room threshold."""
    print("Calibrating ambient acoustics...", flush=True)
    samples = []
    for _ in range(8):
        data, _ = stream.read(CHUNK_SIZE)
        samples.append(np.sqrt(np.mean(data**2)))
    amb = float(np.mean(samples))
    if amb < 0.0001:
        print("  [WARNING] CoreAudio ambient RMS is ~0.0. If speaking is not detected, ensure process is run in an interactive terminal session with macOS Microphone permissions.", flush=True)
        thresh = 0.005
    else:
        thresh = min(0.025, max(0.005, amb * 1.6))
    print(f"Calibration complete: Ambient={amb:.5f}, Trigger Threshold={thresh:.5f}", flush=True)
    return thresh

def interrupt_speech_if_needed():
    """Interrupt Orion TTS playback if user speaks while audio is playing."""
    try:
        subprocess.run(["pkill", "-f", "afplay"], check=False)
        subprocess.run(["pkill", "-f", "say"], check=False)
        orion_core.set_speaking_state(False)
    except Exception:
        pass

def main_loop():
    session = orion_session.session
    # Background service starts quietly in STANDBY; NO unsolicited greeting!
    session.state = orion_session.SessionState.STANDBY
    session.save()
    
    with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="float32", blocksize=CHUNK_SIZE) as stream:
        speech_thresh = calibrate_ambient_noise(stream)
        pre_buffer = deque(maxlen=4)  # ~400ms pre-speech buffer
        
        print("\n[ORION STATE: STANDBY] Listening for 'Hello Orion', 'Yo Orion', or 'Orion'...", flush=True)

        while True:
            try:
                # If Orion is currently speaking, do acoustic cancellation
                if orion_core.is_orion_speaking():
                    chunk, _ = stream.read(CHUNK_SIZE)
                    rms = np.sqrt(np.mean(chunk**2))
                    # Check for loud interruption (user speaking over Orion)
                    if rms > speech_thresh * 2.2:
                        print("  [INTERRUPT] User speech detected during playback. Halting speech.", flush=True)
                        interrupt_speech_if_needed()
                        pre_buffer.clear()
                    else:
                        time.sleep(0.05)
                        pre_buffer.clear()
                        continue

                chunk, _ = stream.read(CHUNK_SIZE)
                rms = np.sqrt(np.mean(chunk**2))

                # Check if speech energy exceeds threshold
                if rms > speech_thresh and not orion_core.is_orion_speaking():
                    # Speech began: collect utterance chunks
                    utterance = list(pre_buffer) + [chunk]
                    silent_chunks = 0
                    max_chunks = 70  # ~7.0 seconds max utterance

                    # Fast 300ms silence gap detection (3 chunks * 100ms)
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

                    # Transcribe captured audio
                    full_np = np.concatenate(utterance, axis=0)
                    pcm = (full_np.flatten() * 32767).clip(-32768, 32767).astype(np.int16).tobytes()
                    text = transcribe_pcm(pcm)

                    if text:
                        time_stamp = datetime.now().strftime("%H:%M:%S")
                        print(f"[{time_stamp}] Heard: '{text}' (State: {session.state})", flush=True)

                        # --- STATE MACHINE PROCESSING ---

                        # 1. STANDBY STATE: Wait for wake phrase only
                        if session.state == orion_session.SessionState.STANDBY:
                            is_wake, remainder = orion_session.is_wake_phrase(text)
                            if is_wake:
                                print(f"[{time_stamp}] [STATE CHANGE] STANDBY -> ACTIVE_CONVERSATION", flush=True)
                                greeting = session.activate()
                                
                                if remainder:
                                    # User combined wake phrase with command: "Hello Orion open VS Code"
                                    print(f"  Direct Execution with Wake: '{remainder}'", flush=True)
                                    reply = orion_core.handle_command(remainder)
                                    print(f"  Orion: {reply}", flush=True)
                                    orion_core.speak(reply)
                                else:
                                    # User spoke wake phrase alone: "Hello Orion"
                                    print(f"  Orion Greeting: {greeting}", flush=True)
                                    orion_core.speak(greeting)
                                
                                print("  [ACTIVE SESSION OPEN] Continuing continuous listening...", flush=True)
                            else:
                                # In standby: Ignore ordinary room chatter completely
                                pass

                        # 2. ACTIVE CONVERSATION STATE: Continuous listening
                        elif session.state == orion_session.SessionState.ACTIVE_CONVERSATION:
                            # Check for explicit Standby Directive
                            if orion_session.is_standby_command(text):
                                print(f"[{time_stamp}] [STATE CHANGE] ACTIVE_CONVERSATION -> STANDBY", flush=True)
                                ack = session.go_standby()
                                print(f"  Orion: {ack}", flush=True)
                                orion_core.speak(ack)
                                print("\n[ORION STATE: STANDBY] Listening for 'Hello Orion' or 'Yo Orion'...", flush=True)
                            
                            # Check if user repeated wake phrase ("Hello Orion") while already active
                            elif orion_session.is_wake_phrase(text)[0]:
                                _, remainder = orion_session.is_wake_phrase(text)
                                if remainder:
                                    reply = orion_core.handle_command(remainder)
                                    print(f"  Orion: {reply}", flush=True)
                                    orion_core.speak(reply)
                                else:
                                    orion_core.speak("Yes, Sir? I'm listening.")

                            # Regular conversational input or command execution (NO wake word needed!)
                            else:
                                print(f"  Processing Active Utterance: '{text}'", flush=True)
                                reply = orion_core.handle_command(text)
                                print(f"  Orion: {reply}", flush=True)
                                orion_core.speak(reply)
                                print("  [ACTIVE SESSION MAINTAINED] Standing by for next utterance...", flush=True)

                else:
                    pre_buffer.append(chunk)

            except Exception as e:
                time.sleep(0.5)

if __name__ == "__main__":
    main_loop()
