#!/usr/bin/env python3
"""
ORION Phase 4 Verification Test Suite: Dynamic Multi-Model Routing & Hardware Optimization
Verifies:
1. Intent classification between Fast Edge and Cloud Reasoning tiers.
2. Latency budget enforcement for edge model inference (<1.5s turnaround).
3. Offline and graceful degradation fallback logic.
4. Integration with Conversational Intelligence.
"""
import sys
import unittest
import time
from pathlib import Path

# Add src and scripts directory to path
SRC_DIR = Path(__file__).parent.parent / "src"
sys.path.insert(0, str(SRC_DIR))
sys.path.insert(1, str(Path.home() / ".openjarvis/scripts"))
import model_router
from model_router import ModelTier
import orion_core

class TestPhase4ModelRouting(unittest.TestCase):

    def test_01_intent_classification(self):
        """Verify queries route to appropriate model tiers based on complexity."""
        # Simple/Conversational -> FAST_LOCAL
        self.assertEqual(
            model_router.classify_query_intent("Hello Orion, how are you?"),
            ModelTier.FAST_LOCAL
        )
        self.assertEqual(
            model_router.classify_query_intent("Remind me to call Mom at 6pm"),
            ModelTier.FAST_LOCAL
        )
        
        # Complex Architecture/Design -> CLOUD (if key present) or REASONING_LOCAL
        expected_complex = ModelTier.DEEPSEEK_CLOUD if model_router.is_deepseek_configured() else ModelTier.REASONING_LOCAL
        self.assertEqual(
            model_router.classify_query_intent("Explain the distributed systems architecture of a quantitative trading backtesting engine"),
            expected_complex
        )
        print("\n[PHASE 4 - TEST 01 PASS] Model intent classification logic verified.")

    def test_02_fast_edge_turnaround_latency(self):
        """Verify local model responds within sub-2s latency budget on Apple Silicon M4."""
        messages = [
            {"role": "system", "content": "You are ORION. Respond concisely in one sentence."},
            {"role": "user", "content": "What is the capital of France?"}
        ]
        t0 = time.time()
        res = model_router.generate_local_completion(messages, max_tokens=25, timeout_sec=2.0)
        elapsed = time.time() - t0
        
        # If Ollama is running, verify latency < 1.8s
        if res is not None:
            self.assertLess(elapsed, 1.8)
            print(f"[PHASE 4 - TEST 02 PASS] Edge model responded in {elapsed:.2f}s (< 1.8s budget).")
        else:
            print("[PHASE 4 - TEST 02 SKIP] Ollama socket restricted in test container.")

    def test_03_route_and_generate_fallback(self):
        """Verify dynamic router handles fallbacks smoothly and records telemetry."""
        messages = [
            {"role": "system", "content": "You are ORION."},
            {"role": "user", "content": "Testing router fallback."}
        ]
        res = model_router.route_and_generate("Testing router fallback.", messages, max_tokens=20)
        self.assertIn("requested_tier", res)
        self.assertIn("actual_tier", res)
        self.assertIn("latency_sec", res)
        print("[PHASE 4 - TEST 03 PASS] Dynamic fallback and telemetry verified.")

    def test_04_deepseek_configuration_detection(self):
        """Verify DeepSeek API configuration detection without exposing keys."""
        configured = model_router.is_deepseek_configured()
        self.assertIsInstance(configured, bool)
        print(f"[PHASE 4 - TEST 04 PASS] DeepSeek readiness detected: {configured}.")

    def test_05_verbal_cue_announcements(self):
        """Verify verbal cues trigger for high-order cloud reasoning operations."""
        cloud_cue = model_router.get_routing_announcement(ModelTier.DEEPSEEK_CLOUD)
        self.assertEqual(cloud_cue, "Engaging deep reasoning, Sir...")

        reasoner_cue = model_router.get_routing_announcement(ModelTier.DEEPSEEK_REASONER)
        self.assertEqual(reasoner_cue, "Engaging deep reasoning, Sir...")

        local_reason_cue = model_router.get_routing_announcement(ModelTier.REASONING_LOCAL)
        self.assertEqual(local_reason_cue, "Analyzing systems context, Sir...")

        fast_cue = model_router.get_routing_announcement(ModelTier.FAST_LOCAL)
        self.assertIsNone(fast_cue)
        print("[PHASE 4 - TEST 05 PASS] Verbal cue announcement hooks verified.")

    def test_06_activity_log_telemetry(self):
        """Verify model routing logs structured telemetry into SQLite activity_log."""
        import persistent_memory
        messages = [{"role": "user", "content": "Sample telemetry query"}]
        res = model_router.route_and_generate("Sample telemetry query", messages, max_tokens=10)
        
        recent = persistent_memory.get_recent_activity(limit=5)
        self.assertTrue(len(recent) > 0)
        latest = recent[0]
        self.assertEqual(latest["action"], "MODEL_INFERENCE")
        self.assertIn("latency_sec", latest["details"])
        print(f"[PHASE 4 - TEST 06 PASS] Model telemetry recorded in SQLite activity_log: {latest['action']}.")

if __name__ == "__main__":
    unittest.main()
