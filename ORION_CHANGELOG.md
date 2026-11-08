# ORION SYSTEM CHANGELOG

All notable milestones and architectural changes to Project Orion are documented in this file.

---

### [2026-11-04] — Milestone 6.0: Master Implementation Baseline Reconciliation & Advanced Capabilities
#### Reconciled & Enhanced
* **Advanced Antigravity CLI Delegation Bridge (`antigravity_bridge.py`):**
  * Support for structured streaming JSON (`--output-format json` and `stream-json`) with automatic dictionary parsing (`parsed_json`).
  * Support for multi-turn session continuation via `--conversation <id>` and `--continue`.
  * Support for strict output schema enforcement via `--json-schema`.
  * Convenience utilities: `resume_conversation()` and `delegate_structured_task()`.
  * Added 2 new automated test cases to `tests/test_phase4_task_delegation.py`, passing with 100% success.
* **Deep Cloud Reasoning & Token Streaming (`model_router.py`):**
  * Native extraction and structured return of `reasoning_content` from `deepseek-reasoner` (R1).
  * Implemented real-time token generator `stream_deepseek_completion()` for low-latency streaming responses.
  * Structured SQLite `activity_log` telemetry recording whether deep reasoning content was produced.
* **Holographic HUD WebSocket Push Telemetry (`orion_dashboard.py`):**
  * Implemented `@app.websocket("/ws/telemetry")` on port 8420 with token handshake.
  * Cybernetic HUD frontend dynamically connects via WebSocket for 2.0s push telemetry, falling back to HTTP polling if disconnected.
* **Filesystem Organization Safety & Natural Language Dry-Run (`orion_core.py` & `downloads_organizer.py`):**
  * Added direct routing for preview/dry-run directives (*"preview downloads"*, *"dry run downloads"*, *"plan downloads"*).
  * Fixed custom target directory handling in `organize_downloads(target_dir=...)`.
* **Voice Subsystem Inactivity Auto-Standby & TCC Diagnostics (`orion_session.py` & `orion_voice_daemon.py`):**
  * 5-minute inactivity auto-standby transition in `ConversationSession.load()` preventing hanging conversational states.
  * Real-time zero-amplitude diagnostic notices detecting when macOS Sequoia TCC sandbox restricts microphone access to background daemons, advising interactive Terminal execution.
* **Master Regression Suite Expansion:**
  * 65 automated regression tests (64 passed, 1 skipped due to sandbox socket isolation on local Ollama).

---

### [2026-11-01] — Milestone 5.0: Production Hardening, Multi-Voice Synthesis, Deep Artifact Verification & Multi-Model Orchestration
#### Added & Hardened
* **Dynamic Multi-Voice Synthesizer Engine:**
  * Real-time voice switching across 5 ElevenLabs neural voices (`George`, `Adam`, `Brian`, `Rachel`, `Antoni`) and 3 native macOS voices (`Daniel`, `Samantha`, `Rishi`).
  * Natural language voice intent switching (*"change voice to Brian"*, *"switch to native voice Daniel"*) with instant persistence in `~/.openjarvis/.env`.
  * Pre-cached greeting/acknowledgment audio playing in **2.07 ms** via `/usr/bin/afplay`. Instant native `say` (<30ms) for dynamic novelty dialogue while background-caching MP3.
  * Phonetic wake-word aliasing engine with acoustic variants (`aryan`, `arian`, `orian`, `oryon`, `iron`).
* **Universal Affirmative Alert Silencing & Anti-Spam Watchdog:**
  * Created `~/.openjarvis/.state/alerts_silenced.json` and connected `security_audit.silence_alerts(1800)`.
  * Natural language affirmation (*"it's me"*, *"it was me"*, *"stop alerting me"*, *"silence"*, *"haan main hi tha"*) immediately silences all automated alerts and warnings system-wide across Watchdog, Guardian, and Telegram for 30 minutes.
  * Enforced 30-minute quiet cooldown (`ALERT_COOLDOWN = 1800`) and 1-alert cap per incident in `orion_watchdog.py`.
  * Permanently purged `wake_watcher` from watchdog supervision.
* **Security Guardian & Dashboard Token Protection (Phase A):**
  * Widened Darwin unified log inspection window to 8s; eliminated destructive 60-second automatic display sleep timeout.
  * Enforced token authentication on port 8420 (`X-Orion-Token` / `?token=...`) via persistent token vault.
* **Strict Project Generality & Decoupled Context (Phase B):**
  * Decoupled core dispatchers, daily schedules, fallbacks, and prompts from hardcoded project identifiers.
  * Dynamically queries registered projects from SQLite `projects` table (`orion_memory.db`).
* **Deep Artifact Verification Engine & Task Recovery (Phase C):**
  * Added `verify_code_artifact()`: Python AST parsing (`ast.parse`) checking for syntax errors, JSON schema validation, line thresholds. Flags `VERIFICATION_FAILED` on broken code.
  * Added `verify_research_dossier()`: Checks heading structure (`#`), citation counts, and minimum word count (>=40 words).
  * Added `recover_interrupted_tasks()`: Stale tasks interrupted by shutdown or daemon restarts automatically transition to `PAUSED` with error breadcrumbs.
  * Added `preview_downloads_cleanup()`: Dry-run preview mode before moving loose files.
* **Multi-Model Cloud Orchestration & DeepSeek Activation (Phase D):**
  * Integrated `deepseek-chat` and `deepseek-reasoner` (R1) with native extraction of `reasoning_content`.
  * Dynamic fallback chain: Cloud Reasoning ➔ `qwen3.5:4b` ➔ `qwen2.5:1.5b`.
  * Spoken verbal announcements (*"Engaging deep reasoning, Sir..."* / *"Analyzing systems context, Sir..."*).
  * Automated latency and token telemetry recorded in SQLite `activity_log` table.
* **Comprehensive Test Suite Expansion:**
  * 63/63 unit and integration tests passing (100% pass rate across all 12 test suites).

---

### [2026-10-31] — Milestone 4.0: Master Specification Upgrades, Decoupled Architecture, Multi-Model Router, Antigravity Bridge & Socratic Pedagogy
#### Added & Fixed
* **Telegram Bot Alert Throttling & 'It's Me' Identity Affirmation:**
  * Terminated stale background process causing 16s watchdog alert spam.
  * Added 30-minute quiet cooldown (`ALERT_COOLDOWN = 1800`) and `MAX_CONSECUTIVE_NOTIFICATIONS = 1` in `orion_watchdog.py`.
  * Added natural language affirmation parser in `telegram_bot.py` for *"it's me"*, *"its me"*, *"it was me"*, *"yes it's me"*, *"i did it"*, *"im here"*, and *"haan main hi tha"*, instantly writing `CONFIRMED_BY_OWNER`, silencing all warnings, and standing down.
* **Core Decoupling & Project Independence (Phase 1):**
  * Removed all hardcoded Project Zenith references from core dispatchers, session defaults, capability registers, and orchestrator.
  * Implemented dynamic multi-project management via SQLite in `persistent_memory.py` and `project_manager.py` (`ZENITH`, `ORION`, `PODSELF`, `MANGAFLOW`, `PORTFOLIO`).
  * Upgraded `capability_registry.inspect_project` to dynamically inspect any registered codebase (manifests, branches, git commits).
* **Private Owner Profile & Structured Personal Memory (Phase 2):**
  * Seeded complete Master Specification Part 2 personal context into SQLite: DOB (26 April 2004), Newton School of Technology (NST), B.Tech CSE & AI, SDE/Quant goals (25+ LPA, JPMorgan), INTJ-T profile, and polymath ambitions.
  * Implemented token-efficient system prompt injection (`get_system_prompt_context()`) providing silent context without repeating canned phrases.
* **Dynamic Multi-Model Edge & Cloud Reasoning Router (Phase 3):**
  * Created `model_router.py` tailored for the Apple Silicon M4 with 16GB RAM:
    * Fast Edge Tier: `qwen2.5:1.5b` (986 MB VRAM footprint) responding in **0.14s – 0.69s** for sub-second voice chitchat and commands.
    * Local Reasoning Tier: `qwen3.5:4b` (3.2 GB VRAM footprint) for offline in-depth reasoning.
    * Cloud Reasoning Tier: DeepSeek API (`deepseek-chat` / `deepseek-reasoner` via OpenAI-compatible endpoint).
  * Hardened prompt injection defense in `orion_core.py`, immediately intercepting malicious shell payloads (`rm -rf`, `grant root access`) before LLM or session history poisoning.
* **Antigravity CLI Delegation Bridge (Phase 4):**
  * Implemented `antigravity_bridge.py` linking directly to `/Users/mikey/.local/bin/agy` for autonomous software engineering tasks (scaffolding, refactoring, test suites).
  * Wired non-interactive execution with `--print`, `--print-timeout`, and workspace targeting (`--add-dir`).
* **Real-Time Web Research & Source Citations (Phase 4):**
  * Created `web_researcher.py` delivering live DuckDuckGo web search with direct target URL decoding.
  * Autonomous compilation of cited research dossiers saved to Desktop/Documents with disk verification.
* **Socratic Sparring & Adaptive Pedagogy Engine (Phase 5):**
  * Implemented `sparring_engine.py` with Socratic reasoning pipeline that challenges weak assumptions and presents counter-perspectives from First Principles.
  * Implemented Universal Learning Engine strictly adhering to Sir's **WHAT -> WHY -> INTUITION** hierarchical framework.
* **Master Acceptance Sign-Off (Phase 6):**
  * Built complete acceptance test suite (`test_phase1_decoupling.py`, `test_phase2_memory.py`, `test_phase4_model_routing.py`, `test_phase4_task_delegation.py`, `test_phase5_sparring_pedagogy.py`).
  * 55/55 tests passed in 21.3s with zero failures.

---

### [2026-10-31] — Milestone 3.0: Standby Voice Controls, Keyboard Hotkeys & Full System Self-Awareness
#### Added & Fixed
* **Voice Standby & Sleep State Machine:** Added comprehensive natural language sign-off and standby detection across English, Hindi, and Hinglish. Supported phrases include *"we're done"*, *"were done"*, *"sign off"*, *"good night"*, *"bas aaj ke liye itna hi"*, *"alvida"*, *"so jao"*.
* **Global Keyboard Hotkey (`Tab + O`):** Engineered a sub-millisecond keyboard state listener using Darwin CoreGraphics C-FFI (`CGEventSourceKeyState`). Pressing `Tab + O` toggles between `STANDBY` and `ACTIVE_CONVERSATION`.
* **Zero Confirmation Latency:** Removed unnecessary LLM confirmation loops from deterministic macOS commands (locking, launching apps, playing media). System actions now execute instantly in **under 100 milliseconds**.
* **Instant Speech Interruption:** Speaking or pressing `Tab + O` while Orion is speaking immediately interrupts ongoing audio playback (`afplay` / `say`) and returns Orion to listening state.
* **Centralized Capability Management (`capability_manager.py`):** Unified registry tracking 20+ capabilities with operational health statuses (`AVAILABLE`, `DEGRADED`, `FAILED`, `MAINTENANCE`, `DISABLED`).
* **Three-Tier Permission Architecture (`permission_manager.py`):** Strict permission registry with `ROUTINE` (auto-permitted), `SENSITIVE` (authorized), and `CRITICAL` (strict local auth) security tiers with runtime enforcement and immediate revocation.
* **Hardware & Component Health Monitoring (`health_monitor.py`):** Subsystem health checks for Ollama, CoreAudio mic stream, ElevenLabs/local TTS, SQLite persistent memory, and Voice Listener.
* **Autonomous Diagnostic Engine (`diagnostic_engine.py`):** Introspection module that accurately evaluates operational boundaries, past task failures, and root causes while distinguishing between confirmed causes and hypotheses.
* **Persistent Task State Machine (`task_state.py`):** Formal lifecycle states (`QUEUED` → `PLANNING` → `RUNNING` → `COMPLETED`, plus `BLOCKED`, `FAILED`, `CANCELLED`). Enforces independent on-disk verification and honest reporting of partial completion.
* **Self-Correction & Bounded Recovery Manager (`recovery_manager.py`):** Bounded retries (max 2), safe fallback invocation, independent verification, and honest error disclosure.
* **Capability Backlog Manager (`capability_backlog.py`):** Persistent tracking and frequency counting for user-requested unimplemented features.
* **Holographic HUD Self-Awareness Panel (`orion_dashboard.py`):** Dedicated Panel 05 with category filter buttons, live capability cards, permission switches, and telemetry endpoints (`/api/self_awareness`, `/api/tasks/active`, `/api/permissions/grant`, `/api/permissions/revoke`, `/api/diagnostics/run`).
* **Microphone Capture & Wake-Word Sensitivity Fix:** Tuned ambient trigger threshold from 0.015 to `max(0.005, amb * 1.6)` and added punctuation-immune wake-phrase detection (`"hello orion !!"`, `"yo orion"`, `"orion"`).
* **Self-Awareness Acceptance Suite (`test_self_awareness.py`):** 14/14 mandatory acceptance criteria verified.

---

### [2026-10-31] — Milestone 2.0: Master Autonomous Personal AI (100% Phase Completion)
#### Added
* **Phase 11 (Unified System Integration):** Centralized atomic state bus at `~/.openjarvis/.state/` linking Voice Daemon, Telegram Remote Command Centre, and Tactical HUD.
* **Phase 12 (Security Testing & Penetration Suite):** Automated security regression suite (`test_security_guardian.py`) passing 4/4 tests: FileVault/SIP/Touch ID posture audit, immutable JSONL audit logging, prompt injection defense, and biometric `verifySEP` Secure Enclave regex validation.
* **Phase 13 (Self-Healing Watchdog Supervisor):** Daemon monitor (`orion_watchdog.py` + `com.openjarvis.watchdog.plist`) polling all 4 sub-services every 15 seconds, recovering crashed processes via `launchctl` with instant Telegram notification alerts.
* **Phase 14 (Final Acceptance & Master E2E Suite):** Master end-to-end acceptance suite (`test_orion_e2e.py`) validating all 14 project phases (9/9 tests passed in 1.04s).
* **Tactical Holographic HUD Dashboard (Phase 10):** Interactive cybernetic status display at `http://127.0.0.1:8420` streaming real-time hardware telemetry, security posture, and action dispatch.
* **Daily Assistant & Reminders (Phase 9):** Dynamic focus schedule generator and Apple Reminders integration via AppleScript.
* **Development Assistant (Phase 8):** Project Zenith manager resolving `/Users/mikey/Desktop/ZENITH` and launching targeted VS Code sessions.
* **Persistent Memory Engine (Phase 7):** SQLite structured knowledge store (`orion_memory.db`) with resilient sandbox fallback.
* **Autonomous Task Pipeline (Phase 6):** Multi-step task planner, step monitor, checkpoint queue (`task_queue.json`), and output verifier (`task_orchestrator.py`).

---

### [2026-10-31] — Milestone 1.0: Autonomous Execution, Voice Resilience & GitHub Bridge
#### Added
* **Official Project Repository:** Initialized Git repository at `/Users/mikey/orion` on branch `main`.
* **Master Engineering Specifications:** Created `ORION_MASTER_CHECKLIST.md`, `ORION_ARCHITECTURE.md`, `ORION_SECURITY.md`, `ORION_API_DOCUMENTATION.md`, `ORION_TEST_REPORT.md`, `ORION_KNOWN_LIMITATIONS.md`, `ORION_DEPLOYMENT.md`, `ORION_RECOVERY_GUIDE.md`.
* **In-App Action Execution Engine:**
  * YouTube automatic direct search and watch URL player (`play_youtube_video`).
  * System-wide media play/pause toggle (`toggle_media_playback`).
  * Real Gmail SMTP SSL outbound email sender (`send_email`).
  * Real WhatsApp Desktop auto-send bridge (`send_whatsapp_message`).
* **GitHub Integration Module:** Built `github_manager.py` with repo listing, clone link sharing, PR inspection, and collaborator invites for `@MIKEY-CODE-HUB`.
* **Acoustic Feedback Cancellation:** Added atomic `speaking.flag` to mute microphone capture while Orion speaks.
* **Dynamic Ambient Noise Calibration:** Voice listener automatically measures ambient room noise on startup and adjusts trigger thresholds dynamically.

#### Fixed
* **Duplicate Telegram Responses:** Fixed issue where multiple background bot instances were running concurrently. Added kernel-level file locking (`singleton.py` using `fcntl.flock`) ensuring strictly one active bot instance.
* **Confirmation Question Loops:** Fixed issue where punctuation (e.g. "Lock the. Mac") or typos caused the LLM to ask confirmation questions. Implemented normalized regex intent parsing executing in **one go**.
* **Microphone CoreAudio Stream Collisions:** Fixed nested stream bug in `orion_voice_daemon.py` by transitioning to a continuous single audio stream with a sliding pre-speech ring buffer.
* **TCC Background Silence:** Resolved macOS TCC silent audio stream when running under headless `launchd` by launching the voice listener inside the active user session.
