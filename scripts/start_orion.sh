#!/bin/bash
# ORION Master Startup Script
# Re-activates all background daemons, launchd supervisors, and verifies operational state

echo "⚡ Starting ORION Autonomous Personal AI Operating System..."

PYTHON="/Users/mikey/.openjarvis/.venv/bin/python"
SCRIPTS_DIR="/Users/mikey/.openjarvis/scripts"
STATE_DIR="/Users/mikey/.openjarvis/.state"
mkdir -p "$STATE_DIR/locks"

# 1. Start Dashboard in background
echo "• Launching Holographic HUD Dashboard (Port 8420)..."
nohup "$PYTHON" -u "$SCRIPTS_DIR/orion_dashboard.py" > "$STATE_DIR/dashboard.log" 2>&1 &

# 2. Start Telegram Remote Command Centre
echo "• Launching Telegram Remote Command Centre..."
nohup "$PYTHON" -u "$SCRIPTS_DIR/telegram_bot.py" > "$STATE_DIR/telegram.log" 2>&1 &

# 3. Start Self-Healing Watchdog Supervisor
echo "• Launching Self-Healing Watchdog Supervisor..."
nohup "$PYTHON" -u "$SCRIPTS_DIR/orion_watchdog.py" > "$STATE_DIR/watchdog.log" 2>&1 &

# 4. Reload launchd supervisors
echo "• Reloading launchd supervisors..."
for plist in ~/Library/LaunchAgents/com.openjarvis.*.plist; do
    if [ -f "$plist" ]; then
        launchctl load "$plist" 2>/dev/null
    fi
done

# 5. Start Voice Daemon with Hotkey Listener
echo "• Launching Voice Daemon & Tab+O Hotkey Listener..."
nohup "$PYTHON" -u "$SCRIPTS_DIR/orion_voice_daemon.py" > "$STATE_DIR/voice.log" 2>&1 &

sleep 2
echo "✅ All ORION services launched. Telemetry available at http://127.0.0.1:8420"
echo "• Voice & Hotkey: Press Tab + O or say 'Hello Orion' to speak."
echo "• Telegram: Ready for remote interaction."
