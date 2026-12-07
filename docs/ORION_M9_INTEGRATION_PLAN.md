# Milestone M9: Unified Integration Sprint Plan (Issue #31)
**Seven-Day Quality-Gated Orion Sprint: Real-World M8–M10, Quant BRAIN & Expert Workflows**
*Execution Window: 15 November 2026 – 21 November 2026*

---

## 1. Executive Summary & Objective

The objective of Milestone M9 is to unite all completed milestones (M0 through M8) and the isolated Multilingual Intelligence branch ([PR #18](https://github.com/MIKEY-CODE-HUB/orion/pull/18)) into a single, cohesive, production-grade autonomous operating system. 

Following the completion of Milestone M8 and the resolution of P0 security boundaries in [Issue #32](https://github.com/MIKEY-CODE-HUB/orion/issues/32) (kernel-enforced Apple Seatbelt OS sandbox, memory limit watchdogs, fail-closed isolation, and truthful synthetic provenance), Orion enters this 7-day sprint prioritized around the owner's real-world workflows:
1. **Full-Stack Autonomous Engineering**: End-to-end feature lifecycle across frontend, backend, database, and CI.
2. **AI/ML Experimentation Pipeline**: Reproducible dataset ingestion, train/test splitting, leakage verification, and comparative model evaluation.
3. **WorldQuant BRAIN Simulation Automation**: Secure, rate-limited, authorized quantitative simulation queue with strict API compliance, idempotency, and truthful receipts.
4. **Natural Hinglish & Voice Assistant**: Native macOS voice daemon with bilingual Hindi/English dialogue, persistent conversational memory, and wake/sleep triggers.
5. **Authorized n8n Automation Connector**: Scoped API integration for workflow generation, validation, and monitoring without fabricated execution receipts.
6. **Research-First Multi-Agent Architecture**: Verifiable web/literature citations with strict SSRF and DNS rebinding protections.

> [!IMPORTANT]
> **Sprint Governance & Hard Stop Rule**: 
> The 7-day timeframe is a rigorous review and delivery checkpoint, **never** permission to fake completion, simulate third-party API successes, or bypass security gates. All provider interactions must truthfully emit one of: `LIVE`, `TESTED_WITH_MOCK`, `NOT_CONFIGURED`, `FAILED`, or `UNSUPPORTED`. PR #28 remains in **DRAFT** until GPT-6 and human operator approval. No branch merges into `main` or production deployments may occur without explicit operator authority tokens.

---

## 2. Branch & Pull Request Inventory

The repository maintains an auditable, linear lineage across milestones:

| Milestone / Workstream | Active Git Branch | Draft Pull Request | Base Branch | Status & Lineage |
|---|---|---|---|---|
| **M0–M2 Foundations** | `feat/orion-m2-memory-model-delegation` | [PR #2](https://github.com/MIKEY-CODE-HUB/orion/pull/2) | `main` | Audited; superseded by downstream branches |
| **M3 Durable Orchestration** | `feat/orion-m3-durable-agents` | [PR #3](https://github.com/MIKEY-CODE-HUB/orion/pull/3) | `main` | Audited; foundational multi-agent spine |
| **M4 Native UI (Console/Workbench)** | `feat/orion-m4-console-workbench` | [PR #6](https://github.com/MIKEY-CODE-HUB/orion/pull/6) | `feat/orion-m3-durable-agents` | Navy/cyan/gold AppKit & WebKit dual windows |
| **M5 Personal Assistant & Comms** | `feat/orion-m5-personal-assistant` | [PR #10](https://github.com/MIKEY-CODE-HUB/orion/pull/10) | `feat/orion-m4-console-workbench` | Voice daemon, calendar, email, Telegram |
| **M6 Engineering Organization** | `feat/orion-m6-engineering-organization` | [PR #14](https://github.com/MIKEY-CODE-HUB/orion/pull/14) | `feat/orion-m5-personal-assistant` | Multi-agent software org, QA certificates |
| **Multilingual Intelligence** | `feat/orion-multilingual-intelligence` | [PR #18](https://github.com/MIKEY-CODE-HUB/orion/pull/18) | `feat/orion-m6-engineering-organization` | Hinglish NLP, dynamic reply matching |
| **M7 Business Operations** | `feat/orion-m7-business-operations` | [PR #23](https://github.com/MIKEY-CODE-HUB/orion/pull/23) | `feat/orion-m6-engineering-organization` | Chief-of-staff, tenant sessions, Pinned-IP SSRF |
| **M8 Capability Expansion** | `feat/orion-m8-capability-expansion` | [PR #28](https://github.com/MIKEY-CODE-HUB/orion/pull/28) | `main` (based on M7 commit `649b6f6`) | OS sandbox (Seatbelt), token gate, rollback |

### Verified Non-Destructive Merge Sequence
To integrate all features without regressions:
```mermaid
graph TD
    M6["M6: Engineering Org (commit 379d415)"] --> M7["M7: Business Ops (commit 649b6f6)"]
    M6 --> PR18["PR #18: Multilingual Intelligence (commit e75c32d)"]
    M7 --> M8["M8: Capability Expansion (commit 30c60a3 + Issue #32)"]
    M8 --> M9Branch["feat/orion-m9-unified-system"]
    PR18 -.->|"Non-destructive merge of language_intelligence.py"| M9Branch
    M9Branch --> Verification["Comprehensive 220+ Test Verification Suite"]
```

---

## 3. Parallel Workstreams & Quality Gates

### Workstream 1: M8 Formal Closure & Kernel Confinement (Day 1 - 15 Nov)
- **Status:** **COMPLETE** (Issues #27, #29, and #32 remediated).
- **Quality Gate:** Real Apple Seatbelt kernel denials verified via `tests/test_m8_capability_expansion.py` (28/28 tests passing):
  - Host file reads denied (`~/sentinel_host_ssh_probe.txt` -> `BLOCKED_BY_KERNEL`).
  - Direct TCP sockets denied (`1.1.1.1:80` -> `BLOCKED_BY_KERNEL`).
  - Child process forks denied (`process-fork` -> `BLOCKED_BY_KERNEL`).
  - Host file modifications denied (`~/orion_host_target.txt` -> `BLOCKED_BY_KERNEL`).
  - Excess memory terminated via `tracemalloc` + `atexit` watchdog (exit code 137).
  - Fail-closed behavior on sandbox unavailability (`BLOCKED_SANDBOX_UNAVAILABLE`).
  - Truthful provenance enforced: test mocks and templates never advance to `LIVE_VERIFIED`.

### Workstream 2: Core M9 Unified Integration & Multilingual Intelligence (Day 2 - 16 Nov)
- **Status:** **COMPLETE** (PR #18 safely integrated into `feat/orion-m9-unified-system`).
- **Scope:** Branch creation `feat/orion-m9-unified-system` from `feat/orion-m8-capability-expansion`. Controlled, non-destructive cherry-pick/merge of `src/language_intelligence.py` and `tests/test_multilingual_intelligence.py` from PR #18.
- **Components Integrated:**
  - `src/orion_voice_daemon.py`: Bilingual wake-word detection (*"Hey Orion"*, *"Namaste Orion"*), automatic language detection, and Hinglish speech synthesis with cascading fallback.
  - `src/orion_session.py`: Persistent conversation memory retaining cross-session context in SQLite with multilingual greetings and language detection.
  - `src/capability_expansion.py`: Production sandbox safety gate (`BLOCKED_PRODUCTION_SANDBOX_DISABLED`) strictly disabling untrusted generated code in production until macOS sandbox read-allowlisting and kernel resource limits are validated.
  - Dual Native UI: Both Operator Console (8428) and Strategic Workbench (8429) active with real-time multilingual status and capability health indicators.
- **Quality Gate:** Full test suite execution including bilingual voice and multi-tenant isolation tests. Zero regressions across M0–M8 (248 tests passing, 0 failures).

### Workstream 3: Real Full-Stack Feature Lifecycle (Day 3 - 17 Nov)
- **Scope:** Autonomous implementation of a genuine, end-to-end full-stack feature within an unfamiliar isolated repository fixture.
- **Workflow:**
  1. Frontend UI: Reactive TypeScript/JavaScript interface component.
  2. Backend Service: Typed REST API endpoint with strict input validation.
  3. Database Persistence: SQLite/PostgreSQL schema migration and transactional data access.
  4. QA & Security Verification: Independent Playwright/browser tests, API contract tests, and OWASP security audits.
- **Quality Gate:** Real pull request opened with automated QA certificate, 100% passing tests, and scoped human approval required before staging deployment.

### Workstream 4: AI/ML Reproducible Experimentation Pipeline (Day 3/4 - 17-18 Nov)
- **Status:** **COMPLETE** (Implemented in `src/ml_experimentation.py` and verified via `tests/test_m9_unified_integration.py`).
- **Scope:** Verifiable machine learning experimentation engine.
- **Workflow:**
  1. Dataset Ingestion: Ingests raw structured tabular dataset with SHA-256 data hashing and schema validation.
  2. Integrity & Leakage Auditing: Validates temporal ordering (`max(train_ts) < min(test_ts)`), strictly raising `LeakageDetectedError("FUTURE_LEAKAGE_DETECTED")` on lookahead violation.
  3. Model Training & Evaluation: Evaluates baseline heuristics (MajorityClassifier, MeanRegressor) vs. statistical ML models (pure NumPy `LogisticClassifier` with L2 regularization, closed-form `RidgeRegressor`).
  4. Comparative Report & Financial Metrics: Emits structured evaluation report (`accuracy`, `precision`, `recall`, `F1`, `ROC-AUC`, `MSE`, `RMSE`, `R2`, annualized Sharpe ratio `(mean / std) * sqrt(252)`, max drawdown).
  5. Cryptographic Model Promotion Gate: Action and target bound `AuthorityToken` verification (`action="ML_MODEL_PROMOTION"`), consumed nonce replay defense, agent self-authorization denial, and prohibition against promoting `SYNTHETIC_TEST_FIXTURE` to `LIVE_VERIFIED`.
- **Quality Gate:** Deterministic replay yielding identical scores; explicit synthetic data labeling; 100% passing tests in `tests/test_m9_unified_integration.py`.

### Workstream 5: WorldQuant BRAIN Simulation Automation (Day 4/5 - 18-19 Nov)
- **Status:** **COMPLETE** (Implemented and independently verified under Milestone M9-Q, Issue #34).
- **Module:** `src/brain_simulation_engine.py` (1,150+ lines) & `tests/test_m9q_brain_simulations.py` (14/14 tests passing).
- **Scope:** Autonomous, compliant alpha simulation management for WorldQuant BRAIN.
- **Architecture & Safety Constraints:**
  - **Compliance First:** Official API client targeting `https://api.worldquantbrain.com` (`POST /authentication`, `POST /simulations`, `GET /simulations/{id}`). Strictly adheres to platform terms, consultant daily limits, and rate limits.
  - **Credential Security:** Authentication tokens retrieved strictly from macOS Keychain (`orion_worldquant_brain`), sanitized environment variables (`WORLDQUANT_BRAIN_EMAIL`/`PASSWORD`), or `~/.openjarvis/.state/brain_credentials.json` (strictly `0600` mode); zero credentials in commands, URLs, or logs.
  - **Durable Alpha Queue:** Transactional SQLite store (`brain_simulation_queue.db`) across 4 tables with atomic batch claims, worker leases, and crash/wake recovery restoring abandoned leases without duplicate charging.
  - **FastExpr Validation & Deduplication:** AST/regex validation across TS, CS, Group, Math, and Logical operators; canonical SHA-256 deduplication (`alpha_hash`); 50-alpha offline fixture across Momentum, Mean Reversion, Volume, Fundamentals, and Multi-Factor strategies.
  - **Rate Limiting & Concurrency:** Concurrency ceiling of 3 concurrent simulations; sliding-window token-bucket pacing (60 req/min); exponential backoff with jitter on HTTP 429 (`Retry-After`).
  - **Candidate Evaluation:** Evaluates completed simulation metrics against strict qualification criteria (Sharpe $\ge 1.25$, Fitness $\ge 1.0$, Turnover $1\% \le T \le 70\%$, Drawdown $\le 25\%$).
  - **Receipt Truthfulness:** Fail-closed `BLOCKED_ACCESS` when credentials unconfigured; authentic platform receipts with non-sensitive fields; synthetic test fixtures strictly labeled `SYNTHETIC_TEST_FIXTURE` and barred from `LIVE_PLATFORM_VERIFIED`.
  - **Approval Gate for Alpha Submission:** Final submission of qualifying alphas to BRAIN strictly requires a cryptographic `AuthorityToken` (`action="BRAIN_ALPHA_SUBMISSION"`); single-use token nonces consumed in SQLite; autonomous agent self-authorization strictly blocked (`SELF_AUTHORIZATION_REJECTED`).
  - **Empirical Throughput Benchmarking:** Validates empirical latency (~45.0s) and models 1,500 completed simulations / week feasibility ($1,500/week = 214.28/day = 8.93/hour$), proving theoretical capacity (~5,760/week) and quota-bounded capacity (~3,500/week) with mandatory compliance disclaimer.
  - **Native UI & REST API:** Integrated WorldQuant BRAIN cards into Operator Console & Strategic Workbench; 10 authenticated REST endpoints; conversational Hinglish command dispatch.
- **Quality Gate:** 14/14 passing tests in `tests/test_m9q_brain_simulations.py` and full regression pass (262/262).

### Workstream 6: Authorized n8n Automation Connector (Day 6 - 20 Nov)
- **Scope:** Integration with n8n workflow automation platform via official REST API.
- **Workflow:**
  - Generates valid n8n workflow JSON schemas from high-level natural language descriptions.
  - Validates node connections, credentials, and parameters against n8n schema specifications.
  - Imports workflows via authenticated n8n API (`POST /api/v1/workflows`).
  - Activates and monitors execution telemetry via webhook or polling.
  - Fails closed with `NOT_CONFIGURED` if n8n instance is unreachable; zero simulated execution receipts.
- **Quality Gate:** Successful creation, validation, import, and test execution of an authentic multi-step workflow on a real or local n8n instance.

### Workstream 7: Specialist Multi-Agent Research & Robotics (Day 6 - 20 Nov)
- **Scope:** Deep research and specialist advisory agents operating under the M7 source-backed citation protocol.
- **Workflow:**
  - Fact-grounded literature and documentation search with Pinned-IP HTTPS connections.
  - Robotics simulation adapter: Confined exclusively to virtual physics simulations (e.g. PyBullet or Isaac Gym stub); explicit disclaimers rejecting physical real-world actuation without hardware safety interlocks.
- **Quality Gate:** 100% of claims attributed to verifiable retrieved sources; prompt injection payloads in web sources neutralized with zero execution.

### Workstream 8: Packaging, Hardening & End-to-End System Sign-Off (Day 7 - 21 Nov)
- **Scope:** Packaging Orion into a standalone, reproducible, and verifiable macOS release.
- **Deliverables:**
  - Signed and notarized desktop bundle (`dist/Orion.app`) launchable via `bin/orion-desktop`.
  - Unified background service manager (`bin/orion-daemon`) running voice, cadence, and dashboard servers.
  - Complete operational documentation: `docs/ORION_OPERATOR_MANUAL.md`.
  - Comprehensive acceptance test suite exercising all 8 workstreams in sequence.
- **Quality Gate:** End-to-end smoke test on a fresh macOS environment with zero manual hotfixes.

---

## 4. Seven-Day Chronological Execution Schedule

```mermaid
gantt
    title Orion 7-Day Quality-Gated Integration Sprint (15–21 Nov 2026)
    dateFormat  YYYY-MM-DD
    axisFormat  %d %b

    section Day 1: M8 Audit & Kernel Confinement
    Issue 32 OS Sandbox Remediation     :done, d1_1, 2026-11-15, 1d
    Adversarial Kernel Denial Tests     :done, d1_2, 2026-11-15, 1d
    Update PR 28 & M9 Planning          :active, d1_3, 2026-11-15, 1d

    section Day 2: Core M9 & Multilingual
    Branch feat/orion-m9-unified-system  :d2_1, 2026-11-16, 1d
    Integrate PR 18 Hinglish & Voice    :d2_2, 2026-11-16, 1d
    Dual Console/Workbench Verification :d2_3, 2026-11-16, 1d

    section Day 3: Full-Stack & ML Pipeline
    Full-Stack Unfamiliar App Lifecycle  :d3_1, 2026-11-17, 1d
    Reproducible ML Experiment Engine   :d3_2, 2026-11-17, 1d

    section Day 4: WorldQuant BRAIN Connector
    BRAIN API Client & Keychain Auth    :d4_1, 2026-11-18, 1d
    Alpha Queue & Deduplication Engine  :d4_2, 2026-11-18, 1d

    section Day 5: Quant Throughput & Limits
    Rate-Limiter & Concurrency Controls :d5_1, 2026-11-19, 1d
    Capacity Benchmark & Offline Receipt:d5_2, 2026-11-19, 1d

    section Day 6: n8n & Specialist Agents
    Authorized n8n REST Connector       :d6_1, 2026-11-20, 1d
    Robotics & Physics Sim Boundary     :d6_2, 2026-11-20, 1d

    section Day 7: E2E Acceptance & Packaging
    macOS App Packaging (dist/Orion.app):d7_1, 2026-11-21, 1d
    Full Regression & Operator Manual   :d7_2, 2026-11-21, 1d
    Formal Review & Demo Checkpoint     :d7_3, 2026-11-21, 1d
```

---

## 5. Security & Credential Boundary Policies

1. **Zero Credential Exposure:**
   - GitHub tokens, API keys, and sensitive secrets must **never** appear in source files, shell scripts, test assertions, environment dumps, or git logs.
   - Credentials are dynamically resolved in-memory using `git credential fill` or the macOS Keychain.
2. **Untrusted Code Execution Boundary:**
   - Candidate code synthesized by LLMs or external inputs must **strictly execute inside the kernel-enforced `OSSandboxDriver`** (`/usr/bin/sandbox-exec` Apple Seatbelt).
   - Direct network sockets, process forks, host secret reads, and host writes outside `/tmp` and the designated worktree are blocked at the kernel layer.
   - If OS sandbox confinement is unavailable, the system **fails closed immediately** with `BLOCKED_SANDBOX_UNAVAILABLE`.
3. **Scoped Cryptographic Authority Tokens:**
   - Sensitive actions (capability rollout, alpha submission, outbound communications, code merges) require single-use `AuthorityToken` verification bound to the action, target hash, and operator principal ID.
   - Nonces are consumed durably in SQLite to prevent token replay attacks.
4. **Truthful Data Provenance:**
   - Test fixtures, mock providers, and synthetic simulations must be explicitly tagged `SYNTHETIC_TEST_FIXTURE` or `TEST_PROVIDER_VERIFIED`.
   - Capabilities or metrics with synthetic provenance are strictly prohibited from advancing to `LIVE_VERIFIED` or `PRODUCTION_READY`.

---

## 6. Daily Reporting & Stop Criteria

At the conclusion of each sprint day, the agent will generate a structured progress report detailing:
- **Git Commit SHA & Active Branch**
- **Draft Pull Request URL & CI Status**
- **Tests Executed, Passed, and Skipped** (with explanations for any skips)
- **Verified Live Evidence vs. Mocked Telemetry**
- **External Blockers & Rate Limits Encountered**
- **Measured Operator Time Saved**
- **Next Day's Explicit Priority Workstream**

> [!NOTE]
> **Completion Definition**: A milestone capability is considered complete **only when verified by independent functional acceptance tests under realistic execution constraints**. Unverifiable claims or simulated receipts will immediately trigger a pause and remediation cycle.
