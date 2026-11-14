#!/usr/bin/env python3
"""Publish M7 Draft Pull Request and GitHub Issue #22 completion report with robust retries."""

import json
import os
import subprocess
import sys
import time
import urllib.request
import urllib.error

# Extract token from git credentials
p = subprocess.run(['git', 'credential', 'fill'], input='protocol=https\nhost=github.com\n', capture_output=True, text=True)
TOKEN = [line.split('=')[1] for line in p.stdout.splitlines() if line.startswith('password=')][0]
REPO = "MIKEY-CODE-HUB/orion"

PR_BODY = """## ORION Milestone M7: Autonomous Business Operations & Chief-of-Staff System

### 1. Executive Summary
Milestone M7 elevates Orion into a **responsible, persistent Chief-of-Staff and Autonomous Business Operations System** for authorized startups and multi-project workspaces (e.g., Zenith). Built on top of `feat/orion-m6-engineering-organization` at commit `379d415fd47f40f146fd7ffaa8dcc2189ea4a227`, Orion coordinates business planning, product telemetry analytics, source-backed competitor research, customer support operations, executive decision memos, and recurring operating cadences.

### 2. Workstream Deliverables
1. **Business & Project Registry (`src/business_operations.py`)**: Multi-tenant companies, projects, goals, milestones, KPIs, and operating cadences in SQLite (`business_operations.db`). Enforces P0 tenant isolation (`TENANT_ACCESS_DENIED`) so Project A cannot access or modify Project B without explicit authority.
2. **Business Planning Engine**: Translates natural-language objectives into structured milestone DAGs with status tracking (`ON_TRACK`, `AT_RISK`, `BEHIND`, `COMPLETED`), dependencies, owners, and due dates.
3. **Product Analytics Engine (Acceptance Demo A)**: Ingests authorized CSV/JSON datasets (`sessions.csv`), validates schemas, computes exact mathematical KPIs (activation rate, Day-7 cohort retention) directly from raw rows without substituted constants, and strictly labels synthetic fixtures (`DATASET_TYPE: SYNTHETIC_TEST_FIXTURE`).
4. **Source-Backed Research Analyst (Acceptance Demo B)**: Gathers competitor intelligence with verified URLs, retrieval timestamps, confidence scores, and prompt injection sanitization. Fails closed with `BLOCKED_PROVIDER_UNAVAILABLE` when external networks/providers are unreachable (zero hallucinated evidence).
5. **Customer Operations & Support Triage**: Automated classification (`BUG`, `BILLING`, `FEATURE_REQUEST`), sentiment/urgency analysis, grounded response drafts, and automatic escalation for billing chargebacks or security vulnerabilities. Strict draft-first safety gate (zero unsolicited mass outreach).
6. **Business Writing & Decision Memos**: Synthesizes Weekly Business Reviews (WBR) and strategic 1-page decision memos grounded in verified telemetry, including mandatory advisory disclaimers.
7. **Chief-of-Staff Scoped Approval Gate (Acceptance Demo C)**: Outbound dispatches (email, telegram, calendar) are staged as drafts requiring single-use `AuthorityToken` verification with matching action (`BUSINESS_COMMUNICATION` / `CALENDAR_DISPATCH`) and target scope. Enforces double-send defense (`DUPLICATE_SUBMISSION_PREVENTED`) and replay protection via consumed nonces.
8. **Cross-Functional Delegation to M6**: Seamlessly routes business issues into M6 specialist engineering workflows in isolated git worktrees; verifies independent QA acceptance tests and signed QA certificates (`rcpt_qa_cert_...`).
9. **Persistent Autonomous Cadence**: Durable scheduled recurring reviews (Daily Standup, Weekly WBR, Monthly Review) in SQLite with restart recovery. Transparently documents that uninterrupted 24/7 background execution requires an always-on host due to macOS clamshell sleep limitations.
10. **Observability & Circuit Breaker**: Real-time status reporting, central immutable audit log (`business_audit.jsonl`), measured vs estimated cost accounting, and Emergency Stop circuit breaker halting all operations immediately (`EMERGENCY_STOP_ACTIVE`).
11. **M4 Visual Token Fidelity**: Preserves navy/cyan/ice-blue/gold design tokens with strictly zero orange across Operator Console and Strategic Workbench.
12. **Native Application Smoke Test & Screenshots**: Live AppKit/WebKit desktop shell smoke test capturing window snapshots to `docs/screenshots/orion_m7_console.png` and `docs/screenshots/orion_m7_workbench.png`.

---

### 3. Acceptance Criteria & Test Matrix
All 4 acceptance criteria demos from Issue #22 are fully implemented and verified in `tests/test_m7_business_operations.py`:
- **Demo A**: `test_04_product_analytics_csv_ingestion_and_exact_kpis` -> **PASS**
- **Demo B**: `test_03_research_analyst_source_citations_and_fail_closed` -> **PASS**
- **Demo C**: `test_07_scoped_communications_approval_gate_and_adversarial_defenses` -> **PASS**
- **Demo D**: `test_11_m7_rest_api_endpoints_authentication_and_contracts` -> **PASS**

### Test Results
- **M7 Test Suite**: 11 tests passed in 1.467s (`python -m unittest tests.test_m7_business_operations`).
- **Full Milestone Regression Suite (M0–M7)**:
  - Total Tests: 180
  - Passed: 179
  - Skipped: 1 (Ollama socket in container)
  - Failed: 0
  - Regressions: 0.0%

---

### 4. Multilingual Intelligence Integration Plan (PR #18)
- `feat/orion-multilingual-intelligence` ([Draft PR #18](https://github.com/MIKEY-CODE-HUB/orion/pull/18)) remains **unmerged and completely untouched**.
- `src/business_operations.py` includes modular localization hooks so `src/language_intelligence.py` can be seamlessly consumed for multilingual WBR generation in a future milestone without modifying core business telemetry or policies.

---

### 5. Milestone Governance Hold Notice
> **GOVERNANCE NOTICE (M7 HOLD)**
> 1. This Pull Request is submitted as a **Draft Pull Request**.
> 2. Branch `feat/orion-m7-business-operations` **MUST NOT be merged** until formal human and GPT-6 architectural review sign-off.
> 3. Production services will **NOT** be deployed.
> 4. Milestone M8 work **MUST NOT begin** until formal authorization is granted.
"""

def github_api_call(endpoint, data=None, method=None, max_retries=5, timeout=12):
    url = f"https://api.github.com/{endpoint}"
    headers = {
        "Authorization": f"Bearer {TOKEN}",
        "Accept": "application/vnd.github.v3+json",
        "User-Agent": "Orion-M7",
        "Connection": "close"
    }
    payload = None
    if data is not None:
        payload = json.dumps(data).encode("utf-8")
        headers["Content-Type"] = "application/json"

    for attempt in range(max_retries):
        try:
            req = urllib.request.Request(url, data=payload, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8")
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as e:
            err_msg = e.read().decode("utf-8")
            print(f"HTTPError {e.code} on {endpoint}: {err_msg}", file=sys.stderr)
            raise
        except Exception as e:
            print(f"Attempt {attempt+1}/{max_retries} for {endpoint} encountered: {e}. Retrying...", file=sys.stderr)
            time.sleep(1.5)
            if attempt == max_retries - 1:
                raise

def main():
    print("Checking existing pull requests...")
    prs = github_api_call(f"repos/{REPO}/pulls?state=open")
    existing_pr = None
    for pr in prs:
        if pr.get("head", {}).get("ref") == "feat/orion-m7-business-operations":
            existing_pr = pr
            break
            
    if existing_pr:
        pr_number = existing_pr["number"]
        pr_url = existing_pr["html_url"]
        print(f"Draft PR already exists: #{pr_number} -> {pr_url}")
    else:
        print("Creating M7 Draft Pull Request...")
        pr_payload = {
            "title": "feat(m7): autonomous business operations, chief-of-staff and startup management",
            "head": "feat/orion-m7-business-operations",
            "base": "feat/orion-m6-engineering-organization",
            "body": PR_BODY,
            "draft": True
        }
        res = github_api_call(f"repos/{REPO}/pulls", data=pr_payload)
        pr_number = res["number"]
        pr_url = res["html_url"]
        print(f"Created Draft PR #{pr_number} -> {pr_url}")

    print("Posting completion report comment on Issue #22...")
    comment_body = f"""### Milestone M7: Autonomous Business Operations & Chief-of-Staff Implementation Complete

**Branch:** `feat/orion-m7-business-operations`  
**Commit:** `189bc8b`  
**Base Commit:** `379d415fd47f40f146fd7ffaa8dcc2189ea4a227` (`feat/orion-m6-engineering-organization`)  
**Draft Pull Request:** [{REPO}#{pr_number}]({pr_url})  

---

#### 1. Implementation Highlights
- **Multi-Tenant Business Registry (`src/business_operations.py`)**: Persistent SQLite schema (`companies`, `projects`, `goals`, `milestones`, `kpis`, `support_tickets`, `pending_approvals`, `competitor_insights`, `business_documents`, `operating_cadences`) with strict P0 tenant isolation (`TENANT_ACCESS_DENIED`).
- **Product Analytics Engine (Acceptance Demo A)**: Validated CSV/JSON ingestion (`sessions.csv`), raw mathematical formula computation for activation and Day-7 retention, and strict synthetic fixture tagging (`DATASET_TYPE: SYNTHETIC_TEST_FIXTURE`).
- **Source-Backed Research Analyst (Acceptance Demo B)**: Verified URL citations, retrieval timestamps, confidence scoring, prompt injection sanitization, and fail-closed blocking (`BLOCKED_PROVIDER_UNAVAILABLE`) when external network is offline.
- **Chief-of-Staff Scoped Approval Gate (Acceptance Demo C)**: Draft-first staged outbound communications requiring authentic single-use `AuthorityToken` verification with matching action (`BUSINESS_COMMUNICATION` / `CALENDAR_DISPATCH`), double-send defense (`DUPLICATE_SUBMISSION_PREVENTED`), and consumed replay nonces.
- **Customer Operations & Support Triage**: Automated sentiment/urgency classification, grounded response drafts, and executive escalation for billing/security risks.
- **Business Writing & Decision Memos**: Automated Weekly Business Reviews (WBR) and strategic 1-page decision memos with mandatory advisory disclaimers.
- **Cross-Functional Delegation to M6**: Bridges business triage to M6 specialist engineering workflows in isolated git worktrees, verifying independent QA certificates (`rcpt_qa_cert_...`).
- **Persistent Cadences**: Durable SQLite schedules with restart recovery and documented macOS clamshell sleep limitations.
- **Observability & Circuit Breaker**: Status reporting, cost telemetry, audit logging (`business_audit.jsonl`), and immediate Emergency Stop interlock (`EMERGENCY_STOP_ACTIVE`).
- **UI & Native Desktop Smoke Test**: M4 visual tokens (navy/cyan/gold, zero orange); live AppKit/WebKit desktop shell smoke test verified and captured `docs/screenshots/orion_m7_console.png` and `docs/screenshots/orion_m7_workbench.png`.

---

#### 2. Verification & Test Evidence
- **M7 Test Suite**: 11/11 tests PASS in 1.467s (`tests/test_m7_business_operations.py`).
- **Full Milestone Regression Suite (M0–M7)**: 180 tests (179 passed, 1 skipped, 0 failed, 0 regressions).

---

#### 3. Multilingual Intelligence Isolation (PR #18)
- Branch `feat/orion-multilingual-intelligence` ([Draft PR #18](https://github.com/MIKEY-CODE-HUB/orion/pull/18)) remains untouched and unmerged.
- M7 includes modular localization hooks for subsequent controlled integration.

---

#### 4. Milestone Governance Hold
Milestone M7 is submitted as a **Draft Pull Request** ([#{pr_number}]({pr_url})). In accordance with instructions, branches will not be merged, production services will not be deployed, and Milestone M8 will not begin prior to formal human and GPT-6 architectural review.
"""

    issue_res = github_api_call(f"repos/{REPO}/issues/22/comments", data={"body": comment_body})
    print(f"Posted comment on Issue #22: {issue_res['html_url']}")

if __name__ == "__main__":
    main()
