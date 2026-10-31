import os
import subprocess
from pathlib import Path
import persistent_memory

# Default project registration helper
def ensure_default_projects():
    try:
        persistent_memory.register_project(
            "ZENITH",
            "/Users/mikey/Desktop/ZENITH",
            "Full Stack Deep Work & Live Focus Platform",
            "Next.js, WebRTC, Socket.io, Prisma, n8n"
        )
        persistent_memory.register_project(
            "ORION",
            "/Users/mikey/orion",
            "Master Autonomous Personal AI Operating System",
            "Python 3.13, Swift 6, Ollama, Launchd, Telegram Bot API"
        )
    except Exception:
        pass

def open_project_in_vscode(project_name="ZENITH"):
    """Launch VS Code into project directory and inspect Git status."""
    ensure_default_projects()
    clean_name = project_name.strip().upper()
    proj = persistent_memory.get_project(clean_name)
    
    if not proj:
        # Check Desktop or home for directory matching name
        potential_path = Path.home() / "Desktop" / project_name
        if not potential_path.exists():
            potential_path = Path.home() / project_name
        if potential_path.exists():
            path_str = str(potential_path)
            persistent_memory.register_project(clean_name, path_str)
            proj = {"name": clean_name, "path": path_str}
        else:
            return f"Sir, I could not find a registered project matching '{project_name}'. Available projects: ZENITH, ORION."

    path = Path(proj["path"])
    if not path.exists():
        return f"Project path does not exist on disk: {path}, Sir."

    # Launch Visual Studio Code targeted to the project directory
    subprocess.run(["/usr/bin/open", "-a", "Visual Studio Code", str(path)], check=False)

    # Git Inspection
    branch = "unknown"
    last_commit = "no commits"
    modified_count = 0
    
    try:
        # Branch
        p_b = subprocess.run(["git", "-C", str(path), "branch", "--show-current"], capture_output=True, text=True, timeout=5)
        if p_b.returncode == 0 and p_b.stdout.strip():
            branch = p_b.stdout.strip()
            
        # Last Commit
        p_c = subprocess.run(["git", "-C", str(path), "log", "-n", "1", "--oneline"], capture_output=True, text=True, timeout=5)
        if p_c.returncode == 0 and p_c.stdout.strip():
            last_commit = p_c.stdout.strip()

        # Status
        p_s = subprocess.run(["git", "-C", str(path), "status", "-s"], capture_output=True, text=True, timeout=5)
        if p_s.returncode == 0:
            modified_count = len([l for l in p_s.stdout.splitlines() if l.strip()])
    except Exception:
        pass

    status_str = f"{modified_count} uncommitted changes" if modified_count > 0 else "Working tree clean"

    summary = (
        f"💻 **OPENING PROJECT {proj['name']} IN VS CODE**\n"
        f"• **Path:** `{path}`\n"
        f"• **Branch:** `{branch}`\n"
        f"• **Last Commit:** `{last_commit}`\n"
        f"• **Git Status:** {status_str}\n\n"
        f"Visual Studio Code launched, Sir. Standing by for your development instructions."
    )
    return summary

def get_project_status(project_name="ZENITH"):
    ensure_default_projects()
    clean_name = project_name.strip().upper()
    proj = persistent_memory.get_project(clean_name)
    if not proj:
        return f"No project registered under '{project_name}', Sir."

    path = Path(proj["path"])
    try:
        p_log = subprocess.run(["git", "-C", str(path), "log", "-n", "3", "--oneline"], capture_output=True, text=True, timeout=5)
        p_stat = subprocess.run(["git", "-C", str(path), "status", "-s"], capture_output=True, text=True, timeout=5)
        
        commits = p_log.stdout.strip() or "None"
        changes = p_stat.stdout.strip() or "Clean"

        return (
            f"📊 **PROJECT {proj['name']} STATUS**\n"
            f"• Path: `{path}`\n"
            f"• Tech Stack: {proj.get('tech_stack', 'Not specified')}\n\n"
            f"**Recent Commits:**\n{commits}\n\n"
            f"**Working Tree Status:**\n{changes}"
        )
    except Exception as e:
        return f"Error querying status for {proj['name']}, Sir: {e}"
