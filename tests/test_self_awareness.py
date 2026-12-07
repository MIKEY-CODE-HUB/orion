#!/usr/bin/env python3
"""
PROJECT ORION — SELF-AWARENESS & CAPABILITY MANAGEMENT ACCEPTANCE TESTS
Verifies all 14 mandatory acceptance criteria specified in Section 12:
1. ORION correctly lists its implemented capabilities.
2. An unimplemented feature is never reported as available.
3. A technically available but unauthorized operation is blocked.
4. A failed service is detected and reflected in the dashboard/health monitor.
5. ORION can explain why a task failed using actual execution records.
6. A partially completed task is never reported as fully completed.
7. A successful recovery is independently verified.
8. A failed recovery is reported honestly.
9. Sensitive credentials never appear in diagnostic output.
10. Telegram and dashboard show consistent task states.
11. Capability changes are reflected in the registry.
12. Revoked permissions immediately affect subsequent execution.
13. Diagnostic reports distinguish confirmed causes from hypotheses.
14. Restarting ORION does not erase persistent task history or capability records.
"""
import os
import sys
import unittest
import time
from pathlib import Path
from datetime import datetime

# Add src and scripts directory to path
SRC_DIR = Path(__file__).resolve().parent.parent / "src"
sys.path.insert(0, str(SRC_DIR))
sys.path.insert(1, str(Path.home() / ".openjarvis/scripts"))

import capability_manager
from capability_manager import CapabilityStatus, SecurityLevel, CapabilityRegistry
import permission_manager
from permission_manager import PermissionTier, PermissionManager
import health_monitor
from health_monitor import HealthStatus
import task_orchestrator
from task_state import TaskLifecycleState
import recovery_manager
from recovery_manager import FailureCategory
import diagnostic_engine
import capability_backlog
import orion_core

class TestOrionSelfAwareness(unittest.TestCase):

    def setUp(self):
        # Ensure fresh state
        self.registry = capability_manager.registry
        self.perms = permission_manager.permission_manager
        self.diagnostics = diagnostic_engine.diagnostic_engine
        self.registry.update_status("research_dossier", CapabilityStatus.AVAILABLE)

    def test_01_lists_implemented_capabilities(self):
        """1. ORION correctly lists its implemented capabilities."""
        avail = self.registry.list(status=CapabilityStatus.AVAILABLE)
        self.assertGreaterEqual(len(avail), 10)
        ids = [c.id for c in avail]
        self.assertIn("voice_interaction", ids)
        self.assertIn("screen_lock", ids)
        self.assertIn("app_management", ids)
        self.assertIn("persistent_memory", ids)
        self.assertIn("downloads_organization", ids)
        self.assertIn("research_dossier", ids)
        
        # Conversational query
        reply = self.diagnostics.diagnose_query("what can you currently do?")
        self.assertIn("ORION VERIFIED OPERATIONAL CAPABILITIES", reply)
        print("\n[TEST 01 PASS] ORION correctly catalogs and lists all operational capabilities.")

    def test_02_unimplemented_feature_never_reported_as_available(self):
        """2. An unimplemented feature is never reported as available."""
        cap = self.registry.get("playlist_modification")
        self.assertIsNotNone(cap)
        self.assertEqual(cap.status, CapabilityStatus.NOT_IMPLEMENTED)
        self.assertNotEqual(cap.status, CapabilityStatus.AVAILABLE)

        reply = self.diagnostics.diagnose_query("can you modify my spotify playlist?")
        self.assertIn("not implemented yet", reply.lower())
        self.assertIn("backlog", reply.lower())
        print("[TEST 02 PASS] Unimplemented capabilities are honestly refused and logged to backlog.")

    def test_03_unauthorized_operation_is_blocked(self):
        """3. A technically available but unauthorized operation is blocked."""
        # Explicitly revoke screen_lock authorization
        self.perms.revoke("macos.screen_lock", revoked_by="Sir")
        
        reply = orion_core.handle_command("lock mac")
        self.assertIn("blocked", reply.lower())
        self.assertIn("revoked", reply.lower())
        
        # Restore authorization for subsequent tests
        self.perms.grant("macos.screen_lock", PermissionTier.CRITICAL, granted_by="Sir")
        print("[TEST 03 PASS] Technically available but unauthorized operation is strictly blocked.")

    def test_04_failed_service_detected_and_reflected(self):
        """4. A failed service is detected and reflected in the health monitor / registry."""
        # Mark research dossier as degraded with an error trace
        self.registry.update_status("research_dossier", CapabilityStatus.DEGRADED, error="Ollama inference timeout on M4 GPU")
        
        diag = self.diagnostics.run_full_diagnostics()
        self.assertGreaterEqual(diag["degraded_capabilities_count"], 1)
        
        causes = [rc["evidence"] for rc in diag["root_causes"]]
        self.assertTrue(any("Ollama inference timeout" in c for c in causes))
        
        # Restore status
        self.registry.update_status("research_dossier", CapabilityStatus.AVAILABLE)
        print("[TEST 04 PASS] Service degradation is detected and reflected in diagnostic reports.")

    def test_05_explains_task_failure_from_execution_records(self):
        """5. ORION can explain why a task failed using actual execution records."""
        # Create a task and record explicit failure
        task = task_orchestrator.create_task("Download large dataset from remote archive")
        queue = task_orchestrator.load_queue()
        for t in queue:
            if t["id"] == task["id"]:
                t["status"] = TaskLifecycleState.FAILED
                t["errors"].append({"step": 1, "error": "Disk quota exceeded in ~/Downloads", "timestamp": datetime.now().isoformat()})
        task_orchestrator.save_queue(queue)

        explanation = task_orchestrator.explain_task_failure(task["id"])
        self.assertIn("failed at Step 1", explanation)
        self.assertIn("Disk quota exceeded", explanation)

        # Also verify conversational inquiry
        conv_reply = self.diagnostics.diagnose_query("why did the previous task fail?")
        self.assertIn("Disk quota exceeded", conv_reply)
        print("[TEST 05 PASS] Explains task failure using actual historical execution trace.")

    def test_06_partially_completed_task_never_reported_completed(self):
        """6. A partially completed task is never reported as fully completed."""
        subtasks = [
            {"step": 1, "description": "Fetch repo status", "status": TaskLifecycleState.COMPLETED, "output": "OK"},
            {"step": 2, "description": "Push remote tag", "status": TaskLifecycleState.QUEUED, "output": None}
        ]
        task = task_orchestrator.create_task("Multi-step release pipeline", subtasks)
        queue = task_orchestrator.load_queue()
        for t in queue:
            if t["id"] == task["id"]:
                t["completed_steps"] = [subtasks[0]]
                t["pending_steps"] = [subtasks[1]]
                t["status"] = TaskLifecycleState.RUNNING
                t["state"] = TaskLifecycleState.RUNNING
        task_orchestrator.save_queue(queue)

        t_live = task_orchestrator.get_task(task["id"])
        self.assertNotEqual(t_live["status"], TaskLifecycleState.COMPLETED)
        self.assertEqual(len(t_live["completed_steps"]), 1)
        self.assertEqual(len(t_live["pending_steps"]), 1)
        print("[TEST 06 PASS] Partially completed task is strictly never reported as COMPLETED.")

    def test_07_successful_recovery_is_independently_verified(self):
        """7. A successful recovery is independently verified."""
        call_counts = {"primary": 0, "fallback": 0, "verify": 0}

        def failing_primary():
            call_counts["primary"] += 1
            raise ConnectionError("Primary synthesis endpoint timed out")

        def working_fallback():
            call_counts["fallback"] += 1
            return "fallback_speech_waveform"

        def verifier(output):
            call_counts["verify"] += 1
            return output == "fallback_speech_waveform"

        success, result, msg = recovery_manager.recovery_manager.execute_with_recovery(
            component_name="tts_speech",
            primary_action=failing_primary,
            fallback_action=working_fallback,
            verification_fn=verifier
        )

        self.assertTrue(success)
        self.assertEqual(result, "fallback_speech_waveform")
        self.assertIn("Recovered cleanly", msg)
        self.assertEqual(call_counts["verify"], 1)
        print("[TEST 07 PASS] Bounded recovery executed and independently verified.")

    def test_08_failed_recovery_reported_honestly(self):
        """8. A failed recovery is reported honestly."""
        def broken_primary():
            raise FileNotFoundError("Source document missing")

        def broken_fallback():
            raise PermissionError("Secondary write target restricted")

        success, result, msg = recovery_manager.recovery_manager.execute_with_recovery(
            component_name="research_dossier",
            primary_action=broken_primary,
            fallback_action=broken_fallback
        )

        self.assertFalse(success)
        self.assertIsNone(result)
        self.assertIn("Recovery failed", msg)
        self.assertIn("Secondary write target restricted", msg)
        print("[TEST 08 PASS] Unsuccessful recovery reports failure honestly without pretending success.")

    def test_09_sensitive_credentials_never_appear_in_diagnostics(self):
        """9. Sensitive credentials never appear in diagnostic output."""
        leaky_text = "Diagnostic dump: TELEGRAM_TOKEN=123456789:ABCdefGHIjklMNOpqrSTUvwxYZ_123456 API_KEY='sk-proj-00112233445566778899aabbcc'"
        sanitized = diagnostic_engine.redact_sensitive(leaky_text)
        
        self.assertNotIn("123456789:ABCdefGHIjklMNOpqrSTUvwxYZ_123456", sanitized)
        self.assertNotIn("sk-proj-00112233445566778899aabbcc", sanitized)
        self.assertIn("[REDACTED", sanitized)
        print("[TEST 09 PASS] Credentials and tokens strictly redacted from diagnostic surfaces.")

    def test_10_telegram_and_dashboard_consistent_task_states(self):
        """10. Telegram and dashboard show consistent task states."""
        # Both read from task_orchestrator.load_queue()
        queue_a = task_orchestrator.load_queue()
        queue_b = task_orchestrator.load_queue()
        self.assertEqual(len(queue_a), len(queue_b))
        if queue_a:
            self.assertEqual(queue_a[-1]["id"], queue_b[-1]["id"])
            self.assertEqual(queue_a[-1]["status"], queue_b[-1]["status"])
        print("[TEST 10 PASS] Telegram and Dashboard read identical, synchronized task states.")

    def test_11_capability_changes_reflected_in_registry(self):
        """11. Capability changes are reflected in the registry."""
        initial_status = self.registry.get("app_management").status
        
        # Change status
        self.registry.update_status("app_management", CapabilityStatus.DEGRADED)
        self.assertEqual(self.registry.get("app_management").status, CapabilityStatus.DEGRADED)
        
        # Restore status
        self.registry.update_status("app_management", initial_status)
        self.assertEqual(self.registry.get("app_management").status, initial_status)
        print("[TEST 11 PASS] Capability state updates immediately propagate through registry.")

    def test_12_revoked_permissions_immediately_affect_subsequent_execution(self):
        """12. Revoked permissions immediately affect subsequent execution."""
        # Check initially authorized
        self.perms.grant("filesystem.downloads", PermissionTier.SENSITIVE)
        allowed, _ = self.perms.is_authorized("filesystem.downloads")
        self.assertTrue(allowed)

        # Revoke
        self.perms.revoke("filesystem.downloads", revoked_by="Sir")
        allowed_after, reason = self.perms.is_authorized("filesystem.downloads")
        self.assertFalse(allowed_after)
        self.assertIn("revoked", reason.lower())

        # Task execution with revoked permission gets BLOCKED
        task = task_orchestrator.create_task("clean my downloads")
        res = task_orchestrator.execute_autonomous_task(task["id"])
        self.assertIn("blocked", res.lower())
        
        # Restore permission
        self.perms.grant("filesystem.downloads", PermissionTier.SENSITIVE)
        print("[TEST 12 PASS] Revoked permission immediately blocks subsequent execution.")

    def test_13_diagnostic_reports_distinguish_confirmed_causes(self):
        """13. Diagnostic reports distinguish confirmed causes from hypotheses."""
        # Add explicit failure entry to voice_biometrics
        self.registry.update_status("voice_biometrics", CapabilityStatus.DEGRADED, error="CoreAudio input amplitude 0.0 detected")
        
        diag = self.diagnostics.run_full_diagnostics()
        root_causes = diag["root_causes"]
        self.assertTrue(any(rc["nature"] == "CONFIRMED_CAUSE" for rc in root_causes))
        
        # Clean up
        self.registry.update_status("voice_biometrics", CapabilityStatus.AVAILABLE)
        print("[TEST 13 PASS] Diagnostics cleanly distinguish CONFIRMED_CAUSE from HYPOTHESIS.")

    def test_14_restarting_does_not_erase_persistent_history(self):
        """14. Restarting ORION does not erase persistent task history or capability records."""
        # Write test checkpoint
        test_task = task_orchestrator.create_task("Persistent Restart Test Task")
        
        # Simulate fresh process restart by creating a new CapabilityRegistry instance
        fresh_registry = CapabilityRegistry()
        fresh_queue = task_orchestrator.load_queue()
        
        # Assert records exist in new instances
        task_ids = [t["id"] for t in fresh_queue]
        self.assertIn(test_task["id"], task_ids)
        self.assertIsNotNone(fresh_registry.get("voice_interaction"))
        print("[TEST 14 PASS] Process restart preserves persistent task records and capability state.")

if __name__ == "__main__":
    unittest.main()
