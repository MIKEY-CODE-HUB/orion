import os
import sqlite3
import json
from pathlib import Path
from datetime import datetime
from contextlib import contextmanager
from typing import Any

DEFAULT_DB_PATH = Path.home() / ".openjarvis/.state/orion_memory.db"
_ACTIVE_DB_PATH = None

def get_db_path():
    global _ACTIVE_DB_PATH
    if _ACTIVE_DB_PATH:
        return _ACTIVE_DB_PATH
    path_str = os.environ.get("ORION_MEMORY_DB", str(DEFAULT_DB_PATH))
    p = Path(path_str)
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        if p.exists() and not os.access(str(p), os.W_OK):
            raise PermissionError(f"Database file {p} is read-only")
        if not p.exists() and not os.access(str(p.parent), os.W_OK):
            raise PermissionError(f"Directory {p.parent} is read-only")
        test_conn = sqlite3.connect(str(p), timeout=5.0)
        test_conn.execute("CREATE TABLE IF NOT EXISTS _orion_probe (id INT)")
        test_conn.execute("INSERT INTO _orion_probe VALUES (1)")
        test_conn.execute("DELETE FROM _orion_probe WHERE id=1")
        test_conn.commit()
        test_conn.close()
        _ACTIVE_DB_PATH = p
    except Exception:
        fallback = Path("/tmp/orion_memory_fallback.db")
        _ACTIVE_DB_PATH = fallback
    return _ACTIVE_DB_PATH

@contextmanager
def get_connection():
    db_file = get_db_path()
    conn = sqlite3.connect(str(db_file), timeout=10.0)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        try:
            conn.close()
        except Exception:
            pass

def init_memory_db():
    """Initialize structured SQLite memory schema."""
    try:
        with get_connection() as conn:
            cursor = conn.cursor()
            
            # 1. Preferences & Facts Table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS facts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    category TEXT NOT NULL,
                    key TEXT UNIQUE NOT NULL,
                    value TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)
            
            # 2. Projects Registry Table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS projects (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT UNIQUE NOT NULL,
                    path TEXT NOT NULL,
                    description TEXT,
                    tech_stack TEXT,
                    last_accessed TEXT
                )
            """)
            
            # 3. Tasks & Checkpoints Table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS tasks (
                    id TEXT PRIMARY KEY,
                    description TEXT NOT NULL,
                    plan_json TEXT,
                    status TEXT NOT NULL,
                    output TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)
            
            # 4. Activity Log Table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS activity_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    action TEXT NOT NULL,
                    details TEXT
                )
            """)

            # 5. Scoped Memories Table (Milestone M2)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS scoped_memories (
                    id TEXT PRIMARY KEY,
                    owner_scope TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    content TEXT NOT NULL,
                    provenance TEXT,
                    validity TEXT NOT NULL DEFAULT 'ACTIVE',
                    sensitivity TEXT NOT NULL DEFAULT 'INTERNAL',
                    metadata_json TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_memories_scope ON scoped_memories (owner_scope)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_memories_kind ON scoped_memories (kind)")
            
            conn.commit()

            cursor.execute("SELECT COUNT(*) FROM facts")
            if cursor.fetchone()[0] == 0:
                _seed_initial_facts(conn)
    except Exception:
        pass

def _seed_initial_facts(conn):
    """Internal helper to populate base owner facts directly on an active connection."""
    now = datetime.now().isoformat()
    facts_to_seed = [
        # Identity
        ("identity", "name", "Sai Krishna (Sir Mikey)"),
        ("identity", "preferred_salutation", "Sir Mikey or Sir"),
        ("identity", "date_of_birth", "26 April 2004"),
        ("identity", "college", "Newton School of Technology (NST), Rishihood University, Sonipat, Haryana"),
        ("identity", "degree", "B.Tech Computer Science & Artificial Intelligence (2nd Year)"),
        ("identity", "mbti_personality", "INTJ-T (The Architect) - Strategic, independent, high agency, polymath ambitions"),
        
        # Career
        ("career", "primary_ambitions", "Elite Software Engineer, AI Systems Architect, Quantitative Trader"),
        ("career", "placement_target", "25+ LPA compensation package"),
        ("career", "target_companies", "JPMorgan Chase & Co, Tier-1 Tech, Quantitative Trading Firms"),
        ("career", "core_technical_skills", "Python, Next.js, React, Node.js, TypeScript, C++, Systems Architecture, Distributed Systems, AI Agents"),
        
        # Pedagogy
        ("pedagogy", "learning_framework", "WHAT -> WHY -> INTUITION (first principles and mental models before syntax)"),
        ("pedagogy", "intellectual_interests", "Artificial Intelligence, Operating Systems, Quantitative Finance, Mathematics, Philosophy, Psychology, History"),
        
        # Communication
        ("communication", "style", "Crisp, direct, witty, proactive like JARVIS. No sycophantic fillers. Respectful intellectual sparring partner."),
        ("communication", "languages", "English, Hindi, Hinglish (Roman and Devanagari script)")
    ]
    cursor = conn.cursor()
    for cat, k, v in facts_to_seed:
        cursor.execute("""
            INSERT INTO facts (category, key, value, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET
                value=excluded.value,
                category=excluded.category,
                updated_at=excluded.updated_at
        """, (cat, k.lower().strip(), v.strip(), now, now))
    conn.commit()

# --- Memory APIs ---
def store_fact(key, value, category="general"):
    """Store or update a learned fact or preference."""
    init_memory_db()
    now = datetime.now().isoformat()
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO facts (category, key, value, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET
                value=excluded.value,
                category=excluded.category,
                updated_at=excluded.updated_at
        """, (category, key.lower().strip(), value.strip(), now, now))
        conn.commit()
    return f"I have committed this to memory, Sir: '{key}' = '{value}'."

def search_facts(query=""):
    """Search and return structured records from the facts table."""
    with get_connection() as conn:
        cursor = conn.cursor()
        if query:
            q = f"%{query.lower().strip()}%"
            cursor.execute("SELECT category, key, value, updated_at FROM facts WHERE key LIKE ? OR value LIKE ? OR category LIKE ? ORDER BY category, key", (q, q, q))
        else:
            cursor.execute("SELECT category, key, value, updated_at FROM facts ORDER BY category, key")
        return [dict(r) for r in cursor.fetchall()]

def recall_facts(query=""):
    """Search or list stored facts in human-readable Markdown format."""
    rows = search_facts(query)
    if not rows:
        return "No matching memories found, Sir."
    res = ["🧠 **ORION PERSISTENT MEMORY STORE:**\n"]
    for r in rows:
        res.append(f"• [{r['category'].title()}] **{r['key']}**: {r['value']}")
    return "\n".join(res)

def delete_fact(key):
    """Delete a specific memory."""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM facts WHERE key = ?", (key.lower().strip(),))
        conn.commit()
        if cursor.rowcount > 0:
            return f"Memory '{key}' has been expunged, Sir."
        return f"No memory found matching '{key}', Sir."

def get_owner_profile():
    """Retrieve structured dictionary of owner attributes from persistent memory."""
    facts = search_facts()
    profile = {
        "identity": {},
        "career": {},
        "pedagogy": {},
        "communication": {},
        "general": {}
    }
    for f in facts:
        cat = f["category"].lower()
        if cat in profile:
            profile[cat][f["key"]] = f["value"]
        else:
            profile["general"][f["key"]] = f["value"]
    return profile

def get_system_prompt_context():
    """Format concise context string for LLM injection."""
    prof = get_owner_profile()
    ident = prof.get("identity", {})
    career = prof.get("career", {})
    pedagogy = prof.get("pedagogy", {})
    comm = prof.get("communication", {})
    
    parts = []
    if ident.get("name"):
        parts.append(f"Owner: {ident.get('name')}")
    if ident.get("college"):
        parts.append(f"Education: {ident.get('college')} ({ident.get('degree', 'B.Tech')})")
    if career.get("primary_ambitions"):
        parts.append(f"Career Target: {career.get('primary_ambitions')} (Target: {career.get('placement_target', '25+ LPA')})")
    if pedagogy.get("learning_framework"):
        parts.append(f"Pedagogy: {pedagogy.get('learning_framework')}")
    if comm.get("style"):
        parts.append(f"Tone: {comm.get('style')}")
    
    return " | ".join(parts)

def seed_owner_profile():
    """Seed comprehensive Master Specification Part 2 personal context idempotently."""
    init_memory_db()
    with get_connection() as conn:
        _seed_initial_facts(conn)
    return "Owner profile seeded successfully."

# --- Project Management APIs ---
def register_project(name, path, description="", tech_stack=""):
    init_memory_db()
    now = datetime.now().isoformat()
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO projects (name, path, description, tech_stack, last_accessed)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(name) DO UPDATE SET
                path=excluded.path,
                description=excluded.description,
                tech_stack=excluded.tech_stack,
                last_accessed=excluded.last_accessed
        """, (name.upper(), str(path), description, tech_stack, now))
        conn.commit()

def get_project(name):
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM projects WHERE name = ? OR name LIKE ?", (name.upper(), f"%{name.upper()}%"))
        row = cursor.fetchone()
        if row:
            return dict(row)
        return None

def list_registered_projects():
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM projects ORDER BY name")
        return [dict(r) for r in cursor.fetchall()]

list_projects = list_registered_projects

# --- Activity Logging APIs ---
def log_activity(action: str, details: Any = None):
    """Log an operational activity or model inference event into SQLite memory."""
    init_memory_db()
    now = datetime.now().isoformat()
    det_str = json.dumps(details) if isinstance(details, (dict, list)) else (str(details) if details is not None else "")
    try:
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("INSERT INTO activity_log (timestamp, action, details) VALUES (?, ?, ?)", (now, action, det_str))
            conn.commit()
    except Exception:
        pass

def get_recent_activity(limit: int = 10):
    """Retrieve recent activity log entries from SQLite memory."""
    init_memory_db()
    try:
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM activity_log ORDER BY id DESC LIMIT ?", (limit,))
            rows = cursor.fetchall()
            return [dict(r) for r in rows]
    except Exception:
        return []

# --- Scoped Memory APIs (Milestone M2) ---
def save_scoped_memory(
    owner_scope: str,
    kind: str,
    content: str,
    provenance: str = "USER_PROMPT",
    sensitivity: str = "INTERNAL",
    metadata: Any = None,
    memory_id: Any = None
) -> dict:
    """Persist or update a scoped memory record (GLOBAL, PROJECT:<id>, SESSION:<id>)."""
    import uuid
    init_memory_db()
    m_id = str(memory_id) if memory_id else f"mem_{uuid.uuid4().hex[:10]}"
    now = datetime.now().isoformat()
    meta_json = json.dumps(metadata) if metadata else "{}"

    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO scoped_memories (id, owner_scope, kind, content, provenance, validity, sensitivity, metadata_json, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, 'ACTIVE', ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                content = excluded.content,
                validity = excluded.validity,
                sensitivity = excluded.sensitivity,
                metadata_json = excluded.metadata_json,
                updated_at = excluded.updated_at
        """, (m_id, owner_scope, kind, content, provenance, sensitivity, meta_json, now, now))
        conn.commit()

    return {
        "id": m_id,
        "owner_scope": owner_scope,
        "kind": kind,
        "content": content,
        "provenance": provenance,
        "validity": "ACTIVE",
        "sensitivity": sensitivity,
        "metadata": metadata or {},
        "created_at": now,
        "updated_at": now
    }

def get_scoped_memory(memory_id: str) -> Any:
    init_memory_db()
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM scoped_memories WHERE id = ?", (memory_id,))
        row = cursor.fetchone()
        if not row:
            return None
        d = dict(row)
        try:
            d["metadata"] = json.loads(d.get("metadata_json") or "{}")
        except Exception:
            d["metadata"] = {}
        return d

def list_scoped_memories(
    owner_scope: Any = None,
    kind: Any = None,
    sensitivity: Any = None,
    validity: str = "ACTIVE",
    limit: int = 50
) -> list:
    init_memory_db()
    query = "SELECT * FROM scoped_memories WHERE validity = ?"
    params = [validity]
    if owner_scope:
        query += " AND owner_scope = ?"
        params.append(owner_scope)
    if kind:
        query += " AND kind = ?"
        params.append(kind)
    if sensitivity:
        query += " AND sensitivity = ?"
        params.append(sensitivity)
    query += " ORDER BY updated_at DESC LIMIT ?"
    params.append(limit)

    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(query, params)
        rows = cursor.fetchall()
        result = []
        for r in rows:
            d = dict(r)
            try:
                d["metadata"] = json.loads(d.get("metadata_json") or "{}")
            except Exception:
                d["metadata"] = {}
            result.append(d)
        return result

def search_scoped_memories(query: str, owner_scope: Any = None, limit: int = 10) -> list:
    init_memory_db()
    sql = "SELECT * FROM scoped_memories WHERE validity = 'ACTIVE' AND content LIKE ?"
    params = [f"%{query}%"]
    if owner_scope:
        sql += " AND owner_scope = ?"
        params.append(owner_scope)
    sql += " ORDER BY updated_at DESC LIMIT ?"
    params.append(limit)

    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(sql, params)
        rows = cursor.fetchall()
        result = []
        for r in rows:
            d = dict(r)
            try:
                d["metadata"] = json.loads(d.get("metadata_json") or "{}")
            except Exception:
                d["metadata"] = {}
            result.append(d)
        return result

def deprecate_scoped_memory(memory_id: str) -> bool:
    init_memory_db()
    now = datetime.now().isoformat()
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("UPDATE scoped_memories SET validity = 'DEPRECATED', updated_at = ? WHERE id = ?", (now, memory_id))
        conn.commit()
        return cursor.rowcount > 0

def delete_scoped_memory(memory_id: str) -> bool:
    init_memory_db()
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM scoped_memories WHERE id = ?", (memory_id,))
        conn.commit()
        return cursor.rowcount > 0

# Safely initialize database schema
try:
    init_memory_db()
except Exception:
    pass


@contextmanager
def private_sqlite(path: Path):
    """Open private assistant state without the legacy shared fallback."""
    import stat
    from contextlib import closing

    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
            raise PermissionError("Assistant database must be an owner-only regular file")
    finally:
        os.close(fd)
    with closing(sqlite3.connect(path, timeout=3)) as conn, conn:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA secure_delete = ON")
        yield conn
