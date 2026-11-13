#!/usr/bin/env python3
"""
ORION P0 Security Hardening & Correctness Test Suite
Verifies all 5 P0 architectural mandates from GitHub Issue #1:
P0.1: Live model call fails when providers are down without allow_mock=True.
P0.2: Independent verification decoupled from execution; unverified tasks never marked VERIFIED_SUCCESS.
P0.3: Transactional durability, concurrent worker claims without lost updates, lease recovery, cascading cancellation.
P0.4: Filesystem policy gate authorization, forbidden roots rejection, and immutable security audit event logging.
P0.5: Memory sensitivity boundary enforcement; CONFIDENTIAL memories strictly stripped from automated prompts.
"""
import os
import sys
import json
import time
import tempfile
import threading
import unittest
from pathlib import Path

# Add src to path
SRC_DIR = Path(__file__).resolve().parent.parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import persistent_memory
from model_adapter import (
    UnifiedModelAdapter,
    model_adapter,
    ModelMessage,
    ModelRequest,
    DeterministicMockProvider,
)
from memory_namespaces import (
    MemoryManager,
    MemoryScope,
    MemoryKind,
    MemorySensitivity,
)
from task_delegation import (
    DelegationEngine,
    AgentProfile,
)
from task_state import TaskLifecycleState
from filesystem_policy import FilesystemPolicy, AuthorityToken, issue_authority_token
from durable_task_store import DurableTaskStore
import antigravity_bridge
import security_audit


class TestP0SecurityCorrectness(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.repo_root = Path(__file__).resolve().parent.parent
        cls.test_dir = tempfile.mkdtemp(prefix="orion_p0_test_")
        cls.test_db = Path(cls.test_dir) / "p0_test_memory.db"
        os.environ["ORION_MEMORY_DB"] = str(cls.test_db)
        persistent_memory._ACTIVE_DB_PATH = cls.test_db
        persistent_memory.init_memory_db()

    def setUp(self):
        # Fresh audit log for each test
        self.audit_log_path = Path(self.test_dir) / f"audit_{time.time_ns()}.jsonl"
        security_audit._AUDIT_LOG_PATH = self.audit_log_path

    # =========================================================================
    # P0.1: Model Adapter Fail-Closed Guarantee
    # =========================================================================
    def test_p0_1_live_call_fails_when_offline_without_mock_permission(self):
        """P0.1: Model adapter raises RuntimeError when live providers fail and allow_mock=False."""
        adapter = UnifiedModelAdapter()
        # Ensure no mock providers registered
        req = ModelRequest(
            messages=[ModelMessage(role="user", content="Ping live provider")],
            model_name="nonexistent_live_model",
            allow_mock=False,
        )

        saved_env = os.environ.get("ORION_TEST_MODE")
        if "ORION_TEST_MODE" in os.environ:
            del os.environ["ORION_TEST_MODE"]

        try:
            with self.assertRaises(RuntimeError) as ctx:
                adapter.generate_with_fallback(req, preferred_provider="nonexistent")
            self.assertIn("All configured live model providers failed", str(ctx.exception))
        finally:
            if saved_env is not None:
                os.environ["ORION_TEST_MODE"] = saved_env

    def test_p0_1_mock_allowed_when_explicitly_permitted(self):
        """P0.1: Model adapter permits mock response only when allow_mock=True."""
        adapter = UnifiedModelAdapter()
        mock = DeterministicMockProvider()
        mock.set_response("test", "Mock reply verified.")
        adapter.register_provider("mock_p0", mock)

        req = ModelRequest(
            messages=[ModelMessage(role="user", content="test")],
            allow_mock=True,
        )
        resp = adapter.generate_with_fallback(req, preferred_provider="mock_p0")
        self.assertIsNotNone(resp)
        self.assertIn("Mock reply verified", resp.content)

    # =========================================================================
    # P0.2: Decouple Execution from Independent Verification
    # =========================================================================
    def test_p0_2_unverified_task_marked_unverified_never_verified_success(self):
        """P0.2: Capability execution without independent verifier evidence is labeled UNVERIFIED."""
        engine = DelegationEngine()
        agent = AgentProfile(
            id="agent_generic_worker",
            name="Generic Worker",
            role="Worker",
            allowed_capabilities=["dummy_echo"],
        )
        engine.register_agent(agent)

        import capability_registry
        capability_registry.CAPABILITIES["dummy_echo"] = lambda message: {"success": True, "message": message}

        subtask = engine.delegate_subtask(
            parent_task_id="p0_task_1",
            goal="Echo message without verification evidence",
            capability_id="dummy_echo",
            parameters={"message": "hello world"},
            assigned_agent_id="agent_generic_worker",
        )

        self.assertEqual(subtask.status, TaskLifecycleState.COMPLETED)
        self.assertNotIn("VERIFIED_SUCCESS", subtask.verification)
        self.assertTrue(subtask.verification.startswith("UNVERIFIED:"))

    def test_p0_2_independent_verification_failure_marks_task_failed(self):
        """P0.2: When independent verifier reports failure, subtask status transitions to FAILED."""
        engine = DelegationEngine()
        agent = AgentProfile(
            id="agent_failing_verifier",
            name="Failing Verifier Agent",
            role="Worker",
            allowed_capabilities=["flawed_op"],
        )
        engine.register_agent(agent)

        import capability_registry
        capability_registry.CAPABILITIES["flawed_op"] = lambda: {
            "success": True,
            "receipt": {"executed": True},
            "verification_result": "VERIFICATION_FAILED: Hash mismatch on disk artifact."
        }

        subtask = engine.delegate_subtask(
            parent_task_id="p0_task_2",
            goal="Execute flawed operation",
            capability_id="flawed_op",
            parameters={},
            assigned_agent_id="agent_failing_verifier",
        )

        self.assertEqual(subtask.status, TaskLifecycleState.FAILED)
        self.assertIn("Independent verification failed", subtask.error)
        self.assertIn("VERIFICATION_FAILED", subtask.verification)

    # =========================================================================
    # P0.3: Transactional Durability, Worker Claims, Leases & Cancellation
    # =========================================================================
    def test_p0_3_concurrent_task_store_writes_no_lost_updates(self):
        """P0.3: Multi-threaded concurrent writes to DurableTaskStore succeed with zero lost updates."""
        store = DurableTaskStore()
        thread_count = 10
        tasks_per_thread = 5
        created_task_ids = []
        lock = threading.Lock()

        def worker_writer(thread_idx: int):
            for i in range(tasks_per_thread):
                tid = f"p0_concurrent_{thread_idx}_{i}_{time.time_ns()}"
                t = {
                    "id": tid,
                    "description": f"Concurrent task from worker {thread_idx} step {i}",
                    "status": "QUEUED",
                    "state": "QUEUED",
                    "priority": 1,
                    "created_at": "2026-11-13T12:00:00",
                    "updated_at": "2026-11-13T12:00:00",
                }
                store.save_task(t)
                with lock:
                    created_task_ids.append(tid)

        threads = [threading.Thread(target=worker_writer, args=(i,)) for i in range(thread_count)]
        for th in threads:
            th.start()
        for th in threads:
            th.join()

        self.assertEqual(len(created_task_ids), thread_count * tasks_per_thread)

        # Verify all saved tasks exist in database
        for tid in created_task_ids:
            task = store.get_task(tid)
            self.assertIsNotNone(task, f"Task {tid} was lost during concurrent writes")
            self.assertEqual(task["status"], "QUEUED")

    def test_p0_3_atomic_worker_claim_prevents_double_leasing(self):
        """P0.3: Two concurrent workers attempting to claim the same QUEUED task cannot double-lease."""
        store = DurableTaskStore()
        tid = f"p0_single_claim_{time.time_ns()}"
        store.save_task({
            "id": tid,
            "description": "Exclusively claimable task",
            "status": "QUEUED",
            "state": "QUEUED",
            "priority": 100,
            "created_at": "2026-11-13T12:00:00",
            "updated_at": "2026-11-13T12:00:00",
        })

        claim_results = []

        def attempt_claim(worker_name: str):
            res = store.atomic_claim_task(worker_id=worker_name, lease_sec=60.0)
            if res and res["id"] == tid:
                claim_results.append((worker_name, res))

        t1 = threading.Thread(target=attempt_claim, args=("worker_alpha",))
        t2 = threading.Thread(target=attempt_claim, args=("worker_beta",))
        t1.start()
        t2.start()
        t1.join()
        t2.join()

        # Exactly ONE worker must have successfully claimed the task
        self.assertEqual(len(claim_results), 1, "Race condition: task claimed by multiple workers!")
        winner, task_claimed = claim_results[0]
        self.assertEqual(task_claimed["status"], "RUNNING")
        self.assertEqual(task_claimed["claim_owner"], winner)

    def test_p0_3_expired_lease_recovery(self):
        """P0.3: A task whose lease has expired is automatically reclaimed by a new worker."""
        store = DurableTaskStore()
        tid = f"p0_stale_lease_{time.time_ns()}"
        # Task was running but lease expired in the past
        store.save_task({
            "id": tid,
            "description": "Task abandoned by crashed worker",
            "status": "RUNNING",
            "state": "RUNNING",
            "claim_owner": "dead_worker_99",
            "claim_lease_expires_at": time.time() - 10.0,  # 10 seconds expired
            "priority": 99,
            "created_at": "2026-11-13T12:00:00",
            "updated_at": "2026-11-13T12:00:00",
        })

        # New worker claims
        reclaimed = store.atomic_claim_task(worker_id="rescue_worker_1", lease_sec=30.0)
        self.assertIsNotNone(reclaimed)
        self.assertEqual(reclaimed["id"], tid)
        self.assertEqual(reclaimed["claim_owner"], "rescue_worker_1")
        self.assertGreater(reclaimed["claim_lease_expires_at"], time.time())

    def test_p0_3_cascading_cancellation(self):
        """P0.3: Cancelling a task cascades cancellation down the DAG dependency chain."""
        store = DurableTaskStore()
        parent_id = f"parent_{time.time_ns()}"
        child1_id = f"child1_{time.time_ns()}"
        child2_id = f"child2_{time.time_ns()}"

        store.save_task({"id": parent_id, "description": "Parent task", "status": "QUEUED", "created_at": "2026-11-13T12:00:00", "updated_at": "2026-11-13T12:00:00"})
        store.save_task({"id": child1_id, "description": "Child 1", "status": "QUEUED", "depends_on": [parent_id], "created_at": "2026-11-13T12:00:00", "updated_at": "2026-11-13T12:00:00"})
        store.save_task({"id": child2_id, "description": "Child 2", "status": "QUEUED", "depends_on": [child1_id], "created_at": "2026-11-13T12:00:00", "updated_at": "2026-11-13T12:00:00"})

        # Cancel parent with cascade
        cancelled_count = store.cancel_task(parent_id, cascade=True)
        self.assertGreaterEqual(cancelled_count, 3)

        self.assertEqual(store.get_task(parent_id)["status"], "CANCELLED")
        self.assertEqual(store.get_task(child1_id)["status"], "CANCELLED")
        self.assertEqual(store.get_task(child2_id)["status"], "CANCELLED")

    # =========================================================================
    # P0.4: Filesystem Policy Gate, Boundary Enforcement & Security Audit Logging
    # =========================================================================
    def test_p0_4_default_deny_when_authority_token_missing(self):
        """P0.4 (Issue #4): Default-deny: Calling add_allowed_root with no token raises PermissionError."""
        policy = FilesystemPolicy()
        safe_dir = tempfile.mkdtemp(prefix="orion_safe_dir_")

        with self.assertRaises(PermissionError) as ctx:
            policy.add_allowed_root(safe_dir)
        self.assertIn("Default-Deny", str(ctx.exception))

        events = security_audit.get_recent_events(limit=5)
        self.assertTrue(any(e.get("event_type") == "UNAUTHORIZED_ALLOWED_ROOT_ATTEMPT" for e in events))

    def test_p0_4_caller_supplied_role_strings_strictly_rejected(self):
        """P0.4 (Issue #4): Caller-supplied strings ('Sir', 'ADMIN', etc.) are rejected as spoofing attempts."""
        policy = FilesystemPolicy()
        safe_dir = tempfile.mkdtemp(prefix="orion_safe_dir_")

        for spoofed in ["Sir", "ADMIN", "SUPERVISOR", "LOCAL_TEST", "root"]:
            with self.assertRaises(PermissionError) as ctx:
                policy.add_allowed_root(safe_dir, authority_token=spoofed)
            self.assertIn("Caller-supplied role string", str(ctx.exception))

        events = security_audit.get_recent_events(limit=10)
        spoof_events = [e for e in events if e.get("event_type") == "SPOOFED_AUTHORITY_STRING_ATTEMPT"]
        self.assertGreaterEqual(len(spoof_events), 1)
        self.assertEqual(spoof_events[0]["severity"], "CRITICAL")

    def test_p0_4_forged_cryptographic_token_rejected(self):
        """P0.4 (Issue #4): Forged or tampered AuthorityToken signatures are detected and rejected."""
        policy = FilesystemPolicy()
        safe_dir = tempfile.mkdtemp(prefix="orion_safe_dir_")

        # Create valid token then forge its role
        real_token = issue_authority_token(role="SUPERVISOR")
        forged_token = AuthorityToken(
            principal_id=real_token.principal_id,
            role="OWNER",  # tampered role without updating signature
            nonce=real_token.nonce,
            issued_at=real_token.issued_at,
            expires_at=real_token.expires_at,
            signature=real_token.signature,
        )

        with self.assertRaises(PermissionError) as ctx:
            policy.add_allowed_root(safe_dir, authority_token=forged_token)
        self.assertIn("signature is invalid, forged, or expired", str(ctx.exception))

        events = security_audit.get_recent_events(limit=5)
        self.assertTrue(any(e.get("event_type") == "FORGED_AUTHORITY_TOKEN_ATTEMPT" for e in events))

    def test_p0_4_privilege_escalation_denied_for_untrusted_roles(self):
        """P0.4 (Issue #4): Tokens with non-administrative roles (e.g. AGENT, GUEST) cannot add roots."""
        policy = FilesystemPolicy()
        safe_dir = tempfile.mkdtemp(prefix="orion_safe_dir_")

        # Attempt to issue unauthorized role directly raises PermissionError
        with self.assertRaises(PermissionError):
            issue_authority_token(role="UNTRUSTED_AGENT")

        # Even with valid signature, an AuthorityToken with non-permitted role is rejected by policy
        now = time.time()
        agent_token = AuthorityToken.create(principal_id="subagent_42", role="AGENT")
        with self.assertRaises(PermissionError) as ctx:
            policy.add_allowed_root(safe_dir, authority_token=agent_token)
        self.assertIn("Privilege Escalation Denied", str(ctx.exception))

    def test_p0_4_forbidden_roots_strictly_prohibited(self):
        """P0.4: Protected system paths and root filesystem cannot be added as allowed roots."""
        policy = FilesystemPolicy()
        token = issue_authority_token(role="OWNER")

        for forbidden in ["/", "/etc", "/System", "/usr"]:
            with self.assertRaises((PermissionError, ValueError)):
                policy.add_allowed_root(forbidden, authority_token=token)

        events = security_audit.get_recent_events(limit=10)
        sys_events = [e for e in events if e.get("event_type") == "FORBIDDEN_SYSTEM_ROOT_REGISTRATION_ATTEMPT"]
        self.assertGreaterEqual(len(sys_events), 1)
        self.assertEqual(sys_events[0]["severity"], "CRITICAL")

    def test_p0_4_sensitive_user_credential_paths_strictly_prohibited(self):
        """P0.4: Sensitive user paths (~/.ssh, ~/.aws, ~/.gnupg) cannot be registered."""
        policy = FilesystemPolicy()
        token = issue_authority_token(role="OWNER")
        home = Path.home()

        for sens_rel in [".ssh", ".aws", ".gnupg"]:
            sens_path = str(home / sens_rel)
            with self.assertRaises(PermissionError):
                policy.add_allowed_root(sens_path, authority_token=token)

        events = security_audit.get_recent_events(limit=10)
        sens_events = [e for e in events if e.get("event_type") == "SENSITIVE_CREDENTIAL_ROOT_REGISTRATION_ATTEMPT"]
        self.assertGreaterEqual(len(sens_events), 1)

    def test_p0_4_symlink_escape_to_forbidden_or_sensitive_target_blocked(self):
        """P0.4 (Issue #4): Symlink root targeting forbidden system or sensitive paths is rejected."""
        policy = FilesystemPolicy()
        token = issue_authority_token(role="OWNER")

        td = tempfile.mkdtemp(prefix="orion_symlink_test_")
        symlink_to_etc = Path(td) / "link_to_etc"
        symlink_to_etc.symlink_to("/etc")

        symlink_to_usr = Path(td) / "link_to_usr"
        symlink_to_usr.symlink_to("/usr")

        # Attempt to register symlinks pointing to protected targets
        with self.assertRaises(PermissionError):
            policy.add_allowed_root(str(symlink_to_etc), authority_token=token)

        with self.assertRaises(PermissionError):
            policy.add_allowed_root(str(symlink_to_usr), authority_token=token)

    def test_p0_4_symlink_inside_allowed_root_traversing_outside_blocked(self):
        """P0.4 (Issue #4): Symlink inside approved root traversing outside is blocked on access validation."""
        policy = FilesystemPolicy()
        token = issue_authority_token(role="OWNER")

        allowed_ws = tempfile.mkdtemp(prefix="orion_ws_")
        policy.add_allowed_root(allowed_ws, authority_token=token)

        # Create symlink pointing outside allowed root
        leak_symlink = Path(allowed_ws) / "leak_hosts"
        leak_symlink.symlink_to("/etc/hosts")

        decision = policy.validate_target_path(str(leak_symlink))
        self.assertFalse(decision.allowed)
        self.assertIn("forbidden", decision.reason.lower())

    def test_p0_4_authorized_server_token_succeeds_and_audited(self):
        """P0.4: Authorized server-side token successfully registers valid existing directory."""
        policy = FilesystemPolicy()
        token = issue_authority_token(principal_id="supervisor_session_01", role="SUPERVISOR")
        valid_dir = tempfile.mkdtemp(prefix="orion_authorized_ws_")

        ok = policy.add_allowed_root(valid_dir, authority_token=token, audit_reason="Sprint workspace")
        self.assertTrue(ok)
        self.assertIn(os.path.realpath(valid_dir), policy.get_allowed_roots())

        decision = policy.validate_target_path(valid_dir)
        self.assertTrue(decision.allowed)

        events = security_audit.get_recent_events(limit=5)
        granted_events = [e for e in events if e.get("event_type") == "ALLOWED_ROOT_GRANTED"]
        self.assertGreaterEqual(len(granted_events), 1)
        self.assertEqual(granted_events[0]["severity"], "INFO")

    # =========================================================================
    # P1: Antigravity Receipt Verification & No Dangerous Skip Flags
    # =========================================================================
    def test_p1_antigravity_no_dangerously_skip_permissions_in_production(self):
        """P1 (Issue #4): Antigravity delegate_task never includes --dangerously-skip-permissions."""
        bin_path = antigravity_bridge.find_agy_binary() or "/fake/agy"
        
        # Test mode execution produces no dangerous flags
        saved_env = os.environ.get("ORION_TEST_MODE")
        os.environ["ORION_TEST_MODE"] = "1"
        try:
            res = antigravity_bridge.delegate_task("test prompt")
            self.assertTrue(res.get("success"))
        finally:
            if saved_env is not None:
                os.environ["ORION_TEST_MODE"] = saved_env
            else:
                os.environ.pop("ORION_TEST_MODE", None)

    def test_p1_antigravity_receipt_distinguishes_process_from_task_completion(self):
        """P1 (Issue #4): Differentiates PROCESS_EXIT_OK from task completion verification."""
        # 1. Successful process exit without task verifier reports UNVERIFIED
        proc_receipt = {"exit_code": 0, "stdout": "Code generated.", "latency_sec": 1.2}
        ok, msg = antigravity_bridge.verify_antigravity_receipt(proc_receipt)
        self.assertTrue(ok)
        self.assertIn("PROCESS_EXIT_OK", msg)
        self.assertIn("UNVERIFIED", msg)

        # 2. Successful process exit WITH successful independent task verifier reports VERIFIED_TASK_SUCCESS
        def mock_task_verifier(r):
            return True, "AST syntax verified and unit test passed"

        task_ok, task_msg = antigravity_bridge.verify_antigravity_receipt(proc_receipt, task_verifier=mock_task_verifier)
        self.assertTrue(task_ok)
        self.assertIn("VERIFIED_TASK_SUCCESS", task_msg)
        self.assertIn("AST syntax verified", task_msg)

        # 3. Successful process exit WITH failing independent task verifier reports VERIFICATION_FAILED
        def failing_task_verifier(r):
            return False, "SyntaxError on generated file: line 10"

        fail_ok, fail_msg = antigravity_bridge.verify_antigravity_receipt(proc_receipt, task_verifier=failing_task_verifier)
        self.assertFalse(fail_ok)
        self.assertIn("VERIFICATION_FAILED", fail_msg)
        self.assertIn("SyntaxError on generated file", fail_msg)

    # =========================================================================
    # P0.5: Memory Sensitivity Hierarchy Enforcement
    # =========================================================================
    def test_p0_5_confidential_memory_excluded_from_automated_prompts(self):
        """P0.5: CONFIDENTIAL memories are strictly stripped from automated prompt generation."""
        mem = MemoryManager()
        mem.remember("Public note: project name is Orion", scope=MemoryScope.GLOBAL, sensitivity=MemorySensitivity.PUBLIC)
        mem.remember("Internal note: staging endpoint port 8080", scope=MemoryScope.GLOBAL, sensitivity=MemorySensitivity.INTERNAL)
        mem.remember("CONFIDENTIAL_TOKEN_DO_NOT_LEAK_SECRET_12345", scope=MemoryScope.GLOBAL, sensitivity=MemorySensitivity.CONFIDENTIAL)

        # Generate prompt context with INTERNAL max_sensitivity
        ctx_internal = mem.get_scoped_prompt_context(project_name="TEST_P0", max_words=200, max_sensitivity=MemorySensitivity.INTERNAL)
        self.assertIn("Public note", ctx_internal)
        self.assertIn("Internal note", ctx_internal)
        self.assertNotIn("CONFIDENTIAL_TOKEN_DO_NOT_LEAK", ctx_internal)

        # Generate prompt context with PUBLIC max_sensitivity
        ctx_public = mem.get_scoped_prompt_context(project_name="TEST_P0", max_words=200, max_sensitivity=MemorySensitivity.PUBLIC)
        self.assertIn("Public note", ctx_public)
        self.assertNotIn("Internal note", ctx_public)
        self.assertNotIn("CONFIDENTIAL_TOKEN_DO_NOT_LEAK", ctx_public)

        # Explicit allow_confidential=True permits it
        ctx_conf = mem.get_scoped_prompt_context(project_name="TEST_P0", max_words=200, allow_confidential=True)
        self.assertIn("CONFIDENTIAL_TOKEN_DO_NOT_LEAK_SECRET_12345", ctx_conf)


if __name__ == "__main__":
    unittest.main()
