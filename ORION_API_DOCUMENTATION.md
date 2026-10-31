# ORION API & INTERFACE DOCUMENTATION

**Target Audience:** Engineering, Maintenance & System Integration  
**Version:** 1.0

---

## 1. Intent Dispatcher API (`orion_core.py`)

### `handle_command(text: str) -> str`
Main entry point for all natural language and structured instructions from both Voice and Telegram interfaces.

* **Parameters:** `text` — Raw user utterance or message string.
* **Processing:**
  1. Strips all punctuation and special characters (`[^\w\s@\.\:\-]`).
  2. Collapses whitespace and transforms to lowercase.
  3. Evaluates normalized string against deterministic action matrix.
  4. Dispatches to system tools in **one go** (no confirmation loops).
  5. Falls back to `ask_orion(text, model="qwen3.5:4b")` with strict decisive assistant prompt.
* **Returns:** String confirmation or LLM reply.

---

## 2. In-App Execution Modules

### `play_youtube_video(query: str) -> str`
Resolves direct YouTube watch URL without web scraping overhead and opens in default browser.
* **Returns:** `"Playing '<query>' on YouTube now, Sir."`

### `send_email(to_address: str, subject: str, body: str) -> str`
Directly connects to `smtp.gmail.com:465` with SSL using Sir's app credentials and dispatches MIME message.

### `send_whatsapp_message(target: str, message: str) -> str`
Formats URI scheme (`whatsapp://send?phone=...&text=...`), opens chat window, and simulates Return keystroke.

### `create_research_document(topic: str) -> str`
Prompts `qwen3.5:9b` for a 7-section technical report, saves to `~/Documents/<Topic>_Research.md`, and triggers `/usr/bin/open`.

---

## 3. GitHub Manager API (`github_manager.py`)

* `get_notifications() -> str`: Fetches unread notifications for `@MIKEY-CODE-HUB`.
* `list_pull_requests(repo_name=None) -> str`: Queries open PRs and reviewers.
* `share_repository(repo_name: str) -> str`: Returns formatted markdown with web URL, clone URL, stars, and forks.
* `add_contributor(repo_name: str, username: str, permission="push") -> str`: Invites collaborator to repository.
* `list_repositories() -> str`: Summarizes top active repositories.

---

## 4. Remote Telegram Commands (`@Orion_mikey_bot`)

| Command / Trigger | Action Executed |
|---|---|
| `Lock mac` / `Closse the mac` | Locks screen and sleeps display immediately |
| `Play [song/video] on youtube` | Resolves YouTube video and starts playback |
| `Pause video` / `Resume video` | Toggles media play/pause |
| `Send email to [email] saying [msg]` | Dispatches real email from Gmail SMTP |
| `Send [msg] to [phone] on whatsapp` | Dispatches WhatsApp message |
| `Show my github repos` | Lists GitHub repositories |
| `Share repo [name]` | Generates shareable GitHub links |
| `Prepare research doc on [topic]` | Writes deep research report in `~/Documents` |
| File / Doc / Photo / Video upload | Automatically downloads to `~/Downloads/` |
| `download <url>` | Streams web file to `~/Downloads/` |

---

## 5. Self-Awareness & Dashboard REST API (`http://127.0.0.1:8420`)

### `GET /api/self_awareness`
Returns the complete self-awareness matrix:
* `capabilities`: Status count and catalog grouped by category.
* `permissions`: Granted and revoked scopes with security tiers.
* `health`: Component probes (Ollama, CoreAudio, TTS, SQLite, Voice Listener).
* `tasks`: Last 10 recorded tasks with step execution status.
* `backlog`: User-requested unbuilt features.
* `diagnostics`: System health, root-cause analysis, and recommended remediation.

### `GET /api/tasks/active`
Returns all tasks currently in `QUEUED` or `RUNNING` status.

### `POST /api/permissions/grant`
Grants or extends authorization for a scope.
* **Payload:** `{"scope": "filesystem.downloads", "tier": "SENSITIVE", "duration_seconds": 3600}`

### `POST /api/permissions/revoke`
Immediately revokes authorization for a scope.
* **Payload:** `{"scope": "macos.screen_lock"}`

### `POST /api/diagnostics/run`
Triggers on-demand system diagnostic inspection and returns the full diagnostic report.
