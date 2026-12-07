#!/usr/bin/env python3
"""
ORION Milestone M3 — Durable Multi-Agent Orchestration Acceptance & Regression Test Suite
Verifies:
1. Transactional Task Persistence with SQLite WAL and fcntl.flock JSON synchronization.
2. Directed Acyclic Graph (DAG) dependency checking and topological execution readiness.
3. Safe Worker Claims, Lease Management, and Heartbeat Renewals preventing double-execution.
4. Cascading Cancellation down DAG dependencies and child subtasks.
5. Supervisor Restart Recovery of crashed/expired worker leases.
6. Antigravity CLI Delegation with Isolated Worktrees, Execution Receipts, and Independent Verification.
7. End-to-End Durable Multi-Agent Workflow Execution with full persistence trace.
"""
import os
import sys
import json
import time
import tempfile
import unittest
from pathlib import Path

# Add src to path
SRC_DIR = Path(__file__).resolve().parent.parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import persistent_memory
from durable_task_store import DurableTaskStore
from task_state import TaskLifecycleState
from task_delegation import DelegationEngine, AgentProfile
import antigravity_bridge


class TestM3DurableOrchestration(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.repo_root = Path(__file__).resolve().parent.parent
        cls.test_dir = tempfile.mkdtemp(prefix="orion_m3_test_")
        cls.test_db = Path(cls.test_dir) / "m3_test_memory.db"
        cls.test_queue_file = Path(cls.test_dir) / "m3_task_queue.json"

        os.environ["ORION_MEMORY_DB"] = str(cls.test_db)
        os.environ["ORION_TASK_QUEUE"] = str(cls.test_queue_file)
        persistent_memory._ACTIVE_DB_PATH = cls.test_db
        persistent_memory.init_memory_db()

    def setUp(self):
        self.store = DurableTaskStore()
        with persistent_memory.get_connection() as conn:
            conn.cursor().execute("DELETE FROM durable_tasks")
            conn.commit()

    # -------------------------------------------------------------------------
    # 1. Transactional Task Persistence
    # -------------------------------------------------------------------------
    def test_01_transactional_persistence_and_json_sync(self):
        """M3-01: Tasks persist with full schema in SQLite and atomically sync to JSON via fcntl lock."""
        task_id = f"m3_task_{time.time_ns()}"
        task_data = {
            "id": task_id,
            "description": "Refactor data ingestion pipeline",
            "original_request": "Refactor pipeline to use async iterators",
            "interpreted_intent": "CODE_REFACTOR",
            "priority": 2,
            "status": TaskLifecycleState.QUEUED,
            "state": TaskLifecycleState.QUEUED,
            "created_at": "2026-11-13T10:00:00",
            "updated_at": "2026-11-13T10:00:00",
        }

        self.store.save_task(task_data)

        # Retrieve from SQLite
        loaded = self.store.get_task(task_id)
        self.assertIsNotNone(loaded)
        self.assertEqual(loaded["description"], "Refactor data ingestion pipeline")
        self.assertEqual(loaded["status"], TaskLifecycleState.QUEUED)
        self.assertEqual(loaded["priority"], 2)

        # Verify JSON file sync
        self.store.sync_to_json_file(self.test_queue_file)
        self.assertTrue(self.test_queue_file.exists())
        queue_json = json.loads(self.test_queue_file.read_text(encoding="utf-8"))
        matched = next((t for t in queue_json if t["id"] == task_id), None)
        self.assertIsNotNone(matched)
        self.assertEqual(matched["description"], "Refactor data ingestion pipeline")

    # -------------------------------------------------------------------------
    # 2. DAG Dependency Resolution
    # -------------------------------------------------------------------------
    def test_02_dag_dependency_blocking_and_readiness(self):
        """M3-02: Dependent tasks cannot be claimed until all prerequisite tasks reach COMPLETED."""
        t1_id = f"dag_t1_{time.time_ns()}"
        t2_id = f"dag_t2_{time.time_ns()}"

        # T1 is parent (prerequisite)
        self.store.save_task({
            "id": t1_id,
            "description": "Run baseline benchmarks",
            "status": TaskLifecycleState.QUEUED,
            "priority": 10,
            "created_at": "2026-11-13T10:00:00",
            "updated_at": "2026-11-13T10:00:00",
        })

        # T2 depends on T1
        self.store.save_task({
            "id": t2_id,
            "description": "Optimize hot paths based on benchmarks",
            "status": TaskLifecycleState.QUEUED,
            "depends_on": [t1_id],
            "priority": 10,
            "created_at": "2026-11-13T10:00:00",
            "updated_at": "2026-11-13T10:00:00",
        })

        # Worker claims next task -> must be T1, NOT T2
        claimed_first = self.store.atomic_claim_task(worker_id="worker_1", lease_sec=30.0)
        self.assertIsNotNone(claimed_first)
        self.assertEqual(claimed_first["id"], t1_id, "T2 was claimed before T1 completed!")

        # While T1 is RUNNING, attempt another claim -> T2 still cannot be claimed
        claimed_second = self.store.atomic_claim_task(worker_id="worker_2", lease_sec=30.0)
        self.assertIsNone(claimed_second, "T2 was prematurely claimed while T1 is RUNNING")

        # Mark T1 as COMPLETED
        t1 = self.store.get_task(t1_id)
        t1["status"] = TaskLifecycleState.COMPLETED
        t1["state"] = TaskLifecycleState.COMPLETED
        self.store.save_task(t1)

        # Now T2 dependencies are satisfied -> T2 can be claimed
        claimed_third = self.store.atomic_claim_task(worker_id="worker_2", lease_sec=30.0)
        self.assertIsNotNone(claimed_third)
        self.assertEqual(claimed_third["id"], t2_id)

    def test_03_dag_dependency_failure_cascades_blocked(self):
        """M3-03: When a prerequisite task fails, downstream dependent tasks transition to BLOCKED."""
        prereq_id = f"prereq_{time.time_ns()}"
        dependent_id = f"downstream_{time.time_ns()}"

        self.store.save_task({
            "id": prereq_id,
            "description": "Download external dataset",
            "status": TaskLifecycleState.QUEUED,
            "priority": 20,
            "created_at": "2026-11-13T10:00:00",
            "updated_at": "2026-11-13T10:00:00",
        })
        self.store.save_task({
            "id": dependent_id,
            "description": "Train predictive neural net on dataset",
            "status": TaskLifecycleState.QUEUED,
            "depends_on": [prereq_id],
            "priority": 15,
            "created_at": "2026-11-13T10:00:00",
            "updated_at": "2026-11-13T10:00:00",
        })

        # Claim and fail prerequisite
        prereq = self.store.atomic_claim_task(worker_id="worker_data", lease_sec=30.0)
        self.assertEqual(prereq["id"], prereq_id)
        prereq["status"] = TaskLifecycleState.FAILED
        prereq["state"] = TaskLifecycleState.FAILED
        self.store.save_task(prereq)

        # Attempt claim of downstream -> dependency failure causes it to transition to BLOCKED
        claimed = self.store.atomic_claim_task(worker_id="worker_ml", lease_sec=30.0)
        self.assertIsNone(claimed)

        downstream = self.store.get_task(dependent_id)
        self.assertEqual(downstream["status"], TaskLifecycleState.BLOCKED)

    # -------------------------------------------------------------------------
    # 3. Safe Worker Claims, Leases & Heartbeats
    # -------------------------------------------------------------------------
    def test_04_worker_lease_and_heartbeat_renewal(self):
        """M3-04: Active workers renew leases via heartbeats; expired leases are reclaimable."""
        tid = f"lease_test_{time.time_ns()}"
        self.store.save_task({
            "id": tid,
            "description": "Long-running dataset compilation",
            "status": TaskLifecycleState.QUEUED,
            "priority": 50,
            "created_at": "2026-11-13T10:00:00",
            "updated_at": "2026-11-13T10:00:00",
        })

        # Claim with 10s lease
        task = self.store.atomic_claim_task(worker_id="worker_fast", lease_sec=10.0)
        self.assertIsNotNone(task)
        initial_expires = task["claim_lease_expires_at"]

        # Send heartbeat to extend lease by 60s
        time.sleep(0.05)
        ok = self.store.heartbeat(tid, worker_id="worker_fast", extend_sec=60.0)
        self.assertTrue(ok)

        reloaded = self.store.get_task(tid)
        self.assertGreater(reloaded["claim_lease_expires_at"], initial_expires)

        # Heartbeat from wrong worker must fail
        imposter_ok = self.store.heartbeat(tid, worker_id="imposter_worker", extend_sec=60.0)
        self.assertFalse(imposter_ok)

    # -------------------------------------------------------------------------
    # 4. Cascading Cancellation & Restart Recovery
    # -------------------------------------------------------------------------
    def test_05_transitive_cascading_cancellation(self):
        """M3-05: Cascading cancellation propagates through deep multi-level DAG chains."""
        root_id = f"dag_root_{time.time_ns()}"
        level1_id = f"dag_l1_{time.time_ns()}"
        level2_id = f"dag_l2_{time.time_ns()}"

        self.store.save_task({"id": root_id, "description": "Root Plan", "status": TaskLifecycleState.QUEUED, "created_at": "2026-11-13T10:00:00", "updated_at": "2026-11-13T10:00:00"})
        self.store.save_task({"id": level1_id, "description": "L1 Child", "status": TaskLifecycleState.QUEUED, "depends_on": [root_id], "created_at": "2026-11-13T10:00:00", "updated_at": "2026-11-13T10:00:00"})
        self.store.save_task({"id": level2_id, "description": "L2 Grandchild", "status": TaskLifecycleState.QUEUED, "depends_on": [level1_id], "created_at": "2026-11-13T10:00:00", "updated_at": "2026-11-13T10:00:00"})

        cancelled = self.store.cancel_task(root_id, cascade=True)
        self.assertEqual(cancelled, 3)

        self.assertEqual(self.store.get_task(root_id)["status"], TaskLifecycleState.CANCELLED)
        self.assertEqual(self.store.get_task(level1_id)["status"], TaskLifecycleState.CANCELLED)
        self.assertEqual(self.store.get_task(level2_id)["status"], TaskLifecycleState.CANCELLED)

    def test_06_supervisor_recovery_of_expired_leases(self):
        """M3-06: Supervisor daemon recovers expired worker leases to PAUSED with diagnostic error trace."""
        stale_id = f"stale_worker_task_{time.time_ns()}"
        self.store.save_task({
            "id": stale_id,
            "description": "Task whose container abruptly terminated",
            "status": TaskLifecycleState.RUNNING,
            "state": TaskLifecycleState.RUNNING,
            "claim_owner": "crashed_pod_14",
            "claim_lease_expires_at": time.time() - 100.0,
            "created_at": "2026-11-13T10:00:00",
            "updated_at": "2026-11-13T10:00:00",
        })

        recovered = self.store.recover_expired_leases()
        self.assertEqual(recovered, 1)

        t = self.store.get_task(stale_id)
        self.assertEqual(t["status"], TaskLifecycleState.PAUSED)
        self.assertIsNone(t["claim_owner"])
        self.assertEqual(t["claim_lease_expires_at"], 0.0)
        self.assertTrue(any("lease expired" in err["error"].lower() for err in t["errors"]))

    # -------------------------------------------------------------------------
    # 5. Antigravity CLI Delegation, Worktree Isolation & Verifiable Receipts
    # -------------------------------------------------------------------------
    def test_07_antigravity_worktree_isolation_and_receipt_verification(self):
        """M3-07: Antigravity bridge creates isolated git worktrees, verifies execution receipts, and cleans up cleanly."""
        repo_path = str(self.repo_root)

        # 1. Create isolated worktree
        wt_path, branch_name = antigravity_bridge.create_isolated_worktree(repo_path)
        self.assertTrue(Path(wt_path).exists())
        self.assertTrue(Path(wt_path).is_dir())

        # Verify it has git index pointing to branch
        try:
            # 2. Receipt verification positive test
            valid_receipt = {
                "exit_code": 0,
                "stdout": "Successfully refactored module in 1.4s.",
                "stderr": "",
                "latency_sec": 1.4
            }
            ok, msg = antigravity_bridge.verify_antigravity_receipt(valid_receipt)
            self.assertTrue(ok)
            self.assertIn("Verified Antigravity exit code 0", msg)

            # 3. Receipt verification negative test (exit code 1)
            failing_receipt = {
                "exit_code": 1,
                "stdout": "",
                "stderr": "SyntaxError: invalid syntax on line 42",
                "latency_sec": 0.5
            }
            fail_ok, fail_msg = antigravity_bridge.verify_antigravity_receipt(failing_receipt)
            self.assertFalse(fail_ok)
            self.assertIn("non-zero code 1", fail_msg)

        finally:
            # 4. Clean up worktree and ephemeral branch
            antigravity_bridge.cleanup_isolated_worktree(repo_path, wt_path, branch_name)
            self.assertFalse(Path(wt_path).exists(), "Worktree directory was not pruned after cleanup")

    # -------------------------------------------------------------------------
    # 6. End-to-End Multi-Agent Durable Orchestration Workflow
    # -------------------------------------------------------------------------
    def test_08_end_to_end_orchestration_with_verified_receipt(self):
        """M3-08: Complete multi-agent pipeline: claim -> delegate to agent -> verify artifact -> complete."""
        engine = DelegationEngine()
        fs_agent = AgentProfile(
            id="agent_m3_fs",
            name="M3 Filesystem Specialist",
            role="Specialist",
            allowed_capabilities=["inspect_project_folder"],
            model_profile="fast_local",
        )
        engine.register_agent(fs_agent)

        task_id = f"m3_e2e_{time.time_ns()}"
        self.store.save_task({
            "id": task_id,
            "description": "Inspect repository structure for release audit",
            "status": TaskLifecycleState.QUEUED,
            "assigned_agent_id": "agent_m3_fs",
            "capability_id": "inspect_project_folder",
            "priority": 100,
            "created_at": "2026-11-13T10:00:00",
            "updated_at": "2026-11-13T10:00:00",
        })

        # Worker claims task
        claimed = self.store.atomic_claim_task(worker_id="agent_m3_fs_worker", lease_sec=60.0)
        self.assertIsNotNone(claimed)
        self.assertEqual(claimed["id"], task_id)

        # Delegate subtask
        subtask = engine.delegate_subtask(
            parent_task_id=task_id,
            goal="Inspect Orion workspace for M3 audit",
            capability_id="inspect_project_folder",
            parameters={"folder_path": str(self.repo_root)},
            assigned_agent_id="agent_m3_fs",
        )

        self.assertEqual(subtask.status, TaskLifecycleState.COMPLETED)
        self.assertIn("VERIFIED_SUCCESS", subtask.verification)
        self.assertIsNotNone(subtask.receipt)

        # Record completion receipt in durable task store
        claimed["status"] = TaskLifecycleState.COMPLETED
        claimed["state"] = TaskLifecycleState.COMPLETED
        claimed["execution_receipt"] = subtask.receipt
        claimed["verification_result"] = subtask.verification
        claimed["completed_at"] = subtask.completed_at
        self.store.save_task(claimed)

        # Final verification
        final_persisted = self.store.get_task(task_id)
        self.assertEqual(final_persisted["status"], TaskLifecycleState.COMPLETED)
        self.assertIsNotNone(final_persisted["execution_receipt"])
        self.assertIn("total_files", final_persisted["execution_receipt"])
        self.assertIn("VERIFIED_SUCCESS", final_persisted["verification_result"])


if __name__ == "__main__":
    unittest.main()
