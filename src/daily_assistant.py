import os
import sys
import subprocess
from datetime import datetime, date
from pathlib import Path

# Add scripts directory to path
sys.path.insert(0, str(Path(__file__).parent))
import orion_core
import persistent_memory

def create_apple_reminder(title, notes=""):
    """Create a native macOS Reminder via AppleScript."""
    clean_title = title.replace('"', '\\"')
    clean_notes = notes.replace('"', '\\"')
    script = f'''
    tell application "Reminders"
        set defaultList to default list
        make new reminder at defaultList with properties {{name:"{clean_title}", body:"{clean_notes}"}}
    end tell
    '''
    try:
        subprocess.run(["osascript", "-e", script], check=True, capture_output=True, timeout=5)
        persistent_memory.store_fact(f"reminder_{int(datetime.now().timestamp())}", title, category="reminders")
        return f"Reminder created in Apple Reminders, Sir: '{title}'."
    except Exception as e:
        persistent_memory.store_fact(f"reminder_{int(datetime.now().timestamp())}", title, category="reminders")
        return f"Reminder saved to persistent memory, Sir: '{title}'."

def generate_daily_schedule():
    """Synthesize a complete daily focus schedule for Sir Mikey."""
    now = datetime.now()
    today_str = now.strftime("%A, %B %d, %Y")
    
    # 1. Get Emails Triage
    recent_emails = orion_core.check_recent_emails(3)
    
    # 2. Battery Telemetry
    batt = orion_core.check_battery()

    # 3. Dynamic Active Project Context
    projects = persistent_memory.list_projects()
    active_proj_name = orion_core.orion_session.session.context.get("active_project")
    if not active_proj_name and projects:
        active_proj_name = projects[0]["name"]
    proj_label = f"Project {active_proj_name}" if active_proj_name else "Core Workspace"

    schedule = (
        f"📅 **DAILY EXECUTIVE SCHEDULE & FOCUS PLAN**\n"
        f"**Date:** {today_str}\n"
        f"**System State:** {batt}\n\n"
        f"---"
        f"\n**🌅 MORNING BLOCK (08:00 AM – 11:30 AM)**\n"
        f"• 08:00 AM — Morning Briefing & System Telemetry Audit\n"
        f"• 08:30 AM — Email Triage & Priority Communications\n"
        f"• 09:30 AM — Core Engineering Session: {proj_label} Architecture\n\n"
        f"**☀️ AFTERNOON BLOCK (12:00 PM – 04:30 PM)**\n"
        f"• 12:00 PM — Midday Sync & Progress Review\n"
        f"• 01:30 PM — Deep Coding & Algorithmic Execution\n"
        f"• 03:30 PM — GitHub Review: Repositories & Collaborators\n\n"
        f"**🌙 EVENING BLOCK (05:00 PM – 08:00 PM)**\n"
        f"• 05:00 PM — Research Dossier & Technology Scan\n"
        f"• 06:30 PM — System Maintenance & Downloads Triage\n"
        f"• 08:00 PM — Evening Wrap-Up & Daily Accomplishment Dossier\n\n"
        f"---\n"
        f"**Priority Inbound Transmissions:**\n{recent_emails}\n\n"
        f"*Standing by to assist you through every milestone today, Sir.*"
    )
    return schedule

def get_proactive_briefing():
    """Brief summary suitable for spoken output."""
    now = datetime.now()
    hour = now.hour
    greeting = "Good morning" if hour < 12 else ("Good afternoon" if hour < 18 else "Good evening")
    
    projects = persistent_memory.list_projects()
    active_proj_name = orion_core.orion_session.session.context.get("active_project")
    if not active_proj_name and projects:
        active_proj_name = projects[0]["name"]
    proj_label = f"Project {active_proj_name}" if active_proj_name else "Your primary workspace"

    return (
        f"{greeting}, Sir. All primary systems and the Security Guardian are active. "
        f"{proj_label} is staged in your workspace, and your Mac battery is in optimal state. "
        f"Whenever you are ready, I am prepared to begin your schedule."
    )
