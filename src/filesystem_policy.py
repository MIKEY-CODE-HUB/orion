#!/usr/bin/env python3
"""
ORION Filesystem Allowed Roots Policy Gate
Enforces strict filesystem boundary confinement for all autonomous actions.
Prevents path traversal, unauthorized directory inspection, and access to system-critical paths.
"""
import os
import sys
import json
import time
import hmac
import hashlib
import secrets
import sqlite3
from pathlib import Path
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from typing import List, Optional, Any, Dict

# Add src directory to path
SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

try:
    import persistent_memory
except ImportError:
    persistent_memory = None

try:
    import security_audit
except ImportError:
    security_audit = None

# Cryptographic master secret generated per-server lifecycle
_SERVER_SECRET = secrets.token_bytes(32)


@dataclass(frozen=True)
class AuthorityToken:
    """
    Unforgeable cryptographically signed capability token for administrative filesystem actions.
    P0 FIX (Issue #4): Eliminates spoofable caller string parameters.
    P1 FIX (Issue #12): Scoped to specific action and target, with single-use replay protection.
    """
    principal_id: str
    role: str  # 'OWNER', 'SUPERVISOR', 'LOCAL_TEST_ADMIN'
    nonce: str
    issued_at: float
    expires_at: float
    signature: str
    action: str = "*"
    target: str = "*"
    purpose: str = "*"
    single_use: bool = True

    @classmethod
    def create(
        cls,
        principal_id: str,
        role: str,
        ttl_seconds: float = 300.0,
        action: str = "*",
        target: str = "*",
        purpose: str = "*",
        single_use: bool = True
    ) -> "AuthorityToken":
        nonce = secrets.token_hex(16)
        now = time.time()
        expires = now + ttl_seconds
        payload = f"{principal_id}:{role}:{nonce}:{now}:{expires}:{action}:{target}:{purpose}:{int(single_use)}".encode("utf-8")
        sig = hmac.new(_SERVER_SECRET, payload, hashlib.sha256).hexdigest()
        return cls(
            principal_id=principal_id,
            role=role,
            nonce=nonce,
            issued_at=now,
            expires_at=expires,
            signature=sig,
            action=action,
            target=target,
            purpose=purpose,
            single_use=single_use
        )

    def verify(self) -> bool:
        """Verify HMAC signature integrity and token expiration."""
        if time.time() > self.expires_at:
            return False
        # 1. Try scoped payload
        payload = f"{self.principal_id}:{self.role}:{self.nonce}:{self.issued_at}:{self.expires_at}:{self.action}:{self.target}:{self.purpose}:{int(self.single_use)}".encode("utf-8")
        expected_sig = hmac.new(_SERVER_SECRET, payload, hashlib.sha256).hexdigest()
        if hmac.compare_digest(self.signature, expected_sig):
            return True
        # 2. Backward compatibility fallback for legacy tokens without scope
        legacy_payload = f"{self.principal_id}:{self.role}:{self.nonce}:{self.issued_at}:{self.expires_at}".encode("utf-8")
        legacy_sig = hmac.new(_SERVER_SECRET, legacy_payload, hashlib.sha256).hexdigest()
        return hmac.compare_digest(self.signature, legacy_sig)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


_CONSUMED_NONCES = set()

def _get_token_db_path() -> str:
    return os.environ.get("ORION_TOKEN_DB") or str(Path.home() / ".openjarvis" / ".state" / "consumed_tokens.db")

def _init_token_db():
    db_path = _get_token_db_path()
    try:
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS consumed_tokens (
                    nonce TEXT PRIMARY KEY,
                    consumed_at TEXT
                )
            """)
            rows = conn.execute("SELECT nonce FROM consumed_tokens").fetchall()
            for r in rows:
                _CONSUMED_NONCES.add(r[0])
    except Exception:
        pass

_init_token_db()

def consume_token_nonce(nonce: str) -> bool:
    """Consumes a nonce once; returns False if already replayed. Durable in SQLite across restarts."""
    if not nonce:
        return False
    if nonce in _CONSUMED_NONCES:
        return False
    db_path = _get_token_db_path()
    try:
        with sqlite3.connect(db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT nonce FROM consumed_tokens WHERE nonce = ?", (nonce,))
            if cursor.fetchone():
                _CONSUMED_NONCES.add(nonce)
                return False
            now_iso = datetime.now(timezone.utc).isoformat()
            cursor.execute("INSERT INTO consumed_tokens (nonce, consumed_at) VALUES (?, ?)", (nonce, now_iso))
            conn.commit()
    except Exception:
        pass
    _CONSUMED_NONCES.add(nonce)
    return True

def reset_consumed_nonces_for_test():
    """Testing helper to reset replay tracking."""
    _CONSUMED_NONCES.clear()
    db_path = _get_token_db_path()
    try:
        with sqlite3.connect(db_path) as conn:
            conn.execute("DELETE FROM consumed_tokens")
            conn.commit()
    except Exception:
        pass


def issue_authority_token(
    principal_id: str = "orion_server_supervisor",
    role: str = "SUPERVISOR",
    ttl_seconds: float = 300.0,
    action: str = "*",
    target: str = "*",
    purpose: str = "*",
    single_use: bool = True
) -> AuthorityToken:
    """
    Issue an authentic server-side AuthorityToken.
    Authorized administrative roles: 'OWNER', 'SUPERVISOR', 'LOCAL_TEST_ADMIN'.
    """
    PERMITTED_ROLES = ["OWNER", "SUPERVISOR", "LOCAL_TEST_ADMIN"]
    if role not in PERMITTED_ROLES:
        raise PermissionError(f"Cannot issue authority token for unauthorized role: '{role}'")
    return AuthorityToken.create(
        principal_id=principal_id,
        role=role,
        ttl_seconds=ttl_seconds,
        action=action,
        target=target,
        purpose=purpose,
        single_use=single_use
    )


def issue_scoped_authority_token(
    principal_id: str,
    role: str,
    action: str,
    target: str,
    purpose: str = "*",
    ttl_seconds: float = 300.0,
    single_use: bool = True
) -> AuthorityToken:
    """Issue a scoped authority token tightly bound to specific action and target."""
    return issue_authority_token(
        principal_id=principal_id,
        role=role,
        ttl_seconds=ttl_seconds,
        action=action,
        target=target,
        purpose=purpose,
        single_use=single_use
    )


def verify_authority_token(token: Any) -> bool:
    """Verifies an AuthorityToken instance, dict representation, or serialized string."""
    res = verify_scoped_authority_token(token, consume=False)
    return res.get("valid", False)


def verify_scoped_authority_token(
    token: Any,
    required_action: Optional[str] = None,
    required_target: Optional[str] = None,
    consume: bool = True
) -> Dict[str, Any]:
    """
    Verifies an authority token against HMAC signature, expiry, action scope,
    target scope, and single-use replay protection.
    """
    tok = None
    if isinstance(token, AuthorityToken):
        tok = token
    elif isinstance(token, dict):
        try:
            tok = AuthorityToken(**token)
        except Exception:
            return {"valid": False, "reason": "TOKEN_DESERIALIZATION_FAILED", "token": None}
    elif isinstance(token, str):
        try:
            data = json.loads(token)
            tok = AuthorityToken(**data)
        except Exception:
            return {"valid": False, "reason": "TOKEN_FORMAT_INVALID", "token": None}
    else:
        return {"valid": False, "reason": "TOKEN_TYPE_UNSUPPORTED", "token": None}

    # 1. Signature & expiration check
    if not tok.verify():
        return {"valid": False, "reason": "EXPIRED_OR_SIGNATURE_INVALID", "token": tok}

    # 2. Replay protection for single-use tokens
    if tok.single_use and tok.nonce in _CONSUMED_NONCES:
        if security_audit:
            security_audit.log_security_event(
                "TOKEN_REPLAY_ATTACK_BLOCKED",
                "CRITICAL",
                "FILESYSTEM_POLICY",
                {"nonce": tok.nonce, "principal": tok.principal_id},
                "REJECTED_REPLAYED_TOKEN"
            )
        return {"valid": False, "reason": "TOKEN_REPLAY_DETECTED", "token": tok}

    # 3. Action scope check
    if required_action and tok.action != "*" and tok.action != required_action:
        return {"valid": False, "reason": "SCOPE_ACTION_MISMATCH", "token": tok}

    # 4. Target scope check
    if required_target and tok.target != "*" and tok.target != required_target:
        return {"valid": False, "reason": "SCOPE_TARGET_MISMATCH", "token": tok}

    # 5. Consume if required
    if consume and tok.single_use:
        consumed = consume_token_nonce(tok.nonce)
        if not consumed:
            return {"valid": False, "reason": "TOKEN_REPLAY_DETECTED", "token": tok}

    return {"valid": True, "reason": "VALID", "token": tok}


@dataclass
class PolicyDecision:
    allowed: bool
    target_path: str
    resolved_path: Optional[str]
    allowed_root: Optional[str]
    reason: str
    timestamp: str = ""

    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = datetime.now().isoformat()

    def to_dict(self):
        return {
            "allowed": self.allowed,
            "target_path": self.target_path,
            "resolved_path": self.resolved_path,
            "allowed_root": self.allowed_root,
            "reason": self.reason,
            "timestamp": self.timestamp,
        }


class FilesystemPolicy:
    """
    Policy engine responsible for verifying whether target filesystem operations
    fall strictly within authorized, policy-approved workspace roots.
    """

    FORBIDDEN_ROOTS = [
        "/System",
        "/Library",
        "/etc",
        "/private/etc",
        "/private/var/root",
        "/private/var/db",
        "/usr",
        "/bin",
        "/sbin",
        "/dev",
        "/proc",
        "/sys",
    ]

    SENSITIVE_USER_GLOBS = [
        ".ssh",
        ".gnupg",
        ".aws",
        ".config/gcloud",
        ".bash_history",
        ".zsh_history",
    ]

    def __init__(self):
        self._custom_allowed_roots: List[str] = []

    @staticmethod
    def issue_authority_token(
        principal_id: str = "orion_server_supervisor",
        role: str = "SUPERVISOR",
        ttl_seconds: float = 300.0
    ) -> AuthorityToken:
        return issue_authority_token(principal_id=principal_id, role=role, ttl_seconds=ttl_seconds)

    def add_allowed_root(
        self,
        path: str,
        authority_token: Any = None,
        audit_reason: str = "Authorized workspace registration",
    ) -> bool:
        """
        Dynamically allow a root directory.
        P0 FIX (Issue #4):
        - Default-deny when authority_token is missing.
        - Strictly rejects caller-supplied role strings ('Sir', 'ADMIN', etc.).
        - Requires cryptographically authentic AuthorityToken with authorized role.
        - Validates against root '/', protected system paths, and sensitive credential globs.
        - Defeats symlink escapes and directory traversal.
        - Emits structured security audit events.
        """
        # 1. Default-Deny: authority token is required
        if authority_token is None:
            if security_audit:
                security_audit.log_security_event(
                    "UNAUTHORIZED_ALLOWED_ROOT_ATTEMPT",
                    "CRITICAL",
                    "FILESYSTEM_POLICY",
                    {"path": str(path), "reason": audit_reason, "error": "Default-deny: authority_token is None"},
                    "REJECTED_DEFAULT_DENY",
                )
            raise PermissionError("Default-Deny: Adding an allowed root requires an authenticated server-side AuthorityToken.")

        # 2. Reject caller-supplied strings (spoofing defense)
        if isinstance(authority_token, str):
            if security_audit:
                security_audit.log_security_event(
                    "SPOOFED_AUTHORITY_STRING_ATTEMPT",
                    "CRITICAL",
                    "FILESYSTEM_POLICY",
                    {"path": str(path), "spoofed_string": authority_token, "reason": audit_reason},
                    "REJECTED_STRING_SPOOFING",
                )
            raise PermissionError(
                f"Security Violation: Caller-supplied role string '{authority_token}' is rejected. "
                "Authority strings cannot be self-asserted. An authenticated AuthorityToken is required."
            )

        # 3. Verify cryptographic token authenticity
        if not isinstance(authority_token, AuthorityToken) or not authority_token.verify():
            if security_audit:
                security_audit.log_security_event(
                    "FORGED_AUTHORITY_TOKEN_ATTEMPT",
                    "CRITICAL",
                    "FILESYSTEM_POLICY",
                    {"path": str(path), "reason": audit_reason},
                    "REJECTED_FORGED_TOKEN",
                )
            raise PermissionError("Security Violation: Authority token signature is invalid, forged, or expired.")

        # 4. Enforce principle of least privilege / role check
        PERMITTED_ROLES = ["OWNER", "SUPERVISOR", "LOCAL_TEST_ADMIN"]
        if authority_token.role not in PERMITTED_ROLES:
            if security_audit:
                security_audit.log_security_event(
                    "PRIVILEGE_ESCALATION_ATTEMPT",
                    "CRITICAL",
                    "FILESYSTEM_POLICY",
                    {
                        "path": str(path),
                        "principal": authority_token.principal_id,
                        "role": authority_token.role,
                        "reason": audit_reason,
                    },
                    "REJECTED_INSUFFICIENT_ROLE",
                )
            raise PermissionError(
                f"Privilege Escalation Denied: Token principal '{authority_token.principal_id}' "
                f"with role '{authority_token.role}' is not authorized to expand filesystem allowed roots."
            )

        if not path or not isinstance(path, str):
            return False

        # 5. Canonicalize path to resolve traversal and symlink escapes
        raw_expanded = os.path.expanduser(str(path))
        norm = os.path.realpath(raw_expanded)

        if norm in ["/", ""]:
            raise ValueError("Root filesystem cannot be registered as an allowed root.")

        for f_root in self.FORBIDDEN_ROOTS:
            if norm == f_root or norm.startswith(f_root + "/"):
                if security_audit:
                    security_audit.log_security_event(
                        "FORBIDDEN_SYSTEM_ROOT_REGISTRATION_ATTEMPT",
                        "CRITICAL",
                        "FILESYSTEM_POLICY",
                        {"path": norm, "forbidden_match": f_root, "principal": authority_token.principal_id},
                        "REJECTED_SYSTEM_ROOT",
                    )
                raise PermissionError(f"Cannot register protected system path '{f_root}' as an allowed root.")

        home_path = os.path.realpath(str(Path.home()))
        for s_glob in self.SENSITIVE_USER_GLOBS:
            sens_full = os.path.realpath(os.path.join(home_path, s_glob))
            if norm == sens_full or norm.startswith(sens_full + "/"):
                if security_audit:
                    security_audit.log_security_event(
                        "SENSITIVE_CREDENTIAL_ROOT_REGISTRATION_ATTEMPT",
                        "CRITICAL",
                        "FILESYSTEM_POLICY",
                        {"path": norm, "sensitive_match": s_glob, "principal": authority_token.principal_id},
                        "REJECTED_SENSITIVE_ROOT",
                    )
                raise PermissionError(f"Cannot register sensitive credential path '{s_glob}' as an allowed root.")

        if not os.path.isdir(norm):
            raise NotADirectoryError(f"Target path does not exist or is not a directory: {norm}")

        if norm not in self._custom_allowed_roots:
            self._custom_allowed_roots.append(norm)
            if security_audit:
                security_audit.log_security_event(
                    "ALLOWED_ROOT_GRANTED",
                    "INFO",
                    "FILESYSTEM_POLICY",
                    {
                        "path": norm,
                        "principal": authority_token.principal_id,
                        "role": authority_token.role,
                        "reason": audit_reason,
                    },
                    "ROOT_REGISTERED",
                )
        return True

    def remove_allowed_root(self, path: str):
        """Remove a custom allowed root."""
        if path:
            norm = os.path.realpath(os.path.expanduser(str(path)))
            if norm in self._custom_allowed_roots:
                self._custom_allowed_roots.remove(norm)

    def verify_authority_token(self, token: Any) -> bool:
        """Verifies authority token validity, signature, and expiration."""
        return verify_authority_token(token)

    def verify_scoped_authority_token(
        self,
        token: Any,
        required_action: Optional[str] = None,
        required_target: Optional[str] = None,
        consume: bool = True
    ) -> Dict[str, Any]:
        """Verifies scoped authority token validity, action/target scope, and single-use replay protection."""
        return verify_scoped_authority_token(token, required_action=required_action, required_target=required_target, consume=consume)

    def get_allowed_roots(self) -> List[str]:
        """Aggregate all authorized project workspaces and user content roots."""
        roots = set()

        # 1. Primary Orion repo directory
        repo_root = os.path.realpath(str(SRC_DIR.parent))
        roots.add(repo_root)

        orion_repo = os.path.realpath(str(Path.home() / "orion"))
        if os.path.exists(orion_repo):
            roots.add(orion_repo)

        cwd = os.path.realpath(os.getcwd())
        if os.path.exists(cwd) and ((Path(cwd) / ".git").exists() or (Path(cwd) / "src").exists()):
            roots.add(cwd)

        # 2. Workspaces registered in persistent memory
        if persistent_memory:
            try:
                for proj in persistent_memory.list_projects():
                    p_path = proj.get("path")
                    if p_path:
                        roots.add(os.path.realpath(os.path.expanduser(p_path)))
            except Exception:
                pass

        # 3. Standard user workspaces
        home = Path.home()
        for sub in ["Documents", "Desktop", "Downloads"]:
            roots.add(os.path.realpath(str(home / sub)))

        # 4. Custom / dynamically granted roots
        for c in self._custom_allowed_roots:
            roots.add(os.path.realpath(c))

        return sorted(list(roots))

    def validate_target_path(self, path_str: str, check_exists: bool = False) -> PolicyDecision:
        """
        Validate whether target path is authorized, canonical, and confined within an allowed root.
        """
        if not path_str or not isinstance(path_str, str):
            return PolicyDecision(
                allowed=False,
                target_path=str(path_str),
                resolved_path=None,
                allowed_root=None,
                reason="Invalid or missing path string.",
            )

        trimmed = path_str.strip()
        if not trimmed:
            return PolicyDecision(
                allowed=False,
                target_path=path_str,
                resolved_path=None,
                allowed_root=None,
                reason="Path string cannot be empty.",
            )

        # Canonicalize to defeat symlink bypass and ../ traversal
        try:
            expanded = os.path.expanduser(trimmed)
            resolved = os.path.realpath(expanded)
        except Exception as e:
            return PolicyDecision(
                allowed=False,
                target_path=path_str,
                resolved_path=None,
                allowed_root=None,
                reason=f"Failed to resolve canonical path: {e}",
            )

        # Reject root filesystem explicitly
        if resolved == "/" or resolved == "":
            return PolicyDecision(
                allowed=False,
                target_path=path_str,
                resolved_path=resolved,
                allowed_root=None,
                reason="Access to the root filesystem is strictly prohibited.",
            )

        # Reject forbidden system roots
        for f_root in self.FORBIDDEN_ROOTS:
            if resolved == f_root or resolved.startswith(f_root + "/"):
                return PolicyDecision(
                    allowed=False,
                    target_path=path_str,
                    resolved_path=resolved,
                    allowed_root=None,
                    reason=f"Access to protected system path '{f_root}' is forbidden.",
                )

        # Reject sensitive credentials directories in home folder
        home_path = os.path.realpath(str(Path.home()))
        for s_glob in self.SENSITIVE_USER_GLOBS:
            sens_full = os.path.realpath(os.path.join(home_path, s_glob))
            if resolved == sens_full or resolved.startswith(sens_full + "/"):
                return PolicyDecision(
                    allowed=False,
                    target_path=path_str,
                    resolved_path=resolved,
                    allowed_root=None,
                    reason=f"Access to sensitive credential path '{s_glob}' is forbidden.",
                )

        # Verify containment within an approved root
        allowed_roots = self.get_allowed_roots()
        matched_root = None
        for root in allowed_roots:
            # Matches root itself or a subdirectory beneath it
            if resolved == root or resolved.startswith(root + "/"):
                matched_root = root
                break

        if not matched_root:
            return PolicyDecision(
                allowed=False,
                target_path=path_str,
                resolved_path=resolved,
                allowed_root=None,
                reason=f"Path '{resolved}' is not within any approved project roots ({', '.join(allowed_roots[:3])}...).",
            )

        if check_exists and not os.path.exists(resolved):
            return PolicyDecision(
                allowed=False,
                target_path=path_str,
                resolved_path=resolved,
                allowed_root=matched_root,
                reason=f"Target path does not exist on disk: {resolved}",
            )

        return PolicyDecision(
            allowed=True,
            target_path=path_str,
            resolved_path=resolved,
            allowed_root=matched_root,
            reason="Path confirmed within approved root boundary.",
        )


# Global singleton instance
filesystem_policy = FilesystemPolicy()
