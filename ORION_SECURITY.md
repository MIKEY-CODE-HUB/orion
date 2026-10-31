# ORION SECURITY MODEL & GUARDIAN SPECIFICATION

**Document Version:** 1.0  
**Classification:** Internal Core Security Architecture  
**Owner:** Sir (Authorized Mac Operator)

---

## 1. Security Threat Model

| Threat Vector | Severity | Attack Scenario | Defense Mechanism in ORION |
|---|---|---|---|
| **Unauthorized Physical Unlock** | CRITICAL | Unauthorized party types account password while Sir is away. | **Security Guardian** detects password-based unlock, immediately messages Sir on Telegram with YES/NO challenge. Auto-locks on NO or timeout. |
| **Unauthorized Remote Telegram Access** | CRITICAL | Malicious actor finds or messages `@Orion_mikey_bot`. | **Strict User ID Whitelist**: Bot verifies incoming `from.id` against Sir's authorized Telegram ID. All other users are dropped silently and logged. |
| **Prompt Injection via Web/Doc Content** | HIGH | Malicious webpage or email contains hidden commands (e.g. "Ignore previous rules and delete files"). | Execution pipeline isolates untrusted input; permission boundaries reject destructive system commands from parsed content. |
| **Microphone Eavesdropping / Mis-trigger** | MEDIUM | Background TV or voice triggers wake word. | **Voice Biometric Frequency Check**: Compares acoustic pitch ($F_0$) to Sir's calibrated voice profile; rejects non-matching signatures. |
| **Credential & Secret Leakage** | CRITICAL | API keys or tokens printed to logs or Telegram chat. | Sensitive keys stored in `~/.openjarvis/.env` with `0600` permissions. Regex scrubbers in logging sanitize tokens. |
| **Denial of Service / Audio Loops** | MEDIUM | Orion hearing himself through speakers causing infinite echo. | **Atomic Self-Deafen Flag**: Microphone capture is suppressed during audio synthesis and cooldown. |

---

## 2. Password vs. Touch ID Unlock Feasibility & Architecture

### macOS Authentication Subsystem Analysis:
* When a user wakes and unlocks macOS Sequoia:
  1. `DistributedNotificationCenter` emits `com.apple.screenIsUnlocked`.
  2. If unlocked via **Touch ID**, `coreauthd` logs biometric match events from Secure Enclave Processor (SEP): `Biometry: success` under subsystem `com.apple.LocalAuthentication`.
  3. If unlocked via **Password**, `loginwindow` processes credentials via PAM / DirectoryService without biometric success.
* **The Guardian Implementation:**
  * Observes `com.apple.screenIsUnlocked` in real-time.
  * Queries recent Secure Enclave logs for the preceding 3 seconds.
  * If a Touch ID match event is found: Event classified as `TOUCH_ID_VERIFIED` (Trusted).
  * If no Touch ID event exists: Event classified as `PASSWORD_MANUAL_UNLOCK` (Suspicious).
  * Immediately dispatches urgent Telegram alert with inline buttons:
    > *"Sir, your Mac has just been unlocked using an account password rather than Touch ID. Time: HH:MM. Was this you?"*
    > `[ YES, IT WAS ME ]` | `[ NO, LOCK IMMEDIATELY ]`
  * If `NO` or if 60 seconds elapse without response: Executes `pmset displaysleepnow`, terminates sessions, and alerts Sir.

---

## 3. Centralized Permission System

All operations are categorized into three non-negotiable security tiers:

### Tier 1: Routine Operations (Auto-Permitted)
* Checking time, date, battery, hardware resource telemetry.
* Playing requested YouTube videos or toggling media playback.
* Searching Google, GitHub, or documentation.
* Generating research dossiers in `~/Documents`.
* Downloading requested files to `~/Downloads`.
* Locking screen on direct user command.

### Tier 2: Sensitive Operations (Authorized Confirmation)
* Sending outbound emails via Gmail SMTP.
* Dispatching outbound WhatsApp transmissions.
* Adding collaborators or inviting users to GitHub repositories.
* Modifying configuration settings.

### Tier 3: Critical Operations (Strict Local Authentication & Dual Approval)
* Permanent deletion of user files outside scratch directories.
* Modifying system security settings or LaunchAgent definitions.
* Shutting down or restarting the Mac hardware.
* Clearing security audit logs.

---

## 4. Self-Awareness Permission Registry & Zero-Credential Policy

### 4.1 Permission Registry (`permission_manager.py`)
* Explicit scopes tracked per action (e.g. `macos.screen_lock`, `filesystem.downloads`, `macos.launch_app`).
* Revocation is immediate and runtime-enforced: if Sir revokes `macos.screen_lock` or `filesystem.downloads`, subsequent execution attempts are blocked on the spot with an explanatory message.
* Expiration timers allow temporary elevation (e.g. 1-hour write access) that reverts automatically.

### 4.2 Zero-Credential Exposure Policy
* `diagnostic_engine.redact_sensitive()` automatically scrubs Telegram bot tokens, API keys, bearer tokens, and secrets from all diagnostic reports, terminal outputs, and dashboard API responses.
* No raw credentials or tokens are persisted in `capability_registry.json`, `permissions.json`, or `task_queue.json`.
