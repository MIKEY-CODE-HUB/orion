"""Bounded planning and read-only specialist execution for the M10 assistant."""

import asyncio
import logging
import re
import sqlite3
from urllib.parse import unquote, urlsplit

from anyio import to_thread

from assistant_tools import preview_operation
from assistant_memory import AssistantRecordNotFound, validate_private_text
from durable_task_store import OWNED_WORKER_LIMIT
from orion_session import AssistantSession
from research_network import public_https_url

MAX_STEPS = 4
MAX_DEPTH = 3
STEP_SECONDS = 22
POLL_SECONDS = 0.25
READ_ONLY = frozenset({"research", "documents"})
APPROVAL_REQUIRED = frozenset({"engineering", "deployment", "write"})


def plan_steps(steps):
    """Produce a closed, immutable dependency graph from explicit requested operations."""
    if not 1 <= len(steps) <= MAX_STEPS:
        raise ValueError("Task plans require between one and four steps")
    by_name = {step["node"]: step for step in steps}
    if len(by_name) != len(steps):
        raise ValueError("Task step names must be unique")
    ordered = []
    depths = {}
    visiting = set()

    def visit(node):
        if node in visiting:
            raise ValueError("Task dependencies contain a cycle")
        if node in depths:
            return depths[node]
        if node not in by_name:
            raise ValueError("Task dependency does not exist in this workflow")
        visiting.add(node)
        step = by_name[node]
        deps = step["depends_on"]
        if len(deps) != len(set(deps)):
            raise ValueError("Duplicate task dependency")
        depth = 1 + max((visit(dep) for dep in deps), default=0)
        if depth > MAX_DEPTH:
            raise ValueError("Task dependency depth exceeds three")
        visiting.remove(node)
        depths[node] = depth
        ordered.append(step)
        return depth

    for step in steps:
        kind = step["kind"]
        if kind not in READ_ONLY | APPROVAL_REQUIRED:
            raise ValueError("Unsupported specialist operation")
        step["question"] = validate_private_text(step["question"], 400)
        if kind == "research":
            if step["document_ids"]:
                raise ValueError("Use a separate documents step for private evidence")
            if step["public_query"] is not None:
                step["public_query"] = validate_private_text(step["public_query"], 400)
            if not step["public_query"] and not step["source_urls"]:
                raise ValueError("Research needs a public query or explicit source URLs")
            for url in step["source_urls"]:
                validate_private_text(unquote(url), 2048)
                public_https_url(url)
        elif step["public_query"] is not None or step["source_urls"] or (kind != "documents" and step["document_ids"]):
            raise ValueError("Task parameters do not match the specialist")

    for node in by_name:
        visit(node)
    return ordered


def evidence_receipt(kind, result):
    """Check exact attribution before storing a successful read receipt."""
    evidence = []
    citation_key = "web_citations" if kind == "research" else "citations"
    citations = result[citation_key]
    data = {
        "status": result["status"], "request_id": result["request_id"], "evidence": evidence,
        "execution": result["execution"], "model_calls": 0, "verified_action": False,
    }
    if result["model_calls"] != 0:
        return None, "unexpected_model_execution"
    if kind == "research":
        data.update(provider=result["provider"], uncertainty=result["uncertainty"],
                    possible_conflicts=result["possible_conflicts"], usage=result["usage"], budget=result["budget"])
        referenced = {(item["citation_id"], item["text"]) for item in result["answer"]}
        for citation in citations:
            if (
                urlsplit(citation["url"]).scheme != "https"
                or not re.fullmatch(r"[a-f0-9]{64}", citation["sha256"])
                or not citation["snippets"]
                or any((citation["id"], snippet) not in referenced for snippet in citation["snippets"])
            ):
                return data | {"evidence": []}, "invalid_citation_receipt"
            evidence.append(citation)
    else:
        if citations and result["answer"] != citations[0]["excerpt"]:
            return data, "invalid_citation_receipt"
        for index, citation in enumerate(citations, 1):
            if not citation["document_id"] or not citation["excerpt"]:
                return data | {"evidence": []}, "invalid_citation_receipt"
            evidence.append(citation | {"id": f"D{index}", "kind": "document"})
    if result["status"] not in {"evidence_found", "partial_evidence"}:
        return data | {"evidence": []}, result["status"]
    if not evidence:
        return data, "invalid_citation_receipt"
    return data, None


class AssistantSupervisor:
    def __init__(self, assistant, store):
        self.assistant = assistant
        self.store = store

    def create(self, scope, steps, request_key):
        self.assistant.memory.require_session(scope)
        plan = plan_steps(steps)
        for step in plan:
            name = step.pop("tool", None)
            arguments = step.pop("arguments", None)
            if name is not None or arguments is not None:
                step["operation"] = preview_operation(scope, step["kind"], name, arguments)
        return self.store.create(scope, plan, request_key)

    async def _execute(self, task):
        scope = AssistantSession(task["principal"], task["project"], task["session_id"])
        parameters = task["parameters"]
        if task["kind"] in {"write", "engineering"}:
            # Execution has its own committed lease fence and terminal receipt.
            try:
                await to_thread.run_sync(self.assistant.memory.require_session, scope)
            except AssistantRecordNotFound:
                await to_thread.run_sync(self.store.finish, task["id"], task["lease"], None, "session_unavailable")
                return
            await to_thread.run_sync(self.store.execute_approved, scope, task["id"], task["lease"])
            return
        receipt = None
        error = None
        try:
            async with asyncio.timeout(STEP_SECONDS):
                if task["kind"] == "research":
                    result = await self.assistant.research(
                        scope, parameters["question"], parameters["public_query"], parameters["source_urls"], [],
                    )
                elif task["kind"] == "documents":
                    result = await to_thread.run_sync(
                        self.assistant.conversation_documents, scope, parameters["question"], parameters["document_ids"],
                    )
                else:
                    return
                if result.get("session_id") != scope.session_id or result.get("project") != scope.project:
                    error = "specialist_scope_mismatch"
                else:
                    receipt, error = evidence_receipt(task["kind"], result)
        except TimeoutError:
            error = "specialist_timeout"
        except AssistantRecordNotFound:
            error = "session_unavailable"
        except (LookupError, ValueError):
            error = "specialist_input_unavailable"
        except Exception:
            error = "specialist_failed"
        await to_thread.run_sync(self.store.finish, task["id"], task["lease"], receipt, error)

    async def run(self):
        active = {}
        try:
            while True:
                for lease, work in tuple(active.items()):
                    if work.done():
                        try:
                            work.result()
                        except asyncio.CancelledError:
                            pass
                        except Exception:
                            logging.getLogger(__name__).error("Assistant task result could not be persisted")
                        del active[lease]
                try:
                    claimed, valid = await to_thread.run_sync(self.store.tick, OWNED_WORKER_LIMIT - len(active), tuple(active))
                except (OSError, sqlite3.Error):
                    logging.getLogger(__name__).warning("Assistant task queue unavailable")
                    await asyncio.sleep(1)
                    continue
                for lease, work in active.items():
                    if lease not in valid:
                        work.cancel()
                for task in claimed:
                    active[task["lease"]] = asyncio.create_task(self._execute(task))
                await asyncio.sleep(POLL_SECONDS if active else 0.5)
        finally:
            for work in active.values():
                work.cancel()
            await asyncio.gather(*active.values(), return_exceptions=True)
