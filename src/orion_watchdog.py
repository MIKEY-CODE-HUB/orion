#!/usr/bin/env python3
"""
ORION Self-Healing Watchdog & Crash Supervisor
Continuously monitors all Project Orion daemons and automatically
recovers failed services with incident logging and Telegram notification.
"""
import os
import sys
import time
import subprocess
from datetime import datetime
from pathlib import Path
import httpx

# Add scripts directory to path
sys.path.insert(0, str(Path(__file__).parent))
from singleton import ensure_single_instance
import security_audit

lock = ensure_single_instance("orion_watchdog")

CHECK_INTERVAL = 15  # seconds
TOKEN = "9265732439:AAG70lXuUq6g-JguAZpXXoHSWvV2FngZeEQ"
API_URL = f"https://api.telegram.org/bot{TOKEN}"
OWNER_STATE_FILE = Path.home() / ".openjarvis/.state/owner_telegram.json"

DAEMONS = {
    "security_guardian": {
        "pattern": "/Users/mikey/.openjarvis/scripts/security_guardian",
        "restart_cmd": ["launchctl", "load", os.path.expanduser("~/Library/LaunchAgents/com.openjarvis.guardian.plist")]
    },
    "telegram_bot": {
        "pattern": "telegram_bot.py",
        "restart_cmd": ["launchctl", "load", os.path.expanduser("~/Library/LaunchAgents/com.openjarvis.telegram.plist")]
    },
    "orion_dashboard": {
        "pattern": "orion_dashboard.py",
        "restart_cmd": ["launchctl", "load", os.path.expanduser("~/Library/LaunchAgents/com.openjarvis.dashboard.plist")]
    }
}

def notify_owner(msg):
    try:
        if OWNER_STATE_FILE.exists():
            import json
            data = json.loads(OWNER_STATE_FILE.read_text(encoding="utf-8"))
            chat_id = data.get("owner_chat_id")
            if chat_id:
                httpx.post(f"{API_URL}/sendMessage", json={
                    "chat_id": chat_id,
                    "text": msg,
                    "parse_mode": "Markdown"
                }, timeout=5.0)
    except Exception:
        pass

def is_process_running(pattern):
    try:
        p = subprocess.run(["pgrep", "-f", pattern], capture_output=True, text=True, timeout=5)
        return p.returncode == 0
    except Exception:
        return False

def check_and_heal():
    for name, conf in DAEMONS.items():
        if not is_process_running(conf["pattern"]):
            print(f"[{datetime.now().strftime('%H:%M:%S')}] [WATCHDOG] Failure detected: '{name}' is down! Initiating self-healing...", flush=True)
            security_audit.log_security_event(
                "WATCHDOG_HEALING", "WARNING", "ORION_SUPERVISOR",
                {"service": name, "action": "AUTO_RESTART"},
                f"Service {name} crashed and was revived by Watchdog"
            )
            try:
                subprocess.run(conf["restart_cmd"], check=False)
                notify_owner(f"⚠️ *WATCHDOG ALERT*: `{name}` experienced an unexpected stoppage and has been automatically revived, Sir.")
            except Exception as e:
                print(f"[WATCHDOG] Failed to revive {name}: {e}", flush=True)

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
