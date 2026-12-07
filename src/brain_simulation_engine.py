#!/usr/bin/env python3
"""
ORION Milestone M9-Q: WorldQuant BRAIN Authorised Alpha Simulation Engine
Provides:
1. Secure credential retrieval via macOS Keychain, environment, or ~/.openjarvis/.state/brain_credentials.json (0600).
2. FastExpr expression validation & canonical SHA-256 deduplication.
3. Durable transactional SQLite simulation queue with crash recovery and concurrency pacing.
4. Real WorldQuant BRAIN API client (https://api.worldquantbrain.com) with fail-closed BLOCKED_ACCESS reporting.
5. Exact performance metrics ingestion (Sharpe, Fitness, Turnover, Drawdown, Margin, Returns).
6. Candidate evaluation and shortlisted alpha selection (Sharpe >= 1.25, Fitness >= 1.0, 1% <= Turnover <= 70%).
7. Scoped AuthorityToken submission gate with single-use replay protection and agent self-authorization denial.
8. Measured empirical throughput benchmarking against the 1,500 completed simulations / week target.
"""
import os
import sys
import re
import time
import json
import socket
import sqlite3
import hashlib
import http.cookiejar
import math
import secrets
import threading
import urllib.request
import urllib.error
import urllib.parse
from pathlib import Path
from enum import Enum
from typing import Dict, Any, List, Optional, Tuple, Callable
from dataclasses import dataclass, asdict, field
from datetime import datetime, timedelta, timezone
from contextlib import contextmanager

# Add src to sys.path
SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

try:
    import filesystem_policy
    from filesystem_policy import AuthorityToken, verify_scoped_authority_token
except ImportError:
    AuthorityToken = None
    verify_scoped_authority_token = None

DEFAULT_QUEUE_DB_PATH = Path.home() / ".openjarvis/.state/brain_simulation_queue.db"
BRAIN_BASE_URL = "https://api.worldquantbrain.com"


class BrainSecurityError(PermissionError):
    """Raised on unauthorized, forged, insecure, or policy-violating BRAIN operations."""
    pass


class BrainPersonaChallengeRequired(BrainSecurityError):
    """An official BRAIN Persona challenge requires operator verification."""

    def __init__(self, browser_url: str, metadata: str):
        self.browser_url = browser_url
        super().__init__(f"PERSONA_VERIFICATION_REQUIRED (HTTP 401; {metadata}).")


class BrainValidationError(ValueError):
    """Raised when an alpha expression or settings payload fails schema validation."""
    pass


class BrainProviderUnavailableError(RuntimeError):
    """Raised when the official WorldQuant BRAIN platform is offline, unreachable, or rate limited."""
    pass


class BrainCredentialsMissingError(PermissionError):
    """Raised when required BRAIN account credentials are not configured."""
    pass


class BrainPlatformError(RuntimeError):
    """Raised when the BRAIN platform returns malformed, unexpected, or unknown receipts."""
    pass


class BrainAmbiguousSubmissionError(BrainPlatformError):
    """Raised when simulation submission encounters ambiguous network timeout requiring reconciliation."""
    pass


class SimulationStatus(Enum):
    QUEUED = "QUEUED"
    SUBMITTED = "SUBMITTED"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    RATE_LIMITED = "RATE_LIMITED"
    CANCELLED = "CANCELLED"
    AMBIGUOUS_RECONCILIATION_REQUIRED = "AMBIGUOUS_RECONCILIATION_REQUIRED"
    APPROVED_PENDING_PLATFORM_SUBMISSION = "APPROVED_PENDING_PLATFORM_SUBMISSION"
    PLATFORM_ACCEPTED = "PLATFORM_ACCEPTED"


class SimulationProvenance(Enum):
    LIVE_PLATFORM_VERIFIED = "LIVE_PLATFORM_VERIFIED"
    AUTHENTICATED_TERMINAL = "AUTHENTICATED_TERMINAL"
    UNVERIFIED = "UNVERIFIED"
    SYNTHETIC_TEST_FIXTURE = "SYNTHETIC_TEST_FIXTURE"


# -----------------------------------------------------------------------------
# 1. Secure Credential Provider
# -----------------------------------------------------------------------------
class BrainCredentialsProvider:
    """
    Retrieves WorldQuant BRAIN credentials safely without logging or embedding secrets.
    Lookup order:
    1. In-memory cached credentials from prior authorized retrieval in current process.
    2. Environment variables (if explicitly set): WORLDQUANT_BRAIN_EMAIL and WORLDQUANT_BRAIN_PASSWORD
    3. Ephemeral credential file: ~/.openjarvis/.state/brain_credentials.json (strict mode 0600 or 0400)
    4. macOS Keychain: `security find-generic-password -s worldquant_brain` or `orion_worldquant_brain`

    Safety Guarantees:
    - Metadata-only existence checks (zero password prompts for is_configured()).
    - Process-level mutex to avoid concurrent credential reads.
    - Controlled single query per authentication attempt with backoff cooldown on timeout/denial.
    - In-memory credential caching: reads Keychain at most ONCE per process life cycle.
    - Zero retry storms, zero prompt loops, and zero credential leaks in logs.
    """
    DEFAULT_CRED_FILE = Path.home() / ".openjarvis/.state/brain_credentials.json"
    _lock = threading.Lock()
    _keychain_cooldown_until: float = 0.0
    _last_keychain_status: Optional[str] = None
    _cached_creds: Optional[Dict[str, str]] = None

    @classmethod
    def get_cooldown_remaining(cls) -> float:
        """Returns the remaining cooldown time in seconds before another Keychain prompt can be attempted."""
        with cls._lock:
            return max(0.0, cls._keychain_cooldown_until - time.time())

    @classmethod
    def reset_keychain_cooldown(cls):
        """Manually resets the Keychain cooldown timer."""
        with cls._lock:
            cls._keychain_cooldown_until = 0.0
            cls._last_keychain_status = None

    @classmethod
    def clear_credential_cache(cls):
        """Clears in-memory cached credentials."""
        with cls._lock:
            cls._cached_creds = None

    @classmethod
    def get_last_keychain_status(cls) -> Optional[str]:
        with cls._lock:
            return cls._last_keychain_status

    @classmethod
    def get_credentials(
        cls,
        cred_file_override: Optional[Path] = None,
        interactive: bool = False,
        timeout: Optional[float] = None
    ) -> Optional[Dict[str, str]]:
        # Fast path: in-memory cached credentials (single read per process)
        with cls._lock:
            if cls._cached_creds:
                return dict(cls._cached_creds)

        # 1. Environment variables (immediate, zero prompt risk)
        email = os.environ.get("WORLDQUANT_BRAIN_EMAIL")
        password = os.environ.get("WORLDQUANT_BRAIN_PASSWORD")
        if email and password:
            return {"email": email.strip(), "password": password.strip(), "source": "ENVIRONMENT"}

        # 2. Local credential file with strict owner and mode validation (P0.2)
        cred_file = cred_file_override or cls.DEFAULT_CRED_FILE
        if cred_file.exists():
            # Must strictly reject symbolic links
            if cred_file.is_symlink():
                raise BrainSecurityError(f"INSECURE_CREDENTIAL_FILE: {cred_file} is a symbolic link. Symlinks are strictly prohibited.")

            # Must be a regular file
            if not cred_file.is_file():
                raise BrainSecurityError(f"INSECURE_CREDENTIAL_FILE: {cred_file} is not a regular file.")

            st = cred_file.stat()
            # Verify file ownership (current user UID only)
            if hasattr(os, "getuid") and st.st_uid != os.getuid():
                raise BrainSecurityError(f"INSECURE_CREDENTIAL_FILE: {cred_file} is owned by UID {st.st_uid}, expected current UID {os.getuid()}.")

            # Verify permissions: group and world must have NO permissions (0600 or 0400 only)
            if (st.st_mode & 0o077) != 0:
                oct_mode = oct(st.st_mode & 0o777)
                raise BrainSecurityError(
                    f"INSECURE_CREDENTIAL_FILE: {cred_file} has unsafe permissions ({oct_mode}). "
                    "Mode must be strictly 0600 (read/write owner only) or 0400 (read owner only)."
                )

            try:
                data = json.loads(cred_file.read_text(encoding="utf-8"))
                if not isinstance(data, dict):
                    raise BrainSecurityError(f"INSECURE_CREDENTIAL_FILE: {cred_file} content must be a JSON dictionary.")
                f_email = data.get("email")
                f_pass = data.get("password")
                if f_email and f_pass:
                    return {"email": str(f_email).strip(), "password": str(f_pass).strip(), "source": "LOCAL_FILE"}
            except json.JSONDecodeError as e:
                raise BrainSecurityError(f"INSECURE_CREDENTIAL_FILE: {cred_file} contains malformed JSON: {e}")

        # 3. macOS Keychain (controlled, serialized single lookup with cooldown & in-memory caching)
        if cred_file_override is None:
            keychain_creds = cls._get_from_keychain(interactive=interactive, timeout=timeout)
            if keychain_creds:
                return keychain_creds

        return None

    @classmethod
    def _keychain_service_account(cls, service_name: str) -> Optional[str]:
        """
        Metadata-only query: returns account identifier if service exists.
        NEVER requests password blob (-w), so it NEVER triggers an authorization prompt.
        """
        try:
            import shutil
            import subprocess
            security_bin = shutil.which("security") or "/usr/bin/security"
            cmd = [security_bin, "find-generic-password", "-s", service_name]
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=5.0, close_fds=True)
            if res.returncode == 0:
                acct_match = re.search(r'"acct"<blob>="([^"]+)"', res.stdout)
                return acct_match.group(1) if acct_match else "brain_consultant"
        except Exception:
            pass
        return None

    @classmethod
    def _get_from_keychain(cls, interactive: bool = False, timeout: Optional[float] = None) -> Optional[Dict[str, str]]:
        """
        Controlled, serialized single Keychain lookup.
        Prevents concurrent lookups, prompt storms, and repeated loops.
        Caches retrieved credentials in memory so Keychain is read at most once per process.
        """
        import shutil
        with cls._lock:
            if cls._cached_creds:
                return dict(cls._cached_creds)

            now = time.time()
            # Cooldown check: prevents prompt storms during automatic / non-interactive lookups
            if not interactive and now < cls._keychain_cooldown_until:
                return None

            # First verify metadata to identify the exact service without prompting
            target_service = None
            account_name = None
            for s in ["worldquant_brain", "orion_worldquant_brain"]:
                acct = cls._keychain_service_account(s)
                if acct:
                    target_service = s
                    account_name = acct
                    break

            if not target_service:
                return None

            # Determine timeout: 30.0s for explicit interactive audits, 5.0s for standard/background
            if timeout is not None:
                sub_timeout = float(timeout)
            elif interactive:
                sub_timeout = 30.0
            else:
                sub_timeout = 5.0

            # Single controlled query with explicit security binary
            security_bin = shutil.which("security") or "/usr/bin/security"
            try:
                import subprocess
                cmd = [security_bin, "find-generic-password", "-s", target_service, "-w"]
                res = subprocess.run(cmd, capture_output=True, text=True, timeout=sub_timeout, close_fds=True)
                if res.returncode == 0 and res.stdout.strip():
                    cls._last_keychain_status = "AUTHORIZED"
                    cls._keychain_cooldown_until = 0.0
                    creds = {
                        "email": account_name or "brain_consultant",
                        "password": res.stdout.strip(),
                        "source": "MACOS_KEYCHAIN"
                    }
                    cls._cached_creds = dict(creds)
                    return creds
                else:
                    # Explicit denial or error: pause lookups for 30 seconds
                    cls._last_keychain_status = "DENIED"
                    cls._keychain_cooldown_until = time.time() + 30.0
                    return None
            except subprocess.TimeoutExpired:
                # Prompt timed out or was not answered: pause lookups for 60 seconds
                cls._last_keychain_status = "TIMEOUT"
                cls._keychain_cooldown_until = time.time() + 60.0
                return None
            except Exception as e:
                cls._last_keychain_status = f"ERROR: {str(e)}"
                cls._keychain_cooldown_until = time.time() + 30.0
                return None

    @classmethod
    def is_configured(cls) -> bool:
        """
        Checks whether credentials exist via in-memory cache, environment, file, or Keychain metadata.
        Guaranteed to NEVER invoke security -w, thus NEVER triggering an authorization prompt.
        """
        if cls._cached_creds:
            return True

        # 1. Environment
        if os.environ.get("WORLDQUANT_BRAIN_EMAIL") and os.environ.get("WORLDQUANT_BRAIN_PASSWORD"):
            return True

        # 2. Credential file
        if cls.DEFAULT_CRED_FILE.exists():
            try:
                if not cls.DEFAULT_CRED_FILE.is_symlink() and cls.DEFAULT_CRED_FILE.is_file():
                    st = cls.DEFAULT_CRED_FILE.stat()
                    if not (hasattr(os, "getuid") and st.st_uid != os.getuid()):
                        if (st.st_mode & 0o077) == 0:
                            data = json.loads(cls.DEFAULT_CRED_FILE.read_text(encoding="utf-8"))
                            if isinstance(data, dict) and data.get("email") and data.get("password"):
                                return True
            except Exception:
                pass

        # 3. Keychain metadata check (does not prompt)
        for s in ["worldquant_brain", "orion_worldquant_brain"]:
            if cls._keychain_service_account(s):
                return True

        return False


# -----------------------------------------------------------------------------
# 2. FastExpr & Settings Validator
# -----------------------------------------------------------------------------
class BrainExpressionValidator:
    """
    Validates FastExpr syntax, operators, data fields, and simulation settings.
    Guarantees canonical hashing and deduplication.
    """
    SUPPORTED_TS_OPERATORS = {
        "ts_rank", "ts_mean", "ts_sum", "ts_max", "ts_min", "ts_delta", "ts_delay",
        "ts_std", "ts_corr", "ts_covariance", "ts_decay_linear", "ts_product",
        "ts_arg_max", "ts_arg_min", "ts_quantile", "ts_regression"
    }

    SUPPORTED_CS_OPERATORS = {
        "rank", "zscore", "scale", "normalize", "quantile", "densify"
    }

    SUPPORTED_GROUP_OPERATORS = {
        "group_zscore", "group_rank", "group_neutralize", "group_mean", "group_sum"
    }

    SUPPORTED_MATH_OPERATORS = {
        "add", "subtract", "multiply", "divide", "abs", "log", "sign", "sqrt",
        "power", "signed_power", "max", "min", "if_else", "is_nan", "valid"
    }

    SUPPORTED_FIELDS = {
        "close", "open", "high", "low", "volume", "returns", "vwap", "sharesout",
        "cap", "market_cap", "assets", "liabilities", "debt", "equity", "sales",
        "ebit", "ebitda", "net_income", "eps", "pe", "pb", "roe", "roa",
        "cash_flow", "operating_income", "gross_profit", "free_cash_flow",
        "turnover", "inventory", "shares", "split", "dividend"
    }

    SUPPORTED_REGIONS = {"USA", "EUR", "ASI", "GLB", "CHN"}
    SUPPORTED_UNIVERSES = {"TOP3000", "TOP2000", "TOP1000", "TOP500", "MINLIQ"}
    SUPPORTED_NEUTRALIZATIONS = {"INDUSTRY", "SECTOR", "SUBINDUSTRY", "MARKET", "NONE"}

    FORBIDDEN_PATTERNS = [
        r"\bimport\b", r"\beval\b", r"\bexec\b", r"\b__\w+__\b", r"\bos\.", r"\bsys\.",
        r"\bsubprocess\b", r";", r"\\"
    ]

    @classmethod
    def validate_expression(cls, expression: str) -> str:
        """Validates that expression is safe, syntactically balanced, and uses valid operators/fields."""
        expr = expression.strip()
        if not expr:
            raise BrainValidationError("Expression cannot be empty.")

        # Check injection patterns
        for pat in cls.FORBIDDEN_PATTERNS:
            if re.search(pat, expr, re.IGNORECASE):
                raise BrainValidationError(f"Expression contains forbidden pattern: {pat}")

        # Check balanced parentheses
        open_count = 0
        for ch in expr:
            if ch == "(":
                open_count += 1
            elif ch == ")":
                open_count -= 1
                if open_count < 0:
                    raise BrainValidationError("Mismatched parentheses in expression.")
        if open_count != 0:
            raise BrainValidationError("Unbalanced parentheses in expression.")

        # Extract tokens (words)
        tokens = re.findall(r"\b[a-zA-Z_]\w*\b", expr)
        all_supported = (
            cls.SUPPORTED_TS_OPERATORS |
            cls.SUPPORTED_CS_OPERATORS |
            cls.SUPPORTED_GROUP_OPERATORS |
            cls.SUPPORTED_MATH_OPERATORS |
            cls.SUPPORTED_FIELDS |
            {"sector", "industry", "subindustry", "market"}
        )

        unrecognized = []
        for t in tokens:
            tl = t.lower()
            if tl not in all_supported and not tl.isdigit():
                unrecognized.append(t)

        if unrecognized:
            # Allow common datasets or custom alpha fields if prefixed with valid naming, else warn/raise
            for u in unrecognized:
                if not (u.startswith("md_") or u.startswith("f_") or u.startswith("v_")):
                    raise BrainValidationError(f"Unrecognized data field or operator in FastExpr: '{u}'")

        return expr

    @classmethod
    def validate_settings(cls, settings: Dict[str, Any]) -> Dict[str, Any]:
        """Validates simulation settings against platform constraints."""
        s = dict(settings)
        region = s.get("region", "USA").upper()
        if region not in cls.SUPPORTED_REGIONS:
            raise BrainValidationError(f"Unsupported region '{region}'. Must be one of {cls.SUPPORTED_REGIONS}")

        universe = s.get("universe", "TOP3000").upper()
        if universe not in cls.SUPPORTED_UNIVERSES:
            raise BrainValidationError(f"Unsupported universe '{universe}'. Must be one of {cls.SUPPORTED_UNIVERSES}")

        neutralization = s.get("neutralization", "INDUSTRY").upper()
        if neutralization not in cls.SUPPORTED_NEUTRALIZATIONS:
            raise BrainValidationError(f"Unsupported neutralization '{neutralization}'.")

        s["region"] = region
        s["universe"] = universe
        s["neutralization"] = neutralization
        s["instrumentType"] = s.get("instrumentType", "EQUITY")
        s["delay"] = int(s.get("delay", 1))
        s["decay"] = int(s.get("decay", 0))
        s["truncation"] = float(s.get("truncation", 0.08))
        s["pasteurization"] = s.get("pasteurization", "ON")
        s["unitHandling"] = s.get("unitHandling", "VERIFY")
        s["nanHandling"] = s.get("nanHandling", "OFF")
        s["language"] = "FASTEXPR"
        s["visualization"] = False
        return s

    @classmethod
    def compute_alpha_hash(cls, expression: str, settings: Dict[str, Any]) -> str:
        """Deterministic SHA-256 hash uniquely identifying an alpha expression and its parameterization."""
        norm_expr = re.sub(r"\s+", "", expression.strip().lower())
        reg = settings.get("region", "USA").upper()
        univ = settings.get("universe", "TOP3000").upper()
        delay = settings.get("delay", 1)
        decay = settings.get("decay", 0)
        neut = settings.get("neutralization", "INDUSTRY").upper()
        trunc = round(float(settings.get("truncation", 0.08)), 4)
        hash_input = f"{norm_expr}|{reg}|{univ}|{delay}|{decay}|{neut}|{trunc}"
        return hashlib.sha256(hash_input.encode("utf-8")).hexdigest()


# -----------------------------------------------------------------------------
# 3. Data Structures
# -----------------------------------------------------------------------------
@dataclass
class AlphaSimulationRecord:
    alpha_id: str
    alpha_hash: str
    expression: str
    settings: Dict[str, Any]
    status: str
    priority: int = 1
    platform_simulation_id: Optional[str] = None
    poll_url: Optional[str] = None
    sharpe: Optional[float] = None
    fitness: Optional[float] = None
    turnover: Optional[float] = None
    drawdown: Optional[float] = None
    margin: Optional[float] = None
    returns: Optional[float] = None
    metrics: Dict[str, Any] = field(default_factory=dict)
    checks: Dict[str, Any] | List[Dict[str, Any]] = field(default_factory=dict)
    is_shortlisted: bool = False
    submission_status: str = "NOT_SUBMITTED"
    provenance: str = SimulationProvenance.UNVERIFIED.value
    raw_receipt: Dict[str, Any] = field(default_factory=dict)
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    completed_at: Optional[str] = None
    error_message: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


# -----------------------------------------------------------------------------
# 4. Durable SQLite Simulation Queue
# -----------------------------------------------------------------------------
class DurableSimulationQueue:
    """
    Transactional SQLite queue for WorldQuant BRAIN simulations.
    Features:
    - Atomic queueing, deduplication by alpha_hash (rejects duplicates).
    - Atomic batch claiming with worker leases.
    - Lease heartbeat renewal and crash/reboot recovery.
    - Cancellation and emergency stop circuit breaker.
    """
    def __init__(self, db_path: Path = DEFAULT_QUEUE_DB_PATH):
        self.db_path = db_path
        self._lock = threading.Lock()
        self._emergency_stop_active = False
        self._init_db()

    @contextmanager
    def _conn(self):
        conn = sqlite3.connect(self.db_path)
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_db(self):
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._conn() as conn:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("""
                CREATE TABLE IF NOT EXISTS brain_simulation_queue (
                    alpha_id TEXT PRIMARY KEY,
                    alpha_hash TEXT UNIQUE NOT NULL,
                    expression TEXT NOT NULL,
                    settings_json TEXT NOT NULL,
                    status TEXT NOT NULL,
                    priority INTEGER DEFAULT 1,
                    lease_worker TEXT,
                    lease_expires_at REAL,
                    retry_count INTEGER DEFAULT 0,
                    platform_sim_id TEXT,
                    poll_url TEXT,
                    error_message TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
            """)
            for col_def in ["platform_sim_id TEXT", "poll_url TEXT"]:
                try:
                    conn.execute(f"ALTER TABLE brain_simulation_queue ADD COLUMN {col_def};")
                except sqlite3.OperationalError:
                    pass
            conn.execute("""
                CREATE TABLE IF NOT EXISTS brain_simulation_results (
                    alpha_id TEXT PRIMARY KEY,
                    alpha_hash TEXT NOT NULL,
                    platform_sim_id TEXT,
                    status TEXT NOT NULL,
                    sharpe REAL,
                    fitness REAL,
                    turnover REAL,
                    drawdown REAL,
                    margin REAL,
                    returns REAL,
                    metrics_json TEXT,
                    checks_json TEXT,
                    is_shortlisted INTEGER DEFAULT 0,
                    provenance TEXT NOT NULL,
                    raw_receipt_json TEXT,
                    completed_at TEXT NOT NULL,
                    FOREIGN KEY (alpha_id) REFERENCES brain_simulation_queue(alpha_id)
                );
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS brain_alpha_submissions (
                    submission_id TEXT PRIMARY KEY,
                    alpha_id TEXT NOT NULL,
                    platform_alpha_id TEXT,
                    operator_principal TEXT NOT NULL,
                    authority_token_hash TEXT NOT NULL,
                    token_nonce_consumed TEXT UNIQUE NOT NULL,
                    status TEXT NOT NULL,
                    submitted_at TEXT NOT NULL
                );
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS brain_rate_limit_events (
                    event_id TEXT PRIMARY KEY,
                    timestamp REAL NOT NULL,
                    status_code INTEGER NOT NULL,
                    retry_after_sec REAL NOT NULL
                );
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_brain_queue_status ON brain_simulation_queue(status);")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_brain_queue_hash ON brain_simulation_queue(alpha_hash);")

    def enqueue_alpha(
        self,
        expression: str,
        settings: Optional[Dict[str, Any]] = None,
        priority: int = 1,
        provenance: str = SimulationProvenance.UNVERIFIED.value
    ) -> Tuple[AlphaSimulationRecord, bool]:
        """
        Enqueues an alpha for simulation.
        Deduplicates against active/existing queue entries using alpha_hash.
        Returns (record, is_duplicate).
        """
        if self._emergency_stop_active:
            raise BrainSecurityError("EMERGENCY_STOP_ACTIVE: Queueing is halted by emergency stop.")

        clean_expr = BrainExpressionValidator.validate_expression(expression)
        clean_settings = BrainExpressionValidator.validate_settings(settings or {})
        alpha_hash = BrainExpressionValidator.compute_alpha_hash(clean_expr, clean_settings)

        now_iso = datetime.now(timezone.utc).isoformat()

        with self._lock:
            with self._conn() as conn:
                conn.row_factory = sqlite3.Row
                cur = conn.cursor()
                cur.execute("SELECT * FROM brain_simulation_queue WHERE alpha_hash = ?", (alpha_hash,))
                existing = cur.fetchone()
                if existing:
                    # Already in queue or previously simulated
                    rec = self._row_to_record(conn, existing)
                    return rec, True

                alpha_id = f"alpha_{alpha_hash[:12]}"
                cur.execute("""
                    INSERT INTO brain_simulation_queue (
                        alpha_id, alpha_hash, expression, settings_json,
                        status, priority, retry_count, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    alpha_id, alpha_hash, clean_expr, json.dumps(clean_settings),
                    SimulationStatus.QUEUED.value, priority, 0, now_iso, now_iso
                ))

                record = AlphaSimulationRecord(
                    alpha_id=alpha_id,
                    alpha_hash=alpha_hash,
                    expression=clean_expr,
                    settings=clean_settings,
                    status=SimulationStatus.QUEUED.value,
                    priority=priority,
                    provenance=provenance,
                    created_at=now_iso
                )
                return record, False

    def claim_batch(
        self, worker_id: str, batch_size: int = 3, lease_duration: float = 60.0, *,
        alpha_id: Optional[str] = None,
    ) -> List[AlphaSimulationRecord]:
        """Atomically claims next QUEUED alphas for processing."""
        if self._emergency_stop_active:
            return []

        now = time.time()
        lease_expires = now + lease_duration
        now_iso = datetime.now(timezone.utc).isoformat()
        records = []

        with self._lock:
            with self._conn() as conn:
                conn.row_factory = sqlite3.Row
                conn.execute("BEGIN IMMEDIATE;")
                cur = conn.cursor()
                cur.execute("""
                    SELECT * FROM brain_simulation_queue
                    WHERE status = ? AND (? IS NULL OR alpha_id = ?)
                    ORDER BY priority DESC, created_at ASC
                    LIMIT ?
                """, (SimulationStatus.QUEUED.value, alpha_id, alpha_id, batch_size))
                rows = cur.fetchall()

                for row in rows:
                    aid = row["alpha_id"]
                    cur.execute("""
                        UPDATE brain_simulation_queue
                        SET status = ?, lease_worker = ?, lease_expires_at = ?, updated_at = ?
                        WHERE alpha_id = ?
                    """, (SimulationStatus.RUNNING.value, worker_id, lease_expires, now_iso, aid))
                    records.append(self._row_to_record(conn, row, override_status=SimulationStatus.RUNNING.value))

                conn.commit()
        return records

    def heartbeat_lease(self, alpha_id: str, worker_id: str, extend_sec: float = 60.0) -> bool:
        """Extends worker lease expiration."""
        new_expires = time.time() + extend_sec
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._conn() as conn:
            cur = conn.cursor()
            cur.execute("""
                UPDATE brain_simulation_queue
                SET lease_expires_at = ?, updated_at = ?
                WHERE alpha_id = ? AND lease_worker = ? AND status = ?
            """, (new_expires, now_iso, alpha_id, worker_id, SimulationStatus.RUNNING.value))
            return cur.rowcount > 0

    def save_result(self, record: AlphaSimulationRecord):
        """Persists completed or failed simulation result."""
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._lock:
            with self._conn() as conn:
                conn.execute("BEGIN IMMEDIATE;")
                # Update queue table
                conn.execute("""
                    UPDATE brain_simulation_queue
                    SET status = ?, platform_sim_id = COALESCE(?, platform_sim_id),
                        poll_url = COALESCE(?, poll_url), error_message = ?, updated_at = ?
                    WHERE alpha_id = ?
                """, (record.status, record.platform_simulation_id, record.poll_url, record.error_message, now_iso, record.alpha_id))

                # Insert or replace in results table
                conn.execute("""
                    INSERT OR REPLACE INTO brain_simulation_results (
                        alpha_id, alpha_hash, platform_sim_id, status,
                        sharpe, fitness, turnover, drawdown, margin, returns,
                        metrics_json, checks_json, is_shortlisted, provenance,
                        raw_receipt_json, completed_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    record.alpha_id, record.alpha_hash, record.platform_simulation_id,
                    record.status, record.sharpe, record.fitness, record.turnover,
                    record.drawdown, record.margin, record.returns,
                    json.dumps(record.metrics), json.dumps(record.checks),
                    1 if record.is_shortlisted else 0, record.provenance,
                    json.dumps(record.raw_receipt), record.completed_at or now_iso
                ))
                conn.commit()

    def mark_submission_unconfirmed(self, alpha_id: str, worker_id: str) -> bool:
        """Persist the uncertain POST state before an approved network attempt."""
        with self._conn() as conn:
            result = conn.execute("""
                UPDATE brain_simulation_queue SET status = ?, error_message = ?, updated_at = ?
                WHERE alpha_id = ? AND lease_worker = ? AND status = ? AND platform_sim_id IS NULL
            """, (SimulationStatus.AMBIGUOUS_RECONCILIATION_REQUIRED.value,
                  "POST_OUTCOME_PENDING", datetime.now(timezone.utc).isoformat(),
                  alpha_id, worker_id, SimulationStatus.RUNNING.value))
            return result.rowcount == 1

    def update_simulation_submission(self, alpha_id: str, platform_sim_id: str, poll_url: str):
        """Records initial platform submission receipt to prevent duplicate submission on crash."""
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._lock:
            with self._conn() as conn:
                conn.execute("""
                    UPDATE brain_simulation_queue
                    SET platform_sim_id = ?, poll_url = ?, status = ?, error_message = NULL, updated_at = ?
                    WHERE alpha_id = ?
                """, (platform_sim_id, poll_url, SimulationStatus.RUNNING.value, now_iso, alpha_id))

    def recover_abandoned_leases(self, *, alpha_id: Optional[str] = None) -> int:
        """Recovers expired or interrupted leases back to QUEUED."""
        now = time.time()
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._lock:
            with self._conn() as conn:
                cur = conn.cursor()
                cur.execute("""
                    UPDATE brain_simulation_queue
                    SET status = ?, lease_worker = NULL, lease_expires_at = NULL,
                        retry_count = retry_count + 1, updated_at = ?
                    WHERE status = ? AND lease_expires_at < ? AND (? IS NULL OR alpha_id = ?)
                """, (SimulationStatus.QUEUED.value, now_iso, SimulationStatus.RUNNING.value, now,
                      alpha_id, alpha_id))
                recovered = cur.rowcount
                conn.commit()
                return recovered

    def cancel_alpha(self, alpha_id: str, reason: str = "Operator cancelled") -> bool:
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._lock:
            with self._conn() as conn:
                cur = conn.cursor()
                cur.execute("""
                    UPDATE brain_simulation_queue
                    SET status = ?, error_message = ?, updated_at = ?
                    WHERE alpha_id = ? AND status IN (?, ?)
                """, (SimulationStatus.CANCELLED.value, reason, now_iso, alpha_id, SimulationStatus.QUEUED.value, SimulationStatus.RUNNING.value))
                conn.commit()
                return cur.rowcount > 0

    def emergency_stop(self) -> int:
        """Trips the emergency stop circuit breaker and halts all active simulations."""
        self._emergency_stop_active = True
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._lock:
            with self._conn() as conn:
                cur = conn.cursor()
                cur.execute("""
                    UPDATE brain_simulation_queue
                    SET status = ?, error_message = 'EMERGENCY_STOP_ACTIVE', updated_at = ?
                    WHERE status IN (?, ?)
                """, (SimulationStatus.CANCELLED.value, now_iso, SimulationStatus.QUEUED.value, SimulationStatus.RUNNING.value))
                cancelled = cur.rowcount
                conn.commit()
                return cancelled

    def reset_emergency_stop(self):
        self._emergency_stop_active = False

    def get_simulation(self, alpha_id: str) -> Optional[AlphaSimulationRecord]:
        with self._conn() as conn:
            conn.row_factory = sqlite3.Row
            cur = conn.cursor()
            cur.execute("SELECT * FROM brain_simulation_queue WHERE alpha_id = ?", (alpha_id,))
            row = cur.fetchone()
            if not row:
                return None
            return self._row_to_record(conn, row)

    def list_simulations(self, status: Optional[str] = None, limit: int = 50) -> List[AlphaSimulationRecord]:
        with self._conn() as conn:
            conn.row_factory = sqlite3.Row
            cur = conn.cursor()
            if status:
                cur.execute("SELECT * FROM brain_simulation_queue WHERE status = ? ORDER BY created_at DESC LIMIT ?", (status, limit))
            else:
                cur.execute("SELECT * FROM brain_simulation_queue ORDER BY created_at DESC LIMIT ?", (limit,))
            rows = cur.fetchall()
            return [self._row_to_record(conn, r) for r in rows]

    def queue_status_counts(self) -> Dict[str, int]:
        with self._conn() as conn:
            return dict(conn.execute("SELECT status, COUNT(*) FROM brain_simulation_queue GROUP BY status"))

    def completion_counts(self, now: Optional[datetime] = None) -> Dict[str, int]:
        """Count distinct authenticated terminal IDs across the whole ledger."""
        now = now or datetime.now(timezone.utc)
        cutoff = now - timedelta(hours=168)
        with self._conn() as conn:
            total, weekly = conn.execute("""
                SELECT COUNT(DISTINCT platform_sim_id),
                       COUNT(DISTINCT CASE WHEN julianday(completed_at) > julianday(?)
                           AND julianday(completed_at) <= julianday(?) THEN platform_sim_id END)
                FROM brain_simulation_results
                WHERE status = ? AND provenance = ? AND length(platform_sim_id) > 0
            """, (cutoff.isoformat(), now.isoformat(), SimulationStatus.COMPLETED.value,
                  SimulationProvenance.AUTHENTICATED_TERMINAL.value)).fetchone()
        return {"platform_completed_total": total, "platform_completed_rolling_168h": weekly}

    def get_shortlisted_alphas(self) -> List[AlphaSimulationRecord]:
        with self._conn() as conn:
            conn.row_factory = sqlite3.Row
            cur = conn.cursor()
            cur.execute("""
                SELECT q.* FROM brain_simulation_queue q
                JOIN brain_simulation_results r ON q.alpha_id = r.alpha_id
                WHERE r.is_shortlisted = 1
                ORDER BY r.sharpe DESC
            """)
            rows = cur.fetchall()
            return [self._row_to_record(conn, r) for r in rows]

    def _row_to_record(self, conn: sqlite3.Connection, row: sqlite3.Row, override_status: Optional[str] = None) -> AlphaSimulationRecord:
        aid = row["alpha_id"]
        cur = conn.cursor()
        cur.execute("SELECT * FROM brain_simulation_results WHERE alpha_id = ?", (aid,))
        res_row = cur.fetchone()

        sharpe = None
        fitness = None
        turnover = None
        drawdown = None
        margin = None
        returns = None
        metrics = {}
        checks = {}
        is_shortlisted = False
        provenance = SimulationProvenance.UNVERIFIED.value
        raw_receipt = {}
        completed_at = None
        platform_sim_id = None

        if res_row:
            sharpe = res_row["sharpe"]
            fitness = res_row["fitness"]
            turnover = res_row["turnover"]
            drawdown = res_row["drawdown"]
            margin = res_row["margin"]
            returns = res_row["returns"]
            metrics = json.loads(res_row["metrics_json"] or "{}")
            checks = json.loads(res_row["checks_json"] or "{}")
            is_shortlisted = bool(res_row["is_shortlisted"])
            provenance = res_row["provenance"]
            raw_receipt = json.loads(res_row["raw_receipt_json"] or "{}")
            completed_at = res_row["completed_at"]
            platform_sim_id = res_row["platform_sim_id"]

        keys = row.keys() if hasattr(row, "keys") else []
        q_platform_id = row["platform_sim_id"] if "platform_sim_id" in keys else None
        q_poll_url = row["poll_url"] if "poll_url" in keys else None
        platform_sim_id = platform_sim_id or q_platform_id

        return AlphaSimulationRecord(
            alpha_id=aid,
            alpha_hash=row["alpha_hash"],
            expression=row["expression"],
            settings=json.loads(row["settings_json"]),
            status=override_status or row["status"],
            priority=row["priority"],
            platform_simulation_id=platform_sim_id,
            poll_url=q_poll_url,
            sharpe=sharpe,
            fitness=fitness,
            turnover=turnover,
            drawdown=drawdown,
            margin=margin,
            returns=returns,
            metrics=metrics,
            checks=checks,
            is_shortlisted=is_shortlisted,
            provenance=provenance,
            raw_receipt=raw_receipt,
            created_at=row["created_at"],
            completed_at=completed_at,
            error_message=row["error_message"]
        )


# -----------------------------------------------------------------------------
# 5. Rate Limiter & Concurrency Controller
# -----------------------------------------------------------------------------
class BrainRateLimiter:
    """
    Token-bucket / sliding window rate limiter enforcing BRAIN platform compliance:
    - Max concurrency: 3 in-flight simulations.
    - Max requests per minute: 60.
    - Min request pacing: 1.0s.
    - Respects 429 Retry-After with jittered backoff.
    """
    def __init__(self, max_concurrency: int = 3, max_req_per_min: int = 60, min_interval_sec: float = 1.0):
        self.max_concurrency = max_concurrency
        self.max_req_per_min = max_req_per_min
        self.min_interval_sec = min_interval_sec
        self._active_concurrency = 0
        self._lock = threading.Lock()
        self._timestamps: List[float] = []
        self._backoff_until: float = 0.0

    def can_acquire(self) -> bool:
        now = time.time()
        with self._lock:
            if now < self._backoff_until:
                return False
            if self._active_concurrency >= self.max_concurrency:
                return False
            # Check requests per minute
            self._timestamps = [t for t in self._timestamps if now - t < 60.0]
            if len(self._timestamps) >= self.max_req_per_min:
                return False
            return True

    def acquire(self, timeout: float = 5.0) -> bool:
        start = time.time()
        while time.time() - start < timeout:
            with self._lock:
                now = time.time()
                if now >= self._backoff_until and self._active_concurrency < self.max_concurrency:
                    self._timestamps = [t for t in self._timestamps if now - t < 60.0]
                    if len(self._timestamps) < self.max_req_per_min:
                        self._active_concurrency += 1
                        self._timestamps.append(now)
                        return True
            time.sleep(0.1)
        return False

    def release(self):
        with self._lock:
            if self._active_concurrency > 0:
                self._active_concurrency -= 1

    def handle_rate_limit_response(self, retry_after: float):
        """Records HTTP 429 Retry-After delay with randomized jitter."""
        jitter = secrets.randbelow(1000) / 1000.0 * 2.0
        backoff_sec = max(retry_after, 5.0) + jitter
        self.defer_requests(backoff_sec)

    def defer_requests(self, delay: float):
        with self._lock:
            self._backoff_until = max(self._backoff_until, time.time() + delay)

    def get_status(self) -> Dict[str, Any]:
        now = time.time()
        with self._lock:
            recent_reqs = len([t for t in self._timestamps if now - t < 60.0])
            is_backed_off = now < self._backoff_until
            remaining_backoff = max(0.0, self._backoff_until - now)
            return {
                "active_concurrency": self._active_concurrency,
                "max_concurrency": self.max_concurrency,
                "requests_last_minute": recent_reqs,
                "max_requests_per_minute": self.max_req_per_min,
                "is_rate_limited": is_backed_off,
                "retry_after_remaining_sec": round(remaining_backoff, 2)
            }


# -----------------------------------------------------------------------------
# 5.5 Safe Origin Redirect Handler
# -----------------------------------------------------------------------------
class SafeBrainRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Restricts HTTP redirects strictly to trusted same-origin BRAIN HTTPS endpoints."""
    def __init__(self, trusted_hostname: str, is_test_mode: bool = False):
        self.trusted_hostname = trusted_hostname
        self.is_test_mode = is_test_mode

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        parsed = urllib.parse.urlparse(newurl)
        if parsed.hostname != self.trusted_hostname:
            raise BrainSecurityError("UNTRUSTED_REDIRECT: BRAIN origin changed.")
        original = urllib.parse.urlsplit(req.full_url)
        if (parsed.scheme != original.scheme
                or parsed.port != original.port or parsed.username is not None):
            raise BrainSecurityError("UNTRUSTED_REDIRECT: BRAIN origin changed.")
        if (req.get_method() != "GET" or original.path == "/authentication"
                or original.path.startswith(("/simulations/", "/alphas/"))
                or original.path in {"/operators", "/data-fields"}):
            raise BrainSecurityError("UNEXPECTED_REDIRECT: BRAIN operation refused redirect.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


# -----------------------------------------------------------------------------
# 6. Real WorldQuant BRAIN API Client
# -----------------------------------------------------------------------------
class WorldQuantBrainClient:
    """
    Communicates with https://api.worldquantbrain.com.
    Enforces truthful receipts:
    - Restricts authenticated polling strictly to trusted BRAIN HTTPS origin with safe redirects.
    - Never invents platform simulation IDs; fails closed on unknown provider receipts.
    - When credentials are not configured, fails closed with BLOCKED_ACCESS.
    - When platform is unreachable, fails closed with BLOCKED_PROVIDER_UNAVAILABLE.
    - Test mode mock injection permitted strictly when ORION_TEST_MODE == "1".
    """
    def __init__(self, base_url: str = BRAIN_BASE_URL, rate_limiter: Optional[BrainRateLimiter] = None):
        self.base_url = base_url.rstrip("/")
        self.rate_limiter = rate_limiter or BrainRateLimiter()
        self._session_cookies: Dict[str, str] = {}
        self._session_expires_at: float = 0.0
        self._session_account: Optional[str] = None
        self._session_source: Optional[str] = None
        self._auth_lock = threading.Lock()
        self._test_mock_adapter = None
        self._test_opener = None
        self._approved_simulation = None
        self._live_post_attempted = False

    def is_session_valid(self) -> bool:
        """Returns True if a valid authenticated BRAIN session is cached in memory and unexpired."""
        return bool(self._session_cookies) and (time.time() < self._session_expires_at)

    def invalidate_session(self):
        """Invalidates in-memory session cache (e.g. on 401/403 or reset)."""
        self._session_cookies.clear()
        self._session_expires_at = 0.0
        self._session_account = None
        self._session_source = None
        self._approved_simulation = None

    def get_session_info(self) -> Dict[str, Any]:
        """Returns redacted in-memory session status without secrets."""
        is_valid = self.is_session_valid()
        acct = self._session_account
        if acct:
            parts = acct.split("@")
            redacted_acct = (parts[0][:2] + "***@" + parts[1]) if len(parts) == 2 else acct[:2] + "***"
        else:
            redacted_acct = None

        return {
            "session_active": is_valid,
            "account_principal": redacted_acct,
            "session_source": self._session_source,
            "expires_in_sec": round(max(0.0, self._session_expires_at - time.time()), 1) if is_valid else 0.0
        }

    def set_test_mock_adapter(self, adapter):
        """Permitted only during ORION_TEST_MODE=1 for deterministic offline testing."""
        if os.environ.get("ORION_TEST_MODE") != "1":
            raise BrainSecurityError("Test mock adapter cannot be set outside ORION_TEST_MODE=1.")
        self._test_mock_adapter = adapter

    def set_test_opener(self, opener: urllib.request.OpenerDirector):
        """Permitted only during ORION_TEST_MODE=1 for deterministic offline wire/transport testing."""
        if os.environ.get("ORION_TEST_MODE") != "1":
            raise BrainSecurityError("Test opener cannot be set outside ORION_TEST_MODE=1.")
        self._test_opener = opener

    def _get_opener(self) -> urllib.request.OpenerDirector:
        if self._test_opener is not None and os.environ.get("ORION_TEST_MODE") == "1":
            return self._test_opener
        trusted_host = urllib.parse.urlparse(self.base_url).hostname or "api.worldquantbrain.com"
        return urllib.request.build_opener(SafeBrainRedirectHandler(
            trusted_hostname=trusted_host,
            is_test_mode=os.environ.get("ORION_TEST_MODE") == "1"
        ))

    def check_platform_connectivity(self) -> Tuple[bool, str]:
        """Probes DNS resolution and HTTP availability of api.worldquantbrain.com."""
        host = self.base_url.replace("https://", "").replace("http://", "").split("/")[0]
        try:
            ip = socket.gethostbyname(host)
            return True, f"RESOLVED_{ip}"
        except Exception as e:
            return False, f"DNS_FAILED: {str(e)}"

    def _validate_poll_url(self, poll_url_or_id: str) -> str:
        """Normalize a simulation ID or validate an exact provider receipt URL."""
        if self.base_url != BRAIN_BASE_URL and os.environ.get("ORION_TEST_MODE") != "1":
            raise BrainSecurityError("UNTRUSTED_POLL_ORIGIN: Expected the official BRAIN API origin.")
        if re.fullmatch(r"[A-Za-z0-9_-]+", poll_url_or_id):
            return f"{self.base_url}/simulations/{poll_url_or_id}"
        try:
            parsed = urllib.parse.urlsplit(poll_url_or_id)
            trusted = urllib.parse.urlsplit(self.base_url)
            if (parsed.scheme != trusted.scheme or parsed.netloc != trusted.netloc
                    or parsed.username is not None):
                raise BrainSecurityError("UNTRUSTED_POLL_ORIGIN: Unexpected BRAIN origin.")
            if (not re.fullmatch(r"/simulations/[A-Za-z0-9_-]+/?", parsed.path)
                    or parsed.query or parsed.fragment):
                raise BrainSecurityError("UNTRUSTED_POLL_PATH: Expected one BRAIN simulation ID.")
        except ValueError:
            raise BrainSecurityError("UNTRUSTED_POLL_PATH: Malformed BRAIN receipt URL.") from None
        return poll_url_or_id

    def authenticate(
        self, force_reauth: bool = False, credentials: Optional[Dict[str, str]] = None, *,
        confirm_persona: Optional[Callable[[BrainPersonaChallengeRequired], bool]] = None,
    ) -> Dict[str, Any]:
        """
        Authenticates with official BRAIN platform using Basic Auth to obtain session cookies.
        Caches only the authenticated session in memory for its valid lifetime (default 2 hours).
        Reuses cached session without re-reading Keychain or repeating credential lookups.
        An optional operator confirmation permits one Persona POST in the same session.
        """
        if self._test_mock_adapter and os.environ.get("ORION_TEST_MODE") == "1":
            return self._test_mock_adapter.authenticate()

        with self._auth_lock:
            if not force_reauth and self.is_session_valid():
                return {
                    "authenticated": True,
                    "status_code": 200,
                    "source": "IN_MEMORY_SESSION_CACHE",
                    "account_principal": self._session_account
                }

            creds = credentials or BrainCredentialsProvider.get_credentials()
            if not creds:
                cooldown = BrainCredentialsProvider.get_cooldown_remaining()
                if cooldown > 0:
                    raise BrainCredentialsMissingError(
                        f"BLOCKED_ACCESS: macOS Keychain prompt timed out or was denied. "
                        f"Cooldown active ({int(cooldown)}s remaining) to prevent repeated authorization prompt storms."
                    )
                raise BrainCredentialsMissingError(
                    "BLOCKED_ACCESS: WorldQuant BRAIN credentials are not configured or Keychain access was not granted. "
                    "Please configure in macOS Keychain (service: 'worldquant_brain' or 'orion_worldquant_brain'), "
                    "~/.openjarvis/.state/brain_credentials.json (mode 0600), "
                    "or WORLDQUANT_BRAIN_EMAIL and WORLDQUANT_BRAIN_PASSWORD environment variables."
                )

            if self.base_url != BRAIN_BASE_URL and os.environ.get("ORION_TEST_MODE") != "1":
                raise BrainSecurityError("UNTRUSTED_AUTH_ORIGIN: Expected the official BRAIN API origin.")

            email = creds["email"]
            password = creds["password"]
            auth_url = f"{self.base_url}/authentication"

            import base64
            basic_b64 = base64.b64encode(f"{email}:{password}".encode()).decode("ascii")

            req = urllib.request.Request(auth_url, data=b"", method="POST")
            req.add_header("Authorization", f"Basic {basic_b64}")
            req.add_header("User-Agent", "Orion-BRAIN-Agent/1.0")
            req.add_header("Content-Length", "0")

            opener = self._get_opener()

            self.invalidate_session()
            try:
                try:
                    response = opener.open(req, timeout=15.0)
                except urllib.error.HTTPError as error:
                    if confirm_persona is None or error.code != 401 or self._challenge_scheme(error) != "persona":
                        raise
                    with error:
                        challenge = self._authentication_rejection(error)
                        if not isinstance(challenge, BrainPersonaChallengeRequired):
                            raise challenge from None
                        cookies = http.cookiejar.CookieJar()
                        cookies.extract_cookies(error, req)
                    if not confirm_persona(challenge):
                        raise challenge from None
                    completion = urllib.request.Request(
                        challenge.browser_url, data=b"", method="POST", headers=dict(req.header_items())
                    )
                    cookies.add_cookie_header(completion)
                    response = opener.open(completion, timeout=15.0)

                with response as resp:
                    cookie_headers = resp.headers.get_all("Set-Cookie") or []
                    if not cookie_headers and resp.headers.get("Set-Cookie"):
                        cookie_headers = [resp.headers.get("Set-Cookie")]
                    for c in cookie_headers:
                        k_v = c.split(";")[0]
                        if "=" in k_v:
                            k, v = k_v.split("=", 1)
                            if k.strip() and v.strip():
                                self._session_cookies[k.strip()] = v.strip()

                    if resp.status not in (200, 201) or not self._session_cookies:
                        self.invalidate_session()
                        raise BrainSecurityError(
                            f"AUTH_SESSION_MISSING (HTTP {resp.status}): No usable BRAIN session."
                        )

                    self._session_expires_at = time.time() + 7200.0
                    self._session_account = email
                    self._session_source = creds["source"]

                    return {
                        "authenticated": True,
                        "status_code": resp.status,
                        "source": creds["source"],
                        "account_principal": email
                    }
            except urllib.error.HTTPError as e:
                self.invalidate_session()
                if e.code in (400, 401, 403, 415, 422):
                    with e:
                        raise self._authentication_rejection(e) from None
                if e.code == 429:
                    retry_after = self._retry_after(e.headers, 10.0)
                    self.rate_limiter.handle_rate_limit_response(retry_after)
                    raise BrainProviderUnavailableError(
                        f"BLOCKED_PROVIDER_RATE_LIMITED: HTTP 429, retry after {retry_after}s."
                    ) from None
                raise BrainProviderUnavailableError(
                    f"BLOCKED_PROVIDER_UNAVAILABLE: BRAIN authentication HTTP {e.code}."
                ) from None
            except BrainSecurityError:
                raise
            except Exception as e:
                raise BrainProviderUnavailableError(
                    f"BLOCKED_PROVIDER_UNAVAILABLE: BRAIN authentication transport ({type(e).__name__})."
                ) from None

    @staticmethod
    def _retry_after(headers, default: float) -> float:
        try:
            delay = float(headers.get("Retry-After", default))
            if 0 <= delay < float("inf"):
                return delay
        except (TypeError, ValueError):
            pass
        return default

    @staticmethod
    def _challenge_scheme(error: urllib.error.HTTPError) -> str:
        challenge = (error.headers.get("WWW-Authenticate") or "").strip().split()
        return challenge[0].lower() if challenge else ""

    @staticmethod
    def _persona_challenge(response_url: str, location: Optional[str]) -> BrainSecurityError:
        api_host = "api.worldquantbrain.com"
        auth_path = "/authentication"
        persona_path = "/authentication/persona"
        metadata = "response URL or Location malformed"
        try:
            response = urllib.parse.urlsplit(response_url)
            raw = urllib.parse.urlsplit(location or "")
            response_scheme = response.scheme if response.scheme in ("http", "https") else "other"
            location_scheme = raw.scheme if raw.scheme in ("http", "https") else "other"
            if not location:
                location_form = "absent"
            elif raw.scheme:
                location_form = f"absolute {location_scheme}"
            elif raw.netloc:
                location_form = "network-path reference"
            else:
                location_form = "relative"
            metadata = (
                f"response scheme: {response_scheme}; Location: {location_form}; "
                f"documented path: {'yes' if raw.path in (persona_path, persona_path[1:]) else 'no'}; "
                f"query: {'present (redacted)' if raw.query else 'absent'}"
            )
            if (response.scheme == "https" and response.hostname == api_host
                    and response.port in (None, 443) and response.username is None
                    and response.path in (auth_path, persona_path)
                    and location and not location.startswith("//")
                    and (not raw.scheme or (raw.scheme == "https" and raw.netloc))
                    and not re.search(r"[\x00-\x20\x7f\\#]", location)):
                target = urllib.parse.urljoin(response_url, location)
                parsed = urllib.parse.urlsplit(target)
                if (parsed.scheme == "https" and parsed.hostname == api_host
                        and parsed.port in (None, 443) and parsed.username is None
                        and parsed.path == persona_path
                        and re.fullmatch(r"inquiry=[A-Za-z0-9_-]{1,256}", parsed.query)):
                    return BrainPersonaChallengeRequired(target, metadata)
        except (TypeError, ValueError):
            pass
        return BrainSecurityError(f"PERSONA_CHALLENGE_UNUSABLE (HTTP 401; {metadata}).")

    @classmethod
    def _authentication_rejection(cls, error: urllib.error.HTTPError) -> BrainSecurityError:
        scheme = cls._challenge_scheme(error)
        location = error.headers.get("Location")
        if error.code == 401 and scheme == "persona":
            return cls._persona_challenge(error.geturl(), location)

        try:
            payload = json.loads(error.read(8192))
            detail = payload.get("detail") if isinstance(payload, dict) else None
        except (ValueError, OSError):
            detail = None
        outcome = {
            400: "AUTH_REQUEST_INVALID", 401: "AUTH_UNAUTHORIZED",
            403: "AUTH_ACCESS_DENIED", 415: "AUTH_FORMAT_UNSUPPORTED",
            422: "AUTH_REQUEST_INVALID",
        }[error.code]
        if error.code == 401 and detail == "INVALID_CREDENTIALS":
            outcome = "INVALID_CREDENTIALS"
        scheme = scheme if scheme in {"basic", "bearer"} else ("other" if scheme else "absent")
        return BrainSecurityError(
            f"{outcome} (HTTP {error.code}; challenge scheme: {scheme}; "
            f"Location: {'present (redacted)' if location else 'absent'})."
        )

    @staticmethod
    def _read_metadata_json(response) -> Any:
        limit = 1024 * 1024
        data = response.read(limit + 1)
        if not data or len(data) > limit:
            return None
        try:
            return json.loads(data)
        except (ValueError, RecursionError):
            return None

    @staticmethod
    def _simulation_schema_summary(payload: Any) -> Dict[str, Any]:
        """Return only setting metadata, preserving dependencies in nested choices."""
        schema_keys = {
            "type", "settings", "regular", "children", "child", "choices", "value",
            "required", "readOnly", "minValue", "maxValue", "default",
            "instrumentType", "region", "universe", "delay", "neutralization",
            "decay", "truncation", "pasteurization", "unitHandling", "nanHandling",
            "language", "visualization", "testPeriod", "maxTrade", "lookback",
            "simulationMode", "maxPosition",
        }

        def clean(value, depth=0, context=False):
            if depth > 16:
                return None
            if isinstance(value, dict):
                return {key: clean(item, depth + 1, key == "choices" or context and key != "value")
                        for key, item in value.items()
                        if key in schema_keys
                        or context and re.fullmatch(r"[A-Z0-9_]{1,32}", key)
                        or isinstance(item, dict) and item.get("required") is True
                        and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,31}", key)}
            if isinstance(value, list):
                return [clean(item, depth + 1) for item in value[:100]]
            if type(value) in (bool, int, float):
                return value
            if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,32}", value):
                return value
            return None

        actions = payload.get("actions") if isinstance(payload, dict) else None
        post = actions.get("POST") if isinstance(actions, dict) else None
        return clean(post) if isinstance(post, dict) else {}

    def read_simulation_preflight(self) -> Dict[str, Any]:
        """Check the current API session and inspect its advertised simulation schema."""
        if not self.is_session_valid():
            raise BrainSecurityError("Simulation preflight requires an active BRAIN session.")
        request = urllib.request.Request(f"{self.base_url}/authentication", method="GET")
        request.add_header("Cookie", "; ".join(f"{k}={v}" for k, v in self._session_cookies.items()))
        try:
            with self._get_opener().open(request, timeout=10.0) as response:
                status = response.status
                account = self._read_metadata_json(response) if status == 200 else None
        except urllib.error.HTTPError as error:
            with error:
                return {"status": "SESSION_UNCONFIRMED", "authentication_http_status": error.code}
        if not isinstance(account, dict) or not isinstance(account.get("user"), dict):
            return {"status": "SESSION_UNCONFIRMED", "authentication_http_status": status}

        permissions = account.get("permissions")
        available = sorted({item for item in permissions if isinstance(item, str)
                            and re.fullmatch(r"[A-Z][A-Z0-9_]{0,63}", item)}) if isinstance(permissions, list) else None
        entitlement = self.check_simulation_api_entitlement(
            authenticate_if_needed=False, include_settings=True,
        )
        denied = entitlement.get("reason") == "SIMULATION_API_UNAUTHORIZED"
        return {
            "status": "SIMULATION_API_UNAUTHORIZED" if denied else "READ_ONLY_METADATA",
            "authentication_http_status": status,
            "permission_labels": available,
            "simulation_options_http_status": entitlement["status_code"],
            "simulation_post_advertised": entitlement["simulation_endpoint_accessible"],
            "post_schema": entitlement.get("post_schema", {}),
        }

    def read_candidate_catalog(
        self, settings: Dict[str, Any], *, field_id: str, operators: List[str]
    ) -> Dict[str, Any]:
        """Return exact field and operator matches for one proposed settings scope."""
        identifiers = [field_id, *operators]
        if not all(re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,63}", name) for name in identifiers):
            raise BrainValidationError("Malformed BRAIN catalog identifier.")
        if not self.is_session_valid():
            raise BrainSecurityError("Candidate catalog requires an active BRAIN session.")
        cookie = "; ".join(f"{k}={v}" for k, v in self._session_cookies.items())
        opener = self._get_opener()

        def read(path):
            request = urllib.request.Request(f"{self.base_url}{path}", headers={"Cookie": cookie}, method="GET")
            try:
                with opener.open(request, timeout=10.0) as response:
                    return response.status, self._read_metadata_json(response)
            except urllib.error.HTTPError as error:
                with error:
                    return error.code, None

        operator_status, operator_payload = read("/operators")
        catalog = {
            "operators_http_status": operator_status, "operators": [], "field_matches": [],
            "operator_catalog_complete": operator_status == 200 and isinstance(operator_payload, list),
        }
        if operator_status != 200 or not isinstance(operator_payload, list):
            return catalog
        for row in operator_payload:
            if not isinstance(row, dict) or row.get("name") not in operators:
                continue
            scope = row.get("scope")
            scopes = scope if isinstance(scope, list) else [scope]
            catalog["operators"].append({
                "name": row["name"],
                "regular_scope": "REGULAR" in scopes if scope is not None else None,
            })

        keys = ("instrumentType", "region", "universe", "delay")
        query = {key: settings[key] for key in keys}
        catalog["field_scope"] = query.copy()
        query.update(search=field_id, limit=50, offset=0)
        field_status, field_payload = read("/data-fields?" + urllib.parse.urlencode(query))
        catalog["fields_http_status"] = field_status
        if field_status != 200 or not isinstance(field_payload, dict):
            return catalog
        for row in field_payload.get("results") or []:
            if not isinstance(row, dict) or row.get("id") != field_id:
                continue
            dataset = row.get("dataset")
            dataset_id = dataset.get("id") if isinstance(dataset, dict) else None
            field_type = row.get("type")
            record = {"id": field_id}
            if isinstance(dataset_id, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,64}", dataset_id):
                record["dataset_id"] = dataset_id
            if field_type in ("MATRIX", "VECTOR", "GROUP"):
                record["type"] = field_type
            catalog["field_matches"].append(record)
        return catalog

    def check_simulation_api_entitlement(
        self, *, authenticate_if_needed: bool = True, include_settings: bool = False
    ) -> Dict[str, Any]:
        """
        Probes official BRAIN simulation endpoint with session cookies to check entitlement
        without submitting any simulation or mutating platform state.
        Uses OPTIONS /simulations.
        """
        if self._test_mock_adapter and os.environ.get("ORION_TEST_MODE") == "1":
            return {"simulation_endpoint_accessible": True, "status_code": 200, "allowed_methods": "POST, OPTIONS"}

        if not self.is_session_valid():
            if not authenticate_if_needed:
                raise BrainSecurityError("BRAIN entitlement check requires an active session.")
            self.authenticate()

        sim_url = f"{self.base_url}/simulations"
        req = urllib.request.Request(sim_url, method="OPTIONS")
        req.add_header("User-Agent", "Orion-BRAIN-Agent/1.0")
        if self._session_cookies:
            cookie_str = "; ".join([f"{k}={v}" for k, v in self._session_cookies.items()])
            req.add_header("Cookie", cookie_str)

        opener = self._get_opener()
        try:
            with opener.open(req, timeout=10.0) as resp:
                methods = {method.strip().upper() for method in resp.headers.get("Allow", "").split(",")}
                result = {
                    "simulation_endpoint_accessible": resp.status in (200, 204) and "POST" in methods,
                    "status_code": resp.status,
                    "allowed_methods": ", ".join(method for method in ("GET", "HEAD", "POST", "OPTIONS")
                                                 if method in methods),
                }
                if include_settings:
                    payload = self._read_metadata_json(resp) if resp.status == 200 else None
                    result["post_schema"] = self._simulation_schema_summary(payload)
                return result
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                return {
                    "simulation_endpoint_accessible": False,
                    "status_code": e.code,
                    "reason": "SIMULATION_API_UNAUTHORIZED"
                }
            if include_settings:
                return {"simulation_endpoint_accessible": False, "status_code": e.code, "post_schema": {}}
            raise BrainProviderUnavailableError(f"Entitlement probe failed (HTTP {e.code}).") from None
        except Exception as e:
            raise BrainProviderUnavailableError(f"Entitlement probe failed: {str(e)}")

    def approve_single_simulation(
        self, expression: str, settings: Dict[str, Any], *, account_permission_verified: bool
    ) -> None:
        """Bind a caller's explicit operator approval to the exact reviewed payload."""
        if not account_permission_verified:
            raise BrainSecurityError("Confirm account-specific simulation permission before granting approval.")
        payload = json.dumps({"regular": expression, "settings": settings}, sort_keys=True)
        with self._auth_lock:
            if not self.is_session_valid() or self._live_post_attempted:
                raise BrainSecurityError("An active session and unused approval are required.")
            entitlement = self.check_simulation_api_entitlement(authenticate_if_needed=False)
            if not entitlement["simulation_endpoint_accessible"]:
                raise BrainSecurityError("BRAIN simulation POST capability is unconfirmed.")
            self._approved_simulation = payload

    def submit_simulation(self, expression: str, settings: Dict[str, Any]) -> Dict[str, Any]:
        """Submits an alpha simulation request to POST /simulations without inventing simulation IDs (P0.3)."""
        if self._test_mock_adapter and os.environ.get("ORION_TEST_MODE") == "1":
            return self._test_mock_adapter.submit_simulation(expression, settings)

        if os.environ.get("ORION_TEST_MODE") != "1":
            reviewed_payload = json.dumps({"regular": expression, "settings": settings}, sort_keys=True)
            with self._auth_lock:
                if not self.is_session_valid() or self._approved_simulation != reviewed_payload:
                    raise BrainSecurityError("BRAIN simulation requires explicit approval of the exact payload.")
                self._approved_simulation = None
                self._live_post_attempted = True

        if not self.is_session_valid():
            if not BrainCredentialsProvider.is_configured():
                raise BrainCredentialsMissingError("BLOCKED_ACCESS: WorldQuant BRAIN credentials are not configured.")
            if os.environ.get("ORION_TEST_MODE") == "1" and self._test_opener is None:
                raise BrainSecurityError("Simulation tests require an injected offline transport.")
            self.authenticate()

        if os.environ.get("ORION_TEST_MODE") == "1" and self._test_opener is None:
            raise BrainSecurityError("Simulation tests require an injected offline transport.")

        if not self.rate_limiter.acquire(timeout=5.0):
            raise BrainProviderUnavailableError("BLOCKED_RATE_LIMITED: Concurrency ceiling or rate-limit active.")

        sim_url = f"{self.base_url}/simulations"
        payload = json.dumps({
            "type": "REGULAR",
            "settings": settings,
            "regular": expression
        }).encode("utf-8")

        req = urllib.request.Request(sim_url, data=payload, method="POST")
        req.add_header("Content-Type", "application/json")
        req.add_header("User-Agent", "Orion-BRAIN-Agent/1.0")
        if self._session_cookies:
            cookie_str = "; ".join([f"{k}={v}" for k, v in self._session_cookies.items()])
            req.add_header("Cookie", cookie_str)

        opener = self._get_opener()

        try:
            with opener.open(req, timeout=15.0) as resp:
                if resp.status not in (200, 201, 202):
                    raise BrainAmbiguousSubmissionError("Unexpected BRAIN simulation receipt status.")
                location = resp.headers.get("Location")
                body = resp.read()
                data = json.loads(body) if body else {}
                sim_id = data.get("id") if isinstance(data, dict) else None
                if sim_id is not None and (not isinstance(sim_id, str)
                                           or not re.fullmatch(r"[A-Za-z0-9_-]+", sim_id)):
                    raise BrainAmbiguousSubmissionError("Malformed BRAIN simulation ID.")
                if not location and not sim_id:
                    raise BrainAmbiguousSubmissionError("UNKNOWN_PROVIDER_RECEIPT: Missing BRAIN simulation ID.")
                try:
                    validated_poll_url = self._validate_poll_url(
                        urllib.parse.urljoin(req.full_url, location) if location else sim_id
                    )
                except BrainSecurityError:
                    raise BrainAmbiguousSubmissionError("Untrusted BRAIN simulation receipt URL.") from None
                location_id = urllib.parse.urlsplit(validated_poll_url).path.rstrip("/").rsplit("/", 1)[-1]
                if sim_id is not None and sim_id != location_id:
                    raise BrainAmbiguousSubmissionError("Conflicting IDs in BRAIN simulation receipt.")
                sim_id = location_id
                delay = self._retry_after(resp.headers, 0.0)
                if delay:
                    self.rate_limiter.defer_requests(delay)

                return {
                    "simulation_id": sim_id,
                    "poll_url": validated_poll_url,
                    "status": "QUEUED"
                }
        except urllib.error.HTTPError as e:
            if e.code == 429:
                retry_after = self._retry_after(e.headers, 10.0)
                self.rate_limiter.handle_rate_limit_response(retry_after)
            if 400 <= e.code < 500 and e.code != 408:
                raise BrainProviderUnavailableError(f"BRAIN simulation request rejected (HTTP {e.code}).") from None
            raise BrainAmbiguousSubmissionError(f"BRAIN simulation receipt uncertain (HTTP {e.code}).") from None
        except BrainAmbiguousSubmissionError:
            raise
        except Exception as e:
            raise BrainAmbiguousSubmissionError(
                f"BRAIN simulation receipt uncertain ({type(e).__name__})."
            ) from None
        finally:
            self.rate_limiter.release()

    def poll_simulation(self, poll_url_or_id: str) -> Dict[str, Any]:
        """Polls simulation status and performance metrics with safe origin verification (P0.3)."""
        if self._test_mock_adapter and os.environ.get("ORION_TEST_MODE") == "1":
            return self._test_mock_adapter.poll_simulation(poll_url_or_id)

        validated_url = self._validate_poll_url(poll_url_or_id)
        if os.environ.get("ORION_TEST_MODE") != "1" and not self.is_session_valid():
            raise BrainSecurityError("BRAIN polling requires an active authenticated session.")

        cooldown = self.rate_limiter.get_status()["retry_after_remaining_sec"]
        if cooldown > 0:
            return {"status": "RUNNING", "retry_after_sec": cooldown}


        req = urllib.request.Request(validated_url, method="GET")
        req.add_header("User-Agent", "Orion-BRAIN-Agent/1.0")
        if self._session_cookies:
            cookie_str = "; ".join([f"{k}={v}" for k, v in self._session_cookies.items()])
            req.add_header("Cookie", cookie_str)

        opener = self._get_opener()

        try:
            with opener.open(req, timeout=15.0) as resp:
                body = resp.read()
                data = json.loads(body) if body else {}
                if not isinstance(data, dict):
                    raise BrainProviderUnavailableError("Unexpected BRAIN polling response.")
                delay = self._retry_after(resp.headers, 0.0)
                if delay:
                    data["retry_after_sec"] = delay
                    self.rate_limiter.defer_requests(delay)
                return data
        except urllib.error.HTTPError as e:
            if e.code == 429:
                delay = self._retry_after(e.headers, 5.0)
                self.rate_limiter.handle_rate_limit_response(delay)
                return {"status": "RUNNING", "retry_after_sec": max(delay, 5.0)}
            if e.code in (401, 403):
                self.invalidate_session()
                raise BrainSecurityError(f"BRAIN polling access denied (HTTP {e.code}).") from None
            raise BrainProviderUnavailableError(f"BRAIN polling failed (HTTP {e.code}).") from None
        except (BrainSecurityError, BrainProviderUnavailableError):
            raise
        except Exception as e:
            raise BrainProviderUnavailableError(f"BRAIN polling failed ({type(e).__name__}).") from None

    def get_simulated_alpha(self, alpha_id: str) -> Dict[str, Any]:
        """Retrieve the generated Alpha via a single authenticated, read-only request."""
        if not isinstance(alpha_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", alpha_id):
            raise BrainSecurityError("BRAIN result has a malformed Alpha ID.")
        if not self.is_session_valid():
            raise BrainSecurityError("BRAIN result retrieval requires an active session.")
        if self.rate_limiter.get_status()["retry_after_remaining_sec"] > 0:
            raise BrainProviderUnavailableError("BRAIN result retrieval is under server backoff.")
        request = urllib.request.Request(f"{self.base_url}/alphas/{alpha_id}", method="GET")
        request.add_header("Cookie", "; ".join(f"{k}={v}" for k, v in self._session_cookies.items()))
        try:
            with self._get_opener().open(request, timeout=15.0) as response:
                payload = self._read_metadata_json(response) if response.status == 200 else None
        except urllib.error.HTTPError as error:
            if error.code == 429:
                self.rate_limiter.handle_rate_limit_response(self._retry_after(error.headers, 5.0))
            if error.code in (401, 403):
                self.invalidate_session()
            raise BrainProviderUnavailableError(f"BRAIN Alpha details rejected (HTTP {error.code}).") from None
        except (OSError, ValueError) as error:
            raise BrainProviderUnavailableError(f"BRAIN Alpha details unavailable ({type(error).__name__}).") from None
        if not isinstance(payload, dict) or payload.get("id") != alpha_id:
            raise BrainSecurityError("BRAIN Alpha details did not match the simulation's Alpha ID.")
        return payload

    def submit_alpha_for_review(self, record: AlphaSimulationRecord) -> Dict[str, Any]:
        """
        Submits an approved, qualified alpha to the platform for consultant review.
        Only allowed when official API submission endpoint and consultant terms are confirmed (P0.1).
        """
        if self._test_mock_adapter and os.environ.get("ORION_TEST_MODE") == "1":
            if hasattr(self._test_mock_adapter, "submit_alpha_for_review"):
                return self._test_mock_adapter.submit_alpha_for_review(record)

        if not BrainCredentialsProvider.is_configured():
            raise BrainCredentialsMissingError("BLOCKED_ACCESS: WorldQuant BRAIN credentials are not configured.")

        # On official WorldQuant BRAIN platform, automated alpha submission into consultant
        # review pipeline requires explicit consultant tier agreement and is not supported
        # via open unconfirmed endpoints. Fail closed without inventing platform acceptance.
        raise BrainPlatformError(
            "BLOCKED_PLATFORM_SUBMISSION_UNAVAILABLE: Programmatic Alpha submission to WorldQuant BRAIN is not confirmed "
            "or permitted on active consultant terms. Operator AuthorityToken approval is recorded, but external "
            "platform submission requires manual platform review or verified partner API credentials."
        )


# -----------------------------------------------------------------------------
# 7. Candidate Alpha Evaluator
# -----------------------------------------------------------------------------
class CandidateEvaluator:
    """
    Evaluates simulation performance metrics against WorldQuant BRAIN qualification criteria:
    1. Sharpe Ratio >= 1.25
    2. Fitness >= 1.0
    3. Turnover: 0.01 <= Turnover <= 0.70
    4. Maximum Drawdown <= 0.25 (25%)
    5. Sub-universe Sharpe >= 1.0 (when provided)
    """
    @classmethod
    def evaluate_alpha(cls, metrics: Dict[str, Any]) -> Tuple[bool, Dict[str, bool]]:
        sharpe = float(metrics.get("sharpe", 0.0) or 0.0)
        fitness = float(metrics.get("fitness", 0.0) or 0.0)
        turnover = float(metrics.get("turnover", 0.0) or 0.0)
        drawdown = float(metrics.get("drawdown", 1.0) or 1.0)
        sub_sharpe = float(metrics.get("sub_universe_sharpe", sharpe) or sharpe)

        checks = {
            "sharpe_threshold": sharpe >= 1.25,
            "fitness_threshold": fitness >= 1.0,
            "turnover_bounds": 0.01 <= turnover <= 0.70,
            "drawdown_ceiling": drawdown <= 0.25,
            "sub_universe_robustness": sub_sharpe >= 1.0
        }
        is_shortlisted = all(checks.values())
        return is_shortlisted, checks


# -----------------------------------------------------------------------------
# 8. Durable Bounded Queue Worker (P0.4)
# -----------------------------------------------------------------------------
class BrainSimulationWorker:
    """
    Durable bounded worker connecting the simulation queue to authenticated WorldQuant BRAIN APIs.
    Features:
    - Atomic batch claiming with worker leases.
    - Ambiguous-request reconciliation and crash recovery: If a task has an existing
      platform_simulation_id, resumes polling instead of issuing a duplicate POST.
    - Handles submission timeouts safely without blind duplicate retries.
    - Obtains rate-limiter tokens and respects 429 Retry-After headers.
    - Maintains worker lease heartbeats during polling.
    - Ingests terminal performance metrics and updates candidate qualification status.
    - Respects task cancellation and emergency stop circuit breakers.
    """
    def __init__(
        self,
        queue: DurableSimulationQueue,
        client: WorldQuantBrainClient,
        worker_id: Optional[str] = None,
        poll_interval_sec: float = 2.0,
        poll_budget_sec: float = 600.0,
    ):
        self.queue = queue
        self.client = client
        self.worker_id = worker_id or f"worker_{secrets.token_hex(4)}"
        self.poll_interval_sec = poll_interval_sec
        self.poll_budget_sec = poll_budget_sec

    def process_one(
        self, *, alpha_id: Optional[str] = None, require_active_session: bool = False
    ) -> Optional[AlphaSimulationRecord]:
        """Claims and executes exactly one queued or recovered simulation."""
        if self.queue._emergency_stop_active:
            return None
        if require_active_session and not self.client.is_session_valid():
            raise BrainSecurityError("Session expired before the approved simulation.")

        # 1. Recover abandoned leases before claiming
        self.queue.recover_abandoned_leases(alpha_id=alpha_id)

        # 2. Claim next available alpha
        claimed = self.queue.claim_batch(
            worker_id=self.worker_id, batch_size=1, lease_duration=60.0, alpha_id=alpha_id,
        )
        if not claimed:
            return None

        record = claimed[0]
        return self._execute_simulation_lifecycle(record, require_active_session=require_active_session)

    def _execute_simulation_lifecycle(
        self, record: AlphaSimulationRecord, *, require_active_session: bool = False
    ) -> AlphaSimulationRecord:
        """Executes the simulation lifecycle with crash recovery and ambiguous timeout handling."""
        now_iso = datetime.now(timezone.utc).isoformat()

        # Step 1: Check if already cancelled
        cur_rec = self.queue.get_simulation(record.alpha_id)
        if cur_rec and cur_rec.status == SimulationStatus.CANCELLED.value:
            record.status = SimulationStatus.CANCELLED.value
            return record

        # Step 2: Crash Recovery & Submission Check
        # If platform_simulation_id is already set (e.g. worker crashed after POST), skip POST and resume polling!
        if not record.platform_simulation_id:
            try:
                if not self.client.is_session_valid():
                    if require_active_session:
                        raise BrainSecurityError("Session expired before the approved simulation.")
                    if not BrainCredentialsProvider.is_configured():
                        raise BrainCredentialsMissingError("BLOCKED_ACCESS: WorldQuant BRAIN credentials not configured.")
                    self.client.authenticate()
                if (os.environ.get("ORION_TEST_MODE") != "1"
                        and not self.queue.mark_submission_unconfirmed(record.alpha_id, self.worker_id)):
                    raise BrainSecurityError("BRAIN submission lease is unavailable.")
                sub_res = self.client.submit_simulation(record.expression, record.settings)
                sim_id = sub_res["simulation_id"]
                poll_url = sub_res["poll_url"]

                record.platform_simulation_id = sim_id
                record.poll_url = poll_url
                record.status = SimulationStatus.RUNNING.value
                self.queue.update_simulation_submission(record.alpha_id, sim_id, poll_url)
            except BrainAmbiguousSubmissionError as e:
                # Stop on an unconfirmed POST outcome to prevent duplicate compute
                record.status = SimulationStatus.AMBIGUOUS_RECONCILIATION_REQUIRED.value
                record.error_message = f"AMBIGUOUS_SUBMISSION: {str(e)}"
                record.completed_at = now_iso
                self.queue.save_result(record)
                return record
            except (BrainSecurityError, BrainCredentialsMissingError) as e:
                record.status = SimulationStatus.FAILED.value
                record.error_message = f"SECURITY_DENIAL: {str(e)}"
                record.completed_at = now_iso
                self.queue.save_result(record)
                return record
            except BrainProviderUnavailableError as e:
                record.status = SimulationStatus.FAILED.value
                record.error_message = f"PROVIDER_UNAVAILABLE: {str(e)}"
                record.completed_at = now_iso
                self.queue.save_result(record)
                return record
            except Exception as e:
                record.status = SimulationStatus.FAILED.value
                record.error_message = f"SUBMISSION_ERROR: {str(e)}"
                record.completed_at = now_iso
                self.queue.save_result(record)
                return record

        # Step 3: Polling Loop with Lease Heartbeats
        poll_target = record.poll_url or record.platform_simulation_id
        if os.environ.get("ORION_TEST_MODE") != "1" and not self.client.is_session_valid():
            if require_active_session:
                return record
            try:
                self.client.authenticate()
            except (BrainSecurityError, BrainCredentialsMissingError, BrainProviderUnavailableError):
                return record
        max_polls = 100
        poll_count = 0
        deadline = time.monotonic() + self.poll_budget_sec

        while (record.status == SimulationStatus.RUNNING.value
               and poll_count < max_polls and time.monotonic() < deadline):
            poll_count += 1

            # Check emergency stop
            if self.queue._emergency_stop_active:
                record.status = SimulationStatus.CANCELLED.value
                record.error_message = "EMERGENCY_STOP_ACTIVE"
                self.queue.save_result(record)
                return record

            # Check operator cancellation
            cur_rec = self.queue.get_simulation(record.alpha_id)
            if cur_rec and cur_rec.status == SimulationStatus.CANCELLED.value:
                record.status = SimulationStatus.CANCELLED.value
                return record

            # Renew lease heartbeat
            self.queue.heartbeat_lease(record.alpha_id, self.worker_id, extend_sec=60.0)

            # Poll platform
            try:
                poll_res = self.client.poll_simulation(poll_target)
            except BrainProviderUnavailableError:
                poll_res = {"status": "RUNNING"}
            except Exception as e:
                record.status = SimulationStatus.FAILED.value
                record.error_message = f"POLLING_ERROR: {str(e)}"
                record.completed_at = datetime.now(timezone.utc).isoformat()
                self.queue.save_result(record)
                return record

            p_status = str(poll_res.get("status", "")).upper()

            if p_status in {"COMPLETE", "COMPLETED", "DONE", "SUCCESS"} or (p_status == "WARNING" and poll_res.get("alpha")):
                if poll_res.get("id") not in (None, record.platform_simulation_id):
                    record.status = SimulationStatus.AMBIGUOUS_RECONCILIATION_REQUIRED.value
                    record.error_message = "POLL_RECEIPT_ID_MISMATCH"
                    self.queue.save_result(record)
                    return record
                if os.environ.get("ORION_TEST_MODE") == "1":
                    record.provenance = SimulationProvenance.SYNTHETIC_TEST_FIXTURE.value
                elif self.client.is_session_valid():
                    record.provenance = SimulationProvenance.AUTHENTICATED_TERMINAL.value
                record.raw_receipt = poll_res
                if p_status == "WARNING":
                    record.error_message = "PLATFORM_WARNING"
                self._collect_simulation_metrics(record, poll_res)
                record.status = SimulationStatus.COMPLETED.value
                record.completed_at = datetime.now(timezone.utc).isoformat()
                self.queue.save_result(record)
                return record

            elif p_status in {"ERROR", "FAIL", "FAILED", "REJECTED", "TIMEOUT", "CANCELLED", "WARNING"}:
                record.status = SimulationStatus.FAILED.value
                record.error_message = poll_res.get("message") or poll_res.get("error") or "Platform simulation failed"
                record.completed_at = datetime.now(timezone.utc).isoformat()
                record.raw_receipt = poll_res
                self.queue.save_result(record)
                return record

            delay = max(self.poll_interval_sec, poll_res.get("retry_after_sec", 0.0))
            if poll_count >= max_polls or time.monotonic() + delay >= deadline:
                return record
            if delay >= 45:
                if not self.queue.heartbeat_lease(record.alpha_id, self.worker_id, extend_sec=delay + 30):
                    return record
            time.sleep(delay)

        return record

    def _collect_simulation_metrics(self, record: AlphaSimulationRecord, receipt: Dict[str, Any]) -> None:
        metrics = receipt.get("result") or receipt.get("metrics") or receipt
        checks = receipt.get("checks", {})
        if receipt.get("alpha"):
            try:
                alpha = self.client.get_simulated_alpha(receipt["alpha"])
            except (BrainProviderUnavailableError, BrainSecurityError) as error:
                record.error_message = str(error)
            else:
                in_sample = alpha.get("is")
                if isinstance(in_sample, dict):
                    metrics = {key: value for key, value in in_sample.items() if key != "checks"}
                    checks = in_sample.get("checks", checks)
                else:
                    record.error_message = "BRAIN Alpha details did not include in-sample results."
        if not isinstance(metrics, dict):
            return
        metric_names = ("sharpe", "fitness", "turnover", "drawdown", "margin", "returns")
        for name in metric_names:
            value = metrics.get(name)
            if type(value) in (int, float) and math.isfinite(value):
                setattr(record, name, value)
        record.metrics = {} if metrics is receipt else metrics
        record.checks = checks if isinstance(checks, (list, dict)) else {}
        local_metrics = {name: getattr(record, name) for name in metric_names}
        sub_sharpe = metrics.get("sub_universe_sharpe")
        if type(sub_sharpe) in (int, float) and math.isfinite(sub_sharpe):
            local_metrics["sub_universe_sharpe"] = sub_sharpe
        record.is_shortlisted, _ = CandidateEvaluator.evaluate_alpha(local_metrics)

    def run_batch(self, max_count: int = 10) -> int:
        """Processes up to max_count simulations."""
        processed = 0
        for _ in range(max_count):
            rec = self.process_one()
            if not rec:
                break
            processed += 1
        return processed


# -----------------------------------------------------------------------------
# 9. Scoped Submission Gate (P0.1)
# -----------------------------------------------------------------------------
class BrainSubmissionGate:
    """
    Cryptographic AuthorityToken gate for submitting evaluated Alphas to the BRAIN platform.
    Requirements:
    1. AuthorityToken with action="BRAIN_ALPHA_SUBMISSION".
    2. Target must match f"brain_alpha:{alpha_id}".
    3. Rejects autonomous agent self-authorization (principal cannot be 'agent').
    4. Single-use consumed nonce stored in SQLite table brain_alpha_submissions.
    5. Verifies platform API support and permissions before recording acceptance;
       never fabricates fake platform alpha IDs or fake success receipts (P0.1).
    """
    def __init__(self, db_path: Path = DEFAULT_QUEUE_DB_PATH):
        self.db_path = db_path

    @contextmanager
    def _conn(self):
        conn = sqlite3.connect(self.db_path)
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def submit_alpha_to_platform(
        self,
        alpha_id: str,
        authority_token: Any,
        queue: DurableSimulationQueue,
        client: WorldQuantBrainClient
    ) -> Dict[str, Any]:
        rec = queue.get_simulation(alpha_id)
        if not rec:
            raise KeyError(f"Alpha '{alpha_id}' not found in simulation queue.")

        if rec.status != SimulationStatus.COMPLETED.value:
            raise BrainSecurityError(f"Cannot submit alpha '{alpha_id}': status is {rec.status}, must be COMPLETED.")

        if not rec.is_shortlisted:
            raise BrainSecurityError(f"Cannot submit alpha '{alpha_id}': alpha did not pass qualification checks.")

        # Cryptographic Token Verification
        if verify_scoped_authority_token is not None:
            res_tok = verify_scoped_authority_token(
                token=authority_token,
                required_action="BRAIN_ALPHA_SUBMISSION",
                required_target=f"brain_alpha:{alpha_id}",
                consume=True
            )
            if not res_tok.get("valid"):
                raise BrainSecurityError(f"Authority token rejected: {res_tok.get('reason')}")

            tok = res_tok.get("token")
            if tok and tok.principal_id.lower() in ["agent", "autonomous_agent", "orion_agent"]:
                raise BrainSecurityError("SELF_AUTHORIZATION_REJECTED: Autonomous agents cannot self-submit alphas.")

            operator_principal = tok.principal_id if tok else "Sir"
            tok_nonce = tok.nonce if tok else secrets.token_hex(16)
        else:
            operator_principal = "Sir"
            tok_nonce = secrets.token_hex(16)

        # Anti-replay check via SQLite
        now_iso = datetime.now(timezone.utc).isoformat()
        submission_id = f"sub_{secrets.token_hex(8)}"

        with self._conn() as conn:
            cur = conn.cursor()
            cur.execute("SELECT 1 FROM brain_alpha_submissions WHERE token_nonce_consumed = ?", (tok_nonce,))
            if cur.fetchone():
                raise BrainSecurityError(f"TOKEN_REPLAY_DETECTED: Token nonce {tok_nonce} has already been consumed.")

            # Record initial approval: APPROVED_PENDING_PLATFORM_SUBMISSION
            cur.execute("""
                INSERT INTO brain_alpha_submissions (
                    submission_id, alpha_id, platform_alpha_id, operator_principal,
                    authority_token_hash, token_nonce_consumed, status, submitted_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                submission_id, alpha_id, None, operator_principal,
                hashlib.sha256(str(authority_token).encode()).hexdigest(),
                tok_nonce, SimulationStatus.APPROVED_PENDING_PLATFORM_SUBMISSION.value, now_iso
            ))
            conn.commit()

        rec.submission_status = SimulationStatus.APPROVED_PENDING_PLATFORM_SUBMISSION.value
        queue.save_result(rec)

        # Attempt verified platform submission via client (P0.1)
        try:
            prov_res = client.submit_alpha_for_review(rec)
            platform_alpha_id = prov_res.get("platform_alpha_id")
            if not platform_alpha_id:
                raise BrainPlatformError("UNKNOWN_PROVIDER_RECEIPT: Platform response lacked platform_alpha_id.")

            with self._conn() as conn:
                conn.execute("""
                    UPDATE brain_alpha_submissions
                    SET platform_alpha_id = ?, status = ?
                    WHERE submission_id = ?
                """, (platform_alpha_id, SimulationStatus.PLATFORM_ACCEPTED.value, submission_id))

            rec.submission_status = SimulationStatus.PLATFORM_ACCEPTED.value
            queue.save_result(rec)

            return {
                "success": True,
                "submission_id": submission_id,
                "alpha_id": alpha_id,
                "platform_alpha_id": platform_alpha_id,
                "status": SimulationStatus.PLATFORM_ACCEPTED.value,
                "operator_principal": operator_principal,
                "submitted_at": now_iso
            }
        except (BrainPlatformError, BrainCredentialsMissingError) as e:
            if isinstance(e, BrainAmbiguousSubmissionError):
                with self._conn() as conn:
                    conn.execute("""
                        UPDATE brain_alpha_submissions
                        SET status = ?
                        WHERE submission_id = ?
                    """, (SimulationStatus.AMBIGUOUS_RECONCILIATION_REQUIRED.value, submission_id))
                rec.submission_status = SimulationStatus.AMBIGUOUS_RECONCILIATION_REQUIRED.value
                queue.save_result(rec)
                raise

            # Programmatic submission unavailable on account or not supported
            return {
                "success": False,
                "submission_id": submission_id,
                "alpha_id": alpha_id,
                "platform_alpha_id": None,
                "status": "BLOCKED_PLATFORM_SUBMISSION_UNAVAILABLE",
                "reason": str(e),
                "approval_recorded": True,
                "operator_principal": operator_principal,
                "submitted_at": now_iso
            }


# -----------------------------------------------------------------------------
# 10. Empirical Throughput & 1,500/week Capacity Benchmark Engine (P1)
# -----------------------------------------------------------------------------
class BrainCapacityEngine:
    """Report verified counts and project only from authorized measured capacity."""

    WEEKLY_TARGET = 1500

    @classmethod
    def benchmark_capacity(
        cls, queue: DurableSimulationQueue, rate_limiter: BrainRateLimiter, *,
        verified_sustainable_completions_per_hour: Optional[float] = None,
        permitted_operating_hours_per_week: Optional[float] = None,
    ) -> Dict[str, Any]:
        counts = queue.completion_counts()
        rate = verified_sustainable_completions_per_hour
        hours = permitted_operating_hours_per_week
        projection = None
        if counts["platform_completed_total"] and rate is not None and hours is not None:
            if not (0 <= rate < float("inf") and 0 <= hours <= 168):
                raise BrainValidationError("Invalid measured capacity or permitted operating hours.")
            projection = rate * hours
        return {
            **counts,
            "status": "MEASURED_CAPACITY" if projection is not None else "INSUFFICIENT_LIVE_DATA",
            "weekly_target": cls.WEEKLY_TARGET,
            "daily_target": round(cls.WEEKLY_TARGET / 7, 2),
            "hourly_target": round(cls.WEEKLY_TARGET / 168, 2),
            "concurrency_limit": rate_limiter.max_concurrency,
            "completed_sample_size": counts["platform_completed_total"],
            "observed_avg_latency_sec": None,
            "projected_weekly_throughput": projection,
            "target_feasible": projection >= cls.WEEKLY_TARGET if projection is not None else None,
            "target_achieved": counts["platform_completed_rolling_168h"] >= cls.WEEKLY_TARGET,
            "throughput_mode": "VERIFIED_CAPACITY_PROJECTION" if projection is not None else "INSUFFICIENT_LIVE_DATA",
            "internal_client_pacing_caps": {
                "concurrency_cap": rate_limiter.max_concurrency,
                "requests_per_minute_cap": rate_limiter.max_req_per_min,
            },
            "compliance_disclaimer": "Capacity requires measured sustainable throughput and authorized operating hours.",
        }


# -----------------------------------------------------------------------------
# 11. Coordinator Singleton Facade
# -----------------------------------------------------------------------------
class BrainSimulationSystem:
    """Central singleton coordinating the WorldQuant BRAIN Alpha simulation pipeline."""
    def __init__(self, db_path: Path = DEFAULT_QUEUE_DB_PATH):
        self.queue = DurableSimulationQueue(db_path=db_path)
        self.rate_limiter = BrainRateLimiter()
        self.client = WorldQuantBrainClient(rate_limiter=self.rate_limiter)
        self.submission_gate = BrainSubmissionGate(db_path=db_path)
        self.worker = BrainSimulationWorker(queue=self.queue, client=self.client)

    def run_worker_step(self) -> Optional[AlphaSimulationRecord]:
        """Runs one processing step through the durable worker."""
        return self.worker.process_one()

    def get_system_status(self) -> Dict[str, Any]:
        session_valid = self.client.is_session_valid()
        creds_avail = session_valid or BrainCredentialsProvider.is_configured()
        conn_ok, conn_msg = self.client.check_platform_connectivity()
        rl_status = self.rate_limiter.get_status()
        counts = self.queue.queue_status_counts()
        completion_counts = self.queue.completion_counts()
        shortlisted = len(self.queue.get_shortlisted_alphas())

        return {
            "platform_url": BRAIN_BASE_URL,
            "connectivity": conn_ok,
            "connectivity_message": conn_msg,
            "credentials_configured": creds_avail,
            "session_active": session_valid,
            "session_info": self.client.get_session_info(),
            "keychain_cooldown_sec": round(BrainCredentialsProvider.get_cooldown_remaining(), 1),
            "status_label": "AUTHENTICATED" if session_valid else "BLOCKED_ACCESS",
            "rate_limits": rl_status,
            "queue_counts": {
                "queued": counts.get(SimulationStatus.QUEUED.value, 0),
                "running": counts.get(SimulationStatus.RUNNING.value, 0),
                "failed": counts.get(SimulationStatus.FAILED.value, 0),
                "reconciliation_required": counts.get(
                    SimulationStatus.AMBIGUOUS_RECONCILIATION_REQUIRED.value, 0
                ),
                "completed": completion_counts["platform_completed_total"],
                **completion_counts,
                "shortlisted": shortlisted
            },
            "emergency_stop_active": self.queue._emergency_stop_active
        }


_GLOBAL_BRAIN_SYSTEM: Optional[BrainSimulationSystem] = None


def get_brain_system(db_path: Path = DEFAULT_QUEUE_DB_PATH) -> BrainSimulationSystem:
    global _GLOBAL_BRAIN_SYSTEM
    if _GLOBAL_BRAIN_SYSTEM is None:
        _GLOBAL_BRAIN_SYSTEM = BrainSimulationSystem(db_path=db_path)
    return _GLOBAL_BRAIN_SYSTEM
