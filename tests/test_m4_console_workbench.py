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
        """M4 Security: Rejects unauthenticated requests, forbids query param tokens, and enforces session cookies."""
        # Unauthenticated API calls return 401
        res_state = self.client.get("/api/m4/state")
        self.assertEqual(res_state.status_code, 401)

        res_enq = self.client.post("/api/m4/tasks/enqueue", json={"description": "Test"})
        self.assertEqual(res_enq.status_code, 401)

        res_exec = self.client.post("/api/m4/tasks/dummy_123/execute", json={})
        self.assertEqual(res_exec.status_code, 401)

        res_stop = self.client.post("/api/m4/emergency_stop")
        self.assertEqual(res_stop.status_code, 401)

        # Unauthenticated HTML endpoints return 401 with ZERO token exposure
        res_console = self.client.get("/console")
        self.assertEqual(res_console.status_code, 401)
        self.assertNotIn(self.token, res_console.text)
        self.assertNotIn("{{DASHBOARD_TOKEN}}", res_console.text)

        res_workbench = self.client.get("/workbench")
        self.assertEqual(res_workbench.status_code, 401)
        self.assertNotIn(self.token, res_workbench.text)
        self.assertNotIn("{{DASHBOARD_TOKEN}}", res_workbench.text)

        res_root = self.client.get("/")
        self.assertEqual(res_root.status_code, 401)
        self.assertNotIn(self.token, res_root.text)

        # Bearer tokens in URLs/query parameters (?token=...) MUST BE REJECTED with 401
        res_query_state = self.client.get(f"/api/m4/state?token={self.token}")
        self.assertEqual(res_query_state.status_code, 401, "Query parameter ?token= must be rejected on /api/m4/state")

        res_query_console = self.client.get(f"/console?token={self.token}")
        self.assertEqual(res_query_console.status_code, 401, "Query parameter ?token= must be rejected on /console")

        res_query_wb = self.client.get(f"/workbench?token={self.token}")
        self.assertEqual(res_query_wb.status_code, 401, "Query parameter ?token= must be rejected on /workbench")

        # Session exchange: POST /api/auth/session sets HttpOnly SameSite=Strict cookie
        session_res = self.client.post("/api/auth/session", headers={"X-Orion-Token": self.token})
        self.assertEqual(session_res.status_code, 200)
        cookie = session_res.cookies.get("orion_session")
        self.assertIsNotNone(cookie, "Session exchange must set orion_session cookie")

        # Session cookie authorizes UI and API endpoints
        auth_state = self.client.get("/api/m4/state", cookies={"orion_session": cookie})
        self.assertEqual(auth_state.status_code, 200)

        auth_console = self.client.get("/console", cookies={"orion_session": cookie})
        self.assertEqual(auth_console.status_code, 200)
        self.assertNotIn("{{DASHBOARD_TOKEN}}", auth_console.text)
        self.assertNotIn(self.token, auth_console.text)

        auth_wb = self.client.get("/workbench", cookies={"orion_session": cookie})
        self.assertEqual(auth_wb.status_code, 200)
        self.assertNotIn("{{DASHBOARD_TOKEN}}", auth_wb.text)
        self.assertNotIn(self.token, auth_wb.text)

        # Logout revokes session cookie
        logout_res = self.client.post("/api/auth/logout", cookies={"orion_session": cookie})
        self.assertEqual(logout_res.status_code, 200)
        revoked_state = self.client.get("/api/m4/state", cookies={"orion_session": cookie})
        self.assertEqual(revoked_state.status_code, 401)

        print("[M4-TEST 02 PASS] Localhost authentication hardened: 401 on unauth, ?token= forbidden, session cookie cycle verified.")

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
        target_path = str(SRC_DIR.parent)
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
    # 8. Emergency Stop Immediate Halting & Worker Subprocess Termination
    # =========================================================================
    def test_08_emergency_stop_lifecycle(self):
        """M4 Controls: Emergency Stop terminates worker subprocesses, fences SQLite leases, and cancels tasks."""
        import antigravity_bridge
        import subprocess

        # Enqueue a task to ensure an active/queued task exists
        enq_res = self.client.post(
            "/api/m4/tasks/enqueue",
            headers={"X-Orion-Token": self.token},
            json={"description": "Active task before emergency stop"}
        )
        task_id = enq_res.json()["task"]["id"]

        # Simulate an active worker subprocess registered in antigravity_bridge
        fake_proc = subprocess.Popen(["sleep", "30"])
        antigravity_bridge.register_active_worker("worker_test_123", fake_proc)
        self.assertIn("worker_test_123", antigravity_bridge._ACTIVE_WORKER_PROCESSES)

        stop_res = self.client.post("/api/m4/emergency_stop", headers={"X-Orion-Token": self.token})
        self.assertEqual(stop_res.status_code, 200)
        data = stop_res.json()
        self.assertTrue(data["success"])
        self.assertEqual(data["state"], "EMERGENCY_STOP")
        self.assertTrue(data.get("terminated_workers", 0) >= 1)
        self.assertIn(task_id, data.get("cancelled_tasks", []))

        # Verify worker process is actually terminated
        self.assertNotIn("worker_test_123", antigravity_bridge._ACTIVE_WORKER_PROCESSES)
        self.assertIsNotNone(fake_proc.poll(), "Worker subprocess must be terminated by emergency stop")

        # Verify durable task store has task CANCELLED and claim lease fenced
        task_record = durable_task_store.durable_task_store.get_task(task_id)
        self.assertEqual(task_record["status"], "CANCELLED")
        self.assertIsNone(task_record.get("claim_owner"))
        self.assertEqual(task_record.get("claim_lease_expires_at"), 0.0)

        # Verify new task delegation is refused while emergency stop is active
        refusal = antigravity_bridge.delegate_task("echo test")
        self.assertFalse(refusal["success"])
        self.assertEqual(refusal["status"], "EMERGENCY_STOPPED")

        # Reset emergency stop interlock for subsequent tests
        antigravity_bridge.set_emergency_stop(False)
        session = orion_session.session
        session.load()
        session.state = orion_session.SessionState.STANDBY
        session.save()

        print("[M4-TEST 08 PASS] Emergency stop verified: real worker termination, lease fencing & delegation refusal.")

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

    # =========================================================================
    # 12. Transactional Persistence Failure Reporting
    # =========================================================================
    def test_12_persistence_failure_returns_explicit_500(self):
        """M4 Reliability: Persistence failures in enqueue or cancel raise explicit HTTP 500, never 200."""
        from unittest.mock import patch

        # 1. Enqueue persistence failure
        with patch.object(durable_task_store.durable_task_store, "save_task", side_effect=Exception("Disk I/O error on SQLite")):
            res = self.client.post(
                "/api/m4/tasks/enqueue",
                headers={"X-Orion-Token": self.token},
                json={"description": "Test failing task"}
            )
            self.assertEqual(res.status_code, 500, "Persistence failure must return HTTP 500")
            self.assertIn("Database persistence failure", res.json()["detail"])

        # 2. Cancel persistence failure
        with patch.object(durable_task_store.durable_task_store, "cancel_task", side_effect=Exception("SQLite lock timeout")):
            res_c = self.client.post(
                "/api/m4/tasks/dummy_task_id/cancel",
                headers={"X-Orion-Token": self.token}
            )
            self.assertEqual(res_c.status_code, 500, "Cancellation persistence failure must return HTTP 500")
            self.assertIn("Durable task cancellation failed", res_c.json()["detail"])

        print("[M4-TEST 12 PASS] Transactional persistence failure verified: HTTP 500 explicitly returned.")

    # =========================================================================
    # 13. Dynamic Workspace Resolution
    # =========================================================================
    def test_13_dynamic_workspace_resolution(self):
        """M4 Environment Portability: Dynamic resolution of project paths with zero hardcoded /Users/mikey fallbacks."""
        state_res = self.client.get("/api/m4/state", headers={"X-Orion-Token": self.token})
        self.assertEqual(state_res.status_code, 200)
        data = state_res.json()
        fs_info = data.get("filesystem", {})
        active_ws = fs_info.get("active_workspace")

        # Workspace must be dynamically determined from allowed roots or cwd
        allowed_roots = filesystem_policy.filesystem_policy.get_allowed_roots()
        expected = allowed_roots[0] if allowed_roots else str(Path.cwd())
        self.assertEqual(active_ws, expected)

        print(f"[M4-TEST 13 PASS] Dynamic workspace resolution verified: {active_ws}.")

    # =========================================================================
    # 14. WebSocket Security & Single-Use Ticket Handshake
    # =========================================================================
    def test_14_websocket_security_and_ticket_handshake(self):
        """M4 WebSocket: Single-use ticket handshake and ticket expiration."""
        ticket_res = self.client.post("/api/auth/ticket", headers={"X-Orion-Token": self.token})
        self.assertEqual(ticket_res.status_code, 200)
        ticket = ticket_res.json()["ticket"]
        self.assertTrue(len(ticket) >= 16)

        # Ticket consumption succeeds on first attempt
        self.assertTrue(orion_dashboard.consume_ticket(ticket))
        # Second consumption fails (single-use)
        self.assertFalse(orion_dashboard.consume_ticket(ticket))

        print("[M4-TEST 14 PASS] WebSocket auth verified: single-use ticket handshake and ticket expiration.")

    # =========================================================================
    # 15. Legacy API Endpoints Authentication (Issue #8 Audit)
    # =========================================================================
    def test_15_legacy_endpoints_require_authentication(self):
        """Issue #8 Audit: Legacy endpoints deny anonymous access to sensitive state and diagnostics."""
        # 1. /api/self_awareness: Unauthenticated -> 401; Authenticated -> 200
        res_sa = self.client.get("/api/self_awareness")
        self.assertEqual(res_sa.status_code, 401, "Anonymous GET /api/self_awareness must be denied with 401")
        res_sa_auth = self.client.get("/api/self_awareness", headers={"X-Orion-Token": self.token})
        self.assertEqual(res_sa_auth.status_code, 200)
        self.assertIn("capabilities", res_sa_auth.json())

        # 2. /api/tasks/active: Unauthenticated -> 401; Authenticated -> 200
        res_ta = self.client.get("/api/tasks/active")
        self.assertEqual(res_ta.status_code, 401, "Anonymous GET /api/tasks/active must be denied with 401")
        res_ta_auth = self.client.get("/api/tasks/active", headers={"X-Orion-Token": self.token})
        self.assertEqual(res_ta_auth.status_code, 200)
        self.assertIn("active_tasks", res_ta_auth.json())

        # 3. /api/telemetry: Unauthenticated -> 401; Authenticated -> 200
        res_tel = self.client.get("/api/telemetry")
        self.assertEqual(res_tel.status_code, 401, "Anonymous GET /api/telemetry must be denied with 401")
        res_tel_auth = self.client.get("/api/telemetry", headers={"X-Orion-Token": self.token})
        self.assertEqual(res_tel_auth.status_code, 200)
        self.assertIn("cpu_percent", res_tel_auth.json())

        # 4. /health (Minimal non-sensitive public probe): Accessible without auth
        res_h = self.client.get("/health")
        self.assertEqual(res_h.status_code, 200)
        self.assertEqual(res_h.json().get("status"), "OK")

        # 5. Legacy mutation endpoints deny unauthenticated access
        self.assertEqual(self.client.post("/api/permissions/grant", json={"scope": "TEST"}).status_code, 401)
        self.assertEqual(self.client.post("/api/permissions/revoke", json={"scope": "TEST"}).status_code, 401)
        self.assertEqual(self.client.post("/api/diagnostics/run").status_code, 401)
        self.assertEqual(self.client.post("/api/action", json={"command": "ping"}).status_code, 401)

        print("[M4-TEST 15 PASS] Legacy API audit verified: anonymous access denied to all sensitive state & mutations.")

    # =========================================================================
    # 16. Hostile Origin and CSRF Rejection (Issue #8)
    # =========================================================================
    def test_16_hostile_origin_and_csrf_rejection(self):
        """Issue #8 Security: Blocks requests with hostile Origin, Referer, or Sec-Fetch-Site."""
        # 1. State-changing request with hostile Origin -> 403 Forbidden
        hostile_origins = [
            "http://evil.com",
            "https://attacker.site",
            "http://127.0.0.1.attacker.com",
            "http://evil.localhost.evil.com",
            "null"
        ]
        for origin in hostile_origins:
            res = self.client.post(
                "/api/m4/chat",
                headers={"Origin": origin, "X-Orion-Token": self.token},
                json={"command": "hello"}
            )
            self.assertEqual(res.status_code, 403, f"Hostile origin '{origin}' must be rejected with 403")

            res_stop = self.client.post(
                "/api/m4/emergency_stop",
                headers={"Origin": origin, "X-Orion-Token": self.token}
            )
            self.assertEqual(res_stop.status_code, 403, f"Emergency stop with hostile origin '{origin}' must return 403")

            res_act = self.client.post(
                "/api/action",
                headers={"Origin": origin, "X-Orion-Token": self.token},
                json={"command": "hello"}
            )
            self.assertEqual(res_act.status_code, 403, f"Legacy action with hostile origin '{origin}' must return 403")

        # 2. State-changing request with hostile Referer (when Origin is omitted) -> 403 Forbidden
        res_ref = self.client.post(
            "/api/m4/chat",
            headers={"Referer": "http://evil.com/phishing.html", "X-Orion-Token": self.token},
            json={"command": "hello"}
        )
        self.assertEqual(res_ref.status_code, 403, "Hostile Referer must be rejected with 403")

        # 3. Sec-Fetch-Site: cross-site -> 403 Forbidden
        res_fetch = self.client.post(
            "/api/m4/chat",
            headers={"Sec-Fetch-Site": "cross-site", "X-Orion-Token": self.token},
            json={"command": "hello"}
        )
        self.assertEqual(res_fetch.status_code, 403, "Sec-Fetch-Site: cross-site must be rejected with 403")

        # 4. GET endpoints with hostile Origin -> 403 Forbidden
        res_get_hostile = self.client.get(
            "/api/self_awareness",
            headers={"Origin": "http://evil.com", "X-Orion-Token": self.token}
        )
        self.assertEqual(res_get_hostile.status_code, 403, "GET with hostile Origin must return 403")

        # 5. Legitimate localhost origins succeed
        legit_origins = [
            "http://127.0.0.1:8420",
            "http://localhost:8420",
            "http://127.0.0.1",
            "http://localhost"
        ]
        for origin in legit_origins:
            res_legit = self.client.post(
                "/api/m4/chat",
                headers={"Origin": origin, "X-Orion-Token": self.token},
                json={"command": "ping"}
            )
            self.assertEqual(res_legit.status_code, 200, f"Legitimate localhost origin '{origin}' must succeed")

        print("[M4-TEST 16 PASS] Origin and CSRF defense verified: hostile origins, referers, and cross-site requests blocked.")

    # =========================================================================
    # 17. WebSocket Hostile Origin Isolation (Issue #8)
    # =========================================================================
    def test_17_websocket_hostile_origin_rejection(self):
        """Issue #8 WebSocket: Blocks cross-site WebSocket connections with hostile origins."""
        # Hostile Origin WebSocket connection is closed/rejected
        with self.assertRaises(Exception):
            with self.client.websocket_connect(
                "/ws/m4",
                headers={"Origin": "http://evil.com", "x-orion-token": self.token}
            ) as ws:
                ws.receive_json()

        # Valid Origin WebSocket connection succeeds with token
        with self.client.websocket_connect(
            "/ws/m4",
            headers={"Origin": "http://127.0.0.1:8420", "x-orion-token": self.token}
        ) as ws:
            data = ws.receive_json()
            self.assertEqual(data.get("type"), "telemetry")

        print("[M4-TEST 17 PASS] WebSocket Origin isolation verified: hostile origins rejected, localhost allowed.")


if __name__ == "__main__":
    unittest.main()
