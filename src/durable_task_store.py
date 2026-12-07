#!/usr/bin/env python3
"""
ORION Durable Task Store & Concurrency Gate (Milestone M3)
Implements:
- Transactional SQLite persistence for tasks, DAG dependencies, claims, and leases
- Safe atomic worker claims preventing race conditions
- Heartbeat tracking and automatic lease renewal
- Cascading task cancellation across dependency graphs
- Crash/restart recovery of expired worker leases
- Atomic JSON export with fcntl.flock to preserve legacy queue file compatibility
- Strict error propagation: persistence failures are never silently swallowed
"""
import os
import sys
import json
import time
import fcntl
import sqlite3
from pathlib import Path
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import List, Dict, Optional, Any, Tuple
from contextlib import contextmanager
from uuid import uuid4

# Add src to path
SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import persistent_memory
from task_state import TaskLifecycleState


DEFAULT_QUEUE_FILE = Path.home() / ".openjarvis/.state/task_queue.json"


def init_durable_task_table():
    """Ensure the durable_tasks table exists in SQLite memory."""
    with persistent_memory.get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS durable_tasks (
                id TEXT PRIMARY KEY,
                goal_id TEXT,
                parent_id TEXT,
                description TEXT NOT NULL,
                original_request TEXT,
                interpreted_intent TEXT,
                assigned_agent_id TEXT,
                capability_id TEXT,
                status TEXT NOT NULL DEFAULT 'QUEUED',
                state TEXT NOT NULL DEFAULT 'QUEUED',
                priority INTEGER DEFAULT 1,
                depends_on_json TEXT DEFAULT '[]',
                claim_owner TEXT,
                claim_lease_expires_at REAL DEFAULT 0,
                heartbeat_at REAL DEFAULT 0,
                subtasks_json TEXT DEFAULT '[]',
                plan_json TEXT DEFAULT '[]',
                completed_steps_json TEXT DEFAULT '[]',
                pending_steps_json TEXT DEFAULT '[]',
                execution_receipt_json TEXT,
                verification_result TEXT,
                errors_json TEXT DEFAULT '[]',
                retries INTEGER DEFAULT 0,
                max_retries INTEGER DEFAULT 3,
                idempotency_key TEXT,
                required_permissions_json TEXT DEFAULT '[]',
                final_output_path TEXT,
                created_at TEXT NOT NULL,
                started_at TEXT,
                completed_at TEXT,
                updated_at TEXT NOT NULL
            )
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_durable_tasks_status ON durable_tasks (status)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_durable_tasks_idemp ON durable_tasks (idempotency_key)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_durable_tasks_parent ON durable_tasks (parent_id)")
        conn.commit()


def _row_to_task_dict(row: sqlite3.Row) -> Dict[str, Any]:
    """Convert SQLite row into standard Orion task dictionary."""
    d = dict(row)
    
    # Parse JSON fields safely
    for field_name, default_val in [
        ("depends_on_json", []),
        ("subtasks_json", []),
        ("plan_json", []),
        ("completed_steps_json", []),
        ("pending_steps_json", []),
        ("errors_json", []),
        ("required_permissions_json", []),
    ]:
        raw = d.get(field_name)
        clean_key = field_name.replace("_json", "")
        try:
            d[clean_key] = json.loads(raw) if raw else default_val
        except Exception:
            d[clean_key] = default_val

    # Parse execution_receipt
    raw_receipt = d.get("execution_receipt_json")
    try:
        d["execution_receipt"] = json.loads(raw_receipt) if raw_receipt else None
    except Exception:
        d["execution_receipt"] = None

    d["subtasks"] = d.get("subtasks", [])
    d["plan"] = d.get("plan", d["subtasks"])
    d["current_step"] = len(d.get("completed_steps", []))
    d["current_step_index"] = d["current_step"]
    return d


class DurableTaskStore:
    """
    Transactional task store backed by SQLite with atomic worker leases,
    dependency graphs, and crash recovery.
    """

    def __init__(self):
        init_durable_task_table()

    def sync_to_json_file(self, target_path: Optional[Path] = None):
        """
        Export current tasks to task_queue.json using atomic tempfile write and fcntl lock.
        Guarantees that external readers never see partial or corrupted JSON.
        """
        qf = target_path or Path(os.environ.get("ORION_TASK_QUEUE", str(DEFAULT_QUEUE_FILE)))
        qf.parent.mkdir(parents=True, exist_ok=True)
        lock_file = qf.with_suffix(".lock")

        tasks = self.list_tasks(limit=100)

        # Atomic write via lock and replace
        try:
            with open(lock_file, "w") as lf:
                fcntl.flock(lf, fcntl.LOCK_EX)
                try:
                    tmp_file = qf.with_suffix(".tmp")
                    tmp_file.write_text(json.dumps(tasks, indent=2), encoding="utf-8")
                    os.replace(tmp_file, qf)
                finally:
                    fcntl.flock(lf, fcntl.LOCK_UN)
        except Exception as e:
            # Re-raise explicit persistence failure per P0 requirements
            raise IOError(f"Failed to atomically synchronize task queue JSON: {e}")

    def save_task(self, task_dict: Dict[str, Any]) -> Dict[str, Any]:
        """
        Transactionally create or update a task record.
        Raises explicit exceptions on failure.
        """
        t_id = task_dict.get("id")
        if not t_id:
            raise ValueError("Task dictionary must contain a non-empty 'id'.")

        now = datetime.now().isoformat()
        created_at = task_dict.get("created_at") or now
        updated_at = now

        depends_on = json.dumps(task_dict.get("depends_on", []))
        subtasks = json.dumps(task_dict.get("subtasks", []))
        plan = json.dumps(task_dict.get("plan", task_dict.get("subtasks", [])))
        completed = json.dumps(task_dict.get("completed_steps", []))
        pending = json.dumps(task_dict.get("pending_steps", []))
        errors = json.dumps(task_dict.get("errors", []))
        permissions = json.dumps(task_dict.get("required_permissions", []))
        receipt = json.dumps(task_dict.get("execution_receipt")) if task_dict.get("execution_receipt") else None

        with persistent_memory.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO durable_tasks (
                    id, goal_id, parent_id, description, original_request, interpreted_intent,
                    assigned_agent_id, capability_id, status, state, priority, depends_on_json,
                    claim_owner, claim_lease_expires_at, heartbeat_at, subtasks_json, plan_json,
                    completed_steps_json, pending_steps_json, execution_receipt_json, verification_result,
                    errors_json, retries, max_retries, idempotency_key, required_permissions_json,
                    final_output_path, created_at, started_at, completed_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    description = excluded.description,
                    interpreted_intent = excluded.interpreted_intent,
                    assigned_agent_id = excluded.assigned_agent_id,
                    capability_id = excluded.capability_id,
                    status = excluded.status,
                    state = excluded.state,
                    priority = excluded.priority,
                    depends_on_json = excluded.depends_on_json,
                    claim_owner = excluded.claim_owner,
                    claim_lease_expires_at = excluded.claim_lease_expires_at,
                    heartbeat_at = excluded.heartbeat_at,
                    subtasks_json = excluded.subtasks_json,
                    plan_json = excluded.plan_json,
                    completed_steps_json = excluded.completed_steps_json,
                    pending_steps_json = excluded.pending_steps_json,
                    execution_receipt_json = excluded.execution_receipt_json,
                    verification_result = excluded.verification_result,
                    errors_json = excluded.errors_json,
                    retries = excluded.retries,
                    max_retries = excluded.max_retries,
                    idempotency_key = excluded.idempotency_key,
                    required_permissions_json = excluded.required_permissions_json,
                    final_output_path = excluded.final_output_path,
                    started_at = COALESCE(durable_tasks.started_at, excluded.started_at),
                    completed_at = excluded.completed_at,
                    updated_at = excluded.updated_at
            """, (
                t_id,
                task_dict.get("goal_id"),
                task_dict.get("parent_id"),
                task_dict.get("description", "Untitled task"),
                task_dict.get("original_request", task_dict.get("description", "")),
                task_dict.get("interpreted_intent", task_dict.get("description", "")),
                task_dict.get("assigned_agent_id"),
                task_dict.get("capability_id"),
                task_dict.get("status", TaskLifecycleState.QUEUED),
                task_dict.get("state", TaskLifecycleState.QUEUED),
                task_dict.get("priority", 1),
                depends_on,
                task_dict.get("claim_owner"),
                task_dict.get("claim_lease_expires_at", 0),
                task_dict.get("heartbeat_at", 0),
                subtasks,
                plan,
                completed,
                pending,
                receipt,
                task_dict.get("verification_result"),
                errors,
                task_dict.get("retries", 0),
                task_dict.get("max_retries", 3),
                task_dict.get("idempotency_key"),
                permissions,
                task_dict.get("final_output_path"),
                created_at,
                task_dict.get("started_at"),
                task_dict.get("completed_at"),
                updated_at,
            ))
            conn.commit()

        # Update JSON file atomically
        self.sync_to_json_file()
        return self.get_task(t_id)

    def get_task(self, task_id: str) -> Optional[Dict[str, Any]]:
        """Retrieve single task by ID."""
        with persistent_memory.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM durable_tasks WHERE id = ?", (task_id,))
            row = cursor.fetchone()
            if not row:
                return None
            return _row_to_task_dict(row)

    def get_by_idempotency_key(self, key: str) -> Optional[Dict[str, Any]]:
        """Retrieve task by unique idempotency key."""
        if not key:
            return None
        with persistent_memory.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM durable_tasks WHERE idempotency_key = ? ORDER BY rowid DESC LIMIT 1", (key,))
            row = cursor.fetchone()
            if not row:
                return None
            return _row_to_task_dict(row)

    def list_tasks(self, status: Optional[str] = None, limit: int = 100) -> List[Dict[str, Any]]:
        """List tasks with optional status filter."""
        query = "SELECT * FROM durable_tasks"
        params = []
        if status:
            query += " WHERE status = ?"
            params.append(status)
        query += " ORDER BY rowid ASC LIMIT ?"
        params.append(limit)

        with persistent_memory.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query, params)
            return [_row_to_task_dict(r) for r in cursor.fetchall()]

    def atomic_claim_task(
        self,
        worker_id: str,
        lease_sec: float = 30.0,
        assigned_agent_id: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        """
        Atomically claim a QUEUED task whose dependencies are satisfied.
        Prevents worker race conditions using SQLite BEGIN IMMEDIATE.
        """
        now_ts = time.time()
        now_iso = datetime.now().isoformat()
        lease_expires = now_ts + lease_sec

        with persistent_memory.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("BEGIN IMMEDIATE")

            # 1. Fetch eligible candidate tasks (QUEUED or expired lease)
            q = """
                SELECT * FROM durable_tasks
                WHERE (status = 'QUEUED' OR (status = 'RUNNING' AND claim_lease_expires_at < ?))
            """
            params = [now_ts]
            if assigned_agent_id:
                q += " AND (assigned_agent_id IS NULL OR assigned_agent_id = ?)"
                params.append(assigned_agent_id)
            q += " ORDER BY priority DESC, rowid ASC"

            cursor.execute(q, params)
            candidates = [_row_to_task_dict(r) for r in cursor.fetchall()]

            claimed = None
            for cand in candidates:
                # 2. Check DAG dependencies: All tasks in depends_on must be COMPLETED
                deps = cand.get("depends_on", [])
                deps_satisfied = True
                if deps:
                    cursor.execute(
                        f"SELECT id, status FROM durable_tasks WHERE id IN ({','.join(['?']*len(deps))})",
                        deps
                    )
                    dep_rows = {r["id"]: r["status"] for r in cursor.fetchall()}
                    
                    # If any dependency is FAILED or BLOCKED, downstream is BLOCKED
                    for dep_id in deps:
                        dep_status = dep_rows.get(dep_id, "MISSING")
                        if dep_status in [TaskLifecycleState.FAILED, TaskLifecycleState.BLOCKED, TaskLifecycleState.CANCELLED, "MISSING"]:
                            # Cascade block
                            cursor.execute(
                                "UPDATE durable_tasks SET status = 'BLOCKED', state = 'BLOCKED', updated_at = ? WHERE id = ?",
                                (now_iso, cand["id"])
                            )
                            deps_satisfied = False
                            break
                        elif dep_status != TaskLifecycleState.COMPLETED:
                            deps_satisfied = False
                            break

                if deps_satisfied:
                    # Atomic claim acquisition
                    cursor.execute("""
                        UPDATE durable_tasks SET
                            status = 'RUNNING',
                            state = 'RUNNING',
                            claim_owner = ?,
                            claim_lease_expires_at = ?,
                            heartbeat_at = ?,
                            started_at = COALESCE(started_at, ?),
                            updated_at = ?
                        WHERE id = ?
                    """, (worker_id, lease_expires, now_ts, now_iso, now_iso, cand["id"]))
                    conn.commit()
                    claimed = self.get_task(cand["id"])
                    break

            if not claimed:
                conn.commit()

        if claimed:
            self.sync_to_json_file()
        return claimed

    def heartbeat(self, task_id: str, worker_id: str, extend_sec: float = 30.0) -> bool:
        """Extend lease for an active worker."""
        now_ts = time.time()
        new_expires = now_ts + extend_sec
        now_iso = datetime.now().isoformat()

        with persistent_memory.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE durable_tasks SET
                    claim_lease_expires_at = ?,
                    heartbeat_at = ?,
                    updated_at = ?
                WHERE id = ? AND claim_owner = ? AND status = 'RUNNING'
            """, (new_expires, now_ts, now_iso, task_id, worker_id))
            conn.commit()
            return cursor.rowcount > 0

    def cancel_task(self, task_id: str, cascade: bool = True) -> int:
        """
        Cancel a task and optionally cascade cancellation to all dependent tasks and child subtasks.
        """
        now_iso = datetime.now().isoformat()
        cancelled_count = 0

        with persistent_memory.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE durable_tasks SET
                    status = 'CANCELLED',
                    state = 'CANCELLED',
                    updated_at = ?
                WHERE id = ? AND status NOT IN ('COMPLETED', 'CANCELLED')
            """, (now_iso, task_id))
            if cursor.rowcount > 0:
                cancelled_count += cursor.rowcount

            if cascade:
                to_cancel = [task_id]
                cancelled_set = {task_id}
                while to_cancel:
                    curr_id = to_cancel.pop(0)

                    # Cancel direct child subtasks
                    cursor.execute("""
                        SELECT id FROM durable_tasks
                        WHERE parent_id = ? AND status NOT IN ('COMPLETED', 'CANCELLED')
                    """, (curr_id,))
                    child_rows = cursor.fetchall()
                    for cr in child_rows:
                        cid = cr["id"]
                        if cid not in cancelled_set:
                            cursor.execute("""
                                UPDATE durable_tasks SET
                                    status = 'CANCELLED',
                                    state = 'CANCELLED',
                                    updated_at = ?
                                WHERE id = ?
                            """, (now_iso, cid))
                            if cursor.rowcount > 0:
                                cancelled_count += cursor.rowcount
                                cancelled_set.add(cid)
                                to_cancel.append(cid)

                    # Cancel downstream tasks that declare dependency on this task
                    cursor.execute("SELECT id, depends_on_json FROM durable_tasks WHERE status NOT IN ('COMPLETED', 'CANCELLED')")
                    for r in cursor.fetchall():
                        downstream_id = r["id"]
                        deps = json.loads(r["depends_on_json"] or "[]")
                        if curr_id in deps and downstream_id not in cancelled_set:
                            cursor.execute(
                                "UPDATE durable_tasks SET status = 'CANCELLED', state = 'CANCELLED', updated_at = ? WHERE id = ?",
                                (now_iso, downstream_id)
                            )
                            if cursor.rowcount > 0:
                                cancelled_count += cursor.rowcount
                                cancelled_set.add(downstream_id)
                                to_cancel.append(downstream_id)

            conn.commit()

        if cancelled_count > 0:
            self.sync_to_json_file()
        return cancelled_count

    def cancel_all_active_tasks(self, reason: str = "EMERGENCY_STOP") -> Tuple[int, List[str]]:
        """
        Emergency Stop & Supervisor Fencing:
        Cancels all currently queued, running, claimed, or planning tasks.
        Fences worker claims by clearing claim_owner and expiring claim leases immediately.
        Appends explicit diagnostic cancellation trace to each task.
        Returns (count_of_cancelled_tasks, list_of_cancelled_task_ids).
        Raises explicit database exceptions if persistence fails.
        """
        now_iso = datetime.now().isoformat()
        cancelled_ids = []

        with persistent_memory.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT id, errors_json FROM durable_tasks
                WHERE status IN ('QUEUED', 'RUNNING', 'PLANNING', 'VERIFYING', 'CLAIMED')
            """)
            rows = cursor.fetchall()

            for r in rows:
                tid = r["id"]
                cancelled_ids.append(tid)
                try:
                    errs = json.loads(r["errors_json"] or "[]")
                except Exception:
                    errs = []
                errs.append({
                    "step": 0,
                    "error": f"Fenced and aborted by Emergency Stop: {reason}",
                    "timestamp": now_iso
                })

                cursor.execute("""
                    UPDATE durable_tasks SET
                        status = 'CANCELLED',
                        state = 'CANCELLED',
                        claim_owner = NULL,
                        claim_lease_expires_at = 0.0,
                        errors_json = ?,
                        updated_at = ?
                    WHERE id = ?
                """, (json.dumps(errs), now_iso, tid))

            conn.commit()

        if cancelled_ids:
            self.sync_to_json_file()

        return len(cancelled_ids), cancelled_ids

    def recover_expired_leases(self, reset_to: str = TaskLifecycleState.PAUSED) -> int:
        """
        Supervisor recovery: Find abandoned/crashed tasks with expired leases and recover them.
        Appends diagnostic recovery trace and sets status to reset_to (default PAUSED).
        """
        now_ts = time.time()
        now_iso = datetime.now().isoformat()
        recovered = 0

        with persistent_memory.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM durable_tasks
                WHERE status = 'RUNNING' AND claim_lease_expires_at > 0 AND claim_lease_expires_at < ?
            """, (now_ts,))
            expired = [_row_to_task_dict(r) for r in cursor.fetchall()]

            for t in expired:
                curr_errors = t.get("errors", [])
                curr_errors.append({
                    "step": t.get("current_step", 1),
                    "error": f"Worker lease expired (owner: {t.get('claim_owner')}). State recovered to {reset_to}.",
                    "timestamp": now_iso
                })
                errors_json = json.dumps(curr_errors)

                cursor.execute("""
                    UPDATE durable_tasks SET
                        status = ?,
                        state = ?,
                        claim_owner = NULL,
                        claim_lease_expires_at = 0,
                        errors_json = ?,
                        retries = retries + 1,
                        updated_at = ?
                    WHERE id = ?
                """, (reset_to, reset_to, errors_json, now_iso, t["id"]))
                recovered += 1
            conn.commit()

        if recovered > 0:
            self.sync_to_json_file()
        return recovered


# Global singleton instance
durable_task_store = DurableTaskStore()


# The owned queue uses the M3 SQLite claim/lease pattern in a private database.
# Legacy global queue data has no trusted owner and cannot enter this namespace.
class OwnedTaskNotFound(LookupError):
    pass


class TaskRequestConflict(ValueError):
    pass


OWNED_LEASE_SECONDS = 30
OWNED_TASK_SECONDS = 120
OWNED_ATTEMPTS = 2
OWNED_WORKER_LIMIT = 2


class OwnedTaskStore:
    def __init__(self, path: Path):
        self.path = path

    @contextmanager
    def _connect(self):
        with persistent_memory.private_sqlite(self.path) as conn:
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                conn.executescript("""
                    BEGIN IMMEDIATE;
                    CREATE TABLE IF NOT EXISTS owned_tasks (
                        principal TEXT NOT NULL, project TEXT NOT NULL, session_id TEXT NOT NULL,
                        id TEXT NOT NULL UNIQUE, parent_id TEXT, correlation_id TEXT NOT NULL,
                        kind TEXT NOT NULL, node TEXT NOT NULL, parameters TEXT NOT NULL,
                        dependencies TEXT NOT NULL, request_key TEXT,
                        status TEXT NOT NULL CHECK (status IN (
                            'queued', 'running', 'awaiting_approval', 'succeeded', 'failed', 'cancelled'
                        )),
                        attempt INTEGER NOT NULL DEFAULT 0, lease TEXT, lease_expires REAL,
                        deadline REAL NOT NULL, receipt TEXT, error TEXT,
                        created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                        started_at TEXT, completed_at TEXT,
                        PRIMARY KEY (principal, project, session_id, id),
                        UNIQUE (principal, project, session_id, request_key),
                        FOREIGN KEY (principal, project, session_id, parent_id)
                            REFERENCES owned_tasks(principal, project, session_id, id)
                    );
                    CREATE INDEX IF NOT EXISTS owned_tasks_queue ON owned_tasks(status, created_at);
                    CREATE INDEX IF NOT EXISTS owned_tasks_parent ON owned_tasks(parent_id, status);
                    PRAGMA user_version = 1;
                    COMMIT;
                """)
            if version in (0, 1):
                conn.executescript("""
                    BEGIN IMMEDIATE;
                    CREATE TABLE IF NOT EXISTS owned_operations (
                        id TEXT PRIMARY KEY REFERENCES owned_tasks(id),
                        preview TEXT NOT NULL, digest TEXT NOT NULL,
                        status TEXT NOT NULL CHECK (status IN (
                            'pending', 'granted', 'redeemed', 'executing',
                            'verified', 'blocked', 'denied', 'cancelled', 'needs_reconciliation'
                        )),
                        nonce_hash TEXT UNIQUE, expires REAL, decision_at TEXT,
                        redeemed_at TEXT, redeemed_digest TEXT, result TEXT
                    );
                    PRAGMA user_version = 2;
                    COMMIT;
                """)
            elif version != 2:
                raise RuntimeError("Unsupported owned task schema")
            yield conn

    @staticmethod
    def _owned(conn, scope, task_id):
        row = conn.execute(
            "SELECT * FROM owned_tasks WHERE principal=? AND project=? AND session_id=? AND id=?",
            (*scope.coordinates(), task_id),
        ).fetchone()
        if row is None:
            raise OwnedTaskNotFound
        return row

    @staticmethod
    def _children(conn, root_id):
        return conn.execute("SELECT * FROM owned_tasks WHERE parent_id=? ORDER BY rowid", (root_id,)).fetchall()

    @staticmethod
    def _record(row):
        record = {
            key: row[key] for key in (
                "id", "parent_id", "correlation_id", "project", "session_id", "kind", "node", "status",
                "attempt", "error", "created_at", "updated_at", "started_at", "completed_at",
            )
        }
        record["depends_on"] = json.loads(row["dependencies"])
        if row["parent_id"] is not None:
            record["parameters"] = {key: value for key, value in json.loads(row["parameters"]).items() if key != "operation"}
        record["receipt"] = json.loads(row["receipt"]) if row["receipt"] else None
        return record

    def _report(self, conn, root):
        record = self._record(root)
        if root["parent_id"] is not None:
            return record
        children = [self._record(row) for row in self._children(conn, root["id"])]
        evidence = []
        for child in children:
            if child["receipt"]:
                evidence.extend({"task_id": child["id"], **item} for item in child["receipt"]["evidence"])
        return record | {
            "children": children, "evidence": evidence,
            "answer": [
                {"task_id": item["task_id"], "citation_id": item["id"], "text": snippet}
                for item in evidence
                for snippet in (item["snippets"] if item["kind"] == "web" else [item["excerpt"]])
            ],
            "partial_evidence": bool(evidence) and (
                root["status"] != "succeeded" or any(
                    child["receipt"] and child["receipt"]["status"] == "partial_evidence" for child in children
                )
            ),
            "model_calls": 0, "verified_action": any(
                child["receipt"] and child["receipt"].get("verified_action") for child in children
            ),
        }

    def create(self, scope, steps, request_key):
        now = datetime.now(timezone.utc).isoformat()
        status = "awaiting_approval" if any(step["kind"] not in {"research", "documents"} for step in steps) else "queued"
        plan = json.dumps(steps, sort_keys=True)
        root_id = f"m10_{uuid4().hex}"
        correlation_id = uuid4().hex
        deadline = time.time() + OWNED_TASK_SECONDS if status == "queued" else 0
        identifiers = {step["node"]: f"m10_{uuid4().hex}" for step in steps}
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            existing = conn.execute(
                "SELECT * FROM owned_tasks WHERE principal=? AND project=? AND session_id=? AND request_key=?",
                (*scope.coordinates(), request_key),
            ).fetchone()
            if existing:
                if existing["parameters"] != plan:
                    raise TaskRequestConflict("Idempotency key already belongs to a different task")
                return self._report(conn, existing)
            active = conn.execute(
                "SELECT count(*) FROM owned_tasks WHERE principal=? AND parent_id IS NULL "
                "AND status IN ('queued', 'running', 'awaiting_approval')", (scope.principal,),
            ).fetchone()[0]
            if active >= 8:
                raise TaskRequestConflict("Active task quota reached")
            insert = """
                INSERT INTO owned_tasks (
                    principal, project, session_id, id, parent_id, correlation_id, kind, node,
                    parameters, dependencies, request_key, status, deadline, created_at, updated_at, error
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """
            approval_reason = "scoped_approval_required" if status == "awaiting_approval" else None
            conn.execute(insert, (
                *scope.coordinates(), root_id, None, correlation_id, "workflow", "root",
                plan, "[]", request_key, status, deadline, now, now, approval_reason,
            ))
            for step in steps:
                conn.execute(insert, (
                    *scope.coordinates(), identifiers[step["node"]], root_id, correlation_id,
                    step["kind"], step["node"], json.dumps(step),
                    json.dumps([identifiers[dep] for dep in step["depends_on"]]),
                    None, status, deadline, now, now, approval_reason,
                ))
                if step.get("operation"):
                    from assistant_tools import canonical_digest
                    preview = step["operation"]
                    conn.execute(
                        "INSERT INTO owned_operations (id, preview, digest, status) VALUES (?, ?, ?, 'pending')",
                        (identifiers[step["node"]], json.dumps(preview), canonical_digest(preview)),
                    )
            return self._report(conn, self._owned(conn, scope, root_id))

    def inspect(self, scope, task_id):
        with self._connect() as conn:
            conn.execute("BEGIN")
            return self._report(conn, self._owned(conn, scope, task_id))

    def list(self, scope):
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM owned_tasks WHERE principal=? AND project=? AND session_id=? AND parent_id IS NULL "
                "ORDER BY created_at DESC LIMIT 25", scope.coordinates(),
            )
            return [self._record(row) for row in rows]

    def cancel(self, scope, task_id):
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = self._owned(conn, scope, task_id)
            task_id = row["parent_id"] or task_id
            self._cancel_operations(conn, task_id)
            conn.execute("""
                UPDATE owned_tasks SET status='cancelled', error='cancelled_by_owner',
                    lease=NULL, lease_expires=NULL, completed_at=?, updated_at=?
                WHERE (id=? OR parent_id=?) AND status IN ('queued', 'running', 'awaiting_approval')
            """, (now, now, task_id, task_id))
            return self._report(conn, self._owned(conn, scope, task_id))

    @staticmethod
    def _settle(conn, now):
        # Complete only after every child settles. A failed child never yields success.
        conn.execute("""
            UPDATE owned_tasks AS root SET status=CASE WHEN EXISTS (
                    SELECT 1 FROM owned_tasks child WHERE child.parent_id=root.id AND child.status<>'succeeded'
                ) THEN 'failed' ELSE 'succeeded' END,
                completed_at=?, updated_at=?
            WHERE root.parent_id IS NULL AND root.status IN ('queued', 'running')
            AND NOT EXISTS (SELECT 1 FROM owned_tasks child WHERE child.parent_id=root.id
                            AND child.status IN ('queued', 'running', 'awaiting_approval'))
        """, (now, now))

    def tick(self, slots, tracked_leases):
        """Recover abandoned work and claim only eligible read operations under the write lock."""
        if not self.path.exists():
            return [], set()
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            now = datetime.now(timezone.utc).isoformat()
            clock = time.time()
            self._expire_operations(conn, clock)
            conn.execute("""
                UPDATE owned_tasks SET status='failed', error='workflow_deadline_exceeded',
                    lease=NULL, lease_expires=NULL, completed_at=?, updated_at=?
                WHERE status IN ('queued', 'running') AND deadline<=?
            """, (now, now, clock))
            conn.execute("""
                UPDATE owned_tasks
                SET status=CASE WHEN attempt<? THEN 'queued' ELSE 'failed' END,
                    error='worker_lease_expired', lease=NULL, lease_expires=NULL, updated_at=?,
                    completed_at=CASE WHEN attempt>=? THEN ? ELSE NULL END
                WHERE parent_id IS NOT NULL AND status='running' AND lease_expires<=?
                    AND NOT EXISTS (SELECT 1 FROM owned_operations WHERE id=owned_tasks.id)
            """, (OWNED_ATTEMPTS, now, OWNED_ATTEMPTS, now, clock))
            # Depth is bounded by the planner. Repeat the propagation once per possible level.
            for _ in range(3):
                conn.execute("""
                    UPDATE owned_tasks AS task SET status='failed', error='dependency_failed',
                        completed_at=?, updated_at=?
                    WHERE task.status='queued' AND EXISTS (
                        SELECT 1 FROM json_each(task.dependencies) dependency
                        JOIN owned_tasks other ON other.id=dependency.value AND other.parent_id=task.parent_id
                        WHERE other.status IN ('failed', 'cancelled')
                    )
                """, (now, now))
            self._settle(conn, now)
            valid = set()
            if tracked_leases:
                placeholders = ",".join("?" for _ in tracked_leases)
                valid = {row[0] for row in conn.execute(
                    f"SELECT lease FROM owned_tasks WHERE status='running' AND lease IN ({placeholders})",
                    tuple(tracked_leases),
                )}
            running = conn.execute(
                "SELECT count(*) FROM owned_tasks WHERE parent_id IS NOT NULL AND status='running'",
            ).fetchone()[0]
            slots = min(slots, max(0, OWNED_WORKER_LIMIT - running))
            candidates = conn.execute("""
                SELECT * FROM owned_tasks AS task
                WHERE task.parent_id IS NOT NULL AND task.status='queued' AND (
                    task.kind IN ('research', 'documents') OR (task.kind IN ('write', 'engineering') AND EXISTS (
                        SELECT 1 FROM owned_operations op WHERE op.id=task.id AND op.status='redeemed'
                    ))
                )
                AND EXISTS (SELECT 1 FROM owned_tasks root WHERE root.id=task.parent_id AND root.status IN ('queued', 'running'))
                AND NOT EXISTS (
                    SELECT 1 FROM json_each(task.dependencies) dependency
                    LEFT JOIN owned_tasks other ON other.id=dependency.value AND other.parent_id=task.parent_id
                    WHERE other.status IS NULL OR other.status<>'succeeded'
                )
                ORDER BY task.created_at, task.rowid LIMIT ?
            """, (slots,)).fetchall()
            claimed = []
            for row in candidates:
                lease = uuid4().hex
                conn.execute("""
                    UPDATE owned_tasks SET status='running', attempt=attempt+1, lease=?, lease_expires=?,
                        started_at=COALESCE(started_at, ?), updated_at=?, error=NULL WHERE id=?
                """, (lease, clock + OWNED_LEASE_SECONDS, now, now, row["id"]))
                conn.execute("""
                    UPDATE owned_tasks SET status='running', started_at=?, updated_at=?
                    WHERE id=? AND status='queued'
                """, (now, now, row["parent_id"]))
                claimed.append(dict(row) | {"lease": lease, "parameters": json.loads(row["parameters"])})
            return claimed, valid

    def finish(self, task_id, lease, receipt, error):

        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            now = datetime.now(timezone.utc).isoformat()
            result = conn.execute("""
                UPDATE owned_tasks SET status=?, receipt=?, error=?, completed_at=?, updated_at=?,
                    lease=NULL, lease_expires=NULL
                WHERE id=? AND parent_id IS NOT NULL AND status='running' AND lease=?
                    AND lease_expires>? AND deadline>?
            """, (
                "failed" if error else "succeeded", json.dumps(receipt) if receipt else None,
                error, now, now, task_id, lease, time.time(), time.time(),
            ))
            self._settle(conn, now)
            return bool(result.rowcount)

    @staticmethod
    def _operation(conn, scope, operation_id):
        task = OwnedTaskStore._owned(conn, scope, operation_id)
        operation = conn.execute("SELECT * FROM owned_operations WHERE id=?", (operation_id,)).fetchone()
        if not operation:
            raise OwnedTaskNotFound
        return task, operation

    @staticmethod
    def _preview(task, operation):
        return {
            "operation_id": operation["id"], "task_id": task["parent_id"], "status": operation["status"],
            "preview_sha256": operation["digest"], "expires_at": operation["expires"],
            "operation": json.loads(operation["preview"]),
            "result": json.loads(operation["result"]) if operation["result"] else None,
        }

    def inspect_operation(self, scope, operation_id):
        with self._connect() as conn:
            return self._preview(*self._operation(conn, scope, operation_id))

    def list_operations(self, scope):
        with self._connect() as conn:
            rows = conn.execute("""
                SELECT task.id FROM owned_tasks task JOIN owned_operations op ON op.id=task.id
                WHERE task.principal=? AND task.project=? AND task.session_id=?
                    AND task.status='awaiting_approval' AND op.status IN ('pending', 'granted')
                ORDER BY task.created_at DESC LIMIT 32
            """, scope.coordinates())
            return [self._preview(*self._operation(conn, scope, row["id"])) for row in rows]

    @staticmethod
    def _binding(scope, task, operation):
        from assistant_tools import canonical_digest

        return canonical_digest([*scope.coordinates(), task["parent_id"], operation["id"], operation["digest"]])

    def decide_operation(self, scope, operation_id, digest, decision):
        from assistant_tools import canonical_digest
        from filesystem_policy import issue_scoped_authority_token

        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            task, operation = self._operation(conn, scope, operation_id)
            now = datetime.now(timezone.utc).isoformat()
            preview = json.loads(operation["preview"])
            if (task["status"] != "awaiting_approval" or operation["status"] not in {"pending", "granted"}
                    or operation["digest"] != digest or canonical_digest(preview) != digest):
                raise TaskRequestConflict("Approval preview changed or is no longer pending")
            if decision == "deny":
                conn.execute("UPDATE owned_operations SET status='denied', decision_at=? WHERE id=?", (now, operation_id))
                self._cancel_operations(conn, task["parent_id"])
                conn.execute("""
                    UPDATE owned_tasks SET status='cancelled', error='approval_denied', completed_at=?, updated_at=?
                    WHERE (id=? OR parent_id=?) AND status='awaiting_approval'
                """, (now, now, task["parent_id"], task["parent_id"]))
                return {"status": "denied", "operation_id": operation_id}
            token = issue_scoped_authority_token(
                scope.principal, "OWNER", action=preview["tool"], target=self._binding(scope, task, operation),
                purpose=preview["argument_sha256"], ttl_seconds=60, single_use=True,
            )
            conn.execute("""
                UPDATE owned_operations SET status='granted', nonce_hash=?, expires=?, decision_at=? WHERE id=?
            """, (canonical_digest(token.nonce), token.expires_at, now, operation_id))
            return {"status": "granted", "operation_id": operation_id, "grant": token.to_dict()}

    def resume_operation(self, scope, operation_id, raw_grant):
        from assistant_tools import canonical_digest
        from filesystem_policy import AuthorityToken

        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            task, operation = self._operation(conn, scope, operation_id)
            preview = json.loads(operation["preview"])
            try:
                token = AuthorityToken(**raw_grant)
                valid = (
                    token.verify() and token.single_use is True and token.role == "OWNER"
                    and token.principal_id == scope.principal and token.action == preview["tool"]
                    and token.target == self._binding(scope, task, operation)
                    and token.purpose == preview["argument_sha256"]
                    and canonical_digest(token.nonce) == operation["nonce_hash"]
                    and token.expires_at == operation["expires"] and token.expires_at > time.time()
                    and canonical_digest(preview) == operation["digest"]
                )
            except (ValueError, TypeError):
                valid = False
            if not valid or task["status"] != "awaiting_approval" or operation["status"] != "granted":
                raise TaskRequestConflict("Grant invalid, expired, changed, or already used")
            now = datetime.now(timezone.utc).isoformat()
            root = task["parent_id"]
            conn.execute("UPDATE owned_operations SET status='redeemed', redeemed_at=?, redeemed_digest=? WHERE id=?",
                         (now, operation["digest"], operation_id))
            pending = conn.execute("""
                SELECT 1 FROM owned_tasks child LEFT JOIN owned_operations op ON op.id=child.id
                WHERE child.parent_id=? AND child.kind NOT IN ('research', 'documents')
                    AND (op.status IS NULL OR op.status<>'redeemed') LIMIT 1
            """, (root,)).fetchone()
            if not pending:
                conn.execute("""
                    UPDATE owned_tasks SET status='queued', deadline=?, updated_at=?, error=NULL
                    WHERE (id=? OR parent_id=?) AND status='awaiting_approval'
                """, (time.time() + OWNED_TASK_SECONDS, now, root, root))
            return self._report(conn, self._owned(conn, scope, root))

    @staticmethod
    def _cancel_operations(conn, root):
        from assistant_tools import tool_state

        rows = conn.execute("""
            SELECT op.* FROM owned_operations op JOIN owned_tasks task ON task.id=op.id
            WHERE task.parent_id=? AND op.status IN ('pending', 'granted', 'redeemed', 'executing')
        """, (root,)).fetchall()
        for row in rows:
            uncertain = row["status"] == "executing"
            result = tool_state(json.loads(row["preview"])["tool"], "NEEDS_RECONCILIATION", "cancelled_during_execution") if uncertain else None
            conn.execute("UPDATE owned_operations SET status=?, result=? WHERE id=?", (
                "needs_reconciliation" if uncertain else "cancelled", json.dumps(result) if result else None, row["id"],
            ))

    def _expire_operations(self, conn, clock):
        from assistant_tools import tool_state

        rows = conn.execute("""
            SELECT op.*, task.status AS task_status FROM owned_operations op JOIN owned_tasks task ON task.id=op.id
            WHERE op.status IN ('redeemed', 'executing') AND (
                (task.status='running' AND task.lease_expires<=?)
                OR (task.status IN ('queued', 'running') AND task.deadline<=?)
                OR (task.status='awaiting_approval' AND op.expires<=?)
                OR (task.status='queued' AND op.expires<=?)
                OR task.status IN ('failed', 'cancelled')
            )
        """, (clock, clock, clock, clock)).fetchall()
        for row in rows:
            if row["task_status"] == "awaiting_approval":
                conn.execute("UPDATE owned_operations SET status='pending', expires=NULL, nonce_hash=NULL WHERE id=?", (row["id"],))
                continue
            uncertain = row["status"] == "executing"
            result = tool_state(
                json.loads(row["preview"])["tool"], "NEEDS_RECONCILIATION" if uncertain else "BLOCKED",
                "worker_lost_after_execution_fence" if uncertain else "execution_window_expired",
            )
            if row["task_status"] in {"failed", "cancelled"}:
                conn.execute("UPDATE owned_operations SET status=?, result=? WHERE id=?",
                             (result["status"].lower(), json.dumps(result), row["id"]))
            else:
                self._finish_operation(conn, row["id"], result)

    def emergency_stop(self):
        if not self.path.exists():
            return 0
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            roots = conn.execute("""
                SELECT id FROM owned_tasks WHERE parent_id IS NULL AND status IN ('queued', 'running', 'awaiting_approval')
            """).fetchall()
            for root in roots:
                self._cancel_operations(conn, root["id"])
            now = datetime.now(timezone.utc).isoformat()
            conn.execute("""
                UPDATE owned_tasks SET status='cancelled', error='emergency_stop_active',
                    lease=NULL, lease_expires=NULL, completed_at=?, updated_at=?
                WHERE status IN ('queued', 'running', 'awaiting_approval')
            """, (now, now))
            return len(roots)

    @staticmethod
    def _finish_operation(conn, operation_id, result):
        now = datetime.now(timezone.utc).isoformat()
        status = result["status"]
        verified = status == "VERIFIED"
        conn.execute("UPDATE owned_operations SET status=?, result=? WHERE id=?", (
            status.lower(), json.dumps(result), operation_id,
        ))
        conn.execute("""
            UPDATE owned_tasks SET status=?, receipt=?, error=?, completed_at=?, updated_at=?,
                lease=NULL, lease_expires=NULL WHERE id=?
        """, (
            "succeeded" if verified else "failed",
            json.dumps({"status": status, "tool_receipt": result, "verified_action": verified, "evidence": []}),
            result["reason"], now, now, operation_id,
        ))

    def execute_approved(self, scope, task_id, lease):
        from assistant_tools import canonical_digest, execute_operation, tool_state

        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            task, operation = self._operation(conn, scope, task_id)
            clock = time.time()
            if task["status"] != "running" or task["lease"] != lease or operation["status"] != "redeemed":
                return
            preview = json.loads(operation["preview"])
            if (min(task["lease_expires"], task["deadline"], operation["expires"]) <= clock
                    or canonical_digest(preview) != operation["redeemed_digest"]):
                self._finish_operation(conn, task_id, tool_state(preview["tool"], "BLOCKED", "invalid_execution_fence"))
                self._settle(conn, datetime.now(timezone.utc).isoformat())
                return
            # Commit the irreversible execution boundary before touching a file.
            conn.execute("UPDATE owned_operations SET status='executing' WHERE id=?", (task_id,))

        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            task, operation = self._operation(conn, scope, task_id)
            if task["status"] != "running" or task["lease"] != lease or operation["status"] != "executing":
                return
            deadline = min(task["lease_expires"], task["deadline"], operation["expires"], time.time() + 5)
            latest = json.loads(operation["preview"])
            if canonical_digest(latest) != operation["redeemed_digest"] or canonical_digest(latest) != canonical_digest(preview):
                result = tool_state(preview["tool"], "BLOCKED", "approval_arguments_changed")
            else:
                result = execute_operation(scope, latest, deadline)
            self._finish_operation(conn, task_id, result)
            self._settle(conn, datetime.now(timezone.utc).isoformat())
