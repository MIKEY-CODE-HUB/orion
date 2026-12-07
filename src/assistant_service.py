"""Shared assistant operations for authenticated conversation, memory and documents."""

import json
import math
import os
import re
import subprocess
import sys
import time
from collections import Counter
from contextlib import contextmanager
from functools import partial
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
from urllib.parse import unquote

import httpx
from anyio import to_thread

from assistant_memory import AssistantMemory, MAX_MESSAGE, validate_private_text
from assistant_supervisor import AssistantSupervisor
from durable_task_store import OwnedTaskStore
from document_extraction import MAX_UPLOAD
from model_adapter import (
    InvalidModelResponse, ModelMessage, ModelRequest, PrivateModelConfigurationError, model_adapter,
)
from model_router import FAST_LOCAL_MODEL, REASONING_LOCAL_MODEL, ModelTier, classify_query_intent
from orion_session import detect_language
from persistent_memory import private_sqlite
from research_network import public_https_url
from research_runner import run_research
from research_worker import MAX_REDIRECTS, MAX_SOURCES, SEARCH_BYTES, SEARCH_PROVIDERS, SOURCE_BYTES, WALL_SECONDS

MAX_QUERY = 400
MODEL_CONTEXT_TOKENS = 4096
MODEL_COMPLETION_TOKENS = 512
MODEL_TIMEOUT = 15
MAX_PROMPT_BYTES = 6000
MAX_DOCUMENTS_PER_PROJECT = 50
MAX_DOCUMENTS_PER_PRINCIPAL = 100
CHUNK_WORDS = 100
CHUNK_OVERLAP = 25
STOP_WORDS = set(
    "a an the what which where when how who why is are was were be been did does do "
    "it about from to at of on for in and or as me my tell find please this that".split()
)


def embedding(text):
    """Sparse, L2-normalized lexical embedding with no external model."""
    counts = Counter(word for word in re.findall(r"[^\W_]+", text.casefold()) if word not in STOP_WORDS)
    norm = math.sqrt(sum(count * count for count in counts.values()))
    return {word: count / norm for word, count in counts.items()}


class DocumentNotFound(LookupError):
    pass


class AssistantService:
    def __init__(self, db_path: Path, memory_path: Path | None = None, task_path: Path | None = None):
        self.db_path = db_path
        self.memory = AssistantMemory(memory_path) if memory_path is not None else None
        self.supervisor = AssistantSupervisor(self, OwnedTaskStore(task_path)) if task_path is not None else None

    @contextmanager
    def _connect(self):
        with private_sqlite(self.db_path) as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS documents (
                    principal TEXT NOT NULL, project TEXT NOT NULL, id TEXT NOT NULL,
                    name TEXT NOT NULL, indexed_at TEXT NOT NULL,
                    PRIMARY KEY (principal, project, id)
                );
                CREATE TABLE IF NOT EXISTS document_chunks (
                    principal TEXT NOT NULL, project TEXT NOT NULL, document_id TEXT NOT NULL,
                    position INTEGER NOT NULL, page INTEGER, section TEXT,
                    excerpt TEXT NOT NULL, vector TEXT NOT NULL,
                    PRIMARY KEY (principal, project, document_id, position),
                    FOREIGN KEY (principal, project, document_id)
                        REFERENCES documents (principal, project, id) ON DELETE CASCADE
                );
            """)
            yield conn

    def index(self, principal, project, name, data, document_id=None):
        if (
            not name or len(name) > 180 or name != Path(name).name or "\\" in name
            or any(ord(char) < 32 for char in name)
            or Path(name).suffix.lower() not in {".pdf", ".docx", ".md", ".txt"}
            or not 0 < len(data) <= MAX_UPLOAD
        ):
            raise ValueError("Expected a PDF, DOCX, Markdown or UTF-8 TXT file up to 5 MiB")
        parser = Path(__file__).with_name("document_extraction.py")
        try:
            result = subprocess.run(
                [sys.executable, "-I", str(parser), name],
                input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                env={"PATH": os.defpath}, timeout=7, check=True,
            )
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            raise ValueError("Document could not be parsed within extraction limits") from None
        chunks = []
        for page, section, text in json.loads(result.stdout):
            words = text.split()
            for start in range(0, len(words), CHUNK_WORDS - CHUNK_OVERLAP):
                excerpt = " ".join(words[start:start + CHUNK_WORDS])
                vector = embedding(excerpt)
                if vector:
                    chunks.append((page, section, excerpt, json.dumps(vector)))
                if start + CHUNK_WORDS >= len(words):
                    break
        if not chunks:
            raise ValueError("Document has no extractable searchable text. OCR is unavailable.")
        indexed_at = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            scope = (principal, project)
            if document_id is not None:
                self._delete(conn, *scope, document_id)
            else:
                project_count = conn.execute(
                    "SELECT count(*) FROM documents WHERE principal=? AND project=?", scope
                ).fetchone()[0]
                principal_count = conn.execute(
                    "SELECT count(*) FROM documents WHERE principal=?", (principal,)
                ).fetchone()[0]
                if project_count >= MAX_DOCUMENTS_PER_PROJECT or principal_count >= MAX_DOCUMENTS_PER_PRINCIPAL:
                    raise ValueError("Document library limit reached")
            document_id = document_id if document_id is not None else uuid4().hex
            key = (*scope, document_id)
            conn.execute("INSERT INTO documents VALUES (?, ?, ?, ?, ?)", (*key, name, indexed_at))
            conn.executemany(
                "INSERT INTO document_chunks VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                ((*key, i, *chunk) for i, chunk in enumerate(chunks)),
            )
        return {"document_id": document_id, "name": name, "indexed_at": indexed_at, "chunks": len(chunks)}

    def list_documents(self, principal, project):
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id AS document_id, name, indexed_at FROM documents "
                "WHERE principal=? AND project=? ORDER BY indexed_at DESC, id",
                (principal, project),
            )
            return [dict(row) for row in rows]

    @staticmethod
    def _delete(conn, principal, project, document_id):
        cursor = conn.execute(
            "DELETE FROM documents WHERE principal=? AND project=? AND id=?",
            (principal, project, document_id),
        )
        if not cursor.rowcount:
            raise DocumentNotFound

    def delete(self, principal, project, document_id):
        with self._connect() as conn:
            self._delete(conn, principal, project, document_id)

    def answer(self, principal, project, question, *, document_ids=None):
        if not 0 < len(question.strip()) <= MAX_QUERY:
            raise ValueError("Question must contain between 1 and 400 characters")
        query = embedding(question)
        candidates = []
        if query:
            with self._connect() as conn:
                sql = """
                    SELECT document_id, position, name, page, section, excerpt, vector
                    FROM document_chunks JOIN documents
                    ON documents.principal=document_chunks.principal
                        AND documents.project=document_chunks.project AND documents.id=document_id
                    WHERE document_chunks.principal=? AND document_chunks.project=?
                """
                params = (principal, project)
                if document_ids:
                    placeholders = ",".join("?" for _ in document_ids)
                    sql += f" AND document_id IN ({placeholders})"
                    params += tuple(document_ids)
                rows = conn.execute(sql, params)
                for row in rows:
                    vector = json.loads(row["vector"])
                    if query.keys() <= vector.keys():
                        score = sum(query[word] * vector[word] for word in query)
                        citation = dict(row)
                        del citation["vector"]
                        candidates.append((score, citation))
        candidates.sort(key=lambda item: (-item[0], item[1]["document_id"], item[1]["position"]))
        citations = [citation for _, citation in candidates[:3]]
        return {
            "request_id": uuid4().hex,
            "status": "evidence_found" if citations else "insufficient_evidence",
            "answer": citations[0]["excerpt"] if citations else "Insufficient evidence in this document library.",
            "citations": citations,
            "execution": "local_extractive_retrieval",
            "model_calls": 0,
            "delegated_tasks": 0,
        }

    async def converse(self, scope, message):
        message = validate_private_text(message, MAX_MESSAGE)
        style, history, auto_memory = await to_thread.run_sync(self.memory.conversation_context, scope)
        tier = classify_query_intent(message, allow_cloud=False)
        model = REASONING_LOCAL_MODEL if tier == ModelTier.REASONING_LOCAL else FAST_LOCAL_MODEL
        language = detect_language(message)
        guidance = (
            "You are ORION, a personal conversational assistant. Match the user's language "
            f"(detected language: {language}) and default to Hinglish when unclear. "
            "Use previous turns as conversation context. You have no tools in this mode. "
            "Never claim to have performed actions or verified evidence. " + style
        )
        messages = [ModelMessage("system", guidance)]
        # Limit history bytes before sending. The provider also caps its context window.
        remaining = MAX_PROMPT_BYTES - len(guidance.encode()) - len(message.encode())
        selected = []
        for turn in reversed(history):
            cost = len(turn["message"].encode()) + len(turn["reply"].encode()) + 32
            if cost > remaining:
                break
            selected.append(turn)
            remaining -= cost
        for turn in reversed(selected):
            messages.extend((ModelMessage("user", turn["message"]), ModelMessage("assistant", turn["reply"])))
        messages.append(ModelMessage("user", message))

        request = ModelRequest(messages=messages, model_name=model, max_tokens=MODEL_COMPLETION_TOKENS)
        receipt = {
            "request_id": uuid4().hex, "session_id": scope.session_id, "project": scope.project,
            "execution": "local_model", "verified_tool_result": False, "delegated_tasks": 0,
            "model_calls": 0, "model": model, "answer": None,
            "budget": {
                "context_tokens": MODEL_CONTEXT_TOKENS, "completion_tokens": MODEL_COMPLETION_TOKENS,
                "model_seconds": MODEL_TIMEOUT,
            },
        }
        provider = model_adapter.get_provider("ollama")
        if provider is None:
            return receipt | {"status": "model_unavailable"}
        try:
            receipt["model_calls"] = 1
            result = await provider.generate_local_bounded(
                request, deadline=MODEL_TIMEOUT, context_tokens=MODEL_CONTEXT_TOKENS,
            )
        except PrivateModelConfigurationError:
            return receipt | {"status": "model_unavailable", "model_calls": 0}
        except InvalidModelResponse:
            return receipt | {"status": "model_response_rejected"}
        except (TimeoutError, httpx.TimeoutException):
            return receipt | {"status": "model_timeout"}
        except (httpx.HTTPError, OSError, ValueError, RuntimeError):
            return receipt | {"status": "model_unavailable"}

        try:
            if result.role != "assistant" or result.tool_calls:
                raise ValueError("Unexpected provider output")
            reply = validate_private_text(result.content, 4096)
        except ValueError:
            return receipt | {"status": "model_response_rejected"}

        await to_thread.run_sync(partial(
            self.memory.record_turn, scope, request_id=receipt["request_id"], message=message,
            reply=reply, model=model, style=style, auto_memory=auto_memory,
        ))
        return receipt | {"status": "model_response", "answer": reply}

    def recall_memory(self, scope, kind, key):
        record = self.memory.recall(scope, kind, key)
        return {
            "request_id": uuid4().hex, "execution": "memory_lookup",
            "status": "memory_found" if record else "memory_unavailable",
            "record": record, "model_calls": 0, "delegated_tasks": 0,
            "verified_tool_result": False,
        }

    def conversation_documents(self, scope, question, document_ids=None):
        self.memory.require_session(scope)
        if document_ids:
            self._require_documents(scope, document_ids)
        return self.answer(scope.principal, scope.project, question, document_ids=document_ids) | {
            "session_id": scope.session_id, "project": scope.project,
            "verified_tool_result": False,
        }

    def _require_documents(self, scope, document_ids):
        available = {document["document_id"] for document in self.list_documents(scope.principal, scope.project)}
        if not set(document_ids) <= available:
            raise DocumentNotFound

    def _research_context(self, scope, question, document_ids):
        self.memory.require_session(scope)
        if not document_ids:
            return []
        self._require_documents(scope, document_ids)
        retrieved = self.answer(scope.principal, scope.project, question, document_ids=document_ids)
        return [citation | {"id": f"D{index}", "kind": "document"}
                for index, citation in enumerate(retrieved["citations"], 1)]

    async def research(self, scope, question, public_query, source_urls, document_ids):
        question = validate_private_text(question, MAX_QUERY)
        if public_query is not None:
            public_query = validate_private_text(public_query, MAX_QUERY)
        if not public_query and not source_urls:
            raise ValueError("Provide public_query or at least one public source URL")
        citations = await to_thread.run_sync(self._research_context, scope, question, document_ids)
        urls = []
        for url in source_urls:
            validate_private_text(unquote(url), 2048)
            urls.append(public_https_url(url))
        configured_provider = os.environ.get("ORION_RESEARCH_PROVIDER")
        provider = configured_provider if configured_provider in SEARCH_PROVIDERS else None
        payload = {"question": question, "public_query": public_query, "source_urls": urls, "provider": provider}
        request_id = uuid4().hex
        started = time.monotonic()
        try:
            result = await run_research(payload)
        except (TimeoutError, RuntimeError, OSError, ValueError) as exc:
            timed_out = isinstance(exc, TimeoutError)
            result = {
                "status": "research_timeout" if timed_out else "research_unavailable",
                "web_citations": [], "possible_conflicts": [], "source_failures": [],
                "provider": {"name": provider, "status": "unknown"},
                # The worker may have been interrupted after starting network activity.
                "usage": {"requests": None, "redirects": None, "bytes_read": None,
                          "search_queries": None, "source_attempts": None},
            }

        web_answers = [{"citation_id": citation["id"], "text": excerpt}
                       for citation in result["web_citations"] for excerpt in citation["snippets"]]
        document_answers = [{"citation_id": citation["id"], "text": citation["excerpt"]} for citation in citations]
        if citations and result["status"] != "evidence_found":
            result["web_status"] = result["status"]
            result["status"] = "partial_evidence"
        uncertainty = ["Source claims have not been independently corroborated."]
        if result["possible_conflicts"]:
            uncertainty.append("Potentially contradictory excerpts are listed for comparison.")
        if not web_answers:
            uncertainty.append("No relevant public source evidence was verified for this request.")
        elif len(result["web_citations"]) == 1:
            uncertainty.append("Only one public source provided relevant evidence.")
        if document_ids and not citations:
            uncertainty.append("The selected documents provided insufficient lexical evidence.")
            if result["status"] == "evidence_found":
                result["status"] = "partial_evidence"
        return result | {
            "request_id": request_id, "session_id": scope.session_id, "project": scope.project,
            "execution": "extractive_web_research", "model_calls": 0, "delegated_tasks": 0,
            "answer": web_answers + document_answers, "document_citations": citations,
            "inference": None, "uncertainty": uncertainty,
            "elapsed_seconds": round(time.monotonic() - started, 3),
            "budget": {
                "search_queries": 1, "sources": MAX_SOURCES, "redirects_per_source": MAX_REDIRECTS,
                "search_bytes": SEARCH_BYTES, "source_bytes": SOURCE_BYTES,
                "worker_seconds": WALL_SECONDS, "model_tokens": 0,
            },
        }


def configured_assistant_service():
    """Construct the shared dashboard and remote-channel service from runtime settings."""
    data_dir = Path.home() / ".local/share/orion"
    return AssistantService(
        Path(os.environ.get("ORION_DOCUMENT_DB", str(data_dir / "documents.sqlite3"))),
        Path(os.environ.get("ORION_ASSISTANT_MEMORY_DB", str(data_dir / "assistant-memory.sqlite3"))),
        Path(os.environ.get("ORION_ASSISTANT_TASK_DB", str(data_dir / "assistant-tasks.sqlite3"))),
    )
