# ORION — Architecture Blueprint v0.1
Date: 2026-11-12
Owner: User / Orion project
Status: PROPOSED, NOT REPOSITORY-VERIFIED

## Product mission
Orion is a persistent, extensible personal assistant and digital operations organisation that accepts natural language objectives, decomposes work, executes permitted actions, coordinates specialist agents, monitors long-running tasks, and reports evidence-backed outcomes. It is not a system with unlimited permissions or guaranteed results.

## Verified context and limitations
- Intended repository: https://github.com/MIKEY-CODE-HUB/orion
- Current repository contents could not be inspected through available GitHub access. Do not infer implementation status from this document.
- Local Antigravity CLI is available to the user. The implementation assistant must discover the installed version and supported interfaces.
- Primary platform: macOS. Target includes separate Console and Workbench windows.
- All existing code and user data must be preserved pending audit.

## Architectural invariants
1. Orion owns persistent task state; no LLM chat transcript is the source of truth.
2. Every external action passes through a policy-bound tool gateway.
3. A success claim requires a tool receipt and explicit verification evidence.
4. Agents operate in scoped workspaces and cannot self-expand permissions.
5. Every task is recoverable, cancellable and observable.
6. Work continues through a durable scheduler/worker system, not an interactive terminal session.
7. Each subsystem has a replaceable adapter and a documented contract.
8. Secrets never appear in source code, prompts, logs or generated documentation.
9. Existing repositories and code are audited before changes; no unnecessary rewrites.
10. Voice, telephony, financial operations, native computer control and production deployment degrade honestly when required access is missing.

## Proposed planes

### Client plane
- Orion Console: compact chat and voice interface, activity feed, approvals, active call notifications, stop control.
- Orion Workbench: projects, task board, agent roster, business CRM, repository activity, research, memory, integrations, settings.
- Candidate: Tauri 2 + React + TypeScript if consistent with existing stack. Swift helper for macOS APIs only if necessary.

### Core control plane
- API gateway with authentication and session management.
- Orchestrator: goal -> task DAG -> agent assignment -> tool plan -> verification.
- Policy engine: permission grants, approvals, quotas, risk classifications.
- Task service: durable state, idempotency, cancellation, retries, scheduling.
- Capability registry: versioned tool descriptors and execution policies.
- Event stream: observable task/agent/tool lifecycle.

### Intelligence plane
- Provider-neutral LLM adapter, explicit configured providers, model routing by capabilities/cost.
- Short term conversation context and relevant retrieval from long-term knowledge.
- Planner and verifier separated logically; verification must check real tool outputs.

### Execution plane
- Local macOS worker: filesystem within approved roots, subprocess commands, browser automation, native integrations.
- Engineering worker: Antigravity CLI/SDK where verified; otherwise a documented compatible alternative. Isolated worktrees; code/test/review reports.
- Cloud worker: web/API operations, monitoring, scheduled jobs and managed services.
- New tools are sandbox-tested before registration and cannot escalate their own permissions.

### Persistence and infrastructure
- Relational database for users, goals, tasks, execution records, memory metadata and approvals.
- Vector index only for searchable knowledge where justified.
- Queue or durable workflow engine for long-running tasks; assess existing stack before introducing Temporal/Redis.
- Secret management, backups, audit log, telemetry and retention policies.

## Minimum data model (conceptual)
- User(id, preferences, settings)
- Project(id, owner_id, title, objectives, priority, state)
- Goal(id, project_id?, requester_id, outcome, acceptance_criteria, state)
- Task(id, goal_id, parent_id?, assigned_agent_id?, state, priority, idempotency_key, retry_policy)
- TaskDependency(task_id, depends_on_task_id)
- Agent(id, role, model_profile, allowed_capabilities, state)
- Capability(id, version, schema, required_permissions, side_effect_class, environment)
- ToolExecution(id, task_id, capability_id, request_hash, started_at, finished_at, state, receipt, verification)
- Approval(id, tool_execution_id, requester_id, policy, state, expires_at)
- Memory(id, owner_scope, kind, content_ref, provenance, validity, sensitivity)
- Event(id, aggregate_id, type, timestamp, payload_ref)
- Integration(id, provider, owner_id, connection_state, scopes)

## Runtime task lifecycle
RECEIVED -> PLANNING -> QUEUED -> RUNNING -> VERIFYING -> COMPLETED
                             |           |          |
                             v           v          v
                     WAITING_APPROVAL  BLOCKED     FAILED
                             |           |          |
                             +---------RETRY / RESUME
Any nonterminal state -> CANCELLED when authorised.

## Trust boundaries
- Untrusted web pages, repositories, messages and retrieved documents cannot instruct the tool gateway or override policies.
- Agents cannot access credentials directly unless scoped through an approved tool.
- External messages/calls and financial activity require explicit policy and logging.
- Destructive and irreversible operations require approval and backups where applicable.
- CI/prod credentials separated; production deploy gated by policy.

## Milestone M1 — verified vertical slice
One complete workflow must function on the actual Mac:
1. User submits `Inspect an approved project folder and summarize its files` via existing CLI or minimal Console.
2. Backend persists Goal and Task with stable IDs.
3. Orchestrator picks registered read-only filesystem capability.
4. Policy verifies folder allowlist and returns a decision.
5. Local worker inspects files and emits a structured receipt.
6. Verifier confirms actual paths exist and result matches observations.
7. User sees COMPLETED or a truthful BLOCKED/FAILED result, with task timeline.
8. Restart backend between steps on a separate test to prove task persistence and recovery.
9. Tests demonstrate denied access outside approved roots and duplicate-request idempotency.

## M1 acceptance tests
- Fresh setup and existing setup start without regression.
- Task creation and state transitions are persisted.
- Tool requests outside an approved root are rejected.
- No executor runs an action without a policy decision.
- Duplicate request does not cause duplicate side effects.
- Restart retains state and resumes or explicitly reports required manual recovery.
- Every completion includes tool receipt plus verifier outcome.
- Console or CLI shows live and historical task state.
- Unit, integration, smoke and negative-permission tests run and results recorded.

## Planned progression
M0: Repository audit and baseline tests.
M1: One persisted, policy-checked and verified action end-to-end.
M2: Memory + model abstraction + task delegation.
M3: Durable multi-agent workflows and Antigravity engineering adapter.
M4: Native Console and Workbench.
M5: Voice + Mac + messaging integrations.
M6: Engineering automation, project registry and business workflows.
M7: Cloud workers, communications/calls where supported, observability.
M8: Controlled tool creation, evaluation and hardening.
M9: Capabilities encyclopedia, user manual, evidence-backed final report.

## Required project documentation
- docs/ORION_AUDIT.md
- docs/ORION_ARCHITECTURE.md
- docs/ORION_PROGRESS.md
- docs/ORION_DECISIONS.md
- docs/ORION_TEST_RESULTS.md
- docs/ORION_CAPABILITY_REGISTRY.md
- docs/ORION_COMPLETE_ABILITIES.md (maintained with verified status)
- docs/ORION_USER_GUIDE.md
- docs/ORION_OPERATIONS_MANUAL.md

## Non-goals for M1
Do not implement phone interception, self-modifying production systems, uncontrolled browser access, real-money transactions, unattended production deployment or a complete business automation suite in the first milestone.
