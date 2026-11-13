#!/usr/bin/env python3
"""
ORION Milestone M1 — Vertical Slice Acceptance & Regression Test Suite
Verifies:
1. Unit test for valid folder request.
2. Unit test for path outside allowed root (denied).
3. Input validation test for malformed request.
4. Integration test for persisted lifecycle and result.
5. Integration test for duplicate request idempotency.
6. Restart/recovery test.
7. Failure/timeout test (truthful BLOCKED/FAILED reporting).
8. Smoke test using a real safe local directory.
9. Task cancellation test.
"""
import os
import sys
import shutil
import tempfile
import unittest
from pathlib import Path

# Add src and scripts to path
SRC_DIR = Path(__file__).resolve().parent.parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import orion_core
import task_orchestrator
from task_state import TaskLifecycleState
from filesystem_policy import filesystem_policy, FilesystemPolicy
from folder_inspector import (
    folder_inspector,
    InspectFolderInput,
    FolderInspectionReceipt,
    verify_folder_inspection_receipt,
    format_structure_summary,
)


class TestM1VerticalSlice(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.repo_root = Path(__file__).resolve().parent.parent
        # Ensure temporary test queue to avoid polluting live user state
        cls.test_queue_dir = tempfile.mkdtemp(prefix="orion_test_queue_")
        cls.test_queue_file = Path(cls.test_queue_dir) / "test_task_queue.json"
        os.environ["ORION_TASK_QUEUE"] = str(cls.test_queue_file)
        task_orchestrator._ACTIVE_QUEUE_FILE = cls.test_queue_file

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.test_queue_dir, ignore_errors=True)

    def setUp(self):
        # Reset queue for each test
        task_orchestrator.save_queue([])

    # 1. Unit test for valid folder request
    def test_01_unit_valid_folder_request(self):
        """Unit test: Valid folder request produces structured receipt and passes verification."""
        inp = InspectFolderInput(folder_path=str(self.repo_root), max_depth=2, include_hidden=False)
        ok, receipt, msg = folder_inspector.inspect_folder(inp)

        self.assertTrue(ok, f"Folder inspection failed: {msg}")
        self.assertIsNotNone(receipt)
        self.assertTrue(receipt.exists)
        self.assertTrue(receipt.is_directory)
        self.assertGreater(receipt.total_files, 0)
        self.assertGreater(receipt.total_directories, 0)
        self.assertGreater(receipt.total_size_bytes, 0)
        self.assertTrue(len(receipt.observation_fingerprint) == 64)

        # Independent verifier
        v_ok, v_msg = verify_folder_inspection_receipt(receipt)
        self.assertTrue(v_ok, f"Verification failed: {v_msg}")
        self.assertIn("Verified on-disk structure", v_msg)
        print("\n[M1-TEST 01 PASS] Unit test for valid folder inspection verified.")

    # 2. Unit test for path outside allowed root (denied)
    def test_02_unit_path_outside_allowed_root_denied(self):
        """Unit test: Forbidden paths and path traversal attempts are rejected by policy."""
        forbidden_paths = [
            "/etc",
            "/System",
            "/Library",
            "/private/etc",
            "/private/var/root",
            str(self.repo_root / "../../etc/passwd"),
            str(Path.home() / ".ssh"),
        ]

        for bad_p in forbidden_paths:
            decision = filesystem_policy.validate_target_path(bad_p)
            self.assertFalse(decision.allowed, f"Expected path to be denied: {bad_p}")

            inp = InspectFolderInput(folder_path=bad_p, max_depth=2)
            ok, receipt, msg = folder_inspector.inspect_folder(inp)
            self.assertFalse(ok)
            self.assertIsNone(receipt)
            self.assertIn("denied", msg.lower())

        print("[M1-TEST 02 PASS] Unit test for path outside allowed roots strictly denied.")

    # 3. Input validation test for malformed request
    def test_03_unit_input_validation_malformed_request(self):
        """Unit test: Malformed inputs (empty, whitespace, invalid depths) are rejected cleanly."""
        bad_inputs = [
            InspectFolderInput(folder_path=""),
            InspectFolderInput(folder_path="   "),
            InspectFolderInput(folder_path=str(self.repo_root), max_depth=0),
            InspectFolderInput(folder_path=str(self.repo_root), max_depth=15),
        ]

        for bad in bad_inputs:
            valid, err = bad.validate()
            self.assertFalse(valid, f"Expected input to fail validation: {bad}")
            ok, receipt, msg = folder_inspector.inspect_folder(bad)
            self.assertFalse(ok)
            self.assertIsNone(receipt)

        print("[M1-TEST 03 PASS] Unit test for malformed request input validation verified.")

    # 4. Integration test for persisted lifecycle and result
    def test_04_integration_persisted_lifecycle_and_result(self):
        """Integration test: Real task is persisted before execution, transitions through states, and completes with verified receipt."""
        command = "Inspect my approved Orion project folder and give a verified structure summary."
        res = orion_core.handle_command(command)

        self.assertIn("VERIFIED PROJECT STRUCTURE SUMMARY", res)
        self.assertIn(str(self.repo_root), res)

        # Verify persisted task record
        queue = task_orchestrator.load_queue()
        self.assertGreater(len(queue), 0)
        task = queue[-1]

        self.assertEqual(task["status"], TaskLifecycleState.COMPLETED)
        self.assertEqual(task["state"], TaskLifecycleState.COMPLETED)
        self.assertIsNotNone(task["created_at"])
        self.assertIsNotNone(task["started_at"])
        self.assertIsNotNone(task["completed_at"])
        self.assertIn("workspace.read", task["required_permissions"])
        self.assertIsNotNone(task["execution_receipt"])
        self.assertIn("VERIFIED_SUCCESS", task["verification_result"])
        self.assertEqual(task["execution_receipt"]["canonical_path"], str(self.repo_root.resolve()))
        print("[M1-TEST 04 PASS] Integration test for persisted lifecycle and result verified.")

    # 5. Integration test for duplicate request idempotency
    def test_05_integration_duplicate_request_idempotency(self):
        """Integration test: Duplicate request hits idempotency cache and prevents duplicate side effects."""
        command = f"Inspect folder {self.repo_root} and give a verified structure summary."

        # First execution
        res1 = task_orchestrator.plan_and_execute_task(command)
        queue1 = task_orchestrator.load_queue()
        self.assertEqual(len(queue1), 1)
        task_id = queue1[0]["id"]

        # Duplicate execution
        res2 = task_orchestrator.plan_and_execute_task(command)
        queue2 = task_orchestrator.load_queue()

        # Should NOT spawn a second task
        self.assertEqual(len(queue2), 1)
        self.assertEqual(queue2[0]["id"], task_id)
        self.assertIn("[IDEMPOTENT HIT]", res2)
        print("[M1-TEST 05 PASS] Integration test for duplicate request idempotency verified.")

    # 6. Restart/recovery test
    def test_06_integration_restart_recovery(self):
        """Integration test: Interrupted tasks in transient state are recovered to PAUSED upon restart."""
        # Simulate in-flight interrupted task
        fake_task = {
            "id": "task_interrupted_999",
            "description": "Simulated in-flight task",
            "status": TaskLifecycleState.RUNNING,
            "state": TaskLifecycleState.RUNNING,
            "created_at": "2026-11-12T12:00:00",
            "started_at": "2026-11-12T12:00:01",
            "completed_at": None,
            "updated_at": "2026-11-12T12:00:01",
            "subtasks": [{"step": 1, "description": "Running step", "status": TaskLifecycleState.RUNNING}],
            "errors": []
        }
        task_orchestrator.save_queue([fake_task])

        # Trigger recovery
        recovered = task_orchestrator.recover_interrupted_tasks()
        self.assertEqual(recovered, 1)

        reloaded = task_orchestrator.load_queue()[0]
        self.assertEqual(reloaded["status"], TaskLifecycleState.PAUSED)
        self.assertEqual(reloaded["state"], TaskLifecycleState.PAUSED)
        self.assertIn("interrupted", reloaded["errors"][-1]["error"].lower())
        print("[M1-TEST 06 PASS] Integration test for restart/recovery verified.")

    # 7. Failure/timeout test (truthful BLOCKED/FAILED reporting)
    def test_07_failure_and_non_completion(self):
        """Integration test: Unauthorized or failing operations report BLOCKED/FAILED honestly and never COMPLETED."""
        command = "Inspect folder /etc and give a verified structure summary."
        res = task_orchestrator.plan_and_execute_task(command)

        self.assertIn("BLOCKED", res)

        queue = task_orchestrator.load_queue()
        task = queue[-1]
        self.assertEqual(task["status"], TaskLifecycleState.BLOCKED)
        self.assertNotEqual(task["status"], TaskLifecycleState.COMPLETED)
        self.assertIsNone(task["completed_at"])
        self.assertGreater(len(task["errors"]), 0)

        explanation = task_orchestrator.explain_task_failure(task["id"])
        self.assertIn("blocked", explanation.lower())
        print("[M1-TEST 07 PASS] Truthful failure and BLOCKED reporting verified.")

    # 8. Smoke test using a real safe local directory
    def test_08_smoke_real_safe_local_directory(self):
        """Smoke test: Real filesystem inspection with known directory/file hierarchy."""
        temp_dir = tempfile.mkdtemp(prefix="orion_smoke_", dir="/tmp")
        try:
            # Create known structure
            d1 = Path(temp_dir) / "sub_alpha"
            d2 = Path(temp_dir) / "sub_beta"
            d1.mkdir()
            d2.mkdir()
            (d1 / "file1.txt").write_text("Hello from Orion file 1\n", encoding="utf-8")
            (d1 / "file2.py").write_text("print('test')\n", encoding="utf-8")
            (d2 / "file3.json").write_text('{"status": "ok"}', encoding="utf-8")

            # Dynamically allow this temporary root with authenticated token
            auth_token = filesystem_policy.issue_authority_token(role="LOCAL_TEST_ADMIN")
            filesystem_policy.add_allowed_root(temp_dir, authority_token=auth_token)

            command = f"Inspect folder {temp_dir} and give a verified structure summary."
            res = task_orchestrator.plan_and_execute_task(command)

            self.assertIn("VERIFIED PROJECT STRUCTURE SUMMARY", res)
            self.assertIn("**Directories:** 2", res)
            self.assertIn("**Files:** 3", res)
            self.assertIn("sub_alpha", res)
            self.assertIn("sub_beta", res)
            self.assertIn("Verification Evidence", res)
        finally:
            filesystem_policy.remove_allowed_root(temp_dir)
            shutil.rmtree(temp_dir, ignore_errors=True)

        print("[M1-TEST 08 PASS] Smoke test against real local folder verified.")

    # 9. Task cancellation test
    def test_09_cancellation_of_pending_task(self):
        """Task cancellation: Pending tasks can be cancelled and cannot be executed."""
        task = task_orchestrator.create_task("Inspect folder /Users/mikey/orion and give a verified structure summary.")
        self.assertEqual(task["status"], TaskLifecycleState.QUEUED)

        # Cancel the task
        cancelled = task_orchestrator.cancel_task(task["id"])
        self.assertTrue(cancelled)

        reloaded = task_orchestrator.get_task(task["id"])
        self.assertEqual(reloaded["status"], TaskLifecycleState.CANCELLED)

        # Try to execute cancelled task
        res = task_orchestrator.execute_folder_inspection_slice(task["id"], str(self.repo_root))
        self.assertIn("cancelled", res.lower())

        final_task = task_orchestrator.get_task(task["id"])
        self.assertEqual(final_task["status"], TaskLifecycleState.CANCELLED)
        print("[M1-TEST 09 PASS] Task cancellation and abortion verified.")


if __name__ == "__main__":
    unittest.main()
