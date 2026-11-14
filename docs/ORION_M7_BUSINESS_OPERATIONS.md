# ORION Milestone M7: Autonomous Business Operations & Chief-of-Staff System

**Branch:** `feat/orion-m7-business-operations`  
**Base Commit:** `379d415fd47f40f146fd7ffaa8dcc2189ea4a227` (`feat/orion-m6-engineering-organization`)  
**Status:** IMPLEMENTED & VERIFIED (Draft Pull Request Stage)  
**Date:** November 14, 2026  
**Reference:** [GitHub Issue #22](https://github.com/MIKEY-CODE-HUB/orion/issues/22)

---

## 1. Executive Summary & Vision

Milestone M7 elevates Orion from an autonomous engineering organization into a **responsible, persistent Chief-of-Staff and Autonomous Business Operations System** for authorized startups and multi-project workspaces (e.g., Zenith). Orion coordinates business planning, product telemetry analytics, source-backed competitor research, customer support operations, executive decision memos, and recurring operating cadences. 

In strict adherence to the Orion Threat Model and Issue #22 directives:
- **Zero Persona Fabrication**: Replaces empty agent personas and simulated actions with authentic, verifiable business workflows and reproducible formulas.
- **Tenant & Project Isolation**: Strictly separates company and project entities in SQLite (`business_operations.db`). Project A cannot access or modify Project B without explicit cross-tenant authority (`TENANT_ACCESS_DENIED`).
- **Exact Product Analytics Math**: Ingests authorized CSV/JSON telemetry (`sessions.csv`), validates schemas, detects corrupted rows, and computes exact activation and Day-7 cohort retention rates directly from raw rows without substituted demo numbers.
- **Strict Synthetic Data Labeling**: Synthetic test fixtures are explicitly tagged `DATASET_TYPE: SYNTHETIC_TEST_FIXTURE` (`is_synthetic_fixture=True`) and never substituted into production telemetry.
- **Source-Backed Research & Fail-Closed Truthfulness**: Competitor discovery requires genuine citations, retrieval timestamps, verified URLs, and confidence scores. External text is sanitized against prompt injections. If external networks are unreachable and no authorized local source document is provided, Orion truthfully reports `BLOCKED_PROVIDER_UNAVAILABLE` fail-closed.
- **Customer Support Triage & Safety Gate**: Classifies incoming tickets, computes sentiment and urgency scores, synthesizes grounded response drafts, and flags billing disputes or security vulnerabilities for executive human escalation. Automatic unsolicited mass outreach is strictly forbidden.
- **Draft-First Scoped Communications Approvals**: All outbound emails, telegram messages, and calendar appointments are staged as drafts requiring single-use `AuthorityToken` verification with matching action (`BUSINESS_COMMUNICATION` / `CALENDAR_DISPATCH`) and target scope. Enforces double-send defense (`DUPLICATE_SUBMISSION_PREVENTED`) and replay protection via consumed nonces.
- **Cross-Functional Delegation to M6**: Seamlessly bridges business objectives into M6 specialist engineering workflows in isolated git worktrees, verifying independent QA certificates (`rcpt_qa_cert_...`).
- **Autonomous Cadence & macOS Sleep Awareness**: Persists durable recurring cadences (Daily Standup, Weekly Business Review, Monthly KPI roll-up) in SQLite with restart recovery, while clearly documenting that uninterrupted 24/7 background execution requires an always-on host due to macOS clamshell sleep limitations.
- **Observability & Circuit Breaker**: Real-time status in Console and Workbench, measured vs estimated cost reporting, immutable audit logging (`business_audit.jsonl`), and an Emergency Stop interlock halting all operations immediately.
- **M4 Visual Token Fidelity**: Adheres to the approved dark navy (`#08111F`, `#101D2D`, `#162438`), cool cyan (`#38C8DF`), ice blue (`#80B9F3`), and gold (`#D8B46A`) design tokens with strictly zero orange across both native macOS windows.

---

## 2. Architecture & Subsystem Diagram

```
                                  +---------------------------------------+
                                  |      User / Executive Directive       |
                                  +-------------------+-------------------+
                                                      |
                                                      v
                                  +---------------------------------------+
                                  |    Emergency Stop Circuit Breaker     |
                                  | (Trips on anomaly; blocks dispatches) |
                                  +-------------------+-------------------+
                                                      |
                                                      v
                                  +---------------------------------------+
                                  |      Business & Project Registry      |
                                  |  (Tenant Isolation & Scoped Context)  |
                                  +---+---------------+---------------+---+
                                      |               |               |
             +------------------------+               |               +------------------------+
             |                                        |                                        |
             v                                        v                                        v
+------------------------+        +-----------------------+        +-----------------------+
|    Business Planner    |        |   Product Analytics   |        |   Research Analyst    |
| - Objective to Goals   |        | - CSV/JSON Ingestion  |        | - Source-backed URLs  |
| - Milestone DAG Chaining|       | - Exact Row Math      |        | - Injection Defense   |
| - Owner & Due Dates    |        | - Synthetic Labeling  |        | - Fail-Closed Offline |
+------------+-----------+        +-----------+-----------+        +-----------+-----------+
             |                                |                                |
             +--------------------------------+--------------------------------+
                                              |
                                              v
                              +-------------------------------+
                              |    Business Writer Engine     |
                              | - Weekly Business Review (WBR)|
                              | - Strategic 1-Page Memos      |
                              | - Advisory Disclaimers        |
                              +---------------+---------------+
                                              |
                                              v
                              +-------------------------------+
                              | Customer Operations & Triage  |
                              | - Classification & Sentiment  |
                              | - Grounded Response Drafts    |
                              | - Sensitive Escalation Rules  |
                              +---------------+---------------+
                                              |
                                              v
                              +-------------------------------+
                              | Chief-of-Staff Approval Gate  |
                              | - Staged Outbound Drafts      |
                              | - Scoped Authority Token Gate |
                              | - Double-Send & Replay Defense|
                              | - Truthful Unconfigured Block |
                              +-------+---------------+-------+
                                      |               |
                     +----------------+               +----------------+
                     |                                                 |
                     v                                                 v
    +--------------------------------+               +--------------------------------+
    | M5 Personal Assistant Dispatch |               | M6 Engineering Org Delegation  |
    | - Email, Telegram, Calendar    |               | - Isolated Git Worktrees       |
    | - Truthful Provider Receipts   |               | - Independent QA Certificates  |
    +--------------------------------+               +--------------------------------+
```

---

## 3. Workstream Deliverables

### A. Business & Project Registry (`src/business_operations.py`)
- **Entities**: `Company`, `BusinessProject`, `BusinessGoal`, `BusinessMilestone`, `KPIEntry`, `SupportTicket`, `PendingApproval`, `CompetitorInsight`, `BusinessDocument`, `OperatingCadence`.
- **Tenant Isolation Gate**: `validate_tenant_isolation(project_id, requesting_company_id)` strictly denies cross-company access with `TENANT_ACCESS_DENIED`.
- **Relational Integrity**: SQLite foreign keys enabled with cascading deletes.

### B. Business Planning Engine
- Converts high-level objectives into actionable goals and sequenced milestone DAGs.
- Automatic milestone breakdown: Baseline Analytics Audit -> Competitor Benchmarking -> M6 Engineering Delegation -> Operational Review.
- Tracks status transitions: `ON_TRACK`, `AT_RISK`, `BEHIND`, `COMPLETED`.

### C. Source-Backed Research Analyst
- Requires authentic source URLs, retrieval timestamps, and confidence scores.
- Strips and quashes adversarial prompt injections in external web content.
- **Fail-Closed Gate**: When external networks are unreachable and no local source document is provided, returns `BLOCKED_PROVIDER_UNAVAILABLE` and refuses to hallucinate evidence.

### D. Product Analytics Engine
- Ingests CSV user sessions (`sessions.csv`) with schema validation.
- Computes exact mathematical formulas:
  $$\text{Activation Rate} = \frac{\text{activated\_users}}{\text{total\_signups}} \times 100$$
  $$\text{Day-7 Retention Rate} = \frac{\text{retained\_users\_d7}}{\text{total\_signups}} \times 100$$
- Strict dataset classification: Synthetic test data is labeled `DATASET_TYPE: SYNTHETIC_TEST_FIXTURE` with `is_synthetic_fixture: True`.

### E. Customer Operations & Support Triage
- Automated classification: `BUG`, `BILLING`, `FEATURE_REQUEST`, `ACCOUNT`, `FEEDBACK`.
- Automatic escalation for billing chargebacks, security leaks, or high customer churn frustration.
- Grounded draft responses staged for operator review (zero automated unsolicited sending).

### F. Business Writing & Decision Memos
- **Weekly Business Review (WBR)**: Synthesizes executive summary, KPI movements, milestone progress, competitor intelligence, and operational risks.
- **Strategic Decision Memo (1-Pager)**: Evaluates strategic options with pros/cons, risks, assumptions, and explicit recommendations.
- **Advisory Disclaimers**: Explicitly states that Orion recommendations are strategic advisory proposals and Orion does not enter into binding commercial or legal commitments.

### G. Chief-of-Staff Scoped Approval Gate
- Staged outbound actions in `pending_approvals`.
- Dispatches require authentic `AuthorityToken` verification with matching `action` and `target`.
- Enforces double-send prevention (`DUPLICATE_SUBMISSION_PREVENTED`) and single-use replay protection via consumed nonces.
- Reports `BLOCKED_PROVIDER_UNCONFIGURED` when credentials (SMTP/Telegram) are absent.

### H. Cross-Functional Delegation to M6 Engineering
- Bridges Chief-of-Staff issues into M6 specialist workflows in isolated worktrees.
- Requires independent QA test verification and captures signed QA certificates (`rcpt_qa_cert_...`).

### I. Persistent Autonomous Cadence & Wake Recovery
- Durable SQLite cadence records (`operating_cadences`) for Daily Standups, Weekly WBRs, and Monthly KPI roll-ups.
- Idempotent recovery reconciles missed schedules on daemon restart.
- Documents macOS clamshell sleep limitations.

### J. Observability & Emergency Stop Interlock
- Real-time telemetry exposed via `/api/m7/business/status`.
- Central immutable audit log in `business_audit.jsonl`.
- Emergency Stop interlock halts all active business workflows and blocks outbound dispatches with `EMERGENCY_STOP_ACTIVE`.

---

## 4. Acceptance Criteria & Test Evidence

All 4 acceptance criteria demos from Issue #22 are fully implemented and verified in `tests/test_m7_business_operations.py`:

| Test ID | Test Name | Criteria & Verification | Status |
| :---: | :--- | :--- | :---: |
| 01 | `test_01_business_registry_persistence_and_tenant_isolation` | Verifies company/project registration and strict P0 tenant isolation (`TENANT_ACCESS_DENIED`) | **PASS** |
| 02 | `test_02_business_planning_objective_to_milestones_dag` | Verifies natural language objective converted to goal and milestone DAG chaining | **PASS** |
| 03 | `test_03_research_analyst_source_citations_and_fail_closed` | **Acceptance Demo B**: Verifiable URLs, timestamps, confidence, fail-closed offline blocking, injection defense | **PASS** |
| 04 | `test_04_product_analytics_csv_ingestion_and_exact_kpis` | **Acceptance Demo A**: Exact activation & D7 retention from CSV rows, synthetic fixture labeling, error detection | **PASS** |
| 05 | `test_05_customer_support_triage_classification_and_escalation` | Verifies ticket classification, grounded draft synthesis, and automatic escalation for billing/security | **PASS** |
| 06 | `test_06_business_writing_wbr_and_decision_memos` | Verifies Weekly Business Review and 1-Page decision memo generation with mandatory advisory disclaimers | **PASS** |
| 07 | `test_07_scoped_communications_approval_gate_and_adversarial_defenses` | **Acceptance Demo C**: Authority token gate, token denial, double-send prevention, and single-use replay defense | **PASS** |
| 08 | `test_08_cross_functional_delegation_to_m6_worktrees` | Verifies cross-functional delegation to M6 isolated worktrees and QA certificate verification | **PASS** |
| 09 | `test_09_autonomous_cadence_scheduling_and_restart_recovery` | Verifies recurring cadence scheduling, SQLite recovery on restart, and macOS sleep caveat documentation | **PASS** |
| 10 | `test_10_observability_costs_and_emergency_stop_circuit_breaker` | Verifies status metrics, audit logging, emergency stop circuit breaker tripping, and clean reset | **PASS** |
| 11 | `test_11_m7_rest_api_endpoints_authentication_and_contracts` | **Acceptance Demo D**: Starlette TestClient REST API contracts (401 gating, status, ingest, tickets, stop) | **PASS** |

### Test Suite Execution
```
ORION_TEST_MODE=1 python3 -m unittest tests.test_m7_business_operations
----------------------------------------------------------------------
Ran 11 tests in 1.467s

OK
```

### Full Milestone Regression Suite (M0–M7)
```
ORION_TEST_MODE=1 python3 -m unittest discover -s tests -p 'test_*.py'
----------------------------------------------------------------------
Ran 180 tests in 18.274s

OK (skipped=1)
```
- **Total Tests Run**: 180
- **Passed**: 179
- **Skipped**: 1 (Ollama socket in container)
- **Failed**: 0
- **Regression Rate**: 0.0%

---

## 5. Live Desktop Application Verification

Verified via `scripts/smoke_m7_business_operations.py`:
- Built native desktop application package: `dist/Orion.app`
- Seeded verified business operations entities: Zenith company, Zenith Focus Platform project, Goals, Milestones, Ingested CSV telemetry, Support Ticket, Competitor Insight, Staged Approval, and WBR Document.
- Launched Orion backend on port `8427`.
- Executed native AppKit/WebKit desktop shell (`bin/orion-desktop --snapshot-only`) connected to live backend.
- Captured authentic window screenshots:
  - `docs/screenshots/orion_m7_console.png` (258,200 bytes)
  - `docs/screenshots/orion_m7_workbench.png` (497,562 bytes)

---

## 6. Multilingual Intelligence Integration Plan (PR #18)

In strict accordance with the Issue #22 handoff:
1. `feat/orion-multilingual-intelligence` ([Draft PR #18](https://github.com/MIKEY-CODE-HUB/orion/pull/18)) remains **unmerged and completely untouched**.
2. **Subsequent Integration Step**:
   - `src/business_operations.py` is architected with modular text formatting and localization hooks.
   - When PR #18 is integrated in a future milestone, `src/language_intelligence.py` can be seamlessly consumed by `BusinessWriter` to generate multilingual Weekly Business Reviews (e.g., in Hindi, Hinglish, or English) without altering core analytics, telemetry, or security policies.
   - No files from PR #18 were overwritten.

---

## 7. Governance & Architectural Hold Notice

> [!IMPORTANT]
> **GOVERNANCE NOTICE (MILESTONE M7 HOLD)**  
> 1. Pull Request for Milestone M7 is submitted as a **Draft Pull Request**.  
> 2. Branch `feat/orion-m7-business-operations` **MUST NOT be merged** into `main`, `feat/orion-m5-personal-assistant`, or `feat/orion-m6-engineering-organization` until human and GPT-6 architectural review sign-off.  
> 3. Production services will **NOT** be deployed.  
> 4. Milestone M8 work **MUST NOT begin** until formal authorization is granted.  
> 5. Branch `feat/orion-multilingual-intelligence` (PR #18) remains completely untouched and isolated.
