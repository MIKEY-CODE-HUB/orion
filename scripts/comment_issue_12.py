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

# 1. Post comprehensive remediation comment to Issue #12
issue_comment_body = """## ORION Milestone M5: Issue #12 Receipt Correctness & Scoped Authorization Report

All findings documented in Issue #12 have been resolved, hardened, and verified on branch `feat/orion-m5-personal-assistant` (Commit `9faf2d6`).

---

### Audit Remediation Matrix

| Finding ID | Severity | Problem Statement | Engineering Resolution | Verification State |
| :--- | :---: | :--- | :--- | :--- |
| **P1.1: SMTP Receipt Semantics & Refused Recipients** | **P1** | SMTP server acceptance was labeled `VERIFIED_SMTP_DELIVERY` / `SENT` without inbox verification; refused recipients were unhandled; Message-ID was missing; duplicate sends were allowed. | Replaced false delivery labels with `PROVIDER_ACCEPTED` and `SUBMITTED_TO_SMTP` with explicit downstream routing note. Evaluated `server.send_message()` refused recipients dict, marking rejected recipients as `FAILED` with `SMTP_RECIPIENT_REFUSED`. Generated and preserved RFC 5322 `Message-ID` in receipts and SQLite. Enforced duplicate submission prevention (`DUPLICATE_SUBMISSION_PREVENTED`). | **VERIFIED PASS** (`test_16_smtp_provider_acceptance_receipt_and_refused_recipients`) |
| **P1.2: Reminders Durable Outbox & Acknowledgments** | **P1** | Reminders were prematurely marked `DELIVERED` without consumer acknowledgment or channel handoff; unknown channels were unhandled; crash recovery during queueing was missing. | Implemented durable `notification_outbox` table in SQLite. Non-direct channels (UI, console) stage into `QUEUED_FOR_UI` with a cryptographic `ack_token` and only transition to `DELIVERED` upon verified consumer acknowledgment (`acknowledge_reminder_delivery`). Direct channels (macOS notification, Telegram) verify OS/network dispatch before marking `DELIVERED`. Unknown channels rejected with `UNKNOWN_CHANNEL_REJECTED`. Crash recovery recovers unacknowledged `QUEUED_FOR_UI` items back to `DUE`. Duplicate acks handled idempotently (`DUPLICATE_ACK_IGNORED`). Duplicate dispatches blocked (`DUPLICATE_DISPATCH_PREVENTED`). | **VERIFIED PASS** (`test_12_durable_reminders_idempotency_and_recovery`, `test_14_m5_api_endpoints_authentication_and_execution`) |
| **P1.3: Calling Provider Semantics & TwiML Escaping** | **P1** | Twilio 201 response proved provider acceptance, not call completion/ringing; invalid phone formats were unchecked; TwiML strings lacked XML entity escaping. | Twilio 201 response returns `PROVIDER_ACCEPTED` with `TWILIO_CALL_SID_VERIFIED`, tracking in-flight ringing/completion via webhook callbacks (`record_provider_lifecycle_event`). Enforced E.164 phone destination validation (`INVALID_DESTINATION_FORMAT`). Strictly escaped TwiML XML entities (`xml.sax.saxutils.escape(..., entities={'"': "&quot;", "'": "&apos;"})`). | **VERIFIED PASS** (`test_17_calling_e164_format_twiml_escaping_and_provider_lifecycle`) |
| **P1.4: Scoped Authority Tokens & Replay Defense** | **P1** | Authority tokens acted as global root passes without action or target scope, susceptible to confused-deputy attacks and replay. | Bound `AuthorityToken` to specific `action` and `target`. Implemented `verify_scoped_authority_token` checking HMAC signature, expiry, action scope (`EMAIL_DISPATCH`, `TELEPHONY_CALL`), target scope (recipient/phone), and single-use replay protection with consumed nonce registry (`_CONSUMED_NONCES`). | **VERIFIED PASS** (`test_18_scoped_authority_token_boundaries_and_replay_defense`) |

---

### Regression & Acceptance Suite Evidence
- **M5 Test Suite**: 18 tests, 18 passed (`tests/test_m5_personal_assistant.py`)
- **Full Repository Regression**: 146 tests, 145 passed, 1 skipped, 0 failed (`python -m unittest discover -s tests -p 'test_*.py'`)
- **macOS Safe Smoke Test**: Passed (`scripts/smoke_m5_remediation.py`)
- **Documentation Updated**: `docs/ORION_M5_PERSONAL_ASSISTANT.md`, `docs/ORION_PROGRESS.md`, `docs/ORION_CAPABILITY_REGISTRY.md`.
- **Governance**: PR #10 is kept in DRAFT; no merge or Milestone M6 commencement until final GPT-6 architectural review.
"""

req_issue = urllib.request.Request(
    "https://api.github.com/repos/MIKEY-CODE-HUB/orion/issues/12/comments",
    data=json.dumps({"body": issue_comment_body}).encode("utf-8"),
    headers=headers,
    method="POST"
)

try:
    with urllib.request.urlopen(req_issue) as resp:
        print(f"Posted comment to Issue #12: HTTP {resp.status}")
except urllib.error.HTTPError as e:
    print(f"Error posting comment to Issue #12: HTTP {e.code} - {e.read().decode('utf-8')}")

# 2. Update PR #10 body with Issue #12 remediation section
pr_update_body = """## ORION Milestone M5: Voice-First Personal Assistant, macOS Actions & Calling Adapters

> **STATUS:** DRAFT / UNDER ARCHITECTURAL REVIEW  
> **TARGET BRANCH:** `feat/orion-m4-console-workbench`  
> **HEAD BRANCH:** `feat/orion-m5-personal-assistant`  
> **GOVERNANCE:** **DO NOT MERGE** or begin Milestone M6 until GPT-6 review sign-off.

---

### Executive Summary

Milestone M5 transitions Orion from an autonomous task runner and technical monitoring dashboard into a **persistent, voice-first personal chief of staff** on macOS. Orion processes English and Hinglish voice directives into policy-bounded, permission-scoped macOS automation and personal operations, emitting cryptographic execution receipts and synchronizing live state with the Operator Console and Strategic Workbench.

---

### Audit & Verification Gate Resolutions

#### 1. Issue #11 Remediation (P0/P1)
- **P0.1 Live SMTP Dispatch**: Verified with authentic SMTP receipts; unconfigured environments report `BLOCKED_PROVIDER_UNCONFIGURED`. Client mock bypass forbidden outside `ORION_TEST_MODE == '1'`.
- **P0.2 Calling Authority & Twilio Dispatch**: Required authentic operator authority token and live Twilio API dispatch yielding verifiable Twilio Call SID `CA...`.
- **P0.3 Typed AppleScript Adapter**: Strict template allowlisting (`GET_FRONTMOST_APP`, `ACTIVATE_APP`, `GET_SAFARI_FRONT_URL`, `GET_AUDIO_VOLUME`, `SET_AUDIO_VOLUME`, `QUIT_APP`); raw AppleScript rejected with `RAW_APPLESCRIPT_FORBIDDEN`.
- **P1.1 Clean Calendar Initialization**: Removed fictional seed events; production starts with clean `CALENDAR_LOCAL`.
- **P1.2 Reminders Outbox State Machine**: Explicit outbox lifecycle with crash recovery.
- **P1.3 Sandbox Mock Flag Gating**: Sandbox mocks restricted strictly to test mode.
- **Conversational Secrets & Antigravity Governance**: Redacted secrets (`ghp_...`); verified zero `--dangerously-skip-permissions`.

#### 2. Issue #12 Receipt Correctness Remediation (P1)
- **P1.1 SMTP Provider Acceptance & Refused Recipients**: Differentiated relay acceptance (`PROVIDER_ACCEPTED`) from inbox delivery; checked `server.send_message()` refused recipients dict; preserved RFC 5322 `Message-ID`; implemented duplicate dispatch prevention (`DUPLICATE_SUBMISSION_PREVENTED`).
- **P1.2 Reminders Durable Outbox & Acknowledgments**: Implemented `notification_outbox` table in SQLite; UI reminders report `QUEUED_FOR_UI` with `ack_token`; transition to `DELIVERED` only upon consumer ack (`acknowledge_reminder_delivery`); rejected unknown channels (`UNKNOWN_CHANNEL_REJECTED`); handled duplicate acks idempotently (`DUPLICATE_ACK_IGNORED`); recovered unacknowledged queued reminders back to `DUE`.
- **P1.3 Calling Provider Semantics & TwiML**: Twilio 201 response returns `PROVIDER_ACCEPTED` with `TWILIO_CALL_SID_VERIFIED`; validated E.164 phone format (`INVALID_DESTINATION_FORMAT`); strictly escaped TwiML XML entities (`xml.sax.saxutils.escape`); added `record_provider_lifecycle_event` for webhook callbacks.
- **P1.4 Scoped Authority Tokens & Replay Defense**: Action and target scoped authority tokens with HMAC verification and single-use replay protection via consumed nonces (`_CONSUMED_NONCES`).

---

### Verification Evidence

```
Ran 146 tests in 5.788s
OK (skipped=1)
```
- `tests/test_m5_personal_assistant.py`: 18 tests, 18 passed (100%)
- Full regression suite: 146 tests, 145 passed, 1 skipped, 0 failed
- macOS smoke test: Verified clean pass (`scripts/smoke_m5_remediation.py`)
"""

req_pr = urllib.request.Request(
    "https://api.github.com/repos/MIKEY-CODE-HUB/orion/pulls/10",
    data=json.dumps({"body": pr_update_body}).encode("utf-8"),
    headers=headers,
    method="PATCH"
)

try:
    with urllib.request.urlopen(req_pr) as resp:
        print(f"Updated PR #10 body: HTTP {resp.status}")
except urllib.error.HTTPError as e:
    print(f"Error updating PR #10: HTTP {e.code} - {e.read().decode('utf-8')}")
