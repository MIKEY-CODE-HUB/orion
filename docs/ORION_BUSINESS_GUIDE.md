# ORION Chief-of-Staff & Business Operations Guide

**System:** ORION 2.0 (Milestone M7)  
**Target Environment:** macOS 15+ (Apple Silicon)  
**Default Workspace:** Project Zenith (`~/Desktop/ZENITH`)  
**Operating Dashboard:** `http://localhost:8420/workbench` & `http://localhost:8420/console`

---

## 1. Quick Start: Operating Orion as Chief of Staff

Orion acts as an autonomous Chief-of-Staff and business operations coordinator for authorized startup ventures. It organizes goals, computes cohort metrics, monitors competitor benchmarks, triages customer requests, stages communications, and delegates software engineering tasks.

### Core Commands

| Action | API Route / Method | Example Directive |
| :--- | :--- | :--- |
| **Check Operations Status** | `GET /api/m7/business/status` | "Orion, show business operations health" |
| **Formulate Business Plan** | `POST /api/m7/planning/goals` | "Plan onboarding redesign to reach 30% D7 retention" |
| **Ingest Cohort Telemetry** | `POST /api/m7/analytics/ingest` | "Ingest sessions.csv and compute activation KPIs" |
| **Triage Support Ticket** | `POST /api/m7/support/tickets` | "Triage incoming customer inquiry regarding billing" |
| **Generate WBR Memo** | `POST /api/m7/documents/wbr` | "Generate this week's Weekly Business Review" |
| **Stage Outbound Action** | `POST /api/m7/approvals/stage` | "Draft investor metrics email for review" |
| **Authorize Dispatch** | `POST /api/m7/approvals/{id}/dispatch`| "Authorize staged email dispatch with token" |
| **Delegate to M6 Engineering** | `POST /api/m7/delegation/engineering` | "Scaffold cohort analytics module in isolated worktree" |
| **Trip Emergency Stop** | `POST /api/m7/emergency_stop` | "Emergency stop all business workflows" |

---

## 2. Operating Principles & Safety Guardrails

### A. Draft-First Outbound Actions (Zero Silent Sends)
All external communications (emails, telegram messages, calendar invitations, or payments) are **strictly staged as drafts**. 
- No message is sent automatically without explicit operator review.
- Dispatch requires an authentic single-use `AuthorityToken` with matching `action="BUSINESS_COMMUNICATION"` and target recipient.
- Replayed tokens and duplicate submissions are rejected immediately.

### B. Truthful Analytics & Synthetic Labeling
- Never mix synthetic demo numbers with production telemetry.
- Uploaded CSVs are computed row-by-row with verifiable mathematical formulas.
- Test datasets are explicitly tagged `DATASET_TYPE: SYNTHETIC_TEST_FIXTURE`.

### C. Source-Backed Research & Provenance
- Competitor analyses require verifiable source URLs or local file references with cryptographic SHA-256 content hashes and evidence snippets.
- External text is strictly passive and checked against prompt injections (`SECURITY_VIOLATION`).
- If external network is unreachable and no authorized local document is provided, Orion fails closed with `BLOCKED_PROVIDER_UNAVAILABLE` rather than inventing evidence.
- User-supplied unverified notes are explicitly tagged `UNVERIFIED_USER_SUPPLIED` with confidence `0.0`, stale warnings, and zero invented claims.

### D. Per-Principal Tenant Authorization
- Every company and project is bound to authorized principal IDs in SQLite (`principal_tenant_grants`).
- API requests enforce the caller's principal ID (`X-Orion-Principal-Id`). Cross-tenant access attempts return HTTP 403 `TENANT_ACCESS_DENIED`.
- Client-supplied roles in headers or bodies cannot elevate privileges across tenants.

### E. Real Cadence Execution & Outbox Durability
- Operating cadences (Daily Standups, Weekly WBRs, Monthly Reviews) track outbox states in SQLite (`cadence_executions`).
- Real documents are formulated, checked, and persisted to `business_documents` before schedules advance.
- Interrupted or missed executions recover durably on restart.

### F. Advisory Disclaimers
- Orion produces strategic recommendations, trade-off evaluations, and draft specs.
- Orion does not guarantee financial performance or execute legal/commercial agreements autonomously.

---

## 3. Persistent Cadences & macOS Sleep

Orion runs persistent operating cadences (Daily Standups, Weekly WBRs, Monthly Reviews) using a durable SQLite store. 
> [!NOTE]
> On macOS, system sleep suspends background timer execution. If you close your MacBook lid, scheduled cadences will pause and recover idempotently upon wake. For 24/7 uninterrupted autonomous operations, Orion must run on an always-on host or cloud daemon.

---

## 4. Emergency Stop Circuit Breaker

If unexpected behavior or an anomaly occurs:
1. Click **Emergency Stop** in the Operator Console or Strategic Workbench, or run:
   ```bash
   curl -X POST -H "X-Orion-Token: $(cat ~/.openjarvis/.state/dashboard_token)" \
     http://127.0.0.1:8420/api/m7/emergency_stop \
     -H "Content-Type: application/json" -d '{"reason": "Operator manual halt"}'
   ```
2. All active workflows immediately halt, pending approvals are paused, and all dispatches return `EMERGENCY_STOP_ACTIVE`.
3. Reset via `POST /api/m7/emergency_stop/reset` once resolved.
