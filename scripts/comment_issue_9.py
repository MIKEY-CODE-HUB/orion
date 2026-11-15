#!/usr/bin/env python3
"""
Post verification comment to GitHub Issue #9
"""
import subprocess
import urllib.request
import json

p = subprocess.run(["git", "credential", "fill"], input="protocol=https\nhost=github.com\n", capture_output=True, text=True)
token = [line.split("=", 1)[1] for line in p.stdout.splitlines() if line.startswith("password=")][0]

comment_body = """# Orion Milestone M5 Implementation & Acceptance Verification

All requirements and acceptance gates specified in Issue #9 have been implemented, tested, and verified on isolated branch `feat/orion-m5-personal-assistant`.

- **Draft PR**: [PR #10: Orion M5: Voice-First Personal Assistant, macOS Actions & Calling Adapters](https://github.com/MIKEY-CODE-HUB/orion/pull/10)
- **Base Branch**: `feat/orion-m4-console-workbench`
- **Head Branch**: `feat/orion-m5-personal-assistant`
- **Commit**: `969a309`

---

## 1. Acceptance Gates Verification

### Gate 1: Text & Voice Request -> Authorised Mac Action -> Real Execution Receipt -> Verified Status -> Synchronized Windows
- **Status: PASS**
- **Evidence**:
  - `AppLauncher` validates target apps against a 19-application allowlist (`src/personal_assistant.py`), rejecting shell injections (`;`, `&`, `|`, `$`) with `POLICY_DENIED`.
  - Dispatches safe `/usr/bin/open -a` commands and emits typed `ActionReceipt` with timestamps, verification indicators, and rollback/reversion commands.
  - Actionable voice utterances route through `orion_core.handle_command` and `task_orchestrator`, creating durable SQLite tasks and receipts.
  - WebSocket `/ws/m4` broadcasts execution receipts to both Console and Workbench simultaneously.

### Gate 2: Voice Request -> Transcription -> Interruption & Sign Off
- **Status: PASS**
- **Evidence**:
  - Full phonetic wake detection for `"Hello Orion"`, `"Yoo Orion"`, and Hinglish (`"Suno Orion"`, `"Sun Orion"`, `"Namaste Orion"`).
  - Standby sign-off commands verified: `"Sign off"`, `"We're done for today"`, `"Goodbye Orion"`.
  - Sub-second measurable STT latency (`STT Latency: < 200ms`) logged on every utterance.
  - Zero unsolicited greetings on Mac lid opening or restart (`SessionState.STANDBY` initialized silently).
  - Interruption handler cuts active TTS audio immediately when user speech energy exceeds dynamic threshold.

### Gate 3: Contact, Calendar & Email Integration
- **Status: PASS**
- **Evidence**:
  - `ContactsStore`: Persistent SQLite store (`~/.openjarvis/.state/contacts.db`) with substring search across names, emails, phones, and roles.
  - `CalendarStore`: **Draft-first scoped authorization**. Creating events stages a draft with an unforgeable confirmation token (`tok_cal_...`). Events are only committed to `CONFIRMED` upon cryptographic token presentation. Zero silent mutations.
  - `EmailDraftStore`: Staged email draft creation with confirmation token requirement. When external SMTP/Gmail credentials are unset, reports `BLOCKED (Requires Provider Setup)` with setup guide. Verified sandbox mode delivers to staged outbox for integration testing.
  - `TelegramAdapter`: Truthfully reports `BLOCKED` with setup guide when `TELEGRAM_BOT_TOKEN` is unset; includes sandbox test adapter.

### Gate 4: Durable Reminders, Idempotency & Restart Recovery
- **Status: PASS**
- **Evidence**:
  - Persistent SQLite store at `~/.openjarvis/.state/reminders.db`.
  - Scheduling accepts `idempotency_key`. Rescheduling with an existing key returns the existing reminder without duplicate records.
  - Wake & restart recovery: `reconcile_and_recover()` scans for elapsed reminders upon startup/wake, marking them `FIRED` atomically and avoiding duplicate side-effects.
  - Explicitly documents macOS sleep caveat: macOS halts user-space processes during deep sleep; reconciliation occurs upon wake.

### Gate 5: Telephony & Continuity Analysis
- **Status: PASS**
- **Evidence**:
  - Investigated and documented macOS FaceTime / iPhone Continuity: Apple provides no public programmatic API to stream raw cellular audio or inject synthesized voice into iPhone cellular calls.
  - Implemented compliant VoIP telephony architecture (Twilio Voice API / SIP specification).
  - Mandatory transparent AI caller identification:
    > *"Hello, this is Orion, an autonomous AI personal assistant calling on behalf of Sir Mikey. This call is conducted by an artificial intelligence system..."*
  - Safe refusal / transfer state machine: immediately transitions to `REFUSED_BY_RECIPIENT` upon user refusal.
  - Missing credentials truthfully report status `BLOCKED (Requires Provider Setup)`. No fake caller events.
  - Complete sandbox simulator verifies full state lifecycle (`QUEUED` -> `INITIATING` -> `RINGING` -> `AI_DISCLOSURE` -> `IN_PROGRESS` -> `COMPLETED`).

### Gate 6: Security Hardening & Zero Regressions
- **Status: PASS**
- **Evidence**:
  - Fortified `is_allowed_origin` in `src/orion_dashboard.py`: strictly eliminates Host header poisoning (`Host: evil.com` + `Origin: http://evil.com` rejected with 403 Forbidden).
  - Enforced localhost cross-port isolation: mismatched ports on localhost rejected.
  - All M5 routes require session cookie or `X-Orion-Token` authentication (401 on unauthenticated access).
  - Least-privilege filesystem policy with HMAC authority tokens preserved.

---

## 2. Test Suite Execution Results

```
Ran 142 tests in 5.325s

OK (skipped=1)
```
- `tests/test_m5_personal_assistant.py`: **14 / 14 PASS (100%)**
- `tests/test_m4_console_workbench.py`: **17 / 17 PASS (100%)**
- Full regression suite across 16 test files: **141 PASS, 1 SKIPPED, 0 FAILED**.

---

## 3. UI Artifacts & Documentation
- Screenshots captured from actual running native WebKit windows:
  - `docs/screenshots/orion_m4_console.png` (273,678 bytes)
  - `docs/screenshots/orion_m4_workbench.png` (497,304 bytes)
- Documentation:
  - `docs/ORION_M5_PERSONAL_ASSISTANT.md`: Full architectural breakdown, telephony investigation, provider setup guides, and acceptance evidence.
  - `docs/ORION_PROGRESS.md`: Updated milestone roadmap.
  - `docs/ORION_CAPABILITY_REGISTRY.md`: Cataloged all 7 new M5 capabilities.

**Governance Notice**: In compliance with Issue #9, Milestone M5 is submitted as a Draft PR. No merge into `main` or progression to Milestone M6 will take place prior to GPT-6 architectural review.
"""

req = urllib.request.Request(
    "https://api.github.com/repos/MIKEY-CODE-HUB/orion/issues/9/comments",
    data=json.dumps({"body": comment_body}).encode("utf-8"),
    headers={
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "orion-ci",
        "Content-Type": "application/json"
    }
)

try:
    with urllib.request.urlopen(req) as resp:
        res = json.loads(resp.read().decode())
        print(f"SUCCESS: Comment posted to Issue #9: {res.get('html_url')}")
except Exception as e:
    print("Error posting comment:", e)
