# ORION — Architectural Decision Records (ADRs)
**Milestones:** M0 & M1  
**Status:** ACCEPTED & RATIFIED  

---

## ADR 001: Preservation of the Existing Python 3.13 / SQLite / JSON Queue Stack

### Context
The blueprint proposed evaluating durable workflow engines (e.g. Temporal, Redis, PostgreSQL) and multi-language client frameworks (Tauri 2, Swift). The initial repository audit revealed an existing, mature Python 3.13 implementation with a robust dual-layer persistence model:
1. Relational long-term memory in SQLite (`orion_memory.db`).
2. High-speed, atomic JSON task queue with explicit state machines (`task_queue.json`).
3. 65 existing automated tests verifying this exact architecture.

### Decision
Preserve the existing Python 3.13 runtime, SQLite memory, and atomic JSON state queue. Do not introduce heavy external server dependencies (Redis, Celery, Temporal, or Docker) for Milestone M1.

### Consequences
- **Positive:** Zero added operational complexity or daemon dependencies; instant zero-overhead startup (<0.05s); complete backward compatibility with all 10 existing test suites; works natively within Apple Silicon macOS.
- **Negative:** For ultra-high concurrency (hundreds of parallel tasks), atomic JSON file writes would encounter lock contention; this will be addressed in M3 if parallel worker pools are introduced.

---

## ADR 002: Filesystem Allowed Roots Policy Implementation

### Context
Prior to M1, permission checks verified coarse functional scopes (`filesystem.write`, `filesystem.downloads`) but did not constrain the target filesystem path. To meet architectural invariants and ensure agent confinement, any filesystem read or write must be verified against an approved root allowlist before any filesystem I/O occurs.

### Decision
Implement `FilesystemPolicy` in `src/filesystem_policy.py`:
1. Maintain an allowlist of approved roots:
   - User's primary Orion repository (`/Users/mikey/orion`)
   - Registered project workspaces (`persistent_memory.list_projects()`)
   - User document spaces: `~/Documents`, `~/Desktop`, `~/Downloads`
   - Explicit temporary directory for verified task runs (`/tmp/orion_test_*`)
2. Prohibit access to sensitive system paths:
   - `/System`, `/Library`, `/etc`, `/var`, `/private`, `/usr`, `/bin`, `/sbin`
   - Root filesystem `/`
   - Hidden dotfile root paths (e.g., `~/.ssh`, `~/.aws`, `~/.gnupg`)
3. Enforce canonicalization via `os.path.realpath` to defeat symlink traversal and `..` escape attacks.

### Consequences
- **Positive:** Hardened security boundary; verifiable denial for out-of-scope paths; clear error diagnostics when an unauthorized path is requested.
- **Negative:** Any new project or directory intended for Orion inspection must be explicitly registered via `project_manager` or added to the allowed roots policy.

---

## ADR 003: Registered `inspect_project_folder` Capability with Typed Contracts

### Context
Existing project inspection (`capability_registry.inspect_project`) was specialized for Git repos with pre-seeded names and returned a free-form dictionary. The M1 milestone requires a formal read-only capability that inspects any approved folder, provides typed contracts, and emits a structured execution receipt.

### Decision
Create `src/folder_inspector.py` providing:
1. `InspectFolderInput`: strictly typed parameters (`folder_path: str`, `max_depth: int = 2`, `include_hidden: bool = False`).
2. `FolderInspectionReceipt`: comprehensive execution artifact detailing file count, directory count, total bytes, top-level entries, git telemetry, and a deterministic SHA256 observation fingerprint.
3. Registration in `capability_manager.py` under ID `capability.inspect_project_folder` in the `Filesystem` category with `ROUTINE` security tier.

### Consequences
- **Positive:** Decoupled, testable vertical slice; reproducible observations; unambiguous receipt structure.
- **Negative:** Adds a specialized inspection module alongside legacy `inspect_project`; legacy inspection is preserved for backward compatibility.

---

## ADR 004: Independent Verifier Pattern for Filesystem Operations

### Context
Invariant #3 dictates that a success claim requires a tool receipt AND explicit verification evidence. Self-reporting by the executing tool is insufficient.

### Decision
Implement `verify_folder_inspection_receipt` in `src/folder_inspector.py`:
1. The verifier receives the execution receipt and independently inspects the target directory on disk.
2. Checks:
   - Does the canonical path exist on disk and is it a directory?
   - Do the sampled entries in the receipt exist on disk with identical entry types (file vs dir)?
   - Does the recalculated observation fingerprint match the receipt's fingerprint?
3. If all checks pass, the task state transitions to `COMPLETED` and the verification outcome is recorded in `task["verification_result"]`.
4. If any check fails, the task state transitions to `FAILED` with an explicit reason.

### Consequences
- **Positive:** Eliminates hallucinated completions; guarantees that "COMPLETED" strictly means "physically observed and verified on disk".
- **Negative:** Slight CPU/IO overhead to re-verify entries; negligible for directory structures with thousands of files (<5ms).

---

## ADR 005: Task Idempotency and Deduplication Strategy

### Context
Submitting the same user request repeatedly or retrying a transient failure must not result in duplicate task executions, redundant state mutations, or double side effects.

### Decision
Add an `idempotency_key` field to `TaskExecutionRecord`:
1. `idempotency_key = sha256(f"{intent}:{normalized_params}")`.
2. When `create_task()` or `plan_and_execute_task()` is invoked with an `idempotency_key`:
   - If an existing task with the same key has state `COMPLETED`, return the cached execution result.
   - If an existing task with the same key is `QUEUED` or `RUNNING`, return the active task rather than spawning a duplicate.
   - If the task failed or is retried, allow re-execution with an incremented `retries` counter.

### Consequences
- **Positive:** Enforces idempotency across repeated requests; safe CLI and UI re-triggers.
- **Negative:** Tasks that are intentionally intended to run again on the same path require a distinct timestamp or forced refresh parameter.

---

## ADR 006: Provider-Neutral Model Adapter with Deterministic Offline Fallback

### Context
Milestone M2 requires model abstraction to decouple Orion from specific LLM engines (Ollama or cloud APIs) while supporting structured tool calling and preventing unhandled crashes when external endpoints or local sockets are restricted.

### Decision
Implement `UnifiedModelAdapter` in `src/model_adapter.py` supporting `OllamaModelProvider`, `OpenAICompatibleProvider`, and a `DeterministicMockProvider`. The adapter executes a priority fallback chain (Cloud -> Local Edge -> Mock Fallback) and logs telemetry to SQLite.

### Consequences
- **Positive:** Zero unhandled crashes during offline or sandboxed test runs; seamless transition between local Qwen models and cloud frontier models; structured JSON schemas for tool calling.
- **Negative:** Mock provider replies are deterministic and template-based when no live engine is reachable.

---

## ADR 007: Scoped Persistent Memory Namespaces with Sensitivity and Validity

### Context
Orion requires memory separation across global user preferences, project-specific architectures, and ephemeral session states, with sensitivity filtering (PUBLIC, INTERNAL, CONFIDENTIAL) and deprecation without data destruction.

### Decision
Add the `scoped_memories` table to SQLite (`persistent_memory.py`) and high-level manager `src/memory_namespaces.py`. Memory entries contain `id`, `owner_scope`, `kind`, `content`, `provenance`, `validity`, `sensitivity`, and `metadata`. Active queries filter out `DEPRECATED` memories, while search and context injection enforce word/token budgets.

### Consequences
- **Positive:** Project memories remain strictly isolated from global preferences; sensitive data can be filtered before prompt injection; full auditability of memory provenance.
- **Negative:** Complex multi-entity graph queries still require SQL joins; suitable for key-value and text memory without needing heavy vector databases for M2.

---

## ADR 008: Specialist Agent Roster and Capability Confinement

### Context
Invariant #4 mandates that agents operate in scoped workspaces and cannot self-expand permissions. A subagent must not execute operations outside its approved capability roster or violate parent task policy bounds.

### Decision
Implement `DelegationEngine` in `src/task_delegation.py` defining specialist agent profiles (`agent_filesystem_worker`, `agent_researcher`, `agent_engineer`, `agent_general_assistant`). Delegated subtasks (`DelegatedSubtask`) must match the agent's allowed capabilities and inherit parent filesystem policies. Unauthorized capability calls or path boundary violations are immediately transitioned to `BLOCKED`.

### Consequences
- **Positive:** Defense-in-depth security boundary; complete containment of autonomous agent actuators; child subtasks link back to parent tasks with verifiable execution receipts.
- **Negative:** New agent roles must be explicitly declared and registered with their allowed capabilities before delegating work to them.

---

## ADR 009: P0 Model Adapter Fail-Closed Invariant & Verification Decoupling

### Context
Review of GitHub Issue #1 highlighted two P0 architectural risks:
1. The model adapter's mock fallback could mask silent inference provider failures in production.
2. In the delegation engine, successful tool execution was occasionally conflated with verified success ("VERIFIED_SUCCESS"), violating Invariant #3.

### Decision
1. In `src/model_adapter.py`, enforce strict fail-closed behavior: `allow_mock: bool = False` by default. In production mode (`ORION_TEST_MODE` unset), when live providers are offline, the adapter raises `RuntimeError` rather than silently defaulting to mock responses. Mock generation is strictly gated behind `allow_mock=True` or `ORION_TEST_MODE=1`.
2. In `src/task_delegation.py`, strictly decouple tool execution from independent verification. If a capability returns without independent verification evidence, its status is recorded as `COMPLETED` but its verification field is explicitly prefixed with `UNVERIFIED:` and never marked `VERIFIED_SUCCESS`. If independent verification fails, the task status is set to `FAILED`.

### Consequences
- **Positive:** Truth in model availability; zero false-positive completions; transparent diagnostics when external services degrade.
- **Negative:** Calls in production fail immediately if no live model provider is configured and available.

---

## ADR 010: Filesystem Policy Authority Guard & Immutable Security Audit

### Context
`FilesystemPolicy.add_allowed_root` allowed any internal caller to dynamically expand allowed filesystem roots without authority verification, path canonicalization, or audit logging, presenting an escalation vulnerability.

### Decision
Enhance `add_allowed_root` in `src/filesystem_policy.py`:
1. Enforce caller authority check (`caller_authority in ['Sir', 'ADMIN', 'SUPERVISOR', 'LOCAL_TEST']`). Unauthorized callers raise `PermissionError`.
2. Canonicalize target path via `os.path.realpath(os.path.expanduser(path))`.
3. Explicitly reject root filesystem (`/`) and protected system directories (`/System`, `/Library`, `/etc`, `/usr`, etc.).
4. Explicitly reject sensitive user credential paths (`~/.ssh`, `~/.aws`, `~/.gnupg`).
5. Verify path exists on disk as a directory.
6. Emit structured, immutable security audit events into `security_audit.jsonl` via `security_audit.py`.

### Consequences
- **Positive:** Tamper-evident, auditable root expansions; programmatic prevention of agent privilege escalation.
- **Negative:** Callers expanding roots must pass valid caller authority credentials and audit reasons.

---

## ADR 011: Transactional SQLite Task Store with Atomic Worker Claims and DAG Dependencies

### Context
Ad-hoc JSON file writing for task persistence was prone to race conditions, partial writes, and lacked ACID guarantees under multi-worker concurrency. Furthermore, complex tasks require Directed Acyclic Graph (DAG) dependency tracking, worker lease expiration, and automatic restart recovery.

### Decision
Implement `DurableTaskStore` in `src/durable_task_store.py`:
1. Use SQLite WAL mode with `BEGIN IMMEDIATE` transactions for zero-concurrency races.
2. Store tasks in the `durable_tasks` table with full schema support (id, parent_id, dependencies, claims, leases, receipts, verifications).
3. Implement `atomic_claim_task()` to acquire tasks whose DAG dependencies (`depends_on`) are all in `COMPLETED` status. If any dependency is `FAILED` or `BLOCKED`, the downstream task transitions to `BLOCKED`.
4. Provide worker lease expiration (`claim_lease_expires_at`) and heartbeat extensions (`heartbeat()`).
5. Provide atomic synchronization to `task_queue.json` using `fcntl.flock` and temporary file replacement to maintain backward compatibility with external UI and CLI readers.

### Consequences
- **Positive:** True ACID durability on local disk; safe multi-worker concurrency without external server dependencies (Redis/Temporal); automatic deadlock and race condition prevention.
- **Negative:** Synchronization to JSON incurs a small atomic write overhead on task state transitions.

---

## ADR 012: Transitive Cascading Cancellation and Antigravity Worktree Isolation

### Context
1. In hierarchical and DAG task structures, cancelling a parent task must reliably cancel all downstream dependents and child subtasks across arbitrary dependency depths.
2. Delegating software engineering tasks to the Antigravity CLI (`agy`) requires protecting the user's primary working tree and git branch from experimental or failing code modifications.

### Decision
1. In `src/durable_task_store.py`, implement transitive cascading cancellation in `cancel_task(task_id, cascade=True)` using a breadth-first traversal over child subtasks and downstream DAG dependents.
2. In `src/antigravity_bridge.py`, implement `create_isolated_worktree()` and `cleanup_isolated_worktree()` using `git worktree add -b <ephemeral-branch> <worktree-path> HEAD`. Engineering tasks are executed strictly inside the ephemeral worktree. Upon task completion, `verify_antigravity_receipt()` independently validates CLI exit codes and output artifacts before worktree pruning.

### Consequences
- **Positive:** Clean cancellation semantics across entire task graphs; total isolation of autonomous code generation; zero pollution of the developer's active workspace.
- **Negative:** Worktree creation requires git-managed repositories; falls back to directory copies for non-git folders.
