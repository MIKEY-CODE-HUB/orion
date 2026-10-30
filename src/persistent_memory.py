import sqlite3
import json
from pathlib import Path
from datetime import datetime

DB_PATH = Path.home() / ".openjarvis/.state/orion_memory.db"
DB_PATH.parent.mkdir(parents=True, exist_ok=True)

def get_connection():
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn

def init_memory_db():
    """Initialize structured SQLite memory schema."""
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
        
        # 4. Context & Activity History
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS activity_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                action TEXT NOT NULL,
                details TEXT
            )
        """)
        
        conn.commit()

# --- Memory APIs ---
def store_fact(key, value, category="general"):
    """Store or update a learned fact or preference."""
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

def recall_facts(query=""):
    """Search or list stored facts."""
    with get_connection() as conn:
        cursor = conn.cursor()
        if query:
            q = f"%{query.lower().strip()}%"
            cursor.execute("SELECT category, key, value FROM facts WHERE key LIKE ? OR value LIKE ?", (q, q))
        else:
            cursor.execute("SELECT category, key, value FROM facts ORDER BY category, key")
        rows = cursor.fetchall()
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

# --- Project Management APIs ---
def register_project(name, path, description="", tech_stack=""):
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

# Initialize database schema immediately
init_memory_db()
