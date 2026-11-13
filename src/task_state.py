#!/usr/bin/env python3
"""
ORION Task Lifecycle & State Machine
Enforces explicit task execution awareness:
QUEUED → PLANNING → AWAITING_APPROVAL → RUNNING → VERIFYING → COMPLETED
Also handles: FAILED, BLOCKED, CANCELLED, PAUSED, RECOVERING.
"""
from dataclasses import dataclass, field, asdict
from typing import List, Dict, Optional, Any
from datetime import datetime

class TaskLifecycleState:
    QUEUED = "QUEUED"
    PLANNING = "PLANNING"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    RUNNING = "RUNNING"
    VERIFYING = "VERIFYING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    BLOCKED = "BLOCKED"
    CANCELLED = "CANCELLED"
    PAUSED = "PAUSED"
    RECOVERING = "RECOVERING"

@dataclass
class TaskStep:
    step_number: int
    description: str
    capability_id: Optional[str] = None
    status: str = TaskLifecycleState.QUEUED
    output: Optional[str] = None
    error: Optional[str] = None
    started_at: Optional[str] = None
    completed_at: Optional[str] = None

@dataclass
class TaskExecutionRecord:
    task_id: str
    original_request: str
    interpreted_intent: str
    selected_capabilities: List[str] = field(default_factory=list)
    required_permissions: List[str] = field(default_factory=list)
    plan: List[Dict[str, Any]] = field(default_factory=list)
    current_step_index: int = 0
    completed_steps: List[Dict[str, Any]] = field(default_factory=list)
    pending_steps: List[Dict[str, Any]] = field(default_factory=list)
    errors: List[Dict[str, Any]] = field(default_factory=list)
    retries: int = 0
    approvals: List[Dict[str, Any]] = field(default_factory=list)
    verification_results: Optional[Dict[str, Any]] = None
    final_output_path: Optional[str] = None
    state: str = TaskLifecycleState.QUEUED
    idempotency_key: Optional[str] = None
    execution_receipt: Optional[Dict[str, Any]] = None
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    updated_at: Optional[str] = field(default_factory=lambda: datetime.now().isoformat())

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
