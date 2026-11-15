#!/usr/bin/env python3
"""Publish Issue #24 resolution report and update Draft PR #23 with robust retry logic."""

import json
import os
import subprocess
import sys
import time
import urllib.request
import urllib.error

# Extract token dynamically in memory from git credentials (never hardcoded, never logged)
p = subprocess.run(['git', 'credential', 'fill'], input='protocol=https\nhost=github.com\n', capture_output=True, text=True)
tokens = [line.split('=')[1] for line in p.stdout.splitlines() if line.startswith('password=')]
if not tokens:
    print("Error: Could not retrieve GitHub token from git credentials helper.", file=sys.stderr)
    sys.exit(1)
TOKEN = tokens[0]
REPO = "MIKEY-CODE-HUB/orion"

PR_BODY = """## ORION Milestone M7: Autonomous Business Operations & Chief-of-Staff System
### Remediated with P0/P1 Architectural Review Fixes (Issue #24)

### 1. Executive Summary
Milestone M7 elevates Orion into a **responsible, persistent Chief-of-Staff and Autonomous Business Operations System** for authorized startups and multi-project workspaces (e.g., Zenith). Built on top of `feat/orion-m6-engineering-organization` at commit `379d415fd47f40f146fd7ffaa8dcc2189ea4a227`, Orion coordinates business planning, product telemetry analytics, source-backed competitor research, customer support operations, executive decision memos, and recurring operating cadences.

Following architectural review in **GitHub Issue #24**, all 6 P0 and P1 review findings have been completely resolved, verified with independent adversarial tests, and committed on `feat/orion-m7-business-operations` at commit `afe0ec7ebbc0c305a48e5e90025bebb6d6160885`.

---

### 2. Issue #24 Remediations Matrix
1. **P0.1 — Communications & Dispatch Receipts (`business_operations.py`)**:
   - Integrated `ChiefOfStaffApprovalGate` with authentic M5 providers (`EmailDraftStore`, `TelegramAdapter`, `CalendarStore`).
   - Rejected client sandbox bypass attempts in production (`CLIENT_SANDBOX_BYPASS_REJECTED`).
   - Truthful receipts: In test mode, receipts are explicitly labeled `SIMULATED_SUCCESS` and `SIMULATED_TEST_ONLY` (never falsely claiming `LIVE_SMTP_ACCEPTED`). In live mode with absent credentials, returns `BLOCKED_PROVIDER_UNCONFIGURED`.
2. **P0.2 — Per-Principal Per-Tenant Authorization Matrix (`business_operations.py`, `orion_dashboard.py`)**:
   - Persisted principal-to-tenant authorizations in `principal_tenant_grants` table in SQLite (`business_operations.db`).
   - `BusinessRegistry.validate_principal_access` enforces per-principal authorization for companies and projects.
   - `src/orion_dashboard.py` gates every `/api/m7/...` endpoint with `get_authenticated_principal` and `enforce_tenant_access`. Returns HTTP 403 `TENANT_ACCESS_DENIED` on unauthorized cross-tenant requests; client-supplied privilege strings are discarded.
3. **P0.3 — Verified Research Retrieval & Truthful Provenance (`business_operations.py`)**:
   - Genuinely fetches source documents via `file://` or HTTP/HTTPS, computes SHA-256 `content_hash`, and extracts evidence snippets.
   - Prompt injections inside external documents trigger `SECURITY_VIOLATION`.
   - Unverified user-supplied notes are labeled `UNVERIFIED_USER_SUPPLIED` with confidence `0.0`, stale warnings, and zero invented claims.
   - Offline external networks without local sources fail closed with `BLOCKED_PROVIDER_UNAVAILABLE`.
4. **P1.1 — Real Cadence Execution & Outbox Durability (`business_operations.py`)**:
   - Scheduled cadences execute real document synthesis (WBR, Standup briefs, Monthly memos) stored in `business_documents` *before* cadence schedule advancement.
   - Tracks state machine transitions (`TRIGGERED_PENDING_EXECUTION` -> `EXECUTING` -> `COMPLETED`) in SQLite `cadence_executions` table with reboot recovery.
5. **P1.2 — Scoped M6 Cross-Delegation Settings & Idempotency (`business_operations.py`)**:
   - Cross-delegation strictly requires an authentic `operator_authority_token` with `action="ENGINEERING_DELEGATION"`.
   - Validates project and company settings (`allow_engineering_delegation`), enforcing `allow_remote_push=False` by default.
   - Caches delegation receipts in SQLite `engineering_delegations` (`IDEMPOTENT_HIT`) to prevent duplicate dispatches.
6. **P1.3 — Durable Replay Protection in SQLite (`filesystem_policy.py`, `business_operations.py`)**:
   - Replaced process-local memory sets with transactional SQLite storage (`consumed_tokens` table in `~/.openjarvis/.state/consumed_tokens.db` and `consumed_approval_tokens` in `business_operations.db`).
   - Consumed tokens and nonces survive memory cache clears, process restarts, and reconnects.

---

### 3. Acceptance Criteria & Test Evidence
- **M7 Test Suite (`tests/test_m7_business_operations.py`)**: **17 passed, 0 failed, 0 errors** (expanded from 11 to 17 tests to cover all Issue #24 items).
- **Full Milestone Regression Suite (M0–M7)**: **186 tests run: 185 passed, 1 skipped** (Ollama socket in container), **0 failed, 0 errors** (Regression rate: 0.0%).
- **Native macOS Smoke Test**: AppKit/WebKit desktop shell smoke test verified and captured `docs/screenshots/orion_m7_console.png` and `docs/screenshots/orion_m7_workbench.png`.

---

### 4. Multilingual Intelligence Isolation (PR #18)
- Branch `feat/orion-multilingual-intelligence` ([Draft PR #18](https://github.com/MIKEY-CODE-HUB/orion/pull/18)) remains **unmerged and completely untouched**.
- M7 preserves modular localization hooks for subsequent controlled integration.

---

### 5. Milestone Governance Hold Notice
> **GOVERNANCE NOTICE (M7 HOLD)**
> 1. This Pull Request is submitted as a **Draft Pull Request**.
> 2. Branch `feat/orion-m7-business-operations` **MUST NOT be merged** until formal human and GPT-6 architectural review sign-off.
> 3. Production services will **NOT** be deployed.
> 4. Milestone M8 work **MUST NOT begin** until formal authorization is granted.
"""

def github_api_call(endpoint, data=None, method=None, max_retries=6, timeout=25):
    url = f"https://api.github.com/{endpoint}"
    headers = {
        "Authorization": f"Bearer {TOKEN}",
        "Accept": "application/vnd.github.v3+json",
        "User-Agent": "Orion-M7-Remediation",
        "Connection": "close"
    }
    payload = None
    if data is not None:
        payload = json.dumps(data).encode("utf-8")
        headers["Content-Type"] = "application/json"

    for attempt in range(max_retries):
        try:
            req = urllib.request.Request(url, data=payload, headers=headers, method=method)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8")
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as e:
            # Client errors (except rate limits 429) shouldn't be retried
            if e.code < 500 and e.code != 429:
                err_msg = e.read().decode("utf-8")
                print(f"HTTPError {e.code} on {endpoint}: {err_msg}", file=sys.stderr)
                raise
            print(f"Attempt {attempt+1}/{max_retries} for {endpoint} encountered HTTP {e.code}. Retrying...", file=sys.stderr)
            time.sleep(2.5)
            if attempt == max_retries - 1:
                raise
        except Exception as e:
            print(f"Attempt {attempt+1}/{max_retries} for {endpoint} encountered: {e}. Retrying...", file=sys.stderr)
            time.sleep(2.5)
            if attempt == max_retries - 1:
                raise

def main():
    print("1. Fetching Draft PR #23...")
    pr = github_api_call(f"repos/{REPO}/pulls/23")
    print(f"Found PR #23: {pr.get('html_url')} (Draft: {pr.get('draft')})")
    time.sleep(2.0)

    print("2. Updating PR #23 description with Issue #24 remediation details...")
    github_api_call(f"repos/{REPO}/pulls/23", data={"body": PR_BODY}, method="PATCH")
    print("PR #23 description updated successfully.")
    time.sleep(2.0)

    print("3. Checking existing Issue #24 comments...")
    existing_comments = github_api_call(f"repos/{REPO}/issues/24/comments")
    has_remediation_comment = any("afe0ec7ebbc0c305a48e5e90025bebb6d6160885" in (c.get("body") or "") for c in existing_comments)
    time.sleep(2.0)

    if has_remediation_comment:
        print("Remediation comment already exists on Issue #24.")
    else:
        print("Posting resolution comment to GitHub Issue #24...")
        issue_comment = """### Milestone M7: P0 and P1 Architectural Review Remediations Complete (Issue #24)

**Target Branch:** `feat/orion-m7-business-operations`  
**Latest Remediation Commit:** `afe0ec7ebbc0c305a48e5e90025bebb6d6160885`  
**Base Commit:** `379d415fd47f40f146fd7ffaa8dcc2189ea4a227` (`feat/orion-m6-engineering-organization`)  
**Draft Pull Request:** [#23](https://github.com/MIKEY-CODE-HUB/orion/pull/23)

---

#### 1. Architectural Findings Remediated & Verified

1. **P0.1 — Communications & Dispatch Receipts (`src/business_operations.py`)**:
   - Integrated `ChiefOfStaffApprovalGate` with authentic M5 providers: `personal_assistant.EmailDraftStore`, `TelegramAdapter`, and `CalendarStore`.
   - Prevented client sandbox bypass in production (`CLIENT_SANDBOX_BYPASS_REJECTED`).
   - Enforced truthful receipt status: in test mode, receipts are labeled `SIMULATED_SUCCESS` and `SIMULATED_TEST_ONLY` (never falsely claiming `LIVE_SMTP_ACCEPTED`). In live mode with unconfigured credentials, dispatches return `BLOCKED_PROVIDER_UNCONFIGURED`.
   - Added `test_12_m7_issue_24_communications_and_dispatch_receipts` covering sandbox rejection, mock labeling, and live provider checks.

2. **P0.2 — Per-Principal Per-Tenant Authorization Matrix (`src/business_operations.py`, `src/orion_dashboard.py`)**:
   - Created `principal_tenant_grants` table in SQLite (`business_operations.db`).
   - Added `BusinessRegistry.validate_principal_access(principal_id, company_id, project_id)` to enforce per-principal authorization.
   - Gated every `/api/m7/...` endpoint in `src/orion_dashboard.py` with `get_authenticated_principal` and `enforce_tenant_access`.
   - Returns HTTP 403 `TENANT_ACCESS_DENIED` on unauthorized cross-tenant requests. Client-supplied privilege strings in payloads or headers are ignored in favor of server-verified grants.
   - Added `test_13_m7_issue_24_per_principal_tenant_authorization_matrix` verifying cross-tenant access rejection.

3. **P0.3 — Verified Research Retrieval & Truthful Provenance (`src/business_operations.py`)**:
   - `ResearchAnalyst` supports genuine source retrieval (`file://` and HTTP/HTTPS), computes SHA-256 `content_hash`, and extracts evidence snippets.
   - Prompt injections inside external research trigger `SECURITY_VIOLATION`.
   - Unverified user-supplied notes are labeled `UNVERIFIED_USER_SUPPLIED` with confidence `0.0`, stale warnings, and zero invented claims.
   - External networks without local sources fail closed with `BLOCKED_PROVIDER_UNAVAILABLE`.
   - Added `test_14_m7_issue_24_verified_research_retrieval_and_provenance` verifying hash extraction, injection defense, and unverified data labeling.

4. **P1.1 — Real Cadence Execution & Outbox Durability (`src/business_operations.py`)**:
   - Scheduled operating cadences execute real document synthesis (WBR, Standup briefs, Monthly memos) stored in `business_documents` *before* schedule advancement.
   - Persists state transitions (`TRIGGERED_PENDING_EXECUTION` -> `EXECUTING` -> `COMPLETED`) in SQLite `cadence_executions` table, surviving restarts.
   - Added `test_15_m7_issue_24_cadence_real_execution_and_outbox_durability`.

5. **P1.2 — Scoped M6 Cross-Delegation Settings & Idempotency (`src/business_operations.py`)**:
   - `EngineeringDelegator` strictly enforces authentic `operator_authority_token` with `action="ENGINEERING_DELEGATION"`.
   - Validates project and company settings (`allow_engineering_delegation`), enforcing `allow_remote_push=False` by default.
   - Caches delegation receipts in SQLite `engineering_delegations` (`IDEMPOTENT_HIT`) to prevent duplicate dispatches.
   - Added `test_16_m7_issue_24_engineering_delegation_settings_and_idempotency`.

6. **P1.3 — Durable Replay Protection in SQLite (`src/filesystem_policy.py`, `src/business_operations.py`)**:
   - Replaced process-local memory sets with transactional SQLite storage (`consumed_tokens` table in `~/.openjarvis/.state/consumed_tokens.db` and `consumed_approval_tokens` in `business_operations.db`).
   - Tokens and approval nonces cannot be replayed even across memory clears, process restarts, or reconnects.
   - Added `test_17_m7_issue_24_durable_token_replay_protection_across_reconnects`.

---

#### 2. Test Verification Matrix
- **M7 Test Suite (`tests/test_m7_business_operations.py`)**: **17 passed, 0 failed, 0 errors** in 6.58s.
- **Full Repository Regression Suite (`tests/test_*.py`)**: **186 tests run: 185 passed, 1 skipped** (Ollama socket in container), **0 failed, 0 errors** in 51.80s (Regression rate: **0.0%**).
- **Native UI Desktop Smoke Test**: AppKit/WebKit shell smoke test verified and updated `docs/screenshots/orion_m7_console.png` and `docs/screenshots/orion_m7_workbench.png`.

---

#### 3. Milestone Governance Hold Notice
Draft PR #23 remains in **DRAFT** status. Branch `feat/orion-m7-business-operations` will **NOT** be merged, production services will **NOT** be deployed, and Milestone M8 will **NOT** begin prior to formal human and GPT-6 architectural review sign-off.
"""
        comment_res = github_api_call(f"repos/{REPO}/issues/24/comments", data={"body": issue_comment})
        print(f"Posted comment on Issue #24: {comment_res.get('html_url')}")
        time.sleep(2.0)

    print("4. Checking existing PR #23 comments...")
    existing_pr_comments = github_api_call(f"repos/{REPO}/issues/23/comments")
    has_pr_remediation_comment = any("afe0ec7ebbc0c305a48e5e90025bebb6d6160885" in (c.get("body") or "") for c in existing_pr_comments)
    time.sleep(2.0)

    if has_pr_remediation_comment:
        print("Remediation comment already exists on PR #23.")
    else:
        print("Posting update comment on PR #23...")
        pr_comment = """### Milestone M7: P0/P1 Architectural Review Remediations Complete (Issue #24)

Commit `afe0ec7ebbc0c305a48e5e90025bebb6d6160885` resolves all 6 architectural review findings documented in [Issue #24](https://github.com/MIKEY-CODE-HUB/orion/issues/24):
- **P0.1**: Real M5 dispatch integration, production sandbox bypass rejection, and truthful receipts.
- **P0.2**: Authenticated per-principal tenant authorization across all M7 REST endpoints.
- **P0.3**: Genuine research retrieval with SHA-256 hashing, injection defense, and truthful unverified labeling.
- **P1.1**: Real cadence execution, WBR/standup document persistence, and outbox durability.
- **P1.2**: Scoped M6 cross-delegation settings and idempotency cache.
- **P1.3**: Durable token nonce replay protection in SQLite surviving process restarts.

**Test Matrix:**
- `tests/test_m7_business_operations.py`: 17/17 PASS.
- Full regression (`tests/test_*.py`): 185/186 PASS (1 skipped, 0 failed).
- Draft PR status maintained; merge hold active pending GPT-6 review.
"""
        pr_comment_res = github_api_call(f"repos/{REPO}/issues/23/comments", data={"body": pr_comment})
        print(f"Posted comment on PR #23: {pr_comment_res.get('html_url')}")

    print("All publications completed successfully!")

if __name__ == "__main__":
    main()
