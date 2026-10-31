# ORION KNOWN LIMITATIONS & MITIGATIONS

**System Target:** macOS Sequoia 15.7.4 (Apple Silicon M4)  
**Last Updated:** October 31, 2026

---

### 1. macOS TCC Background Microphone Access
* **Limitation:** In macOS Sequoia, processes launched directly by `launchd` without an active user terminal/app bundle context are fed silent zero-audio buffers by CoreAudio due to Apple's TCC privacy sandbox.
* **Impact:** Running `orion_voice_daemon.py` directly under headless `launchd` causes the microphone to hear silence.
* **Mitigation:** The voice assistant daemon is launched within the authenticated user's GUI session context (via terminal login script or user session wrapper), granting full hardware microphone access.

---

### 2. Touch ID vs Password Telemetry Log Latency
* **Limitation:** macOS unified logging (`log show`) can occasionally buffer log events by 500ms–1500ms before flushing to disk on low-power battery states.
* **Impact:** Immediate inspection of `coreauthd` right at the millisecond of unlock may experience a slight log arrival delay.
* **Mitigation:** The Security Guardian employs a 2.0-second asynchronous evaluation window following `com.apple.screenIsUnlocked` before finalizing classification as a password unlock.

---

### 3. WhatsApp Desktop Keystroke Automation
* **Limitation:** WhatsApp on macOS does not have an official native API for auto-sending messages without user interaction.
* **Mitigation:** Orion uses the official URI scheme (`whatsapp://send?phone=...&text=...`) to focus the target chat and automatically simulate the Return keystroke (`key code 36`) via AppleScript with a 1.2s focus buffer. Accessibility permission must be toggled ON for Terminal/Python.

---

### 4. Telegram Bot API File Download Limit
* **Limitation:** Standard Telegram Bot API limits direct file downloads via `api.telegram.org` to 20 MB per file.
* **Mitigation:** Files under 20 MB download instantly to `~/Downloads`. For files exceeding 20 MB, Orion instructs Sir to share the direct web/cloud URL so Orion can stream it using `httpx` with unlimited file size.

---

### 5. ElevenLabs TTS API Quotas
* **Limitation:** Cloud-based ElevenLabs synthesis consumes monthly character allowances.
* **Mitigation:** Orion maintains an aggressive on-disk MP3 audio cache (`~/.openjarvis/voices/cache/`). Routine phrases ("Yes, Sir?", "Locking your Mac now, Sir.", greetings, acknowledgements) are synthesized once and played with 0ms synthesis latency and zero character consumption.

---

### 6. Spotify Playlist Modification & External Web APIs
* **Limitation:** Only local media key simulation (play, pause, skip) and application launching are supported for Spotify. Custom playlist track manipulation requires OAuth2 user library tokens not currently provisioned.
* **Mitigation:** Orion honestly declines playlist modifications, explains current playback limits, and logs requests into `capability_backlog.json`.

---

### 7. Subshell CoreAudio Isolation & Voice Trigger Sensitivity
* **Limitation:** When subshells run inside restricted sandboxes, CoreAudio returns zero amplitude (`RMS: 0.0`). Furthermore, hardcoding a high fixed trigger threshold (such as 0.015) can cause normal conversational voice to be missed.
* **Mitigation:** Ambient acoustic calibration now clamps between 0.005 and 0.025 with clear console warnings if CoreAudio returns pure silence, ensuring sensitive detection of wake phrases while filtering room hum. Runs via active user session outside sandbox isolation.
