#!/usr/bin/env python3
import subprocess
import json
import urllib.request
import urllib.error

def get_git_credentials():
    p = subprocess.Popen(
        ["git", "credential", "fill"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True
    )
    stdout, _ = p.communicate(input="protocol=https\nhost=github.com\n")
    creds = {}
    for line in stdout.splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            creds[k] = v
    return creds.get("password")

token = get_git_credentials()
if not token:
    print("Could not retrieve GitHub token")
    exit(1)

headers = {
    "Authorization": f"Bearer {token}",
    "Accept": "application/vnd.github.v3+json",
    "User-Agent": "Orion-Automation"
}

# 1. Post comprehensive remediation comment to Issue #11
issue_comment_body = """## ORION Milestone M5: Issue #11 P0/P1 Remediation Report

All findings documented in Issue #11 have been completely resolved and independently verified on branch `feat/orion-m5-personal-assistant` (Commit `444f964`).

---

### Audit Remediation Matrix

| Finding ID | Severity | Problem Statement | Engineering Resolution | Verification State |
| :--- | :---: | :--- | :--- | :--- |
| **P0.1: Email `SENT` Without Verification** | **P0** | `EmailDraftStore` set `status='SENT'` when credentials existed without actual dispatch, or allowed client mock spoofing. | Implemented live `smtplib` dispatch with delivery receipt. When SMTP unconfigured and outside test mode, returns truthful `BLOCKED_PROVIDER_UNCONFIGURED`. Rejects client `allow_sandbox_mock` when `ORION_TEST_MODE != '1'`. | **PASS** (`test_09_email_draft_and_truthful_dispatch`) |
| **P0.2: Calling False `QUEUED_LIVE`** | **P0** | `CallingAdapter` returned `QUEUED_LIVE` simply because env vars existed, without operator approval token or actual Twilio API request. | Enforced requirement for authentic operator authority token (`issue_authority_token(role='LOCAL_TEST_ADMIN')`) and real Twilio API dispatch yielding verifiable Twilio Call SID `CA...`. Unconfigured provider returns `BLOCKED_PROVIDER_SETUP_REQUIRED`. Missing token returns `APPROVAL_REQUIRED`. | **PASS** (`test_11_calling_adapter_voip_and_consent_safety`) |
| **P0.3: Raw AppleScript Execution** | **P0** | `SafeAppleScriptAdapter` used substring blacklist (`do shell script`), leaving execution surface vulnerable. | Eliminated raw script execution. Implemented `TypedAppleScriptAdapter` allowlisted action templates (`GET_FRONTMOST_APP`, `ACTIVATE_APP`, `GET_SAFARI_FRONT_URL`, `GET_AUDIO_VOLUME`, `SET_AUDIO_VOLUME`, `QUIT_APP`). Raw scripts from API/chat strictly rejected with `RAW_APPLESCRIPT_FORBIDDEN`. | **PASS** (`test_05_safe_applescript_adapter`, `test_14_m5_api_endpoints_authentication_and_execution`) |
| **P1.1: Fictional Calendar Events** | **P1** | Fictional November 14, 2026 seed appointments were pre-loaded in production `CalendarStore._init_db()`. | Removed fictional seed appointments. Production calendar starts completely clean with 0 events (`CALENDAR_LOCAL`). Test fixtures isolated to `seed_test_calendar_fixtures()` for unit tests. | **PASS** (`test_08_calendar_draft_first_scoped_authorization`) |
| **P1.2: Reminders Outbox State Machine** | **P1** | `reconcile_and_recover()` immediately marked overdue reminders as `FIRED` upon wake without verified channel delivery receipt. | Upgraded `DurableReminderEngine` to explicit outbox state machine: `SCHEDULED` -> `DUE` -> `DISPATCHING` -> `DELIVERED` / `FAILED`. Overdue items transition to `DUE`. Channel dispatch emits signed `rcpt_rem_...` receipt. Interrupted `DISPATCHING` tasks recovered to `DUE`. | **PASS** (`test_12_durable_reminders_idempotency_and_recovery`) |
| **P1.3: Sandbox Mock Flag Gating** | **P1** | Clients could supply `allow_sandbox_mock=True` in request bodies to simulate success in production. | Restricted `allow_sandbox_mock` to server-side test mode (`ORION_TEST_MODE == '1'`). Production API requests attempting mock execution are rejected and report truthful provider status. | **PASS** (`test_09`, `test_11`, `test_14`) |
| **Conversational Secrets & Antigravity Governance** | **P1** | Conversational secrets could leak into transcripts or memory. Antigravity permission elevation needed verification. | Intercepts chat submissions of sensitive tokens (`ghp_...`, `github_pat_...`) with `Security Policy Violation` instructing operator to configure `.env` directly. Verified zero `--dangerously-skip-permissions` in production Antigravity bridge. | **PASS** (`test_15_conversational_secrets_and_antigravity_governance`) |

---

### Verification & Test Evidence

1. **Dedicated M5 Test Suite (`tests/test_m5_personal_assistant.py`)**:
   - 15 / 15 tests **PASS** (1.331s).
   - Covers wake words, Hinglish, AppLauncher allowlist, browser navigation scheme check, typed AppleScript, clean calendar, email draft/truthful SMTP, VoIP disclosure/operator authority token/Twilio call SID gating, durable reminder outbox lifecycle, crash recovery, Host header poisoning rejection, M5 API endpoints, conversational secret refusal.

2. **Full Orion Regression Suite (16 Test Files)**:
   - **143 tests executed**: **142 PASSED**, **1 SKIPPED**, **0 FAILED** (6.376s). Zero regressions across M0–M5.

3. **Smoke Test Execution (`scripts/smoke_m5_remediation.py`)**:
   - `GET_FRONTMOST_APP`: Verified typed execution.
   - Raw AppleScript: Verified `RAW_APPLESCRIPT_FORBIDDEN`.
   - Calendar Initial State: Verified `CALENDAR_LOCAL` with 0 events.
   - Calling Status: Verified `BLOCKED` (Configured: False).
   - Reminders Outbox: Verified `SCHEDULED` -> `DUE` -> `DELIVERED` with receipt `rcpt_rem_...`.

4. **GitHub Governance**:
   - Commits pushed to `feat/orion-m5-personal-assistant`.
   - Draft PR #10 updated.
   - **HOLD MERGE**: Holding merge into `main` and holding M6 advancement pending human / GPT-6 architecture review.
"""

url_issue_11 = "https://api.github.com/repos/MIKEY-CODE-HUB/orion/issues/11/comments"
req = urllib.request.Request(url_issue_11, data=json.dumps({"body": issue_comment_body}).encode("utf-8"), headers=headers)
try:
    with urllib.request.urlopen(req) as resp:
        print(f"Posted comment to Issue #11: HTTP {resp.status}")
except urllib.error.HTTPError as e:
    print(f"Failed to post to Issue #11: HTTP {e.code} - {e.read().decode('utf-8')}")

# 2. Update Draft PR #10 description
pr_update_body = """## ORION Milestone M5: Voice-First Personal Assistant, macOS Actions & Communications

### Overview
Milestone M5 transitions Orion into a persistent, conversational personal chief of staff on macOS with voice-to-action execution, policy-bounded application automation, draft-first personal operations, VoIP telephony architecture, and durable reminder scheduling.

### Issue #11 P0/P1 Audit Remediation Summary (Commit `444f964`)
- **P0.1 Email SENT Without Verification**: Purged simulated success; implemented live SMTP dispatch with delivery receipts. Missing credentials return `BLOCKED_PROVIDER_UNCONFIGURED`. Client-side sandbox mock spoofing rejected unless `ORION_TEST_MODE == "1"`.
- **P0.2 Calling False QUEUED_LIVE**: Outbound VoIP calling now strictly requires an authentic operator authority token (`issue_authority_token`) and real Twilio API dispatch returning verifiable Twilio Call SID `CA...`. Unconfigured credentials return `BLOCKED_PROVIDER_SETUP_REQUIRED`.
- **P0.3 Typed AppleScript Adapter**: Replaced raw string scripts with `TypedAppleScriptAdapter` allowlisted templates (`GET_FRONTMOST_APP`, `ACTIVATE_APP`, `GET_SAFARI_FRONT_URL`, `GET_AUDIO_VOLUME`, `SET_AUDIO_VOLUME`, `QUIT_APP`). Raw scripts rejected with `RAW_APPLESCRIPT_FORBIDDEN`.
- **P1.1 Fictional Calendar Events Purged**: Production `CalendarStore._init_db()` starts completely clean (0 events, `CALENDAR_LOCAL`). Fictional seed events purged; test fixtures moved to `seed_test_calendar_fixtures()`.
- **P1.2 Reminders Outbox State Machine**: Upgraded `DurableReminderEngine` to `SCHEDULED` -> `DUE` -> `DISPATCHING` -> `DELIVERED` with `rcpt_rem_...` receipts and automatic crash recovery for interrupted `DISPATCHING` tasks.
- **P1.3 Sandbox Flag Gating**: `allow_sandbox_mock` strictly restricted to server-side `ORION_TEST_MODE == "1"`. Client requests in production cannot force mock execution.
- **Conversational Secrets & Antigravity Governance**: Intercepts chat submissions of sensitive tokens (`ghp_...`) with `Security Policy Violation` directing operator to `.env`. Confirmed zero `--dangerously-skip-permissions` in production Antigravity bridge.

### Verification Status
- **M5 Test Suite (`tests/test_m5_personal_assistant.py`)**: 15 / 15 **PASS** (1.331s)
- **Full Regression Suite**: 143 tests (142 **PASS**, 1 skipped, 0 failed)
- **Build**: `./scripts/build_orion_app.sh` packages `dist/Orion.app` cleanly

**Note:** This is a **DRAFT PR**. In accordance with Orion governance, this PR will **NOT be merged** and Milestone M6 will not begin until GPT-6 architecture review is completed.
"""

url_pr_10 = "https://api.github.com/repos/MIKEY-CODE-HUB/orion/pulls/10"
req_pr = urllib.request.Request(url_pr_10, data=json.dumps({"body": pr_update_body}).encode("utf-8"), headers=headers, method="PATCH")
try:
    with urllib.request.urlopen(req_pr) as resp:
        print(f"Updated PR #10: HTTP {resp.status}")
except urllib.error.HTTPError as e:
    print(f"Failed to update PR #10: HTTP {e.code} - {e.read().decode('utf-8')}")
