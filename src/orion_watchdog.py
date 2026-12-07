#!/usr/bin/env python3
"""
ORION Self-Healing Watchdog & Crash Supervisor
Continuously monitors all Project Orion daemons and automatically
recovers failed local services with incident logging.
"""
import os
import sys
import time
import subprocess
from datetime import datetime
from pathlib import Path

# Add scripts directory to path
sys.path.insert(0, str(Path(__file__).parent))
from singleton import ensure_single_instance
import security_audit

lock = ensure_single_instance("orion_watchdog")

CHECK_INTERVAL = 15  # seconds
DAEMONS = {
    "security_guardian": {
        "pattern": "/Users/mikey/.openjarvis/scripts/security_guardian",
        "restart_cmd": ["launchctl", "load", os.path.expanduser("~/Library/LaunchAgents/com.openjarvis.guardian.plist")]
    },
    "orion_dashboard": {
        "pattern": "orion_dashboard.py",
        "restart_cmd": ["launchctl", "load", os.path.expanduser("~/Library/LaunchAgents/com.openjarvis.dashboard.plist")]
    }
}

_FAILURES = {}


def is_process_running(pattern):
    try:
        p = subprocess.run(["pgrep", "-f", pattern], capture_output=True, text=True, timeout=5)
        return p.returncode == 0
    except Exception:
        return False

def check_and_heal():
    for name, conf in DAEMONS.items():
        if not is_process_running(conf["pattern"]):
            _FAILURES[name] = _FAILURES.get(name, 0) + 1

            print(f"[{datetime.now().strftime('%H:%M:%S')}] [WATCHDOG] Failure detected: '{name}' is down (attempt {_FAILURES[name]})! Initiating self-healing...", flush=True)
            security_audit.log_security_event(
                "WATCHDOG_HEALING", "WARNING", "ORION_SUPERVISOR",
                {"service": name, "action": "AUTO_RESTART", "fail_count": _FAILURES[name]},
                f"Service {name} crashed and was revived by Watchdog"
            )
            try:
                subprocess.run(conf["restart_cmd"], check=False)
            except Exception as e:
                print(f"[WATCHDOG] Failed to revive {name}: {e}", flush=True)

        elif _FAILURES.pop(name, 0):
            print(f"[{datetime.now().strftime('%H:%M:%S')}] [WATCHDOG] Service '{name}' is now healthy.", flush=True)

def main():
    print(f"[{datetime.now().strftime('%H:%M:%S')}] ORION Self-Healing Watchdog active and supervising...", flush=True)
    while True:
        try:
            check_and_heal()
        except Exception as e:
            print(f"[WATCHDOG ERROR] {e}", flush=True)
        time.sleep(CHECK_INTERVAL)

if __name__ == "__main__":
    main()
