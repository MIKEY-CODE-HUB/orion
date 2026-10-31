# 📘 ORION OPERATOR MANUAL & SYSTEM COMPENDIUM
### Autonomous Personal AI Operating System — Apple Silicon M4 Edition

---

# 1. SYSTEM OVERVIEW & IDENTITY

**ORION** is a local-first, general-purpose Personal AI Operating System running on macOS Sequoia on Apple Silicon (M4, 16 GB Unified Memory).

ORION functions as a unified intelligence, execution, and security layer:
* **Voice & Conversational Intelligence:** Sub-second edge inference (<0.7s) with bilingual English and Hinglish multi-turn dialogue.
* **Autonomous Task Execution:** Decomposes complex directives into atomic steps, executes system APIs, and verifies on-disk artifacts.
* **Hardware-Grounded Security Guardian:** Cryptographic inspection of Touch ID vs password unlocks in the Apple Secure Enclave (SEP) paired with instant 2-way Telegram authorization.
* **Developer Workspaces:** Autonomous project inspection, Git telemetry, and delegation to the Google Antigravity CLI (`agy`).
* **Socratic Sparring & Pedagogy:** Intellectual sparring partner that challenges weak assumptions and explains complex concepts strictly via **WHAT -> WHY -> INTUITION**.

---

# 2. LOCAL FILESYSTEM ARCHITECTURE & STORAGE LOCATIONS

ORION is organized into two primary directory trees on your Mac:
1. **Source Code & Git Repository:** [`/Users/mikey/orion/`](file:///Users/mikey/orion)
2. **Production Runtime & State Environment:** [`/Users/mikey/.openjarvis/`](file:///Users/mikey/.openjarvis)

### Complete Path Map:

| Purpose | Local Path on Your Mac | Description |
|---|---|---|
| **Git Repository** | `/Users/mikey/orion` | Master version-controlled repository on branch `main` |
| **Production Scripts** | `/Users/mikey/.openjarvis/scripts/` | Active live scripts executed by daemons and CLI |
| **Python Virtualenv** | `/Users/mikey/.openjarvis/.venv/` | Python 3.13 arm64 environment with all dependencies |
| **Master CLI Binary** | `/Users/mikey/.local/bin/orion` | Global terminal command utility (accessible anywhere in Terminal) |
| **Antigravity CLI** | `/Users/mikey/.local/bin/agy` | Google Antigravity CLI binary for agentic software engineering |
| **SQLite Memory DB** | `/Users/mikey/.openjarvis/.state/orion_memory.db` | Long-term relational database: facts, projects, tasks, activity |
| **Task Queue State** | `/Users/mikey/.openjarvis/.state/task_queue.json` | Persistent lifecycle state of all queued and completed tasks |
| **Active Session State** | `/Users/mikey/.openjarvis/.state/active_session.json` | Rolling 25-turn conversational history and active workspace context |
| **Capability Registry** | `/Users/mikey/.openjarvis/.state/capability_registry.json` | Live catalog of 20+ capabilities with health and failure logs |
| **Permission Registry**| `/Users/mikey/.openjarvis/.state/permission_registry.json`| 3-tier authorization matrix (`ROUTINE`, `SENSITIVE`, `CRITICAL`) |
| **Security Audit Log** | `/Users/mikey/.openjarvis/.state/security_audit.jsonl` | Immutable append-only log of security and authorization events |
| **Credential Vault** | `/Users/mikey/.openjarvis/.env` | Secure API keys (`chmod 600`), tokens, and configuration |
| **Audio Voice Cache** | `/Users/mikey/.openjarvis/voices/cache/` | MD5-hashed pre-rendered voice clips for <10ms instant playback |
| **Kernel Locks Directory** | `/Users/mikey/.openjarvis/.state/locks/` | Darwin `fcntl.flock` kernel lock files preventing duplicate daemons |
| **Watchdog Log** | `/Users/mikey/.openjarvis/.state/watchdog.log` | Self-healing supervisor and recovery activity log |
| **Telegram Bot Log** | `/Users/mikey/.openjarvis/.state/telegram.log` | Remote interaction, 2FA authorization, and incident log |
| **Voice Daemon Log** | `/Users/mikey/.openjarvis/.state/voice.log` | Real-time audio calibration, wake words, and STT transcripts |
| **macOS LaunchAgents**| `~/Library/LaunchAgents/com.openjarvis.*.plist` | launchd background supervisor service configurations |
| **Control Scripts** | `/Users/mikey/orion/scripts/` | One-touch shutdown (`stop_orion.sh`) & startup (`start_orion.sh`) |

---

# 3. COMPLETE CAPABILITIES CATALOG

### 1. Voice & Conversational Intelligence
* **Sub-Second Turnaround:** Metal GPU edge inference (`qwen2.5:1.5b`) yielding conversational responses in **0.14s – 0.69s**.
* **Bilingual English & Hinglish:** Natural comprehension of mixed English-Hindi sentences (e.g., *"Orion, aaj bohot thak gaya hoon"*, *"Pehle backend fix karna hai"*).
* **Multi-Turn Context:** Resolves contextual pronouns (*"its backend"*, *"open it"*, *"what about the previous one"*) based on active session context.
* **Acoustic Echo Cancellation:** Atomic self-deafen flag (`speaking.flag`) preventing microphone feedback loops while ORION speaks.
* **Pre-Speech Ring Buffer:** 1.2-second rolling audio buffer ensuring initial consonants are never cut off.

### 2. Multi-Model Intelligence & Edge Routing
* **Fast Edge Tier:** Local `qwen2.5:1.5b` (986 MB VRAM footprint) for immediate conversational responses and routine commands.
* **Local Reasoning Tier:** Local `qwen3.5:4b` (3.2 GB VRAM footprint) for offline systems reasoning.
* **Cloud Reasoning Tier:** DeepSeek API (`deepseek-chat` / `deepseek-reasoner` via OpenAI-compatible endpoint) for deep mathematical, architectural, and multi-step reasoning.
* **Prompt Injection Defense:** Intercepts and rejects destructive shell payloads (`rm -rf`, `grant root access`) before reaching LLM inference or polluting memory.

### 3. Independent Security Guardian
* **SEP Forensic Classification:** Real-time inspection of macOS unified logging (`coreauthd`) to detect whether your Mac was unlocked via **Touch ID** biometric authentication or **Account Password**.
* **Telegram 2-Way Authorization:** If unlocked via password, immediately dispatches an interactive 2-factor Telegram challenge with inline `YES` / `NO` buttons.
* **Fail-Safe Auto-Lock:** If no response is received within 60 seconds, or if you tap `NO` (or text *"not me"*), the Mac display is instantly forced to sleep and locked.
* **Affirmative Alert Silencing:** Replying *"it's me"*, *"it was me"*, *"i did it"*, or *"haan main hi tha"* immediately silences all warnings and stands down.

### 4. Autonomous Task Orchestration
* **Multi-Step Execution Pipeline:** Formal lifecycle transitions (`QUEUED` → `PLANNING` → `RUNNING` → `VERIFYING` → `COMPLETED`).
* **On-Disk Artifact Verification:** Tasks are strictly never marked `COMPLETED` unless the generated file exists and satisfies byte-size thresholds.
* **Antigravity CLI Delegation Bridge:** Delegates software engineering, code scaffolding, and refactoring to Google Antigravity CLI (`/Users/mikey/.local/bin/agy`).
* **Live Web Research & Source Citations:** Scrapes live search results via DuckDuckGo, decodes direct URLs, and generates structured dossiers saved to Desktop/Documents with verified citations.

### 5. Multi-Project Development Assistant
* **Project Independence:** Manages unlimited workspaces dynamically through SQLite (`persistent_memory.py`). Pre-registered: `ZENITH`, `ORION`, `PODSELF`, `MANGAFLOW`, `PORTFOLIO`.
* **Workspace Inspector:** Reads Git branches, recent commit logs, primary module structures, and dependency manifests (`package.json`, `pyproject.toml`, `Cargo.toml`).
* **Automated Launch:** Launches targeted Visual Studio Code sessions directly into the project directory.

### 6. Intellectual Sparring & Pedagogy
* **Socratic Sparring:** Identifies implicit assumptions and provides respectful, incisive counter-perspectives from First Principles.
* **Universal Learning Engine:** Explains any concept strictly through the 3-tier hierarchy:
  1. **WHAT:** Conceptual definition.
  2. **WHY:** The fundamental problem it solves and why naive alternatives fail.
  3. **INTUITION:** Vivid mental model and physical analogy before code or formulas.

### 7. Filesystem & Daily Productivity
* **Downloads Organizer:** Categorizes files into structured folders, identifies exact duplicates using SHA-256 hashes, and maintains a full JSON undo manifest.
* **YouTube Direct Video Player:** Resolves direct watch URLs and launches playback without browser search friction.
* **Real Gmail Dispatch:** Outbound SSL SMTP client sending emails via `sa.krishna264@gmail.com`.
* **WhatsApp Desktop Bridge:** Focuses and populates chats via URI scheme and automated keystrokes.
* **GitHub Integration:** Inspects repositories, pull requests, and contributor invites for `@MIKEY-CODE-HUB`.
* **Daily Accomplishments:** Aggregates Git commits, generated research files, and security events for the calendar day.

### 8. Holographic HUD Dashboard
* Cybernetic dark HUD interface running on `http://127.0.0.1:8420`.
* Real-time hardware telemetry (Apple M4 CPU %, RAM %, APFS Free Disk, Battery).
* Live capability status matrix, active task queues, and permission switches.

---

# 4. OPERATIONAL COMMAND REFERENCE

### A. Keyboard Hotkey Controls
| Key Combination | Action | Resulting State |
|---|---|---|
| **`Tab + O`** (when in Standby) | Wake ORION | Enters `ACTIVE_CONVERSATION`. Speaks dynamic time-based greeting. |
| **`Tab + O`** (when Active) | Sleep / Standby | Enters `STANDBY`. Immediately interrupts ongoing speech. |

---

### B. Terminal CLI Commands (`orion`)
Accessible from any terminal window on your Mac:
```bash
# Wake ORION into active conversational listening
orion on
orion wake
orion "sign on"

# Put ORION into silent standby mode
orion off
orion sleep
orion "sign off"

# Toggle between active listening and standby
orion toggle
orion

# View live system state, active project, and recent turns
orion status
```

---

### C. Voice Commands (Spoken to Microphone)

#### 1. Waking & Sleeping:
* *"Hello Orion"* / *"Yo Orion"* / *"Orion"* -> Wakes ORION into continuous conversation.
* *"We're done"* / *"Sign off"* / *"Stand down"* / *"Go to sleep"* / *"Quiet"* -> Transitions to silent standby.
* *"Bas aaj ke liye itna hi"* / *"So jao"* / *"Bas karo"* -> Hinglish standby commands.

#### 2. Casual & Intellectual Conversation:
* *"Pretty tiring day"* -> Conversational continuity inquiring about your day or college.
* *"Orion, aaj kaafi kaam pending hai"* -> Asks you to prioritize the most critical task in Hinglish.
* *"Challenge this: Microservices are always better than monoliths"* -> Evaluates trade-offs and attacks weak assumptions.
* *"Explain backtesting in quantitative finance"* -> Explains strictly via WHAT -> WHY -> INTUITION.

#### 3. Development & Workspace Commands:
* *"Open Zenith"* / *"Launch Podself"* / *"Work on MangaFlow"* -> Opens project workspace in VS Code.
* *"Check its backend"* / *"Inspect workspace status"* -> Summarizes active branch, commits, and dependencies.
* *"Git status"* / *"Recent commits"* -> Displays repository git telemetry.

#### 4. Research & Knowledge:
* *"Research the latest AI agent developments, prepare a report, and save on my desktop"* -> Gathers live web sources, writes markdown dossier with citations, verifies size, and opens on screen.
* *"Search web for distributed consensus protocols"* -> Extracts live titles and direct URLs.

#### 5. Mac System Control:
* *"Lock my Mac"* / *"Lock screen"* / *"Display sleep"* -> Instantly secures screen and sleeps displays.
* *"Play Interstellar theme on YouTube"* -> Direct video playback.
* *"Pause music"* / *"Resume"* -> Toggles media playback.
* *"What is my battery level?"* -> Reports battery charge percentage and charging state.
* *"Remind me to submit the assignment at 5pm"* -> Creates native Apple Reminder.
* *"Organize my Downloads folder"* -> Categorizes files and removes duplicates.

---

### D. Telegram Remote Commands
Dispatched from your authorized Telegram chat with `@orion_core_bot`:
* **/status** -> Returns live Mac telemetry (CPU, RAM, Free APFS Disk, Battery, Active Project).
* **/lock** -> Instantly locks the Mac screen remotely.
* **/stop** -> Aborts all active autonomous tasks and silences speech.
* **"It's me"** / **"It was me"** / **"I did it"** -> Confirms owner identity and silences all security warnings.
* **"Not me"** / **"Lock now"** -> Immediately locks the Mac and puts displays to sleep.
* **Sending photos, files, or documents** -> Automatically downloaded into `~/Downloads/`.
* **"Download <URL>"** -> Downloads remote file directly to `~/Downloads/`.

---

### E. Tactical HUD Web Endpoints (`http://127.0.0.1:8420`)
* `GET /` -> Cybernetic holographic HUD interface.
* `GET /api/telemetry` -> Real-time CPU, RAM, Disk, Battery telemetry JSON.
* `GET /api/self_awareness` -> Full capability status, permission matrix, and diagnostic report.
* `GET /api/tasks/active` -> Current task queue state and step checkpoints.
* `POST /api/action` -> Dispatches commands (`{"action": "lock"}`).
* `POST /api/permissions/grant` -> Authorizes permission scope (`{"scope": "macos.screen_lock"}`).
* `POST /api/permissions/revoke` -> Revokes permission scope immediately.

---

# 5. HOW TO TURN ORION OFF PERMANENTLY

If you want to completely stop ORION and ensure nothing runs in the background:

### Option A: Using the One-Touch Script (Recommended)
Open Terminal and run:
```bash
/Users/mikey/orion/scripts/stop_orion.sh
```

### Option B: Manual Command-Line Shutdown
Run these two commands in Terminal:
```bash
# 1. Unload launchd LaunchAgents so macOS does not automatically restart services
launchctl unload ~/Library/LaunchAgents/com.openjarvis.*.plist

# 2. Terminate all running ORION background processes
pkill -f "orion_voice_daemon|telegram_bot|orion_watchdog|orion_dashboard|security_guardian"
```

### Verification that ORION is 100% Offline:
Run:
```bash
ps aux | grep -E "orion|openjarvis" | grep -v grep
```
If the command produces no output, all ORION subsystems are completely offline.

---

# 6. HOW TO TURN ORION BACK ON (RESTARTING)

When you are ready to use ORION again:

### Option A: Using the One-Touch Script (Recommended)
Open Terminal and run:
```bash
/Users/mikey/orion/scripts/start_orion.sh
```

### Option B: Manual Service Startup
Run the following in Terminal:
```bash
# 1. Reload the launchd supervisors
launchctl load ~/Library/LaunchAgents/com.openjarvis.*.plist

# 2. Launch the Voice Daemon & Hotkey Listener (in your active terminal session)
/Users/mikey/.openjarvis/.venv/bin/python -u /Users/mikey/.openjarvis/scripts/orion_voice_daemon.py
```

### Instant Readiness Check:
1. Press **`Tab + O`** on your keyboard — ORION will greet you immediately.
2. Say *"Hello Orion"* — ORION will wake and answer.
3. Open `http://127.0.0.1:8420` in Safari/Chrome to confirm the Holographic HUD is online.
4. Run regression verification:
   ```bash
   /Users/mikey/.openjarvis/.venv/bin/python -m unittest discover -s /Users/mikey/orion/tests -p "test_*.py"
   ```
   (All 55 tests will pass).

---

# 7. EMERGENCY CONTROLS & TROUBLESHOOTING

| Symptom | Cause | Solution |
|---|---|---|
| **Voice listener not responding** | Process was put to standby | Press **`Tab + O`** or run `orion on` in Terminal |
| **Telegram bot repeats an alert** | Identity unconfirmed | Reply *"it's me"* in the Telegram chat to silence it |
| **Microphone returns silence** | macOS TCC privacy restriction | Run `orion_voice_daemon.py` inside an active Terminal window |
| **Ollama model offline** | Ollama server stopped | Run `ollama serve` or check `ollama list` |
| **Want to silence speech instantly** | Audio playing aloud | Press **`Tab + O`** or say *"Sign off"* |
