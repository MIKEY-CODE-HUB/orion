"""Principal-scoped personal document retrieval and extractive answers."""

import json
import math
import os
import re
import sqlite3
import subprocess
import sys
from collections import Counter
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from document_extraction import MAX_UPLOAD

MAX_QUERY = 400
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
    def __init__(self, db_path: Path):
        self.db_path = db_path

    @contextmanager
    def _connect(self):
        self.db_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd = os.open(self.db_path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        try:
            if os.fstat(fd).st_mode & 0o077:
                raise PermissionError("Document database must be private to the runtime user")
        finally:
            os.close(fd)
        with closing(sqlite3.connect(self.db_path, timeout=3)) as conn, conn:
            conn.row_factory = sqlite3.Row
            conn.executescript("""
                PRAGMA foreign_keys = ON;
                PRAGMA secure_delete = ON;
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

    def answer(self, principal, project, question):
        if not 0 < len(question.strip()) <= MAX_QUERY:
            raise ValueError("Question must contain between 1 and 400 characters")
        query = embedding(question)
        candidates = []
        if query:
            with self._connect() as conn:
                rows = conn.execute("""
                    SELECT document_id, position, name, page, section, excerpt, vector
                    FROM document_chunks JOIN documents
                    ON documents.principal=document_chunks.principal
                        AND documents.project=document_chunks.project AND documents.id=document_id
                    WHERE document_chunks.principal=? AND document_chunks.project=?
                """, (principal, project))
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
