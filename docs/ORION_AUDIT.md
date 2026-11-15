# ORION — Baseline Repository Audit (M0)
**Date:** 2026-11-12  
**Auditor:** Antigravity Implementation Engineer  
**Repository:** https://github.com/MIKEY-CODE-HUB/orion  
**Local Workspace:** `/Users/mikey/orion`  
**Current Branch:** `feat/orion-m1-execution-spine`  
**Host Environment:** Apple Silicon M4, macOS Sequoia 15.7.4, Python 3.13.7 (arm64)  
**Status:** AUDIT COMPLETE — BASELINE VERIFIED

---

## 1. Executive Summary

A comprehensive repository audit was conducted on the Orion codebase. Rather than an ungrounded prototype, the repository possesses a substantial, functional foundation comprising 20+ specialized modules across voice, memory, task orchestration, artifact verification, model routing, developer workspace management, and security supervision.

Prior to making any changes, all 10 existing test suites were executed against the Python 3.13 virtual environment (`/Users/mikey/.openjarvis/.venv/bin/python`). **65 tests were run across 10 suites: 63 passed, 2 were skipped due to containerized socket restrictions (Ollama socket and Antigravity live subprocess), and 0 failed.**

---

## 2. Repository Structure & System Archeology

```
/Users/mikey/orion/
├── docs/                                # Project documentation and handoff
│   ├── architecture-handoff/            # Handoff prompts and blueprint
│   ├── ORION_AUDIT.md                   # This document
│   ├── ORION_ARCHITECTURE.md            # System architecture mapping
│   ├── ORION_DECISIONS.md               # Architectural Decision Records (ADRs)
│   ├── ORION_PROGRESS.md                # Task tracker and milestone status
│   ├── ORION_TEST_RESULTS.md            # Raw and summarized test execution logs
│   └── ORION_CAPABILITY_REGISTRY.md     # Comprehensive capability catalog
├── src/                                 # Primary source codebase
│   ├── antigravity_bridge.py            # Local Antigravity CLI (/Users/mikey/.local/bin/agy) wrapper
│   ├── capability_backlog.py            # Unimplemented capability tracker
│   ├── capability_manager.py            # Dynamic capability registry, reliability scores, degradation
│   ├── capability_registry.py           # Implemented tool definitions (research, apps, project inspector)
│   ├── daily_accomplishments.py         # SQLite activity record aggregator
│   ├── daily_assistant.py               # Apple Reminders and daily agenda generator
│   ├── diagnostic_engine.py             # Self-awareness & root-cause diagnostic classifier
│   ├── downloads_organizer.py           # Deduplication and downloads cleanup
│   ├── enroll_voice.py                  # Voice enrollment utility
│   ├── github_manager.py                # GitHub PyGithub API adapter
│   ├── health_monitor.py                # Process & socket telemetry
│   ├── model_router.py                  # Local Qwen Ollama router with DeepSeek detection
│   ├── orion_core.py                    # Master intent parser, audio playback, native say fallback
│   ├── orion_dashboard.py               # FastAPI HUD server (port 8420)
│   ├── orion_hotkey.py                  # Global Tab+O keyboard event listener
│   ├── orion_session.py                 # Multi-turn rolling session & Hinglish language detector
│   ├── orion_voice_daemon.py            # PyAudio / sounddevice continuous wake daemon
│   ├── orion_watchdog.py                # Self-healing supervisor daemon
│   ├── permission_manager.py            # 3-tier security gate (ROUTINE, SENSITIVE, CRITICAL)
│   ├── persistent_memory.py             # SQLite database manager (~/.openjarvis/.state/orion_memory.db)
│   ├── project_manager.py               # Registered project registry (ORION, ZENITH, ALPHA_SYS)
│   ├── recovery_manager.py              # Failure recovery coordinator
│   ├── security_audit.py                # Append-only immutable JSONL security audit logger
│   ├── security_guardian.swift          # Native macOS Secure Enclave (SEP) Touch ID monitor
│   ├── security_guardian                # Compiled arm64 binary for Touch ID inspection
│   ├── singleton.py                     # Darwin flock-based lock utility
│   ├── sparring_engine.py               # Socratic sparring and WHAT->WHY->INTUITION pedagogy
│   ├── start_orion.sh                   # Service startup script
│   ├── task_orchestrator.py             # Autonomous multi-step task engine
│   ├── task_state.py                    # Task lifecycle state machine & execution records
│   ├── telegram_bot.py                  # Telegram remote bot listener
│   ├── voice_biometrics.py              # Zero-crossing rate & pitch frequency estimator
│   ├── wake_watcher.swift               # Darwin sleep/wake notification observer
│   └── web_researcher.py                # DuckDuckGo / web search interface
├── tests/                               # Unittest suite
│   ├── test_orion_e2e.py                # Master 9-step end-to-end acceptance suite
│   ├── test_phase1_decoupling.py        # Project registration & decoupling tests
│   ├── test_phase2_memory.py            # SQLite memory CRUD & persona tests
│   ├── test_phase3_artifact_verification.py # AST, JSON, markdown verification tests
│   ├── test_phase4_model_routing.py     # Fast vs Deep model classification tests
│   ├── test_phase4_task_delegation.py   # Antigravity CLI delegation tests
│   ├── test_phase5_sparring_pedagogy.py # Socratic sparring & pedagogy tests
│   ├── test_security_guardian.py        # Prompt injection & SEP logic tests
│   ├── test_self_awareness.py           # Diagnostics, capability reflection tests
│   └── test_voice_hotkey.py             # Tab+O state transitions & voice toggle tests
└── scripts/                             # Operational orchestration scripts
    ├── start_orion.sh                   # Launchd & nohup daemon startup
    └── stop_orion.sh                    # Graceful termination script
```

---

## 3. Request -> Model -> Tool -> Result Flow Analysis

We traced the complete execution pipeline from user invocation to verified output:

```mermaid
sequenceDiagram
    autonumber
    actor User as User / Voice / Hotkey / CLI
    participant Core as orion_core (handle_command)
    participant Session as orion_session (Context & Hinglish)
    participant Sec as security_audit & prompt injection
    participant Diag as diagnostic_engine (Self-awareness)
    participant Orch as task_orchestrator (Lifecycle)
    participant Perm as permission_manager (3-Tier Gate)
    participant Cap as capability_registry (Tool Execution)
    participant Disk as Filesystem / External OS
    participant Verif as Verifier (AST / Schema / Disk Check)
    participant DB as persistent_memory (SQLite & Queue)

    User->>Core: Invocation text
    Core->>Session: Resolve contextual references ("its backend", "it")
    Core->>Sec: Filter prompt injection patterns
    Core->>Diag: Check if self-awareness or capability query
    alt Is Autonomous Directive / Multi-step
        Core->>Orch: plan_and_execute_task(instruction)
        Orch->>DB: Persist Task (QUEUED) in task_queue.json
        Orch->>Perm: Check authorization for step
        alt Authorized
            Orch->>Cap: Invoke capability function
            Cap->>Disk: Execute read/write/subprocess
            Disk-->>Cap: Raw output
            Cap-->>Orch: Tool execution result
            Orch->>Verif: verify_task_artifact(path)
            Verif->>Disk: Verify existence, size, AST/syntax
            Verif-->>Orch: Verification pass/fail
            alt Verified
                Orch->>DB: Update state -> COMPLETED
            else Verification Failed
                Orch->>DB: Update state -> FAILED
            end
        else Unauthorized
            Orch->>DB: Update state -> BLOCKED
        end
    else Simple Command
        Core->>Cap: Direct handler
    end
    Orch-->>User: Structured evidence-backed summary
```

### Critical Findings on Pipeline Breaks & Gaps (Pre-M1):
1. **Allowed Root Boundary Lacking:** `permission_manager.py` checks boolean grants on scopes (`filesystem.write`, `filesystem.downloads`), but does not contain a canonical path allowlist or sandbox path containment check. A path traversal (`../../etc/passwd`) would not be stopped at the policy level.
2. **Missing Typed Capability Contract:** `inspect_project` in `capability_registry.py` is tailored for Git repos with predefined project names, returning an ad-hoc dictionary. There is no generic, registered `inspect_project_folder` capability with typed input/output models (`InspectFolderInput`, `InspectFolderReceipt`) and strict read-only guarantees.
3. **Task Deduplication & Idempotency Missing:** `create_task()` in `task_orchestrator.py` generates random UUIDs and appends tasks unconditionally without hashing incoming requests or enforcing idempotency keys.
4. **Tool Execution Receipt & Verifier Loose Coupling:** While `verify_task_artifact` exists for files generated by research dossiers and code generators, directory inspection did not produce a verifiable filesystem observation receipt that an independent verifier could validate.

---

## 4. Baseline Capabilities Classification Table

| Capability ID | Category | Current Status | Security Level | File Path & Implementation Evidence |
|---|---|---|---|---|
| `voice.synthesis` | Voice | **VERIFIED** | ROUTINE | `src/orion_core.py:191-240` (ElevenLabs + macOS `say` fallback; tested in `test_voice_hotkey.py`) |
| `voice.hotkey_state` | Voice | **VERIFIED** | ROUTINE | `src/orion_hotkey.py:1-180` (Tab+O state transitions; 5/5 tests pass) |
| `memory.sqlite` | Memory | **VERIFIED** | ROUTINE | `src/persistent_memory.py` (CRUD for facts, career profile, project registry; 6/6 tests pass) |
| `security.injection_defense` | Security | **VERIFIED** | CRITICAL | `src/orion_core.py:614-625` & `security_audit.py` (refusal + immutable JSONL log; 4/4 tests pass) |
| `security.guardian_sep` | Security | **VERIFIED** | CRITICAL | `src/security_guardian.swift` & `test_security_guardian.py` (Touch ID vs password classification) |
| `task.orchestration` | Automation | **VERIFIED** | SENSITIVE | `src/task_orchestrator.py` & `src/task_state.py` (persistent queue, lifecycle state machine; 9/9 E2E tests pass) |
| `task.artifact_verification`| Development| **VERIFIED** | ROUTINE | `src/task_orchestrator.py:152-216` (Python AST, JSON schema, markdown structure verification; 6/6 pass) |
| `task.recovery` | Automation | **VERIFIED** | ROUTINE | `src/task_orchestrator.py:217-236` (recovers interrupted tasks to `PAUSED` state upon restart) |
| `project.workspace_inspect` | Development| **VERIFIED** | ROUTINE | `src/capability_registry.py:182-269` (inspects Git branch, commits, stack; 5/5 phase1 tests pass) |
| `diagnostics.self_awareness`| Intelligence| **VERIFIED** | ROUTINE | `src/diagnostic_engine.py` (introspects capabilities, diagnoses failure causes vs hypotheses; 14/14 pass) |
| `pedagogy.sparring` | Intelligence| **VERIFIED** | ROUTINE | `src/sparring_engine.py` (Socratic challenge & WHAT->WHY->INTUITION pedagogy; 4/4 pass) |
| `tools.downloads_organizer` | Filesystem | **VERIFIED** | SENSITIVE | `src/downloads_organizer.py` (dry run, hash deduplication, folder categorization; passes in E2E) |
| `tools.antigravity_bridge` | Development| **VERIFIED** | SENSITIVE | `src/antigravity_bridge.py` (`/Users/mikey/.local/bin/agy` CLI wrapper; tested in Phase 4) |
| `intelligence.model_routing`| Intelligence| **PARTIAL** | ROUTINE | `src/model_router.py` (Qwen 1.5B/9B dispatch logic works; live socket skipped in sandboxed container) |
| `policy.filesystem_roots` | Security | **MISSING** | SENSITIVE | Lacks path boundary validation against approved directory roots. **Target for M1.** |
| `capability.inspect_project_folder` | Filesystem | **MISSING** | ROUTINE | Needs typed input/output contract, receipt generator, and verification hook. **Target for M1.** |
| `task.idempotency` | Automation | **MISSING** | ROUTINE | Duplicate requests are not deduplicated by request hash. **Target for M1.** |
| `remote.telegram_bot` | Remote | **PARTIAL** | CRITICAL | `src/telegram_bot.py` (daemon code complete, requires live bot token & external network) |
| `comms.gmail_imap_smtp` | Integrations| **PARTIAL** | SENSITIVE | `src/orion_core.py:430-453` (IMAP reader implemented, requires live network credentials) |
| `comms.whatsapp_bridge` | Integrations| **PARTIAL** | SENSITIVE | `src/orion_core.py:350-358` (osascript WhatsApp automation, requires running WhatsApp desktop app) |

---

## 5. Baseline Raw Test Execution Results

Executed command:
```bash
/Users/mikey/.openjarvis/.venv/bin/python -m unittest tests/test_*.py
```

Results summary:
- `test_orion_e2e.py`: **9/9 PASSED** (Intent normalization, YouTube URL, Zenith workspace, SQLite CRUD, Downloads, Orchestrator pipeline, Accomplishments, Voice biometrics, Dashboard API).
- `test_phase1_decoupling.py`: **5/5 PASSED** (Dynamic project registration, multi-project workspace, active project session context, orchestrator multi-project execution, legacy alias).
- `test_phase2_memory.py`: **6/6 PASSED** (Owner profile, career targets, pedagogy model, search & markdown recall, prompt context generation, fact mutation).
- `test_phase3_artifact_verification.py`: **6/6 PASSED** (Python AST pass, AST syntax error capture, JSON schema validation, research semantic verification, task recovery to PAUSED, downloads dry run).
- `test_phase4_model_routing.py`: **5/6 PASSED (1 skipped)** (Intent classification, dynamic fallback, DeepSeek readiness, verbal cue hooks, model telemetry logged; Ollama socket access skipped in test environment).
- `test_phase4_task_delegation.py`: **5/6 PASSED (1 skipped)** (Antigravity binary locate, research compilation, autonomous delegation planning, JSON output format, multi-turn continuation; live subprocess execution skipped).
- `test_phase5_sparring_pedagogy.py`: **4/4 PASSED** (Socratic challenge engine, WHAT->WHY->INTUITION pedagogical breakdown, intent dispatcher challenge routing, pedagogical explanation routing).
- `test_security_guardian.py`: **4/4 PASSED** (Security baseline audit, immutable JSONL audit log, prompt injection defense, Touch ID SEP classification logic).
- `test_self_awareness.py`: **14/14 PASSED** (Cataloging capabilities, refusal of unimplemented tools, unauthorized operation block, degradation detection, failure trace explanation, partial completion non-completion guarantee, bounded recovery, credential redaction, state synchronization, dynamic registry propagation, permission revocation, hypothesis vs confirmed cause, process restart persistence).
- `test_voice_hotkey.py`: **5/5 PASSED** (Sign on/off transitions, STANDBY states, hotkey triggers).

**Grand Total: 65 tests, 63 PASSED, 2 SKIPPED, 0 FAILED.**

---

## 6. Audit Conclusion & Baseline Sign-Off

The existing Orion codebase is mature, well-tested, and operates with clean decoupling between intent dispatching, persistent state, and execution. There is no need for speculative framework rewrites (e.g. replacing SQLite or rewriting the Python engine).

The path forward for **M1** is clear:
1. Introduce a strict **Filesystem Policy Module** (`src/filesystem_policy.py`) to enforce approved root confinement.
2. Introduce a typed, read-only **`inspect_project_folder` capability** with typed contracts and structured execution receipts (`src/folder_inspector.py`).
3. Enhance **`task_orchestrator.py`** and **`task_state.py`** with request hashing/idempotency keys, explicit verification evidence, and cancellation safety.
4. Provide comprehensive unit, integration, and smoke test suites for M1 while preserving all 65 baseline tests without regression.
