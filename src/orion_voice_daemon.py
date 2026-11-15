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
import orion_hotkey
try:
    import language_intelligence
except ImportError:
    language_intelligence = None

# Ensure strictly one voice daemon runs
lock = ensure_single_instance("voice_daemon")

SAMPLE_RATE = 16000
CHUNK_DURATION = 0.08  # 80ms chunks for rapid sub-second conversational responsiveness
CHUNK_SIZE = int(SAMPLE_RATE * CHUNK_DURATION)

recognizer = sr.Recognizer()
recognizer.operation_timeout = 2.0

print("=" * 65, flush=True)
print(f"  ORION AUTONOMOUS VOICE SYSTEM ONLINE (PID: {os.getpid()})", flush=True)
print("  Wake Controls: Voice ('Hello Orion', 'Yoo Orion', 'Yo Orion', 'Sign on') | Keyboard (Tab + O)", flush=True)
print("  Standby Controls: Voice ('We\\'re done for today', 'Sign off', 'Shut down') | Keyboard (Tab + O)", flush=True)
print("  Mode: Ultra-Low Latency Continuous Voice + Hotkey State Machine", flush=True)
print("=" * 65, flush=True)

def transcribe_pcm(pcm_bytes, language=None):
    """
    Multilingual speech recognition.
    Uses requested language, or queries active language policy preference (e.g. 'en-IN', 'hi-IN', 'es-ES', 'fr-FR', 'de-DE', 'ja-JP', 'ta-IN'),
    with robust cascading fallback to 'en-IN' and 'en-US'.
    """
    primary_lang = language
    if not primary_lang and language_intelligence:
        try:
            prefs = language_intelligence.language_policy.get_preferences()
            primary_lang = prefs.voice_language or "en-IN"
        except Exception:
            primary_lang = "en-IN"
    if not primary_lang:
        primary_lang = "en-IN"

    try:
        audio_data = sr.AudioData(pcm_bytes, SAMPLE_RATE, 2)
        try:
            text = recognizer.recognize_google(audio_data, language=primary_lang).strip()
            if text:
                return text
        except Exception:
            pass

        if primary_lang != "en-IN":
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
    for _ in range(10):
        data, _ = stream.read(CHUNK_SIZE)
        samples.append(np.sqrt(np.mean(data**2)))
    amb = float(np.mean(samples))
    if amb < 0.0001:
        print("  [WARNING] CoreAudio ambient RMS is ~0.0. If speaking is not detected, ensure process is run in an interactive terminal session with macOS Microphone permissions.", flush=True)
        thresh = 0.004
    else:
        thresh = min(0.016, max(0.003, amb * 1.25))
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
    
    # Start global Tab + O keyboard hotkey monitor in background thread
    orion_hotkey.start_hotkey_monitor()
    
    with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="float32", blocksize=CHUNK_SIZE) as stream:
        speech_thresh = calibrate_ambient_noise(stream)
        pre_buffer = deque(maxlen=4)  # ~320ms pre-speech buffer
        idle_chunks = 0
        zero_audio_chunks = 0
        
        print("\n[ORION STATE: STANDBY] Listening for 'Hello Orion', 'Sign On', or press Tab+O to wake...", flush=True)

        while True:
            try:
                # Reload session state in case keyboard Tab+O hotkey or CLI toggled it
                session.load()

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
                        time.sleep(0.04)
                        pre_buffer.clear()
                        continue

                chunk, _ = stream.read(CHUNK_SIZE)
                rms = np.sqrt(np.mean(chunk**2))

                # Track persistent zero-audio symptom caused by macOS TCC background restrictions
                if rms < 0.00005:
                    zero_audio_chunks += 1
                    if zero_audio_chunks == 150:  # ~12 seconds of pure zero audio
                        if session.state == orion_session.SessionState.ACTIVE_CONVERSATION:
                            print("  [AUDIO DIAGNOSTIC] CoreAudio is feeding zero amplitude (RMS: 0.0).", flush=True)
                            print("  macOS TCC privacy policy denies microphone access to headless launchd services.", flush=True)
                            print("  To restore voice hearing, launch interactively in a Terminal window.", flush=True)
                        zero_audio_chunks = 0
                else:
                    zero_audio_chunks = 0

                # Background adaptation: gently track quiet ambient levels
                if rms < speech_thresh and rms >= 0.00005:
                    idle_chunks += 1
                    if idle_chunks > 120:  # ~10 seconds of quiet
                        idle_chunks = 0
                        target_thresh = min(0.016, max(0.003, rms * 1.25))
                        speech_thresh = speech_thresh * 0.8 + target_thresh * 0.2

                # Check if speech energy exceeds threshold
                if rms > speech_thresh and not orion_core.is_orion_speaking():
                    idle_chunks = 0
                    # Speech began: collect utterance chunks
                    utterance = list(pre_buffer) + [chunk]
                    silent_chunks = 0
                    max_chunks = 80  # ~6.4 seconds max utterance

                    # Fast 160ms silence gap detection (2 chunks * 80ms)
                    while silent_chunks < 2 and len(utterance) < max_chunks:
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
                    t_audio_captured = time.time()
                    full_np = np.concatenate(utterance, axis=0)
                    pcm = (full_np.flatten() * 32767).clip(-32768, 32767).astype(np.int16).tobytes()
                    text = transcribe_pcm(pcm)
                    latency_ms = int((time.time() - t_audio_captured) * 1000)

                    if text:
                        time_stamp = datetime.now().strftime("%H:%M:%S")
                        print(f"[{time_stamp}] Heard: '{text}' (State: {session.state}, STT Latency: {latency_ms}ms)", flush=True)

                        # --- STATE MACHINE PROCESSING ---

                        # 1. STANDBY STATE: Wait for wake phrase or hotkey
                        if session.state == orion_session.SessionState.STANDBY:
                            # A. Did user speak a standby command while already in standby?
                            if orion_session.is_standby_command(text):
                                print(f"[{time_stamp}] [STANDBY] Already standing by.", flush=True)
                                ack = "I am already on standby, Sir."
                                print(f"  Orion: {ack}", flush=True)
                                orion_core.speak(ack)
                                continue

                            # B. Check for wake phrase ("Hello Orion", "Sign On", "Wake up")
                            is_wake, remainder = orion_session.is_wake_phrase(text)
                            if is_wake:
                                # Did they say "Orion sign off" or "Orion shut down"?
                                if remainder and orion_session.is_standby_command(remainder):
                                    print(f"[{time_stamp}] [STANDBY] Received sign-off directive with wake prefix.", flush=True)
                                    ack = "I am already on standby, Sir."
                                    print(f"  Orion: {ack}", flush=True)
                                    orion_core.speak(ack)
                                    continue

                                print(f"[{time_stamp}] [STATE CHANGE] STANDBY -> ACTIVE_CONVERSATION", flush=True)
                                greeting = session.activate()
                                
                                if remainder:
                                    print(f"  Direct Execution with Wake: '{remainder}'", flush=True)
                                    reply = orion_core.handle_command(remainder)
                                    print(f"  Orion: {reply}", flush=True)
                                    orion_core.speak(reply)
                                else:
                                    print(f"  Orion Greeting: {greeting}", flush=True)
                                    orion_core.speak(greeting)
                                
                                print("  [ACTIVE SESSION OPEN] Continuous conversation active. Say 'we're done' or press Tab+O to sign off...", flush=True)
                            else:
                                # In standby: Ignore ordinary room chatter completely
                                pass

                        # 2. ACTIVE CONVERSATION STATE: Continuous listening
                        elif session.state == orion_session.SessionState.ACTIVE_CONVERSATION:
                            # A. Check for explicit Standby Directive ("we're done", "sign off", "shut down", etc.)
                            if orion_session.is_standby_command(text):
                                print(f"[{time_stamp}] [STATE CHANGE] ACTIVE_CONVERSATION -> STANDBY", flush=True)
                                interrupt_speech_if_needed()
                                ack = session.go_standby()
                                print(f"  Orion: {ack}", flush=True)
                                orion_core.speak(ack)
                                print("\n[ORION STATE: STANDBY] Listening for 'Hello Orion', 'Sign On', or press Tab+O to wake...", flush=True)
                                continue

                            # B. Check if user repeated wake phrase ("Hello Orion" or "Orion sign off")
                            is_wake, remainder = orion_session.is_wake_phrase(text)
                            if is_wake:
                                if remainder and orion_session.is_standby_command(remainder):
                                    print(f"[{time_stamp}] [STATE CHANGE] ACTIVE_CONVERSATION -> STANDBY", flush=True)
                                    interrupt_speech_if_needed()
                                    ack = session.go_standby()
                                    print(f"  Orion: {ack}", flush=True)
                                    orion_core.speak(ack)
                                    print("\n[ORION STATE: STANDBY] Listening for 'Hello Orion', 'Sign On', or press Tab+O to wake...", flush=True)
                                    continue
                                elif remainder:
                                    reply = orion_core.handle_command(remainder)
                                    print(f"  Orion: {reply}", flush=True)
                                    orion_core.speak(reply)
                                else:
                                    orion_core.speak("Yes, Sir? I'm listening.")

                            # C. Regular conversational input or command execution (NO wake word needed!)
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
