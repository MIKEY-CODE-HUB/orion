import hashlib
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]
import antigravity_bridge
import assistant_tools
import filesystem_policy
import orion_dashboard
from demo_m10_approvals import fixture_workspace, task_body

PREFIX = "/api/m10/assistant"
TEXT = "Harmless approved content.\n"


class ApprovalTests(unittest.TestCase):
    def setUp(self):
        scratch = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.workspace = fixture_workspace(scratch)
        self.enterContext(patch.dict(os.environ, {
            "ORION_ASSISTANT_MEMORY_DB": str(scratch / "memory.sqlite3"),
            "ORION_ASSISTANT_TASK_DB": str(scratch / "tasks.sqlite3"),
            "ORION_DOCUMENT_DB": str(scratch / "docs.sqlite3"),
            "ORION_M10_WRITE_WORKSPACES": json.dumps({"default_principal": {"personal": str(self.workspace)}}),
        }))
        self.enterContext(patch.dict(orion_dashboard.PRINCIPAL_CREDENTIALS, {"task_bob": "fixture-bob"}))
        self.enterContext(patch.dict(orion_dashboard.PRINCIPAL_METADATA, {"task_bob": {"role": "OWNER"}}))
        self.enterContext(patch.object(antigravity_bridge, "_EMERGENCY_STOP_ACTIVE", False))
        self.owner = {"X-Orion-Token": orion_dashboard.DASHBOARD_TOKEN}
        self.bob = {"X-Orion-Token": "fixture-bob"}
        self.client = self.enterContext(TestClient(orion_dashboard.app, client=("127.0.0.1", 50100)))
        self.session = self.client.post(PREFIX + "/sessions", headers=self.owner).raise_for_status().json()["session_id"]
        self.store = orion_dashboard.assistant_service().supervisor.store

    def api(self, method, path, body=None, *, status=200, headers=None, project="personal", session=None):
        response = self.client.request(
            method, PREFIX + path, params={"session_id": session or self.session, "project": project},
            headers=self.owner if headers is None else headers, json=body,
        )
        self.assertEqual(response.status_code, status, response.text)
        self.assertEqual(response.headers.get("Cache-Control"), "no-store")
        return response.json()

    def prepare(self, filename="artifact.txt", body=None):
        task = self.api("POST", "/tasks", body or task_body(filename, TEXT), status=202)
        self.assertEqual(task["status"], "awaiting_approval")
        child = task["children"][0]["id"]
        path = f"/approvals/{child}"
        return task, path, self.api("GET", path)

    def grant(self, path, preview):
        return self.api("POST", path + "/decision", {
            "decision": "approve", "preview_sha256": preview["preview_sha256"],
        })["grant"]

    def wait(self, task_id):
        end = time.monotonic() + 7
        while time.monotonic() < end:
            report = self.api("GET", f"/tasks/{task_id}")
            if report["status"] in {"succeeded", "failed", "cancelled"}:
                return report
            time.sleep(0.05)
        self.fail("Task did not reach a terminal state")

    def test_preview_exact_create_and_replay(self):
        task, path, preview = self.prepare()
        listed = self.api("GET", "/approvals")
        self.assertEqual(listed, [preview])
        self.assertEqual(preview["task_id"], task["id"])
        self.assertEqual(preview["operation"]["workspace"]["path"], str(self.workspace))
        self.assertEqual(preview["operation"]["arguments"], {"filename": "artifact.txt", "content": TEXT})
        self.assertEqual(preview["operation"]["side_effect"], "WORKSPACE_WRITE")
        self.assertEqual(preview["operation"]["timeout_seconds"], 5)
        grant = self.grant(path, preview)
        self.assertFalse((self.workspace / "artifact.txt").exists())
        self.api("POST", path + "/resume", {"grant": grant}, status=202)
        result = self.wait(task["id"])
        self.assertEqual(result["status"], "succeeded")
        self.assertTrue(result["verified_action"])
        self.assertEqual(result["children"][0]["attempt"], 1)
        receipt = result["children"][0]["receipt"]["tool_receipt"]
        self.assertEqual(receipt["status"], "VERIFIED")
        self.assertEqual(receipt["artifact"]["sha256"], hashlib.sha256(TEXT.encode()).hexdigest())
        self.assertEqual((self.workspace / "artifact.txt").read_bytes(), TEXT.encode())
        self.api("POST", path + "/resume", {"grant": grant}, status=409)
        for value in (grant["signature"], grant["nonce"]):
            self.assertNotIn(value.encode(), self.store.path.read_bytes())

    def test_deny_and_cancel_invalidate_pending_grants(self):
        task, path, preview = self.prepare()
        grant = self.grant(path, preview)
        self.api("POST", path + "/decision", {"decision": "deny", "preview_sha256": preview["preview_sha256"]})
        self.assertEqual(self.wait(task["id"])["status"], "cancelled")
        self.assertEqual(self.api("GET", path)["status"], "denied")
        self.api("POST", path + "/resume", {"grant": grant}, status=409)
        task, path, preview = self.prepare("cancelled.txt")
        grant = self.grant(path, preview)
        self.api("POST", f"/tasks/{task['id']}/cancel")
        self.api("POST", path + "/resume", {"grant": grant}, status=409)
        self.assertFalse((self.workspace / "artifact.txt").exists())
        self.assertFalse((self.workspace / "cancelled.txt").exists())

    def test_forged_expired_and_changed_grants_fail(self):
        task, path, preview = self.prepare()
        grant = self.grant(path, preview)
        self.api("POST", path + "/resume", {"grant": grant | {"signature": "0" * 64}}, status=409)
        self.api("POST", path + "/resume", {"grant": grant | {"action": "engineering.patch"}}, status=409)
        # Simulate time passing using a genuine, correctly signed short-lived grant.

        issuer = filesystem_policy.issue_scoped_authority_token

        def short_grant(*args, **kwargs):
            return issuer(*args, **(kwargs | {"ttl_seconds": 0.02}))

        with patch.object(filesystem_policy, "issue_scoped_authority_token", side_effect=short_grant):
            expired = self.grant(path, preview)
        time.sleep(0.05)
        self.api("POST", path + "/resume", {"grant": expired}, status=409)
        grant = self.grant(path, preview)
        with self.store._connect() as conn:
            conn.execute(
                "UPDATE owned_operations SET preview=json_set(preview, '$.arguments.content', 'different') WHERE id=?",
                (task["children"][0]["id"],),
            )
        self.api("POST", path + "/resume", {"grant": grant}, status=409)
        self.assertFalse((self.workspace / "artifact.txt").exists())

    def test_cross_principal_project_and_remote_approval_rejected(self):
        _, path, preview = self.prepare()
        grant = self.grant(path, preview)
        for header, project in [(self.bob, "personal"), (self.owner, "other")]:
            self.api("GET", path, status=404, headers=header, project=project)
            self.api("POST", path + "/resume", {"grant": grant}, status=404, headers=header, project=project)
        remote = TestClient(orion_dashboard.app, client=("198.51.100.1", 50100))
        response = remote.post(PREFIX + path + "/resume", headers=self.owner,
                               params={"session_id": self.session}, json={"grant": grant})
        self.assertEqual(response.status_code, 403)
        self.assertFalse((self.workspace / "artifact.txt").exists())

    def test_concurrent_redemption_commits_at_most_once(self):
        task, path, preview = self.prepare()
        grant = self.grant(path, preview)

        def redeem(_):
            return self.client.post(PREFIX + path + "/resume", headers=self.owner,
                                    params={"session_id": self.session}, json={"grant": grant}).status_code

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sorted(pool.map(redeem, range(2))), [202, 409])
        result = self.wait(task["id"])
        self.assertEqual(result["children"][0]["attempt"], 1)
        self.assertEqual(result["status"], "succeeded")

    def test_grants_do_not_inherit_across_children(self):
        body = task_body("one.txt", TEXT)
        second = dict(task_body("two.txt", TEXT)["steps"][0], node="second")
        body["steps"].append(second)
        task, path1, preview1 = self.prepare(body=body)
        path2 = f"/approvals/{task['children'][1]['id']}"
        preview2 = self.api("GET", path2)
        first_grant = self.grant(path1, preview1)
        self.api("POST", path1 + "/resume", {"grant": first_grant}, status=202)
        self.api("POST", path2 + "/resume", {"grant": first_grant}, status=409)
        self.assertEqual(self.api("GET", f"/tasks/{task['id']}")["status"], "awaiting_approval")
        self.assertFalse((self.workspace / "one.txt").exists())
        second_grant = self.grant(path2, preview2)
        self.api("POST", path2 + "/resume", {"grant": second_grant}, status=202)
        self.assertEqual(self.wait(task["id"])["status"], "succeeded")

    def test_crash_after_effect_is_reconciled_without_retry(self):
        task, path, preview = self.prepare()
        grant = self.grant(path, preview)
        called = threading.Event()
        actual = assistant_tools.execute_operation

        def crash_after_write(*args):
            result = actual(*args)
            self.assertEqual(result["status"], "VERIFIED")
            called.set()
            raise RuntimeError("fixture simulates losing worker before receipt")

        with patch.object(assistant_tools, "execute_operation", side_effect=crash_after_write) as executor:
            self.api("POST", path + "/resume", {"grant": grant}, status=202)
            self.assertTrue(called.wait(5))
            with self.store._connect() as conn:
                conn.execute("UPDATE owned_tasks SET lease_expires=0 WHERE id=?", (task["children"][0]["id"],))
            result = self.wait(task["id"])
            self.assertEqual(executor.call_count, 1)
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["children"][0]["attempt"], 1)
        self.assertEqual(self.api("GET", path)["result"]["status"], "NEEDS_RECONCILIATION")
        self.assertEqual((self.workspace / "artifact.txt").read_bytes(), TEXT.encode())

    def test_emergency_stop_and_unavailable_engineering_fail_closed(self):
        body = task_body("unused.txt", TEXT)
        body["steps"][0].update(kind="engineering", tool="engineering.patch",
                               arguments={"filename": "example.py", "instruction": "Create a simple pure function"})
        task, path, preview = self.prepare(body=body)
        token = self.grant(path, preview)
        with patch.object(orion_dashboard.engineering_org.EngineeringWorkflowEngine, "dispatch_feature_workflow",
                          side_effect=AssertionError), patch.object(assistant_tools.OSSandboxDriver, "is_production_sandbox_validated",
                                                                   return_value=False):
            self.api("POST", path + "/resume", {"grant": token}, status=202)
            self.assertEqual(self.wait(task["id"])["status"], "failed")
        self.assertEqual(self.api("GET", path)["result"]["reason"], "BLOCKED_PRODUCTION_SANDBOX_DISABLED")
        task, path, preview = self.prepare()
        grant = self.grant(path, preview)
        with patch.object(antigravity_bridge, "is_emergency_stop_active", return_value=True):
            self.api("POST", path + "/resume", {"grant": grant}, status=202)
            self.assertEqual(self.wait(task["id"])["status"], "failed")
        self.assertEqual(self.api("GET", path)["result"]["reason"], "emergency_stop_active")
        self.assertFalse((self.workspace / "artifact.txt").exists())

    def test_symlink_escape_invalid_tool_and_non_worktree(self):
        for filename in ("../escape.txt", "/tmp/escape.txt", ".git"):
            self.api("POST", "/tasks", task_body(filename, TEXT), status=422)
        body = task_body("artifact.txt", TEXT)
        body["steps"][0]["tool"] = "exec.shell"
        self.api("POST", "/tasks", body, status=422)
        with patch.dict(os.environ, {"ORION_M10_WRITE_WORKSPACES": json.dumps(
                {"default_principal": {"personal": str(self.workspace.parent / "repo")}})}):
            self.api("POST", "/tasks", task_body("artifact.txt", TEXT), status=422)
        task, path, preview = self.prepare()
        target = self.workspace.parent / "protected.txt"
        target.write_text("unchanged")
        (self.workspace / "artifact.txt").symlink_to(target)
        grant = self.grant(path, preview)
        self.api("POST", path + "/resume", {"grant": grant}, status=202)
        self.assertEqual(self.wait(task["id"])["status"], "failed")
        self.assertEqual(self.api("GET", path)["result"]["reason"], "target_exists")
        self.assertEqual(target.read_text(), "unchanged")

    def test_read_only_requests_need_no_approval(self):
        doc = self.client.post("/api/m10/documents?name=hello.txt", headers=self.owner,
                               content=b"Hello approval fixture").raise_for_status().json()
        task = self.api("POST", "/tasks", {
            "request_key": uuid4().hex,
            "steps": [{"node": "read", "kind": "documents", "question": "Hello fixture", "document_ids": [doc["document_id"]]}],
        }, status=202)
        self.assertEqual(self.wait(task["id"])["status"], "succeeded")
        self.assertEqual(self.api("GET", "/approvals"), [])

    def test_v1_queue_migrates_without_reassigning_existing_tasks(self):
        task = self.api("POST", "/tasks", {
            "request_key": uuid4().hex,
            "steps": [{"node": "legacy", "kind": "engineering", "question": "Existing held task"}],
        }, status=202)
        with self.store._connect() as conn:
            conn.execute("DROP TABLE owned_operations")
            conn.execute("PRAGMA user_version=1")
        self.assertEqual(self.api("GET", f"/tasks/{task['id']}")["status"], "awaiting_approval")
        with self.store._connect() as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], 2)
        self.assertEqual(self.api("GET", "/approvals"), [])

    def test_demo_real_dashboard_restart(self):
        completed = subprocess.run(
            [sys.executable, str(ROOT / "scripts/demo_m10_approvals.py")],
            cwd=ROOT, capture_output=True, text=True, timeout=35,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertIn("Restored pending preview", completed.stdout)
        self.assertIn("Verified single execution", completed.stdout)
        self.assertIn("replaying the first grant returned http 409", completed.stdout.lower())
