#!/usr/bin/env python3
"""
ORION Filesystem Allowed Roots Policy Gate
Enforces strict filesystem boundary confinement for all autonomous actions.
Prevents path traversal, unauthorized directory inspection, and access to system-critical paths.
"""
import os
import sys
from pathlib import Path
from dataclasses import dataclass
from datetime import datetime
from typing import List, Optional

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

    def add_allowed_root(
        self,
        path: str,
        caller_authority: str = "Sir",
        audit_reason: str = "Authorized workspace registration",
    ) -> bool:
        """
        Dynamically allow a root directory.
        P0 FIX: Guarded by caller authority, validated against forbidden system/secret roots,
        must exist on disk as a directory, and emits an immutable security audit event.
        """
        AUTHORIZED_CALLERS = ["Sir", "ADMIN", "SUPERVISOR", "LOCAL_TEST"]
        if caller_authority not in AUTHORIZED_CALLERS:
            if security_audit:
                security_audit.log_security_event(
                    "UNAUTHORIZED_ALLOWED_ROOT_ATTEMPT",
                    "WARNING",
                    "FILESYSTEM_POLICY",
                    {"path": str(path), "caller": caller_authority, "reason": audit_reason},
                    "REJECTED_UNAUTHORIZED_CALLER",
                )
            raise PermissionError(f"Caller '{caller_authority}' is not authorized to expand filesystem allowed roots.")

        if not path or not isinstance(path, str):
            return False

        norm = os.path.realpath(os.path.expanduser(str(path)))

        if norm in ["/", ""]:
            raise ValueError("Root filesystem cannot be registered as an allowed root.")

        for f_root in self.FORBIDDEN_ROOTS:
            if norm == f_root or norm.startswith(f_root + "/"):
                if security_audit:
                    security_audit.log_security_event(
                        "FORBIDDEN_SYSTEM_ROOT_REGISTRATION_ATTEMPT",
                        "CRITICAL",
                        "FILESYSTEM_POLICY",
                        {"path": norm, "forbidden_match": f_root, "caller": caller_authority},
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
                        {"path": norm, "sensitive_match": s_glob, "caller": caller_authority},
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
                    {"path": norm, "caller": caller_authority, "reason": audit_reason},
                    "ROOT_REGISTERED",
                )
        return True

    def remove_allowed_root(self, path: str):
        """Remove a custom allowed root."""
        if path:
            norm = os.path.realpath(os.path.expanduser(str(path)))
            if norm in self._custom_allowed_roots:
                self._custom_allowed_roots.remove(norm)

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
