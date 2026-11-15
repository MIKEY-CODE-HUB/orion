#!/usr/bin/env bash
# =============================================================================
# ORION M4: Launch Operator Console & Strategic Workbench
# Ensures backend uvicorn service is active on localhost:8420,
# then launches the native macOS dual-window application.
# =============================================================================
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ORION_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
VENV_PY="/Users/mikey/.openjarvis/.venv/bin/python"

echo "[ORION M4] Checking backend status on http://127.0.0.1:8420..."
if ! lsof -i :8420 > /dev/null 2>&1; then
    echo "[ORION M4] Starting backend uvicorn service..."
    nohup "$VENV_PY" -u "$ORION_ROOT/src/orion_dashboard.py" > ~/.openjarvis/.state/dashboard_m4.log 2>&1 &
    sleep 2
fi

echo "[ORION M4] Backend active. Launching Native macOS Desktop Application..."
"$ORION_ROOT/bin/orion-desktop" "$@"
