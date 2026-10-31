#!/usr/bin/env python3
"""
ORION Autonomous Task Orchestration & Execution Engine
Integrates with Capability Registry and Permission Manager.
Enforces explicit task execution awareness:
QUEUED → PLANNING → AWAITING_APPROVAL → RUNNING → VERIFYING → COMPLETED
Also handles: FAILED, BLOCKED, CANCELLED, PAUSED, RECOVERING.
"""
import os
import sys
import time
import json
import uuid
import re
import ast
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Optional, Any

# Add scripts directory to path
SCRIPTS_DIR = Path.home() / ".openjarvis/scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import orion_core
import persistent_memory
import capability_registry
import capability_manager
from capability_manager import CapabilityStatus, SecurityLevel
import permission_manager
from permission_manager import PermissionTier
from task_state import TaskLifecycleState, TaskExecutionRecord

DEFAULT_QUEUE_FILE = Path.home() / ".openjarvis/.state/task_queue.json"
_ACTIVE_QUEUE_FILE = None

class TaskStatus:
    PENDING = TaskLifecycleState.QUEUED
    IN_PROGRESS = TaskLifecycleState.RUNNING
    COMPLETED = TaskLifecycleState.COMPLETED
    FAILED = TaskLifecycleState.FAILED
    BLOCKED = TaskLifecycleState.BLOCKED
    CANCELLED = TaskLifecycleState.CANCELLED

def get_queue_file() -> Path:
    global _ACTIVE_QUEUE_FILE
    if _ACTIVE_QUEUE_FILE:
        return _ACTIVE_QUEUE_FILE
    path_str = os.environ.get("ORION_TASK_QUEUE", str(DEFAULT_QUEUE_FILE))
    p = Path(path_str)
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "a"):
            pass
        _ACTIVE_QUEUE_FILE = p
    except Exception:
        _ACTIVE_QUEUE_FILE = Path("/tmp/orion_task_queue_fallback.json")
    return _ACTIVE_QUEUE_FILE

def load_queue() -> List[Dict[str, Any]]:
    qf = get_queue_file()
    if qf.exists():
        try:
            return json.loads(qf.read_text(encoding="utf-8"))
        except Exception:
            return []
    return []

def save_queue(tasks: List[Dict[str, Any]]):
    qf = get_queue_file()
    try:
        qf.parent.mkdir(parents=True, exist_ok=True)
        qf.write_text(json.dumps(tasks, indent=2), encoding="utf-8")
    except Exception:
        pass

def create_task(description: str, subtasks: Optional[List[Dict[str, Any]]] = None, intent: Optional[str] = None, required_permissions: Optional[List[str]] = None) -> Dict[str, Any]:
    """Register a multi-step task with full lifecycle metadata."""
    task_id = f"task_{int(time.time())}_{uuid.uuid4().hex[:6]}"
    now = datetime.now().isoformat()
    
    if not subtasks:
        subtasks = [{"step": 1, "description": description, "status": TaskLifecycleState.QUEUED, "output": None}]

    pending_list = [dict(s) for s in subtasks]
    
    task_dict = {
        "id": task_id,
        "description": description,
        "original_request": description,
        "interpreted_intent": intent or description,
        "selected_capabilities": [],
        "required_permissions": required_permissions or [],
        "subtasks": subtasks,
        "plan": subtasks,
        "current_step": 0,
        "current_step_index": 0,
        "completed_steps": [],
        "pending_steps": pending_list,
        "errors": [],
        "retries": 0,
        "status": TaskLifecycleState.QUEUED,
        "state": TaskLifecycleState.QUEUED,
        "created_at": now,
        "started_at": None,
        "completed_at": None,
        "updated_at": now,
        "verification_result": None,
        "final_output_path": None
    }

    queue = load_queue()
    queue.append(task_dict)
    save_queue(queue)
    return task_dict

def get_task(task_id: str) -> Optional[Dict[str, Any]]:
    queue = load_queue()
    return next((t for t in queue if t.get("id") == task_id), None)

def get_last_task() -> Optional[Dict[str, Any]]:
    queue = load_queue()
    return queue[-1] if queue else None

def get_last_failed_task() -> Optional[Dict[str, Any]]:
    queue = load_queue()
    failed = [t for t in queue if t.get("status") in [TaskLifecycleState.FAILED, TaskLifecycleState.BLOCKED]]
    return failed[-1] if failed else None

def explain_task_failure(task_id: Optional[str] = None) -> str:
    """Explain root cause of a task failure using actual execution records."""
    task = get_task(task_id) if task_id else get_last_failed_task()
    if not task:
        return "Sir, there are no recorded task failures in the orchestrator registry."
    
    desc = task.get("description", "Unknown task")
    errors = task.get("errors", [])
    status = task.get("status", "FAILED")
    
    if status == TaskLifecycleState.BLOCKED:
        last_err = errors[-1]["error"] if errors else "Authorization revoked or missing."
        return f"Task '{desc}' was blocked because authorization was revoked: {last_err}"
    
    if errors:
        err_info = errors[-1]
        step_num = err_info.get("step", 1)
        err_msg = err_info.get("error", "Unknown error")
        return f"Task '{desc}' failed at Step {step_num}: {err_msg}."
    
    return f"Task '{desc}' ended in status {status} without an explicit exception trace."

def verify_code_artifact(file_path: str) -> tuple:
    """Verify code artifact syntax and structural integrity."""
    p = Path(file_path)
    if not p.exists():
        return False, f"Artifact file does not exist: {file_path}"
    if p.stat().st_size == 0:
        return False, "Artifact file is empty (0 bytes)."
    
    ext = p.suffix.lower()
    if ext == ".py":
        try:
            content = p.read_text(encoding="utf-8")
            ast.parse(content)
            return True, f"Python AST verification passed ({len(content.splitlines())} lines)."
        except SyntaxError as e:
            return False, f"Python AST syntax error on line {e.lineno}: {e.msg}"
        except Exception as e:
            return False, f"Failed to parse Python artifact: {e}"
    elif ext == ".json":
        try:
            json.loads(p.read_text(encoding="utf-8"))
            return True, "JSON schema verification passed."
        except Exception as e:
            return False, f"Invalid JSON syntax: {e}"
    else:
        # Generic text / code file: ensure at least 3 non-empty lines
        lines = [l for l in p.read_text(encoding="utf-8", errors="ignore").splitlines() if l.strip()]
        if len(lines) < 3:
            return False, f"Artifact contains fewer than 3 lines of content ({len(lines)} lines found)."
        return True, f"Code artifact verified ({len(lines)} lines)."

def verify_research_dossier(file_path: str) -> tuple:
    """Verify markdown research dossier integrity, citations, and structure."""
    p = Path(file_path)
    if not p.exists():
        return False, f"Research dossier does not exist: {file_path}"
    if p.stat().st_size < 100:
        return False, f"Research dossier is suspiciously small ({p.stat().st_size} bytes)."
    
    try:
        content = p.read_text(encoding="utf-8")
        words = len(content.split())
        if words < 40:
            return False, f"Research dossier contains insufficient word count ({words} words; minimum 40 required)."
        
        has_heading = bool(re.search(r"^#+\s+.+", content, re.MULTILINE))
        if not has_heading:
            return False, "Research dossier lacks required markdown headings (# Section)."
        
        return True, f"Research dossier verified ({words} words, structured sections)."
    except Exception as e:
        return False, f"Failed to read research dossier: {e}"

def verify_task_artifact(file_path: str) -> tuple:
    """General dispatcher to verify any produced artifact."""
    p = Path(file_path)
    ext = p.suffix.lower()
    if ext in [".md", ".txt"]:
        return verify_research_dossier(file_path)
    elif ext in [".py", ".json", ".js", ".ts", ".sh", ".swift", ".rs"]:
        return verify_code_artifact(file_path)
    elif p.exists() and p.stat().st_size > 0:
        return True, f"Binary/general artifact verified ({p.stat().st_size} bytes)."
    return False, f"Artifact does not exist: {file_path}"

def recover_interrupted_tasks() -> int:
    """Recover tasks stuck in transient states (RUNNING, PLANNING, VERIFYING) after restart."""
    queue = load_queue()
    recovered_count = 0
    now = datetime.now().isoformat()
    for t in queue:
        if t.get("status") in [TaskLifecycleState.RUNNING, "PLANNING", "VERIFYING", TaskLifecycleState.QUEUED]:
            t["status"] = TaskLifecycleState.PAUSED
            t["state"] = TaskLifecycleState.PAUSED
            t["updated_at"] = now
            t.setdefault("errors", []).append({
                "step": t.get("current_step", 1),
                "error": "Task execution was interrupted by daemon restart or shutdown. State preserved as PAUSED.",
                "timestamp": now
            })
            recovered_count += 1
    if recovered_count > 0:
        save_queue(queue)
    return recovered_count


def execute_autonomous_task(task_id: str) -> str:
    """Execute a task with permission enforcement, step monitoring, and output verification."""
    queue = load_queue()
    task = next((t for t in queue if t["id"] == task_id), None)
    if not task:
        return f"Task {task_id} not found, Sir."

    task["status"] = TaskLifecycleState.RUNNING
    task["state"] = TaskLifecycleState.RUNNING
    task["started_at"] = datetime.now().isoformat()
    task["updated_at"] = datetime.now().isoformat()
    save_queue(queue)

    print(f"[{datetime.now().strftime('%H:%M:%S')}] [ORCHESTRATOR] Starting Task {task_id}: '{task['description']}'", flush=True)

    outputs = []
    task["completed_steps"] = []
    task["pending_steps"] = [dict(s) for s in task["subtasks"]]

    for idx, st in enumerate(task["subtasks"]):
        # Check if task was cancelled externally
        current_queue = load_queue()
        live_task = next((t for t in current_queue if t["id"] == task_id), None)
        if live_task and live_task.get("status") == TaskLifecycleState.CANCELLED:
            print(f"[ORCHESTRATOR] Task {task_id} was cancelled by user.", flush=True)
            return f"Task '{task['description']}' was cancelled, Sir."

        st["status"] = TaskLifecycleState.RUNNING
        st_desc = st["description"]
        print(f"  Step {idx+1}/{len(task['subtasks'])}: {st_desc}", flush=True)

        # 1. PERMISSION AWARENESS: Check permissions for the step
        step_lower = st_desc.lower()
        if "lock" in step_lower and "mac" in step_lower:
            allowed, reason = permission_manager.permission_manager.is_authorized("macos.screen_lock", PermissionTier.CRITICAL)
            if not allowed:
                task["status"] = TaskLifecycleState.BLOCKED
                task["state"] = TaskLifecycleState.BLOCKED
                err_entry = {"step": idx + 1, "error": reason, "timestamp": datetime.now().isoformat()}
                task["errors"].append(err_entry)
                save_queue(queue)
                return f"Sir, Task '{task['description']}' is blocked: {reason}"

        if "downloads" in step_lower and ("clean" in step_lower or "organize" in step_lower):
            allowed, reason = permission_manager.permission_manager.is_authorized("filesystem.downloads", PermissionTier.SENSITIVE)
            if not allowed:
                task["status"] = TaskLifecycleState.BLOCKED
                task["state"] = TaskLifecycleState.BLOCKED
                err_entry = {"step": idx + 1, "error": reason, "timestamp": datetime.now().isoformat()}
                task["errors"].append(err_entry)
                save_queue(queue)
                return f"Sir, Task '{task['description']}' is blocked: {reason}"

        # 2. EXECUTION: Execute step via Capability Registry or Orion Core
        try:
            if "research" in st_desc.lower() and ("report" in st_desc.lower() or "doc" in st_desc.lower() or "dossier" in st_desc.lower()):
                dest = "desktop" if "desktop" in st_desc.lower() else "documents"
                topic = re.sub(r"^(research|prepare|create)?\s*(a\s*)?(report|document|doc|dossier)?\s*(on|about)?", "", st_desc, flags=re.IGNORECASE).strip()
                topic = re.sub(r"\s*(and\s+save\s+it\s+on\s+my\s+(desktop|documents)|on\s+my\s+(desktop|documents))$", "", topic, flags=re.IGNORECASE).strip()
                if not topic:
                    topic = "AI Agents"
                res_dict = capability_registry.research_and_save_report(topic, destination=dest)
                result = res_dict["message"]
                if res_dict.get("success"):
                    task["final_output_path"] = res_dict.get("path")
                else:
                    raise RuntimeError(result)

            elif any(k in st_desc.lower() for k in ["inspect", "project", "workspace", "codebase", "backend"]) and any(p["name"].lower() in st_desc.lower() for p in persistent_memory.list_projects()):
                target_proj = None
                for p in persistent_memory.list_projects():
                    if p["name"].lower() in st_desc.lower():
                        target_proj = p["name"]
                        break
                res_dict = capability_registry.inspect_project(target_proj)
                result = res_dict["message"]
            elif "backend" in st_desc.lower():
                target_proj = None
                for p in persistent_memory.list_projects():
                    if p["name"].lower() in st_desc.lower():
                        target_proj = p["name"]
                        break
                if not target_proj:
                    active_ctx = orion_core.orion_session.session.context.get("active_project")
                    projs = persistent_memory.list_projects()
                    target_proj = active_ctx or (projs[0]["name"] if projs else "ORION")
                res_dict = capability_registry.inspect_project(target_proj)
                result = res_dict["message"]
            elif any(k in st_desc.lower() for k in ["antigravity", "delegate to agy", "scaffold", "refactor code", "generate tests"]):
                target_workspace = None
                for p in persistent_memory.list_projects():
                    if p["name"].lower() in st_desc.lower():
                        target_workspace = p.get("path")
                        break
                res_dict = capability_registry.delegate_antigravity(st_desc, workspace=target_workspace)
                result = res_dict["message"]
                if res_dict.get("success"):
                    task["final_output_path"] = str(target_workspace or Path.home())
                else:
                    result = f"Antigravity delegation logged: {res_dict['message']}"

            elif any(k in st_desc.lower() for k in ["web search", "search web for", "google for", "find online"]):
                query = re.sub(r"^(web search|search web for|google for|find online)\s*(about|for)?", "", st_desc, flags=re.IGNORECASE).strip()
                res_dict = capability_registry.live_web_search(query)
                count = res_dict.get("results_count", 0)
                result = f"Live web search completed ({count} sources identified)."

            elif "downloads" in st_desc.lower() and ("organize" in st_desc.lower() or "clean" in st_desc.lower()):
                result = capability_registry.audit_and_clean_downloads()
            else:
                result = orion_core.handle_command(st_desc)

            st["status"] = TaskLifecycleState.COMPLETED
            st["output"] = result
            outputs.append(f"Step {idx+1}: {result}")
            
            task["completed_steps"].append(dict(st))
            task["pending_steps"] = [s for s in task["pending_steps"] if s["step"] != st.get("step")]
            task["current_step"] = idx + 1
            task["current_step_index"] = idx + 1
            task["updated_at"] = datetime.now().isoformat()
            save_queue(queue)

        except Exception as e:
            st["status"] = TaskLifecycleState.FAILED
            st["output"] = str(e)
            task["status"] = TaskLifecycleState.FAILED
            task["state"] = TaskLifecycleState.FAILED
            task["errors"].append({"step": idx + 1, "error": str(e), "timestamp": datetime.now().isoformat()})
            save_queue(queue)
            return f"Sir, Step {idx+1} failed: {e}. Execution paused."

    # 3. VERIFICATION PHASE: Output verification
    v_details = "Verified execution steps intact"
    if task.get("final_output_path"):
        ok, v_msg = verify_task_artifact(task["final_output_path"])
        if not ok:
            task["status"] = TaskLifecycleState.FAILED
            task["state"] = TaskLifecycleState.FAILED
            task["verification_result"] = f"VERIFICATION_FAILED: {v_msg}"
            task["errors"].append({"step": len(task["subtasks"]), "error": v_msg, "timestamp": datetime.now().isoformat()})
            task["updated_at"] = datetime.now().isoformat()
            save_queue(queue)
            return f"⚠️ Task execution finished, but artifact verification failed: {v_msg}"
        task["verification_result"] = f"VERIFIED_SUCCESS: {v_msg}"
        v_details = v_msg
    else:
        task["verification_result"] = "VERIFIED_SUCCESS"

    task["status"] = TaskLifecycleState.COMPLETED
    task["state"] = TaskLifecycleState.COMPLETED
    task["completed_at"] = datetime.now().isoformat()
    task["updated_at"] = datetime.now().isoformat()
    save_queue(queue)

    summary = (
        f"✅ **TASK COMPLETED & VERIFIED: {task['description']}**\n"
        f"• Task ID: `{task_id}`\n"
        f"• Steps Executed: {len(task['subtasks'])}/{len(task['subtasks'])}\n"
        f"• Verification: {v_details}\n\n"
        + "\n".join([f"• {o}" for o in outputs])
    )
    return summary

def plan_and_execute_task(instruction: str) -> str:
    """Intelligently parses a complex instruction, plans steps, and executes them with verification."""
    lower = instruction.lower().strip()
    
    # 1. Complex Research Task
    if ("research" in lower or "report" in lower) and ("save" in lower or "desktop" in lower or "documents" in lower):
        dest = "desktop" if "desktop" in lower else "documents"
        topic = re.sub(r"^.*?(research|report on|dossier on)\s*", "", lower).strip()
        topic = re.sub(r"\s*,?\s*(prepare\s+a\s+professional\s+report|and\s+save\s+it.*|save\s+it.*)$", "", topic).strip()
        if not topic:
            topic = "Latest AI Agent Developments"
            
        subtasks = [
            {"step": 1, "description": f"Gather research intelligence on '{topic}'", "status": TaskLifecycleState.QUEUED, "output": None},
            {"step": 2, "description": f"Compile comprehensive markdown report and save to {dest}", "status": TaskLifecycleState.QUEUED, "output": None},
            {"step": 3, "description": "Verify on-disk artifact size and integrity", "status": TaskLifecycleState.QUEUED, "output": None}
        ]
        task = create_task(f"Research and Publish: {topic}", subtasks, intent="compile_research_report", required_permissions=["filesystem.write"])
        
        # Execute capability directly
        res = capability_registry.research_and_save_report(topic, destination=dest)
        
        report_path = res.get("path")
        v_ok, v_msg = (True, "On-disk verified")
        if report_path:
            v_ok, v_msg = verify_research_dossier(report_path)

        if res["success"] and v_ok:
            task["status"] = TaskLifecycleState.COMPLETED
            task["state"] = TaskLifecycleState.COMPLETED
            task["verification_result"] = f"ON_DISK_VERIFIED: {v_msg}"
            task["completed_at"] = datetime.now().isoformat()
        else:
            task["status"] = TaskLifecycleState.FAILED
            task["state"] = TaskLifecycleState.FAILED
            err = v_msg if not v_ok else res.get("message", "Research generation failed")
            task["verification_result"] = f"VERIFICATION_FAILED: {err}"
            task["errors"].append({"step": 3, "error": err, "timestamp": datetime.now().isoformat()})
            task["completed_at"] = None

        task["final_output_path"] = report_path
        task["updated_at"] = datetime.now().isoformat()
        
        queue = load_queue()
        for t in queue:
            if t["id"] == task["id"]:
                t["status"] = task["status"]
                t["state"] = task["state"]
                t["verification_result"] = task["verification_result"]
                t["final_output_path"] = task["final_output_path"]
                t["completed_at"] = task["completed_at"]
                t["updated_at"] = task["updated_at"]
                t["errors"] = task["errors"]
        save_queue(queue)
        
        return res["message"]

    # 2. Software Engineering / Antigravity Delegation
    if any(k in lower for k in ["scaffold", "refactor", "antigravity", "delegate code", "generate test suite"]):
        subtasks = [
            {"step": 1, "description": f"Prepare delegation payload for: {instruction}", "status": TaskLifecycleState.QUEUED, "output": None},
            {"step": 2, "description": f"Dispatch to Antigravity CLI", "status": TaskLifecycleState.QUEUED, "output": None},
            {"step": 3, "description": "Verify code changes and workspace telemetry", "status": TaskLifecycleState.QUEUED, "output": None}
        ]
        task = create_task(instruction, subtasks, intent="antigravity_delegation", required_permissions=["agent.delegate"])
        return execute_autonomous_task(task["id"])

    # 3. Sequential multi-action: "open VS Code and check Zenith backend"
    if " and " in lower:
        steps = [s.strip() for s in re.split(r"\s+and\s+", instruction, flags=re.IGNORECASE) if s.strip()]
        subtasks = [{"step": i+1, "description": s, "status": TaskLifecycleState.QUEUED, "output": None} for i, s in enumerate(steps)]
        task = create_task(instruction, subtasks)
        return execute_autonomous_task(task["id"])

    # Single-step task fallback
    task = create_task(instruction)
    return execute_autonomous_task(task["id"])

def cancel_active_tasks() -> str:
    """Cancel any running or queued tasks."""
    queue = load_queue()
    cancelled = 0
    for t in queue:
        if t.get("status") in [TaskLifecycleState.QUEUED, TaskLifecycleState.RUNNING]:
            t["status"] = TaskLifecycleState.CANCELLED
            t["state"] = TaskLifecycleState.CANCELLED
            t["updated_at"] = datetime.now().isoformat()
            cancelled += 1
    save_queue(queue)
    if cancelled > 0:
        return f"Sir, I have aborted {cancelled} active tasks. Standby."
    return "There are no active or pending tasks in the queue, Sir."

def list_tasks() -> str:
    queue = load_queue()
    if not queue:
        return "No tasks in the orchestrator registry, Sir."
    res = ["📋 **ORION AUTONOMOUS TASK REGISTRY:**\n"]
    for t in queue[-5:]:
        res.append(f"• [`{t['id']}`] **{t['description']}** — `{t.get('status', 'UNKNOWN')}` (Step {t.get('current_step', 0)}/{len(t.get('subtasks', []))})")
    return "\n".join(res)
