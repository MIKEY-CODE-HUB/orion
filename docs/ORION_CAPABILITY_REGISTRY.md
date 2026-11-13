# ORION — Capability Registry (M0/M1 Baseline)
**Date:** 2026-11-12  
**Status:** ACTIVE REGISTRY & HEALTH CATALOG  

---

## 1. Registry Overview

ORION categorizes all capabilities across 10 functional domains. Every capability defines its security classification (`ROUTINE`, `SENSITIVE`, `CRITICAL`), required tool dependencies, permission scopes, current health status, and verification method.

Status Definitions:
- **AVAILABLE:** Verified operational and passing live functional tests.
- **DEGRADED:** Operational with known platform limitations or active fallback.
- **UNAVAILABLE:** Temporarily unreachable (e.g. requires external API / network).
- **NOT_IMPLEMENTED:** Cataloged in backlog for honest refusal.
- **PERMISSION_REQUIRED:** Functional, requires explicit user grant.
- **CONFIGURATION_REQUIRED:** Missing API key, token, or env configuration.

---

## 2. Complete Capabilities Catalog

| ID | Name | Category | Status | Security Tier | Required Scopes | Verification Method |
|---|---|---|---|---|---|---|
| `voice.synthesis` | ElevenLabs & Native Voice | Voice | **AVAILABLE** | ROUTINE | None | Instant cache hit / afplay audio check |
| `voice.hotkey_state` | Tab+O Sign On / Off | Voice | **AVAILABLE** | ROUTINE | None | Hotkey state toggle test |
| `voice.wake_detection` | Phonetic Wake-Word Listener | Voice | **DEGRADED** | ROUTINE | None | PyAudio audio buffer calibration |
| `voice.biometrics` | Voice Pitch Estimator | Voice | **AVAILABLE** | ROUTINE | None | Zero-crossing rate / pitch frequency test |
| `memory.sqlite` | SQLite Persistent Memory | Memory | **AVAILABLE** | ROUTINE | `memory.read_write` | Relational CRUD & rollback tests |
| `memory.session_context` | Multi-Turn Rolling Context | Memory | **AVAILABLE** | ROUTINE | None | Context pronoun resolution test |
| `security.injection_defense` | Prompt Injection Filter | Security | **AVAILABLE** | CRITICAL | None | Adversarial pattern matching test |
| `security.guardian_sep` | Touch ID / SEP Auth Monitor | Security | **AVAILABLE** | CRITICAL | `macos.screen_lock` | Swift binary / syslog audit test |
| `security.audit_log` | Immutable JSONL Audit Logger | Security | **AVAILABLE** | CRITICAL | None | Append-only integrity check |
| `policy.filesystem_roots` | Filesystem Allowed Roots Policy| Security | **AVAILABLE** | SENSITIVE | `workspace.read` | Path traversal & boundary test (M1) |
| `task.orchestration` | Autonomous Task Queue Engine | Automation | **AVAILABLE** | SENSITIVE | None | State machine & queue lifecycle test |
| `task.idempotency` | Deduplication & Request Hashing| Automation | **AVAILABLE** | ROUTINE | None | Idempotency key duplicate test (M1) |
| `task.recovery` | Daemon Restart Interruption Recovery | Automation | **AVAILABLE** | ROUTINE | None | Recovery state translation test |
| `task.artifact_verification`| Multi-Format Artifact Verifier| Development| **AVAILABLE** | ROUTINE | None | AST parser / JSON schema validator |
| `capability.inspect_project_folder` | Scoped Folder Inspector | Filesystem | **AVAILABLE** | ROUTINE | `workspace.read` | Receipt fingerprint & disk probe (M1) |
| `project.workspace_inspect` | Git Workspace Telemetry | Development| **AVAILABLE** | ROUTINE | `workspace.read` | Git branch & commit extraction test |
| `tools.downloads_organizer` | Downloads Organizer & Dedupe | Filesystem | **AVAILABLE** | SENSITIVE | `filesystem.downloads` | Dry run & SHA256 dedupe test |
| `tools.antigravity_bridge` | Google Antigravity CLI Wrapper| Development| **AVAILABLE** | SENSITIVE | `agent.delegate` | `agy` binary existence & CLI test |
| `intelligence.model_routing`| Fast vs Deep Qwen Router | Intelligence| **DEGRADED** | ROUTINE | None | Fallback classification test |
| `pedagogy.sparring` | Socratic Sparring Engine | Intelligence| **AVAILABLE** | ROUTINE | None | WHAT->WHY->INTUITION test |
| `diagnostics.self_awareness`| Capability Introspection Engine| Intelligence| **AVAILABLE** | ROUTINE | None | Root cause vs hypothesis test |
| `dashboard.telemetry_hud` | FastAPI Holographic HUD (8420) | Remote | **AVAILABLE** | ROUTINE | `system.read` | HTTP endpoint status probe |
| `remote.telegram_bot` | Telegram Remote Controller | Remote | **DEGRADED** | CRITICAL | `telegram.remote` | Long-polling daemon test (requires net) |
| `comms.gmail_imap_smtp` | Gmail Reader & Dispatcher | Integrations| **DEGRADED** | SENSITIVE | `system.email_dispatch` | IMAP SSL handshake (requires net) |
| `comms.whatsapp_bridge` | WhatsApp Desktop Bridge | Integrations| **DEGRADED** | SENSITIVE | `macos.launch_app` | AppleScript process check |
| `macos.app_launcher` | Safe macOS Application Launcher | macOS Control | **AVAILABLE** | ROUTINE | None | Allowlist enforcement & ActionReceipt (M5) |
| `macos.typed_applescript` | Typed Template-Bounded AppleScript Adapter | macOS Control | **AVAILABLE** | SENSITIVE | None | Allowlisted action templates; raw scripts prohibited with RAW_APPLESCRIPT_FORBIDDEN (Issue #11) |
| `browser.navigator` | Policy-Gated URL Browser Dispatch | macOS Control | **AVAILABLE** | ROUTINE | None | Scheme check & metadata blackhole (M5) |
| `contacts.sqlite` | SQLite Local Contact Store | Integrations | **AVAILABLE** | ROUTINE | `contacts.read` | Substring query & insertion probe (M5) |
| `calendar.draft_auth` | Draft-First Scoped Calendar Scheduler | Integrations | **AVAILABLE** | SENSITIVE | `confirmation_token` | Clean initial state CALENDAR_LOCAL, cryptographic confirmation token (Issue #11) |
| `email.scoped_draft` | Staged Email Draft & Send Gate | Integrations | **CONFIGURATION_REQUIRED** | SENSITIVE | `confirmation_token` | Authenticated SMTP relay dispatch with PROVIDER_ACCEPTED receipt (never false inbox DELIVERED); Message-ID retention; refused recipient handling; duplicate submission prevention (Issue #12) |
| `telephony.voip_caller` | Compliant VoIP Telephony Engine | Remote | **CONFIGURATION_REQUIRED** | CRITICAL | `twilio.voip` | Action & target scoped operator authority token; Twilio 201 returns PROVIDER_ACCEPTED; E.164 phone validation; strict TwiML XML escaping; webhook lifecycle tracking (Issue #12) |
| `reminders.durable_idempotent`| Durable Reminders Outbox & Wake Recovery | Automation | **AVAILABLE** | ROUTINE | None | Durable notification_outbox table; UI returns QUEUED_FOR_UI with ack_token; consumer ack required for DELIVERED; unknown channel rejection; crash-after-send recovery (Issue #12) |
| `policy.scoped_authority_tokens` | Scoped & Replay-Protected Authority Tokens | Security | **AVAILABLE** | CRITICAL | None | Action and target scoped HMAC tokens; single-use replay protection with consumed nonce registry (Issue #12) |
| `engineering.specialist_roster` | Specialist Engineering Roster (8 Roles) | Development | **AVAILABLE** | SENSITIVE | `agent.delegate` | 8 specialist roles, capability allowlists, cost ceilings, anti-recursion bounds, real domain synthesis (zero generic stubs) (Issues #13, #15) |
| `engineering.project_registry` | Multi-Repository Project Registry | Development | **AVAILABLE** | CRITICAL | `ENGINEERING_WORKFLOW` | Scoped authority token validation, repo mutex locking, path traversal denial, durable SQLite storage (Issues #13, #15) |
| `engineering.worktree_sandbox` | Ephemeral Git Worktree Isolation Sandbox | Filesystem | **AVAILABLE** | SENSITIVE | `worktree_write` | Ephemeral worktree isolation, primary workspace preservation, sanitized execution environment with host secrets stripped (Issues #13, #15) |
| `engineering.qa_verification_gate` | Independent QA & Security Verification Gate | Security | **AVAILABLE** | CRITICAL | `test.execute` | Independently authored requirement-specific acceptance tests; exit code 0 != completion; signed QA certificate (Issues #13, #15) |
| `engineering.pr_draft_workflow` | Autonomous Git Commit & Draft PR Generator | Development | **AVAILABLE** | SENSITIVE | `pr_draft` | Separate pr_draft permission gate, explicit operator remote push approval, verified commit/push return codes, zero secrets (Issues #13, #15) |
| `language.detection` | Dynamic Utterance Language & Script Detector | Intelligence | **AVAILABLE** | ROUTINE | None | Multi-script Unicode & keyword classifier with confidence & code-switching detection (Issue #16) |
| `language.hinglish_default` | Natural Hinglish Conversational Engine | Intelligence | **AVAILABLE** | ROUTINE | None | Default casual conversation begins in natural Hinglish with dynamic auto-matching per utterance (Issue #16) |
| `language.translation_on_demand` | Protected On-Demand Translation Engine | Intelligence | **AVAILABLE** | ROUTINE | None | Genuine provider-backed translation via model_adapter, zero synthetic labels, honest BLOCKED_TRANSLATION_PROVIDER_UNAVAILABLE, token & URL protection (Issues #16, #19) |
| `language.target_language_enforcement` | Mandatory AI Model Target Language Enforcement | Intelligence | **AVAILABLE** | ROUTINE | None | System prompt enforcement of resolved target language in conversational_intelligence and ask_orion preventing English fallback (Issue #19) |
| `language.zero_loss_formatting` | Zero-Loss Factual Natural Response Formatter | Intelligence | **AVAILABLE** | ROUTINE | None | format_natural_response preserves 100% of factual data, numbers, timestamps, task IDs, and error traces (Issue #19) |
| `language.multilingual_injection_defense` | Multi-Language Adversarial Prompt Defense | Security | **AVAILABLE** | CRITICAL | None | Adversarial instruction override filtering across English, Hinglish, Hindi, Spanish, French, German with defense-in-depth notice (Issues #16, #19) |
| `language.provider_matrix` | Dynamic Multilingual STT/TTS Capability Matrix | Voice | **AVAILABLE** | ROUTINE | None | Ground-truthed runtime matrix differentiating VERIFIED_ON_DEVICE (macOS say -v '?'), CONFIGURED, SUPPORTED_BY_PROVIDER, and UNAVAILABLE (Issues #16, #19) |
