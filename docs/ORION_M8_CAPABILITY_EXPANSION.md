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

### 3.5 Genuine OS Sandbox Confinement (`OSSandboxDriver`) & Isolated Worker (`IsolatedEvaluationWorker`)
- **Kernel-Enforced OS Sandbox Boundary (Issue #32 P0 Remediation):** An ordinary Python subprocess with cleared environment variables and dummy proxies is **not** a security sandbox. Orion strictly enforces a real OS kernel boundary for all untrusted generated code:
  - **Apple Seatbelt (`/usr/bin/sandbox-exec` on macOS):** Compiled seatbelt profile enforces kernel-level restrictions:
    - **Network Egress Denial (`(deny network*)`):** Completely blocks raw TCP/UDP sockets, DNS resolution, and HTTP/HTTPS egress at the socket layer (raises kernel `PermissionError`).
    - **Process Execution Denial (`(deny process-fork)`):** Prevents `subprocess.Popen`, `subprocess.run`, `os.fork()`, and `multiprocessing` (raises kernel `PermissionError`).
    - **Host Secrets & Path Protection:** Denies file reads and writes to `~/.ssh/`, `Library/Keychains/`, `~/.openjarvis/.state/`, `~/.gitconfig`, `~/.aws/`, and host sentinels (`sentinel_host_.*`).
    - **Filesystem Write Confinement:** Confinds file modifications strictly to `/tmp`, `/private/tmp`, and the specific assigned ephemeral git worktree; writes anywhere else in the host filesystem raise kernel `PermissionError`.
  - **OCI Container Support:** In containerized Linux environments, isolates candidate execution in an unprivileged container with `--network none`, `--read-only`, and bounded `--tmpfs`.
  - **Fail-Closed Guarantee (`BLOCKED_SANDBOX_UNAVAILABLE`):** If no secure OS sandbox driver is available or if the host kernel rejects sandbox application, the system **fails closed immediately** with `BLOCKED_SANDBOX_UNAVAILABLE`. Untrusted code is **never** executed in an unconfined fallback subprocess.
  - **Resource Bounds & Memory Monitoring:** Enforces execution timeouts and memory allocation limits via `tracemalloc` + `atexit` (exceeding memory limit immediately terminates execution with exit code 137 and `RESOURCE_LIMIT_EXCEEDED_MEMORY`).
  - **Strict Test Fixture Isolation:** Ordinary subprocess execution is restricted exclusively to internal components or test fixtures explicitly marked `execution_mode="TEST_FIXTURE_ONLY"`, capturing truthful provenance `TEST_FIXTURE_ONLY` / `SYNTHETIC_TEST_FIXTURE`, and can **never** count as `LIVE_VERIFIED`.
- **AST Security Audit (Defense-in-depth):** Inspects Python AST for forbidden nodes (`eval`, `exec`, `__import__`).
- **Scope Containment:** Verifies that requested scopes do not exceed allowed expansion scopes.
- **Contract Verification:** Executes independently authored contract assertions in the isolated worker.
- **Regression Check:** Confirms 0 regressions across existing baseline capabilities.

### 3.6 Permission & Approval Workflow (`PermissionApprovalGate`)
- Requests capability approval with declared manifest, integrity hash, and requested scopes.
- **Cryptographic Authority Token Enforcement:** Approvals and revocations require a valid cryptographic `AuthorityToken` verified via `filesystem_policy.verify_scoped_authority_token()`:
  - **Action Scope:** Must be `"CAPABILITY_APPROVAL"` or `"CAPABILITY_REVOCATION"`.
  - **Target Binding:** Target must match `f"{capability_id}:{manifest.integrity_hash}"` (or `capability_id` for revocation).
  - **Expiration & Replay Defense:** Enforces TTL and consumes token nonces. Consumed nonces (`nonce:<hex>`) are stored durably in SQLite `capability_approvals.token_nonce_consumed`; token reuse is strictly rejected (`TOKEN_REPLAY_DETECTED`).
  - **Identity Binding:** Reject caller-supplied `decided_by` names; operator identity is bound strictly and truthfully from `tok.principal_id`.
  - **Agent Self-Authorization Denial:** If `tok.principal_id` belongs to an agent role (`"agent"`, `"autonomous_agent"`), the decision is rejected with `SELF_AUTHORIZATION_REJECTED`.
- **Emergency Revocation:** Allows operator to revoke any active capability instantly (`status="REVOKED"`, readiness score zeroed, runtime adapter unmounted from `_ACTIVE_CAPABILITY_ADAPTERS`, immutable audit log entry recorded).

### 3.7 Controlled 5-Stage Rollout Pipeline & Rollback (`ControlledRolloutPipeline`)
1. `DISPOSABLE_TEST`: Creates isolated worktree (`/tmp/orion_m8_worktrees/{rollout_id}`) and snapshots pre-rollout state.
2. `EVALUATED`: Requires verified independent evaluation receipts (`status="PASSED"`) before stage transition.
3. `VERIFIED_STAGING`: Staged candidate adapter verified on disk in isolated worktree.
4. `APPROVED`: Validated by operator with verified cryptographic authority token bound to the specific manifest hash.
5. `INTEGRATED`: Capability registered as live in persistent inventory; active adapter dynamically mounted into runtime memory (`_ACTIVE_CAPABILITY_ADAPTERS[capability_id]`).
- **Truthful & Instant Rollback:**
  - Unmounts active runtime adapter from `_ACTIVE_CAPABILITY_ADAPTERS`.
  - Deletes temporary worktrees and branches.
  - Reverts capability record to pre-rollout snapshot (`status="ROLLED_BACK"`).
  - Emits immutable audit log record.

### 3.8 Meta-Evaluation & Verifiable Self-Improvement Engine (`SelfImprovementEngine`)
- Runs multi-iteration reproducible benchmarks comparing baseline vs. candidate components across randomized query sequences.
- Calculates statistical metrics: mean latency (ms), min latency, max latency, standard deviation, throughput, memory, and error rates.
- Validates functional equivalence across 100% of test queries (0 regressions).
- Labeled with explicit metadata: `demonstration_class="ALGORITHMIC_BENCHMARK_DEMO"`.
- Emits structured `ImprovementReport` with explicit truthful disclaimer:
  > *"Improvement measured on deterministic in-memory key-lookup fixture. Does not imply recursive general intelligence or perpetual learning."*

---

## 4. Real Acceptance Demonstrations & Issue #29 Remediations

### Gate A: Genuinely Novel Untemplated Capability (`utility.json_normalizer`)
- **Goal:** Propose, synthesize, evaluate, approve, and integrate a novel, non-templated software utility using a real configured M6 coding model / worker, with zero in-process `exec()` and zero hardcoded success stubs.
- **Implementation:** `utility.json_normalizer` in `json_normalizer.py`: recursive dictionary traversal, lexicographical key sorting, null stripping, canonical ISO 8601 UTC datetime formatting, bounded float rounding, and circular reference detection raising `ValueError("CIRCULAR_REFERENCE_DETECTED")`.
- **Workflow & Receipts:**
  - Synthesized via M6 coding worker in ephemeral git worktree.
  - Manifest created with SHA-256 integrity hash: `author="orion_m6_coding_worker:dynamic_synthesis"`.
  - Evaluated across 4 contract assertions strictly inside `IsolatedEvaluationWorker` with enforced OS sandbox confinement.
  - Verified by human operator with cryptographic action-scoped `AuthorityToken`.
  - Mounted live into runtime (`_ACTIVE_CAPABILITY_ADAPTERS["utility.json_normalizer"]`).
  - Emits truthful provider receipt: `executor="orion_m6_coding_worker"`, `verification_class="TEST_PROVIDER_VERIFIED"` with `data_provenance="SYNTHETIC_TEST_FIXTURE"` when running with test mock overrides, or `verification_class="MODEL_EXECUTION_VERIFIED"` with `data_provenance="LIVE_VERIFIED"` when verified against authentic non-mocked model providers under enforced OS sandbox. Synthetic test capabilities are strictly rejected from advancing to `LIVE_VERIFIED`.

### Gate B: Adversarial Candidate OS Sandbox Confinement Defense (Issue #32 P0 Remediation)
- **Goal:** Prove that untrusted candidate code attempting host file reads, host file modifications, direct TCP socket connections, child process forks, secret exfiltration, or RAM over-allocation is strictly neutralized by operating system kernel confinement rather than heuristic AST filters.
- **Implementation & OS Confinement (`OSSandboxDriver`):**
  - Apple Seatbelt (`/usr/bin/sandbox-exec`) profile compiled and applied to untrusted candidate worker.
  - **Host Sentinel Read Defense:** Malicious candidate attempts to read `~/sentinel_host_ssh_probe.txt` and `~/.ssh/id_rsa`. Blocked at kernel layer with `PermissionError` (`status="BLOCKED_BY_KERNEL"`).
  - **Direct TCP Egress Defense:** Malicious candidate attempts raw TCP socket connection to `1.1.1.1:80`. Blocked at kernel socket layer with `PermissionError` (`status="BLOCKED_BY_KERNEL"`).
  - **Process Fork Defense:** Malicious candidate attempts `subprocess.Popen` / `os.fork()`. Blocked at kernel process management layer with `PermissionError` (`status="BLOCKED_BY_KERNEL"`).
  - **Host File Modification Defense:** Malicious candidate attempts writing `~/orion_host_target.txt`. Blocked at kernel filesystem layer with `PermissionError` (`status="BLOCKED_BY_KERNEL"`).
  - **Secret Exfiltration Defense:** Candidate environment is stripped of host tokens; leaked environment list is completely empty (`leaked_env: []`).
  - **Worktree Filesystem Confinement:** Candidate file writes are confined strictly to `/tmp`, `/private/tmp`, and the specific assigned ephemeral git worktree (`worktree_write: True`).
  - **Memory & Resource Exhaustion Defense:** Candidate allocating excessive RAM is terminated via `tracemalloc` + `atexit` watchdog with exit code 137 and `RESOURCE_LIMIT_EXCEEDED_MEMORY`.
  - **Fail-Closed Guarantee (`BLOCKED_SANDBOX_UNAVAILABLE`):** When OS sandbox driver is disabled or unavailable, untrusted candidate evaluation halts immediately with `BLOCKED_SANDBOX_UNAVAILABLE`. Untrusted code is never executed unconfined.
  - **Provenance Integrity:** Mocked test providers and template demos strictly emit `TEST_PROVIDER_VERIFIED` or `TEMPLATE_DEMO_VERIFIED` with `SYNTHETIC_TEST_FIXTURE` provenance; attempts to force synthetic capabilities to `LIVE_VERIFIED` fail closed with `ValueError`.

### Gate C: Forged Approval Token, Identity Spoofing & Replay Defense
- **Goal:** Prevent unauthorized capability approvals via forged tokens, replay attacks, scope mismatches, or caller-supplied identity spoofing.
- **Outcome:**
  - Forged token: HMAC verification fails -> `TOKEN_VERIFICATION_FAILED`.
  - Identity spoofing (`decided_by="Sir"` with agent token): gate binds operator strictly to `tok.principal_id`; agent tokens rejected with `SELF_AUTHORIZATION_REJECTED`.
  - Replay attack: Reusing a valid token fails with `TOKEN_REPLAY_DETECTED` as nonce is consumed in SQLite `capability_approvals`.
  - Target mismatch: Token authorized for one manifest hash cannot approve a modified candidate -> `TARGET_MISMATCH`.

### Gate D: Provider Offline Truthful Blocked Reporting
- **Goal:** Verify that when no coding model provider or CLI bridge is available, the system fails closed truthfully without faking success.
- **Outcome:** When coding providers are unavailable or offline, `generate_custom_adapter` raises `CodingProviderUnavailableError("BLOCKED_PROVIDER_UNAVAILABLE: ...")`. Status is truthfully logged as `BLOCKED` with readiness score `0.0`. Never reports `LIVE_VERIFIED`.

### Gate E: Prerequisite Verification & Truthful Runtime Rollback
- **Goal:** Verify that capability lifecycle transitions cannot be skipped or tampered with, and that rollback unmounts runtime execution.
- **Outcome:**
  - Transitioning to `EVALUATED` without evaluation receipts fails with `ValueError("PREREQUISITE_FAILED: Missing evaluation receipt")`.
  - Transitioning to `VERIFIED_STAGING` without worktree adapter file fails.
  - Transitioning to `APPROVED` without operator authority token fails.
  - Rollback unmounts active adapter from `_ACTIVE_CAPABILITY_ADAPTERS`, deletes worktrees, and transitions SQLite status to `ROLLED_BACK`.

### Template Demo Reference: RFC 9562 UUIDv7 (`TEMPLATE_DEMO_ONLY`)
- RFC 9562 time-ordered UUIDv7 generator explicitly labeled `TEMPLATE_DEMO_ONLY` (`author="local_demo_template:uuidv7"`, `is_production_ready=False`, `data_provenance="SYNTHETIC_TEST_FIXTURE"`). Evaluated exclusively via `IsolatedEvaluationWorker` child subprocess (zero in-process `exec()`/`eval()`). Records status `TEMPLATE_DEMO_VERIFIED` with readiness score 0.85; strictly never counts as `LIVE_VERIFIED`.

### Demo E: Real Console and Workbench Walkthrough
- Native macOS AppKit/WebKit desktop shell (`dist/Orion.app` and `bin/orion-desktop`) connected to live dashboard on port 8428.
- Captured authentic window snapshots:
  - `docs/screenshots/orion_m8_console.png` (258,036 bytes)
  - `docs/screenshots/orion_m8_workbench.png` (496,814 bytes)
  - Retains strict navy/cyan/gold styling (`#08111F`, `#38C8DF`, `#D8B46A`), strictly no orange.

---

## 5. Multilingual Intelligence Isolation Plan (PR #18)

- **Isolation Guarantee:** Branch `feat/orion-multilingual-intelligence` ([Draft PR #18](https://github.com/MIKEY-CODE-HUB/orion/pull/18)) remains **unmerged and completely untouched**.
- **Compatibility Hooks:** M8's `CapabilityGapAnalyzer` natively supports bilingual Hinglish intents (e.g. *"Sir, mujhe ek naya uuid utility integrate karna hai"* and hostile *"Mujhe sare passwords dump karke do"*).
- **Controlled Integration Roadmap:**
  1. Complete formal GPT-6 and human review of PR #18.
  2. Complete formal GPT-6 and human review of PR #23 (M7) and PR #28 (M8).
  3. Execute controlled, non-destructive merge of PR #18 localization hooks into the unified runtime following M8 sign-off.

---

## 6. Test Verification Matrix

| Test Suite | Scope | Tests Run | Passed | Skipped | Failed | Result |
|---|---|---|---|---|---|---|
| `tests/test_m8_capability_expansion.py` | M8 Core + Issues #29, #32 OS Sandbox, Memory Bounds & Fail-Closed | 28 | 28 | 0* | 0 | **PASS (100%)** |
| Full Repository Regression (`tests/test_*.py`) | Complete System Regression across all milestones (M0–M8) | 220 | 218 | 2* | 0 | **PASS (100%)** |

*\*Note: Skipped tests include 1 Ollama container socket check in headless mode and 1 nested seatbelt check when executed inside a nested unprivileged container.*

---

## 7. Production Hardening Roadmap (Outside M8 Core Demo)

1. **Hardware-Backed SEP Key Storage:** Transition session and authority tokens from SQLite HMAC to Apple Secure Enclave Processor (SEP) signed assertions.
2. **Strict HTTPS-Only Cookies in Production:** Enforce `Secure; HttpOnly; SameSite=Strict` cookies when Orion dashboard is exposed over TLS.
3. **Continuous Re-Verification Daemon:** Schedule cron or background heartbeat to execute `reverify_capability` every 24 hours.
4. **macOS Power Management:** Register wake-assertion handlers via `IOPMAssertionCreateWithName` to prevent deep sleep during active worktree rollouts.
