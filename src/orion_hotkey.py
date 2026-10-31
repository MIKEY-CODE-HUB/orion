#!/usr/bin/env python3
"""
ORION Global Keyboard Hotkey Controller (Tab + O)
Monitors asynchronous keyboard state on macOS via CoreGraphics / ApplicationServices.
Toggles ORION between Sign On (ACTIVE_CONVERSATION) and Sign Off (STANDBY).
"""
import sys
import time
import threading
import ctypes
import argparse
from pathlib import Path

# Add scripts and src to path
for p in ["/Users/mikey/orion/src", "/Users/mikey/.openjarvis/scripts"]:
    if p not in sys.path:
        sys.path.insert(0, p)

import orion_session
import orion_core

# macOS CoreGraphics / ApplicationServices
try:
    _app_services = ctypes.cdll.LoadLibrary("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
    _CGEventSourceKeyState = _app_services.CGEventSourceKeyState
    _CGEventSourceKeyState.argtypes = [ctypes.c_int32, ctypes.c_uint16]
    _CGEventSourceKeyState.restype = ctypes.c_bool
    COREGRAPHICS_AVAILABLE = True
except Exception:
    COREGRAPHICS_AVAILABLE = False

# macOS Virtual Keycodes (from HIToolbox/Events.h)
KEY_TAB = 48  # 0x30
KEY_O = 31    # 0x1F

def is_key_down(key_code):
    """Check if a specific physical key is currently depressed anywhere in the session."""
    if not COREGRAPHICS_AVAILABLE:
        return False
    # Check Session state (0) and HID Hardware state (1)
    return bool(_CGEventSourceKeyState(0, key_code) or _CGEventSourceKeyState(1, key_code))

def is_tab_o_hotkey_pressed():
    """Returns True if Tab and O are pressed simultaneously."""
    return is_key_down(KEY_TAB) and is_key_down(KEY_O)

def toggle_orion_sign_on_off(source="HOTKEY"):
    """
    Toggle ORION's state between ACTIVE_CONVERSATION and STANDBY.
    Provides immediate voice and console feedback.
    """
    session = orion_session.session
    session.load()

    if session.state == orion_session.SessionState.ACTIVE_CONVERSATION:
        # Currently active -> SIGN OFF
        print(f"\n[{source}: TAB+O] SIGN OFF triggered -> Entering STANDBY", flush=True)
        orion_core.interrupt_speech()
        ack = session.go_standby()
        print(f"  Orion: {ack}", flush=True)
        threading.Thread(target=orion_core.speak, args=(ack,), daemon=True).start()
        print("[ORION STATE: STANDBY] Listening for 'Hello Orion' or press Tab+O to sign on...\n", flush=True)
        return "STANDBY"
    else:
        # Currently standby/other -> SIGN ON
        print(f"\n[{source}: TAB+O] SIGN ON triggered -> Entering ACTIVE_CONVERSATION", flush=True)
        orion_core.interrupt_speech()
        greeting = session.activate()
        print(f"  Orion: {greeting}", flush=True)
        threading.Thread(target=orion_core.speak, args=(greeting,), daemon=True).start()
        print("[ACTIVE SESSION OPEN] Continuous conversation active. Say 'sign off' or press Tab+O to sleep...\n", flush=True)
        return "ACTIVE_CONVERSATION"

def force_sign_on(source="CLI"):
    """Explicitly activate ORION into ACTIVE_CONVERSATION."""
    session = orion_session.session
    session.load()
    orion_core.interrupt_speech()
    greeting = session.activate()
    print(f"[{source}] ORION Signed On -> ACTIVE_CONVERSATION", flush=True)
    print(f"  Orion: {greeting}", flush=True)
    threading.Thread(target=orion_core.speak, args=(greeting,), daemon=True).start()
    return "ACTIVE_CONVERSATION"

def force_sign_off(source="CLI"):
    """Explicitly put ORION into STANDBY."""
    session = orion_session.session
    session.load()
    orion_core.interrupt_speech()
    ack = session.go_standby()
    print(f"[{source}] ORION Signed Off -> STANDBY", flush=True)
    print(f"  Orion: {ack}", flush=True)
    threading.Thread(target=orion_core.speak, args=(ack,), daemon=True).start()
    return "STANDBY"

class HotkeyListener(threading.Thread):
    """
    Continuous background monitor for Tab + O hotkey combination.
    Ultra-lightweight: ~25ms polling consumes <0.05% CPU.
    """
    def __init__(self, callback=None, poll_interval=0.025):
        super().__init__(daemon=True, name="OrionHotkeyListener")
        self.callback = callback or toggle_orion_sign_on_off
        self.poll_interval = poll_interval
        self.running = True
        self._keys_were_down = False
        self._last_trigger_time = 0.0

    def run(self):
        while self.running:
            try:
                tab_down = is_key_down(KEY_TAB)
                o_down = is_key_down(KEY_O)
                both_down = tab_down and o_down
                now = time.time()

                if both_down:
                    # Debounce: only fire once per press combination and require >0.8s cooldown
                    if not self._keys_were_down and (now - self._last_trigger_time > 0.8):
                        self._keys_were_down = True
                        self._last_trigger_time = now
                        try:
                            self.callback(source="HOTKEY")
                        except Exception as e:
                            print(f"Error in hotkey callback: {e}", flush=True)
                else:
                    # Reset latch once keys are released
                    if not (tab_down and o_down):
                        self._keys_were_down = False

                time.sleep(self.poll_interval)
            except Exception:
                time.sleep(0.1)

    def stop(self):
        self.running = False

_global_hotkey_listener = None

def start_hotkey_monitor():
    """Start global hotkey monitor thread if not already running."""
    global _global_hotkey_listener
    if _global_hotkey_listener is None or not _global_hotkey_listener.is_alive():
        _global_hotkey_listener = HotkeyListener()
        _global_hotkey_listener.start()
        print("  [HOTKEY CONTROLLER] Tab + O shortcut active (Global Sign On / Off)", flush=True)
    return _global_hotkey_listener

def main():
    parser = argparse.ArgumentParser(description="ORION Sign On / Sign Off Hotkey & Command Controller")
    parser.add_argument("--toggle", action="store_true", help="Toggle between Sign On and Sign Off")
    parser.add_argument("--on", action="store_true", help="Sign On (activate conversation)")
    parser.add_argument("--off", action="store_true", help="Sign Off (enter standby)")
    parser.add_argument("--status", action="store_true", help="Print current status")
    parser.add_argument("--listen", action="store_true", help="Run standalone Tab+O hotkey listener loop")

    args = parser.parse_args()

    if args.toggle:
        toggle_orion_sign_on_off(source="CLI")
    elif args.on:
        force_sign_on(source="CLI")
    elif args.off:
        force_sign_off(source="CLI")
    elif args.status:
        session = orion_session.session
        session.load()
        print(f"ORION Session State: {session.state}")
    elif args.listen:
        print("=================================================================")
        print("  ORION TAB + O HOTKEY LISTENER ACTIVE")
        print("  Press Tab + O anywhere in macOS to Toggle Sign On / Sign Off")
        print("  Press Ctrl+C to terminate listener")
        print("=================================================================")
        listener = HotkeyListener()
        listener.start()
        try:
            while True:
                time.sleep(1.0)
        except KeyboardInterrupt:
            print("\nHotkey listener stopped.")
    else:
        # Default: toggle
        toggle_orion_sign_on_off(source="CLI")

if __name__ == "__main__":
    main()
