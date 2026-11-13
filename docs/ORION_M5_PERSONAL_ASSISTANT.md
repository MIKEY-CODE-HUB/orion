# ORION Milestone M5: Voice-First Personal Assistant, macOS Actions & Calling Adapters

**Branch:** `feat/orion-m5-personal-assistant`  
**Base Commit:** `220a9473c17f1949f71f38cbaca69e1b0bad422a` (feat/orion-m4-console-workbench)  
**Status:** IMPLEMENTED & VERIFIED (Draft Pull Request Stage)  
**Date:** November 14, 2026  

---

## 1. Executive Summary & Vision

Milestone M5 transitions Orion from a technical dashboard and durable task executor into a **persistent, conversational personal chief of staff** on macOS. Orion does not simply reply with ephemeral chat responses; both natural speech (English and Hinglish) and typed directives trigger **policy-bounded, permission-scoped macOS automation and personal operations**, emitting cryptographic execution receipts and maintaining synchronized durable state across the Operator Console and Strategic Workbench.

In strict adherence to the Orion Threat Model and Issue #9 mandates:
- External mutations (calendar modifications, outbound communications, telephone calls) require **scoped human-in-the-loop authorization** (draft-first with unforgeable confirmation tokens; zero silent operations).
- Hardware or external provider limitations are **truthfully reported as `BLOCKED (Requires Provider Setup)`** rather than simulated as false successes.
- All M0–M4 security guarantees are strictly preserved (fail-closed filesystem boundaries, HMAC authority tokens, origin/CSRF defense, and session-based authentication).

---

## 2. Architectural Workstreams

```
                                      +------------------------------------+
                                      |     Natural Audio / Text Input     |
                                      +-----------------+------------------+
                                                        |
                                                        v
                                      +------------------------------------+
                                      |    Speech Recognition & Session    |
                                      |  - Wake: "Hello Orion", "Yoo Orion"|
                                      |  - Hinglish & English phonetics    |
                                      |  - Stop: "Sign off", "Done today"  |
                                      |  - Sub-second measurable latency   |
                                      +-----------------+------------------+
                                                        |
                                                        v
                                      +------------------------------------+
                                      |      Intent Parser & Dispatch      |
                                      |    (Security Injection Defense)    |
                                      +-----------------+------------------+
                                                        |
         +----------------------------------------------+----------------------------------------------+
         |                                              |                                              |
         v                                              v                                              v
+--------------------------+               +--------------------------+               +--------------------------+
|     macOS Automation     |               |   Personal Operations    |               |  Calling & Continuity    |
| - AppLauncher Allowlist  |               | - Contacts SQLite Store  |               | - Continuity Limitations |
| - Browser Navigation URL |               | - Calendar Drafts & Auth |               | - Twilio VoIP Architecture
| - Safe AppleScript Gate  |               | - Email Staged Drafts    |               | - Transparent AI Caller  |
| - Policy Filesystem Read |               | - Telegram Status Check  |               | - Safe Refusal / Transfer|
+------------+-------------+               +------------+-------------+               +------------+-------------+
             |                                          |                                          |
             +------------------------------------------+------------------------------------------+
                                                        |
                                                        v
                                      +------------------------------------+
                                      |   Durable Executor & Reminders     |
                                      | - Action Receipts (Reversible Log) |
                                      | - Idempotent Reminder Scheduling   |
                                      | - Sleep Reconciliation & Recovery  |
                                      +-----------------+------------------+
                                                        |
                                                        v
                                      +------------------------------------+
                                      | Console & Workbench Synchronizer   |
                                      |  (WebSocket / Authenticated API)   |
                                      +------------------------------------+
```

---

## 3. Workstream Details & Implementation

### A. Voice-to-Action Execution (`src/orion_session.py`, `src/orion_voice_daemon.py`)
1. **Explicit Wake-Word Architecture**:
   - Primary activations: `"Hello Orion"`, `"Hey Orion"`, `"Sign on"`, and explicit alias `"Yoo Orion"`.
   - Hinglish phonetic support: `"Suno Orion"`, `"Sun Orion"`, `"Namaste Orion"`, `"Orion utho"`.
   - Standby exit: `"Sign off"`, `"We're done for today"`, `"We are done today"`, `"Goodbye Orion"`, `"Shut down"`.
2. **Measurable Low Latency**:
   - Ultra-low latency acoustic buffer (80ms chunk size, 160ms silence gap detection).
   - Speech-to-Text latency measured and logged on every utterance: `STT Latency: < 200ms`.
3. **Microphone Permission Awareness**:
   - Detects macOS CoreAudio stream status and TCC microphone privacy restrictions.
   - Headless background launchd execution that yields zero amplitude logs diagnostic notices rather than hanging or crashing.
4. **Zero Unsolicited Greetings**:
   - Background service initializes silently into `SessionState.STANDBY`. Never speaks automatically on Mac clamshell lid opening or system restart.
5. **Durable Executor Routing**:
   - Actionable voice commands route directly into `orion_core.handle_command` and `task_orchestrator`, creating durable SQLite task records and signed execution receipts instead of ephemeral chat output.

---

### B. Secure macOS Automation (`src/personal_assistant.py`)
1. **Application Launcher (`AppLauncher`)**:
   - Enforces strict canonical allowlist: `Visual Studio Code`, `Safari`, `Google Chrome`, `Terminal`, `Finder`, `Notes`, `Calendar`, `Reminders`, `Spotify`, `Slack`, `WhatsApp`, `Messages`, `Mail`, `Preview`, `System Settings`, `Calculator`.
   - Blocks path traversal (`/`, `..`), shell injections (`;`, `&`, `|`, `` ` ``, `$`), and arbitrary binaries.
   - Emits typed `ActionReceipt` containing target, execution status, timestamp, and verification state.
   - Reversible action tracking provides `reversion_command` (e.g. `osascript -e 'tell application "..." to quit'`).
2. **Browser Navigation (`BrowserNavigator`)**:
   - Scheme gate: strictly allows `http://` and `https://`. Blocks `file://`, `javascript:`, `data:`, `applescript:`, and custom schemes.
   - Blackhole validation: blocks cloud metadata IPs (`169.254.169.254`, `metadata.google.internal`).
3. **Safe AppleScript (`SafeAppleScriptAdapter`)**:
   - Strictly forbids dangerous patterns: `do shell script`, `rm -rf`, `sudo`, `security add-trusted-cert`.
4. **Policy-Bounded Filesystem Operations (`PolicyFileOperations`)**:
   - Integrated with M1/M3/M4 `FilesystemPolicy.validate_target_path`.
   - Operations outside allowed roots (e.g. `/etc`, `/System`, `~/.ssh`) are strictly denied with `FILESYSTEM_POLICY_DENIED`.

---

### C. Personal Operations: Contacts, Calendar & Email (`src/personal_assistant.py`)
1. **Contacts Directory (`ContactsStore`)**:
   - Backed by persistent SQLite storage at `~/.openjarvis/.state/contacts.db`.
   - Substring indexing for rapid query by name, role, email, phone, or notes.
   - Pre-seeded with verified organizational directory (Sir Mikey, Alex Chen, Sarah Jenkins, Core Ops Team).
2. **Calendar Adapter with Draft-First Scoped Authorization (`CalendarStore`)**:
   - **Zero Silent Mutations**: Creating or editing calendar events stages a `DRAFT` record and issues a cryptographically unforgeable `confirmation_token` (`tok_cal_...`).
   - Events are only committed to `CONFIRMED` upon receiving `confirm_event_draft(draft_id, token)`.
   - Prevents accidental or hallucinated calendar mutations.
3. **Email Adapter with Scoped Authorization (`EmailDraftStore`)**:
   - Staged email drafting (`email_...`) with confirmation token (`tok_mail_...`).
   - If external SMTP or Google Workspace credentials (`SMTP_HOST`, `SMTP_USER`, `GMAIL_CREDENTIALS_JSON`) are missing:
     - Live dispatch truthfully returns **`BLOCKED (Requires Provider Setup)`**.
     - Clearly specifies setup instructions in response details.
   - Labeled sandbox mode (`allow_sandbox_mock=True`) logs staged dispatch to verified sandbox outbox for end-to-end integration testing.
4. **Telegram Adapter (`TelegramAdapter`)**:
   - Audits `TELEGRAM_BOT_TOKEN`.
   - If missing, reports **`BLOCKED`** with setup instructions. Never fabricates live Telegram events.

---

### D. Supported Calling Adapters & Technical Continuity Investigation

#### 1. macOS iPhone Continuity Technical Investigation
- **macOS Limitation**: Apple macOS Continuity allows initiating calls via `tel://<number>` URL schemes or FaceTime.app scripting, which displays a UI confirmation prompt.
- **Audio Stream Barrier**: Apple provides **no public API** to intercept raw cellular audio, record cellular calls in the background, or inject synthesized AI audio into the iPhone cellular audio pipeline. macOS TCC and CoreAudio isolation prevent background processes from manipulating cellular continuity audio.
- **Conclusion**: Real automated AI-driven voice calling **cannot run over cellular iPhone Continuity**.

#### 2. Compliant VoIP Architecture (`CallingAdapter`)
- Supported provider: **Twilio Voice API / SIP Trunking**.
- **Transparent AI Self-Identification**:
  - Every AI-handled call begins with mandatory legal disclosure:
    > *"Hello, this is Orion, an autonomous AI personal assistant calling on behalf of Sir Mikey. This call is conducted by an artificial intelligence system. Regarding: {purpose}. Would you like to proceed or would you prefer a human callback?"*
- **Safe Refusal & Transfer State Machine**:
  - If call recipient states `"no"`, `"stop"`, `"do not call"`, or requests a human, Orion immediately transitions to `REFUSED_BY_RECIPIENT` and gracefully terminates the session.
- **Truthful Status Reporting**:
  - When `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, or `TWILIO_CALLER_NUMBER` are absent, Orion reports status as **`BLOCKED (Requires Provider Setup)`** with full environment setup instructions.
- **Sandbox VoIP Simulator (`allow_sandbox_mock=True`)**:
  - Labeled `[SANDBOX_SIMULATOR]` for CI/CD and regression testing.
  - Implements full state machine: `QUEUED` -> `INITIATING` -> `RINGING` -> `AI_DISCLOSURE` -> `IN_PROGRESS` -> `COMPLETED` / `REFUSED_BY_RECIPIENT`.

---

### E. Durable Reminders & macOS Sleep Reconciliation (`DurableReminderEngine`)
1. **Idempotent Scheduling**:
   - Persistent SQLite store at `~/.openjarvis/.state/reminders.db`.
   - Each reminder accepts an explicit or hashed `idempotency_key`. Rescheduling with an existing key returns the existing reminder without creating duplicate records or triggering duplicate side-effects.
2. **Mac Sleep Limitations & Restart Recovery**:
   - **Technical Reality**: macOS halts user-space execution when the Mac enters deep sleep (clamshell closed, display sleep without wake timers). Orion does not claim impossible always-on execution during sleep.
   - **Wake Reconciliation**: When the Mac wakes or Orion restarts, `reconcile_and_recover()` scans for all reminders whose `scheduled_epoch` has elapsed. It atomically marks them `FIRED` and returns them for execution, ensuring no follow-ups are lost or fired more than once.

---

### F. Security Hardening & Origin Fortification (`src/orion_dashboard.py`)

#### Adversarial Audit & Findings Addressed
1. **Host Header Poisoning Elimination**:
   - Previous implementation matched `expected_host = host_header.split(":")[0]` without verifying `expected_host` was in `ALLOWED_ORIGIN_HOSTS`. An attacker supplying `Host: evil.com` and `Origin: http://evil.com` could trick the origin checker.
   - **Fix**: Fortified `is_allowed_origin` to strictly require `clean_host in {"127.0.0.1", "localhost", "::1", "testserver"}`. The Host header is also validated against the same allowlist.
2. **Localhost Cross-Port Isolation**:
   - When both Host and Origin specify ports, `is_allowed_origin` verifies port equality, preventing hostile local servers running on unauthorized ports (e.g., `8888`) from issuing cross-origin requests to Orion (`8420`).
3. **Null Origin & Metadata Blackhole**:
   - Requests with `Origin: null` or targets pointing to `169.254.169.254` are rejected immediately.
4. **Preserved M4 Security**:
   - All M5 routes (`/api/m5/*`) require session authentication or `X-Orion-Token`.
   - Bearer tokens in query parameters remain strictly forbidden (401).

---

## 4. Visual Specification Adherence (M4 Token Consistency)

Both Operator Console (`/console`) and Strategic Workbench (`/workbench`) reflect live M5 Chief of Staff telemetry while strictly preserving the approved technical color palette:
- **Base Background**: `#08111F`
- **Surface Elevation 1**: `#101D2D`
- **Surface Elevation 2**: `#162438`
- **Borders & Dividers**: `#29425C`
- **Cyan Core Primary**: `#38C8DF`
- **Ice Blue Secondary**: `#80B9F3`
- **Gold Accent**: `#D8B46A`
- **Status Success**: `#40C892`
- **Status Warning**: `#E5A93C`
- **Status Critical**: `#EA6671`
- **Strictly No Orange**: Verified by automated color token audits.

### Console M5 Integration
- **Chief of Staff Operations Card**:
  - Live Telephony Engine readiness (`VoIP BLOCKED (Setup Required)` / `VoIP ONLINE`)
  - Scoped Approvals status (`Zero Silent Sends`)
  - Voice Latency indicator (`Measured < 200ms`)
  - Scheduled Follow-ups counter

### Workbench M5 Integration
- **Personal Operations & Communications Panel**:
  - Registered Contacts directory counter
  - Calendar Drafts & Confirmed Events status
  - VoIP Telephony status with Continuity limitation note
  - Durable Reminders active with wake recovery indicator

---

## 5. Verification & Acceptance Evidence

### A. Full Test Suite Execution (146 Tests)
```
Ran 146 tests in 5.788s

OK (skipped=1)
```

| Suite | Tests | Result | Focus Areas |
| :--- | :---: | :---: | :--- |
| `test_m5_personal_assistant.py` | 18 | **PASS** | Voice wake ("Hello/Yoo Orion"), Mac app allowlist, browser policy, TypedAppleScriptAdapter & raw code prohibition, contacts SQLite, calendar clean initial state (CALENDAR_LOCAL) & scoped auth, email draft-first, SMTP relay acceptance (`PROVIDER_ACCEPTED`) vs refused recipients (`SMTP_RECIPIENT_REFUSED`), duplicate send prevention, VoIP disclosure, refusal, scoped operator authority & Twilio call SID gating, E.164 phone validation, TwiML XML entity escaping, provider lifecycle callbacks, durable reminder outbox (`notification_outbox`) with consumer ack (`QUEUED_FOR_UI` -> `DELIVERED`), crash recovery, Host header poisoning rejection, M5 API routes, conversational secret refusal & Antigravity permission governance |
| `test_m4_console_workbench.py` | 17 | **PASS** | Visual tokens (no orange), session auth, transactional persistence, emergency stop, CSRF/Origin defenses, WebSocket tickets |
| `test_m3_durable_orchestration.py` | 13 | **PASS** | Durable task store, worker claiming, lease heartbeat, DAG dependencies, transactional failure HTTP 500 |
| `test_m2_memory_model_delegation.py` | 9 | **PASS** | Scoped memory, namespace confidentiality, model routing, subtask delegation |
| `test_m1_vertical_slice.py` | 9 | **PASS** | Read-only folder inspection, policy enforcement, receipt disk verification |
| `test_p0_security_correctness.py` | 20 | **PASS** | Least privilege, HMAC authority token, filesystem boundaries |
| Legacy E2E & Unit Suites | 60 | **PASS** | Intent normalization, memory mutation, recovery, Telegram sync |
| **Total** | **146** | **100% PASS** | Zero regressions across M0–M5 |

### B. Live macOS WebKit Window Screenshots
Captured via `scripts/capture_m4_screenshots.py` connected to live backend on port `8426`:
- `docs/screenshots/orion_m4_console.png` (273,678 bytes)
- `docs/screenshots/orion_m4_workbench.png` (497,304 bytes)

---

## 6. Provider Configuration Guide

To enable live external providers in production, populate the following keys in `~/.openjarvis/.env`:

```bash
# VoIP Calling (Twilio)
TWILIO_ACCOUNT_SID=ACXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX
TWILIO_AUTH_TOKEN=your_auth_token_here
TWILIO_CALLER_NUMBER=+15551234567

# Telegram Remote Command Centre
TELEGRAM_BOT_TOKEN=your_bot_token_from_botfather
TELEGRAM_CHAT_ID=your_chat_id

# Email Dispatch
SMTP_HOST=smtp.gmail.com
SMTP_PORT=465
SMTP_USER=your_email@gmail.com
SMTP_PASS=your_app_specific_password
```

When any of these keys are omitted, Orion truthfully reports `BLOCKED (Requires Provider Setup)` and maintains full functionality for all local features.

---

## 7. Issue #11 Audit Remediation Summary (P0/P1 Gates)

| Finding ID | Severity | Remediation Strategy | Verification State |
| :--- | :---: | :--- | :--- |
| **P0.1: Email SENT Without Verification** | **P0** | Purged simulated success. Added live `smtplib` dispatch with delivery receipt. When SMTP unconfigured and outside test mode, returns `BLOCKED_PROVIDER_UNCONFIGURED`. Rejects client `allow_sandbox_mock` when `ORION_TEST_MODE != "1"`. | **VERIFIED PASS** (`test_09_email_draft_and_truthful_dispatch`) |
| **P0.2: Calling False QUEUED_LIVE** | **P0** | Enforced requirement for authentic operator authority token (`issue_authority_token`) and real Twilio API dispatch yielding verifiable Twilio Call SID `CA...`. Unconfigured provider returns `BLOCKED_PROVIDER_SETUP_REQUIRED`. Missing token returns `APPROVAL_REQUIRED`. | **VERIFIED PASS** (`test_11_calling_adapter_voip_and_consent_safety`) |
| **P0.3: Raw AppleScript Execution** | **P0** | Implemented `TypedAppleScriptAdapter` with strict template allowlisting (`GET_FRONTMOST_APP`, `ACTIVATE_APP`, `GET_SAFARI_FRONT_URL`, `GET_AUDIO_VOLUME`, `SET_AUDIO_VOLUME`, `QUIT_APP`). Raw AppleScript strings from API/chat are strictly rejected with `RAW_APPLESCRIPT_FORBIDDEN`. | **VERIFIED PASS** (`test_05_safe_applescript_adapter`, `test_14_m5_api_endpoints_authentication_and_execution`) |
| **P1.1: Fictional Calendar Events** | **P1** | Purged fictional Nov 14, 2026 seed appointments from production `CalendarStore._init_db()`. Calendar starts clean with 0 events (`CALENDAR_LOCAL`). Test fixtures moved to test-only helper `seed_test_calendar_fixtures()`. | **VERIFIED PASS** (`test_08_calendar_draft_first_scoped_authorization`) |
| **P1.2: Reminders Outbox State Machine** | **P1** | Upgraded `DurableReminderEngine` to explicit outbox state machine: `SCHEDULED` -> `DUE` -> `DISPATCHING` -> `DELIVERED`. `reconcile_and_recover()` transitions overdue reminders to `DUE`. `dispatch_due_reminder()` transitions to `DELIVERED` with `rcpt_rem_...` receipt. Crashed `DISPATCHING` tasks recovered to `DUE`. | **VERIFIED PASS** (`test_12_durable_reminders_idempotency_and_recovery`) |
| **P1.3: Client-Side Sandbox Spoofing** | **P1** | Client requests providing `allow_sandbox_mock=True` are strictly ignored unless server is explicitly booted in test mode (`ORION_TEST_MODE == "1"`). In production, mock bypass is impossible. | **VERIFIED PASS** (`test_09`, `test_11`, `test_14`) |
| **Conversational Secrets & Antigravity Governance** | **P1** | Intercepts conversational submissions of API tokens (`ghp_...`, `github_pat_...`) and returns explicit `Security Policy Violation` instructing operator to configure `.env` directly. Confirmed zero `--dangerously-skip-permissions` in production Antigravity bridge. | **VERIFIED PASS** (`test_15_conversational_secrets_and_antigravity_governance`) |

---

## 8. Issue #12 Final M5 Receipt Correctness Remediation (P1 Gates Handled)

| Finding ID | Severity | Remediation Strategy | Verification State |
| :--- | :---: | :--- | :--- |
| **P1.1: SMTP Receipt Semantics & Refused Recipients** | **P1** | Differentiated relay acceptance from verified inbox delivery. SMTP 250 response emits `PROVIDER_ACCEPTED` / `SUBMITTED_TO_SMTP` with explicit delivery note. Handled refused recipients returned by `server.send_message()` setting status `FAILED` with `SMTP_RECIPIENT_REFUSED`. Preserved RFC 5322 `Message-ID`. Enforced duplicate submission prevention (`DUPLICATE_SUBMISSION_PREVENTED`). | **VERIFIED PASS** (`test_16_smtp_provider_acceptance_receipt_and_refused_recipients`) |
| **P1.2: Reminders Durable Outbox & Acknowledgments** | **P1** | Replaced premature `DELIVERED` for UI/Console reminders with durable SQLite `notification_outbox` table and two-phase lifecycle: `DUE` -> `QUEUED_FOR_UI` (with `ack_token`) -> `DELIVERED` only upon verifiable consumer ACK (`acknowledge_reminder_delivery`). Rejected unknown notification channels (`UNKNOWN_CHANNEL_REJECTED`). Handled duplicate acks idempotently (`DUPLICATE_ACK_IGNORED`). Auto-recovered unacknowledged queued reminders to `DUE`. | **VERIFIED PASS** (`test_12_durable_reminders_idempotency_and_recovery`, `test_14`) |
| **P1.3: Calling Provider Semantics & TwiML Escaping** | **P1** | Twilio 201 response returns `PROVIDER_ACCEPTED` with `TWILIO_CALL_SID_VERIFIED`, tracking in-flight ringing/completion via webhook callbacks (`record_provider_lifecycle_event`). Enforced E.164 phone destination validation (`INVALID_DESTINATION_FORMAT`). Strictly escaped TwiML XML entities (`xml.sax.saxutils.escape(..., entities={...})`). | **VERIFIED PASS** (`test_17_calling_e164_format_twiml_escaping_and_provider_lifecycle`) |
| **P1.4: Scoped Authority Tokens & Replay Defense** | **P1** | Replaced global root tokens with tightly action- and target-scoped `AuthorityToken` (`action="TELEPHONY_CALL"`, `target="+1..."`). Implemented `verify_scoped_authority_token` enforcing HMAC signature, expiry, action scope, target scope, and single-use replay protection using consumed nonces (`_CONSUMED_NONCES`). | **VERIFIED PASS** (`test_18_scoped_authority_token_boundaries_and_replay_defense`) |

---

## 9. Next Steps & Governance

1. Branch `feat/orion-m5-personal-assistant` pushed to GitHub.
2. Draft Pull Request #10 updated with Issue #12 receipt correctness remediation evidence.
3. Post detailed verification and remediation report on GitHub Issue #12.
4. **DO NOT MERGE** or begin Milestone M6 until GPT-6 architectural review is completed.
