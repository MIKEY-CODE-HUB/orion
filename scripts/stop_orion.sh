#!/bin/bash
# ORION Emergency & Clean Shutdown Script
# Permanently stops all background daemons and unloads launchd supervisors

echo "🛑 Initiating ORION Complete Shutdown..."

# 1. Unload launchd LaunchAgents so macOS does not automatically restart them
echo "• Unloading macOS launchd LaunchAgents..."
for plist in ~/Library/LaunchAgents/com.openjarvis.*.plist; do
    if [ -f "$plist" ]; then
        launchctl unload "$plist" 2>/dev/null
    fi
done

# 2. Terminate background processes
echo "• Terminating active ORION background daemons..."
pkill -f "orion_voice_daemon" 2>/dev/null
pkill -f "telegram_bot" 2>/dev/null
pkill -f "orion_watchdog" 2>/dev/null
pkill -f "orion_dashboard" 2>/dev/null
pkill -f "security_guardian" 2>/dev/null

sleep 1

# 3. Clean runtime lock files
echo "• Clearing runtime lock flags..."
rm -f ~/.openjarvis/.state/speaking.flag 2>/dev/null
rm -f ~/.openjarvis/.state/locks/*.lock 2>/dev/null

echo "✅ ORION has been completely shut down. All services are offline."
