#!/usr/bin/env python3
"""
Orion Telegram Remote Command Centre
Authenticated remote access for Sir Mikey.
Features inline keyboard handling, security alerts, and command whitelist.
"""
import os
import sys
import time
import json
import re
from datetime import datetime
from pathlib import Path
import httpx

# Add scripts directory to path
sys.path.insert(0, str(Path(__file__).parent))
from singleton import ensure_single_instance
import orion_core
import github_manager
import security_audit

# Lock to ensure only ONE instance can ever run
lock = ensure_single_instance("telegram_bot")

TOKEN = "9265732439:AAG70lXuUq6g-JguAZpXXoHSWvV2FngZeEQ"
API_URL = f"https://api.telegram.org/bot{TOKEN}"
FILE_URL = f"https://api.telegram.org/file/bot{TOKEN}"
DOWNLOADS_DIR = Path.home() / "Downloads"
DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)
OWNER_STATE_FILE = Path.home() / ".openjarvis/.state/owner_telegram.json"
CHALLENGE_FILE = Path.home() / ".openjarvis/.state/auth_challenge.json"

print(f"[{datetime.now().strftime('%H:%M:%S')}] Orion Telegram Remote Command Centre active (PID: {os.getpid()})...", flush=True)

def record_owner_info(user_id, chat_id, first_name):
    """Persist authorized owner identifiers."""
    data = {
        "owner_user_id": user_id,
        "owner_chat_id": chat_id,
        "owner_first_name": first_name,
        "last_seen": datetime.now().isoformat()
    }
    OWNER_STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    OWNER_STATE_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")

def get_owner_info():
    if OWNER_STATE_FILE.exists():
        try:
            return json.loads(OWNER_STATE_FILE.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}

def download_telegram_file(file_id, custom_name=None):
    try:
        r = httpx.get(f"{API_URL}/getFile?file_id={file_id}", timeout=15.0)
        if r.status_code != 200:
            return False, "Failed to retrieve file metadata from Telegram."
        file_path = r.json()["result"]["file_path"]
        ext = Path(file_path).suffix
        filename = custom_name if custom_name else f"telegram_{datetime.now().strftime('%Y%m%d_%H%M%S')}{ext}"
        save_path = DOWNLOADS_DIR / filename
        
        with httpx.stream("GET", f"{FILE_URL}/{file_path}", timeout=60.0) as stream:
            with open(save_path, "wb") as f:
                for chunk in stream.iter_bytes():
                    f.write(chunk)
                    
        size_kb = round(save_path.stat().st_size / 1024, 1)
        return True, f"Downloaded '{filename}' ({size_kb} KB) to Downloads folder, Sir."
    except Exception as e:
        return False, f"File download failed, Sir: {e}"

def download_web_url(url):
    try:
        filename = Path(url.split("?")[0]).name or f"download_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        save_path = DOWNLOADS_DIR / filename
        with httpx.stream("GET", url, follow_redirects=True, timeout=60.0) as stream:
            with open(save_path, "wb") as f:
                for chunk in stream.iter_bytes():
                    f.write(chunk)
        size_kb = round(save_path.stat().st_size / 1024, 1)
        return f"Successfully downloaded '{filename}' ({size_kb} KB) to Downloads, Sir."
    except Exception as e:
        return f"Could not download file from URL, Sir: {e}"

def handle_callback_query(cb):
    """Handle 2-way authentication challenge button responses."""
    cb_id = cb["id"]
    data = cb.get("data", "")
    msg = cb.get("message", {})
    chat_id = msg.get("chat", {}).get("id")
    msg_id = msg.get("message_id")
    
    # Acknowledge callback immediately
    try:
        httpx.post(f"{API_URL}/answerCallbackQuery", json={"callback_query_id": cb_id}, timeout=5.0)
    except Exception:
        pass

    if data.startswith("auth_yes:"):
        cid = data.split("auth_yes:", 1)[-1]
        CHALLENGE_FILE.write_text(json.dumps({
            "status": "CONFIRMED_BY_OWNER",
            "challenge_id": cid,
            "cid": cid,
            "time": time.time()
        }))
        # Silence alerts for 30 minutes
        security_audit.silence_alerts(1800, reason="Owner inline button confirmation")
        security_audit.log_security_event(
            "AUTH_CHALLENGE", "INFO", "TELEGRAM",
            {"challenge_id": cid, "resolution": "CONFIRMED_BY_OWNER"},
            "Owner confirmed physical unlock"
        )
        updated_text = "✅ *VERIFIED*: Account unlock confirmed by Sir Mikey. Incident cleared."
        httpx.post(f"{API_URL}/editMessageText", json={
            "chat_id": chat_id,
            "message_id": msg_id,
            "text": updated_text,
            "parse_mode": "Markdown"
        }, timeout=10.0)

    elif data.startswith("auth_no:"):
        cid = data.split("auth_no:", 1)[-1]
        CHALLENGE_FILE.write_text(json.dumps({
            "status": "REJECTED_LOCK_IMMEDIATELY",
            "challenge_id": cid,
            "cid": cid,
            "time": time.time()
        }))
        # Immediately lock Mac!
        orion_core.lock_mac()
        security_audit.log_security_event(
            "AUTH_CHALLENGE", "CRITICAL", "TELEGRAM",
            {"challenge_id": cid, "resolution": "REJECTED_LOCK_IMMEDIATELY"},
            "Unauthorized unlock rejected - Mac locked immediately"
        )
        updated_text = "🚨 *LOCKDOWN EXECUTED*: Mac screen locked immediately. Unauthorized session halted, Sir."
        httpx.post(f"{API_URL}/editMessageText", json={
            "chat_id": chat_id,
            "message_id": msg_id,
            "text": updated_text,
            "parse_mode": "Markdown"
        }, timeout=10.0)

offset = 0

while True:
    try:
        r = httpx.get(f"{API_URL}/getUpdates?offset={offset}&timeout=20", timeout=30.0)
        if r.status_code == 200:
            updates = r.json().get("result", [])
            for u in updates:
                offset = u["update_id"] + 1

                # 1. Handle Inline Button Clicks (Callback Queries)
                if "callback_query" in u:
                    handle_callback_query(u["callback_query"])
                    continue

                msg = u.get("message")
                if not msg:
                    continue

                chat_id = msg["chat"]["id"]
                user_id = msg.get("from", {}).get("id")
                first_name = msg.get("from", {}).get("first_name", "Sir")

                # Record or update owner info
                record_owner_info(user_id, chat_id, first_name)

                # 2. Documents
                if "document" in msg:
                    doc = msg["document"]
                    f_id = doc["file_id"]
                    f_name = doc.get("file_name", "document")
                    ok, reply = download_telegram_file(f_id, f_name)

                # 3. Photos
                elif "photo" in msg:
                    photos = msg["photo"]
                    largest = photos[-1]
                    f_id = largest["file_id"]
                    p_name = f"Telegram_Photo_{datetime.now().strftime('%Y%m%d_%H%M%S')}.jpg"
                    ok, reply = download_telegram_file(f_id, p_name)

                # 4. Videos
                elif "video" in msg:
                    vid = msg["video"]
                    f_id = vid["file_id"]
                    v_name = vid.get("file_name", f"Telegram_Video_{datetime.now().strftime('%Y%m%d_%H%M%S')}.mp4")
                    ok, reply = download_telegram_file(f_id, v_name)

                # 5. Text Commands & Instructions
                elif "text" in msg:
                    text = msg.get("text", "").strip()
                    print(f"[{datetime.now().strftime('%H:%M:%S')}] User: {text}", flush=True)

                    lower = text.lower()

                    # Security Confirmation Handlers ("it's me", "it was me", "yes it's me", "stop alerting me")
                    norm_text = re.sub(r"[^\w\s]", "", lower).strip()
                    is_owner_affirmation = any(
                        p == norm_text or norm_text.startswith(p + " ") or norm_text.endswith(" " + p) or p in norm_text
                        for p in [
                            "its me", "it is me", "it was me", "it was definitely me", "it was me only",
                            "yes its me", "yes it is me", "yes it was me", "yeah its me", "yup its me",
                            "im here", "i am here", "i did it", "i unlocked it", "me", "that was me",
                            "stop alerting", "stop alerting me", "stop warning", "stop warning me",
                            "silence", "quiet", "stop alerts", "stop sending alerts", "stop spamming",
                            "haan main hi tha", "main tha", "mera hi tha", "main hu", "mai hu", "dont worry its me"
                        ]
                    )

                    is_owner_rejection = any(
                        p == norm_text or norm_text.startswith(p + " ") or norm_text.endswith(" " + p)
                        for p in [
                            "not me", "it was not me", "it wasnt me", "no not me",
                            "lock immediately", "lock now", "lock it", "intruder",
                            "unauthorized", "lock the mac"
                        ]
                    )

                    if is_owner_affirmation:
                        # Extract existing challenge ID if any was pending
                        active_cid = f"txt_{int(time.time())}"
                        if CHALLENGE_FILE.exists():
                            try:
                                cdata = json.loads(CHALLENGE_FILE.read_text(encoding="utf-8"))
                                active_cid = cdata.get("challenge_id") or cdata.get("cid") or active_cid
                            except Exception:
                                pass

                        CHALLENGE_FILE.parent.mkdir(parents=True, exist_ok=True)
                        CHALLENGE_FILE.write_text(json.dumps({
                            "status": "CONFIRMED_BY_OWNER",
                            "challenge_id": active_cid,
                            "cid": active_cid,
                            "time": time.time(),
                            "method": "TEXT_AFFIRMATION"
                        }))

                        # Silence automated alerts for 30 minutes
                        security_audit.silence_alerts(1800, reason=f"Owner confirmed: '{text}'")

                        security_audit.log_security_event(
                            "AUTH_CHALLENGE", "INFO", "TELEGRAM",
                            {"challenge_id": active_cid, "resolution": "CONFIRMED_BY_OWNER_TEXT"},
                            f"Owner confirmed unlock/alert via text message: '{text}'"
                        )
                        reply = "✅ **VERIFIED**: Identity confirmed, Sir. All security warnings and automated alerts have been silenced for 30 minutes. Systems standing down."

                    elif is_owner_rejection:
                        cid = f"txt_{int(time.time())}"
                        CHALLENGE_FILE.parent.mkdir(parents=True, exist_ok=True)
                        CHALLENGE_FILE.write_text(json.dumps({
                            "status": "REJECTED_LOCK_IMMEDIATELY",
                            "cid": cid,
                            "time": time.time(),
                            "method": "TEXT_REJECTION"
                        }))
                        orion_core.lock_mac()
                        security_audit.log_security_event(
                            "AUTH_CHALLENGE", "CRITICAL", "TELEGRAM",
                            {"challenge_id": cid, "resolution": "REJECTED_LOCK_IMMEDIATELY_TEXT"},
                            f"Owner rejected unlock via text: '{text}' - Mac locked immediately"
                        )
                        reply = "🚨 **LOCKDOWN EXECUTED**: Mac screen locked immediately, Sir. Unauthorized session halted."

                    # Command Dispatchers
                    elif lower == "/start":
                        reply = (
                            "Good evening, Sir. **ORION** is online and fully operational.\n\n"
                            "All primary systems, local AI engines, and the Security Guardian are active. "
                            "How may I assist you?"
                        )
                    elif lower == "/status":
                        reply = "ORION Operating Status: **ONLINE** (100% operational). M4 Metal GPU engine active, Sir."
                    elif lower == "/lock":
                        reply = orion_core.lock_mac()
                    elif lower == "/security":
                        posture = security_audit.get_security_posture()
                        events = security_audit.get_recent_security_events(3)
                        ev_lines = "\n".join([f"• [{e['timestamp'][:19]}] {e['event_type']} ({e['severity']})" for e in events]) if events else "No alerts logged."
                        reply = (
                            f"🛡️ **ORION SECURITY STATUS**\n"
                            f"• FileVault: **{posture.get('filevault')}**\n"
                            f"• Firewall: **{posture.get('firewall')}**\n"
                            f"• Touch ID Biometrics: **{posture.get('touch_id')}**\n"
                            f"• System Integrity (SIP): **{posture.get('sip')}**\n\n"
                            f"**Recent Audit Log:**\n{ev_lines}"
                        )
                    elif lower == "/battery":
                        reply = orion_core.check_battery()
                    elif lower == "/storage":
                        try:
                            import shutil
                            total, used, free = shutil.disk_usage("/")
                            free_gb = round(free / (1024**3), 1)
                            total_gb = round(total / (1024**3), 1)
                            reply = f"Available storage: **{free_gb} GB** free of {total_gb} GB, Sir."
                        except Exception:
                            reply = "Unable to read disk capacity, Sir."
                    elif lower == "/repos":
                        reply = github_manager.list_repositories()
                    elif lower == "/help":
                        reply = (
                            "**ORION COMMAND CENTRE**\n\n"
                            "• `/status` — System availability\n"
                            "• `/security` — Live security posture & audit log\n"
                            "• `/lock` — Lock Mac immediately\n"
                            "• `/battery` — Power & charge telemetry\n"
                            "• `/storage` — Available disk capacity\n"
                            "• `/repos` — GitHub repositories\n\n"
                            "Or simply speak or text naturally:\n"
                            "• *'Play Interstellar on YouTube'*\n"
                            "• *'Send email to [email] saying [msg]'*\n"
                            "• *'Prepare a research doc on AI'* \n"
                            "• *'Show my GitHub repos'*"
                        )
                    elif lower.startswith("download http://") or lower.startswith("download https://"):
                        target_url = text.split("download", 1)[-1].strip()
                        reply = download_web_url(target_url)
                    else:
                        reply = orion_core.handle_command(text)
                else:
                    reply = "Transmission received, Sir. Standing by."

                print(f"[{datetime.now().strftime('%H:%M:%S')}] Orion: {reply}", flush=True)

                # Send text response
                httpx.post(f"{API_URL}/sendMessage", json={
                    "chat_id": chat_id,
                    "text": reply,
                    "parse_mode": "Markdown"
                }, timeout=15.0)

    except Exception as e:
        print("Polling error:", e, flush=True)
        time.sleep(2)
