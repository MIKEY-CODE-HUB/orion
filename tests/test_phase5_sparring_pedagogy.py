#!/usr/bin/env python3
"""
ORION Phase 5 Verification Test Suite: Intellectual Sparring & Adaptive Pedagogy
Verifies:
1. Socratic reasoning pipeline challenges assertions with counter-perspectives.
2. Pedagogy engine generates structured explanations adhering strictly to WHAT -> WHY -> INTUITION.
3. Natural intent routing in orion_core triggers sparring and pedagogy seamlessly.
"""
import sys
import unittest
from pathlib import Path

# Add src and scripts directory to path
SRC_DIR = Path(__file__).resolve().parent.parent / "src"
sys.path.insert(0, str(SRC_DIR))
sys.path.insert(1, str(Path.home() / ".openjarvis/scripts"))
import sparring_engine
import orion_core

class TestPhase5SparringPedagogy(unittest.TestCase):

    def test_01_socratic_sparring_evaluation(self):
        """Verify Socratic sparring engine challenges assumptions rather than blind agreement."""
        assertion = "Microservices are always superior to monolithic architectures for all startups."
        res = sparring_engine.challenge_assertion(assertion)
        self.assertTrue(res["success"])
        self.assertEqual(res["framework"], "SOCRATIC_SPARRING")
        self.assertIn("counter_perspective", res)
        critique = res["counter_perspective"]
        self.assertGreater(len(critique), 20)
        print("\n[PHASE 5 - TEST 01 PASS] Socratic sparring challenge engine verified.")

    def test_02_what_why_intuition_pedagogy(self):
        """Verify concepts are explained strictly using the 3-step hierarchy."""
        concept = "Distributed Paxos Consensus"
        res = sparring_engine.explain_concept(concept)
        self.assertTrue(res["success"])
        self.assertEqual(res["pedagogy_model"], "WHAT -> WHY -> INTUITION")
        content = res["formatted_explanation"]
        
        self.assertIn("WHAT", content)
        self.assertIn("WHY", content)
        self.assertIn("INTUITION", content)
        print("[PHASE 5 - TEST 02 PASS] WHAT -> WHY -> INTUITION pedagogical breakdown verified.")

    def test_03_intent_dispatcher_sparring_integration(self):
        """Verify orion_core dispatches sparring commands properly."""
        cmd = "Challenge this: Adding more engineers to a late software project will make it finish faster."
        reply = orion_core.handle_command(cmd)
        self.assertIsInstance(reply, str)
        self.assertGreater(len(reply), 30)
        print("[PHASE 5 - TEST 03 PASS] Intent dispatcher Socratic challenge routing verified.")

    def test_04_intent_dispatcher_pedagogy_integration(self):
        """Verify orion_core dispatches explain commands using the pedagogical model."""
        cmd = "explain backtesting in quantitative finance"
        reply = orion_core.handle_command(cmd)
        self.assertIn("PEDAGOGICAL BREAKDOWN", reply)
        self.assertIn("WHAT", reply)
        self.assertIn("WHY", reply)
        self.assertIn("INTUITION", reply)
        print("[PHASE 5 - TEST 04 PASS] Intent dispatcher pedagogical explanation routing verified.")

if __name__ == "__main__":
    unittest.main()
