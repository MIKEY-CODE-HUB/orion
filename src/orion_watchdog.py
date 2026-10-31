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

# Rate-limiting / Throttling state to prevent Telegram alert floods
_ALERT_HISTORY = {}  # {daemon_name: {"last_alert": timestamp, "fail_count": count}}
ALERT_COOLDOWN = 1800  # 30 minutes cooldown before re-alerting for the same service
MAX_CONSECUTIVE_NOTIFICATIONS = 1  # Alert once per incident

def notify_owner(msg):
    try:
        if security_audit.is_alerts_silenced():
            print(f"[{datetime.now().strftime('%H:%M:%S')}] [WATCHDOG] Alerts currently silenced by owner. Notification suppressed.", flush=True)
            return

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
    now = time.time()
    for name, conf in DAEMONS.items():
        if not is_process_running(conf["pattern"]):
            entry = _ALERT_HISTORY.setdefault(name, {"last_alert": 0.0, "fail_count": 0})
            entry["fail_count"] += 1

            print(f"[{datetime.now().strftime('%H:%M:%S')}] [WATCHDOG] Failure detected: '{name}' is down (attempt {entry['fail_count']})! Initiating self-healing...", flush=True)
            security_audit.log_security_event(
                "WATCHDOG_HEALING", "WARNING", "ORION_SUPERVISOR",
                {"service": name, "action": "AUTO_RESTART", "fail_count": entry["fail_count"]},
                f"Service {name} crashed and was revived by Watchdog"
            )
            try:
                subprocess.run(conf["restart_cmd"], check=False)
            except Exception as e:
                print(f"[WATCHDOG] Failed to revive {name}: {e}", flush=True)

            # Alert once, then enforce 30-minute quiet cooldown to prevent notification spam
            if (now - entry["last_alert"] > ALERT_COOLDOWN) and entry["fail_count"] <= MAX_CONSECUTIVE_NOTIFICATIONS:
                entry["last_alert"] = now
                notify_owner(f"⚠️ *WATCHDOG ALERT*: `{name}` experienced an unexpected stoppage and has been automatically revived, Sir.")
        else:
            # Service is running healthy: reset fail count
            if name in _ALERT_HISTORY and _ALERT_HISTORY[name]["fail_count"] > 0:
                print(f"[{datetime.now().strftime('%H:%M:%S')}] [WATCHDOG] Service '{name}' is now healthy.", flush=True)
                _ALERT_HISTORY[name]["fail_count"] = 0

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
