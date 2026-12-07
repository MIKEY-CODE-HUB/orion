"""Versioned SQLite storage for authenticated assistant sessions and memory."""

import re
import unicodedata
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from orion_session import AssistantSession
from persistent_memory import private_sqlite

MAX_MESSAGE = 2000
MAX_MEMORY_VALUE = 512
MAX_SESSIONS = 24
MAX_MEMORIES = 200
MAX_TURNS = 40

# Recognize labeled credentials and common opaque formats without retaining the input.
SECRET_PATTERN = re.compile(
    r"""(?:\b(?:pass(?:word|phrase|wd)|pwd|secret|(?:session|access|refresh|auth|bearer|bot)[ _-]?token|"""
    r"""api[ _-]?key|(?:set[ _-]?)?cookie|authorization|credential)\b\s*["']?\s*(?:[:=]|\bis\b)"""
    r"""|\b(?:my|the|your)\s+(?:password|passphrase|api[ _-]?key|access[ _-]?token|session[ _-]?cookie)\b"""
    r"""|\bbearer\s+\S+|\borion_session\s*=|-----BEGIN [A-Z ]*PRIVATE KEY-----"""
    r"""|\b(?:gh[pousr]_[\w]+|github_pat_[\w]+|sk-[\w-]{12,}|AKIA[A-Z0-9]{16}|eyJ[\w-]+\.[\w-]+\.[\w-]+)"""
    r"""|\b\d{8,12}:[\w-]{20,}|://[^\s/@:]+:[^\s/@]+@|\b[0-9a-f]{32,}\b)""",
    re.IGNORECASE,
)
SECRET_KEY = re.compile(
    r"(?:^|[ _.-])(?:password|passphrase|passwd|pwd|token|secret|cookie|credentials?|api[ _.-]?key|private[ _.-]?key)(?:$|[ _.-])",
    re.IGNORECASE,
)
STYLE_GUIDANCE = {
    "concise": "Keep replies concise.",
    "detailed": "Give detailed explanations.",
}


class AssistantRecordNotFound(LookupError):
    pass


class SensitiveContent(ValueError):
    pass


def validate_private_text(text, max_length):
    if not isinstance(text, str) or not text.strip() or len(text) > max_length:
        raise ValueError("Text is empty or too long")
    normalized = unicodedata.normalize("NFKC", text)
    if any(unicodedata.category(char) in {"Cc", "Cs"} and char not in "\n\r\t" for char in normalized):
        raise ValueError("Text contains unsupported control characters")
    scanned = "".join(char for char in normalized if unicodedata.category(char) != "Cf")
    if SECRET_PATTERN.search(scanned):
        raise SensitiveContent("Credential-like text is excluded from assistant memory")
    return text.strip()


def timestamp():
    return datetime.now(timezone.utc).isoformat()


class AssistantMemory:
    def __init__(self, db_path: Path):
        self.db_path = db_path

    @contextmanager
    def _connect(self):
        with private_sqlite(self.db_path) as conn:
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                conn.executescript("""
                    BEGIN IMMEDIATE;
                    CREATE TABLE IF NOT EXISTS assistant_sessions (
                        principal TEXT NOT NULL, project TEXT NOT NULL, id TEXT NOT NULL,
                        auto_memory INTEGER NOT NULL CHECK (auto_memory IN (0, 1)),
                        created_at TEXT NOT NULL,
                        PRIMARY KEY (principal, project, id)
                    );
                    CREATE TABLE IF NOT EXISTS assistant_memories (
                        principal TEXT NOT NULL, project TEXT NOT NULL,
                        session_id TEXT NOT NULL, kind TEXT NOT NULL
                            CHECK (kind IN ('preference', 'fact', 'project_context', 'task_reference')),
                        key TEXT NOT NULL, value TEXT NOT NULL,
                        source TEXT NOT NULL, source_request_id TEXT,
                        created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                        PRIMARY KEY (principal, project, session_id, kind, key)
                    );
                    CREATE TABLE IF NOT EXISTS assistant_turns (
                        sequence INTEGER PRIMARY KEY,
                        principal TEXT NOT NULL, project TEXT NOT NULL, session_id TEXT NOT NULL,
                        request_id TEXT NOT NULL UNIQUE, message TEXT NOT NULL,
                        reply TEXT NOT NULL, model TEXT NOT NULL, style TEXT NOT NULL, created_at TEXT NOT NULL,
                        FOREIGN KEY (principal, project, session_id)
                            REFERENCES assistant_sessions (principal, project, id) ON DELETE CASCADE
                    );
                    CREATE INDEX IF NOT EXISTS assistant_turns_scope
                        ON assistant_turns (principal, project, session_id, sequence DESC);
                    PRAGMA user_version = 1;
                    COMMIT;
                """)
            elif version != 1:
                raise RuntimeError("Unsupported assistant memory schema version")
            yield conn

    @staticmethod
    def _session(conn, scope):
        row = conn.execute(
            "SELECT id AS session_id, auto_memory, created_at FROM assistant_sessions "
            "WHERE principal=? AND project=? AND id=?", scope.coordinates(),
        ).fetchone()
        if row is None:
            raise AssistantRecordNotFound
        return dict(row) | {"auto_memory": bool(row["auto_memory"])}

    def create_session(self, principal, project):
        scope = AssistantSession(principal, project, uuid4().hex)
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            count = conn.execute(
                "SELECT count(*) FROM assistant_sessions WHERE principal=?", (principal,),
            ).fetchone()[0]
            if count >= MAX_SESSIONS:
                raise ValueError("Conversation session quota reached")
            conn.execute("INSERT INTO assistant_sessions VALUES (?, ?, ?, 0, ?)", (*scope.coordinates(), timestamp()))
            return self._session(conn, scope)

    def list_sessions(self, principal, project):
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id AS session_id, auto_memory, created_at FROM assistant_sessions "
                "WHERE principal=? AND project=? ORDER BY created_at DESC", (principal, project),
            )
            return [dict(row) | {"auto_memory": bool(row["auto_memory"])} for row in rows]

    def require_session(self, scope):
        with self._connect() as conn:
            return self._session(conn, scope)

    def set_auto_memory(self, scope, enabled):
        with self._connect() as conn:
            conn.execute(
                "UPDATE assistant_sessions SET auto_memory=? WHERE principal=? AND project=? AND id=?",
                (enabled, *scope.coordinates()),
            )
            return self._session(conn, scope)

    def delete_session(self, scope):
        with self._connect() as conn:
            deleted = conn.execute(
                "DELETE FROM assistant_sessions WHERE principal=? AND project=? AND id=?", scope.coordinates(),
            )
            if not deleted.rowcount:
                raise AssistantRecordNotFound
            conn.execute(
                "DELETE FROM assistant_memories WHERE principal=? AND project=? AND session_id=?",
                scope.coordinates(),
            )

    def _check_scope(self, conn, scope):
        if scope.session_id:
            self._session(conn, scope)

    @staticmethod
    def _record(conn, scope, kind, key):
        row = conn.execute(
            "SELECT session_id, kind, key, value, source, source_request_id, created_at, updated_at "
            "FROM assistant_memories WHERE principal=? AND project=? AND session_id=? AND kind=? AND key=?",
            (*scope.coordinates(), kind, key),
        ).fetchone()
        return dict(row) if row else None

    def _write_record(self, conn, scope, kind, key, value, source, request_id=None):
        existing = self._record(conn, scope, kind, key)
        if existing is None:
            count = conn.execute(
                "SELECT count(*) FROM assistant_memories WHERE principal=?", (scope.principal,),
            ).fetchone()[0]
            if count >= MAX_MEMORIES:
                if source == "auto_preference":
                    return None
                raise ValueError("Memory quota reached")
        now = timestamp()
        conn.execute("""
            INSERT INTO assistant_memories VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (principal, project, session_id, kind, key) DO UPDATE SET
                value=excluded.value, source=excluded.source,
                source_request_id=excluded.source_request_id, updated_at=excluded.updated_at
            WHERE excluded.source='explicit' OR assistant_memories.source='auto_preference'
        """, (*scope.coordinates(), kind, key, value, source, request_id, now, now))
        return self._record(conn, scope, kind, key)

    def remember(self, scope, kind, key, value):
        key = validate_private_text(key, 64).casefold()
        if not re.fullmatch(r"[a-z0-9][a-z0-9_. -]{0,63}", key):
            raise ValueError("Memory key must be a short label")
        if SECRET_KEY.search(key):
            raise SensitiveContent("Credential-like keys are excluded from assistant memory")
        value = validate_private_text(value, MAX_MEMORY_VALUE)
        if kind == "task_reference" and not re.fullmatch(r"(?:task|subtask)_\d{1,12}_[0-9a-f]{6}", value):
            raise ValueError("Task reference must be a durable task identifier")
        if kind == "preference" and key == "reply_style" and value not in STYLE_GUIDANCE:
            raise ValueError("Reply style must be concise or detailed")
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            self._check_scope(conn, scope)
            return self._write_record(conn, scope, kind, key, value, "explicit")

    def list_records(self, scope):
        with self._connect() as conn:
            conn.execute("BEGIN")
            self._check_scope(conn, scope)
            rows = conn.execute(
                "SELECT session_id, kind, key, value, source, source_request_id, created_at, updated_at "
                "FROM assistant_memories WHERE principal=? AND project=? AND session_id=? ORDER BY kind, key",
                scope.coordinates(),
            )
            return [dict(row) for row in rows]

    def recall(self, scope, kind, key):
        key = validate_private_text(key, 64).casefold()
        with self._connect() as conn:
            conn.execute("BEGIN")
            self._check_scope(conn, scope)
            return self._record(conn, scope, kind, key)

    def forget(self, scope, kind, key):
        key = validate_private_text(key, 64).casefold()
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            self._check_scope(conn, scope)
            result = conn.execute(
                "DELETE FROM assistant_memories WHERE principal=? AND project=? AND session_id=? AND kind=? AND key=?",
                (*scope.coordinates(), kind, key),
            )
            if not result.rowcount:
                raise AssistantRecordNotFound

    @staticmethod
    def _history(conn, scope, limit, style=None):
        rows = conn.execute(
            "SELECT request_id, message, reply, model, created_at, style FROM assistant_turns "
            "WHERE principal=? AND project=? AND session_id=? ORDER BY sequence DESC LIMIT ?",
            (*scope.coordinates(), limit),
        )
        turns = []
        for row in rows:
            if style is not None and row["style"] != style:
                break
            record = dict(row)
            del record["style"]
            turns.append(record)
        return turns[::-1]

    def history(self, scope):
        with self._connect() as conn:
            conn.execute("BEGIN")
            self._session(conn, scope)
            return self._history(conn, scope, MAX_TURNS)

    def conversation_context(self, scope):
        with self._connect() as conn:
            conn.execute("BEGIN")
            session = self._session(conn, scope)
            project_scope = AssistantSession(scope.principal, scope.project, "")
            local = self._record(conn, scope, "preference", "reply_style")
            project = self._record(conn, project_scope, "preference", "reply_style")
            preference = local if local and local["source"] == "explicit" else project or local
            style = STYLE_GUIDANCE.get(preference["value"], "") if preference else ""
            return style, self._history(conn, scope, 6, style), session["auto_memory"]

    def record_turn(self, scope, *, request_id, message, reply, model, style, auto_memory):
        validate_private_text(message, MAX_MESSAGE)
        validate_private_text(reply, 4096)
        validate_private_text(model, 100)
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            session = self._session(conn, scope)
            auto_style = re.fullmatch(r"I prefer (concise|detailed) replies\.?", message, flags=re.IGNORECASE)
            if auto_memory and session["auto_memory"] and auto_style:
                self._write_record(
                    conn, scope, "preference", "reply_style", auto_style.group(1).lower(), "auto_preference", request_id,
                )
            coordinates = scope.coordinates()
            conn.execute(
                "INSERT INTO assistant_turns (principal, project, session_id, request_id, message, reply, model, style, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (*coordinates, request_id, message, reply, model, style, timestamp()),
            )
            conn.execute("""
                DELETE FROM assistant_turns WHERE principal=? AND project=? AND session_id=?
                AND sequence NOT IN (SELECT sequence FROM assistant_turns
                    WHERE principal=? AND project=? AND session_id=? ORDER BY sequence DESC LIMIT ?)
            """, (*coordinates, *coordinates, MAX_TURNS))
