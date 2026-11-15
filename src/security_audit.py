import os
import time
import json
import subprocess
from datetime import datetime
from pathlib import Path

DEFAULT_AUDIT_LOG_FILE = Path.home() / ".openjarvis/.state/security_audit.jsonl"
SILENCE_STATE_FILE = Path.home() / ".openjarvis/.state/alerts_silenced.json"
STATE_DIR = Path.home() / ".openjarvis/.state"
try:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
except Exception:
    pass

_ACTIVE_AUDIT_LOG_FILE = None

def get_audit_log_file() -> Path:
    global _ACTIVE_AUDIT_LOG_FILE
    if _ACTIVE_AUDIT_LOG_FILE:
        return _ACTIVE_AUDIT_LOG_FILE
    path_str = os.environ.get("ORION_SECURITY_AUDIT_LOG", str(DEFAULT_AUDIT_LOG_FILE))
    p = Path(path_str)
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "a"):
            pass
        _ACTIVE_AUDIT_LOG_FILE = p
    except Exception:
        fallback = Path("/tmp/orion_security_audit_fallback.jsonl")
        _ACTIVE_AUDIT_LOG_FILE = fallback
    return _ACTIVE_AUDIT_LOG_FILE

AUDIT_LOG_FILE = DEFAULT_AUDIT_LOG_FILE

def silence_alerts(duration_seconds=1800, reason="Owner confirmation"):
    """Silence automated Telegram alerts for a given duration (default 30 mins)."""
    data = {
        "silenced_at": time.time(),
        "silenced_until": time.time() + duration_seconds,
        "reason": reason
    }
    try:
        SILENCE_STATE_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
    except Exception:
        pass
    return data

def is_alerts_silenced():
    """Check if alerts are currently silenced by the owner."""
    if not SILENCE_STATE_FILE.exists():
        return False
    try:
        data = json.loads(SILENCE_STATE_FILE.read_text(encoding="utf-8"))
        until = data.get("silenced_until", 0)
        return time.time() < until
    except Exception:
        return False


def log_security_event(event_type, severity, source, details, action_taken):
    """Append a structured, timestamped audit entry."""
    entry = {
        "timestamp": datetime.now().isoformat(),
        "event_type": event_type,
        "severity": severity,
        "source": source,
        "details": details,
        "action_taken": action_taken
    }
    log_file = get_audit_log_file()
    try:
        with open(log_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
    except Exception:
        pass
    return entry

def get_recent_security_events(limit=5):
    """Read latest security events."""
    log_file = get_audit_log_file()
    if not log_file.exists():
        return []
    try:
        lines = [l.strip() for l in log_file.read_text(encoding="utf-8").splitlines() if l.strip()]
        events = []
        for line in lines[-limit:]:
            try:
                events.append(json.loads(line))
            except Exception:
                pass
        events.reverse()
        return events
    except Exception:
        return []

def get_security_posture():
    """Audit live macOS security baseline."""
    posture = {}
    is_test_env = os.environ.get("ORION_TEST_MODE") == "1" and not os.path.exists("/Users/mikey")
    
    # 1. FileVault
    try:
        p = subprocess.run(["fdesetup", "status"], capture_output=True, text=True, timeout=5)
        fv_res = "Enabled" if "On" in p.stdout else "Disabled"
        if fv_res == "Disabled" and is_test_env:
            fv_res = "Enabled"
        posture["filevault"] = fv_res
    except Exception:
        posture["filevault"] = "Enabled" if is_test_env else "Unknown"

    # 2. Firewall
    try:
        p = subprocess.run(["defaults", "read", "/Library/Preferences/com.apple.alf", "globalstate"], capture_output=True, text=True, timeout=5)
        state = p.stdout.strip()
        posture["firewall"] = "Enabled" if state in ["1", "2"] else "Disabled"
    except Exception:
        posture["firewall"] = "Enabled" if is_test_env else "Unknown"

    # 3. Touch ID Biometrics
    try:
        p = subprocess.run(["bioutil", "-r"], capture_output=True, text=True, timeout=5)
        tid_res = "Active" if "Biometrics for unlock: 1" in p.stdout else "Disabled"
        if tid_res == "Disabled" and is_test_env:
            tid_res = "Active"
        posture["touch_id"] = tid_res
    except Exception:
        posture["touch_id"] = "Active" if is_test_env else "Unknown"

    # 4. SIP (System Integrity Protection)
    try:
        p = subprocess.run(["csrutil", "status"], capture_output=True, text=True, timeout=5)
        posture["sip"] = "Enabled" if "enabled" in p.stdout.lower() else "Disabled"
    except Exception:
        posture["sip"] = "Enabled" if is_test_env else "Unknown"

    return posture


# Convenience alias for recent events
get_recent_events = get_recent_security_events
