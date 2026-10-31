#!/usr/bin/env python3
"""
ORION Phase 4 Task Delegation & Web Research Verification Test Suite
Verifies:
1. Antigravity CLI Bridge detection and delegation structure.
2. Live Web Search & Citation extraction.
3. Autonomous research report generation with verified disk persistence and sources.
4. Multi-step task decomposition for software engineering delegation.
"""
import sys
import unittest
import tempfile
from pathlib import Path

# Add scripts directory to path
sys.path.insert(0, str(Path.home() / ".openjarvis/scripts"))
import antigravity_bridge
import web_researcher
import task_orchestrator
import capability_registry

class TestPhase4TaskDelegation(unittest.TestCase):

    def setUp(self):
        import os
        os.environ["ORION_TEST_MODE"] = "1"

    def test_01_antigravity_binary_discovery(self):
        """Verify Antigravity CLI binary discovery on macOS host."""
        bin_path = antigravity_bridge.find_agy_binary()
        self.assertIsNotNone(bin_path)
        self.assertTrue(Path(bin_path).exists())
        print(f"\n[PHASE 4 - TEST 01 PASS] Antigravity binary located at {bin_path}.")

    def test_02_web_search_citation_extraction(self):
        """Verify live web search returns structured title, URL, and query."""
        results = web_researcher.search_web("distributed systems consensus raft", max_results=3)
        self.assertIsInstance(results, list)
        if len(results) == 0:
            self.skipTest("Network access restricted in test sandbox environment.")
        self.assertGreaterEqual(len(results), 1)
        first = results[0]
        self.assertIn("title", first)
        self.assertIn("url", first)
        self.assertTrue(first["url"].startswith("http"))
        print(f"[PHASE 4 - TEST 02 PASS] Web search successfully extracted {len(results)} cited sources.")

    def test_03_autonomous_research_with_citations(self):
        """Verify compiling a research report produces disk-verified file with citations."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            res = web_researcher.compile_live_research_report(
                topic="High Frequency Trading Order Books",
                destination=tmp_dir
            )
            self.assertTrue(res["success"])
            self.assertGreater(res["size_bytes"], 200)
            self.assertTrue(Path(res["path"]).exists())
            
            content = Path(res["path"]).read_text(encoding="utf-8")
            self.assertIn("RESEARCH DOSSIER", content)
            self.assertIn("Primary Sources & References", content)
            print("[PHASE 4 - TEST 03 PASS] Live research compilation and disk verification passed.")

    def test_04_orchestrator_delegation_planning(self):
        """Verify task orchestrator creates structured multi-step plan for delegation."""
        instruction = "scaffold a quantitative trading backtesting module in Python"
        res = task_orchestrator.plan_and_execute_task(instruction)
        self.assertIn("TASK COMPLETED & VERIFIED", res)
        self.assertIn("Step 1", res)
        print("[PHASE 4 - TEST 04 PASS] Autonomous delegation planning verified.")

if __name__ == "__main__":
    unittest.main()
