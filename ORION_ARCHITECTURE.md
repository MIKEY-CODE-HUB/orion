# ORION SYSTEM ARCHITECTURE
**Project Name:** ORION (Autonomous Personal AI Operating System)  
**Target Hardware:** Apple Silicon M4 (arm64), 16 GB Unified Memory  
**Host OS:** macOS Sequoia 15.7.4  

---

## 1. Architectural Overview

ORION is engineered around five strictly decoupled architectural layers. If the higher-level Intelligence or Interface engine restarts or experiences an issue, the lower-level **Execution Engine** and **Independent Security Guardian** remain completely operational.

```mermaid
graph TD
    subgraph Layer_D [Layer D: Interface Engine]
        V_IN["Voice In (Mic Stream + Pre-buffer)"]
        V_OUT["Voice Out (ElevenLabs TTS + afplay)"]
        TG["Telegram Remote Command Centre"]
        WAKE["Wake Watcher (Lid/Sleep Sensor)"]
    end

    subgraph Layer_A [Layer A: Intelligence Engine]
        NLP["Intent Parser & Normalizer"]
        LLM_FAST["Local Brain: Qwen3.5 4B (Fast Dispatch)"]
        LLM_DEEP["Research Brain: Qwen3.5 9B (Deep Synthesis)"]
        PLAN["Autonomous Task Planner"]
    end

    subgraph Layer_C [Layer C: Independent Security Guardian]
        AUTH_MON["Unlock & Auth Monitor (TouchID vs Password)"]
        PERM["Central Permission Gate"]
        INCIDENT["Incident Response & Auto-Lock"]
        AUDIT["Immutable Security Audit Log"]
    end

    subgraph Layer_B [Layer B: Execution Engine]
        SYS_CTL["macOS System Control (pmset, osascript)"]
        APP_CTL["Application Orchestrator (open, kill)"]
        MEDIA["YouTube & Media Player"]
        MAIL["Gmail SMTP/IMAP Engine"]
        WA["WhatsApp Desktop Bridge"]
        GH["GitHub Manager (PyGithub)"]
        FS["Filesystem Manager (~/Downloads, ~/Documents)"]
    end

    subgraph Layer_E [Layer E: Persistent Memory & Background Services]
        LAUNCHD["macOS launchd Daemon Supervisor"]
        LOCKS["Kernel File Lock System (fcntl.flock)"]
        MEM["Markdown & SQLite Memory Stores"]
        ENV["Encrypted Credential Vault (.env chmod 600)"]
    end

    V_IN --> NLP
    TG --> NLP
    WAKE --> V_OUT
    NLP --> PERM
    PERM -->|Authorized| PLAN
    PERM -->|Denied| INCIDENT
    PLAN --> LLM_FAST
    PLAN --> LLM_DEEP
    PLAN --> SYS_CTL
    PLAN --> APP_CTL
    PLAN --> MEDIA
    PLAN --> MAIL
    PLAN --> WA
    PLAN --> GH
    PLAN --> FS
    AUTH_MON --> INCIDENT
    INCIDENT --> TG
    INCIDENT --> SYS_CTL
    LAUNCHD --> Layer_C
    LAUNCHD --> Layer_D
    LOCKS --> Layer_D
```

---

## 2. Layer Specifications

### Layer A: Intelligence Engine
* **Local Inference:** Ollama server running locally on Apple Silicon Metal GPU (`localhost:11434`).
* **Fast Decision Model:** `qwen3.5:4b` (latency < 400ms, sub-second responses for voice and casual instructions).
* **Deep Research Model:** `qwen3.5:9b` (multi-step technical dossiers, complex code generation, analytical synthesis).
* **Intent Dispatcher:** Punctuation-agnostic normalization pipeline executing commands in **one go**.

### Layer B: Execution Engine
* **Native System Controls:** Direct execution via `/usr/bin/pmset`, CoreAudio, and Darwin APIs.
* **In-App Automation:**
  * **YouTube:** Algorithmic direct watch URL resolution with automatic browser execution.
  * **Gmail:** Secure SMTP SSL (`smtp.gmail.com:465`) and IMAP SSL (`imap.gmail.com:993`).
  * **WhatsApp:** URI scheme dispatch (`whatsapp://send`) paired with simulated return keystroke.
  * **GitHub:** PyGithub API integration binding `@MIKEY-CODE-HUB`.
  * **Documents:** Structured Markdown reports saved to `~/Documents` and opened natively.

### Layer C: Independent Security Guardian
* **Complete Independence:** Runs as a separate OS process isolated from LLM memory.
* **Authentication Watcher:** Monitors screen unlock notifications (`com.apple.screenIsUnlocked`).
* **Classification Engine:** Inspects unified authentication logs to distinguish **Touch ID** biometric authentication from **Account Password** manual entries.
* **Out-of-Band Notification:** Dispatches instant 2-way verification prompts to Sir's authenticated Telegram account with a 60-second response window.
* **Emergency Lockdown:** If unconfirmed or rejected, immediately triggers display sleep and locks the Mac.

### Layer D: Interface Engine
* **Voice Processing:**
  * Continuous single-stream CoreAudio capture via `sounddevice`.
  * Real-time ambient noise calibration on initialization.
  * 1.2s pre-speech ring buffer to prevent word truncation.
  * Acoustic echo suppression (self-deafen) during audio synthesis.
* **Voice Synthesis:** ElevenLabs neural multilingual v2 engine (`voice_id: JBFqnCBsd6RMkjVDRZzb` - George, calm British butler).
* **Remote Telegram Interface:** Long-polling outbound HTTPS client (zero open listening ports on the Mac).

### Layer E: Persistent Memory & Background Services
* **Supervision:** Managed by macOS `launchd` via User LaunchAgents (`~/Library/LaunchAgents/com.openjarvis.*.plist`).
* **Process Concurrency:** Protected by kernel-level non-blocking file locks (`fcntl.flock`).
* **Credential Vault:** Restricted 0600 environment file with zero plain-text leakage.
* **Long-Term Memory:** User persona (`SOUL.md`, `USER.md`, `MEMORY.md`).

---

## 3. Self-Awareness & Capability Management Subsystem

The Self-Awareness subsystem provides runtime introspection, execution tracking, and authorization verification across the entire operating system:

```mermaid
graph LR
    CAP_REG["Capability Registry (20+ Ops)"] --> PERM_MGR["Permission Manager (3-Tier Auth)"]
    PERM_MGR --> HEALTH_MON["Health Monitor (5s TTL Cache)"]
    HEALTH_MON --> DIAG_ENG["Self-Diagnostics Engine"]
    DIAG_ENG --> RECOV_MGR["Bounded Recovery Manager"]
    RECOV_MGR --> TASK_OBS["Task Lifecycle Observer"]
```

### Core Components
1. **Capability Registry (`capability_manager.py`):** Central catalog of all operations maintaining explicit states (`AVAILABLE`, `DEGRADED`, `UNAVAILABLE`, `NOT_IMPLEMENTED`, `PERMISSION_REQUIRED`, `CONFIGURATION_REQUIRED`, `DISABLED`).
2. **Permission Manager (`permission_manager.py`):** Enforces 3 distinct tiers (`ROUTINE`, `SENSITIVE`, `CRITICAL`), scope expirations, and immediate runtime revocation.
3. **Health Monitor (`health_monitor.py`):** Lightweight cached probes evaluating Ollama, CoreAudio input, ElevenLabs/say TTS, SQLite database, and voice listener lock status.
4. **Diagnostic Engine (`diagnostic_engine.py`):** Deep introspection distinguishing `CONFIRMED_CAUSE` from `HYPOTHESIS`, redacting secrets, and answering conversational status questions.
5. **Task Lifecycle Observer (`task_state.py` & `task_orchestrator.py`):** Tracks state transitions (`QUEUED` → `PLANNING` → `AWAITING_APPROVAL` → `RUNNING` → `VERIFYING` → `COMPLETED`), requiring independent on-disk verification before declaring success.
6. **Recovery Manager (`recovery_manager.py`):** Implements bounded recovery (max 2 retries) with safe fallbacks and independent verification.
7. **Capability Backlog (`capability_backlog.py`):** Persistently logs user requests for unbuilt features with request counts and notes.

---

## 4. Master Specification Upgrade Architecture (Phases 1 – 5)

### 4.1 Dynamic Project Independence (Part 21 Rule)
* **Decoupled Architecture:** Removed all hardcoded personal project assumptions (e.g. Zenith) from core routing.
* **Dynamic SQLite Registry:** Workspaces are registered in `persistent_memory.py` (`projects` table).
* **Multi-Project Workspace Inspector:** Dynamically inspects git branch, commits, module layout, and package manifests for `ZENITH`, `ORION`, `PODSELF`, `MANGAFLOW`, `PORTFOLIO`, or any new project workspace.

### 4.2 Private Owner Profile & Structured Memory Store (Part 2)
* **Categorized Facts Schema:** Identity, Career Targets (25+ LPA, JPMorgan), Pedagogy, and Communication preferences stored in SQLite memory.
* **Token-Efficient Prompt Injection:** `get_system_prompt_context()` injects personal context into LLMs without blowing context windows or repeating canned phrases.

### 4.3 Multi-Model Edge & Cloud Reasoning Router (`model_router.py`)
* **Hardware Optimized for M4 Mac (16GB RAM):**
  * Fast Edge Tier: `qwen2.5:1.5b` (986 MB VRAM footprint, ~0.15s – 0.69s latency for sub-second voice chitchat).
  * Local Reasoning Tier: `qwen3.5:4b` (3.2 GB VRAM footprint, offline architecture analysis).
  * Cloud Reasoning Tier: DeepSeek API (`deepseek-chat` / `deepseek-reasoner` via OpenAI-compatible endpoint).
* **Graceful Degradation:** Automatic failover between cloud, local models, and rule-based fallbacks.

### 4.4 Antigravity CLI Delegation Bridge (`antigravity_bridge.py`)
* **Agentic Software Engineering:** Delegates complex code scaffolding, refactoring, and test generation to Google Antigravity CLI (`/Users/mikey/.local/bin/agy`).
* **Non-Interactive Execution:** Runs with `--print`, `--print-timeout`, and `--dangerously-skip-permissions` with workspace scoping via `--add-dir`.

### 4.5 Real-Time Web Research & Citation Engine (`web_researcher.py`)
* **Live Search with Citations:** Real-time web search extracting clean source URLs, titles, and snippets via resilient HTTP client.
* **Verified Research Publishing:** Generates structured dossiers saved to Desktop/Documents with primary source citations and disk size verification.

### 4.6 Socratic Sparring & Adaptive Pedagogy (`sparring_engine.py`)
* **Socratic Reasoning Pipeline:** Respectfully challenges weak assumptions, identifies implicit premises, and provides counterexamples from First Principles.
* **Universal Learning Framework:** Strictly explains technical and scientific topics adhering to Sir's **WHAT -> WHY -> INTUITION** hierarchy.
