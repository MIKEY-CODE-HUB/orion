"""Private, restart-safe Telegram binding, update journal and response outbox."""

import os
import time
from pathlib import Path
from uuid import uuid4

from orion_session import AssistantSession
from persistent_memory import private_sqlite

RECEIPT_DAYS = 7


def configured_telegram_state():
    default = Path.home() / ".local/share/orion/telegram.sqlite3"
    return TelegramState(Path(os.environ.get("ORION_TELEGRAM_DB", str(default))))


class TelegramState:
    def __init__(self, path):
        self.path = Path(path)

    def connect(self):
        return private_sqlite(self.path)

    def initialize(self, conn):
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        if version == 0:
            conn.executescript("""
                BEGIN IMMEDIATE;
                CREATE TABLE IF NOT EXISTS binding (
                    singleton INTEGER PRIMARY KEY CHECK(singleton=1), generation TEXT NOT NULL,
                    bot_id INTEGER NOT NULL, user_id INTEGER NOT NULL, chat_id INTEGER NOT NULL,
                    principal TEXT NOT NULL, project TEXT NOT NULL, session_id TEXT NOT NULL,
                    bound_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS cursors (bot_id INTEGER PRIMARY KEY, highest INTEGER, seen REAL NOT NULL);
                CREATE TABLE IF NOT EXISTS updates (
                    bot_id INTEGER NOT NULL, update_id INTEGER NOT NULL, generation TEXT NOT NULL,
                    received REAL NOT NULL, status TEXT NOT NULL, PRIMARY KEY(bot_id, update_id)
                );
                CREATE INDEX IF NOT EXISTS update_rate ON updates(generation, received);
                CREATE TABLE IF NOT EXISTS outgoing (
                    response_id TEXT PRIMARY KEY, bot_id INTEGER NOT NULL, update_id INTEGER NOT NULL,
                    page INTEGER NOT NULL, generation TEXT NOT NULL, text TEXT,
                    status TEXT NOT NULL, message_id INTEGER, created REAL NOT NULL,
                    UNIQUE(bot_id, update_id, page)
                );
                PRAGMA user_version=1;
                COMMIT;
            """)
        elif version != 1:
            raise RuntimeError("Unsupported Telegram state schema")

    @staticmethod
    def _binding(conn):
        row = conn.execute("SELECT * FROM binding WHERE singleton=1").fetchone()
        return dict(row) if row else None

    def binding(self):
        if not self.path.exists():
            return None
        with self.connect() as conn:
            self.initialize(conn)
            return self._binding(conn)

    def bind(self, scope, bot_id, user_id, chat_id):
        with self.connect() as conn:
            self.initialize(conn)
            conn.execute("BEGIN IMMEDIATE")
            previous = self._binding(conn)
            if previous and previous["principal"] != scope.principal:
                raise PermissionError
            if previous and (previous["bot_id"], previous["user_id"], previous["chat_id"],
                             previous["principal"], previous["project"], previous["session_id"]) == (
                bot_id, user_id, chat_id, *scope.coordinates(),
            ):
                return previous
            conn.execute(
                "INSERT OR REPLACE INTO binding VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?)",
                (uuid4().hex, bot_id, user_id, chat_id, *scope.coordinates(), time.time()),
            )
            conn.execute("UPDATE outgoing SET status='revoked', text=NULL WHERE status='pending'")
            return self._binding(conn)

    def unbind(self, scope):
        with self.connect() as conn:
            self.initialize(conn)
            conn.execute("BEGIN IMMEDIATE")
            row = self._binding(conn)
            if row and binding_scope(row) == scope:
                conn.execute("DELETE FROM binding")
                conn.execute("UPDATE outgoing SET status='revoked', text=NULL WHERE status='pending'")

    def recover(self, bot_id):
        with self.connect() as conn:
            self.initialize(conn)
            with conn:
                conn.execute("UPDATE updates SET status='interrupted' WHERE bot_id=? AND status='processing'", (bot_id,))
                conn.execute("UPDATE outgoing SET status='uncertain', text=NULL WHERE bot_id=? AND status='sending'", (bot_id,))

    def offset(self, bot_id):
        cutoff = time.time() - 6 * 86400
        with self.connect() as conn:
            self.initialize(conn)
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("DELETE FROM cursors WHERE bot_id=? AND seen<?", (bot_id, cutoff))
            row = conn.execute("SELECT highest FROM cursors WHERE bot_id=?", (bot_id,)).fetchone()
            return row[0] + 1 if row else 0

    def claim(self, bot_id, update_id, binding, authorized):
        with self.connect() as conn:
            self.initialize(conn)
            conn.execute("BEGIN IMMEDIATE")
            now = time.time()
            # A binding change invalidates an outstanding long-poll batch.
            current = self._binding(conn)
            if current != binding:
                return None
            cursor = conn.execute("SELECT highest FROM cursors WHERE bot_id=?", (bot_id,)).fetchone()
            if cursor and update_id <= cursor[0]:
                return None
            conn.execute("""
                INSERT INTO cursors VALUES (?, ?, ?) ON CONFLICT(bot_id) DO UPDATE SET
                highest=excluded.highest, seen=excluded.seen
            """, (bot_id, update_id, now))
            if not authorized:
                return None
            if conn.execute("SELECT 1 FROM updates WHERE bot_id=? AND update_id=?", (bot_id, update_id)).fetchone():
                return None
            generation = binding["generation"]
            statuses = conn.execute(
                "SELECT status FROM updates WHERE generation=? AND received>=? ORDER BY received DESC LIMIT 8",
                (generation, now - 30),
            ).fetchall()
            limited = sum(row["status"] != "limited" for row in statuses) >= 5
            # Do not persist unlimited rejected updates. Keep the five accepted events and one notice.
            if limited and any(row["status"] == "limited" for row in statuses):
                return None
            status = "limited" if limited else "processing"
            conn.execute("INSERT INTO updates VALUES (?, ?, ?, ?, ?)", (bot_id, update_id, generation, now, status))
            return status

    def complete(self, binding, update_id, pages):
        with self.connect() as conn:
            self.initialize(conn)
            conn.execute("BEGIN IMMEDIATE")
            if self._binding(conn) != binding:
                return
            changed = conn.execute("""
                UPDATE updates SET status=CASE WHEN status='limited' THEN 'limited' ELSE 'completed' END
                WHERE bot_id=? AND update_id=? AND generation=? AND status IN ('processing','limited')
            """, (binding["bot_id"], update_id, binding["generation"]))
            if changed.rowcount:
                conn.executemany(
                    "INSERT OR IGNORE INTO outgoing VALUES (?, ?, ?, ?, ?, ?, 'pending', NULL, ?)",
                    [(uuid4().hex, binding["bot_id"], update_id, i, binding["generation"], page, time.time())
                     for i, page in enumerate(pages)],
                )

    def next_response(self, binding):
        with self.connect() as conn:
            self.initialize(conn)
            conn.execute("BEGIN IMMEDIATE")
            if self._binding(conn) != binding:
                return None
            row = conn.execute("""
                SELECT response_id, text FROM outgoing WHERE generation=? AND status='pending' AND created>=?
                ORDER BY update_id, page LIMIT 1
            """, (binding["generation"], max(binding["bound_at"], time.time() - 3600))).fetchone()
            if row:
                conn.execute("UPDATE outgoing SET status='sending' WHERE response_id=?", (row["response_id"],))
                return dict(row)
            return None

    def delivered(self, response_id, message_id):
        with self.connect() as conn:
            self.initialize(conn)
            conn.execute("UPDATE outgoing SET status=?, message_id=?, text=NULL WHERE response_id=? AND status='sending'",
                         ("sent" if message_id is not None else "uncertain", message_id, response_id))

    def prune(self):
        now = time.time()
        with self.connect() as conn:
            self.initialize(conn)
            conn.execute("UPDATE outgoing SET text=NULL, status='expired' WHERE status='pending' AND created<?",
                         (now - 3600,))
            conn.execute("DELETE FROM outgoing WHERE created<?", (now - RECEIPT_DAYS * 86400,))
            conn.execute("DELETE FROM updates WHERE received<?", (now - RECEIPT_DAYS * 86400,))


def binding_scope(binding):
    return AssistantSession(binding["principal"], binding["project"], binding["session_id"])
