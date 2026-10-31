import os
import subprocess
from datetime import datetime, date
from pathlib import Path

DOCS_DIR = Path.home() / "Documents"
PROJECTS_DIR = Path.home() / "orion"

def get_daily_accomplishments():
    today = date.today()
    today_str = today.strftime("%B %d, %Y")
    
    accomplishments = []

    # 1. Documents created/modified today
    try:
        if DOCS_DIR.exists():
            recent_docs = []
            for f in DOCS_DIR.iterdir():
                if f.is_file() and not f.name.startswith("."):
                    mtime = datetime.fromtimestamp(f.stat().st_mtime)
                    if mtime.date() == today:
                        recent_docs.append(f.name)
            if recent_docs:
                accomplishments.append(f"📄 **Research & Documents Created ({len(recent_docs)}):**\n" + "\n".join([f"  • `{d}`" for d in recent_docs]))
    except PermissionError:
        pass

    # 2. Git Commits made today in Orion repository
    try:
        p = subprocess.run(
            ["git", "-C", str(PROJECTS_DIR), "log", "--since=midnight", "--oneline"],
            capture_output=True, text=True, timeout=5
        )
        commits = [c.strip() for c in p.stdout.splitlines() if c.strip()]
        if commits:
            accomplishments.append(f"💻 **Project Orion Commits ({len(commits)}):**\n" + "\n".join([f"  • {c}" for c in commits]))
    except Exception:
        pass

    # 3. Security Guardian & Audits Today
    try:
        audit_file = Path.home() / ".openjarvis/.state/security_audit.jsonl"
        if audit_file.exists():
            import json
            auth_count = 0
            incidents = 0
            for line in audit_file.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    try:
                        d = json.loads(line)
                        t_str = d.get("timestamp", "")
                        if t_str.startswith(str(today)):
                            if d.get("event_type") == "AUTHENTICATION":
                                auth_count += 1
                            elif d.get("severity") == "CRITICAL":
                                incidents += 1
                    except Exception:
                        pass
            accomplishments.append(f"🛡️ **System Protection & Audits:**\n  • {auth_count} authentication events verified\n  • {incidents} critical incidents contained")
    except (PermissionError, OSError):
        pass

    # 4. Synthesize summary
    if not accomplishments:
        return f"Sir, you have just begun your operations for {today_str}. All systems are standing by for your next objective."

    summary = [f"🏆 **DAILY ACCOMPLISHMENT DOSSIER — {today_str.upper()}**\nHere is what was accomplished today, Sir:\n"]
    summary.extend(accomplishments)
    summary.append("\n*A highly productive session, Sir. Ready for your next directive.*")
    return "\n\n".join(summary)
