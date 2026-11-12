# ORION — System Architecture Specification (M0/M1)
**Date:** 2026-11-12  
**Status:** ACTIVE SPECIFICATION & BLUEPRINT RECONCILIATION  
**Target Hardware:** Apple Silicon M4, 16 GB Unified Memory  
**Host OS:** macOS Sequoia 15.7.4  

---

## 1. Architectural Philosophy & Invariants

ORION is an autonomous, persistent personal AI operating system designed to run locally on Apple Silicon macOS. It is governed by ten core architectural invariants derived from the architecture blueprint and confirmed by the repository audit:

1. **Persistent Task State:** Orion owns persistent task state in SQLite and structured durable queues (`task_queue.json`). No LLM chat transcript or volatile memory buffer is the source of truth.
2. **Policy-Bound Tool Gateway:** Every external actuator passes through an explicit permission and policy gate before execution.
3. **Evidence-Backed Verification:** A success claim strictly requires a verifiable tool receipt and independent confirmation of disk/system observations.
4. **Scoped Workspaces:** Agents and executors operate strictly within policy-approved directory roots and cannot self-expand permissions.
5. **Recoverability & Observability:** Every task is recoverable across application restarts, cancellable by the user, and observable via persistent timelines.
6. **Durable Worker Execution:** Work continues through durable background task supervision, not transient terminal sessions.
7. **Replaceable Adapters:** Subsystems (LLM engines, speech synthesizers, storage engines) have decoupled contracts and documented interfaces.
8. **Strict Redaction of Secrets:** API keys and credentials are never stored in version control, logs, diagnostics, or documentation.
9. **Preservation of Working Infrastructure:** New capabilities build upon verified components rather than duplicating functional subsystems.
10. **Honest Degradation:** Voice, remote messaging, local models, and external APIs degrade truthfully when dependencies or credentials are unavailable.

---

## 2. Blueprint vs. Reality Reconciliation

The proposed architecture blueprint (`ORION_ARCHITECT_BLUEPRINT.md`) defines five conceptual planes. Below is the exact mapping between the blueprint's proposed planes and the actual repository implementation:

```mermaid
graph TD
    subgraph Client_Plane [Client Plane]
        CLI["Master CLI (/Users/mikey/.local/bin/orion)"]
        HOTKEY["Hotkey Listener (Tab+O / orion_hotkey.py)"]
        DASH["FastAPI Holographic HUD (port 8420 / orion_dashboard.py)"]
        TG["Telegram Bot (/Users/mikey/orion/src/telegram_bot.py)"]
    end

    subgraph Control_Plane [Core Control Plane]
        CORE["Intent Dispatcher (orion_core.py)"]
        SESSION["Session Context & Language (orion_session.py)"]
        ORCH["Task Orchestrator (task_orchestrator.py)"]
        POLICY["Filesystem Policy Gate (filesystem_policy.py)"]
        PERM["Permission Manager (permission_manager.py)"]
        CAP_REG["Capability Registry (capability_manager.py)"]
        DIAG["Diagnostic Engine (diagnostic_engine.py)"]
    end

    subgraph Intelligence_Plane [Intelligence Plane]
        ROUTER["Model Router (model_router.py)"]
        SPARRING["Pedagogy & Sparring Engine (sparring_engine.py)"]
        RESEARCH["Web Researcher (web_researcher.py)"]
        AGY["Antigravity CLI Bridge (antigravity_bridge.py)"]
    end

    subgraph Execution_Plane [Execution Plane]
        INSPECT_FOLDER["Folder Inspector Capability (folder_inspector.py)"]
        DOWNLOADS["Downloads Organizer (downloads_organizer.py)"]
        PROJ_MGR["Workspace Manager (project_manager.py)"]
        APP_MGR["macOS App Orchestrator (osascript / open)"]
        SEC_GUARD["SEP Security Guardian (security_guardian.swift)"]
    end

    subgraph Persistence_Plane [Persistence & Storage Plane]
        SQLITE["SQLite Persistent Memory (~/.openjarvis/.state/orion_memory.db)"]
        TASK_Q["Durable Task Queue (~/.openjarvis/.state/task_queue.json)"]
        AUDIT_LOG["Append-Only Security Audit (~/.openjarvis/.state/security_audit.jsonl)"]
        ENV_VAULT["Credential Vault (~/.openjarvis/.env chmod 600)"]
    end

    CLI --> CORE
    HOTKEY --> CORE
    TG --> CORE
    DASH --> ORCH
    CORE --> ORCH
    ORCH --> POLICY
    ORCH --> PERM
    POLICY --> INSPECT_FOLDER
    ORCH --> CAP_REG
    ORCH --> TASK_Q
    ORCH --> SQLITE
    INSPECT_FOLDER --> Persistence_Plane
```

### Detailed Reconciliation Details:
* **Client Plane:** Currently fulfilled by the global macOS CLI (`/Users/mikey/.local/bin/orion`), the global `Tab+O` hotkey daemon, and the FastAPI HUD dashboard on port 8420. The proposed Tauri 2 desktop app remains planned for Milestone M4.
* **Control Plane:** Fulfilled by `orion_core.py`, `task_orchestrator.py`, `permission_manager.py`, and `capability_manager.py`. For M1, `src/filesystem_policy.py` is introduced to provide strict filesystem allowed root validation, avoiding any external framework bloat.
* **Intelligence Plane:** Fulfilled by `model_router.py` (dispatching between Qwen 1.5B fast and Qwen 9B deep models) and `sparring_engine.py`.
* **Execution Plane:** Fulfilled by `folder_inspector.py` (M1 vertical slice), `downloads_organizer.py`, `security_guardian`, and `antigravity_bridge.py`.
* **Persistence Plane:** Relational state resides in SQLite (`orion_memory.db`) with fast, transactional task lifecycle storage in `task_queue.json`.

---

## 3. Milestone M1: Architecture of the Vertical Slice

The M1 slice implements the directive:
`Inspect my approved Orion project folder and give a verified structure summary.`

### Subsystem Flow:
1. **Intake & Idempotency:**
   - The user directive enters through `orion_core.handle_command()` or `task_orchestrator.plan_and_execute_task()`.
   - The orchestrator computes an `idempotency_key = sha256(request_intent + folder_path)`.
   - If a task with this idempotency key has already completed, it returns the verified record without re-executing side effects.
2. **Persistence Before Execution:**
   - A persistent `TaskExecutionRecord` is initialized in state `QUEUED` with stable UUID, timestamps, permissions requested (`workspace.read`), and empty error/evidence lists.
3. **Policy Gate (Filesystem Confinement):**
   - The request invokes `filesystem_policy.FilesystemPolicy.validate_target_path(folder_path)`.
   - The policy resolves the canonical absolute path (resolving symlinks and dot-dots).
   - The path is verified against configured and registered allowed roots (e.g. `/Users/mikey/orion`, registered workspaces, `~/Documents`, `~/Desktop`).
   - If the path attempts to escape outside allowed roots or points to forbidden system directories (`/etc`, `/System`, `/Library`, root `/`), the policy immediately denies the action and marks the task as `BLOCKED`.
4. **Execution via Registered Capability:**
   - `inspect_project_folder` is executed via `folder_inspector.FolderInspector`.
   - It performs read-only traversal using `os.scandir` within bounded depth (`max_depth=2` by default).
   - Generates an immutable `FolderInspectionReceipt` containing:
     - Canonical directory path
     - Total file count and total directory count
     - Total size in bytes
     - First-level entries breakdown (name, type, size, modified_at)
     - Git branch and commit telemetry (if a git repository)
     - Cryptographic SHA256 observation fingerprint of all traversed entries.
5. **Independent Verification:**
   - The verifier (`verify_folder_inspection_receipt`) independently probes the filesystem at the target path:
     - Confirms directory exists and is accessible.
     - Selectively probes entries listed in the receipt to verify name, file type, and non-zero attributes match physical reality.
     - Recomputes the structural observation fingerprint.
   - If verification passes, task state transitions to `COMPLETED` with explicit evidence.
   - If verification fails or discrepancies are found, task state transitions to `FAILED`.
6. **Durability & Restart Recovery:**
   - All state transitions, receipts, and verification evidence are synchronously written to the queue.
   - Re-instantiating the orchestrator or restarting the application preserves the task and allows inspection of historical records.

---

## 4. Contract Specifications

### 4.1 Folder Inspection Input Contract
```python
@dataclass
class InspectFolderInput:
    folder_path: str
    max_depth: int = 2
    include_hidden: bool = False
```

### 4.2 Folder Inspection Execution Receipt
```python
@dataclass
class FolderInspectionReceipt:
    target_path: str
    canonical_path: str
    exists: bool
    is_directory: bool
    total_files: int
    total_directories: int
    total_size_bytes: int
    entries: List[Dict[str, Any]]
    git_branch: Optional[str] = None
    git_commits: List[str] = field(default_factory=list)
    observation_fingerprint: str = ""
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
```

### 4.3 Policy Decision Contract
```python
@dataclass
class PolicyDecision:
    allowed: bool
    target_path: str
    resolved_path: Optional[str]
    allowed_root: Optional[str]
    reason: str
```
