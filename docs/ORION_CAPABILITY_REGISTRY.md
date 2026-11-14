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
| `engineering.qa_verification_gate` | Independent QA & Security Verification Gate | Security | **AVAILABLE** | CRITICAL | `test.execute` | Independently authored requirement-specific acceptance tests; exit code 0 != completion; signed QA certificate; failure evidence capture (`QA_VERIFICATION_FAILED` status with stack trace) (Issues #13, #15, #21) |
| `engineering.restricted_coding_worker` | Restricted Coding Execution & CLI Process Bridge | Development | **AVAILABLE** | SENSITIVE | `agent.delegate` | Real OS subprocess execution (`src/coding_worker.py` / `agy`), live local coding model execution (`ollama_local:qwen2.5:1.5b`), fail-closed `BLOCKED_PROVIDER_UNAVAILABLE` when offline, truthful `executor="orion_coding_worker"` and `provider_type="live_model"`, strict test-provider isolation (`ORION_TEST_MODE=1` required, strictly restricted to `tests/` directories, arbitrary paths return `SECURITY_VIOLATION`), pre/post target file worktree containment, symlink prohibition, 2MB file size bounds, passive model prompt data protection `<existing_code>`, emergency-stop interlock, strict worktree path confinement (`WORKTREE_ESCAPE_DENIED`), demo fixtures marked `TEMPLATE_DEMO_ONLY` (Issues #17, #20, #21) |
| `engineering.pr_draft_workflow` | Autonomous Git Commit & Draft PR Generator | Development | **AVAILABLE** | SENSITIVE | `pr_draft` | Separate pr_draft permission gate, explicit operator remote push approval, verified commit/push return codes, zero secrets (Issues #13, #15) |
| `business.registry` | Multi-Project & Tenant Registry | Business | **AVAILABLE** | SENSITIVE | `business.read_write` | Authenticated persistent entities for companies, projects, owners, goals, KPIs; P0 tenant isolation gate (`TENANT_ACCESS_DENIED`); per-principal per-tenant authorization matrix (`principal_tenant_grants`); server-side session principal binding and client spoofing defense (`PRINCIPAL_SPOOFING_REJECTED` HTTP 403 on mismatched `X-Orion-Principal-Id` or spoofed body `principal_id` via server-side credential registry `PRINCIPAL_CREDENTIALS` / `register_principal_credential`) across all M7 REST endpoints (Issues #22, #24, #25, #26) |
| `business.planning` | Objective-to-Milestones Planning Engine | Business | **AVAILABLE** | ROUTINE | None | Converts natural-language goals into sequenced milestone DAGs with assigned owners and due dates (Issue #22) |
| `business.research_analyst` | Source-Backed Research Analyst | Intelligence | **AVAILABLE** | ROUTINE | None | Genuine source retrieval (HTTPS only in prod; approved test fixtures only in test mode); SSRF defense (hostname blacklist, DNS pre-resolution, safe public IP validation, RFC-1918/cloud metadata/loopback rejection, manual redirect re-validation); PinnedIP socket connection (`PinnedIPHTTPSConnection`) eliminating DNS rebinding / TOCTOU at network layer; exact claim-level evidence attribution requiring supporting sentence/span quotes in `evidence_snippets` for `CLAIMS_VERIFIED` (zero single-word loose matching, truthful 0.20 baseline confidence on generic sources); SHA-256 `content_hash`, prompt injection quashing (`SECURITY_VIOLATION`); explicit `UNVERIFIED_USER_SUPPLIED` labeling (confidence 0.0, stale warning True, zero invented claims) on user notes; fail-closed `BLOCKED_PROVIDER_UNAVAILABLE` when network offline (Issues #22, #24, #25, #26) |
| `business.product_analytics` | Exact CSV Product Analytics Engine | Analytics | **AVAILABLE** | ROUTINE | `analytics.ingest` | Schema validation, row-by-row activation and Day-7 retention math, corrupt row detection, explicit `SYNTHETIC_TEST_FIXTURE` labeling (Issue #22) |
| `business.customer_operations` | Customer Support Triage & Safety Gate | Operations | **AVAILABLE** | SENSITIVE | None | Urgency/sentiment classification, grounded draft responses, automatic escalation on billing/security threats, zero unsolicited outreach (Issue #22) |
| `business.decision_memos` | Business Writing & Decision Memo Engine | Operations | **AVAILABLE** | ROUTINE | None | Weekly Business Review (WBR), daily standup briefs, and strategic 1-page decision memos with options evaluation, risks, assumptions, and advisory disclaimers (Issues #22, #24) |
| `business.scoped_approvals` | Chief-of-Staff Scoped Approval Gate | Security | **AVAILABLE** | CRITICAL | `authority_token` | Draft-first staging for outbound emails, telegram messages, calendar events; real M5 provider integration (`EmailDraftStore`, `TelegramAdapter`, `CalendarStore`); missing adapter fail-closed reporting (`BLOCKED_ADAPTER_UNAVAILABLE`, zero fabricated SMTP/Telegram/Calendar receipts); client sandbox bypass rejection (`CLIENT_SANDBOX_BYPASS_REJECTED`); truthful `BLOCKED_PROVIDER_UNCONFIGURED` and `SIMULATED_TEST_ONLY` receipts; durable SQLite token replay protection (Issues #22, #24, #25) |
| `business.m6_delegation` | Cross-Functional Delegation to M6 | Development | **AVAILABLE** | SENSITIVE | `agent.delegate` | Scoped authority token gate (`ENGINEERING_DELEGATION`), project/company settings verification (`allow_engineering_delegation`), disabled remote push by default, durable idempotency cache (`IDEMPOTENT_HIT`), worktree isolation, QA certificates (Issues #22, #24) |
| `business.autonomous_cadence` | Persistent Autonomous Operating Cadence | Automation | **AVAILABLE** | ROUTINE | None | Durable SQLite cadence scheduling (Daily Standup, Weekly WBR, Monthly Rollup); outbox state tracking in `cadence_executions`; real document generation and persistence before schedule advance; crash/reboot recovery; explicit macOS clamshell sleep limitation caveat (Issues #22, #24) |
| `business.emergency_stop` | Business Operations Emergency Stop Circuit Breaker | Security | **AVAILABLE** | CRITICAL | None | Interlock trips immediately on anomaly, halts all active business workflows, cancels pending dispatches with `EMERGENCY_STOP_ACTIVE` (Issue #22) |
| `expansion.registry` | Persistent Capability Inventory & Provenance Store | Development | **AVAILABLE** | SENSITIVE | `expansion.read_write` | Transactional SQLite store (`capability_expansion.db`); tracks status, provenance, dependencies, receipts, and verifiable readiness score based on objective criteria (Issue #27) |
| `expansion.gap_analyzer` | Capability Gap Analysis & Scope Ceiling Enforcer | Intelligence | **AVAILABLE** | ROUTINE | None | Analyzes natural-language requests (English & Hinglish); maps to installed inventory; enforces strict security scope ceilings (blocks root, keychain, shadow requests with `PERMISSION_DENIED_EXCESSIVE_SCOPE`) (Issue #27) |
| `expansion.docs_researcher` | Safe Technical Documentation Researcher | Intelligence | **AVAILABLE** | ROUTINE | `network.egress` | Retrieves official technical documentation via HTTPS with M7 Pinned-IP connection preventing DNS rebinding; detects and quarantines prompt injection attempts (`SECURITY_VIOLATION`) (Issue #27) |
| `expansion.skill_generator` | Typed Skill & Integration Generator | Development | **AVAILABLE** | SENSITIVE | `agent.delegate` | Synthesizes typed adapter skeletons and `CapabilityManifest` with SHA-256 integrity hash; executes in ephemeral worktrees via M6 `CodingWorker`; strictly prohibits dynamic `eval` or unsigned shell execution (Issue #27) |
| `expansion.evaluation_harness` | Independent Evaluation Harness | Security | **AVAILABLE** | CRITICAL | `test.execute` | Independently authored contract tests, AST security audits (prohibits eval, exec, __import__), scope containment, and regression benchmark verification; emits verifiable test receipts (Issue #27) |
| `expansion.approval_gate` | Permission & Approval Workflow Gate | Security | **AVAILABLE** | CRITICAL | `authority_token` | Least-privilege scope manifests; strictly rejects autonomous agent self-authorization (`SELF_AUTHORIZATION_REJECTED`); validates operator authority tokens; supports instant emergency capability revocation (Issue #27) |
| `expansion.rollout_pipeline` | Controlled 5-Stage Rollout & Instant Rollback Pipeline | Operations | **AVAILABLE** | SENSITIVE | `worktree_write` | Coordinates `DISPOSABLE_TEST -> EVALUATED -> VERIFIED_STAGING -> APPROVED -> INTEGRATED`; executes instant rollback of temporary worktrees and database state upon failure or operator command (Issue #27) |
| `expansion.self_improvement` | Meta-Evaluation & Verifiable Self-Improvement Engine | Analytics | **AVAILABLE** | ROUTINE | None | Compares baseline vs. candidate components on reproducible fixtures; measures latency, throughput, and error rates; verifies 0 regressions; explicitly disclaims recursive general intelligence (Issue #27) |
| `utility.rfc4122_uuidv7` | RFC 9562 / RFC 4122 Time-Ordered UUIDv7 Generator | Utility | **LIVE_VERIFIED** | ROUTINE | `runtime.utility` | Sub-millisecond precision, monotonicity guarantee, 128-bit RFC 9562 compliance; verified via independent contract tests, AST audit, operator approval, and live execution receipt (Issue #27) |
