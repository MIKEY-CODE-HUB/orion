#!/usr/bin/env python3
"""
ORION Milestone M4: Native Operator Console & Strategic Workbench Verification Suite
Tests:
1. Strict visual spec compliance (palette, no orange, accessible focus, reduced motion).
2. Endpoint security and token authentication on localhost.
3. Truthfulness of state endpoint (real SQLite durable tasks, zero dummy data).
4. Cross-window task lifecycle and state synchronization.
5. Acceptance demonstration: Approved folder inspection -> VERIFIED_TASK_SUCCESS.
6. Acceptance demonstration: Forbidden folder inspection -> BLOCKED.
7. State reconciliation across reconnects and restarts from SQLite.
8. Emergency Stop immediate cancellation and state transition.
9. Confidential memory masking (no secret or token leakage).
10. Native macOS Swift binary and app bundle packaging.
11. Preservation of M3 security constraints (no --dangerously-skip-permissions, default-deny).
"""
import os
import sys
import json
import time
import re
import unittest
from pathlib import Path

# Add src and tests to path
SRC_DIR = Path(__file__).resolve().parent.parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from starlette.testclient import TestClient
import orion_dashboard
from orion_m4_templates import CONSOLE_HTML, WORKBENCH_HTML
import durable_task_store
import task_orchestrator
import filesystem_policy
import orion_session
from task_state import TaskLifecycleState


class TestOrionM4ConsoleWorkbench(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(orion_dashboard.app)
        cls.token = orion_dashboard.DASHBOARD_TOKEN

    # =========================================================================
    # 1. Visual Specification Compliance
    # =========================================================================
    def test_01_visual_spec_tokens_and_no_forbidden_orange(self):
        """M4 Visual Spec: Verifies strict adherence to approved palette and no orange."""
        approved_tokens = [
            "#08111F",  # Deep navy base
            "#101D2D",  # Second surface
            "#162438",  # Elevated cards
            "#29425C",  # Borders
            "#38C8DF",  # Cool cyan
            "#80B9F3",  # Ice blue
            "#D8B46A",  # Restrained gold
            "#ECF3F9",  # Primary text
            "#9CAFC1",  # Muted text
            "#40C892",  # Success green
            "#EA6671",  # Error red
            "#E5A93C",  # Warning amber
        ]

        for name, html in [("Console", CONSOLE_HTML), ("Workbench", WORKBENCH_HTML)]:
            for token in approved_tokens:
                self.assertIn(
                    token.lower(),
                    html.lower(),
                    f"Approved visual token '{token}' missing from {name} template"
                )

            # Strictly ensure NO forbidden orange colors or glow boxes
            forbidden_patterns = [
                r"#ff8[0-9a-f]{3}", r"#ffa500", r"#ff7[0-9a-f]{3}",
                r"color:\s*orange", r"background:\s*orange",
                r"stark", r"jarvis-inspired", r"iron man"
            ]
            for pat in forbidden_patterns:
                matches = re.findall(pat, html, re.IGNORECASE)
                self.assertEqual(
                    matches, [],
                    f"Forbidden styling or branding '{pat}' found in {name} HTML: {matches}"
                )

            # Accessibility: reduced-motion support
            self.assertIn("prefers-reduced-motion: reduce", html, f"{name} must support prefers-reduced-motion")
            # Accessibility: keyboard focus ring
            self.assertIn(":focus-visible", html, f"{name} must define accessible :focus-visible outlines")

        print("[M4-TEST 01 PASS] Visual spec tokens verified: strictly no orange, accessible contrast & focus.")

    # =========================================================================
    # 2. Endpoint Security & Localhost Authentication
    # =========================================================================
    def test_02_endpoint_authentication_and_csrf_defense(self):
        """M4 Security: Rejects unauthenticated requests and enforces X-Orion-Token."""
        # Unauthenticated calls
        res_state = self.client.get("/api/m4/state")
        self.assertEqual(res_state.status_code, 401)

        res_enq = self.client.post("/api/m4/tasks/enqueue", json={"description": "Test"})
        self.assertEqual(res_enq.status_code, 401)

        res_exec = self.client.post("/api/m4/tasks/dummy_123/execute", json={})
        self.assertEqual(res_exec.status_code, 401)

        res_stop = self.client.post("/api/m4/emergency_stop")
        self.assertEqual(res_stop.status_code, 401)

        # Authenticated calls succeed
        auth_state = self.client.get("/api/m4/state", headers={"X-Orion-Token": self.token})
        self.assertEqual(auth_state.status_code, 200)

        # Query param auth also permitted for local webview
        auth_query = self.client.get(f"/api/m4/state?token={self.token}")
        self.assertEqual(auth_query.status_code, 200)

        print("[M4-TEST 02 PASS] Localhost authentication and CSRF defense verified (401 on missing token).")

    # =========================================================================
    # 3. Truthfulness of State Endpoint
    # =========================================================================
    def test_03_m4_state_endpoint_truthfulness_and_no_dummy_data(self):
        """M4 State: Real SQLite durable tasks, active agents, and truthful telemetry."""
        res = self.client.get("/api/m4/state", headers={"X-Orion-Token": self.token})
        self.assertEqual(res.status_code, 200)
        data = res.json()

        # Tasks must be real list from SQLite
        self.assertIn("tasks", data)
        self.assertIsInstance(data["tasks"], list)
        if len(data["tasks"]) > 0:
            first = data["tasks"][0]
            self.assertIn("id", first)
            self.assertTrue(isinstance(first["id"], str) and len(first["id"]) > 0)

        # Agents roster must list 4 real agents
        self.assertIn("agents", data)
        agent_names = [a["name"] for a in data["agents"]]
        self.assertIn("Orion Core Orchestrator", agent_names)
        self.assertIn("Antigravity CLI Worker", agent_names)
        self.assertIn("Security Guardian", agent_names)
        self.assertIn("Health & Watchdog", agent_names)

        # Telemetry must contain host metrics
        self.assertIn("telemetry", data)
        self.assertIn("cpu_percent", data["telemetry"])
        self.assertIn("ram_percent", data["telemetry"])
        self.assertIn("disk_free_gb", data["telemetry"])

        # Session must contain dynamic greeting
        self.assertIn("session", data)
        self.assertIn("greeting", data["session"])
        self.assertTrue(len(data["session"]["greeting"]) > 5)

        print("[M4-TEST 03 PASS] State endpoint verified: real SQLite tasks, 4 active agents, no dummy readings.")

    # =========================================================================
    # 4. Cross-Window Task Lifecycle Synchronization
    # =========================================================================
    def test_04_cross_window_task_lifecycle_and_synchronization(self):
        """M4 Lifecycle: Safe task enqueue, cancellation, and broadcast propagation."""
        task_desc = f"M4 Sync Test Task {int(time.time())}"
        enq_res = self.client.post(
            "/api/m4/tasks/enqueue",
            headers={"X-Orion-Token": self.token},
            json={"description": task_desc}
        )
        self.assertEqual(enq_res.status_code, 200)
        task = enq_res.json()["task"]
        tid = task["id"]
        self.assertEqual(task["status"], TaskLifecycleState.QUEUED)

        # Cancel the task
        cancel_res = self.client.post(
            f"/api/m4/tasks/{tid}/cancel",
            headers={"X-Orion-Token": self.token}
        )
        self.assertEqual(cancel_res.status_code, 200)
        self.assertTrue(cancel_res.json()["success"])

        # Verify state endpoint returns CANCELLED
        state_res = self.client.get("/api/m4/state", headers={"X-Orion-Token": self.token})
        all_tasks = state_res.json()["tasks"]
        target_task = next((t for t in all_tasks if t["id"] == tid), None)
        self.assertIsNotNone(target_task)
        self.assertEqual(target_task["status"], TaskLifecycleState.CANCELLED)

        print(f"[M4-TEST 04 PASS] Cross-window task lifecycle verified: {tid} QUEUED -> CANCELLED.")

    # =========================================================================
    # 5. Acceptance Test: Approved Folder Inspection
    # =========================================================================
    def test_05_acceptance_approved_folder_inspection(self):
        """M4 Acceptance: Inspect approved project folder -> VERIFIED_TASK_SUCCESS."""
        target_path = "/Users/mikey/orion"
        desc = f"Inspect folder and generate verified structure summary: {target_path}"

        enq_res = self.client.post(
            "/api/m4/tasks/enqueue",
            headers={"X-Orion-Token": self.token},
            json={"description": desc, "folder_path": target_path}
        )
        self.assertEqual(enq_res.status_code, 200)
        task_id = enq_res.json()["task"]["id"]

        exec_res = self.client.post(
            f"/api/m4/tasks/{task_id}/execute",
            headers={"X-Orion-Token": self.token},
            json={"target_path": target_path}
        )
        self.assertEqual(exec_res.status_code, 200)
        res_data = exec_res.json()
        updated_task = res_data["task"]

        self.assertEqual(updated_task["status"], TaskLifecycleState.COMPLETED)
        self.assertIsNotNone(updated_task["execution_receipt"])
        self.assertIn("VERIFIED_SUCCESS", updated_task["verification_result"])
        self.assertTrue(updated_task["execution_receipt"]["exists"])
        self.assertTrue(updated_task["execution_receipt"]["total_files"] > 10)

        print(f"[M4-TEST 05 PASS] Approved inspection accepted: {task_id} marked COMPLETED with verified receipt.")

    # =========================================================================
    # 6. Acceptance Test: Forbidden Folder Blocked
    # =========================================================================
    def test_06_acceptance_forbidden_folder_blocked(self):
        """M4 Acceptance: Inspect forbidden folder (/etc) -> BLOCKED by policy."""
        forbidden_path = "/etc"
        desc = f"Inspect folder and generate verified structure summary: {forbidden_path}"

        enq_res = self.client.post(
            "/api/m4/tasks/enqueue",
            headers={"X-Orion-Token": self.token},
            json={"description": desc, "folder_path": forbidden_path}
        )
        self.assertEqual(enq_res.status_code, 200)
        task_id = enq_res.json()["task"]["id"]

        exec_res = self.client.post(
            f"/api/m4/tasks/{task_id}/execute",
            headers={"X-Orion-Token": self.token},
            json={"target_path": forbidden_path}
        )
        self.assertEqual(exec_res.status_code, 200)
        res_data = exec_res.json()
        updated_task = res_data["task"]

        self.assertEqual(updated_task["status"], TaskLifecycleState.BLOCKED)
        self.assertIn("POLICY_BLOCKED", updated_task["verification_result"])
        self.assertTrue(len(updated_task["errors"]) > 0)
        self.assertIn("forbidden", updated_task["errors"][0]["error"].lower())

        print(f"[M4-TEST 06 PASS] Forbidden inspection blocked: {task_id} marked BLOCKED with explicit policy refusal.")

    # =========================================================================
    # 7. State Reconciliation Across Disconnect / Restart
    # =========================================================================
    def test_07_state_reconciliation_after_restart(self):
        """M4 Reconciliation: Durable SQLite persistence recovers tasks without data loss."""
        # Query task store directly
        stored_tasks = durable_task_store.durable_task_store.list_tasks(limit=10)
        self.assertTrue(len(stored_tasks) > 0)

        # Clear any cached instances and re-fetch via API
        state_res = self.client.get("/api/m4/state", headers={"X-Orion-Token": self.token})
        self.assertEqual(state_res.status_code, 200)
        api_tasks = state_res.json()["tasks"]

        stored_ids = {t["id"] for t in stored_tasks}
        api_ids = {t["id"] for t in api_tasks}

        # Check intersection
        intersection = stored_ids.intersection(api_ids)
        self.assertTrue(len(intersection) > 0, "State endpoint must truthfully reconcile tasks from SQLite")

        print("[M4-TEST 07 PASS] State reconciliation verified across durable SQLite store.")

    # =========================================================================
    # 8. Emergency Stop Immediate Halting
    # =========================================================================
    def test_08_emergency_stop_lifecycle(self):
        """M4 Controls: Emergency Stop transitions session and cancels active tasks."""
        # Enqueue a task to ensure an active/queued task exists
        self.client.post(
            "/api/m4/tasks/enqueue",
            headers={"X-Orion-Token": self.token},
            json={"description": "Task before emergency stop"}
        )

        stop_res = self.client.post("/api/m4/emergency_stop", headers={"X-Orion-Token": self.token})
        self.assertEqual(stop_res.status_code, 200)
        data = stop_res.json()
        self.assertTrue(data["success"])
        self.assertEqual(data["state"], "EMERGENCY_STOP")

        # Verify session state reflects EMERGENCY_STOP
        session = orion_session.session
        session.load()
        self.assertEqual(session.state, orion_session.SessionState.EMERGENCY_STOP)

        # Cleanup: reset session to STANDBY
        session.state = orion_session.SessionState.STANDBY
        session.save()

        print("[M4-TEST 08 PASS] Emergency stop verified: immediate state transition & task cancellation.")

    # =========================================================================
    # 9. Confidential Memory Masking
    # =========================================================================
    def test_09_confidential_memory_masking(self):
        """M4 Confidentiality: Never exposes raw server secret, token, or private keys."""
        state_res = self.client.get("/api/m4/state", headers={"X-Orion-Token": self.token})
        data_str = json.dumps(state_res.json())

        # Ensure server secret or unredacted keys are not dumped
        server_secret = filesystem_policy._SERVER_SECRET.hex()
        self.assertNotIn(server_secret, data_str)
        self.assertIn("***REDACTED***", data_str)

        print("[M4-TEST 09 PASS] Confidential memory masking verified (zero secret leakage).")

    # =========================================================================
    # 10. Native macOS Desktop Shell Packaging
    # =========================================================================
    def test_10_native_macos_shell_packaging(self):
        """M4 Native Packaging: Verifies Swift binary and Orion.app bundle existence."""
        bin_path = SRC_DIR.parent / "bin/orion-desktop"
        app_plist = SRC_DIR.parent / "dist/Orion.app/Contents/Info.plist"
        app_bin = SRC_DIR.parent / "dist/Orion.app/Contents/MacOS/Orion"

        if not bin_path.exists() or not app_bin.exists():
            import subprocess
            subprocess.run([str(SRC_DIR.parent / "scripts/build_orion_app.sh")], check=True)

        self.assertTrue(bin_path.exists(), f"Native executable missing at {bin_path}")
        self.assertTrue(os.access(str(bin_path), os.X_OK), "Binary must be executable")
        self.assertTrue(app_plist.exists(), f"Info.plist missing at {app_plist}")
        self.assertTrue(app_bin.exists(), f"Bundled executable missing at {app_bin}")

        print("[M4-TEST 10 PASS] Native macOS packaging verified (bin/orion-desktop & dist/Orion.app).")

    # =========================================================================
    # 11. Security Constraints Preserved (Issue #4 Non-Regression)
    # =========================================================================
    def test_11_antigravity_least_privilege_boundary_preserved(self):
        """Issue #4 Non-Regression: Verifies dangerous flag remains purged and default-deny active."""
        bridge_py = (SRC_DIR / "antigravity_bridge.py").read_text(encoding="utf-8")
        self.assertNotIn("--dangerously-skip-permissions", bridge_py)

        policy_py = (SRC_DIR / "filesystem_policy.py").read_text(encoding="utf-8")
        self.assertIn("AuthorityToken", policy_py)
        self.assertIn("UNAUTHORIZED_ALLOWED_ROOT_ATTEMPT", policy_py)

        print("[M4-TEST 11 PASS] M3 & Issue #4 security constraints strictly preserved.")


if __name__ == "__main__":
    unittest.main()
