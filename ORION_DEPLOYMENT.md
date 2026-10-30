# ORION DEPLOYMENT & OPERATION GUIDE

**System Target:** macOS Sequoia 15.7.4 (Apple Silicon M4)  
**Location:** `/Users/mikey/orion` and `~/.openjarvis`

---

## 1. Quick Launch
To start or restart all Orion background services:
```bash
~/.openjarvis/scripts/start_orion.sh
```

To run the voice assistant interactively with live visual telemetry:
```bash
~/.openjarvis/.venv/bin/python ~/.openjarvis/scripts/orion_voice_daemon.py
```

---

## 2. Directory Structure

```
/Users/mikey/orion/               <- Master Git Repository & Documentation
├── ORION_MASTER_CHECKLIST.md     <- Live tracking of all 14 development phases
├── ORION_ARCHITECTURE.md         <- 5-layer decoupled system architecture
├── ORION_SECURITY.md             <- Threat model, permissions, incident response
├── ORION_API_DOCUMENTATION.md    <- Internal Python & Telegram command APIs
├── ORION_TEST_REPORT.md          <- Verified test runs & benchmarks
├── ORION_CHANGELOG.md            <- Chronological build history
├── ORION_KNOWN_LIMITATIONS.md    <- macOS platform boundaries & workarounds
├── ORION_DEPLOYMENT.md           <- Deployment & operations manual
└── ORION_RECOVERY_GUIDE.md       <- Incident recovery & crash procedures

~/.openjarvis/                    <- Active Runtime & Engine Directory
├── .env                          <- Restricted credentials vault (chmod 600)
├── .state/                       <- Runtime state, PID locks, logs
│   ├── locks/                    <- Kernel flock single-instance locks
│   ├── telegram.log              <- Remote command centre logs
│   ├── voice.log                 <- Ambient listener logs
│   └── wake.log                  <- Lid open & sleep detector logs
├── scripts/
│   ├── orion_core.py             <- Master normalized intent engine
│   ├── orion_voice_daemon.py     <- Continuous single-stream listener
│   ├── telegram_bot.py           <- Single-instance Telegram command daemon
│   ├── github_manager.py         <- GitHub API integration
│   ├── voice_biometrics.py       <- Pitch frequency analysis engine
│   ├── enroll_voice.py           <- Sir voice calibration utility
│   ├── wake_watcher              <- Native Swift sleep/wake binary
│   └── start_orion.sh            <- Clean process supervisor
└── voices/
    ├── cache/                    <- Pre-cached instant response audio
    └── wake_greeting.mp3         <- ElevenLabs wake greeting
```

---

## 3. LaunchAgent Supervision

All Orion services are registered with macOS `launchd`:
* `com.openjarvis.telegram` (`~/Library/LaunchAgents/com.openjarvis.telegram.plist`)
* `com.openjarvis.wake` (`~/Library/LaunchAgents/com.openjarvis.wake.plist`)

To stop services:
```bash
launchctl unload ~/Library/LaunchAgents/com.openjarvis.*.plist
```
