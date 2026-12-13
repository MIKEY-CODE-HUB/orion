#!/usr/bin/env python3
"""
ORION Permission Manager & Authorization Registry
Distinguishes between:
1. Technical Capability: Can ORION perform the operation?
2. Authorization: Has the user permitted ORION to perform it?
3. Operational Availability: Are required tools and services healthy?

Security Tiers:
- ROUTINE: Low-risk, permitted by default (telemetry, browsing, searching memory).
- SENSITIVE: Medium-risk, requires explicit grant or confirmation (downloads cleaning, app launch/quit).
- CRITICAL: High-risk, requires strong confirmation and local authentication (screen lock, email dispatch).
"""
import os
import sys
import json
import time
from datetime import datetime
from pathlib import Path
from dataclasses import dataclass, asdict, field
from typing import Dict, List, Optional, Tuple, Any

STATE_DIR = Path.home() / ".openjarvis/.state"
PERMISSIONS_FILE = STATE_DIR / "permissions.json"
FALLBACK_FILE = Path("/tmp/orion_permissions.json")

class PermissionTier:
    ROUTINE = "ROUTINE"
    SENSITIVE = "SENSITIVE"
    CRITICAL = "CRITICAL"

@dataclass
class PermissionRecord:
    scope: str
    tier: str
    description: str
    granted: bool
    granted_by: str = "Sir"
    granted_at: Optional[str] = None
    expires_at: Optional[str] = None
    revoked_at: Optional[str] = None
    revoked_by: Optional[str] = None

class PermissionManager:
    def __init__(self):
        self._permissions: Dict[str, PermissionRecord] = {}
        self._initialize_default_permissions()
        self.load()

    def _initialize_default_permissions(self):
        defaults = [
            # ROUTINE
            PermissionRecord("system.read", PermissionTier.ROUTINE, "Read hardware, battery, and process telemetry", True, granted_at=datetime.now().isoformat()),
            PermissionRecord("workspace.read", PermissionTier.ROUTINE, "Read code files and git logs in authorized projects", True, granted_at=datetime.now().isoformat()),
            PermissionRecord("memory.read_write", PermissionTier.ROUTINE, "Read and persist facts in SQLite memory", True, granted_at=datetime.now().isoformat()),
            PermissionRecord("media.playback", PermissionTier.ROUTINE, "Dispatch media play/pause keystrokes", True, granted_at=datetime.now().isoformat()),
            PermissionRecord("browser.open_url", PermissionTier.ROUTINE, "Open browser tabs and web searches", True, granted_at=datetime.now().isoformat()),
            
            PermissionRecord("quant.read", PermissionTier.ROUTINE, "Read local Alpha Harness status and shortlist", True, granted_at=datetime.now().isoformat()),

            # SENSITIVE
            PermissionRecord("quant.simulate", PermissionTier.SENSITIVE, "Launch quota-bounded Alpha Harness simulations", False),
            PermissionRecord("filesystem.downloads", PermissionTier.SENSITIVE, "Organize and clean files in ~/Downloads", True, granted_at=datetime.now().isoformat()),
            PermissionRecord("filesystem.write", PermissionTier.SENSITIVE, "Create research reports in ~/Documents and ~/Desktop", True, granted_at=datetime.now().isoformat()),
            PermissionRecord("macos.launch_app", PermissionTier.SENSITIVE, "Launch or quit desktop applications", True, granted_at=datetime.now().isoformat()),
            PermissionRecord("github.token", PermissionTier.SENSITIVE, "Access GitHub API on behalf of MIKEY-CODE-HUB", True, granted_at=datetime.now().isoformat()),

            # CRITICAL
            PermissionRecord("macos.screen_lock", PermissionTier.CRITICAL, "Lock macOS screen and sleep displays", True, granted_at=datetime.now().isoformat()),
            PermissionRecord("telegram.remote", PermissionTier.CRITICAL, "Execute commands remotely via Telegram", True, granted_at=datetime.now().isoformat()),
            PermissionRecord("system.email_dispatch", PermissionTier.CRITICAL, "Send outbound emails via Gmail SMTP", True, granted_at=datetime.now().isoformat()),
            PermissionRecord("system.shutdown", PermissionTier.CRITICAL, "Reboot or shut down the Mac", False, granted_at=None)
        ]
        for p in defaults:
            self._permissions[p.scope] = p

    def load(self):
        target = PERMISSIONS_FILE if PERMISSIONS_FILE.exists() else (FALLBACK_FILE if FALLBACK_FILE.exists() else None)
        if not target:
            return
        try:
            data = json.loads(target.read_text(encoding="utf-8"))
            for scope, d in data.items():
                if scope in self._permissions:
                    p = self._permissions[scope]
                    p.granted = d.get("granted", p.granted)
                    p.granted_by = d.get("granted_by", p.granted_by)
                    p.granted_at = d.get("granted_at", p.granted_at)
                    p.expires_at = d.get("expires_at", p.expires_at)
                    p.revoked_at = d.get("revoked_at", p.revoked_at)
                    p.revoked_by = d.get("revoked_by", p.revoked_by)
        except Exception:
            pass

    def save(self):
        data = {s: asdict(p) for s, p in self._permissions.items()}
        try:
            STATE_DIR.mkdir(parents=True, exist_ok=True)
            PERMISSIONS_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
        except (PermissionError, OSError):
            FALLBACK_FILE.parent.mkdir(parents=True, exist_ok=True)
            FALLBACK_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def is_authorized(self, scope: str, requested_tier: str = PermissionTier.ROUTINE) -> Tuple[bool, str]:
        """
        Check authorization for a scope.
        Returns: (is_allowed: bool, reason: str)
        """
        if scope not in self._permissions:
            # Unregistered scope requires explicit authorization
            return False, f"Permission scope '{scope}' is not registered in ORION Permission Registry."

        record = self._permissions[scope]

        # 1. Check if revoked
        if not record.granted:
            rev_by = record.revoked_by or "Sir"
            rev_at = record.revoked_at or "previously"
            return False, f"Permission for '{scope}' was explicitly revoked by {rev_by} at {rev_at}."

        # 2. Check if expired
        if record.expires_at:
            try:
                exp_dt = datetime.fromisoformat(record.expires_at)
                if datetime.now() > exp_dt:
                    record.granted = False
                    self.save()
                    return False, f"Permission for '{scope}' expired at {record.expires_at}."
            except Exception:
                pass

        return True, f"Permission granted under tier {record.tier}."

    def grant(self, scope: str, tier: str = PermissionTier.SENSITIVE, granted_by: str = "Sir", duration_seconds: Optional[int] = None) -> bool:
        """Grant or renew authorization for a scope."""
        now = datetime.now()
        exp_iso = None
        if duration_seconds:
            exp_iso = datetime.fromtimestamp(now.timestamp() + duration_seconds).isoformat()

        if scope in self._permissions:
            rec = self._permissions[scope]
            rec.granted = True
            rec.granted_by = granted_by
            rec.granted_at = now.isoformat()
            rec.expires_at = exp_iso
            rec.revoked_at = None
            rec.revoked_by = None
        else:
            self._permissions[scope] = PermissionRecord(
                scope=scope,
                tier=tier,
                description=f"Dynamic permission for {scope}",
                granted=True,
                granted_by=granted_by,
                granted_at=now.isoformat(),
                expires_at=exp_iso
            )
        self.save()
        return True

    def revoke(self, scope: str, revoked_by: str = "Sir") -> bool:
        """Immediately revoke authorization for a scope."""
        if scope not in self._permissions:
            return False
        rec = self._permissions[scope]
        rec.granted = False
        rec.revoked_by = revoked_by
        rec.revoked_at = datetime.now().isoformat()
        self.save()
        return True

    def get(self, scope: str) -> Optional[PermissionRecord]:
        return self._permissions.get(scope)

    def list(self) -> List[PermissionRecord]:
        return list(self._permissions.values())

    def export_summary(self) -> Dict[str, Any]:
        granted = [p for p in self._permissions.values() if p.granted]
        revoked = [p for p in self._permissions.values() if not p.granted]
        return {
            "total_registered": len(self._permissions),
            "granted_count": len(granted),
            "revoked_count": len(revoked),
            "permissions": [asdict(p) for p in self._permissions.values()]
        }

# Global Singleton Instance
permission_manager = PermissionManager()
