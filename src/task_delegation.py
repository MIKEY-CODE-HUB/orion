#!/usr/bin/env python3
"""
ORION Task Delegation & Multi-Agent Execution Subsystem (Milestone M2)
Enforces Blueprint Invariants:
- Agents operate in scoped workspaces and cannot self-expand permissions.
- Hierarchical task DAG (parent_id, child subtasks).
- Inherited policy boundaries (filesystem confinement, permission gates).
- Evidence and receipt aggregation for parent tasks.
"""
import sys
import uuid
import time
from pathlib import Path
from dataclasses import dataclass, field, asdict
from datetime import datetime
from typing import List, Dict, Optional, Any, Tuple

# Add src to path
SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from task_state import TaskLifecycleState
from filesystem_policy import filesystem_policy, PolicyDecision
import capability_registry


@dataclass
class AgentProfile:
    id: str
    name: str
    role: str
    model_profile: str = "fast_local"  # 'fast_local', 'deep_reasoning', etc.
    allowed_capabilities: List[str] = field(default_factory=list)
    policy_scope: Dict[str, Any] = field(default_factory=dict)
    state: str = "IDLE"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class DelegatedSubtask:
    id: str
    parent_task_id: str
    assigned_agent_id: str
    goal: str
    capability_id: str
    parameters: Dict[str, Any]
    status: str = TaskLifecycleState.QUEUED
    receipt: Optional[Dict[str, Any]] = None
    verification: Optional[str] = None
    error: Optional[str] = None
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    started_at: Optional[str] = None
    completed_at: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class DelegationEngine:
    """
    Coordinates agent registration, task delegation, permission enforcement,
    and structured outcome verification.
    """

    def __init__(self):
        self._agents: Dict[str, AgentProfile] = {}
        self._delegated_tasks: Dict[str, DelegatedSubtask] = {}
        self._initialize_default_agents()

    def _initialize_default_agents(self):
        """Pre-populate core specialist agents."""
        agents = [
            AgentProfile(
                id="agent_filesystem_worker",
                name="Filesystem Worker Agent",
                role="Executes read-only folder inspection, downloads organization, and artifact validation.",
                model_profile="fast_local",
                allowed_capabilities=["inspect_project_folder", "organize_downloads"],
                policy_scope={"read_only": True, "strict_roots": True},
            ),
            AgentProfile(
                id="agent_researcher",
                name="Deep Research Specialist",
                role="Gathers web intelligence, extracts citations, and compiles research dossiers.",
                model_profile="deep_reasoning",
                allowed_capabilities=["research_report", "web_search"],
                policy_scope={"require_citations": True},
            ),
            AgentProfile(
                id="agent_engineer",
                name="Engineering & Antigravity Specialist",
                role="Interfaces with local Antigravity CLI and performs project workspace telemetry.",
                model_profile="deep_reasoning",
                allowed_capabilities=["inspect_project", "antigravity_delegate"],
                policy_scope={"require_workspace_auth": True},
            ),
            AgentProfile(
                id="agent_general_assistant",
                name="General Operations Agent",
                role="Handles system telemetry, reminders, media control, and status reporting.",
                model_profile="fast_local",
                allowed_capabilities=["lock_system", "manage_app"],
                policy_scope={},
            ),
        ]
        for a in agents:
            self._agents[a.id] = a

    def register_agent(self, profile: AgentProfile):
        """Register a new specialist agent."""
        self._agents[profile.id] = profile

    def get_agent(self, agent_id: str) -> Optional[AgentProfile]:
        """Retrieve agent profile by ID."""
        return self._agents.get(agent_id)

    def list_agents(self) -> List[AgentProfile]:
        """List all active agent profiles."""
        return list(self._agents.values())

    def delegate_subtask(
        self,
        parent_task_id: str,
        goal: str,
        capability_id: str,
        parameters: Dict[str, Any],
        assigned_agent_id: str,
    ) -> DelegatedSubtask:
        """
        Decomposes parent work into a delegated child subtask.
        Strictly enforces:
        1. Agent capability authorization (cannot self-expand permissions).
        2. Policy bounds inheritance (e.g. filesystem roots).
        3. Receipt capture and independent verification.
        """
        subtask_id = f"subtask_{int(time.time())}_{uuid.uuid4().hex[:6]}"
        now = datetime.now().isoformat()

        subtask = DelegatedSubtask(
            id=subtask_id,
            parent_task_id=parent_task_id,
            assigned_agent_id=assigned_agent_id,
            goal=goal,
            capability_id=capability_id,
            parameters=parameters,
            status=TaskLifecycleState.QUEUED,
            created_at=now,
        )
        self._delegated_tasks[subtask_id] = subtask

        # 1. Verify Agent Exists
        agent = self.get_agent(assigned_agent_id)
        if not agent:
            subtask.status = TaskLifecycleState.BLOCKED
            subtask.error = f"Assigned agent '{assigned_agent_id}' does not exist."
            return subtask

        # 2. Verify Agent is Authorized for Capability
        if capability_id not in agent.allowed_capabilities:
            subtask.status = TaskLifecycleState.BLOCKED
            subtask.error = (
                f"Agent '{agent.name}' ({agent.id}) is not authorized to execute "
                f"capability '{capability_id}'. Allowed: {agent.allowed_capabilities}"
            )
            return subtask

        # 3. Enforce Filesystem Policy if operation targets disk
        if capability_id == "inspect_project_folder":
            folder_path = parameters.get("folder_path")
            decision: PolicyDecision = filesystem_policy.validate_target_path(folder_path)
            if not decision.allowed:
                subtask.status = TaskLifecycleState.BLOCKED
                subtask.error = f"Policy Gate Denied: {decision.reason}"
                return subtask

        # 4. Execute Subtask
        subtask.status = TaskLifecycleState.RUNNING
        subtask.started_at = datetime.now().isoformat()

        try:
            handler = capability_registry.CAPABILITIES.get(capability_id)
            if not handler:
                raise ValueError(f"Capability handler '{capability_id}' not found in registry.")

            result = handler(**parameters)

            if isinstance(result, dict) and not result.get("success", True):
                subtask.status = TaskLifecycleState.FAILED
                subtask.error = result.get("message", "Capability execution indicated failure.")
                subtask.receipt = result.get("receipt")
                subtask.verification = result.get("verification_result")
                return subtask

            # P0 FIX: Strictly differentiate execution outcome from independent verification.
            # Never default unverified operations to "VERIFIED_SUCCESS".
            subtask.completed_at = datetime.now().isoformat()
            if isinstance(result, dict):
                subtask.receipt = result.get("receipt")
                v_res = result.get("verification_result")
                if v_res and "VERIFIED_SUCCESS" in v_res:
                    subtask.verification = v_res
                    subtask.status = TaskLifecycleState.COMPLETED
                elif v_res and "VERIFICATION_FAILED" in v_res:
                    subtask.verification = v_res
                    subtask.status = TaskLifecycleState.FAILED
                    subtask.error = f"Independent verification failed: {v_res}"
                elif v_res:
                    subtask.verification = f"UNVERIFIED: {v_res}"
                    subtask.status = TaskLifecycleState.COMPLETED
                else:
                    subtask.verification = "UNVERIFIED: Capability completed execution without independent verification evidence."
                    subtask.status = TaskLifecycleState.COMPLETED
            else:
                subtask.receipt = {"output": str(result)}
                subtask.verification = "UNVERIFIED: Non-structured result returned; no independent verifier executed."
                subtask.status = TaskLifecycleState.COMPLETED

        except Exception as e:
            subtask.status = TaskLifecycleState.FAILED
            subtask.error = str(e)

        return subtask


# Global singleton instance
delegation_engine = DelegationEngine()
