# ORION DISASTER RECOVERY & INCIDENT PLAYBOOK

This document outlines emergency procedures, service crashes, and fail-safe recovery steps for Sir.

---

## 1. Emergency Stop & Process Termination
If Orion ever executes an unwanted action or loops:
```bash
# Terminate all Orion daemons immediately:
pkill -9 -f "telegram_bot.py"
pkill -9 -f "orion_voice_daemon.py"
pkill -9 -f "wake_watcher"

# Clear all file locks:
rm -f ~/.openjarvis/.state/locks/*.lock
```

---

## 2. Full Service Reset & Clean Restart
To restore Orion after unexpected macOS crashes or network disconnections:
```bash
~/.openjarvis/scripts/start_orion.sh
```
Verify running processes:
```bash
ps aux | grep -E "telegram_bot|orion_voice|wake_watcher"
```
Expect exactly three processes:
1. `telegram_bot.py`
2. `orion_voice_daemon.py`
3. `wake_watcher`

---

## 3. CoreAudio / Microphone Diagnostic
If Orion does not hear voice commands:
1. Check live ambient noise calibration:
   ```bash
   cat ~/.openjarvis/.state/voice.log | tail -n 15
   ```
   Ensure `Ambient` is non-zero (e.g. `0.010` to `0.025`). If it is `0.00000`, macOS TCC has blocked background mic access.
2. Grant microphone permissions:
   * Open **System Settings** → **Privacy & Security** → **Microphone**.
   * Toggle **Terminal** and **Python** to **ON**.
3. Run the interactive listener:
   ```bash
   ~/.openjarvis/.venv/bin/python ~/.openjarvis/scripts/orion_voice_daemon.py
   ```

---

## 4. Telegram Connection Reset
If Telegram bot ceases responding:
1. Check `~/.openjarvis/.state/telegram.log` for polling timeouts or token errors.
2. Unload and reload the LaunchAgent:
   ```bash
   launchctl unload ~/Library/LaunchAgents/com.openjarvis.telegram.plist
   launchctl load ~/Library/LaunchAgents/com.openjarvis.telegram.plist
   ```
