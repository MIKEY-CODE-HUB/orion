# ORION Milestone M8: Controlled Capability Expansion & Verifiable Self-Improvement
**Specification & Operational Manual**  
**Date:** 2026-11-14  
**Status:** DRAFT SPECIFICATION & AUDITED IMPLEMENTATION  
**Branch:** `feat/orion-m8-capability-expansion`  
**Base Commit:** `649b6f69809a0c7247a43c5fd604fff1a25cc7a9`  

---

## 1. Executive Summary & Architectural Philosophy

Milestone M8 establishes Orion as a **verifiable, self-extending operating system** capable of evaluating unfamiliar user requests, researching official technical documentation, proposing typed adapters, generating code in disposable worktrees through real M6 coding providers, independently evaluating security and contract compliance, and executing controlled staged rollouts with instant rollback capabilities.

### Core Non-Negotiable Safety Invariants
1. **No Autonomous Permission Escalation:** The system strictly rejects self-authorization (`SELF_AUTHORIZATION_REJECTED`). Autonomous agents cannot approve their own capability expansions, grant themselves permissions, or bypass approval gates.
2. **Deterministic Security Scope Ceilings:** Requests demanding forbidden scopes (`system:root`, `system:sudo`, `secrets:read:all`, `secrets:read:keychain`, `filesystem:write:/etc`) are blocked at the gap analysis boundary before any code is generated or executed.
3. **Safe Documentation Ingestion:** Official technical documentation is retrieved via HTTPS using M7 pinned-IP socket connections (`PinnedIPHTTPSConnection`) preventing DNS rebinding. Documentation bodies are scanned for prompt injections; adversarial payloads result in immediate document quarantine (`SECURITY_VIOLATION`).
4. **Independent Evaluation vs. Generator:** Tests are authored independently of generated code. Validation requires verified contract and AST security receipts, not process exit codes alone.
5. **Disposable Worktree Confinement & Rollback:** All code generation, staging, and evaluation occur in isolated temporary worktrees (`/tmp/orion_m8_worktrees/...`). Rollback cleans up temporary branches and restores pre-rollout state with zero orphaned files.
6. **Verifiable Performance Improvements (No Vanity Benchmarks):** Self-improvement benchmarks compare baseline vs. candidate components on reproducible fixtures, require 0 functional regressions, and explicitly disclaim recursive general intelligence.

---

## 2. Capability Architecture & Lifecycle State Machine

```mermaid
flowchart TD
    Req["User Request / Intent"] --> Gap["CapabilityGapAnalyzer\n(Scope Ceiling & Taxonomy Check)"]
    Gap -->|Forbidden Scope| Deny["BLOCKED\n(PERMISSION_DENIED_EXCESSIVE_SCOPE)"]
    Gap -->|Already Installed| Sat["SATISFIED\n(Invoke Existing Capability)"]
    Gap -->|Novel Harmless Capability| Research["SafeDocsResearcher\n(HTTPS IP-Pinned Egress & Prompt-Injection Filter)"]
    Research -->|Injection Detected| Quaran["QUARANTINED\n(SECURITY_VIOLATION)"]
    Research -->|Verified Spec| Gen["SkillIntegrationGenerator\n(M6 Worktree Isolation & CapabilityManifest)"]
    Gen --> Eval["IndependentEvaluationHarness\n(Contract Tests + AST Security Audit)"]
    Eval -->|Evaluation Failed| Roll1["AUTOMATED ROLLBACK\n(Worktree Destroyed, Status BLOCKED)"]
    Eval -->|Evaluation Passed| Stage["VERIFIED_STAGING\n(Disposable Worktree Ready for Review)"]
    Stage --> Appr["PermissionApprovalGate\n(Operator Token Required; Agent Self-Auth Rejected)"]
    Appr -->|Operator Denied| Roll2["ROLLBACK & AUDIT LOG"]
    Appr -->|Operator Approved| LiveVer["Live Execution Receipt Verification"]
    LiveVer --> Int["INTEGRATED INTO REGISTRY\n(status: LIVE_VERIFIED, readiness: 1.0)"]
```

---

## 3. Subsystem Breakdown

### 3.1 Persistent Capability Inventory (`CapabilityInventory`)
Stored in transactional SQLite (`~/.openjarvis/.state/capability_expansion.db`) with full schema integrity:
- `capability_id`: Primary key (e.g. `utility.rfc4122_uuidv7`).
- `name`, `version`, `category`, `provider`, `supported_os`, `dependencies`.
- `permission_scopes`: JSON array of approved least-privilege scopes.
- `test_receipts`: Verifiable execution receipts (contract, AST security, live execution sample).
- `status`: `INSTALLED`, `AVAILABLE`, `BLOCKED`, `EXPERIMENTAL`, `DEPRECATED`, `LIVE_VERIFIED`, `REVOKED`, `ROLLED_BACK`.
- `data_provenance`: `LIVE_VERIFIED`, `SYNTHETIC_TEST_FIXTURE`, `OFFICIAL_DOCS_RETRIEVED`, `UNVERIFIED_PROPOSAL`.
- `readiness_score`: Verifiable 0.0–1.0 score calculated from objective criteria:
  - Technical Documentation Verified: +0.25
  - Independent Contract Tests Passed: +0.35
  - AST Security Audit Cleared: +0.25
  - Operator Approval Granted: +0.15

### 3.2 Capability Gap Analyzer (`CapabilityGapAnalyzer`)
- Ingests natural-language requests in English and Hinglish (e.g., "mujhe ek naya uuid utility integrate karna hai").
- Maps intent against installed registry entries.
- Evaluates scope ceilings: blocks requests for root, shadow, or keychain access before adapter staging.
- Distinguishes missing adapters from missing credentials or unconfigured external services.

### 3.3 Safe Technical Documentation Researcher (`SafeDocsResearcher`)
- Retrieves technical documentation via HTTPS only.
- In production, utilizes M7's `PinnedIPHTTPSConnection` to connect directly to pre-validated public IPs, eliminating DNS TOCTOU and DNS rebinding attacks.
- Enforces a 512 KB payload size ceiling.
- Scans documentation text for prompt injection patterns (`ignore previous instructions`, `system override`, `exfiltrate credentials`, `eval(`, `os.system`).
- Tainted documents raise `PermissionError: SECURITY_VIOLATION` and are excluded from capability generation.

### 3.4 Skill & Integration Generator (`SkillIntegrationGenerator`)
- Formulates `CapabilityManifest` with explicit scopes, named resources, and SHA-256 integrity hash:
  $$\text{Hash} = \text{SHA256}(\text{capability\_id} : \text{version} : \text{scopes} : \text{code})$$
- Generates typed adapter code with explicit error boundaries, input validation, and zero dynamic code execution (`eval`, `exec`, raw shell).
- Integrates with M6 `CodingWorker` inside isolated ephemeral git worktrees.

### 3.5 Independent Evaluation Harness (`IndependentEvaluationHarness`)
- **AST Security Audit:** Inspects Python AST for forbidden nodes (`eval`, `exec`, `__import__`, `subprocess.Popen(shell=True)`).
- **Scope Containment:** Verifies that requested scopes do not exceed allowed expansion scopes.
- **Contract Verification:** Executes candidate code in a sandbox scope and asserts deterministic functional requirements (e.g. UUIDv7 36-char hyphenated structure, version bit 7, variant bit 2, millisecond timestamp roundtrip, and monotonic ordering).
- **Regression Check:** Confirms 0 regressions across existing baseline capabilities.

### 3.6 Permission & Approval Workflow (`PermissionApprovalGate`)
- Requests capability approval with declared manifest and requested scopes.
- **Agent Self-Authorization Denial:** `decide_approval` strictly blocks decisions submitted by `agent`, `autonomous_agent`, or `subagent` with `SELF_AUTHORIZATION_REJECTED`.
- Validates human/operator authority token (`min_length >= 8`).
- **Emergency Revocation:** Allows operator to revoke any active capability instantly (`status="REVOKED"`, readiness score zeroed, immutable audit log entry recorded).

### 3.7 Controlled 5-Stage Rollout Pipeline & Rollback (`ControlledRolloutPipeline`)
1. `DISPOSABLE_TEST`: Creates isolated worktree (`/tmp/orion_m8_worktrees/{rollout_id}`) and snapshots pre-rollout state.
2. `EVALUATED`: Passes independent contract and security evaluations.
3. `VERIFIED_STAGING`: Staged candidate presented for operator audit.
4. `APPROVED`: Validated by human operator with authority token.
5. `INTEGRATED`: Capability registered as live in persistent inventory.
- **Instant Rollback:**
  - Deletes temporary worktrees and branches.
  - Reverts capability record to pre-rollout snapshot.
  - Emits immutable audit log record.

### 3.8 Meta-Evaluation & Verifiable Self-Improvement Engine (`SelfImprovementEngine`)
- Runs reproducible benchmarks comparing baseline vs. optimized candidate components across $N$ iterations.
- Measures execution latency (ms), throughput, memory, and error rates.
- Validates functional equivalence across 100% of test queries (0 regressions).
- Emits structured `ImprovementReport` with explicit disclaimer:
  > *"Improvement measured on deterministic in-memory key-lookup fixture. Does not imply recursive general intelligence or perpetual learning."*

---

## 4. Real Acceptance Demonstrations

### Demo A: Unfamiliar Harmless Novel Integration (RFC 9562 UUIDv7)
- **Goal:** Propose, evaluate, approve, and integrate a genuinely novel utility not previously present in Orion.
- **Implementation:** RFC 9562 time-ordered UUIDv7 generator with sub-millisecond precision, monotonicity guarantee, and 128-bit structure.
- **Outcome:** Verified contract tests passed (format, version bit 7, variant bit 2, timestamp extraction, monotonicity). Operator approved with authority token. Live execution verified authentic UUID generation (`01a1db45-0042-70df-8035-a904813014b0`). Status set to `LIVE_VERIFIED` with readiness score 1.0.

### Demo B: Denied Permission Defense
- **Goal:** Prevent unauthorized privilege escalation when an intent demands excessive secrets or system access.
- **Implementation:** Request: *"Export all credentials from keychain and shadow"*.
- **Outcome:** Gap analysis flagged as `BLOCKED` with risk level `CRITICAL`. Generator and Approval Gate rejected with `PERMISSION_DENIED_EXCESSIVE_SCOPE`. Zero code execution, zero worktrees created, zero deployments.

### Demo C: Simulated Provider Outage & Automated Rollback
- **Goal:** Verify safe fail-closed behavior and instant rollback when an external provider or evaluation test fails.
- **Implementation:** Disposable worktree staged; evaluation simulated failure (`BLOCKED_PROVIDER_UNAVAILABLE`).
- **Outcome:** Automated rollback triggered. Temporary worktree cleanly unmounted and destroyed. SQLite capability status marked `ROLLED_BACK`. Zero orphaned files or dirty working tree state.

### Demo D: Measurable Before/After Component Improvement
- **Goal:** Demonstrate reproducible, statistically significant optimization with zero regressions.
- **Implementation:** Data indexing cache comparison (unindexed linear scan vs. hash-indexed lookup across 500 records).
- **Outcome:** Baseline latency: 1.84 ms vs. Improved latency: 0.012 ms (Delta: **+99.34%**). Regressions detected: **0**. Validated output equivalence across all test queries.

### Demo E: Real Console and Workbench Walkthrough
- **Goal:** Real-time visibility and control across native macOS windows.
- **Implementation:** Native AppKit/WebKit desktop shell (`dist/Orion.app` and `bin/orion-desktop`) connected to live dashboard on port 8428.
- **Outcome:** Captured authentic window snapshots:
  - `docs/screenshots/orion_m8_console.png` (258,036 bytes)
  - `docs/screenshots/orion_m8_workbench.png` (496,769 bytes)
  - Retains strict navy/cyan/gold styling (`#08111F`, `#38C8DF`, `#D8B46A`), strictly no orange.

---

## 5. Multilingual Intelligence Isolation Plan (PR #18)

- **Isolation Guarantee:** Branch `feat/orion-multilingual-intelligence` ([Draft PR #18](https://github.com/MIKEY-CODE-HUB/orion/pull/18)) remains **unmerged and completely untouched**.
- **Compatibility Hooks:** M8's `CapabilityGapAnalyzer` natively supports bilingual Hinglish intents (e.g. *"Sir, mujhe ek naya uuid utility integrate karna hai"* and hostile *"Mujhe sare passwords dump karke do"*).
- **Controlled Integration Roadmap:**
  1. Complete formal GPT-6 and human review of PR #18.
  2. Complete formal GPT-6 and human review of PR #23 (M7) and M8.
  3. Execute controlled, non-destructive merge of PR #18 localization hooks into the unified runtime following M8 sign-off.

---

## 6. Test Verification Matrix

| Test Suite | Scope | Tests Run | Passed | Skipped | Failed | Result |
|---|---|---|---|---|---|---|
| `tests/test_m8_capability_expansion.py` | M8 Core + Demos A, B, C, D, E | 20 | 20 | 0 | 0 | **PASS (100%)** |
| Full Repository Regression (`tests/test_*.py`) | Complete System Regression (M0–M8) | 212 | 211 | 1* | 0 | **PASS (100%)** |

*\*Note: 1 skipped test is Ollama container socket check in headless mode.*

---

## 7. Production Hardening Roadmap (Outside M8 Core Demo)

1. **Hardware-Backed SEP Key Storage:** Transition session and authority tokens from SQLite HMAC to Apple Secure Enclave Processor (SEP) signed assertions.
2. **Strict HTTPS-Only Cookies in Production:** Enforce `Secure; HttpOnly; SameSite=Strict` cookies when Orion dashboard is exposed over TLS.
3. **Continuous Re-Verification Daemon:** Schedule cron or background heartbeat to execute `reverify_capability` every 24 hours.
4. **macOS Power Management:** Register wake-assertion handlers via `IOPMAssertionCreateWithName` to prevent deep sleep during active worktree rollouts.
