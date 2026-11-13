#!/usr/bin/env python3
"""
ORION Personal Assistant Architecture & Integrations (Milestone M5)
Provides:
1. Secure macOS Automation: Safe App Launcher, Policy-Bounded File Operations, Safe AppleScript, Browser Navigator
2. Personal Operations: Contacts Store, Calendar (Draft-First Scoped Authorization), Email (Draft-First Scoped Authorization)
3. Telegram Integration with truthful BLOCKED status when unconfigured and sandbox verification
4. Calling Adapter: VoIP Architecture, Transparent AI Self-Identification, Safe Refusal/Transfer, Continuity Analysis, Sandbox Simulator
5. Durable Reminders & Follow-ups: Idempotent scheduling, restart recovery without duplicate side effects, sleep caveats
"""
import os
import sys
import re
import json
import time
import hmac
import uuid
import secrets
import hashlib
import sqlite3
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from dataclasses import dataclass, asdict, field
from typing import Dict, List, Optional, Any, Tuple

# Add src to path
SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

try:
    import security_audit
except ImportError:
    security_audit = None

try:
    from filesystem_policy import filesystem_policy, issue_authority_token, AuthorityToken
except ImportError:
    filesystem_policy = None
    issue_authority_token = None
    AuthorityToken = None

STATE_DIR = Path.home() / ".openjarvis/.state"
FALLBACK_STATE_DIR = Path("/tmp/orion_state")

def get_state_dir() -> Path:
    try:
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        return STATE_DIR
    except Exception:
        FALLBACK_STATE_DIR.mkdir(parents=True, exist_ok=True)
        return FALLBACK_STATE_DIR

# ----------------------------------------------------------------------
# Action Receipt & Execution Logging
# ----------------------------------------------------------------------

@dataclass
class ActionReceipt:
    receipt_id: str
    action_type: str
    target: str
    status: str  # SUCCESS, FAILED, BLOCKED, PENDING_CONFIRMATION
    details: Dict[str, Any]
    reversible: bool
    reversion_command: Optional[str]
    timestamp: str
    verification: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

def generate_receipt_id(action_type: str) -> str:
    return f"rcpt_{action_type}_{int(time.time())}_{secrets.token_hex(4)}"

# ----------------------------------------------------------------------
# 1. macOS Secure Automation Adapters
# ----------------------------------------------------------------------

class AppLauncher:
    """
    Safely launches and manages macOS applications using an explicit allowlist.
    Prevents command injection, arbitrary binary execution, and path escapes.
    """
    ALLOWED_APPS = {
        "visual studio code": "Visual Studio Code",
        "vscode": "Visual Studio Code",
        "code": "Visual Studio Code",
        "safari": "Safari",
        "google chrome": "Google Chrome",
        "chrome": "Google Chrome",
        "terminal": "Terminal",
        "finder": "Finder",
        "notes": "Notes",
        "calendar": "Calendar",
        "reminders": "Reminders",
        "spotify": "Spotify",
        "slack": "Slack",
        "whatsapp": "WhatsApp",
        "messages": "Messages",
        "mail": "Mail",
        "preview": "Preview",
        "system settings": "System Settings",
        "calculator": "Calculator",
    }

    FORBIDDEN_CHARS = set(";&|`$><!\\/\"'\n\r\t")

    @classmethod
    def launch_app(cls, app_name: str) -> ActionReceipt:
        receipt_id = generate_receipt_id("app_open")
        ts = datetime.now(timezone.utc).isoformat()

        if not app_name or not isinstance(app_name, str):
            return ActionReceipt(
                receipt_id=receipt_id,
                action_type="app_open",
                target=str(app_name),
                status="FAILED",
                details={"error": "Invalid app name specified"},
                reversible=False,
                reversion_command=None,
                timestamp=ts,
                verification="INVALID_INPUT"
            )

        # Sanitize against path separators or shell metacharacters
        clean_input = app_name.strip()
        if any(c in cls.FORBIDDEN_CHARS for c in clean_input) or "/" in clean_input or ".." in clean_input:
            if security_audit:
                security_audit.log_security_event(
                    "MALICIOUS_APP_LAUNCH_BLOCKED",
                    "CRITICAL",
                    "APP_LAUNCHER",
                    {"input": clean_input},
                    "REJECTED_METASYMBOLS"
                )
            return ActionReceipt(
                receipt_id=receipt_id,
                action_type="app_open",
                target=clean_input,
                status="BLOCKED",
                details={"error": "Security refusal: Path traversal or shell characters in application name"},
                reversible=False,
                reversion_command=None,
                timestamp=ts,
                verification="POLICY_DENIED"
            )

        canonical = cls.ALLOWED_APPS.get(clean_input.lower())
        if not canonical:
            return ActionReceipt(
                receipt_id=receipt_id,
                action_type="app_open",
                target=clean_input,
                status="BLOCKED",
                details={
                    "error": f"Application '{clean_input}' is not on the policy allowlist",
                    "allowed_apps": sorted(list(set(cls.ALLOWED_APPS.values())))
                },
                reversible=False,
                reversion_command=None,
                timestamp=ts,
                verification="POLICY_NOT_ALLOWLISTED"
            )

        # Execute safe open -a
        try:
            cmd = ["/usr/bin/open", "-a", canonical]
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
            if res.returncode == 0:
                return ActionReceipt(
                    receipt_id=receipt_id,
                    action_type="app_open",
                    target=canonical,
                    status="SUCCESS",
                    details={"canonical_app": canonical, "pid_launched": True},
                    reversible=True,
                    reversion_command=f"osascript -e 'tell application \"{canonical}\" to quit'",
                    timestamp=ts,
                    verification="VERIFIED_OPEN_DISPATCH"
                )
            else:
                return ActionReceipt(
                    receipt_id=receipt_id,
                    action_type="app_open",
                    target=canonical,
                    status="FAILED",
                    details={"stderr": res.stderr.strip(), "returncode": res.returncode},
                    reversible=False,
                    reversion_command=None,
                    timestamp=ts,
                    verification="SUBPROCESS_NONZERO"
                )
        except Exception as e:
            return ActionReceipt(
                receipt_id=receipt_id,
                action_type="app_open",
                target=canonical,
                status="FAILED",
                details={"exception": str(e)},
                reversible=False,
                reversion_command=None,
                timestamp=ts,
                verification="EXECUTION_ERROR"
            )


class BrowserNavigator:
    """
    Validates and safely opens web URLs in the default macOS browser.
    Rejects dangerous URI schemes (file://, javascript:, data:) and loopback metadata exploits.
    """
    BLOCKED_HOSTS = {
        "169.254.169.254", # AWS/GCP cloud metadata
        "metadata.google.internal",
        "instance-data",
    }

    @classmethod
    def open_url(cls, url: str) -> ActionReceipt:
        receipt_id = generate_receipt_id("browser_open")
        ts = datetime.now(timezone.utc).isoformat()

        clean_url = (url or "").strip()
        if not (clean_url.startswith("http://") or clean_url.startswith("https://")):
            return ActionReceipt(
                receipt_id=receipt_id,
                action_type="browser_open",
                target=clean_url,
                status="BLOCKED",
                details={"error": "Only http:// and https:// URLs are permitted. file://, javascript:, and custom schemes are strictly blocked."},
                reversible=False,
                reversion_command=None,
                timestamp=ts,
                verification="POLICY_SCHEME_DENIED"
            )

        # Parse hostname
        try:
            import urllib.parse
            parsed = urllib.parse.urlparse(clean_url)
            host = (parsed.hostname or "").lower()
            if host in cls.BLOCKED_HOSTS:
                return ActionReceipt(
                    receipt_id=receipt_id,
                    action_type="browser_open",
                    target=clean_url,
                    status="BLOCKED",
                    details={"error": f"Target host '{host}' is in the security blackhole list."},
                    reversible=False,
                    reversion_command=None,
                    timestamp=ts,
                    verification="METADATA_IP_BLOCKED"
                )
        except Exception as e:
            return ActionReceipt(
                receipt_id=receipt_id,
                action_type="browser_open",
                target=clean_url,
                status="FAILED",
                details={"error": f"URL parsing error: {e}"},
                reversible=False,
                reversion_command=None,
                timestamp=ts,
                verification="MALFORMED_URL"
            )

        try:
            cmd = ["/usr/bin/open", clean_url]
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
            if res.returncode == 0:
                return ActionReceipt(
                    receipt_id=receipt_id,
                    action_type="browser_open",
                    target=clean_url,
                    status="SUCCESS",
                    details={"url": clean_url},
                    reversible=False,
                    reversion_command=None,
                    timestamp=ts,
                    verification="VERIFIED_BROWSER_DISPATCH"
                )
            else:
                return ActionReceipt(
                    receipt_id=receipt_id,
                    action_type="browser_open",
                    target=clean_url,
                    status="FAILED",
                    details={"stderr": res.stderr.strip()},
                    reversible=False,
                    reversion_command=None,
                    timestamp=ts,
                    verification="OPEN_CMD_FAILED"
                )
        except Exception as e:
            return ActionReceipt(
                receipt_id=receipt_id,
                action_type="browser_open",
                target=clean_url,
                status="FAILED",
                details={"exception": str(e)},
                reversible=False,
                reversion_command=None,
                timestamp=ts,
                verification="EXECUTION_ERROR"
            )


class AppleScriptActionType:
    GET_FRONTMOST_APP = "GET_FRONTMOST_APP"
    ACTIVATE_APP = "ACTIVATE_APP"
    GET_SAFARI_FRONT_URL = "GET_SAFARI_FRONT_URL"
    GET_AUDIO_VOLUME = "GET_AUDIO_VOLUME"
    SET_AUDIO_VOLUME = "SET_AUDIO_VOLUME"
    QUIT_APP = "QUIT_APP"


class TypedAppleScriptAdapter:
    """
    Typed, template-bounded AppleScript Adapter.
    P0 FIX (Issue #11):
    Strictly forbids caller-supplied raw AppleScript code in chat/API.
    Executes ONLY validated, hardcoded script templates parameterized by strict policy allowlists.
    """
    ALLOWED_ACTIONS = {
        AppleScriptActionType.GET_FRONTMOST_APP,
        AppleScriptActionType.ACTIVATE_APP,
        AppleScriptActionType.GET_SAFARI_FRONT_URL,
        AppleScriptActionType.GET_AUDIO_VOLUME,
        AppleScriptActionType.SET_AUDIO_VOLUME,
        AppleScriptActionType.QUIT_APP,
    }

    @classmethod
    def execute_typed_action(cls, action_type: str, params: Optional[Dict[str, Any]] = None, description: str = "") -> ActionReceipt:
        receipt_id = generate_receipt_id("applescript_typed")
        ts = datetime.now(timezone.utc).isoformat()
        params = params or {}

        if action_type not in cls.ALLOWED_ACTIONS:
            if security_audit:
                security_audit.log_security_event(
                    "UNAUTHORIZED_APPLESCRIPT_ACTION_BLOCKED",
                    "CRITICAL",
                    "TYPED_APPLESCRIPT_ADAPTER",
                    {"action_type": str(action_type)},
                    "REJECTED_UNKNOWN_OR_RAW_ACTION"
                )
            return ActionReceipt(
                receipt_id=receipt_id,
                action_type="applescript_typed",
                target=str(action_type),
                status="BLOCKED",
                details={
                    "error": f"AppleScript action '{action_type}' is not permitted. Raw scripts are prohibited.",
                    "allowed_actions": sorted(list(cls.ALLOWED_ACTIONS))
                },
                reversible=False,
                reversion_command=None,
                timestamp=ts,
                verification="POLICY_ACTION_NOT_ALLOWLISTED"
            )

        # Template compilation with strict parameter validation
        script_code = ""
        reversion_cmd = None

        if action_type == AppleScriptActionType.GET_FRONTMOST_APP:
            script_code = 'tell application "System Events" to get name of first application process whose frontmost is true'

        elif action_type == AppleScriptActionType.ACTIVATE_APP:
            app_name = (params.get("app_name") or "").strip()
            canonical = AppLauncher.ALLOWED_APPS.get(app_name.lower())
            if not canonical:
                return ActionReceipt(
                    receipt_id=receipt_id,
                    action_type="applescript_typed",
                    target=app_name,
                    status="BLOCKED",
                    details={"error": f"Application '{app_name}' is not allowlisted for activation."},
                    reversible=False,
                    reversion_command=None,
                    timestamp=ts,
                    verification="TARGET_APP_NOT_ALLOWLISTED"
                )
            script_code = f'tell application "{canonical}" to activate'
            reversion_cmd = f'osascript -e \'tell application "{canonical}" to quit\''

        elif action_type == AppleScriptActionType.QUIT_APP:
            app_name = (params.get("app_name") or "").strip()
            canonical = AppLauncher.ALLOWED_APPS.get(app_name.lower())
            if not canonical:
                return ActionReceipt(
                    receipt_id=receipt_id,
                    action_type="applescript_typed",
                    target=app_name,
                    status="BLOCKED",
                    details={"error": f"Application '{app_name}' is not allowlisted to quit."},
                    reversible=False,
                    reversion_command=None,
                    timestamp=ts,
                    verification="TARGET_APP_NOT_ALLOWLISTED"
                )
            script_code = f'tell application "{canonical}" to quit'

        elif action_type == AppleScriptActionType.GET_SAFARI_FRONT_URL:
            script_code = 'tell application "Safari" to if (count of windows) > 0 and (count of tabs of front window) > 0 then get URL of current tab of front window else return ""'

        elif action_type == AppleScriptActionType.GET_AUDIO_VOLUME:
            script_code = 'output volume of (get volume settings)'

        elif action_type == AppleScriptActionType.SET_AUDIO_VOLUME:
            try:
                vol = int(params.get("volume", 50))
                vol = max(0, min(100, vol))
            except (ValueError, TypeError):
                vol = 50
            script_code = f'set volume output volume {vol}'

        try:
            res = subprocess.run(["osascript", "-e", script_code], capture_output=True, text=True, timeout=5)
            if res.returncode == 0:
                return ActionReceipt(
                    receipt_id=receipt_id,
                    action_type="applescript_typed",
                    target=action_type,
                    status="SUCCESS",
                    details={"action": action_type, "params": params, "stdout": res.stdout.strip()},
                    reversible=bool(reversion_cmd),
                    reversion_command=reversion_cmd,
                    timestamp=ts,
                    verification="TYPED_OSASCRIPT_SUCCESS"
                )
            else:
                return ActionReceipt(
                    receipt_id=receipt_id,
                    action_type="applescript_typed",
                    target=action_type,
                    status="FAILED",
                    details={"stderr": res.stderr.strip(), "action": action_type},
                    reversible=False,
                    reversion_command=None,
                    timestamp=ts,
                    verification="TYPED_OSASCRIPT_NONZERO"
                )
        except Exception as e:
            return ActionReceipt(
                receipt_id=receipt_id,
                action_type="applescript_typed",
                target=action_type,
                status="FAILED",
                details={"exception": str(e), "action": action_type},
                reversible=False,
                reversion_command=None,
                timestamp=ts,
                verification="SUBPROCESS_ERROR"
            )

    @classmethod
    def execute_raw_script_refused(cls, raw_script: str) -> ActionReceipt:
        """Explicitly refuses arbitrary raw AppleScript submissions."""
        receipt_id = generate_receipt_id("applescript_raw")
        ts = datetime.now(timezone.utc).isoformat()
        if security_audit:
            security_audit.log_security_event(
                "RAW_APPLESCRIPT_SUBMISSION_REJECTED",
                "CRITICAL",
                "TYPED_APPLESCRIPT_ADAPTER",
                {"snippet": (raw_script or "")[:100]},
                "REJECTED_RAW_CODE_POLICY"
            )
        return ActionReceipt(
            receipt_id=receipt_id,
            action_type="applescript_raw",
            target="raw_script",
            status="BLOCKED",
            details={
                "error": "Security policy strictly prohibits execution of arbitrary raw AppleScript. Use typed allowlisted actions (e.g. GET_FRONTMOST_APP, ACTIVATE_APP, GET_SAFARI_FRONT_URL, SET_AUDIO_VOLUME).",
                "allowed_actions": sorted(list(cls.ALLOWED_ACTIONS))
            },
            reversible=False,
            reversion_command=None,
            timestamp=ts,
            verification="RAW_APPLESCRIPT_FORBIDDEN"
        )


class SafeAppleScriptAdapter:
    """Backward-compatible proxy enforcing typed templates and rejecting raw script strings."""
    @classmethod
    def execute_script(cls, script_text: str, description: str = "Automated AppleScript") -> ActionReceipt:
        # Strictly refuse arbitrary caller-provided raw script
        return TypedAppleScriptAdapter.execute_raw_script_refused(script_text)

    @classmethod
    def execute_typed_action(cls, action_type: str, params: Optional[Dict[str, Any]] = None, description: str = "") -> ActionReceipt:
        return TypedAppleScriptAdapter.execute_typed_action(action_type, params=params, description=description)


class PolicyFileOperations:
    """
    Policy-enforced filesystem operations strictly confined to allowed roots.
    """
    @classmethod
    def safe_read(cls, file_path: str, authority_token: Any = None) -> ActionReceipt:
        receipt_id = generate_receipt_id("file_read")
        ts = datetime.now(timezone.utc).isoformat()

        if filesystem_policy:
            decision = filesystem_policy.validate_target_path(file_path)
            if not decision.allowed:
                return ActionReceipt(
                    receipt_id=receipt_id,
                    action_type="file_read",
                    target=file_path,
                    status="BLOCKED",
                    details={"reason": decision.reason},
                    reversible=False,
                    reversion_command=None,
                    timestamp=ts,
                    verification="FILESYSTEM_POLICY_DENIED"
                )
            resolved = decision.resolved_path
        else:
            resolved = str(Path(file_path).resolve())

        try:
            p = Path(resolved)
            if not p.exists() or not p.is_file():
                return ActionReceipt(
                    receipt_id=receipt_id,
                    action_type="file_read",
                    target=file_path,
                    status="FAILED",
                    details={"error": "File does not exist or is not a regular file"},
                    reversible=False,
                    reversion_command=None,
                    timestamp=ts,
                    verification="FILE_NOT_FOUND"
                )
            content = p.read_text(encoding="utf-8", errors="replace")[:10000]
            return ActionReceipt(
                receipt_id=receipt_id,
                action_type="file_read",
                target=resolved,
                status="SUCCESS",
                details={"bytes": p.stat().st_size, "snippet": content[:200]},
                reversible=False,
                reversion_command=None,
                timestamp=ts,
                verification="DISK_READ_VERIFIED"
            )
        except Exception as e:
            return ActionReceipt(
                receipt_id=receipt_id,
                action_type="file_read",
                target=file_path,
                status="FAILED",
                details={"exception": str(e)},
                reversible=False,
                reversion_command=None,
                timestamp=ts,
                verification="IO_ERROR"
            )


# ----------------------------------------------------------------------
# 2. Personal Operations: Contacts, Calendar, Email
# ----------------------------------------------------------------------

class ContactsStore:
    """
    Local SQLite Contacts Store providing fast lookups by name, phone, email, or role.
    """
    def __init__(self, db_path: Optional[Path] = None):
        self.db_path = db_path or (get_state_dir() / "contacts.db")
        self._init_db()

    def _init_db(self):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS contacts (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    email TEXT,
                    phone TEXT,
                    role TEXT,
                    notes TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_contacts_name ON contacts (name)")
            conn.commit()
            # Seed initial contacts if empty
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM contacts")
            if cursor.fetchone()[0] == 0:
                now = datetime.now(timezone.utc).isoformat()
                initial = [
                    ("c_mikey", "Sir Mikey", "mikey@orion.local", "+1-555-0100", "Principal Executive", "System Owner", now, now),
                    ("c_alex", "Alex Chen", "alex.chen@orion.local", "+1-555-0122", "Lead Architect", "Infrastructure Partner", now, now),
                    ("c_sarah", "Sarah Jenkins", "sarah.j@orion.local", "+1-555-0144", "Operations Director", "Scheduling Coordinator", now, now),
                    ("c_team", "Core Ops Team", "ops-team@orion.local", "+1-555-0199", "Engineering Team", "General Inquiries", now, now),
                ]
                conn.executemany("INSERT INTO contacts VALUES (?, ?, ?, ?, ?, ?, ?, ?)", initial)
                conn.commit()

    def search_contacts(self, query: str) -> List[Dict[str, Any]]:
        clean = f"%{(query or '').strip()}%"
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM contacts 
                WHERE name LIKE ? OR email LIKE ? OR phone LIKE ? OR role LIKE ? OR notes LIKE ?
                ORDER BY name ASC
            """, (clean, clean, clean, clean, clean))
            return [dict(r) for r in cursor.fetchall()]

    def add_contact(self, name: str, email: str = "", phone: str = "", role: str = "", notes: str = "") -> Dict[str, Any]:
        cid = f"c_{secrets.token_hex(4)}"
        now = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                INSERT INTO contacts (id, name, email, phone, role, notes, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (cid, name.strip(), email.strip(), phone.strip(), role.strip(), notes.strip(), now, now))
            conn.commit()
        return {"id": cid, "name": name, "email": email, "phone": phone, "role": role, "status": "CREATED"}

    def list_all(self) -> List[Dict[str, Any]]:
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM contacts ORDER BY name ASC")
            return [dict(r) for r in cursor.fetchall()]


class CalendarStore:
    """
    Calendar Operations Adapter with Draft-First Scoped Authorization.
    Creating or editing calendar entries generates a DRAFT requiring explicit confirmation.
    Zero silent mutations allowed.
    Production calendar starts clean (CALENDAR_LOCAL) with zero fictional events.
    """
    provider_status = "CALENDAR_LOCAL"

    def __init__(self, db_path: Optional[Path] = None):
        self.db_path = db_path or (get_state_dir() / "calendar.db")
        self._init_db()

    def _init_db(self):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS calendar_events (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    start_time TEXT NOT NULL,
                    end_time TEXT NOT NULL,
                    location TEXT,
                    notes TEXT,
                    status TEXT NOT NULL, -- DRAFT, CONFIRMED, CANCELLED
                    confirmation_token TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_cal_status ON calendar_events (status)")
            conn.commit()

    def seed_test_calendar_fixtures(self):
        """Test-only fixture helper to seed sample events for verification test suites."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM calendar_events")
            if cursor.fetchone()[0] == 0:
                now = datetime.now(timezone.utc).isoformat()
                sample = [
                    ("evt_01", "Orion Milestone Architecture Review", "2026-11-14T10:00:00Z", "2026-11-14T11:00:00Z", "Virtual / Console", "Review M5 Voice and Automation gates", "CONFIRMED", None, now, now),
                    ("evt_02", "Autonomous System Synchronization", "2026-11-14T14:30:00Z", "2026-11-14T15:15:00Z", "Command Centre", "Daily state reconciliation and security check", "CONFIRMED", None, now, now),
                ]
                conn.executemany("INSERT INTO calendar_events VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", sample)
                conn.commit()

    def list_events(self, include_drafts: bool = False) -> List[Dict[str, Any]]:
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            if include_drafts:
                cursor.execute("SELECT * FROM calendar_events ORDER BY start_time ASC")
            else:
                cursor.execute("SELECT * FROM calendar_events WHERE status = 'CONFIRMED' ORDER BY start_time ASC")
            return [dict(r) for r in cursor.fetchall()]

    def create_event_draft(self, title: str, start_time: str, end_time: str, location: str = "", notes: str = "") -> Dict[str, Any]:
        """Creates a pending draft requiring explicit confirmation token to commit."""
        eid = f"evt_draft_{secrets.token_hex(4)}"
        token = f"tok_cal_{secrets.token_hex(8)}"
        now = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                INSERT INTO calendar_events (id, title, start_time, end_time, location, notes, status, confirmation_token, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, 'DRAFT', ?, ?, ?)
            """, (eid, title.strip(), start_time.strip(), end_time.strip(), location.strip(), notes.strip(), token, now, now))
            conn.commit()
        return {
            "draft_id": eid,
            "title": title,
            "start_time": start_time,
            "end_time": end_time,
            "status": "DRAFT",
            "confirmation_required": True,
            "confirmation_token": token,
            "instructions": "Call confirm_event_draft(draft_id, confirmation_token) to commit this event to Calendar."
        }

    def confirm_event_draft(self, draft_id: str, confirmation_token: str) -> ActionReceipt:
        receipt_id = generate_receipt_id("calendar_confirm")
        ts = datetime.now(timezone.utc).isoformat()

        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM calendar_events WHERE id = ?", (draft_id,))
            row = cursor.fetchone()
            if not row:
                return ActionReceipt(
                    receipt_id=receipt_id,
                    action_type="calendar_confirm",
                    target=draft_id,
                    status="FAILED",
                    details={"error": "Draft event not found"},
                    reversible=False,
                    reversion_command=None,
                    timestamp=ts,
                    verification="DRAFT_NOT_FOUND"
                )
            event = dict(row)
            if event["status"] != "DRAFT":
                return ActionReceipt(
                    receipt_id=receipt_id,
                    action_type="calendar_confirm",
                    target=draft_id,
                    status="FAILED",
                    details={"error": f"Event is already in status '{event['status']}'"},
                    reversible=False,
                    reversion_command=None,
                    timestamp=ts,
                    verification="INVALID_STATUS"
                )
            if not hmac.compare_digest(event.get("confirmation_token") or "", confirmation_token):
                return ActionReceipt(
                    receipt_id=receipt_id,
                    action_type="calendar_confirm",
                    target=draft_id,
                    status="BLOCKED",
                    details={"error": "Invalid confirmation token supplied"},
                    reversible=False,
                    reversion_command=None,
                    timestamp=ts,
                    verification="TOKEN_MISMATCH"
                )

            # Confirm event
            now = datetime.now(timezone.utc).isoformat()
            conn.execute("UPDATE calendar_events SET status = 'CONFIRMED', confirmation_token = NULL, updated_at = ? WHERE id = ?", (now, draft_id))
            conn.commit()

        return ActionReceipt(
            receipt_id=receipt_id,
            action_type="calendar_confirm",
            target=draft_id,
            status="SUCCESS",
            details={"title": event["title"], "start_time": event["start_time"], "end_time": event["end_time"]},
            reversible=True,
            reversion_command=f"cancel_calendar_event('{draft_id}')",
            timestamp=ts,
            verification="EVENT_CONFIRMED_COMMITTED"
        )


class EmailDraftStore:
    """
    Email Operations Adapter with Draft-First Scoped Authorization.
    Drafts are created and staged. Sending requires an authentic confirmation token.
    If external email provider credentials are not set, live send returns truthful BLOCKED.
    """
    def __init__(self, db_path: Optional[Path] = None):
        self.db_path = db_path or (get_state_dir() / "emails.db")
        self._init_db()

    def _init_db(self):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS email_drafts (
                    id TEXT PRIMARY KEY,
                    recipient TEXT NOT NULL,
                    subject TEXT NOT NULL,
                    body TEXT NOT NULL,
                    status TEXT NOT NULL, -- DRAFT, SUBMITTED_TO_SMTP, BLOCKED_UNCONFIGURED, CANCELLED, SENT_SANDBOX, FAILED
                    confirmation_token TEXT,
                    message_id TEXT,
                    created_at TEXT NOT NULL,
                    sent_at TEXT
                )
            """)
            conn.commit()

    def list_drafts(self) -> List[Dict[str, Any]]:
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM email_drafts ORDER BY created_at DESC")
            return [dict(r) for r in cursor.fetchall()]

    def create_draft(self, recipient: str, subject: str, body: str) -> Dict[str, Any]:
        did = f"email_{secrets.token_hex(4)}"
        token = f"tok_mail_{secrets.token_hex(8)}"
        now = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                INSERT INTO email_drafts (id, recipient, subject, body, status, confirmation_token, created_at)
                VALUES (?, ?, ?, ?, 'DRAFT', ?, ?)
            """, (did, recipient.strip(), subject.strip(), body.strip(), token, now))
            conn.commit()
        return {
            "draft_id": did,
            "recipient": recipient,
            "subject": subject,
            "body": body,
            "status": "DRAFT",
            "confirmation_required": True,
            "confirmation_token": token,
            "instructions": "Call send_email_with_confirmation(draft_id, confirmation_token) to dispatch this email."
        }

    def get_draft(self, draft_id: str) -> Optional[Dict[str, Any]]:
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM email_drafts WHERE id = ?", (draft_id,))
            row = cursor.fetchone()
            return dict(row) if row else None

    def send_with_confirmation(
        self,
        draft_id: str,
        confirmation_token: str,
        allow_sandbox_mock: bool = False,
        operator_authority_token: Optional[Any] = None
    ) -> ActionReceipt:
        receipt_id = generate_receipt_id("email_send")
        ts = datetime.now(timezone.utc).isoformat()

        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM email_drafts WHERE id = ?", (draft_id,))
            row = cursor.fetchone()
            if not row:
                return ActionReceipt(
                    receipt_id=receipt_id,
                    action_type="email_send",
                    target=draft_id,
                    status="FAILED",
                    details={"error": "Draft email not found"},
                    reversible=False,
                    reversion_command=None,
                    timestamp=ts,
                    verification="DRAFT_NOT_FOUND"
                )
            draft = dict(row)

            # Prevent duplicate submissions
            if draft["status"] in ("SUBMITTED_TO_SMTP", "PROVIDER_ACCEPTED", "SENT", "SENT_SANDBOX"):
                return ActionReceipt(
                    receipt_id=receipt_id,
                    action_type="email_send",
                    target=draft["recipient"],
                    status="BLOCKED",
                    details={"error": f"Email draft '{draft_id}' has already been submitted to provider. Duplicate dispatch prevented."},
                    reversible=False,
                    reversion_command=None,
                    timestamp=ts,
                    verification="DUPLICATE_SUBMISSION_PREVENTED"
                )

            if draft["status"] != "DRAFT":
                return ActionReceipt(
                    receipt_id=receipt_id,
                    action_type="email_send",
                    target=draft_id,
                    status="FAILED",
                    details={"error": f"Email is in status '{draft['status']}', expected DRAFT"},
                    reversible=False,
                    reversion_command=None,
                    timestamp=ts,
                    verification="INVALID_STATUS"
                )

            # Scoped authority token verification if provided
            if operator_authority_token:
                from filesystem_policy import verify_scoped_authority_token
                token_check = verify_scoped_authority_token(
                    operator_authority_token,
                    required_action="EMAIL_DISPATCH",
                    required_target=draft["recipient"],
                    consume=True
                )
                if not token_check["valid"]:
                    return ActionReceipt(
                        receipt_id=receipt_id,
                        action_type="email_send",
                        target=draft["recipient"],
                        status="BLOCKED",
                        details={"error": f"Operator authority token rejected: {token_check['reason']}"},
                        reversible=False,
                        reversion_command=None,
                        timestamp=ts,
                        verification=token_check["reason"]
                    )

            if not hmac.compare_digest(draft.get("confirmation_token") or "", confirmation_token):
                return ActionReceipt(
                    receipt_id=receipt_id,
                    action_type="email_send",
                    target=draft_id,
                    status="BLOCKED",
                    details={"error": "Invalid email confirmation token"},
                    reversible=False,
                    reversion_command=None,
                    timestamp=ts,
                    verification="TOKEN_MISMATCH"
                )

            # Check for live SMTP / Google Workspace credentials
            is_test_mode = os.environ.get("ORION_TEST_MODE") == "1"
            effective_mock = allow_sandbox_mock and is_test_mode

            smtp_host = os.environ.get("SMTP_HOST")
            smtp_user = os.environ.get("SMTP_USER")
            gmail_creds = os.environ.get("GMAIL_CREDENTIALS_JSON")

            if not (smtp_host and smtp_user) and not gmail_creds:
                if not effective_mock:
                    conn.execute("UPDATE email_drafts SET status = 'BLOCKED_UNCONFIGURED' WHERE id = ?", (draft_id,))
                    conn.commit()
                    return ActionReceipt(
                        receipt_id=receipt_id,
                        action_type="email_send",
                        target=draft["recipient"],
                        status="BLOCKED",
                        details={
                            "reason": "Email provider credentials missing (SMTP_HOST or GMAIL_CREDENTIALS_JSON).",
                            "draft_id": draft_id,
                            "setup_required": "Set SMTP_HOST, SMTP_USER, SMTP_PASS or GMAIL_CREDENTIALS_JSON in ~/.openjarvis/.env to enable live external dispatch."
                        },
                        reversible=False,
                        reversion_command=None,
                        timestamp=ts,
                        verification="BLOCKED_PROVIDER_UNCONFIGURED"
                    )
                else:
                    # Verified sandbox mode: mark SENT_SANDBOX in sandbox log (server test mode only)
                    conn.execute("UPDATE email_drafts SET status = 'SENT_SANDBOX', confirmation_token = NULL, sent_at = ? WHERE id = ?", (ts, draft_id))
                    conn.commit()
                    return ActionReceipt(
                        receipt_id=receipt_id,
                        action_type="email_send",
                        target=draft["recipient"],
                        status="SUCCESS",
                        details={"mode": "SANDBOX_MOCK", "recipient": draft["recipient"], "subject": draft["subject"]},
                        reversible=False,
                        reversion_command=None,
                        timestamp=ts,
                        verification="VERIFIED_SANDBOX_OUTBOX"
                    )

            # Live authenticated SMTP dispatch
            smtp_pass = os.environ.get("SMTP_PASS") or os.environ.get("SMTP_PASSWORD")
            smtp_port = int(os.environ.get("SMTP_PORT", "587"))
            message_id = f"<{secrets.token_hex(16)}@{smtp_host}>"

            try:
                import smtplib
                from email.mime.text import MIMEText
                msg = MIMEText(draft["body"])
                msg["Subject"] = draft["subject"]
                msg["From"] = smtp_user or "orion@local"
                msg["To"] = draft["recipient"]
                msg["Message-ID"] = message_id

                if smtp_port == 465:
                    server = smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=10)
                else:
                    server = smtplib.SMTP(smtp_host, smtp_port, timeout=10)
                    server.starttls()
                if smtp_pass:
                    server.login(smtp_user, smtp_pass)
                refused = server.send_message(msg)
                server.quit()

                if refused:
                    conn.execute("UPDATE email_drafts SET status = 'FAILED' WHERE id = ?", (draft_id,))
                    conn.commit()
                    return ActionReceipt(
                        receipt_id=receipt_id,
                        action_type="email_send",
                        target=draft["recipient"],
                        status="FAILED",
                        details={"error": "Recipients refused by SMTP relay", "refused": str(refused), "message_id": message_id},
                        reversible=False,
                        reversion_command=None,
                        timestamp=ts,
                        verification="SMTP_RECIPIENT_REFUSED"
                    )

                # P1 FIX (Issue #12): Provider acceptance is NOT verified delivery
                conn.execute("UPDATE email_drafts SET status = 'SUBMITTED_TO_SMTP', confirmation_token = NULL, message_id = ?, sent_at = ? WHERE id = ?", (message_id, ts, draft_id))
                conn.commit()
                return ActionReceipt(
                    receipt_id=receipt_id,
                    action_type="email_send",
                    target=draft["recipient"],
                    status="SUCCESS",
                    details={
                        "recipient": draft["recipient"],
                        "subject": draft["subject"],
                        "message_id": message_id,
                        "provider_status": "PROVIDER_ACCEPTED",
                        "delivery_note": "Submission accepted by SMTP relay. Recipient inbox delivery is governed by downstream MX routing."
                    },
                    reversible=False,
                    reversion_command=None,
                    timestamp=ts,
                    verification="PROVIDER_ACCEPTED"
                )
            except Exception as exc:
                conn.execute("UPDATE email_drafts SET status = 'FAILED' WHERE id = ?", (draft_id,))
                conn.commit()
                return ActionReceipt(
                    receipt_id=receipt_id,
                    action_type="email_send",
                    target=draft["recipient"],
                    status="FAILED",
                    details={"error": str(exc), "recipient": draft["recipient"], "message_id": message_id},
                    reversible=False,
                    reversion_command=None,
                    timestamp=ts,
                    verification="SMTP_DISPATCH_FAILED"
                )


# ----------------------------------------------------------------------
# 3. Telegram Adapter & Truthful Status
# ----------------------------------------------------------------------

class TelegramAdapter:
    """
    Telegram Notification Adapter.
    Reports BLOCKED (Requires Provider Setup) when TELEGRAM_BOT_TOKEN is missing.
    Supports labeled sandbox testing without simulating false live dispatches.
    """
    @classmethod
    def get_status(cls) -> Dict[str, Any]:
        token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
        if not token:
            return {
                "configured": False,
                "status": "BLOCKED",
                "reason": "TELEGRAM_BOT_TOKEN is not set in environment or ~/.openjarvis/.env",
                "setup_guide": "Create a bot with @BotFather, obtain bot token, and export TELEGRAM_BOT_TOKEN."
            }
        return {
            "configured": True,
            "status": "AVAILABLE",
            "bot_prefix": token[:8] + "...",
            "target_channel": os.environ.get("TELEGRAM_CHAT_ID", "configured")
        }

    @classmethod
    def send_notification(cls, message: str, chat_id: Optional[str] = None, allow_sandbox_mock: bool = False) -> ActionReceipt:
        receipt_id = generate_receipt_id("telegram_send")
        ts = datetime.now(timezone.utc).isoformat()
        status_info = cls.get_status()
        is_test_mode = os.environ.get("ORION_TEST_MODE") == "1"
        effective_mock = allow_sandbox_mock and is_test_mode

        if not status_info["configured"]:
            if not effective_mock:
                return ActionReceipt(
                    receipt_id=receipt_id,
                    action_type="telegram_send",
                    target=chat_id or "default_chat",
                    status="BLOCKED",
                    details=status_info,
                    reversible=False,
                    reversion_command=None,
                    timestamp=ts,
                    verification="BLOCKED_PROVIDER_SETUP_REQUIRED"
                )
            else:
                return ActionReceipt(
                    receipt_id=receipt_id,
                    action_type="telegram_send",
                    target=chat_id or "sandbox_chat",
                    status="SUCCESS",
                    details={"mode": "SANDBOX_MOCK", "message_length": len(message), "text": message[:100]},
                    reversible=False,
                    reversion_command=None,
                    timestamp=ts,
                    verification="VERIFIED_SANDBOX_TELEGRAM_LOG"
                )

        # Live dispatch with actual token
        token = os.environ.get("TELEGRAM_BOT_TOKEN")
        target_chat = chat_id or os.environ.get("TELEGRAM_CHAT_ID")
        if not target_chat:
            return ActionReceipt(
                receipt_id=receipt_id,
                action_type="telegram_send",
                target="unknown",
                status="FAILED",
                details={"error": "TELEGRAM_CHAT_ID is not configured."},
                reversible=False,
                reversion_command=None,
                timestamp=ts,
                verification="MISSING_CHAT_ID"
            )

        try:
            import httpx
            url = f"https://api.telegram.org/bot{token}/sendMessage"
            res = httpx.post(url, json={"chat_id": target_chat, "text": message}, timeout=10.0)
            if res.status_code == 200:
                return ActionReceipt(
                    receipt_id=receipt_id,
                    action_type="telegram_send",
                    target=str(target_chat),
                    status="SUCCESS",
                    details={"response": res.json()},
                    reversible=False,
                    reversion_command=None,
                    timestamp=ts,
                    verification="TELEGRAM_API_200"
                )
            else:
                return ActionReceipt(
                    receipt_id=receipt_id,
                    action_type="telegram_send",
                    target=str(target_chat),
                    status="FAILED",
                    details={"status_code": res.status_code, "body": res.text[:200]},
                    reversible=False,
                    reversion_command=None,
                    timestamp=ts,
                    verification="TELEGRAM_API_ERROR"
                )
        except Exception as e:
            return ActionReceipt(
                receipt_id=receipt_id,
                action_type="telegram_send",
                target=str(target_chat),
                status="FAILED",
                details={"exception": str(e)},
                reversible=False,
                reversion_command=None,
                timestamp=ts,
                verification="NETWORK_ERROR"
            )


# ----------------------------------------------------------------------
# 4. Calling Adapter: VoIP Architecture & Cellular Limitations
# ----------------------------------------------------------------------

"""
TECHNICAL INVESTIGATION: macOS Cellular & iPhone Continuity Call Controls
1. macOS & iPhone Continuity allows placing outbound calls via the `tel://<number>` URL scheme
   or via AppleScript scripting of FaceTime.app.
2. LIMITATION: Apple provides NO public API to intercept, stream, record, or inject synthesized audio
   into iPhone Cellular Continuity streams. macOS sandbox and TCC intentionally block background audio injection.
3. Therefore, automated AI-assisted voice calling CANNOT run over raw personal SIM/iPhone Continuity.
4. Genuine supported programmatic calling requires a compliant VoIP provider (e.g., Twilio Voice API, SIP trunking).
5. LEGAL & CONSENT COMPLIANCE:
   - Orion AI callers MUST transparently disclose: "This is Orion, an autonomous personal assistant calling on behalf of..."
   - If the recipient states "no", requests a human, or declines consent, Orion must immediately transition to REFUSED / TERMINATED.
   - Orion must never fabricate successful telephone calls or fake caller events.
"""

class CallState:
    QUEUED = "QUEUED"
    INITIATING = "INITIATING"
    RINGING = "RINGING"
    AI_DISCLOSURE = "AI_DISCLOSURE"
    IN_PROGRESS = "IN_PROGRESS"
    REFUSED = "REFUSED_BY_RECIPIENT"
    COMPLETED = "COMPLETED"
    BLOCKED = "BLOCKED_UNCONFIGURED"
    PROVIDER_ACCEPTED = "PROVIDER_ACCEPTED"


class CallingAdapter:
    """
    Compliant VoIP Calling Adapter with Transparent AI Identification & Consent Safety.
    Reports BLOCKED (Requires Provider Setup) when VoIP credentials are missing.
    Tracks provider submission and webhook lifecycle transitions truthfully.
    """
    _ACTIVE_CALLS: Dict[str, Dict[str, Any]] = {}

    AI_DISCLOSURE_TEMPLATE = (
        "Hello, this is Orion, an autonomous AI personal assistant calling on behalf of Sir Mikey. "
        "This call is conducted by an artificial intelligence system. "
        "Regarding: {purpose}. Would you like to proceed or would you prefer a human callback?"
    )

    @classmethod
    def get_provider_status(cls) -> Dict[str, Any]:
        account_sid = os.environ.get("TWILIO_ACCOUNT_SID", "").strip()
        auth_token = os.environ.get("TWILIO_AUTH_TOKEN", "").strip()
        caller_number = os.environ.get("TWILIO_CALLER_NUMBER", "").strip()

        if not (account_sid and auth_token and caller_number):
            return {
                "supported": True,
                "provider": "Twilio VoIP / SIP",
                "configured": False,
                "status": "BLOCKED",
                "reason": "Missing VoIP provider credentials (TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_CALLER_NUMBER).",
                "mac_continuity_note": "macOS iPhone Continuity does not permit programmatic audio injection or SIM interception.",
                "setup_instructions": (
                    "To enable live calling, configure the following in ~/.openjarvis/.env:\n"
                    "  TWILIO_ACCOUNT_SID=AC...\n"
                    "  TWILIO_AUTH_TOKEN=...\n"
                    "  TWILIO_CALLER_NUMBER=+1...\n"
                )
            }

        return {
            "supported": True,
            "provider": "Twilio VoIP",
            "configured": True,
            "status": "AVAILABLE",
            "caller_number": caller_number,
            "account_sid_masked": account_sid[:6] + "..."
        }

    @classmethod
    def initiate_call(
        cls,
        target_number: str,
        purpose: str,
        recipient_response: Optional[str] = None,
        allow_sandbox_mock: bool = False,
        operator_approval_token: Optional[Any] = None
    ) -> Dict[str, Any]:
        """
        Initiates call state machine.
        If live credentials are missing and not in test sandbox mode, returns truthful BLOCKED.
        In live mode, requires a scoped operator authority token, validates destination format,
        escapes TwiML, and performs genuine Twilio API dispatch yielding provider Call SID.
        """
        is_test_mode = os.environ.get("ORION_TEST_MODE") == "1"
        effective_mock = allow_sandbox_mock and is_test_mode

        status_info = cls.get_provider_status()
        call_id = f"call_{secrets.token_hex(4)}"
        disclosure = cls.AI_DISCLOSURE_TEMPLATE.format(purpose=purpose)

        # 1. Destination phone number validation
        clean_num = re.sub(r"[\s\-\(\)]", "", target_number)
        if not re.match(r"^\+?[1-9]\d{6,14}$", clean_num):
            return {
                "call_id": call_id,
                "target_number": target_number,
                "purpose": purpose,
                "status": "BLOCKED",
                "error": f"Invalid destination phone number format: '{target_number}'. Must be E.164 compliant (e.g. +15550100).",
                "verification": "INVALID_DESTINATION_FORMAT",
                "disclosure_text": disclosure
            }

        if not status_info["configured"]:
            if not effective_mock:
                return {
                    "call_id": call_id,
                    "target_number": target_number,
                    "purpose": purpose,
                    "status": CallState.BLOCKED,
                    "error": status_info["reason"],
                    "disclosure_text": disclosure,
                    "setup_instructions": status_info["setup_instructions"],
                    "verification": "BLOCKED_PROVIDER_SETUP_REQUIRED"
                }
            else:
                # [SANDBOX_SIMULATOR] clearly labeled mock verification (server-side test mode only)
                history = [
                    {"state": CallState.QUEUED, "time": datetime.now(timezone.utc).isoformat()},
                    {"state": CallState.INITIATING, "time": datetime.now(timezone.utc).isoformat()},
                    {"state": CallState.RINGING, "time": datetime.now(timezone.utc).isoformat()},
                    {"state": CallState.AI_DISCLOSURE, "disclosure": disclosure, "time": datetime.now(timezone.utc).isoformat()},
                ]

                # Check recipient consent response in sandbox
                resp_clean = (recipient_response or "").lower()
                if any(w in resp_clean for w in ["no", "stop", "human", "refuse", "do not call", "hang up"]):
                    final_state = CallState.REFUSED
                    history.append({
                        "state": CallState.REFUSED,
                        "reason": f"Recipient refused AI consent: '{recipient_response}'",
                        "time": datetime.now(timezone.utc).isoformat()
                    })
                else:
                    final_state = CallState.COMPLETED
                    history.append({
                        "state": CallState.IN_PROGRESS,
                        "time": datetime.now(timezone.utc).isoformat()
                    })
                    history.append({
                        "state": CallState.COMPLETED,
                        "outcome": "Simulated call completed with consent granted",
                        "time": datetime.now(timezone.utc).isoformat()
                    })

                return {
                    "call_id": call_id,
                    "target_number": target_number,
                    "purpose": purpose,
                    "mode": "SANDBOX_SIMULATOR",
                    "status": final_state,
                    "disclosure_statement": disclosure,
                    "state_history": history,
                    "verified": True
                }

        # 2. Live Twilio provider dispatch requires action- and target-scoped operator authority token
        from filesystem_policy import verify_scoped_authority_token
        if not operator_approval_token:
            return {
                "call_id": call_id,
                "target_number": target_number,
                "purpose": purpose,
                "status": "APPROVAL_REQUIRED",
                "error": "Live telephony dispatch requires an authentic operator authority token. Token missing.",
                "verification": "OPERATOR_APPROVAL_TOKEN_REQUIRED",
                "disclosure_text": disclosure
            }

        token_check = verify_scoped_authority_token(
            operator_approval_token,
            required_action="TELEPHONY_CALL",
            required_target=target_number,
            consume=True
        )
        if not token_check["valid"]:
            return {
                "call_id": call_id,
                "target_number": target_number,
                "purpose": purpose,
                "status": "APPROVAL_REQUIRED",
                "error": f"Operator authority token rejected: {token_check['reason']}",
                "verification": token_check["reason"],
                "disclosure_text": disclosure
            }

        # 3. TwiML XML Escaping & Actual Twilio API call
        try:
            import httpx
            import xml.sax.saxutils
            account_sid = os.environ.get("TWILIO_ACCOUNT_SID")
            auth_token = os.environ.get("TWILIO_AUTH_TOKEN")
            caller_number = os.environ.get("TWILIO_CALLER_NUMBER")
            url = f"https://api.twilio.com/2010-04-01/Accounts/{account_sid}/Calls.json"
            
            # P1 FIX (Issue #12): Strict XML entity escaping for TwiML
            escaped_disclosure = xml.sax.saxutils.escape(disclosure, entities={'"': "&quot;", "'": "&apos;"})
            twiml = f"<Response><Say voice='Polly.Matthew'>{escaped_disclosure}</Say></Response>"
            
            resp = httpx.post(
                url,
                data={"To": target_number, "From": caller_number, "Twiml": twiml},
                auth=(account_sid, auth_token),
                timeout=10.0
            )
            if resp.status_code in (200, 201):
                call_data = resp.json()
                call_sid = call_data.get("sid", f"CA_{secrets.token_hex(16)}")
                provider_state = call_data.get("status", "queued")
                
                cls._ACTIVE_CALLS[call_sid] = {
                    "call_id": call_id,
                    "call_sid": call_sid,
                    "target_number": target_number,
                    "status": "PROVIDER_ACCEPTED",
                    "provider_state": provider_state,
                    "created_at": datetime.now(timezone.utc).isoformat()
                }

                # P1 FIX (Issue #12): Differentiate provider acceptance from ringing/completion
                return {
                    "call_id": call_id,
                    "call_sid": call_sid,
                    "target_number": target_number,
                    "status": "PROVIDER_ACCEPTED",
                    "provider_state": provider_state,
                    "queued_live": True,  # backward compatibility alias
                    "provider": "Twilio",
                    "disclosure": disclosure,
                    "verification": "TWILIO_CALL_SID_VERIFIED",
                    "receipt": call_sid,
                    "delivery_note": "Call submission accepted by Twilio VoIP relay. In-flight ringing/completion tracked via provider webhooks."
                }
            else:
                return {
                    "call_id": call_id,
                    "target_number": target_number,
                    "status": "FAILED",
                    "error": f"Twilio API rejected call request: HTTP {resp.status_code} - {resp.text[:200]}",
                    "verification": "TWILIO_API_ERROR"
                }
        except Exception as exc:
            return {
                "call_id": call_id,
                "target_number": target_number,
                "status": "FAILED",
                "error": f"Network error during Twilio dispatch: {str(exc)}",
                "verification": "NETWORK_ERROR"
            }

    @classmethod
    def record_provider_lifecycle_event(cls, call_sid: str, twilio_status: str, duration: int = 0) -> Dict[str, Any]:
        """P1 FIX (Issue #12): Updates call lifecycle state from real Twilio webhook callbacks."""
        call_info = cls._ACTIVE_CALLS.get(call_sid, {"call_sid": call_sid})
        call_info["provider_state"] = twilio_status
        call_info["updated_at"] = datetime.now(timezone.utc).isoformat()
        if duration:
            call_info["duration"] = duration
        cls._ACTIVE_CALLS[call_sid] = call_info
        return {
            "call_sid": call_sid,
            "provider_state": twilio_status,
            "status": "COMPLETED" if twilio_status == "completed" else "IN_PROGRESS",
            "verification": "TWILIO_WEBHOOK_LIFECYCLE_VERIFIED"
        }


# ----------------------------------------------------------------------
# 5. Durable Reminders & Scheduled Follow-ups
# ----------------------------------------------------------------------

"""
SLEEP & POWER CAVEAT DOCUMENTATION:
macOS power management halts user-space execution when the Mac transitions into full system sleep
(e.g., clamshell closed without external display, idle sleep).
Orion schedules tasks transactionally in SQLite with absolute timestamps (`scheduled_epoch`).
Upon process restart or system wake, `reconcile_and_recover()` immediately recovers due reminders
and fires them idempotently, ensuring no missed or duplicate follow-up side effects.
"""

class ReminderStatus:
    SCHEDULED = "SCHEDULED"
    DUE = "DUE"
    DISPATCHING = "DISPATCHING"
    QUEUED_FOR_UI = "QUEUED_FOR_UI"
    DELIVERED = "DELIVERED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    FIRED = "DUE"  # backward compatibility alias


class DurableReminderEngine:
    """
    Durable SQLite Reminder and Follow-Up Engine.
    Guarantees idempotency via unique idempotency keys, avoiding duplicate side effects across restarts.
    Implements durable outbox state machine: SCHEDULED -> DUE -> QUEUED_FOR_UI -> DELIVERED (or FAILED).
    P1 FIX (Issue #12): Client acknowledgment lifecycle for UI/Console reminders, durable outbox table,
    rejection of unknown channels, duplicate dispatch prevention, and recovery of unacknowledged queued reminders.
    """
    ALLOWED_CHANNELS = {"ui", "m4_ui", "console", "macos_notification", "telegram"}

    def __init__(self, db_path: Optional[Path] = None):
        self.db_path = db_path or (get_state_dir() / "reminders.db")
        self._init_db()

    def _init_db(self):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS durable_reminders (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    notes TEXT,
                    scheduled_epoch REAL NOT NULL,
                    scheduled_iso TEXT NOT NULL,
                    idempotency_key TEXT UNIQUE,
                    payload_json TEXT DEFAULT '{}',
                    status TEXT NOT NULL, -- SCHEDULED, DUE, DISPATCHING, QUEUED_FOR_UI, DELIVERED, FAILED, CANCELLED
                    channel TEXT DEFAULT 'console',
                    delivery_receipt TEXT,
                    dispatched_at TEXT,
                    delivered_at TEXT,
                    ack_token TEXT,
                    client_id TEXT,
                    created_at TEXT NOT NULL,
                    fired_at TEXT
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_rem_status ON durable_reminders (status)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_rem_epoch ON durable_reminders (scheduled_epoch)")

            # Durable notification outbox for observable dispatch & consumer acknowledgments
            conn.execute("""
                CREATE TABLE IF NOT EXISTS notification_outbox (
                    id TEXT PRIMARY KEY,
                    reminder_id TEXT NOT NULL,
                    channel TEXT NOT NULL,
                    status TEXT NOT NULL, -- QUEUED_FOR_UI, DELIVERED, FAILED, RECOVERED
                    ack_token TEXT,
                    client_id TEXT,
                    created_at TEXT NOT NULL,
                    acknowledged_at TEXT,
                    receipt_id TEXT,
                    FOREIGN KEY(reminder_id) REFERENCES durable_reminders(id)
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_outbox_status ON notification_outbox (status)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_outbox_rem_id ON notification_outbox (reminder_id)")

            # Pragma check for existing databases
            cursor = conn.cursor()
            cursor.execute("PRAGMA table_info(durable_reminders)")
            cols = {row[1] for row in cursor.fetchall()}
            for col, col_def in [
                ("channel", "TEXT DEFAULT 'console'"),
                ("delivery_receipt", "TEXT"),
                ("dispatched_at", "TEXT"),
                ("delivered_at", "TEXT"),
                ("ack_token", "TEXT"),
                ("client_id", "TEXT")
            ]:
                if col not in cols:
                    try:
                        conn.execute(f"ALTER TABLE durable_reminders ADD COLUMN {col} {col_def}")
                    except Exception:
                        pass
            conn.commit()

    def schedule_reminder(
        self,
        title: str,
        scheduled_epoch: float,
        notes: str = "",
        idempotency_key: Optional[str] = None,
        payload: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Schedules a reminder idempotently.
        If idempotency_key is provided and already exists, returns existing reminder without duplicating.
        """
        key = idempotency_key or f"rem_key_{secrets.token_hex(8)}"
        now = datetime.now(timezone.utc).isoformat()
        sched_iso = datetime.fromtimestamp(scheduled_epoch, tz=timezone.utc).isoformat()

        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM durable_reminders WHERE idempotency_key = ?", (key,))
            existing = cursor.fetchone()
            if existing:
                return {
                    "reminder": dict(existing),
                    "created": False,
                    "message": "Reminder already exists for idempotency key."
                }

            rid = f"rem_{secrets.token_hex(4)}"
            payload_str = json.dumps(payload or {})
            conn.execute("""
                INSERT INTO durable_reminders (id, title, notes, scheduled_epoch, scheduled_iso, idempotency_key, payload_json, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'SCHEDULED', ?)
            """, (rid, title.strip(), notes.strip(), scheduled_epoch, sched_iso, key, payload_str, now))
            conn.commit()

            cursor.execute("SELECT * FROM durable_reminders WHERE id = ?", (rid,))
            created_row = dict(cursor.fetchone())

        return {
            "reminder": created_row,
            "created": True,
            "message": "Durable reminder successfully scheduled."
        }

    def list_reminders(self, include_fired: bool = False) -> List[Dict[str, Any]]:
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            if include_fired:
                cursor.execute("SELECT * FROM durable_reminders ORDER BY scheduled_epoch ASC")
            else:
                cursor.execute("SELECT * FROM durable_reminders WHERE status IN ('SCHEDULED', 'DUE', 'QUEUED_FOR_UI') ORDER BY scheduled_epoch ASC")
            return [dict(r) for r in cursor.fetchall()]

    def cancel_reminder(self, reminder_id: str) -> bool:
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("UPDATE durable_reminders SET status = 'CANCELLED' WHERE id = ? AND status IN ('SCHEDULED', 'DUE', 'QUEUED_FOR_UI')", (reminder_id,))
            conn.commit()
            return cursor.rowcount > 0

    def get_outbox_items(self, status: Optional[str] = None) -> List[Dict[str, Any]]:
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            if status:
                cursor.execute("SELECT * FROM notification_outbox WHERE status = ? ORDER BY created_at ASC", (status,))
            else:
                cursor.execute("SELECT * FROM notification_outbox ORDER BY created_at ASC")
            return [dict(r) for r in cursor.fetchall()]

    def reconcile_and_recover(self, current_time: Optional[float] = None) -> List[Dict[str, Any]]:
        """
        P1 FIX (Issue #12): Reconciles pending reminders against current time.
        Any overdue reminders in SCHEDULED, interrupted DISPATCHING, or unacknowledged QUEUED_FOR_UI
        state transition back to DUE so they can be redispatched.
        Does NOT falsely mark as DELIVERED without channel dispatch receipt or client ack.
        """
        now_ts = current_time if current_time is not None else time.time()
        due_items = []

        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM durable_reminders 
                WHERE (status IN ('SCHEDULED', 'DISPATCHING', 'QUEUED_FOR_UI')) AND scheduled_epoch <= ?
                ORDER BY scheduled_epoch ASC
            """, (now_ts,))
            due_rows = cursor.fetchall()

            for row in due_rows:
                r_dict = dict(row)
                conn.execute("UPDATE durable_reminders SET status = 'DUE', ack_token = NULL WHERE id = ?", (r_dict["id"],))
                conn.execute("UPDATE notification_outbox SET status = 'RECOVERED' WHERE reminder_id = ? AND status = 'QUEUED_FOR_UI'", (r_dict["id"],))
                r_dict["status"] = "DUE"
                due_items.append(r_dict)
            conn.commit()

        return due_items

    def dispatch_due_reminder(self, reminder_id: str, channel: str = "console") -> Dict[str, Any]:
        """
        Durable outbox dispatcher: transitions DUE -> DISPATCHING -> QUEUED_FOR_UI (for UI) or DELIVERED (for direct channels).
        P1 FIX (Issue #12):
        1. Rejects unknown channels with UNKNOWN_CHANNEL_REJECTED.
        2. Rejects duplicate dispatch if already DELIVERED (DUPLICATE_DISPATCH_PREVENTED).
        3. UI/Console reminders require observable consumer acknowledgment via ack_token (QUEUED_FOR_UI).
        4. Direct channels (macOS notification, Telegram) verify real OS or network handoff before DELIVERED.
        """
        now_iso = datetime.now(timezone.utc).isoformat()

        # Step 0: Channel validation
        if channel not in self.ALLOWED_CHANNELS:
            return {
                "success": False,
                "status": "FAILED",
                "error": f"Unknown channel '{channel}' rejected. Allowed channels: {sorted(list(self.ALLOWED_CHANNELS))}",
                "verification": "UNKNOWN_CHANNEL_REJECTED",
                "reminder_id": reminder_id
            }

        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM durable_reminders WHERE id = ?", (reminder_id,))
            row = cursor.fetchone()
            if not row:
                return {"success": False, "error": f"Reminder {reminder_id} not found", "status": "NOT_FOUND", "verification": "REMINDER_NOT_FOUND"}
            
            rem = dict(row)

            # Prevent duplicate dispatch if already delivered
            if rem["status"] == ReminderStatus.DELIVERED:
                return {
                    "success": False,
                    "status": ReminderStatus.DELIVERED,
                    "error": f"Reminder '{reminder_id}' has already been delivered. Duplicate dispatch prevented.",
                    "verification": "DUPLICATE_DISPATCH_PREVENTED",
                    "reminder_id": reminder_id,
                    "delivery_receipt": rem.get("delivery_receipt")
                }

            if rem["status"] not in ("DUE", "SCHEDULED", "QUEUED_FOR_UI"):
                return {
                    "success": False,
                    "error": f"Reminder is in status '{rem['status']}', expected DUE or SCHEDULED",
                    "status": rem["status"],
                    "verification": "INVALID_STATUS"
                }

            # Step 1: UI / Console dispatch (Queued in durable outbox awaiting consumer ACK)
            if channel in ("ui", "m4_ui", "console"):
                ack_token = f"ack_{secrets.token_hex(16)}"
                outbox_id = f"out_{secrets.token_hex(8)}"
                conn.execute("""
                    INSERT INTO notification_outbox (id, reminder_id, channel, status, ack_token, created_at)
                    VALUES (?, ?, ?, 'QUEUED_FOR_UI', ?, ?)
                """, (outbox_id, reminder_id, channel, ack_token, now_iso))
                conn.execute("""
                    UPDATE durable_reminders 
                    SET status = 'QUEUED_FOR_UI', channel = ?, dispatched_at = ?, ack_token = ? 
                    WHERE id = ?
                """, (channel, now_iso, ack_token, reminder_id))
                conn.commit()

                return {
                    "success": True,
                    "reminder_id": reminder_id,
                    "status": ReminderStatus.QUEUED_FOR_UI,
                    "channel": channel,
                    "ack_token": ack_token,
                    "outbox_id": outbox_id,
                    "dispatched_at": now_iso,
                    "title": rem["title"],
                    "verification": "AWAITING_CLIENT_ACK",
                    "delivery_note": "Reminder queued in durable notification outbox awaiting UI consumer acknowledgment."
                }

            # Step 2: macOS System Notification dispatch
            if channel == "macos_notification":
                conn.execute("UPDATE durable_reminders SET status = 'DISPATCHING', channel = ?, dispatched_at = ? WHERE id = ?", (channel, now_iso, reminder_id))
                conn.commit()

                title_safe = rem["title"].replace('"', '\\"')
                notes_safe = (rem.get("notes") or "").replace('"', '\\"')
                script_code = f'display notification "{notes_safe}" with title "Orion Reminder" subtitle "{title_safe}"'
                try:
                    res = subprocess.run(["osascript", "-e", script_code], capture_output=True, text=True, timeout=5)
                    if res.returncode == 0:
                        receipt_id = f"rcpt_rem_{secrets.token_hex(8)}"
                        delivered_ts = datetime.now(timezone.utc).isoformat()
                        outbox_id = f"out_{secrets.token_hex(8)}"
                        conn.execute("""
                            INSERT INTO notification_outbox (id, reminder_id, channel, status, receipt_id, created_at, acknowledged_at)
                            VALUES (?, ?, ?, 'DELIVERED', ?, ?, ?)
                        """, (outbox_id, reminder_id, channel, receipt_id, now_iso, delivered_ts))
                        conn.execute("""
                            UPDATE durable_reminders 
                            SET status = 'DELIVERED', delivery_receipt = ?, delivered_at = ?, fired_at = ? 
                            WHERE id = ?
                        """, (receipt_id, delivered_ts, delivered_ts, reminder_id))
                        conn.commit()

                        return {
                            "success": True,
                            "reminder_id": reminder_id,
                            "status": ReminderStatus.DELIVERED,
                            "channel": channel,
                            "delivery_receipt": receipt_id,
                            "delivered_at": delivered_ts,
                            "title": rem["title"],
                            "verification": "MACOS_NOTIFICATION_DISPLAYED"
                        }
                    else:
                        conn.execute("UPDATE durable_reminders SET status = 'FAILED' WHERE id = ?", (reminder_id,))
                        conn.commit()
                        return {
                            "success": False,
                            "status": "FAILED",
                            "error": f"macOS notification failed: {res.stderr.strip()}",
                            "reminder_id": reminder_id,
                            "verification": "MACOS_NOTIFICATION_ERROR"
                        }
                except Exception as exc:
                    conn.execute("UPDATE durable_reminders SET status = 'FAILED' WHERE id = ?", (reminder_id,))
                    conn.commit()
                    return {"success": False, "status": "FAILED", "error": str(exc), "reminder_id": reminder_id, "verification": "SUBPROCESS_ERROR"}

            # Step 3: Telegram notification dispatch
            if channel == "telegram":
                conn.execute("UPDATE durable_reminders SET status = 'DISPATCHING', channel = ?, dispatched_at = ? WHERE id = ?", (channel, now_iso, reminder_id))
                conn.commit()

                try:
                    t_rcpt = TelegramAdapter.send_notification(
                        message=f"⏰ Reminder: {rem['title']}\nNotes: {rem.get('notes', '')}",
                        allow_sandbox_mock=False
                    )
                    if t_rcpt.status != "SUCCESS":
                        conn.execute("UPDATE durable_reminders SET status = 'FAILED' WHERE id = ?", (reminder_id,))
                        conn.commit()
                        return {
                            "success": False,
                            "status": "FAILED",
                            "error": f"Telegram delivery blocked/failed: {t_rcpt.details}",
                            "reminder_id": reminder_id,
                            "verification": t_rcpt.verification
                        }

                    receipt_id = t_rcpt.receipt_id
                    delivered_ts = datetime.now(timezone.utc).isoformat()
                    outbox_id = f"out_{secrets.token_hex(8)}"
                    conn.execute("""
                        INSERT INTO notification_outbox (id, reminder_id, channel, status, receipt_id, created_at, acknowledged_at)
                        VALUES (?, ?, ?, 'DELIVERED', ?, ?, ?)
                    """, (outbox_id, reminder_id, channel, receipt_id, now_iso, delivered_ts))
                    conn.execute("""
                        UPDATE durable_reminders 
                        SET status = 'DELIVERED', delivery_receipt = ?, delivered_at = ?, fired_at = ? 
                        WHERE id = ?
                    """, (receipt_id, delivered_ts, delivered_ts, reminder_id))
                    conn.commit()

                    return {
                        "success": True,
                        "reminder_id": reminder_id,
                        "status": ReminderStatus.DELIVERED,
                        "channel": channel,
                        "delivery_receipt": receipt_id,
                        "delivered_at": delivered_ts,
                        "title": rem["title"],
                        "verification": "TELEGRAM_DELIVERY_CONFIRMED"
                    }
                except Exception as exc:
                    conn.execute("UPDATE durable_reminders SET status = 'FAILED' WHERE id = ?", (reminder_id,))
                    conn.commit()
                    return {"success": False, "status": "FAILED", "error": str(exc), "reminder_id": reminder_id, "verification": "TELEGRAM_DISPATCH_EXCEPTION"}

    def acknowledge_reminder_delivery(self, reminder_id: str, ack_token: str, client_id: str = "console") -> Dict[str, Any]:
        """
        P1 FIX (Issue #12): Client acknowledgment transition for UI/Console reminders.
        Reminders transition from QUEUED_FOR_UI to DELIVERED only upon authentic ack_token verification.
        Handles duplicate ack retries idempotently and rejects forged or unknown tokens.
        """
        now_iso = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM durable_reminders WHERE id = ?", (reminder_id,))
            rem_row = cursor.fetchone()
            if not rem_row:
                return {
                    "success": False,
                    "status": "NOT_FOUND",
                    "error": f"Reminder '{reminder_id}' not found",
                    "verification": "REMINDER_NOT_FOUND"
                }
            rem = dict(rem_row)

            # Check if already DELIVERED (idempotent duplicate acknowledgment handling)
            if rem["status"] == ReminderStatus.DELIVERED:
                return {
                    "success": True,
                    "status": ReminderStatus.DELIVERED,
                    "reminder_id": reminder_id,
                    "delivery_receipt": rem.get("delivery_receipt"),
                    "delivered_at": rem.get("delivered_at"),
                    "verification": "DUPLICATE_ACK_IGNORED",
                    "message": f"Reminder '{reminder_id}' was already acknowledged and marked DELIVERED."
                }

            # Retrieve active outbox entry for this reminder
            cursor.execute("SELECT * FROM notification_outbox WHERE reminder_id = ? ORDER BY created_at DESC LIMIT 1", (reminder_id,))
            outbox_row = cursor.fetchone()

            # Check ack_token against outbox row or reminder row
            expected_token = (outbox_row["ack_token"] if outbox_row else None) or rem.get("ack_token")
            if not expected_token or not hmac.compare_digest(str(expected_token), str(ack_token)):
                return {
                    "success": False,
                    "status": "REJECTED",
                    "error": f"Invalid or expired acknowledgment token for reminder '{reminder_id}'",
                    "verification": "INVALID_ACK_TOKEN"
                }

            receipt_id = f"rcpt_rem_{secrets.token_hex(8)}"
            if outbox_row:
                conn.execute("""
                    UPDATE notification_outbox 
                    SET status = 'DELIVERED', client_id = ?, acknowledged_at = ?, receipt_id = ? 
                    WHERE id = ?
                """, (client_id, now_iso, receipt_id, outbox_row["id"]))

            conn.execute("""
                UPDATE durable_reminders 
                SET status = 'DELIVERED', delivery_receipt = ?, delivered_at = ?, fired_at = ?, client_id = ? 
                WHERE id = ?
            """, (receipt_id, now_iso, now_iso, client_id, reminder_id))
            conn.commit()

            return {
                "success": True,
                "reminder_id": reminder_id,
                "status": ReminderStatus.DELIVERED,
                "delivery_receipt": receipt_id,
                "delivered_at": now_iso,
                "client_id": client_id,
                "verification": "CLIENT_ACK_VERIFIED",
                "title": rem["title"]
            }


# ----------------------------------------------------------------------
# Singleton Accessors
# ----------------------------------------------------------------------

contacts_store = ContactsStore()
calendar_store = CalendarStore()
email_draft_store = EmailDraftStore()
durable_reminder_engine = DurableReminderEngine()
