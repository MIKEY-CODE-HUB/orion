#!/usr/bin/env python3
"""
Unit tests for Voice Standby/Wake Detection, Speech Normalization,
and Tab + O Hotkey Sign-On/Sign-Off State Machine.
"""
import unittest
import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent.parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import orion_session
import orion_hotkey
import orion_core

class TestVoiceStandbyAndHotkey(unittest.TestCase):

    def test_01_speech_normalization(self):
        """Verify contractions and colloquialisms are normalized cleanly."""
        self.assertEqual(orion_session.normalize_speech("we're done"), "we are done")
        self.assertEqual(orion_session.normalize_speech("were done"), "we are done")
        self.assertEqual(orion_session.normalize_speech("i'm done"), "i am done")
        self.assertEqual(orion_session.normalize_speech("that's all"), "that is all")

    def test_02_standby_command_recognition(self):
        """Verify all sign-off and standby commands are detected."""
        phrases = [
            "we're done",
            "were done",
            "we are done",
            "sign off",
            "sign-off",
            "signing off",
            "Orion sign off",
            "sign off Orion",
            "we're done and sign off",
            "Orion we're done",
            "we are done for now",
            "done for now",
            "shut down",
            "stand down",
            "go to sleep",
            "sleep now",
            "good night",
            "goodnight",
            "bye orion",
            "bas aaj ke liye itna hi",
            "alvida"
        ]
        for p in phrases:
            self.assertTrue(
                orion_session.is_standby_command(p),
                f"Failed to recognize standby phrase: {p!r}"
            )

    def test_03_wake_phrase_recognition(self):
        """Verify all wake and sign-on phrases are detected."""
        wake_cases = [
            ("hello orion", True, ""),
            ("hey orion", True, ""),
            ("yo orion", True, ""),
            ("orion", True, ""),
            ("wake up orion", True, ""),
            ("wake up", True, ""),
            ("sign on", True, ""),
            ("orion sign on", True, ""),
            ("start listening", True, ""),
            ("activate orion", True, ""),
            ("hello orion open vs code", True, "open vs code")
        ]
        for phrase, expected_wake, expected_rem in wake_cases:
            is_w, rem = orion_session.is_wake_phrase(phrase)
            self.assertTrue(is_w, f"Failed wake detection for: {phrase!r}")
            if expected_rem:
                self.assertIn(expected_rem, rem)

    def test_04_hotkey_toggle_state_machine(self):
        """Verify hotkey toggle cycles between STANDBY and ACTIVE_CONVERSATION."""
        session = orion_session.session
        
        # 1. Force standby
        session.state = orion_session.SessionState.STANDBY
        session.save()
        self.assertEqual(session.state, orion_session.SessionState.STANDBY)

        # 2. Toggle -> Should become ACTIVE_CONVERSATION (Sign On)
        new_state = orion_hotkey.toggle_orion_sign_on_off(source="TEST")
        self.assertEqual(new_state, orion_session.SessionState.ACTIVE_CONVERSATION)
        self.assertEqual(session.state, orion_session.SessionState.ACTIVE_CONVERSATION)

        # 3. Toggle -> Should become STANDBY (Sign Off)
        next_state = orion_hotkey.toggle_orion_sign_on_off(source="TEST")
        self.assertEqual(next_state, orion_session.SessionState.STANDBY)
        self.assertEqual(session.state, orion_session.SessionState.STANDBY)

    def test_05_interrupt_speech(self):
        """Verify interrupt_speech executes cleanly without exception."""
        try:
            orion_core.interrupt_speech()
            success = True
        except Exception:
            success = False
        self.assertTrue(success)

if __name__ == "__main__":
    unittest.main()
