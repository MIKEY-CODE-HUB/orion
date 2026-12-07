import asyncio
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
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import assistant_service
import durable_task_store
import orion_dashboard
import research_worker
from assistant_supervisor import plan_steps
from orion_session import AssistantSession
from research_network import PublicPage

PREFIX = "/api/m10/assistant"
QUESTION = "What is .test recommended for in DNS?"
SOURCE = "https://www.rfc-editor.org/rfc/rfc2606.txt"
PASSAGE = "The .test domain is recommended for DNS testing."


def read_document(node="notes", **extra):
    return {"node": node, "kind": "documents", "question": QUESTION, **extra}


def research(node="web", **extra):
    return {"node": node, "kind": "research", "question": QUESTION, "source_urls": [SOURCE], **extra}


def fixture_page(url, **kwargs):
    return PublicPage(url, PASSAGE, "text/plain", hashlib.sha256(PASSAGE.encode()).hexdigest(), None)


class SupervisorApiTests(unittest.TestCase):
    def setUp(self):
        scratch = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, {
            "ORION_ASSISTANT_MEMORY_DB": str(scratch / "memory.sqlite3"),
            "ORION_ASSISTANT_TASK_DB": str(scratch / "tasks.sqlite3"),
            "ORION_DOCUMENT_DB": str(scratch / "documents.sqlite3"),
            "ORION_RESEARCH_PROVIDER": "",
        }))
        self.enterContext(patch.dict(orion_dashboard.PRINCIPAL_CREDENTIALS, {"m10_task_bob": "fixture-bob"}))
        self.client = self.enterContext(TestClient(orion_dashboard.app))
        self.owner = {"X-Orion-Token": orion_dashboard.DASHBOARD_TOKEN}
        self.bob = {"X-Orion-Token": "fixture-bob"}
        self.session = self.new_session(self.owner)
        self.document = self.client.post(
            "/api/m10/documents?name=project.txt", headers=self.owner, content=PASSAGE.encode(),
        ).raise_for_status().json()["document_id"]

    def new_session(self, headers, project="personal"):
        return self.client.post(
            PREFIX + "/sessions", headers=headers, params={"project": project},
        ).raise_for_status().json()["session_id"]

    def api(self, method, route, *, status=200, body=None, headers=None, session=None, project="personal"):
        response = self.client.request(
            method, PREFIX + route, headers=self.owner if headers is None else headers, json=body,
            params={"session_id": session or self.session, "project": project},
        )
        self.assertEqual(response.status_code, status, response.text)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        return response.json()

    def enqueue(self, steps, **kwargs):
        return self.api("POST", "/tasks", body={"request_key": uuid4().hex, "steps": steps}, status=202, **kwargs)

    def wait(self, task_id, predicate=lambda task: task["status"] in {"succeeded", "failed", "cancelled"}):
        deadline = time.monotonic() + 6
        while time.monotonic() < deadline:
            task = self.api("GET", f"/tasks/{task_id}")
            if predicate(task):
                return task
            time.sleep(0.05)
        self.fail(f"Workflow did not settle: {task}")

    def test_parallel_real_specialists_and_provenance_with_valid_dependency(self):
        web_entered, docs_entered, release = threading.Event(), threading.Event(), threading.Event()
        original = assistant_service.AssistantService.conversation_documents

        def block_documents(service, *args):
            docs_entered.set()
            if not release.wait(5):
                raise TimeoutError
            return original(service, *args)

        async def fixture_research(payload):
            web_entered.set()
            while not release.is_set():
                await asyncio.sleep(0.01)
            with patch.object(research_worker, "fetch_public_https", side_effect=fixture_page):
                return research_worker.collect_web_evidence(**payload)

        with patch.object(assistant_service, "run_research", side_effect=fixture_research), patch.object(
            assistant_service.AssistantService, "conversation_documents", block_documents,
        ):
            created = self.enqueue([
                read_document(document_ids=[self.document]), research(),
                read_document("follow_up", depends_on=["notes", "web"]),
            ])
            try:
                self.assertTrue(web_entered.wait(4))
                self.assertTrue(docs_entered.wait(4))
                running = self.api("GET", f"/tasks/{created['id']}")
                statuses = {child["node"]: child["status"] for child in running["children"]}
                self.assertEqual(statuses, {"notes": "running", "web": "running", "follow_up": "queued"})
            finally:
                release.set()
            result = self.wait(created["id"])
        self.assertEqual(result["status"], "succeeded")
        self.assertFalse(result["verified_action"])
        self.assertEqual(result["model_calls"], 0)
        notes, web, followup = result["children"]
        self.assertEqual(set(followup["depends_on"]), {notes["id"], web["id"]})
        self.assertEqual(web["parent_id"], result["id"])
        self.assertEqual(web["correlation_id"], result["correlation_id"])
        self.assertEqual(web["receipt"]["evidence"][0]["url"], SOURCE)
        self.assertEqual(notes["receipt"]["evidence"][0]["document_id"], self.document)
        self.assertEqual({item["task_id"] for item in result["answer"]}, {notes["id"], web["id"], followup["id"]})

    def test_partial_provider_failure_blocks_dependency_but_keeps_document_evidence(self):
        async def unavailable(payload):
            return research_worker.collect_web_evidence(**payload)

        with patch.object(assistant_service, "run_research", side_effect=unavailable):
            task = self.enqueue([
                read_document(), {"node": "web", "kind": "research", "question": QUESTION, "public_query": "public DNS"},
                read_document("downstream", depends_on=["web"]),
            ])
            result = self.wait(task["id"])
        self.assertEqual(result["status"], "failed")
        self.assertTrue(result["partial_evidence"])
        self.assertEqual([item["kind"] for item in result["evidence"]], ["document"])
        _, web, downstream = result["children"]
        self.assertEqual(web["receipt"]["provider"]["status"], "not_configured")
        self.assertEqual(web["error"], "provider_not_configured")
        self.assertEqual(downstream["error"], "dependency_failed")
        self.assertEqual(downstream["attempt"], 0)

    def test_scope_approval_and_idempotency(self):
        request = {
            "request_key": uuid4().hex,
            "steps": [read_document(), {"node": "code", "kind": "engineering", "question": "Make a change"}],
        }
        with patch.object(assistant_service.AssistantService, "conversation_documents", side_effect=AssertionError), patch.object(
            orion_dashboard.engineering_org.EngineeringWorkflowEngine, "dispatch_feature_workflow", side_effect=AssertionError,
        ):
            task = self.api("POST", "/tasks", body=request, status=202)
            duplicate = self.api("POST", "/tasks", body=request, status=202)
            self.assertEqual(task["id"], duplicate["id"])
            self.api("POST", "/tasks", body=request | {"steps": [read_document()]}, status=409)
            for row in task["children"]:
                self.assertEqual(row["status"], "awaiting_approval")
                self.assertEqual(row["attempt"], 0)
            self.assertEqual(task["status"], "awaiting_approval")
            other = self.new_session(self.bob)
            other_session = self.new_session(self.owner)
            other_project = self.new_session(self.owner, "elsewhere")
            for id_ in (task["id"], task["children"][0]["id"]):
                for credentials, session, project in [
                    (self.bob, other, "personal"), (self.owner, other_session, "personal"),
                    (self.owner, other_project, "elsewhere"),
                ]:
                    self.api("GET", f"/tasks/{id_}", headers=credentials, session=session, project=project, status=404)
                    self.api("POST", f"/tasks/{id_}/cancel", headers=credentials, session=session, project=project, status=404)
            self.assertEqual(self.api("GET", "/tasks", headers=self.bob, session=other), [])
            self.api("GET", f"/tasks/{task['id']}", headers={}, status=401)
            self.api("POST", "/tasks", body=request | {"principal": "someone"}, status=422)
            cancelled = self.api("POST", f"/tasks/{task['id']}/cancel")
            self.assertEqual(cancelled["status"], "cancelled")
            self.assertTrue(all(row["status"] == "cancelled" for row in cancelled["children"]))

    def test_cancellation_propagates_to_active_and_pending_specialists(self):
        entered, cancelled = threading.Event(), threading.Event()

        async def hold(payload):
            entered.set()
            try:
                await asyncio.sleep(10)
            finally:
                cancelled.set()

        with patch.object(assistant_service, "run_research", side_effect=hold):
            task = self.enqueue([research(), read_document(depends_on=["web"])])
            self.assertTrue(entered.wait(4))
            report = self.api("POST", f"/tasks/{task['children'][0]['id']}/cancel")
            self.assertTrue(cancelled.wait(4))
            self.assertEqual(report["status"], "cancelled")
            self.assertEqual({child["status"] for child in report["children"]}, {"cancelled"})
            self.assertEqual(report["children"][1]["attempt"], 0)
            self.assertEqual(report["answer"], [])
            self.assertEqual(self.api("GET", f"/tasks/{task['id']}"), report)

    def test_planning_rejects_cycles_missing_nodes_and_excess_depth(self):
        for steps in (
            [read_document("a", depends_on=["b"]), read_document("b", depends_on=["a"])],
            [read_document(depends_on=["missing"])],
            [read_document("a"), read_document("b", depends_on=["a"]), read_document("c", depends_on=["b"]),
             read_document("d", depends_on=["c"])],
            [read_document("a"), read_document("a")],
            [read_document(f"d{n}") for n in range(5)],
        ):
            with self.subTest(steps=steps):
                self.api("POST", "/tasks", status=422, body={"request_key": uuid4().hex, "steps": steps})
        self.assertEqual(self.api("GET", "/tasks"), [])

    def test_missing_evidence_never_marks_workflow_succeeded(self):
        task = self.enqueue([read_document() | {"question": "Where is the finance audit scheduled?"}])
        report = self.wait(task["id"])
        self.assertEqual(report["status"], "failed")
        self.assertEqual(report["children"][0]["error"], "insufficient_evidence")
        self.assertEqual(report["evidence"], [])
        self.api("GET", "/tasks/task_1700000000_abcdef", status=404)

    def test_simple_conversation_never_enqueues_or_invokes_specialists(self):
        from model_adapter import ModelResponse

        with patch("assistant_service.model_adapter.get_provider") as provider, patch.object(
            orion_dashboard.assistant_service().supervisor.store.__class__, "create", side_effect=AssertionError,
        ), patch.object(assistant_service.AssistantService, "research", side_effect=AssertionError), patch.object(
            assistant_service.AssistantService, "conversation_documents", side_effect=AssertionError,
        ):
            provider.return_value.generate_local_bounded = AsyncMock(return_value=ModelResponse("Hello from test provider."))
            receipt = self.api("POST", "/conversation", body={"message": "Hello"})
        self.assertEqual(receipt["delegated_tasks"], 0)
        self.assertEqual(self.api("GET", "/tasks"), [])


class OwnedTaskDurabilityTests(unittest.TestCase):
    def test_atomic_claim_lease_recovery_and_fencing_on_restart(self):
        scratch = Path(self.enterContext(tempfile.TemporaryDirectory()))
        store = durable_task_store.OwnedTaskStore(scratch / "tasks.sqlite3")
        scope = AssistantSession("operator", "personal", "session")
        step = read_document(public_query=None, source_urls=[], document_ids=[], depends_on=[])
        task = store.create(scope, plan_steps([step]), uuid4().hex)
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(lambda _: store.tick(1, ()), range(2)))
        claims = [claim for batch, _ in results for claim in batch]
        self.assertEqual(len(claims), 1)
        old = claims[0]
        # Simulate a crash, then recover through a separate store with the same database.
        with store._connect() as conn:
            conn.execute("UPDATE owned_tasks SET lease_expires=0 WHERE id=?", (old["id"],))
        restarted = durable_task_store.OwnedTaskStore(store.path)
        replacement, _ = restarted.tick(1, ())
        self.assertEqual(len(replacement), 1)
        self.assertNotEqual(old["lease"], replacement[0]["lease"])
        self.assertFalse(store.finish(old["id"], old["lease"], None, "stale_worker"))
        with store._connect() as conn:
            conn.execute("UPDATE owned_tasks SET lease_expires=0 WHERE id=?", (old["id"],))
        self.assertEqual(restarted.tick(1, ())[0], [])
        failed = restarted.inspect(scope, task["id"])
        self.assertEqual(failed["status"], "failed")
        self.assertEqual(failed["children"][0]["error"], "worker_lease_expired")
        self.assertEqual(failed["children"][0]["attempt"], 2)

    def test_workflow_deadline_fences_late_results_and_unstarted_children(self):
        scratch = Path(self.enterContext(tempfile.TemporaryDirectory()))
        store = durable_task_store.OwnedTaskStore(scratch / "tasks.sqlite3")
        scope = AssistantSession("operator", "personal", "session")
        opts = {"public_query": None, "source_urls": [], "document_ids": []}
        task = store.create(scope, plan_steps([
            read_document(depends_on=[], **opts), read_document("second", depends_on=["notes"], **opts),
        ]), uuid4().hex)
        claims, _ = store.tick(2, ())
        self.assertEqual(len(claims), 1)
        with store._connect() as conn:
            conn.execute("UPDATE owned_tasks SET deadline=0")
        claim = claims[0]
        self.assertFalse(store.finish(claim["id"], claim["lease"], None, "late_result"))
        claimed, valid = store.tick(2, (claim["lease"],))
        self.assertEqual((claimed, valid), ([], set()))
        expired = store.inspect(scope, task["id"])
        self.assertEqual(expired["status"], "failed")
        self.assertEqual(expired["error"], "workflow_deadline_exceeded")
        self.assertEqual(expired["children"][1]["attempt"], 0)

    def test_actual_dashboard_process_restart_preserves_completed_work(self):
        root = Path(__file__).resolve().parents[1]
        process = subprocess.run(
            [sys.executable, str(root / "scripts/demo_m10_multiagent.py"), "--documents-only"],
            cwd=root, capture_output=True, text=True, timeout=40,
        )
        self.assertEqual(process.returncode, 0, process.stderr)
        result = json.loads(process.stdout)
        self.assertTrue(result["restored_after_restart"])
        self.assertEqual(result["task"]["status"], "succeeded")
        self.assertEqual(result["task"]["children"][0]["attempt"], 1)
        self.assertEqual(result["task"]["evidence"][0]["kind"], "document")
