# ORION Milestone M6: Autonomous Multi-Agent Engineering Organisation

**Branch:** `feat/orion-m6-engineering-organization`  
**Base Commit:** `66b2c7952f2bc5b0047691f1af05b4a2a1367729` (`feat/orion-m5-personal-assistant`)  
**Status:** IMPLEMENTED & VERIFIED (Draft Pull Request Stage)  
**Date:** November 14, 2026  
**Reference:** [GitHub Issue #13](https://github.com/MIKEY-CODE-HUB/orion/issues/13) & [GitHub Issue #15](https://github.com/MIKEY-CODE-HUB/orion/issues/15) (GPT-6 Architectural Review)

---

## 1. Executive Summary & Vision

Milestone M6 elevates Orion from a personal assistant and single-agent durable executor into an **Autonomous Multi-Agent Engineering Organisation**. Orion coordinates specialist engineering agents—Engineering Manager, Software Architect, Backend Engineer, Frontend Engineer, Data Engineer, QA & Security Specialist, Technical Writer, and DevOps/SRE—to autonomously formulate, design, implement, test, verify, and package software deliverables across multi-repository workspaces.

In strict adherence to the Orion Threat Model and Issues #13 & #15 mandates:
- **Strict Role & Tool Confinement**: Specialist agents operate under explicit capability allowlists, tool boundaries, USD token cost ceilings, and bounded subtask recursion (`max_subtask_depth <= 2`).
- **Real Delegated Specialist Execution**: Simulated generic feature stubs returning dummy `execute_feature() -> {"status": "SUCCESS"}` are **strictly eliminated**. Specialist workers generate concrete, syntactically verified domain logic (e.g., math utilities with type validation and `ZeroDivisionError`, token-bucket rate limiters, LRU caches).
- **Independently Authored Acceptance Tests**: Acceptance tests are formulated from requirements *independently* before code delegation and assert real mathematical, functional, and error behaviors rather than self-generated success flags.
- **Multi-Repository Project Registry**: Repositories are explicitly registered with granular permissions (`read`, `worktree_write`, `test_execute`, `pr_draft`) and require cryptographically validated, single-use, scoped authority tokens (`action="ENGINEERING_WORKFLOW"`, `target=project_id`).
- **Ephemeral Git Worktree Sandboxing**: All code generation and mutations execute in isolated git worktrees (`/tmp/agy_worktree_...`), ensuring the primary workspace and active branch are never contaminated with dirty working state.
- **Subprocess Environment Sanitization**: Worktree test runners execute under sanitized environments with ambient host credentials, API tokens (`GITHUB_TOKEN`, `AWS_SECRET_ACCESS_KEY`), and cloud secrets stripped.
- **Durable Step State Persistence**: Workflow state (`QUEUED`, `CLAIMED`, `PLANNING`, `WORKTREE_PROVISION`, `CODING`, `QA_VERIFICATION`, `COMMITTING`, `COMPLETED`), leases, and heartbeats are persisted in SQLite at each step transition, enabling robust crash recovery.
- **Scoped GitHub Push & PR Gates**: Remote pushes and Draft PR emissions strictly require explicit `pr_draft` permission in the project registry, explicit operator approval (`allow_remote_push=True`), verified matching GitHub remote URLs, and explicitly configured credentials (ambient keychain extraction is forbidden). Git commit and git push return codes are strictly verified.
- **Truthful Usage Metrics**: Token and USD costs report explicit `cost_basis` (`"ESTIMATED"`, `"MEASURED"`, or `"UNAVAILABLE"`); fabricated metered billing is forbidden.
- **Antigravity CLI Governance**: Antigravity runs with default-deny permissions; production execution strictly forbids `--dangerously-skip-permissions`.
- **M4 Visual Token Fidelity**: Real-time engineering telemetry seamlessly integrates into the Operator Console and Strategic Workbench using the approved dark navy (`#08111F`, `#101D2D`, `#162438`), cool cyan (`#38C8DF`), ice blue (`#80B9F3`), and restrained gold (`#D8B46A`) design tokens with strictly zero orange.

---

## 2. Architectural Overview

```
                                      +------------------------------------+
                                      |    User / Operator Directive       |
                                      +-----------------+------------------+
                                                        |
                                                        v
                                      +------------------------------------+
                                      |     Prompt Injection Defense       |
                                      | (Blocks overrides, exfil & secrets)|
                                      +-----------------+------------------+
                                                        |
                                                        v
                                      +------------------------------------+
                                      |  Scoped Authority Token Validator  |
                                      | (action=ENGINEERING_WORKFLOW, repo)|
                                      +-----------------+------------------+
                                                        |
                                                        v
                                      +------------------------------------+
                                      |    Project Registry & Mutex Lock   |
                                      | (Multi-Repo permissions & leaser)  |
                                      +-----------------+------------------+
                                                        |
                                                        v
                                      +------------------------------------+
                                      |   Engineering Workflow DAG Engine  |
                                      | (Durable claims, leases, recovery) |
                                      +--------+------------------+--------+
                                               |                  |
                         +---------------------+                  +---------------------+
                         |                                                              |
                         v                                                              v
+------------------------------------------------+             +------------------------------------------------+
|          Specialist Agents Roster              |             |           Ephemeral Git Worktree               |
| - Engineering Manager: Scoping & DAG planning  |             | - Isolated branch: orion/feat-...              |
| - Software Architect: Architecture Spec        |             | - Zero pollution of primary repo workspace     |
| - Backend / Frontend: Code Patch generation    |             | - Safe rollback and worktree pruning           |
| - DevOps SRE: Test runners & CI packaging      |             +-----------------------+------------------------+
+-----------------------+------------------------+                                     |
                        |                                                              |
                        +------------------------------+-------------------------------+
                                                       |
                                                       v
                                      +------------------------------------+
                                      |     Independent QA & Security      |
                                      |         Verification Gate          |
                                      | - Independent Test Execution       |
                                      | - Exit 0 is NOT sufficient         |
                                      | - Emits signed QA Certificate      |
                                      +-----------------+------------------+
                                                        |
                                                        +-----------------------------------+
                                                        | (PASS)                            | (FAIL)
                                                        v                                   v
                                      +------------------------------------+ +-------------------------------+
                                      |       Draft PR Generation          | | Workflow Failed & Blocked     |
                                      | - Ephemeral branch pushed          | | Worktree cleaned up           |
                                      | - Cryptographic test evidence      | | Detailed failure diagnostic   |
                                      | - Ready for GPT-6 review           | +-------------------------------+
                                      +-----------------+------------------+
                                                        |
                                                        v
                                      +------------------------------------+
                                      |  Console & Workbench Monitoring    |
                                      | (Real-time telemetry, zero orange) |
                                      +------------------------------------+
```

---

## 3. Core Subsystems

### A. Specialist Agent Roster (`SpecialistRole` & `EngineeringAgentProfile`)
Orion codifies 8 distinct specialist engineering roles with strict capability boundaries:

| Role | Responsibilities | Tool / Scope Allowlists | Token Budget | Max Cost | Max Depth |
|---|---|---|---|---|---|
| `ENGINEERING_MANAGER` | Scope definition, task breakdown, DAG orchestration, progress tracking | `task.plan`, `workflow.dispatch`, `agent.delegate`, `project.read` | 8,000 | $2.00 | 2 |
| `ARCHITECT` | Component boundary design, schema definitions, system architecture | `architecture.design`, `spec.create`, `code.read`, `system.inspect` | 10,000 | $2.50 | 1 |
| `BACKEND_ENGINEER` | API design, business logic implementation, database schemas | `code.write`, `code.read`, `db.schema`, `test.run` | 8,000 | $1.50 | 1 |
| `FRONTEND_ENGINEER` | Client components, state management, accessibility compliance | `code.write`, `code.read`, `ui.component`, `test.run` | 8,000 | $1.50 | 1 |
| `DATA_ENGINEER` | Data pipelines, migration scripts, query optimization | `code.write`, `data.migration`, `query.optimize`, `test.run` | 6,000 | $1.20 | 1 |
| `QA_SECURITY` | Independent test execution, vulnerability scanning, verification gates | `test.execute`, `security.audit`, `verification.certify`, `code.inspect`| 8,000 | $1.50 | 1 |
| `TECHNICAL_WRITER` | Documentation, architectural ADRs, API references, changelogs | `docs.write`, `docs.read`, `spec.inspect` | 4,000 | $0.50 | 1 |
| `DEVOPS_SRE` | Build pipelines, CI/CD configurations, release packaging | `build.run`, `ci.configure`, `container.inspect`, `worktree.manage` | 6,000 | $1.00 | 1 |

**Recursion & Budget Safeguards:**
- `max_subtask_depth <= 2`: Prevents unbounded agent recursion loops.
- `enforce_agent_boundary(role, requested_action)`: Enforces capability confinement; unauthorized capability requests raise `PermissionError`.
- Per-task USD cost ceilings enforced before model dispatch.

---

### B. Multi-Repository Project Registry (`src/engineering_org.py`)
Orion does not assume a monolithic or active repository. Repositories must be explicitly registered and authorized:

1. **Persistent SQLite Store**: Stored at `~/.openjarvis/.state/engineering_projects.db` with schema:
   - `project_id`: Unique identifier (e.g. `repo_orion`, `repo_disposable`).
   - `name`: Human-readable repository title.
   - `local_path`: Canonical filesystem path (resolved with symlink dereferencing).
   - `default_branch`: Target branch for draft PRs (e.g. `main` or base feature branch).
   - `allowed_permissions`: JSON list of allowed capabilities (`["read", "worktree_write", "test_execute", "pr_draft"]`).
   - `github_repo`: Upstream remote slug (e.g. `MIKEY-CODE-HUB/orion`).
   - `is_active`: Operational flag.
2. **Authority Token Validation**:
   - Mutations require a cryptographic HMAC-SHA256 authority token.
   - Enforces `token.action == "ENGINEERING_WORKFLOW"` and `token.target == project_id`.
   - Single-use replay protection via consumed nonces.
3. **Repository Mutex Locking**:
   - `_get_repo_lock(repo_path)` acquires a threading lock on `Path(repo_path).resolve()`, preventing race conditions and colliding worktree operations across concurrent worker requests.

---

### C. Ephemeral Worktree Isolation (`src/antigravity_bridge.py`)
1. **Worktree Provisioning**:
   - Worktrees are provisioned via `antigravity_bridge.create_isolated_worktree(repo_path, branch_name)`.
   - Worktree path: `/tmp/agy_worktree_<unique_id>`.
   - The primary workspace, current git index, and active branch remain completely untouched.
2. **Automated Teardown**:
   - Completed, failed, or cancelled workflows clean up the worktree via `antigravity_bridge.cleanup_isolated_worktree(worktree_path)`.
   - Registered active worktrees are tracked in the database and cleared upon workflow finalization.
3. **Antigravity CLI Governance**:
   - Antigravity binary execution is governed by fail-closed security.
   - Strictly no `--dangerously-skip-permissions` in production execution.

---

### D. Durable Workflow DAG Engine (`EngineeringWorkflowEngine`)
1. **Prompt Injection Defense**:
   - `sanitize_prompt(prompt)` checks for adversarial patterns (`ignore previous instructions`, `bypass security`, `cat ~/.ssh`, `curl ...`, `rm -rf /`).
   - Hostile prompts are rejected with `ValueError("Prompt injection detected...")`.
2. **Idempotency Deduplication**:
   - Requests provide an `idempotency_key`. Subsequent dispatches with the same key return the existing workflow record without duplicating tasks.
3. **Execution Steps**:
   - **Step 1: Scoping (EM)** — Formulates requirements spec and assigns branch name (`orion/feat-...`).
   - **Step 2: Architecture (Architect)** — Synthesizes architectural design contract.
   - **Step 3: Worktree Setup (DevOps SRE)** — Provisions ephemeral git worktree.
   - **Step 4: Implementation (Backend/Frontend)** — Generates code patch with SHA-256 checksum.
   - **Step 5: Independent QA Verification (QA & Security)** — Runs test suite inside worktree. Must return 0 exit code and pass all assertions.
   - **Step 6: Git Commit & Draft PR (DevOps SRE)** — Commits changes with test evidence, pushes branch, and opens Draft PR (or local verified fallback).
   - **Step 7: Cleanup (DevOps SRE)** — Prunes ephemeral worktree cleanly.
4. **Cancellation & Emergency Stop**:
   - `cancel_workflow(workflow_id)` terminates running worktrees and updates status to `CANCELLED`.
   - `/api/m4/emergency_stop` or `/api/m6/emergency_stop` trips the master interlock, immediately halting all active engineering workflows and killing worker subprocesses.
5. **Crash & Restart Recovery**:
   - `reconcile_and_recover()` inspects in-flight workflows (`IN_PROGRESS`), marks them `RECOVERED_FAILED` with diagnostic errors, and cleans orphaned worktrees.

---

### E. Independent QA & Security Verification Gate
A central requirement of Issue #13 is that **code generation is not completion**. Orion decouples generation from verification:

```python
# Independent Test Execution Gate
qa_passed, qa_logs = self.run_worktree_tests(worktree_path, test_command)
if not qa_passed:
    # WORKFLOW FAILS IMMEDIATELY. NO DRAFT PR IS CREATED.
    workflow.status = "FAILED"
    workflow.error_trace = f"QA Verification Failed: {qa_logs}"
    return workflow
```

- When tests pass, the QA agent emits a signed `QA_VERIFICATION` artifact containing test stdout, exit code 0, and SHA-256 integrity hash.
- When tests fail (e.g. assertion failure, syntax error), the workflow is marked `FAILED`, the worktree is cleaned up, and PR creation is aborted.

---

### F. Structured Artifact Contract
Every engineering stage produces a typed, checksummed artifact:

| Artifact Type | Emitted By | Contents |
|---|---|---|
| `REQUIREMENTS_SPEC` | Engineering Manager | Scoped feature requirements, acceptance criteria, target branch |
| `ARCHITECTURAL_DESIGN` | Software Architect | Module boundaries, interface signatures, data contracts |
| `CODE_PATCH` | Backend/Frontend Engineer | Modified source files, patch diff, file paths |
| `TEST_REPORT` | DevOps SRE / QA | Test discovery results, execution logs, failure traces |
| `QA_VERIFICATION` | QA & Security Specialist | Verification certificate, assertion results, exit code validation |
| `PR_DRAFT` | DevOps SRE | Branch reference, commit SHA, PR markdown body with test evidence |

---

## 4. User Interface: Operator Console & Strategic Workbench

Real-time engineering monitoring is integrated directly into both native macOS application windows:

1. **Operator Console (`/console`)**:
   - Added **Autonomous Engineering Org Status Card**:
     - Active Workflows count.
     - Registered Projects count.
     - Specialist Roster status (8/8 Active).
     - Ephemeral Worktree Sandbox status (`ACTIVE / ISOLATED`).
     - Fast action trigger: `+ Dispatch Feature Workflow`.
2. **Strategic Workbench (`/workbench`)**:
   - Added **M6 Specialist Roster & Worktree Isolation Panel**:
     - Active specialist roster grid with role cards, capability scopes, and budget indicators.
     - Registered projects table showing permissions (`READ`, `WRITE`, `TEST`, `PR_DRAFT`).
     - Active worktrees monitor showing path, branch, and status.
3. **Approved Visual Token System**:
   - Primary surface: `#08111F`
   - Secondary surface: `#101D2D`
   - Elevated card background: `#162438`
   - Diagnostic cool cyan: `#38C8DF`
   - Navigation ice blue: `#80B9F3`
   - Focus gold: `#D8B46A`
   - **Zero Orange Policy**: Strictly maintained across all views.

---

## 5. API Reference

All M6 endpoints require local token authentication via `X-Orion-Token` or session cookie:

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/m6/engineering/status` | Current engineering org state, active workflows, registered projects, agents count |
| `GET` | `/api/m6/projects` | List all registered engineering projects |
| `POST` | `/api/m6/projects` | Register a new repository (requires scoped authority token) |
| `GET` | `/api/m6/agents` | List 8 specialist agent profiles, tool allowlists, and budgets |
| `POST` | `/api/m6/workflows/feature` | Dispatch end-to-end feature implementation workflow |
| `GET` | `/api/m6/workflows` | List historical and active engineering workflows |
| `GET` | `/api/m6/workflows/{id}` | Detailed workflow status, steps, artifacts, and test receipts |
| `POST` | `/api/m6/workflows/{id}/cancel` | Manually cancel an active workflow and prune worktree |
| `POST` | `/api/m6/emergency_stop` | Trip master emergency stop and terminate all engineering workers |

---

## 6. Verification & Automated Acceptance Evidence

### A. Dedicated M6 Test Suite (`tests/test_m6_engineering_organization.py`)
15 comprehensive automated tests covering all requirements:

| Test ID | Test Method | Focus | Result |
|---|---|---|---|
| 01 | `test_01_specialist_roster_profiles_and_capability_confinement` | Confirms 8 roles, tool allowlists, token/cost budgets, recursion bounds, and unauthorized access rejection | **PASS** |
| 02 | `test_02_project_registry_and_scoped_authorization` | Validates multi-repo registration, permissions, authority tokens, path traversal rejection | **PASS** |
| 03 | `test_03_prompt_injection_and_hostile_input_defense` | Validates rejection of hostile prompts (instruction override, credential exfil, file removal) | **PASS** |
| 04 | `test_04_end_to_end_verified_feature_implementation` | Executes full DAG for Feature 1 (Math): real multiply & divide, ZeroDivisionError, independent acceptance tests, and git commit | **PASS** |
| 05 | `test_05_independent_qa_verification_failure_handling` | Confirms failing tests block PR creation, mark workflow FAILED, and clean up worktree | **PASS** |
| 06 | `test_06_workflow_cancellation_and_worktree_cleanup` | Validates manual cancellation and ephemeral worktree removal | **PASS** |
| 07 | `test_07_emergency_stop_interlock_and_worker_termination` | Confirms emergency stop trips interlock, halts active workers, and blocks new dispatches | **PASS** |
| 08 | `test_08_crash_and_restart_recovery` | Confirms crash recovery reconciles orphaned workflows and cleans stale worktrees | **PASS** |
| 09 | `test_09_worker_conflict_mutual_exclusion` | Validates repository mutex locking preventing concurrent conflicting worktrees | **PASS** |
| 10 | `test_10_antigravity_cli_governance_and_process_exit` | Validates default-deny governance, no dangerous skip flags, and decoupled exit code verification | **PASS** |
| 11 | `test_11_m6_api_endpoints_authentication_and_execution` | Tests all M6 REST API endpoints with auth, payload verification, and emergency stop | **PASS** |
| 12 | `test_12_materially_different_second_feature_rate_limiter` | Feature 2 (RateLimiter Demo Fixture): Verified with TEMPLATE_DEMO_ONLY tag | **PASS** |
| 13 | `test_13_pr_draft_permission_and_remote_push_gates` | Enforces distinct 'pr_draft' scope, operator approval, and verified git commit return code checks | **PASS** |
| 14 | `test_14_worktree_execution_environment_sanitization` | Verifies ambient host secrets, tokens, and cloud keys are strictly stripped from worktree test runners | **PASS** |
| 15 | `test_15_durable_workflow_persistence_during_execution` | Verifies step state, leases, and heartbeats are persisted in SQLite during execution and recovered cleanly | **PASS** |
| 16 | `test_16_unprompted_feature_http_endpoint_modification` | Untemplated Feature 1: Real in-place FastAPI modification adding GET /metrics with regression tests and adversarial 405 check (Issue #17) | **PASS** |
| 17 | `test_17_unprompted_feature_frontend_component` | Untemplated Feature 2: Real StatusCard web component with Node.js v22 acceptance tests and adversarial error handling (Issue #17) | **PASS** |
| 18 | `test_18_unknown_feature_cli_unavailable_negative_test` | Negative Test: Unknown feature fails closed with BLOCKED_PROVIDER_UNAVAILABLE; zero fake code generated (Issue #17) | **PASS** |
| 19 | `test_19_worktree_path_confinement_and_escape_defense` | Security Gate: Worktree path resolution blocks traversal and unauthorized extensions (Issue #20) | **PASS** |
| 20 | `test_20_demo_fixture_real_telemetry_metrics` | Telemetry Gate: Dynamic process uptime and memory usage measured accurately (Issue #20) | **PASS** |
| 21 | `test_21_test_provider_security_gate_denies_production_or_arbitrary_path` | Security Gate: Test-provider injection strictly denied outside ORION_TEST_MODE=1 and denied for paths outside approved tests/ directory (Issue #21) | **PASS** |
| 22 | `test_22_live_coding_model_execution_or_truthful_blocked` | Acceptance Gate: Non-mocked, genuine live model execution (ollama_local:qwen2.5:1.5b) generating query_parser.py; truthful fail-closed BLOCKED when offline (Issue #21) | **PASS** |
| 23 | `test_23_functional_qa_failure_evidence_handling` | QA Gate: Independent functional test failures report FAILED with QA_VERIFICATION_FAILED status and preserve complete failure evidence (Issue #21) | **PASS** |

### B. Full Regression Suite Results
Executed across all repository test suites:
```
ORION_TEST_MODE=1 /Users/mikey/.openjarvis/.venv/bin/python -m unittest discover -s tests -p 'test_*.py'
----------------------------------------------------------------------
Ran 169 tests in 44.505s

OK (skipped=1)
```
- **Total Tests Run**: 169
- **Passed**: 168
- **Skipped**: 1 (Ollama socket in container)
- **Failed**: 0
- **Regression Rate**: 0.0%

### C. Issue #20 Architectural Remediation (Decoupled Arbitrary Coding & Confinement)
Following GPT-6 review under GitHub Issue #20, the coding worker was completely purged of hardcoded production routes and fortified:
1. **Zero Hardcoded Production Feature Logic**: `src/coding_worker.py` contains zero task-specific routes for production features. Canned templates (math, rate limiter, cache, metrics, status card) are strictly demoted to offline demonstration fixtures permitted ONLY when `--allow-demo-fixture` is explicitly passed and labeled `TEMPLATE_DEMO_ONLY` (`is_production_ready=False`).
2. **Worktree Path Confinement & Traversal Denial**: `validate_worktree_path` enforces canonical resolution strictly inside the isolated git worktree root, blocking path traversal (`../`), null-byte injection, symlink breakout, and unauthorized file extensions (`.sh`, `.exe`), returning exit code 3 and `WORKTREE_ESCAPE_DENIED`.
3. **Novel Arbitrary Tasks Demonstrated & Verified**:
   - **Novel Task 1 (Configurable Pagination Endpoint)**: Synthesizes dynamic `GET /items?offset=X&limit=Y` slice endpoint in existing FastAPI server, verified against independent QA suite `test_acceptance_pagination.py` including regression checks on existing `/health` and 422 validation on out-of-bounds parameters.
   - **Novel Task 2 (Keyboard-Accessible SearchFilter Web Component)**: Synthesizes accessible frontend component in `src/search_filter.js` with query/category/active filtering, Escape/Enter keyboard navigation, ARIA markup, and strict constructor validations, verified with host Node.js v22 test runner.
4. **Real Runtime Telemetry**: Demo fixtures eliminate all hardcoded fake constants (`uptime_sec=3600.0`, `used_mb=256`), measuring live process uptime and dynamic memory (`resource.getrusage` / `os.sysconf`).
5. **Truthful Provider Receipts**: All worker executions emit structured receipts with explicit `provider_type` (`live_model` / `cli` / `mock` / `template`), `provider_identity`, and verification class. When providers are unavailable, execution fails closed with `BLOCKED_PROVIDER_UNAVAILABLE`.

### D. Issue #21 Final Live Acceptance Gate & Security Hardening
Following GPT-6 review under GitHub Issue #21, the M6 live acceptance gate was decisively completed:
1. **Real Configured Coding Model Proof (Req 1)**:
   - Configured and executed live local LLM inference via `ollama_local:qwen2.5:1.5b` on `http://127.0.0.1:11434`.
   - Implemented a novel, previously unseen feature: URL query string parser (`query_parser.py`) with zero injected mocks and zero canned templates in a disposable git repository.
   - Executed independently authored acceptance tests (`test_acceptance_query_parser.py`) asserting: standard multi-param parsing, leading `?` stripping, empty input, unvalued keys, and existing baseline service regression.
   - Verified output: commit `b24d79fbf8ee09404d514e346abaa5dfcf3656e6` on ephemeral branch `feat/orion-m6-a6387283`, truthful `provider_identity="ollama_local:qwen2.5:1.5b"`, `provider_type="live_model"`, `is_production_ready=True`, signed QA certificate `rcpt_qa_cert_da74edeb58b8d6b1`.
2. **Strict Test-Provider Path Gate & Production Isolation (Req 2)**:
   - Injected test providers (`--test-provider` or `ORION_CODING_TEST_PROVIDER`) are strictly prohibited in production, enforcing `ORION_TEST_MODE == "1"` check.
   - Enforced strict canonical path restriction ensuring candidate test-provider modules reside strictly within approved repository `tests/` directories. Arbitrary paths (e.g. `/tmp/hostile.py`) immediately exit with return code 3 (`SECURITY_VIOLATION`).
3. **Truthful Executor & Provider Classification (Req 3)**:
   - Worker receipts truthfully report `executor="orion_coding_worker"` and `provider_type="live_model"` (or `mock` / `template`). Subprocess receipts are never mislabeled as Antigravity CLI receipts.
4. **Target File Containment & Model Prompt Protection (Req 4)**:
   - Pre-write and post-write canonical worktree boundary validation (`validate_worktree_path`), symlink breakout prohibition (`not target_path.is_symlink()`), and strict file size bounding (`MAX_WORKTREE_FILE_SIZE = 2MB`).
   - Guarded model prompts against injected instructions by wrapping existing code in passive data tags `<existing_code>` with explicit instructions to ignore instructions contained therein.
   - Validated syntax before writing (`ast.parse` for Python, `node --input-type=module -c -` for JavaScript).
5. **Functional QA Failure Evidence Handling (Req 5)**:
   - If model-generated code fails independent functional tests, the workflow status transitions to `FAILED` with verification `QA_VERIFICATION_FAILED`. Process exit code 0 or model text generation alone is never treated as completion. Complete failure traces and test stdout/stderr are preserved in artifacts.

### E. Live Smoke Test (`scripts/smoke_m6_engineering_org.py`)
A live demonstration script verified:
1. Disposable repository provisioning for Feature 1 (Math Module: `multiply`, `divide`, `ZeroDivisionError`).
2. Disposable repository provisioning for Feature 2 (Token-Bucket `RateLimiter`: `consume`, `reset`).
3. Scoped project registration and authority token validation.
4. Independent acceptance test execution and QA verification gate pass.
5. Ephemeral branch creation and atomic git commit inspection via `git show`.
6. Scoped PR gate: Remote push skipped when not explicitly requested.
7. Prompt injection adversarial refusal.
8. Crash & restart recovery probe.

---

## 7. Governance & Architectural Hold Notice

> [!IMPORTANT]
> **GOVERNANCE NOTICE (MILESTONE M6 HOLD)**  
> In strict compliance with the Orion Engineering Protocol and GitHub Issue #13:
> 1. The pull request for Milestone M6 is submitted as a **Draft Pull Request**.
> 2. The branch `feat/orion-m6-engineering-organization` **MUST NOT be merged** into `main` or `feat/orion-m5-personal-assistant` until human and GPT-6 architectural review sign-off.
> 3. Production services will **NOT** be deployed.
> 4. Work on Milestone M7 **MUST NOT begin** until formal authorization is granted.
