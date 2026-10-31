#!/usr/bin/env bash
mkdir -p ~/.openjarvis/.state ~/.openjarvis/.state/locks

# 1. Start Ollama if not running
if ! pgrep -f "ollama serve" > /dev/null; then
    nohup /Users/mikey/.local/bin/ollama serve < /dev/null > ~/.openjarvis/.state/ollama.log 2>&1 &
fi

# 2. Reload and start services cleanly via Launchctl (no duplicates)
launchctl unload ~/Library/LaunchAgents/com.openjarvis.telegram.plist 2>/dev/null || true
launchctl unload ~/Library/LaunchAgents/com.openjarvis.guardian.plist 2>/dev/null || true
launchctl unload ~/Library/LaunchAgents/com.openjarvis.dashboard.plist 2>/dev/null || true

launchctl load ~/Library/LaunchAgents/com.openjarvis.telegram.plist
launchctl load ~/Library/LaunchAgents/com.openjarvis.guardian.plist
launchctl load ~/Library/LaunchAgents/com.openjarvis.dashboard.plist

# 3. Start Voice Daemon in active user session context for macOS TCC mic access
pkill -9 -f "orion_voice_daemon.py" 2>/dev/null || true
nohup /Users/mikey/.openjarvis/.venv/bin/python -u /Users/mikey/.openjarvis/scripts/orion_voice_daemon.py > ~/.openjarvis/.state/voice.log 2>&1 &

echo "Orion system daemons initialized cleanly."
