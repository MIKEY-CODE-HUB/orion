#!/usr/bin/env python3
"""
Unit and Integration Tests for Phase C: Deep Artifact Verification & Task Recovery
"""
import unittest
import tempfile
import os
import sys
import json
from pathlib import Path

# Add src to path
SRC_DIR = Path(__file__).parent.parent / "src"
sys.path.insert(0, str(SRC_DIR))

import task_orchestrator
from task_state import TaskLifecycleState
import downloads_organizer

class TestPhase3ArtifactVerification(unittest.TestCase):

    def setUp(self):
        self.test_dir = tempfile.TemporaryDirectory()
        self.dir_path = Path(self.test_dir.name)

    def tearDown(self):
        self.test_dir.cleanup()

    def test_01_verify_python_ast_success(self):
        valid_py = self.dir_path / "valid_script.py"
        valid_py.write_text("def hello(name: str) -> str:\n    return f'Hello, {name}'\n", encoding="utf-8")
        ok, msg = task_orchestrator.verify_code_artifact(str(valid_py))
        self.assertTrue(ok)
        self.assertIn("Python AST verification passed", msg)
        print(f"\n[PHASE 3 - TEST 01 PASS] Python AST syntax verification passed.")

    def test_02_verify_python_ast_syntax_error(self):
        invalid_py = self.dir_path / "broken_script.py"
        invalid_py.write_text("def broken_syntax(\n    print('Missing closing parenthesis'\n", encoding="utf-8")
        ok, msg = task_orchestrator.verify_code_artifact(str(invalid_py))
        self.assertFalse(ok)
        self.assertIn("Python AST syntax error", msg)
        print(f"[PHASE 3 - TEST 02 PASS] Python AST catches syntax errors cleanly: {msg}")

    def test_03_verify_json_artifact(self):
        valid_json = self.dir_path / "config.json"
        valid_json.write_text(json.dumps({"service": "orion", "active": True}), encoding="utf-8")
        ok, msg = task_orchestrator.verify_code_artifact(str(valid_json))
        self.assertTrue(ok)
        self.assertIn("JSON schema verification passed", msg)

        invalid_json = self.dir_path / "broken.json"
        invalid_json.write_text("{invalid_json: True,", encoding="utf-8")
        bad_ok, bad_msg = task_orchestrator.verify_code_artifact(str(invalid_json))
        self.assertFalse(bad_ok)
        self.assertIn("Invalid JSON syntax", bad_msg)
        print(f"[PHASE 3 - TEST 03 PASS] JSON artifact validation verified.")

    def test_04_verify_research_dossier_structure_and_length(self):
        valid_doc = self.dir_path / "research_report.md"
        valid_content = (
            "# Executive Research Dossier: Quantum Computing Architectures\n\n"
            "## 1. Abstract and Foundations\n"
            "Quantum computing represents a paradigm shift in computation, replacing classical bits "
            "with quantum bits capable of superposition and entanglement. This enables exponential "
            "speedup for specific algorithmic classes including Shor's integer factorization algorithm "
            "and Grover's database search mechanism.\n\n"
            "## 2. Key Architecture Paradigms\n"
            "Currently, superconducting qubits and trapped-ion architectures dominate the hardware frontier. "
            "Trapped ion systems offer superior coherence times and gate fidelities, while superconducting circuits "
            "benefit from mature semiconductor lithography processes.\n"
        )
        valid_doc.write_text(valid_content, encoding="utf-8")
        ok, msg = task_orchestrator.verify_research_dossier(str(valid_doc))
        self.assertTrue(ok)
        self.assertIn("Research dossier verified", msg)

        # Failure case 1: Too short (< 40 words, but >= 100 bytes)
        short_doc = self.dir_path / "short.md"
        short_doc.write_text("# Section One\n" + ("word " * 15) + ("filler_content_" * 8), encoding="utf-8")
        short_ok, short_msg = task_orchestrator.verify_research_dossier(str(short_doc))
        self.assertFalse(short_ok)
        self.assertIn("insufficient word count", short_msg)

        # Failure case 2: Missing headings
        no_heading_doc = self.dir_path / "no_heading.md"
        no_heading_doc.write_text(
            "This is a long piece of text without any markdown headings. " * 15,
            encoding="utf-8"
        )
        nh_ok, nh_msg = task_orchestrator.verify_research_dossier(str(no_heading_doc))
        self.assertFalse(nh_ok)
        self.assertIn("lacks required markdown headings", nh_msg)
        print(f"[PHASE 3 - TEST 04 PASS] Research dossier semantic verification verified.")

    def test_05_recover_interrupted_tasks(self):
        # Setup temporary queue with interrupted task
        temp_queue = self.dir_path / "test_queue.json"
        os.environ["ORION_TASK_QUEUE"] = str(temp_queue)
        task_orchestrator._ACTIVE_QUEUE_FILE = None

        stuck_task = task_orchestrator.create_task("Interrupted deployment pipeline")
        stuck_task["status"] = TaskLifecycleState.RUNNING
        stuck_task["state"] = TaskLifecycleState.RUNNING
        task_orchestrator.save_queue([stuck_task])

        recovered = task_orchestrator.recover_interrupted_tasks()
        self.assertEqual(recovered, 1)

        updated_task = task_orchestrator.get_task(stuck_task["id"])
        self.assertEqual(updated_task["status"], TaskLifecycleState.PAUSED)
        self.assertEqual(updated_task["state"], TaskLifecycleState.PAUSED)
        self.assertTrue(any("interrupted" in e["error"].lower() for e in updated_task["errors"]))
        print(f"[PHASE 3 - TEST 05 PASS] Interrupted task recovery verified ({recovered} tasks recovered to PAUSED).")

    def test_06_downloads_preview_and_dry_run(self):
        # Create dummy file in test directory
        dummy = self.dir_path / "test_invoice.pdf"
        dummy.write_text("Dummy invoice content", encoding="utf-8")
        
        # Test preview
        preview = downloads_organizer.preview_downloads_cleanup(downloads_dir=self.dir_path)
        self.assertIn("PREVIEW", preview)
        self.assertIn("Documents", preview)
        self.assertTrue(dummy.exists(), "Dry run must not move files")

        # Test dry run execution via organize_downloads
        dry_result = downloads_organizer.organize_downloads(downloads_dir=self.dir_path, dry_run=True)
        self.assertIn("PREVIEW", dry_result)
        self.assertTrue(dummy.exists(), "Dry run organize must leave files unmoved")
        print(f"[PHASE 3 - TEST 06 PASS] Downloads cleanup preview and dry run verified.")

if __name__ == "__main__":
    unittest.main()
