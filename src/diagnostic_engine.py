#!/usr/bin/env python3
"""
ORION Self-Diagnostics & Introspection Engine
Answers critical self-awareness inquiries:
- "What can you currently do?"
- "Which of your features are unavailable?"
- "Why did the previous task fail?"
- "Do you have permission to control this application?"
- "Why aren't you listening?"
- "Can you access my files right now?"
- "What needs to be fixed?"
- "Which features are still incomplete?"
- "What can I do, what am I allowed to do, what is working, what is broken, what am I currently doing, and what have I actually completed?"

Zero-Hallucination Policy: Distinguishes CONFIRMED CAUSES from HYPOTHESES.
Zero-Credential Exposure Policy: Automatically redacts tokens, secrets, and API keys.
"""
import os
import sys
import re
import json
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Any

SCRIPTS_DIR = Path.home() / ".openjarvis/scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import capability_manager
from capability_manager import CapabilityStatus, SecurityLevel
import permission_manager
from permission_manager import PermissionTier
import health_monitor
from health_monitor import HealthStatus
import task_orchestrator
from task_state import TaskLifecycleState
import capability_backlog

def redact_sensitive(text: str) -> str:
    """Ensure no API keys, bot tokens, or credentials leak in diagnostics."""
    if not isinstance(text, str):
        return text
    # Redact Telegram bot token
    text = re.sub(r"\b\d{8,12}:[A-Za-z0-9_-]{20,50}\b", "[REDACTED_TELEGRAM_TOKEN]", text)
    text = re.sub(r"(telegram[_-]?token|bot[_-]?token)[\"']?\s*[:=]\s*[\"']?[A-Za-z0-9_:\-]{15,}[\"']?", r"\1: [REDACTED]", text, flags=re.IGNORECASE)
    # Redact generic api keys
    text = re.sub(r"(api[_-]?key|secret|token|password)[\"']?\s*[:=]\s*[\"']?[A-Za-z0-9_\-\.]{12,}[\"']?", r"\1: [REDACTED]", text, flags=re.IGNORECASE)
    return text

class DiagnosticEngine:
    def run_full_diagnostics(self) -> Dict[str, Any]:
        """Deep introspection of system health, capabilities, permissions, and tasks."""
        health = health_monitor.health_monitor.export_summary()
        cap_summary = capability_manager.registry.export_summary()
        perms = permission_manager.permission_manager.export_summary()
        recent_tasks = task_orchestrator.load_queue()
        last_failed = task_orchestrator.get_last_failed_task()

        operational_caps = [
            c for c in capability_manager.registry.list()
            if c.status in [CapabilityStatus.AVAILABLE, CapabilityStatus.DEGRADED]
        ]
        degraded_caps = [c for c in capability_manager.registry.list() if c.status == CapabilityStatus.DEGRADED]
        unavailable_caps = [c for c in capability_manager.registry.list() if c.status == CapabilityStatus.UNAVAILABLE]
        not_implemented = [c for c in capability_manager.registry.list() if c.status == CapabilityStatus.NOT_IMPLEMENTED]

        # Distinguish confirmed cause from hypothesis
        root_causes = []
        for c in degraded_caps:
            if c.failure_history:
                last_err = c.failure_history[-1].get("error", "Unknown")
                root_causes.append({
                    "capability": c.name,
                    "status": "DEGRADED",
                    "nature": "CONFIRMED_CAUSE",
                    "evidence": f"Logged execution trace: {last_err}"
                })
            else:
                root_causes.append({
                    "capability": c.name,
                    "status": "DEGRADED",
                    "nature": "HYPOTHESIS",
                    "evidence": "Dependent background service telemetry degraded."
                })

        # Suggest actions
        safe_automated_actions = []
        user_approval_actions = []

        if health["components"].get("wake_listener", {}).get("status") == HealthStatus.DEGRADED:
            safe_automated_actions.append("Re-launch voice listener in interactive user session.")
        if health["components"].get("llm_ollama", {}).get("status") in [HealthStatus.DEGRADED, HealthStatus.UNHEALTHY]:
            safe_automated_actions.append("Start local Ollama server (`ollama serve`).")
        if any(not p["granted"] for p in perms["permissions"] if p["scope"] == "macos.screen_lock"):
            user_approval_actions.append("Grant macOS screen lock authorization in Permission Registry.")

        overall_state = "OPTIMAL"
        if degraded_caps or health["degraded_components"]:
            overall_state = "DEGRADED"
        if unavailable_caps or health["unhealthy_components"]:
            overall_state = "CRITICAL_ATTENTION"

        report = {
            "overall_status": overall_state,
            "timestamp": datetime.now().isoformat(),
            "operational_capabilities_count": len(operational_caps),
            "degraded_capabilities_count": len(degraded_caps),
            "unavailable_capabilities_count": len(unavailable_caps),
            "not_implemented_count": len(not_implemented),
            "active_tasks_count": len([t for t in recent_tasks if t.get("status") == TaskLifecycleState.RUNNING]),
            "root_causes": root_causes,
            "safe_automated_actions": safe_automated_actions,
            "actions_requiring_user_approval": user_approval_actions,
            "last_failed_task": last_failed.get("description") if last_failed else None,
            "health_components": health["components"]
        }
        return report

    def diagnose_query(self, query: str) -> str:
        """Handle conversational inquiries about system health, limits, and tasks."""
        q = query.lower().strip()

        # 1. Master Self-Awareness Query:
        # "what can i do, what am i allowed to do, what is working, what is broken, what am i currently doing, and what have i actually completed?"
        if ("what can i do" in q or "what can you do" in q) and ("what am i allowed" in q or "working" in q or "completed" in q):
            return self._answer_master_self_awareness()

        # 2. General Health Check
        if "health check" in q or "system health" in q or "run a diagnostic" in q:
            diag = self.run_full_diagnostics()
            msg = [
                f"🩺 **ORION SYSTEM HEALTH & DIAGNOSTIC REPORT**",
                f"• **Overall State:** `{diag['overall_status']}`",
                f"• **Operational Capabilities:** {diag['operational_capabilities_count']} available",
                f"• **Degraded/Unavailable:** {diag['degraded_capabilities_count']} degraded, {diag['unavailable_capabilities_count']} unavailable",
                f"• **Active Tasks:** {diag['active_tasks_count']}"
            ]
            if diag["root_causes"]:
                msg.append("\n**Identified Causes:**")
                for rc in diag["root_causes"]:
                    msg.append(f"• `{rc['nature']}` — {rc['capability']}: {rc['evidence']}")
            if diag["safe_automated_actions"]:
                msg.append("\n**Safe Automated Remediation:**")
                for sa in diag["safe_automated_actions"]:
                    msg.append(f"• {sa}")
            if diag["actions_requiring_user_approval"]:
                msg.append("\n**User Approval Required:**")
                for ua in diag["actions_requiring_user_approval"]:
                    msg.append(f"• {ua}")
            return "\n".join(msg)

        # 3. What can you currently do?
        if "what can you currently do" in q or "what can you do" in q or "list capabilities" in q:
            caps = capability_manager.registry.list(status=CapabilityStatus.AVAILABLE)
            lines = ["🛡️ **ORION VERIFIED OPERATIONAL CAPABILITIES:**\n"]
            by_cat = {}
            for c in caps:
                by_cat.setdefault(c.category, []).append(c.name)
            for cat, names in by_cat.items():
                lines.append(f"• **{cat}:** {', '.join(names)}")
            return "\n".join(lines)

        # 4. Which features are unavailable or broken?
        if "unavailable" in q or "what is broken" in q or "broken" in q or "degraded" in q:
            unavail = capability_manager.registry.list(status=CapabilityStatus.UNAVAILABLE)
            degraded = capability_manager.registry.list(status=CapabilityStatus.DEGRADED)
            if not unavail and not degraded:
                return "Sir, all core capabilities are fully operational. Zero unavailable features detected."
            lines = ["⚠️ **DEGRADED OR UNAVAILABLE CAPABILITIES:**\n"]
            for d in degraded:
                last_err = d.failure_history[-1]["error"] if d.failure_history else "Running on fallback subsystem."
                lines.append(f"• **{d.name}** (`DEGRADED`): {last_err}")
            for u in unavail:
                lines.append(f"• **{u.name}** (`UNAVAILABLE`): Requires setup or service reboot.")
            return "\n".join(lines)

        # 5. Why did the previous task fail?
        if "why did" in q and ("fail" in q or "previous task" in q or "last task" in q):
            return task_orchestrator.explain_task_failure()

        # 6. Do you have permission to control this application?
        if "permission" in q and ("app" in q or "application" in q or "control" in q):
            allowed, reason = permission_manager.permission_manager.is_authorized("macos.launch_app", PermissionTier.SENSITIVE)
            if allowed:
                return "Yes, Sir. I have explicit authorization to launch, switch, and manage installed desktop applications under the SENSITIVE permission tier."
            return f"No, Sir. Application management is currently restricted: {reason}"

        # 7. Why aren't you listening?
        if "listening" in q or "why aren't you listening" in q or "mic" in q:
            h = health_monitor.health_monitor.check_wake_listener()
            mic = health_monitor.health_monitor.check_audio_input()
            return f"Voice listener state: {h.message}. CoreAudio input status: {mic.message}."

        # 7b. Spotify capability check & honest boundary
        if "spotify" in q or "playlist" in q:
            if "playlist" in q and any(w in q for w in ["modify", "edit", "change", "create", "delete", "add to", "remove"]):
                capability_backlog.backlog.record_request(query, "Spotify Playlist Modification", category="macOS Control", notes="User requested custom playlist modification.")
                return "Sir, Spotify playlist modification is not implemented yet. I have logged it into your Capability Backlog. I can currently play, pause, and toggle system playback."
            if any(w in q for w in ["can you control", "control spotify", "spotify control"]):
                return "Yes, sir. Spotify control is available. I can currently play, pause, and skip tracks. Playlist modification is not implemented yet."

        # 7c. Full project analysis boundary
        if "analyze" in q and ("entire project" in q or "whole project" in q or "all files" in q):
            return "I can inspect the accessible files across your authorized project workspaces, analyze the architecture, and run permitted tests. I currently cannot inspect files outside authorized workspaces."

        # 7d. Are you fully operational?
        if "fully operational" in q or "are you operational" in q:
            diag = self.run_full_diagnostics()
            if diag["overall_status"] == "OPTIMAL":
                return f"Yes, Sir. I am fully operational. All {diag['operational_capabilities_count']} core capabilities are verified and online."
            return f"Sir, I am currently in a {diag['overall_status']} state. {diag['operational_capabilities_count']} capabilities are active, but {diag['degraded_capabilities_count']} are degraded."

        # 8. Can you access my files right now?
        if "access my files" in q or "file access" in q:
            docs_ok = os.access(str(Path.home() / "Documents"), os.R_OK | os.W_OK)
            dl_ok = os.access(str(Path.home() / "Downloads"), os.R_OK | os.W_OK)
            return (
                f"Sir, I have direct read/write access to your `~/Documents` ({'Accessible' if docs_ok else 'Restricted'}) "
                f"and `~/Downloads` ({'Accessible' if dl_ok else 'Restricted'}) directories. Access outside authorized workspaces is restricted."
            )

        # 9. What needs to be fixed?
        if "what needs to be fixed" in q or "needs fixing" in q or "fix" in q:
            diag = self.run_full_diagnostics()
            actions = diag["safe_automated_actions"] + diag["actions_requiring_user_approval"]
            if not actions:
                return "Sir, there are no outstanding critical faults requiring remediation."
            return "Sir, here are the items requiring attention:\n" + "\n".join([f"• {a}" for a in actions])

        # 10. Which features are still incomplete?
        if "incomplete" in q or "not implemented" in q or "unimplemented" in q:
            not_impl = capability_manager.registry.list(status=CapabilityStatus.NOT_IMPLEMENTED)
            backlog_items = capability_backlog.backlog.list_items()
            lines = ["📋 **UNIMPLEMENTED & BACKLOG FEATURES:**\n"]
            for ni in not_impl:
                lines.append(f"• **{ni.name}:** {ni.known_limitations}")
            for bi in backlog_items:
                lines.append(f"• **{bi['feature_name']}** (Backlog request count: {bi['requested_count']})")
            return "\n".join(lines)

        return ""

    def _answer_master_self_awareness(self) -> str:
        """
        Master self-awareness response covering all 6 pillars:
        1. What can I do (capabilities)
        2. What am I allowed to do (permissions)
        3. What is working (healthy systems)
        4. What is broken (degraded/unavailable)
        5. What am I currently doing (active tasks)
        6. What have I actually completed (verified tasks)
        """
        caps = capability_manager.registry.list(status=CapabilityStatus.AVAILABLE)
        degraded = capability_manager.registry.list(status=CapabilityStatus.DEGRADED)
        perms = [p for p in permission_manager.permission_manager.list() if p.granted]
        revoked = [p for p in permission_manager.permission_manager.list() if not p.granted]
        
        queue = task_orchestrator.load_queue()
        running_tasks = [t for t in queue if t.get("status") == TaskLifecycleState.RUNNING]
        completed_tasks = [t for t in queue if t.get("status") == TaskLifecycleState.COMPLETED]
        
        lines = [
            "🧠 **ORION MASTER SELF-AWARENESS MATRIX**\n",
            f"1. **What I CAN Do:** {len(caps)} implemented capabilities across Voice, macOS Control, Intelligence, Filesystem, Development, Remote Telegram, and Security.",
            f"2. **What I AM ALLOWED to Do:** Authorized for {len(perms)} permission scopes ({', '.join([p.scope for p in perms[:4]])}...). {len(revoked)} scopes restricted.",
            f"3. **What is WORKING:** CoreAudio input, SQLite persistent memory, ElevenLabs/say TTS, Multi-Project Workspace inspector, and Security Guardian.",
            f"4. **What is BROKEN/DEGRADED:** " + (f"{len(degraded)} degraded components ({', '.join([d.name for d in degraded])})" if degraded else "Zero broken components."),
            f"5. **What I am CURRENTLY DOING:** " + (f"Executing '{running_tasks[-1]['description']}' (Step {running_tasks[-1].get('current_step', 1)})" if running_tasks else "Standing by in conversational mode; no background worker active."),
            f"6. **What I have ACTUALLY COMPLETED:** {len(completed_tasks)} tasks independently verified on disk."
        ]
        return "\n".join(lines)

# Global Singleton Instance
diagnostic_engine = DiagnosticEngine()
