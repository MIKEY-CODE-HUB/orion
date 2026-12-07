#!/usr/bin/env python3
"""
ORION Multi-Project Workspace Manager
General-purpose manager for inspecting, tracking, and launching development projects.
All project definitions are stored dynamically in persistent SQLite memory,
ensuring ORION remains completely project-independent.
"""
import os
import subprocess
from pathlib import Path
from typing import Dict, List, Optional, Any

import persistent_memory

def ensure_default_projects():
    """Seed initial project records in SQLite if not already present."""
    home = Path.home()
    desktop = home / "Desktop"
    zenith_path = desktop / "ZENITH"
    try:
        zenith_path.mkdir(parents=True, exist_ok=True)
    except Exception:
        pass

    orion_repo = Path(__file__).resolve().parent.parent

    default_projects = [
        ("ZENITH", str(zenith_path), "Full Stack Deep Work & Live Focus Platform", "Next.js, WebRTC, Socket.io, Prisma"),
        ("ORION", str(orion_repo), "Master Personal AI Operating System", "Python 3.13, Swift 6, Ollama, Launchd"),
        ("PODSELF", str(desktop / "PODSELF"), "Personal Audio & Podcasting Engine", "React, Node.js, Web Audio APIs"),
        ("MANGAFLOW", str(desktop / "MANGAFLOW"), "Interactive Manga & Reading Platform", "Next.js, Canvas, TailwindCSS"),
        ("PORTFOLIO", str(desktop / "PORTFOLIO"), "Interactive Personal Engineering Portfolio", "Three.js, React, TailwindCSS")
    ]
    try:
        existing = {p["name"] for p in persistent_memory.list_projects()}
        for name, path, desc, stack in default_projects:
            if name not in existing:
                persistent_memory.register_project(name, path, desc, stack)
            else:
                # Update path if path on disk does not exist but local desktop path exists
                existing_p = persistent_memory.get_project(name)
                if existing_p and not Path(existing_p["path"]).exists() and Path(path).exists():
                    persistent_memory.register_project(name, path, desc, stack)
    except Exception:
        pass

def list_projects_summary() -> str:
    """Format a summary of all registered development projects."""
    ensure_default_projects()
    projects = persistent_memory.list_projects()
    if not projects:
        return "No development projects are currently registered in ORION memory, Sir."
    
    lines = ["📁 **REGISTERED DEVELOPMENT PROJECTS:**\n"]
    for p in projects:
        lines.append(f"• **{p['name']}**: `{p['path']}` — {p.get('description', '')}")
    return "\n".join(lines)

def open_project_in_vscode(project_name: Optional[str] = None) -> str:
    """Launch VS Code into project directory and inspect Git status."""
    ensure_default_projects()
    
    target_name = project_name
    if not target_name:
        import orion_session
        target_name = orion_session.session.context.get("active_project")
    if not target_name:
        target_name = "ORION"

    clean_name = target_name.strip().upper()
    proj = persistent_memory.get_project(clean_name)
    
    if not proj:
        # Check Desktop or home for directory matching name
        potential_path = Path.home() / "Desktop" / target_name
        if not potential_path.exists():
            potential_path = Path.home() / target_name
        if potential_path.exists():
            path_str = str(potential_path)
            persistent_memory.register_project(clean_name, path_str)
            proj = {"name": clean_name, "path": path_str}
        else:
            all_projs = ", ".join([p["name"] for p in persistent_memory.list_projects()])
            return f"Sir, I could not find a registered project matching '{target_name}'. Registered projects: {all_projs}."

    path = Path(proj["path"])
    if not path.exists():
        return f"Project workspace does not exist on disk at {path}, Sir."

    # Launch Visual Studio Code targeted to the project directory
    subprocess.run(["/usr/bin/open", "-a", "Visual Studio Code", str(path)], check=False)

    # Git Inspection
    branch = "main"
    last_commit = "No commits recorded"
    modified_count = 0
    
    try:
        p_b = subprocess.run(["git", "-C", str(path), "branch", "--show-current"], capture_output=True, text=True, timeout=5)
        if p_b.returncode == 0 and p_b.stdout.strip():
            branch = p_b.stdout.strip()
            
        p_c = subprocess.run(["git", "-C", str(path), "log", "-n", "1", "--oneline"], capture_output=True, text=True, timeout=5)
        if p_c.returncode == 0 and p_c.stdout.strip():
            last_commit = p_c.stdout.strip()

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
        f"Visual Studio Code launched, Sir. Standing by for your instructions."
    )
    return summary

def get_project_status(project_name: Optional[str] = None) -> str:
    """Inspect Git branch, commit log, and uncommitted changes for any project."""
    ensure_default_projects()
    
    target_name = project_name
    if not target_name:
        import orion_session
        target_name = orion_session.session.context.get("active_project") or "ORION"

    clean_name = target_name.strip().upper()
    proj = persistent_memory.get_project(clean_name)
    if not proj:
        return f"No project registered under '{target_name}', Sir."

    path = Path(proj["path"])
    try:
        p_b = subprocess.run(["git", "-C", str(path), "branch", "--show-current"], capture_output=True, text=True, timeout=5)
        branch = p_b.stdout.strip() or "main"
        p_log = subprocess.run(["git", "-C", str(path), "log", "-n", "3", "--oneline"], capture_output=True, text=True, timeout=5)
        p_stat = subprocess.run(["git", "-C", str(path), "status", "-s"], capture_output=True, text=True, timeout=5)
        
        commits = p_log.stdout.strip() or "No commits"
        changes = p_stat.stdout.strip() or "Clean"

        return (
            f"📊 **PROJECT {proj['name']} STATUS**\n"
            f"• Path: `{path}`\n"
            f"• Branch: `{branch}`\n"
            f"• Tech Stack: {proj.get('tech_stack', 'General software workspace')}\n\n"
            f"**Recent Commits:**\n{commits}\n\n"
            f"**Working Tree Status:**\n{changes}"
        )
    except Exception as e:
        return f"Error querying status for {proj['name']}, Sir: {e}"
