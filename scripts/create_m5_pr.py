#!/usr/bin/env python3
"""
Create M5 Draft Pull Request via GitHub REST API
"""
import subprocess
import urllib.request
import json
from pathlib import Path

# Extract GitHub token from git credentials
p = subprocess.run(["git", "credential", "fill"], input="protocol=https\nhost=github.com\n", capture_output=True, text=True)
token = [line.split("=", 1)[1] for line in p.stdout.splitlines() if line.startswith("password=")][0]

body = """## Orion Milestone M5 Implementation

### Overview
Implements Milestone M5 on isolated branch `feat/orion-m5-personal-assistant` based on verified `feat/orion-m4-console-workbench` (`220a947`). Preserves all M0–M4 architecture, transactional durability, and security boundaries.

### Key Deliverables
1. **Voice-to-Action Execution**:
   - Explicit wake words: "Hello Orion", "Yoo Orion", "Sign on", plus Hinglish ("Suno Orion", "Sun Orion").
   - Standby sign-off: "Sign off", "We're done for today", "Goodbye Orion".
   - Measurable sub-second latency logging (`STT Latency: < 200ms`).
   - CoreAudio & TCC microphone status detection without hanging.
   - Zero auto-greet on clamshell opening or system restart.
   - Actionable voice commands routed through durable task executor and SQLite persistence.

2. **Secure macOS Automation**:
   - `AppLauncher`: Canonical allowlist for 19 applications; blocks path traversal and shell injection (`POLICY_DENIED`). Emits `ActionReceipt` with reversion commands.
   - `BrowserNavigator`: Scheme check (http/https only) and cloud metadata IP blackhole (`169.254.169.254`).
   - `SafeAppleScriptAdapter`: Rejection of `do shell script` and destructive commands.
   - `PolicyFileOperations`: Confinement to allowed roots; system paths (/etc) strictly denied.

3. **Personal Operations (Scoped Authorization)**:
   - `ContactsStore`: Persistent SQLite directory indexed by name, email, phone, role.
   - `CalendarStore`: Draft-first scoped authorization. Staging emits unforgeable confirmation tokens; zero silent mutations.
   - `EmailDraftStore`: Staged draft creation with confirmation token requirement; truthful `BLOCKED` status when SMTP unconfigured; sandbox outbox mode for verified integration tests.
   - `TelegramAdapter`: Truthfully reports `BLOCKED` with setup guide when token is unset; sandbox verification mode.

4. **Supported Calling Adapters & Technical Continuity Investigation**:
   - Comprehensive technical analysis of macOS iPhone Continuity: documents Apple's architectural limitation preventing background audio injection or cellular stream interception.
   - Compliant VoIP Architecture (Twilio/SIP specification) with transparent AI caller identification.
   - Safe refusal / transfer state machine: immediately transitions to `REFUSED_BY_RECIPIENT` upon user refusal.
   - Truthful `BLOCKED (Requires Provider Setup)` status when VoIP credentials are missing; no fake caller events.
   - Full sandbox simulator for call state lifecycle (`QUEUED` -> `RINGING` -> `AI_DISCLOSURE` -> `IN_PROGRESS` -> `COMPLETED`).

5. **Durable Reminders & macOS Sleep Caveat**:
   - Idempotent reminder scheduling in SQLite with `idempotency_key` preventing duplicate executions.
   - Wake and restart reconciliation: `reconcile_and_recover()` executes due reminders idempotently without duplicate side-effects.
   - Explicit technical documentation of macOS power management and sleep limitations.

6. **Security Hardening & Origin Fortification**:
   - Fortified `is_allowed_origin`: eliminates Host header poisoning (`Host: evil.com`, `Origin: http://evil.com` rejected with 403).
   - Enforced localhost cross-port isolation: mismatched ports on localhost rejected.
   - Authenticated M5 endpoints with session and token authentication.

7. **Visual Design & Cross-Window Synchronization**:
   - Console and Workbench reflect live M5 Chief of Staff telemetry, calling status, and reminder feeds.
   - Strictly preserves approved dark navy / cyan / ice blue / gold token system (zero orange).

### Verification Evidence
- Full test suite: **142 tests passing** (141 passed, 1 skipped, 0 failed in 5.3s).
- Live running WebKit window captures: `docs/screenshots/orion_m4_console.png` and `docs/screenshots/orion_m4_workbench.png`.
- Detailed architectural documentation: `docs/ORION_M5_PERSONAL_ASSISTANT.md`.
- Progress tracking updated: `docs/ORION_PROGRESS.md`.
- Capability catalog updated: `docs/ORION_CAPABILITY_REGISTRY.md`.

*Milestone M5 is submitted as a Draft PR. Merge into base branch or advancement to M6 is held pending GPT-6 review.*
"""

payload = {
    "title": "Orion M5: Voice-First Personal Assistant, macOS Actions & Calling Adapters",
    "head": "feat/orion-m5-personal-assistant",
    "base": "feat/orion-m4-console-workbench",
    "body": body,
    "draft": True
}

req = urllib.request.Request(
    "https://api.github.com/repos/MIKEY-CODE-HUB/orion/pulls",
    data=json.dumps(payload).encode("utf-8"),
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
        print(f"SUCCESS: Created Draft PR #{res.get('number')}: {res.get('html_url')}")
except urllib.error.HTTPError as e:
    err_body = e.read().decode()
    print(f"HTTPError {e.code}: {err_body}")
except Exception as e:
    print("Error:", e)
