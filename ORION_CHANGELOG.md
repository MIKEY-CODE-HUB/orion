# ORION SYSTEM CHANGELOG

All notable milestones and architectural changes to Project Orion are documented in this file.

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
