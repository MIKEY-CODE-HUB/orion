#!/usr/bin/env python3
"""
ORION Futuristic Holographic Dashboard
JARVIS-inspired real-time telemetry, security monitoring & system controls.
Runs on localhost:8420.
"""
import os
import sys
import time
import json
import shutil
import subprocess
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
import hmac
import ipaddress

import secrets
import asyncio
import time
import urllib.parse
from typing import Annotated, Set, Dict, Any, List, Literal, Optional
from fastapi import Depends, FastAPI, Query, Request, Response, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from starlette.concurrency import run_in_threadpool
import psutil

# Add scripts directory to path
sys.path.insert(0, str(Path(__file__).parent))
from singleton import ensure_single_instance
import orion_core
import security_audit
import downloads_organizer
import project_manager
import persistent_memory
import capability_manager
import permission_manager
import health_monitor
import diagnostic_engine
import task_orchestrator
import capability_backlog
from orion_m4_templates import CONSOLE_HTML, WORKBENCH_HTML
from durable_task_store import durable_task_store, OwnedTaskNotFound, TaskRequestConflict
from filesystem_policy import filesystem_policy
import orion_session
import antigravity_bridge
import personal_assistant
import engineering_org
import business_operations
import capability_expansion
import language_intelligence
import ml_experimentation
import brain_simulation_engine
from assistant_service import DocumentNotFound, MAX_QUERY, MAX_UPLOAD, configured_assistant_service
from assistant_memory import AssistantRecordNotFound, MAX_MEMORY_VALUE, MAX_MESSAGE
from assistant_requests import AssistantInput, AssistantTaskInput, ResearchInput
from telegram_state import configured_telegram_state
from orion_session import AssistantSession

TOKEN_FILE = Path.home() / ".openjarvis/.state/dashboard_token"
if not TOKEN_FILE.exists():
    TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    TOKEN_FILE.write_text(secrets.token_hex(24), encoding="utf-8")
DASHBOARD_TOKEN = TOKEN_FILE.read_text(encoding="utf-8").strip()

# Ephemeral session store and single-use ticket store
SESSION_STORE: Dict[str, float] = {}  # session_token -> expiry_timestamp
SESSION_METADATA: Dict[str, Dict[str, Any]] = {}  # session_token -> {"principal_id": ..., "created_at": ...}
SESSION_TTL = 43200  # 12 hours
TICKET_STORE: Dict[str, float] = {}   # ticket -> expiry_timestamp

def create_session(principal_id: Optional[str] = None) -> str:
    """Creates a new ephemeral authenticated session bound to a server-side principal."""
    token = secrets.token_hex(32)
    now = time.time()
    SESSION_STORE[token] = now + SESSION_TTL
    SESSION_METADATA[token] = {
        "principal_id": principal_id or "default_principal",
        "created_at": now
    }
    return token

def validate_session(token: str) -> bool:
    """Validates if a session token is active and unexpired."""
    if not token:
        return False
    exp = SESSION_STORE.get(token)
    if not exp:
        return False
    if time.time() > exp:
        SESSION_STORE.pop(token, None)
        SESSION_METADATA.pop(token, None)
        return False
    return True

def revoke_session(token: str):
    """Revokes a session token on logout."""
    SESSION_STORE.pop(token, None)
    SESSION_METADATA.pop(token, None)

def get_session_principal(token: str) -> Optional[str]:
    """Retrieves the bound principal ID for an active session."""
    if validate_session(token):
        meta = SESSION_METADATA.get(token)
        if meta and "principal_id" in meta:
            return meta["principal_id"]
    return None

# Principal credential registry (Issue #26 P0.1 Anti-Spoofing Defense)
PRINCIPAL_CREDENTIALS: Dict[str, str] = {
    "default_principal": DASHBOARD_TOKEN,
}
PRINCIPAL_METADATA: Dict[str, Dict[str, Any]] = {
    "default_principal": {"role": "OWNER", "registered_at": time.time()}
}

def register_principal_credential(principal_id: str, credential_secret: str, role: str = "OWNER") -> None:
    """Registers or updates a distinct credential secret for a tenant principal."""
    if not principal_id or not credential_secret:
        raise ValueError("principal_id and credential_secret must be non-empty strings")
    PRINCIPAL_CREDENTIALS[str(principal_id).strip()] = str(credential_secret).strip()
    PRINCIPAL_METADATA[str(principal_id).strip()] = {"role": str(role).strip(), "registered_at": time.time()}

def clear_principal_credentials() -> None:
    """Resets principal credentials back to default_principal only (for tests)."""
    PRINCIPAL_CREDENTIALS.clear()
    PRINCIPAL_CREDENTIALS["default_principal"] = DASHBOARD_TOKEN
    PRINCIPAL_METADATA.clear()
    PRINCIPAL_METADATA["default_principal"] = {"role": "OWNER", "registered_at": time.time()}

def authenticate_principal_credential(credential_secret: str, claimed_principal_id: Optional[str] = None) -> Optional[str]:
    """
    Independently authenticates a credential secret against registered principals using constant-time comparison.
    If claimed_principal_id is passed, ensures the authenticated credential strictly matches it.
    Returns authenticated principal_id, or None if invalid.
    Raises PermissionError if credential belongs to a different principal than claimed_principal_id.
    """
    if not credential_secret:
        return None

    matched_principal = None
    for pid, secret in list(PRINCIPAL_CREDENTIALS.items()):
        if hmac.compare_digest(str(secret), str(credential_secret)):
            matched_principal = pid
            break

    if not matched_principal:
        return None

    if claimed_principal_id and claimed_principal_id.strip():
        clean_claimed = claimed_principal_id.strip()
        if clean_claimed != matched_principal:
            raise PermissionError(
                f"PRINCIPAL_SPOOFING_REJECTED: Supplied credential belongs to '{matched_principal}', "
                f"cannot assume claimed identity '{clean_claimed}'."
            )

    return matched_principal

def create_ticket() -> str:
    """Creates a single-use ticket for WebSocket authentication."""
    ticket = secrets.token_hex(24)
    TICKET_STORE[ticket] = time.time() + 30.0  # 30s validity
    return ticket

def consume_ticket(ticket: str) -> bool:
    """Consumes a single-use ticket for WebSocket connection."""
    if not ticket:
        return False
    exp = TICKET_STORE.pop(ticket, None)
    if not exp:
        return False
    return time.time() <= exp

def check_dashboard_auth(request: Request) -> bool:
    """
    Validate session cookie, X-Orion-Token header, or Bearer Authorization header.
    Strictly forbids query parameter tokens to prevent URL exposure in logs/history.
    """
    if "token" in request.query_params:
        return False

    cookie_token = request.cookies.get("orion_session")
    if cookie_token and validate_session(cookie_token):
        return True

    header_token = request.headers.get("X-Orion-Token")
    if header_token:
        try:
            if authenticate_principal_credential(header_token):
                return True
        except PermissionError:
            return False

    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.startswith("Bearer "):
        token_val = auth_header.split(" ", 1)[1].strip()
        try:
            if authenticate_principal_credential(token_val):
                return True
        except PermissionError:
            return False

    return False

is_authenticated = check_dashboard_auth

@asynccontextmanager
async def dashboard_lifespan(app):
    worker = asyncio.create_task(assistant_service().supervisor.run())
    try:
        yield
    finally:
        worker.cancel()
        await asyncio.gather(worker, return_exceptions=True)


app = FastAPI(title="ORION HUD Command Centre", lifespan=dashboard_lifespan)

ALLOWED_ORIGIN_HOSTS = {"127.0.0.1", "localhost", "::1", "[::1]", "testserver"}

def is_allowed_origin(origin: Optional[str], host_header: Optional[str] = None) -> bool:
    """
    Validates if an Origin or Referer header belongs to an authorized localhost origin.
    Fortified against Host-header poisoning, null origins, and cross-port injection.
    """
    if not origin:
        return True  # Absent for direct CLI/tools/tests
    if origin.lower() == "null":
        return False  # Untrusted or sandboxed origin

    try:
        parsed = urllib.parse.urlparse(origin)
        hostname = parsed.hostname
        if not hostname:
            return False

        # Hostname MUST be strictly within allowed local hosts
        clean_host = hostname.lower().strip("[]")
        allowed_clean = {"127.0.0.1", "localhost", "::1", "testserver"}
        if clean_host not in allowed_clean:
            return False

        # If Host header is present, verify Host header itself is an authorized localhost host
        if host_header:
            parts = host_header.split(":")
            expected_host = parts[0].strip().lower().strip("[]")
            if expected_host not in allowed_clean:
                return False
            # If both Host header and Origin specify an explicit port, they must match
            if len(parts) > 1 and parsed.port is not None:
                expected_port = parts[1].strip()
                if expected_port and str(parsed.port) != str(expected_port):
                    return False

        return True
    except Exception:
        return False

def validate_request_origin(request: Request) -> bool:
    """
    CSRF & Origin Isolation Defense:
    Verifies that state-changing requests or cookie-authenticated requests originate
    from an authorized localhost origin.
    """
    # 1. Check Sec-Fetch-Site (modern browsers)
    sec_fetch_site = request.headers.get("sec-fetch-site")
    if sec_fetch_site and sec_fetch_site.lower() == "cross-site":
        return False

    # 2. Check Origin header
    origin = request.headers.get("origin")
    host = request.headers.get("host")
    if origin is not None:
        if not is_allowed_origin(origin, host):
            return False

    # 3. Check Referer header if Origin is not present
    referer = request.headers.get("referer")
    if referer is not None and origin is None:
        if not is_allowed_origin(referer, host):
            return False

    return True

@app.middleware("http")
async def security_and_origin_middleware(request: Request, call_next):
    """
    Global security middleware enforcing:
    1. Rejection of bearer tokens in query parameters (?token=...)
    2. Origin verification on any request providing an Origin header
    3. CSRF defense on all state-changing methods (POST, PUT, DELETE, PATCH)
    """
    # Strictly forbid query parameter tokens
    if "token" in request.query_params:
        return JSONResponse({"error": "Query parameter tokens are strictly forbidden."}, status_code=401)

    # Origin verification
    origin = request.headers.get("origin")
    host = request.headers.get("host")
    if origin is not None and not is_allowed_origin(origin, host):
        return JSONResponse({"error": "Forbidden: Untrusted or cross-origin request rejected."}, status_code=403)

    # State-changing method CSRF validation
    if request.method in ("POST", "PUT", "DELETE", "PATCH"):
        if not validate_request_origin(request):
            return JSONResponse({"error": "Forbidden: CSRF / Cross-Site origin validation failed."}, status_code=403)

    response = await call_next(request)
    if request.url.path.startswith("/api/m10/"):
        response.headers["Cache-Control"] = "no-store"
    return response

HTML_DASHBOARD = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>ORION // Tactical Command Centre</title>
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link href="https://fonts.googleapis.com/css2?family=Share+Tech+Mono&family=Orbitron:wght@500;700;900&display=swap" rel="stylesheet">
    <style>
        :root {
            --bg-color: #060913;
            --panel-bg: rgba(10, 20, 38, 0.7);
            --panel-border: rgba(0, 240, 255, 0.25);
            --cyan-glow: #00f0ff;
            --blue-glow: #0077ff;
            --gold-glow: #ffb800;
            --red-glow: #ff3366;
            --green-glow: #00ffaa;
            --text-main: #d0e8ff;
            --text-dim: #5c7c9e;
        }

        * {
            box-sizing: border-box;
            margin: 0;
            padding: 0;
        }

        body {
            background-color: var(--bg-color);
            background-image: 
                radial-gradient(circle at 50% 15%, rgba(0, 119, 255, 0.12) 0%, transparent 60%),
                linear-gradient(rgba(0, 240, 255, 0.03) 1px, transparent 1px),
                linear-gradient(90deg, rgba(0, 240, 255, 0.03) 1px, transparent 1px);
            background-size: 100% 100%, 30px 30px, 30px 30px;
            color: var(--text-main);
            font-family: 'Share Tech Mono', monospace;
            min-height: 100vh;
            padding: 24px;
            overflow-x: hidden;
        }

        /* Scanline Overlay */
        body::after {
            content: " ";
            display: block;
            position: fixed;
            top: 0; left: 0; bottom: 0; right: 0;
            background: linear-gradient(rgba(18, 16, 16, 0) 50%, rgba(0, 0, 0, 0.25) 50%), linear-gradient(90deg, rgba(255, 0, 0, 0.03), rgba(0, 255, 0, 0.01), rgba(0, 0, 255, 0.03));
            z-index: 100;
            background-size: 100% 3px, 6px 100%;
            pointer-events: none;
        }

        .header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            border-bottom: 1px solid var(--panel-border);
            padding-bottom: 16px;
            margin-bottom: 24px;
            position: relative;
        }

        .logo-area {
            display: flex;
            align-items: center;
            gap: 16px;
        }

        .arc-core {
            width: 44px;
            height: 44px;
            border-radius: 50%;
            border: 2px solid var(--cyan-glow);
            box-shadow: 0 0 15px var(--cyan-glow), inset 0 0 12px var(--cyan-glow);
            animation: pulse 3s infinite alternate ease-in-out;
            display: flex;
            align-items: center;
            justify-content: center;
        }

        .arc-inner {
            width: 18px;
            height: 18px;
            border-radius: 50%;
            background: var(--cyan-glow);
            box-shadow: 0 0 10px var(--cyan-glow);
        }

        @keyframes pulse {
            0% { transform: scale(0.95); opacity: 0.8; }
            100% { transform: scale(1.05); opacity: 1; }
        }

        h1 {
            font-family: 'Orbitron', sans-serif;
            font-size: 24px;
            letter-spacing: 3px;
            color: #fff;
            text-shadow: 0 0 12px var(--cyan-glow);
        }

        .status-badge {
            display: inline-flex;
            align-items: center;
            gap: 8px;
            background: rgba(0, 255, 170, 0.1);
            border: 1px solid var(--green-glow);
            color: var(--green-glow);
            padding: 6px 14px;
            border-radius: 20px;
            font-size: 13px;
            text-shadow: 0 0 8px var(--green-glow);
        }

        .dot-blink {
            width: 8px;
            height: 8px;
            background: var(--green-glow);
            border-radius: 50%;
            animation: blink 1.2s infinite;
        }

        @keyframes blink {
            0%, 100% { opacity: 1; }
            50% { opacity: 0.2; }
        }

        .grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
            gap: 20px;
            margin-bottom: 24px;
        }

        .panel {
            background: var(--panel-bg);
            border: 1px solid var(--panel-border);
            border-radius: 6px;
            padding: 20px;
            backdrop-filter: blur(8px);
            position: relative;
            box-shadow: 0 4px 20px rgba(0, 0, 0, 0.4);
        }

        .panel-header {
            display: flex;
            justify-content: space-between;
            border-bottom: 1px solid rgba(0, 240, 255, 0.15);
            padding-bottom: 10px;
            margin-bottom: 14px;
            font-family: 'Orbitron', sans-serif;
            font-size: 14px;
            letter-spacing: 1.5px;
            color: var(--cyan-glow);
        }

        .metric-row {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin: 10px 0;
            font-size: 14px;
        }

        .progress-bar {
            width: 100%;
            height: 6px;
            background: rgba(255, 255, 255, 0.08);
            border-radius: 3px;
            overflow: hidden;
            margin: 6px 0 14px 0;
        }

        .progress-fill {
            height: 100%;
            background: linear-gradient(90deg, var(--blue-glow), var(--cyan-glow));
            box-shadow: 0 0 8px var(--cyan-glow);
            transition: width 0.5s ease;
        }

        .btn-group {
            display: grid;
            grid-template-columns: 1fr 1fr;
            gap: 12px;
            margin-top: 14px;
        }

        button {
            background: rgba(0, 240, 255, 0.08);
            border: 1px solid var(--cyan-glow);
            color: var(--cyan-glow);
            padding: 10px 14px;
            font-family: 'Orbitron', sans-serif;
            font-size: 12px;
            letter-spacing: 1px;
            border-radius: 4px;
            cursor: pointer;
            transition: all 0.2s ease;
            text-transform: uppercase;
        }

        button:hover {
            background: var(--cyan-glow);
            color: #000;
            box-shadow: 0 0 15px var(--cyan-glow);
        }

        button.btn-danger {
            border-color: var(--red-glow);
            color: var(--red-glow);
            background: rgba(255, 51, 102, 0.08);
        }

        button.btn-danger:hover {
            background: var(--red-glow);
            color: #fff;
            box-shadow: 0 0 15px var(--red-glow);
        }

        .terminal-box {
            background: #030509;
            border: 1px solid rgba(0, 240, 255, 0.15);
            padding: 12px;
            border-radius: 4px;
            height: 180px;
            overflow-y: auto;
            font-size: 12px;
            line-height: 1.6;
        }

        .log-entry {
            margin-bottom: 4px;
            word-break: break-word;
        }

        .log-time { color: var(--text-dim); margin-right: 8px; }
        .log-info { color: var(--green-glow); }
        .log-warn { color: var(--gold-glow); }
        .log-crit { color: var(--red-glow); font-weight: bold; }

        .command-bar {
            display: flex;
            gap: 12px;
            margin-top: 12px;
        }

        input[type="text"] {
            flex: 1;
            background: rgba(0, 0, 0, 0.6);
            border: 1px solid var(--panel-border);
            padding: 10px 14px;
            color: #fff;
            font-family: 'Share Tech Mono', monospace;
            border-radius: 4px;
            font-size: 14px;
            outline: none;
        }

        input[type="text"]:focus {
            border-color: var(--cyan-glow);
            box-shadow: 0 0 10px rgba(0, 240, 255, 0.3);
        }
    </style>
</head>
<body>

    <div class="header">
        <div class="logo-area">
            <div class="arc-core"><div class="arc-inner"></div></div>
            <div>
                <h1>ORION // SYSTEM HUD</h1>
                <div style="font-size: 12px; color: var(--text-dim);">APPLE M4 PRO • MAC16,1 • SEQUOIA 15.7.4</div>
            </div>
        </div>
        <div style="text-align: right;">
            <div class="status-badge"><span class="dot-blink"></span>ALL SYSTEMS OPERATIONAL</div>
            <div id="live-clock" style="margin-top: 6px; font-size: 13px; color: var(--text-dim);">--:--:--</div>
        </div>
    </div>

    <div class="grid">
        <!-- 1. System Telemetry -->
        <div class="panel">
            <div class="panel-header"><span>01 // SYSTEM TELEMETRY</span><span id="cpu-num">0%</span></div>
            <div class="metric-row"><span>CPU LOAD (M4 10-CORE)</span><span id="cpu-val">--%</span></div>
            <div class="progress-bar"><div class="progress-fill" id="cpu-bar" style="width: 0%;"></div></div>
            
            <div class="metric-row"><span>UNIFIED MEMORY (16 GB)</span><span id="ram-val">--%</span></div>
            <div class="progress-bar"><div class="progress-fill" id="ram-bar" style="width: 0%;"></div></div>

            <div class="metric-row"><span>APFS STORAGE CONTAINER</span><span id="disk-val">-- GB free</span></div>
            <div class="progress-bar"><div class="progress-fill" id="disk-bar" style="width: 0%;"></div></div>

            <div class="metric-row"><span>BATTERY STATUS</span><span id="batt-val">Checking...</span></div>
        </div>

        <!-- 2. Security Guardian -->
        <div class="panel">
            <div class="panel-header"><span>02 // SECURITY GUARDIAN</span><span style="color: var(--green-glow);">ACTIVE</span></div>
            <div class="metric-row"><span>FILEVAULT DISK ENCRYPTION</span><span id="sec-filevault" style="color: var(--green-glow);">--</span></div>
            <div class="metric-row"><span>TOUCH ID VERIFICATION</span><span id="sec-touchid" style="color: var(--green-glow);">--</span></div>
            <div class="metric-row"><span>SYSTEM INTEGRITY (SIP)</span><span id="sec-sip" style="color: var(--green-glow);">--</span></div>
            <div class="metric-row"><span>APPLICATION FIREWALL</span><span id="sec-firewall">--</span></div>
            <div class="metric-row"><span>LAST UNLOCK METHOD</span><span id="sec-lastunlock" style="color: var(--cyan-glow);">--</span></div>
            <div class="btn-group">
                <button onclick="sendCommand('lock mac')">🔒 Lock Screen</button>
                <button class="btn-danger" onclick="sendCommand('emergency stop')">🚨 Emergency Stop</button>
            </div>
        </div>

        <!-- 3. Projects & Workflows -->
        <div class="panel">
            <div class="panel-header"><span>03 // PROJECT WORKSPACES</span><span id="proj-active" style="color: var(--gold-glow);">DYNAMIC</span></div>
            <div class="metric-row"><span>REGISTERED WORKSPACES</span><span id="proj-count" style="color: var(--cyan-glow);">--</span></div>
            <div class="metric-row"><span>ACTIVE WORKSPACE</span><span id="proj-name">--</span></div>
            <div class="metric-row"><span>TECH STACK</span><span id="proj-tech">--</span></div>
            <div class="metric-row"><span>PATH</span><span id="proj-path" style="font-size: 11px;">--</span></div>
            <div class="btn-group">
                <button onclick="sendCommand('open active project in vs code')">💻 Launch Workspace</button>
                <button onclick="sendCommand('analyze my downloads')">📊 Audit Downloads</button>
            </div>
            <div class="btn-group">
                <button onclick="sendCommand('what did I accomplish today?')">🏆 Daily Summary</button>
                <button onclick="sendCommand('show my github repos')">🐙 GitHub Repos</button>
            </div>
        </div>
    </div>

    <!-- Live Execution & Telemetry Log -->
    <div class="panel">
        <div class="panel-header"><span>04 // ORION COMMAND & DISPATCH LOG</span><span id="daemon-count">4 DAEMONS LIVE</span></div>
        <div class="terminal-box" id="terminal-feed">
            <div class="log-entry"><span class="log-time">[INIT]</span><span class="log-info">Orion Tactical Command Centre established. M4 GPU inference online.</span></div>
            <div class="log-entry"><span class="log-time">[GUARDIAN]</span><span class="log-info">Biometric Touch ID classification active via coreauthd verifySEP.</span></div>
            <div class="log-entry"><span class="log-time">[REMOTE]</span><span class="log-info">Telegram Command Centre connected to @Orion_mikey_bot.</span></div>
        </div>
        <div class="command-bar">
            <input type="text" id="cmd-input" placeholder="Transmit instruction to Orion (e.g. 'play lofi on youtube', 'lock mac', 'what did I accomplish today?')..." onkeydown="if(event.key==='Enter') executeInput()">
            <button onclick="executeInput()">Transmit</button>
        </div>
    </div>

    <!-- 05 // SYSTEM SELF-AWARENESS & CAPABILITY REGISTRY PANEL -->
    <div class="panel" style="margin-top: 20px;">
        <div class="panel-header">
            <span>05 // SELF-AWARENESS & CAPABILITY MATRIX</span>
            <span id="self-awareness-status" style="color: var(--green-glow);">HEALTHY // ALL SYSTEMS NOMINAL</span>
        </div>
        <div style="display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 16px; margin-bottom: 16px;">
            <div style="background: rgba(0,0,0,0.3); padding: 12px; border: 1px solid var(--panel-border); border-radius: 4px;">
                <div style="color: var(--cyan-glow); font-size: 11px; margin-bottom: 6px;">CAPABILITY AVAILABILITY</div>
                <div id="cap-counts" style="font-size: 14px;">Loading...</div>
            </div>
            <div style="background: rgba(0,0,0,0.3); padding: 12px; border: 1px solid var(--panel-border); border-radius: 4px;">
                <div style="color: var(--gold-glow); font-size: 11px; margin-bottom: 6px;">AUTHORIZATION & PERMISSIONS</div>
                <div id="perm-counts" style="font-size: 14px;">Loading...</div>
            </div>
            <div style="background: rgba(0,0,0,0.3); padding: 12px; border: 1px solid var(--panel-border); border-radius: 4px;">
                <div style="color: var(--blue-glow); font-size: 11px; margin-bottom: 6px;">ACTIVE WORKERS & TASKS</div>
                <div id="task-counts" style="font-size: 14px;">Loading...</div>
            </div>
        </div>
        <div class="btn-group" style="margin-bottom: 12px;">
            <button onclick="filterCategory('All')">All Categories</button>
            <button onclick="filterCategory('Voice')">Voice</button>
            <button onclick="filterCategory('macOS Control')">macOS Control</button>
            <button onclick="filterCategory('Intelligence')">Intelligence</button>
            <button onclick="filterCategory('Filesystem')">Filesystem</button>
            <button onclick="filterCategory('Security')">Security</button>
            <button onclick="sendCommand('run a system health check')">🩺 Run Diagnostics</button>
        </div>
        <div id="capabilities-grid" style="display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 10px; max-height: 240px; overflow-y: auto; padding: 4px;">
            <!-- Rendered dynamically -->
        </div>
    </div>

    <script>
        const ORION_TOKEN = '{{DASHBOARD_TOKEN}}';

        function updateClock() {
            const now = new Date();
            document.getElementById('live-clock').innerText = now.toLocaleDateString() + ' // ' + now.toLocaleTimeString();
        }
        setInterval(updateClock, 1000);
        updateClock();

        function appendLog(time, text, type) {
            const feed = document.getElementById('terminal-feed');
            const row = document.createElement('div');
            row.className = 'log-entry';
            row.innerHTML = `<span class="log-time">[${time}]</span><span class="${type}">${text}</span>`;
            feed.appendChild(row);
            feed.scrollTop = feed.scrollHeight;
        }

        function applyTelemetry(data) {
            if (!data) return;
            // CPU
            if (data.cpu_percent !== undefined) {
                document.getElementById('cpu-val').innerText = data.cpu_percent + '%';
                document.getElementById('cpu-num').innerText = data.cpu_percent + '%';
                document.getElementById('cpu-bar').style.width = data.cpu_percent + '%';
            }
            // RAM
            if (data.ram_percent !== undefined) {
                document.getElementById('ram-val').innerText = data.ram_percent + '% (' + data.ram_used_gb + ' / ' + data.ram_total_gb + ' GB)';
                document.getElementById('ram-bar').style.width = data.ram_percent + '%';
            }
            // Disk
            if (data.disk_free_gb !== undefined) {
                document.getElementById('disk-val').innerText = data.disk_free_gb + ' GB free of ' + data.disk_total_gb + ' GB';
                document.getElementById('disk-bar').style.width = (100 - (data.disk_free_gb / data.disk_total_gb * 100)) + '%';
            }
            // Battery
            if (data.battery) {
                document.getElementById('batt-val').innerText = data.battery || 'AC Power';
            }
            // Security
            if (data.security) {
                document.getElementById('sec-filevault').innerText = data.security.filevault || '--';
                document.getElementById('sec-touchid').innerText = data.security.touch_id || '--';
                document.getElementById('sec-sip').innerText = data.security.sip || '--';
                document.getElementById('sec-firewall').innerText = data.security.firewall || '--';
                document.getElementById('sec-lastunlock').innerText = data.security.last_unlock_method || 'Touch ID (SEP Verified)';
            }
            // Dynamic Project Workspaces
            if (data.active_project) {
                document.getElementById('proj-active').innerText = data.active_project;
                document.getElementById('proj-count').innerText = data.project_count + ' Registered';
                document.getElementById('proj-name').innerText = data.active_project;
                document.getElementById('proj-tech').innerText = data.active_project_tech || 'Dynamic';
                document.getElementById('proj-path').innerText = data.active_project_path || '--';
            }
        }

        let wsConnected = false;
        function initWebSocket() {
            try {
                const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
                const ws = new WebSocket(`${proto}//${window.location.host}/ws/telemetry?token=${ORION_TOKEN}`);
                ws.onopen = function() {
                    wsConnected = true;
                    appendLog(new Date().toLocaleTimeString(), "Telemetry WebSocket Connected", "log-info");
                };
                ws.onmessage = function(ev) {
                    try {
                        const data = JSON.parse(ev.data);
                        applyTelemetry(data);
                    } catch(e) {}
                };
                ws.onclose = function() {
                    wsConnected = false;
                    setTimeout(initWebSocket, 4000);
                };
                ws.onerror = function() {
                    wsConnected = false;
                };
            } catch(e) {
                wsConnected = false;
            }
        }
        initWebSocket();

        async function fetchTelemetry() {
            if (wsConnected) return; // WebSocket is handling live telemetry
            try {
                const res = await fetch('/api/telemetry', {
                    headers: {'X-Orion-Token': ORION_TOKEN}
                });
                const data = await res.json();
                applyTelemetry(data);
            } catch (e) {
                console.error("Telemetry error", e);
            }
        }
        setInterval(fetchTelemetry, 2500);
        fetchTelemetry();

        async function sendCommand(text) {
            appendLog(new Date().toLocaleTimeString(), "Executing: " + text, "log-warn");
            try {
                const res = await fetch('/api/action', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-Orion-Token': ORION_TOKEN
                    },
                    body: JSON.stringify({command: text})
                });
                const data = await res.json();
                appendLog(new Date().toLocaleTimeString(), "Orion: " + (data.reply || data.error), "log-info");
            } catch (e) {
                appendLog(new Date().toLocaleTimeString(), "Error executing command: " + e, "log-crit");
            }
        }

        function executeInput() {
            const input = document.getElementById('cmd-input');
            const val = input.value.trim();
            if (val) {
                sendCommand(val);
                input.value = '';
            }
        }

        async function fetchSelfAwareness() {
            try {
                const res = await fetch('/api/self_awareness', {
                    headers: {'X-Orion-Token': ORION_TOKEN}
                });
                const data = await res.json();
                
                document.getElementById('self-awareness-status').innerText = data.health.overall_status + ' // OPERATIONAL';
                document.getElementById('cap-counts').innerText = data.capabilities.operational_count + ' Available / ' + data.capabilities.counts.DEGRADED + ' Degraded';
                document.getElementById('perm-counts').innerText = data.permissions.granted_count + ' Granted / ' + data.permissions.revoked_count + ' Restricted';
                document.getElementById('task-counts').innerText = data.tasks.length + ' Recorded Tasks';

                window._capsByCategory = data.capabilities.by_category;
                renderCapabilities('All');
            } catch(e) {
                console.error("Self awareness fetch error", e);
            }
        }
        setInterval(fetchSelfAwareness, 5000);
        fetchSelfAwareness();

        function renderCapabilities(category) {
            const container = document.getElementById('capabilities-grid');
            if (!container || !window._capsByCategory) return;
            container.innerHTML = '';
            
            for (const [cat, items] of Object.entries(window._capsByCategory)) {
                if (category !== 'All' && cat.toLowerCase() !== category.toLowerCase()) continue;
                for (const item of items) {
                    const card = document.createElement('div');
                    card.style = 'background: rgba(10,25,45,0.6); border: 1px solid rgba(0,240,255,0.15); padding: 8px; border-radius: 4px; font-size: 11px;';
                    const color = item.status === 'AVAILABLE' ? 'var(--green-glow)' : (item.status === 'DEGRADED' ? 'var(--gold-glow)' : 'var(--red-glow)');
                    card.innerHTML = `<div style="display: flex; justify-content: space-between; margin-bottom: 4px;"><strong>${item.name}</strong><span style="color: ${color}; font-weight: bold;">[${item.status}]</span></div><div style="color: var(--text-dim); font-size: 10px;">Cat: ${cat} | Tier: ${item.security_level}</div>`;
                    container.appendChild(card);
                }
            }
        }
        function filterCategory(cat) {
            renderCapabilities(cat);
        }
    </script>
</body>
</html>
"""

@app.post("/api/auth/session")
async def create_auth_session(request: Request, response: Response):
    """
    Session exchange: Validates credentials and issues an HttpOnly SameSite=Strict session cookie.
    Binds the session exclusively to the authenticated server-side principal.
    Rejects caller-supplied principal_id spoofing: if the credential does not match
    the claimed principal_id, HTTP 403 PRINCIPAL_SPOOFING_REJECTED is returned.
    Rejects tokens passed via query parameters.
    """
    if "token" in request.query_params:
        return JSONResponse({"error": "Query parameter tokens are strictly forbidden."}, status_code=401)

    auth_token = request.headers.get("X-Orion-Token")
    claimed_principal = None

    if not auth_token:
        auth_header = request.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            auth_token = auth_header.split(" ", 1)[1].strip()

    try:
        body = await request.json()
        if not auth_token:
            auth_token = body.get("token") or body.get("credential") or body.get("credential_secret")
        if "principal_id" in body and body["principal_id"]:
            claimed_principal = str(body["principal_id"]).strip()
    except Exception:
        pass

    if not auth_token:
        return JSONResponse({"error": "Unauthorized: Missing credential"}, status_code=401)

    try:
        authenticated_principal = authenticate_principal_credential(auth_token, claimed_principal_id=claimed_principal)
    except PermissionError as pe:
        return JSONResponse({"error": str(pe)}, status_code=403)

    if not authenticated_principal:
        return JSONResponse({"error": "Unauthorized: Invalid token or credential"}, status_code=401)

    session_id = create_session(principal_id=authenticated_principal)
    response.set_cookie(
        key="orion_session",
        value=session_id,
        httponly=True,
        samesite="strict",
        max_age=SESSION_TTL,
        secure=False
    )
    return {"success": True, "session_ttl": SESSION_TTL, "principal_id": authenticated_principal}

@app.post("/api/auth/principals")
async def register_principal_api(request: Request):
    """Admin endpoint to register tenant credentials. Only callable by default_principal / OWNER."""
    caller = get_authenticated_principal(request)
    if caller != "default_principal":
        raise HTTPException(status_code=403, detail="Forbidden: Only default_principal / system owner may register tenant credentials.")
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON body.")
    p_id = body.get("principal_id")
    secret = body.get("credential_secret") or body.get("secret")
    role = body.get("role", "OWNER")
    if not p_id or not secret:
        raise HTTPException(status_code=400, detail="principal_id and credential_secret are required.")
    register_principal_credential(str(p_id).strip(), str(secret).strip(), role=str(role).strip())
    return {"success": True, "principal_id": p_id, "role": role}

@app.post("/api/auth/ticket")
def create_auth_ticket(request: Request):
    """Issues a single-use 30s ticket for WebSocket handshake if cookie unavailable."""
    if not check_dashboard_auth(request):
        return JSONResponse({"error": "Unauthorized: Valid session or token required."}, status_code=401)
    ticket = create_ticket()
    return {"ticket": ticket, "expires_in": 30}

@app.post("/api/auth/logout")
def logout(request: Request, response: Response):
    """Invalidates active session cookie."""
    cookie = request.cookies.get("orion_session")
    if cookie:
        revoke_session(cookie)
    response.delete_cookie(key="orion_session")
    return {"success": True, "message": "Session invalidated."}

@app.get("/", response_class=HTMLResponse)
def get_dashboard(request: Request):
    if not check_dashboard_auth(request):
        return HTMLResponse("<h1>401 Unauthorized</h1><p>Authentication required to access Orion Command Centre.</p>", status_code=401)
    return HTMLResponse(HTML_DASHBOARD)

@app.get("/health")
@app.get("/api/health")
def get_health():
    """Minimal, non-sensitive public health readiness probe."""
    return {"status": "OK", "service": "orion", "timestamp": datetime.now().isoformat()}

@app.get("/api/self_awareness")
def get_self_awareness(request: Request):
    if not check_dashboard_auth(request):
        return JSONResponse({"error": "Unauthorized: Valid X-Orion-Token or session cookie required."}, status_code=401)
    return {
        "capabilities": capability_manager.registry.export_summary(),
        "permissions": permission_manager.permission_manager.export_summary(),
        "health": health_monitor.health_monitor.export_summary(),
        "tasks": task_orchestrator.load_queue()[-10:],
        "backlog": capability_backlog.backlog.list_items(),
        "diagnostics": diagnostic_engine.diagnostic_engine.run_full_diagnostics()
    }

@app.get("/api/tasks/active")
def get_active_tasks(request: Request):
    if not check_dashboard_auth(request):
        return JSONResponse({"error": "Unauthorized: Valid X-Orion-Token or session cookie required."}, status_code=401)
    queue = task_orchestrator.load_queue()
    active = [t for t in queue if t.get("status") in ["RUNNING", "QUEUED"]]
    return {"active_tasks": active}

@app.post("/api/permissions/grant")
async def grant_permission(request: Request):
    if not check_dashboard_auth(request):
        return JSONResponse({"error": "Unauthorized: Valid X-Orion-Token or session cookie required."}, status_code=401)
    payload = await request.json()
    scope = payload.get("scope")
    tier = payload.get("tier", "SENSITIVE")
    dur = payload.get("duration_seconds")
    if not scope:
        return JSONResponse({"error": "Missing scope"}, status_code=400)
    success = permission_manager.permission_manager.grant(scope, tier, duration_seconds=dur)
    return JSONResponse({"success": success, "scope": scope})

@app.post("/api/permissions/revoke")
async def revoke_permission(request: Request):
    if not check_dashboard_auth(request):
        return JSONResponse({"error": "Unauthorized: Valid X-Orion-Token or session cookie required."}, status_code=401)
    payload = await request.json()
    scope = payload.get("scope")
    if not scope:
        return JSONResponse({"error": "Missing scope"}, status_code=400)
    success = permission_manager.permission_manager.revoke(scope)
    return JSONResponse({"success": success, "scope": scope})

@app.post("/api/diagnostics/run")
def run_diagnostics(request: Request):
    if not check_dashboard_auth(request):
        return JSONResponse({"error": "Unauthorized: Valid X-Orion-Token or session cookie required."}, status_code=401)
    return diagnostic_engine.diagnostic_engine.run_full_diagnostics()

def get_telemetry() -> Dict[str, Any]:
    """Helper returning host telemetry and dynamic workspace metadata."""
    vm = psutil.virtual_memory()
    disk = psutil.disk_usage("/")
    
    # Battery
    batt_str = "AC Power"
    try:
        b = psutil.sensors_battery()
        if b:
            state = "Charging" if b.power_plugged else "Discharging"
            batt_str = f"{b.percent:.0f}% ({state})"
    except Exception:
        pass

    posture = security_audit.get_security_posture()
    
    # Dynamic Project Workspaces (Decoupled from hardcoded names)
    projects = persistent_memory.list_projects()
    active_proj_name = orion_core.orion_session.session.context.get("active_project")
    if not active_proj_name and projects:
        active_proj_name = projects[0]["name"]
    active_proj = next((p for p in projects if p["name"] == active_proj_name), (projects[0] if projects else {}))

    return {
        "timestamp": datetime.now().isoformat(),
        "cpu_percent": psutil.cpu_percent(),
        "ram_percent": vm.percent,
        "ram_used_gb": round((vm.total - vm.available) / (1024**3), 1),
        "ram_total_gb": round(vm.total / (1024**3), 1),
        "disk_free_gb": round(disk.free / (1024**3), 1),
        "disk_total_gb": round(disk.total / (1024**3), 1),
        "battery": batt_str,
        "security": posture,
        "project_count": len(projects),
        "active_project": active_proj.get("name", "GENERAL"),
        "active_project_tech": active_proj.get("tech_stack", "Dynamic Stack"),
        "active_project_path": active_proj.get("path", str(Path.home()))
    }

@app.get("/api/telemetry")
def get_telemetry_endpoint(request: Request):
    """Authenticated endpoint returning full host and active project telemetry."""
    if not check_dashboard_auth(request):
        return JSONResponse({"error": "Unauthorized: Valid X-Orion-Token or session cookie required."}, status_code=401)
    return get_telemetry()

@app.websocket("/ws/telemetry")
async def websocket_telemetry(websocket: WebSocket):
    # Strictly forbid query param tokens
    if "token" in websocket.query_params:
        await websocket.close(code=1008)
        return

    # Origin verification
    origin = websocket.headers.get("origin")
    host = websocket.headers.get("host")
    if origin is not None and not is_allowed_origin(origin, host):
        await websocket.close(code=1008)
        return

    cookie_token = websocket.cookies.get("orion_session")
    header_token = websocket.headers.get("x-orion-token")
    ticket = websocket.query_params.get("ticket")

    authenticated = False
    if cookie_token and validate_session(cookie_token):
        authenticated = True
    elif header_token and header_token == DASHBOARD_TOKEN:
        authenticated = True
    elif ticket and consume_ticket(ticket):
        authenticated = True

    if not authenticated:
        await websocket.close(code=1008)
        return

    await websocket.accept()
    try:
        while True:
            telemetry = get_telemetry()
            await websocket.send_json(telemetry)
            await asyncio.sleep(2.0)
    except (WebSocketDisconnect, Exception):
        pass

@app.post("/api/action")
async def execute_action(request: Request):
    if not check_dashboard_auth(request):
        return JSONResponse({"error": "Unauthorized: Valid X-Orion-Token required."}, status_code=401)
    payload = await request.json()
    command = payload.get("command", "").strip()
    if not command:
        return JSONResponse({"reply": "No instruction received, Sir."})
    
    reply = orion_core.handle_command(command)
    return JSONResponse({"reply": reply})

# =============================================================================
# MILESTONE M4: Native Operator Console & Strategic Workbench Endpoints
# =============================================================================

active_m4_websockets: Set[WebSocket] = set()

async def broadcast_m4_event(event: Dict[str, Any]):
    """Broadcast real-time state events to all connected Console and Workbench windows."""
    dead = []
    for ws in list(active_m4_websockets):
        try:
            await ws.send_json(event)
        except Exception:
            dead.append(ws)
    for ws in dead:
        active_m4_websockets.discard(ws)

@app.get("/console", response_class=HTMLResponse)
def get_console(request: Request):
    """Serves the Operator Console Window UI."""
    if not check_dashboard_auth(request):
        return HTMLResponse("<h1>401 Unauthorized</h1><p>Active authenticated session required to access Operator Console.</p>", status_code=401)
    return HTMLResponse(CONSOLE_HTML)

@app.get("/workbench", response_class=HTMLResponse)
def get_workbench(request: Request):
    """Serves the Strategic Workbench Window UI."""
    if not check_dashboard_auth(request):
        return HTMLResponse("<h1>401 Unauthorized</h1><p>Active authenticated session required to access Strategic Workbench.</p>", status_code=401)
    return HTMLResponse(WORKBENCH_HTML)

@app.get("/api/m4/state")
def get_m4_state(request: Request):
    """
    Returns consolidated real-time state for both Console and Workbench.
    Enforces localhost authentication, queries durable SQLite task store,
    and masks confidential memory.
    """
    if not check_dashboard_auth(request):
        return JSONResponse({"error": "Unauthorized: Valid X-Orion-Token or session cookie required."}, status_code=401)
    
    # 1. Real durable tasks from transactional SQLite store & queue
    sqlite_tasks = durable_task_store.list_tasks(limit=100)
    queue_tasks = task_orchestrator.load_queue()
    seen_ids = set()
    combined_tasks = []
    for t in queue_tasks + sqlite_tasks:
        if t.get("id") and t["id"] not in seen_ids:
            seen_ids.add(t["id"])
            combined_tasks.append(t)
    tasks = combined_tasks
        
    # 2. Host telemetry
    telem = get_telemetry()
    
    # 3. Conversational session state
    session = orion_session.session
    session.load()
    greeting = orion_session.get_time_based_greeting()
    
    # 4. Filesystem policy roots (Dynamically resolved from policy)
    allowed_roots = filesystem_policy.get_allowed_roots()
    projects = persistent_memory.list_projects()
    active_ws = allowed_roots[0] if allowed_roots else str(Path.cwd())
    
    # 5. Scoped memory summary (Strictly redaction protected)
    facts = persistent_memory.search_facts("")
    scoped = persistent_memory.list_scoped_memories()
    
    return {
        "timestamp": datetime.now().isoformat(),
        "tasks": tasks,
        "telemetry": telem,
        "session": {
            "state": session.state,
            "greeting": greeting,
            "active_project": session.context.get("active_project", "ORION")
        },
        "agents": [
            {
                "id": "orchestrator",
                "name": "Orion Core Orchestrator",
                "status": "ONLINE",
                "role": "Primary Intent & Task Lifecycle Dispatcher",
                "tier": "ORCHESTRATOR"
            },
            {
                "id": "antigravity",
                "name": "Antigravity CLI Worker",
                "status": "LEAST_PRIVILEGE",
                "role": "External Tool Delegation (Safe Mode, No Skip Flags)",
                "binary": "/Users/mikey/.local/bin/agy"
            },
            {
                "id": "guardian",
                "name": "Security Guardian",
                "status": "DEFAULT_DENY",
                "role": "HMAC Authority Verification & Filesystem Enforcer",
                "mode": "DEFAULT_DENY"
            },
            {
                "id": "watchdog",
                "name": "Health & Watchdog",
                "status": "REPORTING",
                "role": "14 Diagnostic Telemetry Probes & Crash Recovery",
                "checks": 14
            }
        ],
        "filesystem": {
            "allowed_roots": allowed_roots,
            "default_deny": True,
            "skip_permissions": "REMOVED (Production Least Privilege)",
            "active_workspace": active_ws,
            "projects_count": len(projects)
        },
        "memory_summary": {
            "public_facts": len(facts),
            "protected_items": len(scoped),
            "confidential": "***REDACTED***"
        },
        "m5_assistant": {
            "contacts_count": len(personal_assistant.contacts_store.list_all()),
            "calendar_events_count": len(personal_assistant.calendar_store.list_events(include_drafts=False)),
            "calendar_drafts_count": len(personal_assistant.calendar_store.list_events(include_drafts=True)) - len(personal_assistant.calendar_store.list_events(include_drafts=False)),
            "calendar_status": "CALENDAR_LOCAL",
            "email_drafts_count": len(personal_assistant.email_draft_store.list_drafts()),
            "email_status": "EMAIL_DRAFT_ONLY",
            "reminders_count": len(personal_assistant.durable_reminder_engine.list_reminders(include_fired=False)),
            "calling_status": "AVAILABLE" if personal_assistant.CallingAdapter.get_provider_status().get("status") == "AVAILABLE" else "CALLING_UNCONFIGURED",
            "telegram_status": personal_assistant.TelegramAdapter.get_status().get("status")
        },
        "m8_expansion": {
            "capabilities_count": len(capability_expansion.get_capability_expansion_system().inventory.list_capabilities()),
            "live_verified_count": len(capability_expansion.get_capability_expansion_system().inventory.list_capabilities(status="LIVE_VERIFIED")),
            "available_count": len(capability_expansion.get_capability_expansion_system().inventory.list_capabilities(status="AVAILABLE")),
            "readiness_average": round(sum(c.readiness_score for c in capability_expansion.get_capability_expansion_system().inventory.list_capabilities()) / max(1, len(capability_expansion.get_capability_expansion_system().inventory.list_capabilities())), 2),
            "approval_mode": "LEAST_PRIVILEGE_STRICT",
            "self_improvement": "INDEX_OPTIMIZATION_VERIFIED"
        }
    }

@app.post("/api/m4/tasks/enqueue")
async def m4_enqueue_task(request: Request):
    """Enqueues an authorized task into durable SQLite store."""
    if not check_dashboard_auth(request):
        return JSONResponse({"error": "Unauthorized: Valid X-Orion-Token or session cookie required."}, status_code=401)
    payload = await request.json()
    desc = payload.get("description", "").strip()
    target = payload.get("folder_path")
    if not desc:
        return JSONResponse({"error": "description is required"}, status_code=400)
    
    subtasks = None
    if target:
        subtasks = [
            {"step": 1, "description": f"Validate filesystem policy for: {target}", "status": "QUEUED", "output": None},
            {"step": 2, "description": f"Perform read-only inspection of: {target}", "status": "QUEUED", "output": None},
            {"step": 3, "description": "Independently verify inspection receipt on physical disk", "status": "QUEUED", "output": None}
        ]
        
    task = task_orchestrator.create_task(description=desc, subtasks=subtasks)
    try:
        durable_task_store.save_task(task)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Database persistence failure: {exc}")
    await broadcast_m4_event({"type": "task_created", "task": task})
    return JSONResponse({"success": True, "task": task})

@app.post("/api/m4/tasks/{task_id}/execute")
async def m4_execute_task(task_id: str, request: Request):
    """Executes a durable task through orchestrator and broadcasts state."""
    if not check_dashboard_auth(request):
        return JSONResponse({"error": "Unauthorized: Valid X-Orion-Token or session cookie required."}, status_code=401)
    payload = await request.json()
    target_path = payload.get("target_path")
    
    task = task_orchestrator.get_task(task_id)
    if not task:
        return JSONResponse({"error": f"Task {task_id} not found"}, status_code=404)
        
    allowed_roots = filesystem_policy.get_allowed_roots()
    default_root = allowed_roots[0] if allowed_roots else str(Path.cwd())
    if target_path or "inspect" in task["description"].lower():
        tp = target_path or task.get("final_output_path") or default_root
        result = task_orchestrator.execute_folder_inspection_slice(task_id, tp)
    else:
        result = task_orchestrator.plan_and_execute_task(task["description"])
        
    updated_task = task_orchestrator.get_task(task_id)
    await broadcast_m4_event({"type": "task_updated", "task": updated_task, "result": result})
    return JSONResponse({"success": True, "task": updated_task, "result": result})

@app.post("/api/m4/tasks/{task_id}/cancel")
async def m4_cancel_task(task_id: str, request: Request):
    """Cancels a queued or running task safely."""
    if not check_dashboard_auth(request):
        return JSONResponse({"error": "Unauthorized: Valid X-Orion-Token or session cookie required."}, status_code=401)
    ok = task_orchestrator.cancel_task(task_id)
    try:
        durable_task_store.cancel_task(task_id)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Durable task cancellation failed: {exc}")
    updated_task = task_orchestrator.get_task(task_id)
    await broadcast_m4_event({"type": "task_updated", "task": updated_task})
    return JSONResponse({"success": ok, "task_id": task_id})

async def stop_owned_assistant_tasks():
    try:
        await run_in_threadpool(assistant_service().supervisor.store.emergency_stop)
    except Exception:
        security_audit.log_security_event(
            "M10_QUEUE_STOP_FAILED", "ERROR", "M10_ASSISTANT", {}, "legacy_stop_preserved",
        )


@app.post("/api/m4/emergency_stop")
async def m4_emergency_stop(request: Request):
    """
    Emergency Stop:
    Immediately halts execution, terminates active worker subprocesses,
    fences and cancels durable task leases in SQLite, halts speech,
    sets session to EMERGENCY_STOP, and broadcasts alert.
    """
    if not check_dashboard_auth(request):
        return JSONResponse({"error": "Unauthorized: Valid X-Orion-Token or session cookie required."}, status_code=401)
    
    terminated_workers = antigravity_bridge.terminate_all_active_workers()
    cancelled_count, cancelled_ids = durable_task_store.cancel_all_active_tasks(reason="OPERATOR_EMERGENCY_STOP")
    try:
        engineering_org.engineering_workflow_engine.emergency_stop()
    except Exception:
        pass

    session = orion_session.session
    session.load()
    session.state = orion_session.SessionState.EMERGENCY_STOP
    session.save()
    
    queue = task_orchestrator.load_queue()
    for t in queue:
        if t.get("status") in ["RUNNING", "QUEUED", "PLANNING"]:
            t["status"] = "CANCELLED"
            t["state"] = "CANCELLED"
            t["updated_at"] = datetime.now().isoformat()
    task_orchestrator.save_queue(queue)
    
    orion_core.interrupt_speech()
    await stop_owned_assistant_tasks()
    
    msg = f"EMERGENCY STOP INVOKED: Terminated {terminated_workers} worker processes, cancelled {cancelled_count} durable tasks, voice silenced."
    await broadcast_m4_event({
        "type": "emergency_stop",
        "state": "EMERGENCY_STOP",
        "message": msg,
        "terminated_workers": terminated_workers,
        "cancelled_tasks": cancelled_ids
    })
    return JSONResponse({
        "success": True,
        "state": "EMERGENCY_STOP",
        "message": msg,
        "terminated_workers": terminated_workers,
        "cancelled_tasks": cancelled_ids
    })

@app.post("/api/m4/chat")
async def m4_chat(request: Request):
    """Chat endpoint connecting Operator Console to Orion Core."""
    if not check_dashboard_auth(request):
        return JSONResponse({"error": "Unauthorized: Valid X-Orion-Token required."}, status_code=401)
    payload = await request.json()
    command = payload.get("command", "").strip()
    if not command:
        return JSONResponse({"reply": "No instruction received, Sir."})
        
    await broadcast_m4_event({"type": "chat_message", "sender": "USER", "text": command})
    reply = orion_core.handle_command(command)
    await broadcast_m4_event({"type": "chat_message", "sender": "ORION CORE", "text": reply})
    return JSONResponse({"reply": reply})

@app.post("/api/m4/voice/toggle")
async def m4_voice_toggle(request: Request):
    """Toggles voice session between ACTIVE_CONVERSATION and STANDBY."""
    if not check_dashboard_auth(request):
        return JSONResponse({"error": "Unauthorized: Valid X-Orion-Token required."}, status_code=401)
    session = orion_session.session
    session.load()
    if session.state == orion_session.SessionState.ACTIVE_CONVERSATION:
        ack = session.go_standby()
    else:
        ack = session.go_active()
    session.save()
    await broadcast_m4_event({"type": "voice_state", "state": session.state, "ack": ack})
    return JSONResponse({"success": True, "state": session.state, "reply": ack})

@app.websocket("/ws/m4")
async def websocket_m4(websocket: WebSocket):
    """Dedicated bi-directional WebSocket synchronizing Console and Workbench."""
    # Strictly forbid query param tokens
    if "token" in websocket.query_params:
        await websocket.close(code=1008)
        return

    # Strict Origin verification
    origin = websocket.headers.get("origin")
    host = websocket.headers.get("host")
    if origin is not None and not is_allowed_origin(origin, host):
        await websocket.close(code=1008)
        return

    cookie_token = websocket.cookies.get("orion_session")
    header_token = websocket.headers.get("x-orion-token")
    ticket = websocket.query_params.get("ticket")

    authenticated = False
    if cookie_token and validate_session(cookie_token):
        authenticated = True
    elif header_token and header_token == DASHBOARD_TOKEN:
        authenticated = True
    elif ticket and consume_ticket(ticket):
        authenticated = True

    if not authenticated:
        await websocket.close(code=1008)
        return

    await websocket.accept()
    active_m4_websockets.add(websocket)
    try:
        while True:
            telem = get_telemetry()
            await websocket.send_json({"type": "telemetry", "telemetry": telem})
            await asyncio.sleep(2.0)
    except (WebSocketDisconnect, Exception):
        pass
    finally:
        active_m4_websockets.discard(websocket)

# ======================================================================
# Milestone M5 Personal Assistant API Endpoints
# ======================================================================

@app.get("/api/m5/assistant/status")
async def get_m5_assistant_status(request: Request):
    """Aggregate readiness for Voice, Mac Control, Contacts, Calendar, Email, Calling, and Reminders."""
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")

    session = orion_session.session
    session.load()

    calling_status = personal_assistant.CallingAdapter.get_provider_status()
    telegram_status = personal_assistant.TelegramAdapter.get_status()

    contacts_count = len(personal_assistant.contacts_store.list_all())
    events_count = len(personal_assistant.calendar_store.list_events(include_drafts=False))
    drafts_count = len(personal_assistant.calendar_store.list_events(include_drafts=True)) - events_count
    email_drafts_count = len(personal_assistant.email_draft_store.list_drafts())
    reminders_count = len(personal_assistant.durable_reminder_engine.list_reminders(include_fired=False))

    return JSONResponse({
        "success": True,
        "voice": {
            "session_state": session.state,
            "wake_phrases": ["Hello Orion", "Yoo Orion", "Sign on"],
            "standby_phrases": ["we're done for today", "sign off", "shut down"],
            "language_mode": "en-IN / en-US / Hinglish"
        },
        "mac_control": {
            "status": "AVAILABLE",
            "allowed_apps_count": len(personal_assistant.AppLauncher.ALLOWED_APPS)
        },
        "contacts": {
            "status": "AVAILABLE",
            "total_contacts": contacts_count
        },
        "calendar": {
            "status": "CALENDAR_LOCAL",
            "provider_status": getattr(personal_assistant.calendar_store, "provider_status", "CALENDAR_LOCAL"),
            "confirmed_events": events_count,
            "pending_drafts": drafts_count
        },
        "email": {
            "status": "EMAIL_DRAFT_ONLY",
            "provider_status": "EMAIL_DRAFT_ONLY",
            "pending_drafts": email_drafts_count
        },
        "telegram": telegram_status,
        "calling": {
            **calling_status,
            "display_status": "CALLING_UNCONFIGURED" if calling_status.get("status") != "AVAILABLE" else "AVAILABLE"
        },
        "durable_reminders": {
            "status": "AVAILABLE",
            "active_reminders": reminders_count,
            "mac_sleep_note": "macOS halts user execution during deep sleep; reconciled upon wake."
        }
    })

@app.post("/api/m5/actions/execute")
async def execute_m5_action(request: Request):
    """Executes an authorized macOS automation action with signed action receipt."""
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON payload")

    action_type = body.get("action_type")
    target = body.get("target", "")

    if action_type == "app_open":
        rcpt = personal_assistant.AppLauncher.launch_app(target)
    elif action_type == "browser_open":
        rcpt = personal_assistant.BrowserNavigator.open_url(target)
    elif action_type == "applescript":
        # P0 Security: raw arbitrary AppleScript forbidden. Only allow typed allowlisted templates.
        typed_action = body.get("typed_action")
        params = body.get("params", {})
        raw_script = body.get("script")
        if typed_action:
            rcpt = personal_assistant.TypedAppleScriptAdapter.execute_typed_action(typed_action, params=params, description=target or "API Request")
        elif raw_script:
            rcpt = personal_assistant.TypedAppleScriptAdapter.execute_raw_script_refused(raw_script)
        else:
            raise HTTPException(status_code=400, detail="Missing typed_action. Arbitrary raw AppleScript is forbidden.")
    elif action_type == "file_read":
        rcpt = personal_assistant.PolicyFileOperations.safe_read(target)
    else:
        raise HTTPException(status_code=400, detail=f"Unsupported action_type: {action_type}")

    await broadcast_m4_event({"type": "m5_action_executed", "receipt": rcpt.to_dict()})
    return JSONResponse(rcpt.to_dict())

@app.get("/api/m5/contacts")
async def get_m5_contacts(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    q = request.query_params.get("q")
    if q:
        contacts = personal_assistant.contacts_store.search_contacts(q)
    else:
        contacts = personal_assistant.contacts_store.list_all()
    return JSONResponse({"success": True, "contacts": contacts})

@app.post("/api/m5/contacts")
async def add_m5_contact(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON")
    name = body.get("name", "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="Contact name is required")
    res = personal_assistant.contacts_store.add_contact(
        name=name,
        email=body.get("email", ""),
        phone=body.get("phone", ""),
        role=body.get("role", ""),
        notes=body.get("notes", "")
    )
    return JSONResponse({"success": True, "contact": res})

@app.get("/api/m5/calendar/events")
async def get_m5_calendar_events(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    include_drafts = request.query_params.get("include_drafts", "").lower() in ("1", "true")
    events = personal_assistant.calendar_store.list_events(include_drafts=include_drafts)
    return JSONResponse({"success": True, "events": events})

@app.post("/api/m5/calendar/draft")
async def create_m5_calendar_draft(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON")
    title = body.get("title", "").strip()
    start_time = body.get("start_time", "").strip()
    end_time = body.get("end_time", "").strip()
    if not (title and start_time and end_time):
        raise HTTPException(status_code=400, detail="title, start_time, and end_time are required")
    draft = personal_assistant.calendar_store.create_event_draft(
        title=title,
        start_time=start_time,
        end_time=end_time,
        location=body.get("location", ""),
        notes=body.get("notes", "")
    )
    return JSONResponse({"success": True, "draft": draft})

@app.post("/api/m5/calendar/confirm")
async def confirm_m5_calendar_event(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON")
    draft_id = body.get("draft_id", "").strip()
    token = body.get("confirmation_token", "").strip()
    if not (draft_id and token):
        raise HTTPException(status_code=400, detail="draft_id and confirmation_token are required")
    rcpt = personal_assistant.calendar_store.confirm_event_draft(draft_id, token)
    return JSONResponse(rcpt.to_dict())

@app.post("/api/m5/email/draft")
async def create_m5_email_draft(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON")
    recipient = body.get("recipient", "").strip()
    subject = body.get("subject", "").strip()
    body_text = body.get("body", "").strip()
    if not (recipient and subject):
        raise HTTPException(status_code=400, detail="recipient and subject are required")
    draft = personal_assistant.email_draft_store.create_draft(recipient, subject, body_text)
    return JSONResponse({"success": True, "draft": draft})

@app.post("/api/m5/email/send")
async def send_m5_email_with_token(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON")
    draft_id = body.get("draft_id", "").strip()
    token = body.get("confirmation_token", "").strip()
    allow_sandbox_mock = bool(body.get("allow_sandbox_mock", False))
    if allow_sandbox_mock and os.environ.get("ORION_TEST_MODE") != "1":
        allow_sandbox_mock = False
    operator_authority_token = body.get("operator_authority_token")
    if not (draft_id and token):
        raise HTTPException(status_code=400, detail="draft_id and confirmation_token are required")
    rcpt = personal_assistant.email_draft_store.send_with_confirmation(
        draft_id,
        token,
        allow_sandbox_mock=allow_sandbox_mock,
        operator_authority_token=operator_authority_token
    )
    return JSONResponse(rcpt.to_dict())

@app.get("/api/m5/calling/status")
async def get_m5_calling_status(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    status = personal_assistant.CallingAdapter.get_provider_status()
    return JSONResponse(status)

@app.post("/api/m5/calling/initiate")
async def initiate_m5_call(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON")
    target_number = body.get("target_number", "").strip()
    purpose = body.get("purpose", "Executive call from Sir Mikey")
    recipient_response = body.get("recipient_response")
    allow_sandbox_mock = bool(body.get("allow_sandbox_mock", False))
    if allow_sandbox_mock and os.environ.get("ORION_TEST_MODE") != "1":
        allow_sandbox_mock = False
    operator_approval_token = body.get("operator_approval_token")
    if not target_number:
        raise HTTPException(status_code=400, detail="target_number is required")
    res = personal_assistant.CallingAdapter.initiate_call(
        target_number=target_number,
        purpose=purpose,
        recipient_response=recipient_response,
        allow_sandbox_mock=allow_sandbox_mock,
        operator_approval_token=operator_approval_token
    )
    return JSONResponse(res)

@app.get("/api/m5/reminders")
async def get_m5_reminders(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    include_fired = request.query_params.get("include_fired", "").lower() in ("1", "true")
    reminders = personal_assistant.durable_reminder_engine.list_reminders(include_fired=include_fired)
    return JSONResponse({"success": True, "reminders": reminders})

@app.post("/api/m5/reminders")
async def schedule_m5_reminder(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON")
    title = body.get("title", "").strip()
    scheduled_epoch = body.get("scheduled_epoch")
    if not (title and scheduled_epoch):
        raise HTTPException(status_code=400, detail="title and scheduled_epoch are required")
    res = personal_assistant.durable_reminder_engine.schedule_reminder(
        title=title,
        scheduled_epoch=float(scheduled_epoch),
        notes=body.get("notes", ""),
        idempotency_key=body.get("idempotency_key"),
        payload=body.get("payload")
    )
    return JSONResponse(res)

@app.post("/api/m5/reminders/{reminder_id}/cancel")
async def cancel_m5_reminder(reminder_id: str, request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    ok = personal_assistant.durable_reminder_engine.cancel_reminder(reminder_id)
    return JSONResponse({"success": ok, "reminder_id": reminder_id})

@app.post("/api/m5/reminders/reconcile")
async def reconcile_m5_reminders(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    due = personal_assistant.durable_reminder_engine.reconcile_and_recover()
    return JSONResponse({"success": True, "due_reminders": due, "fired_reminders": due})

@app.post("/api/m5/reminders/{reminder_id}/dispatch")
async def dispatch_m5_reminder(reminder_id: str, request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    try:
        body = await request.json()
    except Exception:
        body = {}
    channel = body.get("channel", "console")
    res = personal_assistant.durable_reminder_engine.dispatch_due_reminder(reminder_id, channel=channel)
    return JSONResponse(res)

@app.post("/api/m5/reminders/{reminder_id}/ack")
async def ack_m5_reminder(reminder_id: str, request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON")
    ack_token = body.get("ack_token", "").strip()
    client_id = body.get("client_id", "ui").strip()
    if not ack_token:
        raise HTTPException(status_code=400, detail="ack_token is required")
    res = personal_assistant.durable_reminder_engine.acknowledge_reminder_delivery(
        reminder_id=reminder_id,
        ack_token=ack_token,
        client_id=client_id
    )
    return JSONResponse(res)

@app.get("/api/m5/reminders/outbox")
async def get_m5_reminder_outbox(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    status = request.query_params.get("status")
    items = personal_assistant.durable_reminder_engine.get_outbox_items(status=status)
    return JSONResponse({"success": True, "outbox": items})

# ----------------------------------------------------------------------
# Milestone M6: Autonomous Multi-Agent Engineering Organisation Endpoints
# ----------------------------------------------------------------------

@app.get("/api/m6/engineering/status")
async def get_m6_engineering_status(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    projects = engineering_org.project_registry.list_projects()
    agents = engineering_org.specialist_roster.list_agents()
    workflows = engineering_org.engineering_workflow_engine.list_workflows(limit=10)
    active_count = sum(1 for w in workflows if w.get("status") in ("PLANNING", "IN_PROGRESS", "QA_VERIFICATION"))
    total_cost = sum(a.get("total_cost_usd", 0.0) for a in agents)
    total_tokens = sum(a.get("total_tokens_used", 0) for a in agents)
    return JSONResponse({
        "status": "ONLINE",
        "projects_count": len(projects),
        "agents_count": len(agents),
        "specialist_agents": agents,
        "active_workflows_count": active_count,
        "total_tokens_used": total_tokens,
        "total_cost_usd": round(total_cost, 4),
        "emergency_stop_active": antigravity_bridge.is_emergency_stop_active(),
        "verification": "ENGINEERING_STATUS_ONLINE"
    })

@app.get("/api/m6/projects")
async def list_m6_projects(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    projects = engineering_org.project_registry.list_projects()
    return JSONResponse({"success": True, "projects": projects})

@app.post("/api/m6/projects")
async def register_m6_project(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON")
    project_id = body.get("project_id", "").strip()
    name = body.get("name", "").strip()
    local_path = body.get("local_path", "").strip()
    git_remote = body.get("git_remote")
    default_branch = body.get("default_branch", "main")
    allowed_scopes = body.get("allowed_scopes")
    if not (project_id and name and local_path):
        raise HTTPException(status_code=400, detail="project_id, name, and local_path are required")
    res = engineering_org.project_registry.register_project(
        project_id=project_id,
        name=name,
        local_path=local_path,
        git_remote=git_remote,
        default_branch=default_branch,
        allowed_scopes=allowed_scopes,
        metadata=body.get("metadata")
    )
    if not res.get("success"):
        return JSONResponse(res, status_code=400)
    return JSONResponse(res)

@app.get("/api/m6/agents")
async def list_m6_agents(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    agents = engineering_org.specialist_roster.list_agents()
    return JSONResponse({"success": True, "agents": agents})

@app.post("/api/m6/workflows/feature")
async def dispatch_m6_feature(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON")
    project_id = body.get("project_id", "").strip()
    prompt = body.get("prompt", "").strip()
    idempotency_key = body.get("idempotency_key")
    operator_authority_token = body.get("operator_authority_token")
    dry_run = bool(body.get("dry_run", False))
    allow_sandbox_mock = bool(body.get("allow_sandbox_mock", False))
    allow_demo_fixture = bool(body.get("allow_demo_fixture", False))
    acceptance_tests = body.get("acceptance_tests")
    allow_remote_push = bool(body.get("allow_remote_push", False))
    if not (project_id and prompt):
        raise HTTPException(status_code=400, detail="project_id and prompt are required")
    res = engineering_org.engineering_workflow_engine.dispatch_feature_workflow(
        project_id=project_id,
        feature_prompt=prompt,
        idempotency_key=idempotency_key,
        operator_authority_token=operator_authority_token,
        dry_run=dry_run,
        allow_sandbox_mock=allow_sandbox_mock,
        acceptance_tests=acceptance_tests,
        allow_remote_push=allow_remote_push,
        allow_demo_fixture=allow_demo_fixture
    )
    await broadcast_m4_event({
        "type": "engineering_workflow_dispatched",
        "workflow_id": res.get("workflow_id"),
        "status": res.get("status"),
        "project_id": project_id
    })
    return JSONResponse(res)

@app.get("/api/m6/workflows")
async def list_m6_workflows(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    project_id = request.query_params.get("project_id")
    workflows = engineering_org.engineering_workflow_engine.list_workflows(project_id=project_id)
    return JSONResponse({"success": True, "workflows": workflows})

@app.get("/api/m6/workflows/{workflow_id}")
async def get_m6_workflow(workflow_id: str, request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    wf = engineering_org.engineering_workflow_engine.get_workflow(workflow_id)
    if not wf:
        raise HTTPException(status_code=404, detail=f"Workflow '{workflow_id}' not found")
    return JSONResponse({"success": True, "workflow": wf})

@app.post("/api/m6/workflows/{workflow_id}/cancel")
async def cancel_m6_workflow(workflow_id: str, request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    res = engineering_org.engineering_workflow_engine.cancel_workflow(workflow_id)
    await broadcast_m4_event({
        "type": "engineering_workflow_cancelled",
        "workflow_id": workflow_id
    })
    return JSONResponse(res)

@app.post("/api/m6/emergency_stop")
async def m6_emergency_stop(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    res = engineering_org.engineering_workflow_engine.emergency_stop()
    await stop_owned_assistant_tasks()
    await broadcast_m4_event({
        "type": "emergency_stop",
        "state": "EMERGENCY_STOP",
        "message": "Emergency Stop Triggered across Engineering Organisation."
    })
    return JSONResponse(res)

# ----------------------------------------------------------------------
# Milestone M7: Autonomous Business Operations & Chief-of-Staff Endpoints
# ----------------------------------------------------------------------

def get_authenticated_principal(request: Request) -> str:
    """
    Resolves caller principal ID exclusively from server-side authenticated session
    or verified cryptographic token.

    P0 SECURITY FIX (Issue #25):
    - Never trusts client-controlled X-Orion-Principal-Id to spoof identity.
    - If a caller with an authenticated session attempts to pass X-Orion-Principal-Id
      that does not match their session's bound principal, HTTP 403 Forbidden is raised.
    - If a caller authenticates via direct DASHBOARD_TOKEN (X-Orion-Token / Bearer),
      arbitrary X-Orion-Principal-Id is rejected; they must create a session bound
      to that principal via /api/auth/session.
    """
    # 1. Check session cookie
    cookie_token = request.cookies.get("orion_session")
    if cookie_token and validate_session(cookie_token):
        session_principal = get_session_principal(cookie_token)
        if session_principal:
            client_header = request.headers.get("X-Orion-Principal-Id")
            if client_header and client_header.strip() != session_principal:
                raise HTTPException(
                    status_code=403,
                    detail=f"PRINCIPAL_SPOOFING_REJECTED: Client-supplied X-Orion-Principal-Id '{client_header.strip()}' does not match authenticated session principal '{session_principal}'."
                )
            return session_principal

    # 2. Check cryptographic AuthorityToken header if present
    auth_token_hdr = request.headers.get("X-Orion-Authority-Token")
    if auth_token_hdr:
        try:
            from filesystem_policy import verify_authority_token
            token_data = json.loads(auth_token_hdr) if isinstance(auth_token_hdr, str) else auth_token_hdr
            token_obj = verify_authority_token(token_data)
            if token_obj.authorized_by:
                return token_obj.authorized_by
        except Exception:
            pass

    # 3. Direct header token auth (e.g. X-Orion-Token or Bearer)
    raw_token = request.headers.get("X-Orion-Token")
    if not raw_token:
        auth_hdr = request.headers.get("Authorization")
        if auth_hdr and auth_hdr.startswith("Bearer "):
            raw_token = auth_hdr.split(" ", 1)[1].strip()

    if raw_token:
        client_header = request.headers.get("X-Orion-Principal-Id")
        claimed_id = client_header.strip() if client_header else None
        try:
            matched_principal = authenticate_principal_credential(raw_token, claimed_principal_id=claimed_id)
        except PermissionError as pe:
            raise HTTPException(status_code=403, detail=str(pe))

        if matched_principal:
            if claimed_id and claimed_id != matched_principal:
                raise HTTPException(
                    status_code=403,
                    detail=f"PRINCIPAL_SPOOFING_REJECTED: Client-supplied X-Orion-Principal-Id '{claimed_id}' does not match authenticated token principal '{matched_principal}'."
                )
            return matched_principal

    raise HTTPException(status_code=401, detail="Unauthorized: No valid session or token.")

# M10 project names are private namespaces underneath the authenticated principal.
def assistant_principal(request: Request) -> str:
    if request.headers.get("X-Orion-Authority-Token") or not check_dashboard_auth(request):
        raise HTTPException(status_code=401, detail="Dashboard session or credential required")
    return get_authenticated_principal(request)


assistant_service = configured_assistant_service


def assistant_project(project: str = Query("personal", pattern=r"^[a-zA-Z0-9_-]{1,64}$")):
    return project


document_work_slots = asyncio.Semaphore(2)
document_prefix = "/api/m10/documents"


async def run_document_work(action, *args):
    if document_work_slots.locked():
        raise HTTPException(status_code=503, detail="Document service busy")
    async with document_work_slots:
        return await execute_document_work(action, *args)


async def execute_document_work(action, *args):
    try:
        return await run_in_threadpool(action, *args)
    except DocumentNotFound:
        raise HTTPException(status_code=404, detail="Document not found") from None
    except AssistantRecordNotFound:
        raise HTTPException(status_code=404, detail="Assistant record not found") from None
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


async def read_assistant_request(request, limit):
    data = bytearray()
    try:
        async with asyncio.timeout(15):
            async for chunk in request.stream():
                if len(data) + len(chunk) > limit:
                    raise HTTPException(status_code=413, detail="Request exceeds the size limit")
                data.extend(chunk)
    except TimeoutError:
        raise HTTPException(status_code=408, detail="Request body timed out") from None
    return bytes(data)


async def index_document(request, principal, project, name, document_id=None):
    if document_work_slots.locked():
        raise HTTPException(status_code=503, detail="Document service busy")
    async with document_work_slots:
        data = await read_assistant_request(request, MAX_UPLOAD)
        return await execute_document_work(
            assistant_service().index, principal, project, name, data, document_id
        )


@app.post(document_prefix, status_code=201)
async def upload_document(
    request: Request, name: str = Query(min_length=1, max_length=180),
    principal: str = Depends(assistant_principal), project: str = Depends(assistant_project),
):
    return await index_document(request, principal, project, name)


@app.put(document_prefix + "/{document_id}")
async def replace_document(
    document_id: str, request: Request, name: str = Query(min_length=1, max_length=180),
    principal: str = Depends(assistant_principal), project: str = Depends(assistant_project),
):
    return await index_document(request, principal, project, name, document_id)


@app.get(document_prefix)
async def list_documents(
    response: Response, principal: str = Depends(assistant_principal), project: str = Depends(assistant_project),
):
    response.headers["Cache-Control"] = "no-store"
    return await run_document_work(assistant_service().list_documents, principal, project)


@app.delete(document_prefix + "/{document_id}", status_code=204)
async def delete_document(
    document_id: str, principal: str = Depends(assistant_principal),
    project: str = Depends(assistant_project),
):
    await run_document_work(assistant_service().delete, principal, project, document_id)
    return Response(status_code=204)


class DocumentQuestion(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: str = Field(min_length=1, max_length=MAX_QUERY)


@app.post("/api/m10/assistant/documents/answer")
async def answer_document_question(
    request: Request, response: Response, principal: str = Depends(assistant_principal),
    project: str = Depends(assistant_project),
):
    if document_work_slots.locked():
        raise HTTPException(status_code=503, detail="Document service busy")
    async with document_work_slots:
        body = await read_assistant_request(request, 8192)
        try:
            query = DocumentQuestion.model_validate_json(body)
        except ValidationError:
            raise HTTPException(status_code=422, detail="Expected a JSON question of 1–400 characters") from None
        response.headers["Cache-Control"] = "no-store"
        return await execute_document_work(assistant_service().answer, principal, project, query.question)


assistant_prefix = "/api/m10/assistant"
conversation_slots = asyncio.Semaphore(2)
active_conversations: set[AssistantSession] = set()
session_pattern = r"^[0-9a-f]{32}$"
Principal = Annotated[str, Depends(assistant_principal)]
AssistantProject = Annotated[str, Depends(assistant_project)]
MemoryKind = Literal["preference", "fact", "project_context", "task_reference"]


def memory_scope(principal: Principal, project: AssistantProject, session_id: str | None = Query(None, pattern=session_pattern)):
    return AssistantSession(principal, project, session_id or "")


def conversation_scope(principal: Principal, project: AssistantProject, session_id: str = Query(pattern=session_pattern)):
    return AssistantSession(principal, project, session_id)


MemoryScope = Annotated[AssistantSession, Depends(memory_scope)]
ConversationScope = Annotated[AssistantSession, Depends(conversation_scope)]


async def assistant_json(request, schema):
    body = await read_assistant_request(request, 16_384)
    try:
        return schema.model_validate_json(body)
    except ValidationError:
        # Pydantic's default error can echo the rejected input.
        raise HTTPException(status_code=422, detail="Invalid assistant request") from None


class SessionSettings(AssistantInput):
    auto_memory: bool


class MemoryKey(AssistantInput):
    kind: MemoryKind
    key: str = Field(min_length=1, max_length=64)


class MemoryWrite(MemoryKey):
    value: str = Field(min_length=1, max_length=MAX_MEMORY_VALUE)


class ConversationInput(AssistantInput):
    message: str = Field(min_length=1, max_length=MAX_MESSAGE)


@app.post(assistant_prefix + "/sessions", status_code=201)
async def create_assistant_session(principal: Principal, project: AssistantProject):
    return await run_document_work(assistant_service().memory.create_session, principal, project)


@app.get(assistant_prefix + "/sessions")
async def list_assistant_sessions(principal: Principal, project: AssistantProject):
    return await run_document_work(assistant_service().memory.list_sessions, principal, project)


@app.patch(assistant_prefix + "/sessions")
async def update_assistant_session(request: Request, scope: ConversationScope):
    settings = await assistant_json(request, SessionSettings)
    return await run_document_work(assistant_service().memory.set_auto_memory, scope, settings.auto_memory)


@app.delete(assistant_prefix + "/sessions", status_code=204)
async def delete_assistant_session(scope: ConversationScope):
    await run_document_work(assistant_service().memory.delete_session, scope)
    return Response(status_code=204)


@app.get(assistant_prefix + "/history")
async def assistant_history(scope: ConversationScope):
    return await run_document_work(assistant_service().memory.history, scope)


@app.get(assistant_prefix + "/memory")
async def list_assistant_memory(scope: MemoryScope):
    return await run_document_work(assistant_service().memory.list_records, scope)


@app.put(assistant_prefix + "/memory")
async def remember_assistant_memory(request: Request, scope: MemoryScope):
    record = await assistant_json(request, MemoryWrite)
    return await run_document_work(assistant_service().memory.remember, scope, record.kind, record.key, record.value)


@app.delete(assistant_prefix + "/memory", status_code=204)
async def forget_assistant_memory(request: Request, scope: MemoryScope):
    record = await assistant_json(request, MemoryKey)
    await run_document_work(assistant_service().memory.forget, scope, record.kind, record.key)
    return Response(status_code=204)


@app.post(assistant_prefix + "/recall")
async def recall_assistant_memory(request: Request, scope: MemoryScope):
    record = await assistant_json(request, MemoryKey)
    return await run_document_work(assistant_service().recall_memory, scope, record.kind, record.key)


@app.post(assistant_prefix + "/conversation/documents")
async def conversation_document_lookup(request: Request, scope: ConversationScope):
    query = await assistant_json(request, DocumentQuestion)
    return await run_document_work(assistant_service().conversation_documents, scope, query.question)


@app.post(assistant_prefix + "/conversation")
async def converse_with_assistant(request: Request, scope: ConversationScope):
    if scope in active_conversations:
        raise HTTPException(status_code=409, detail="A conversation turn is already in progress")
    if conversation_slots.locked():
        raise HTTPException(status_code=503, detail="Conversation service busy")
    async with conversation_slots:
        active_conversations.add(scope)
        try:
            query = await assistant_json(request, ConversationInput)
            receipt = await assistant_service().converse(scope, query.message)
        except AssistantRecordNotFound:
            raise HTTPException(status_code=404, detail="Assistant record not found") from None
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from None
        finally:
            active_conversations.remove(scope)
    status = {
        "model_response": 200, "model_timeout": 504,
        "model_unavailable": 503, "model_response_rejected": 502,
    }[receipt["status"]]
    return JSONResponse(receipt, status_code=status)


research_slots = asyncio.Semaphore(2)


@app.post(assistant_prefix + "/research")
async def assistant_research(request: Request, scope: ConversationScope):
    if research_slots.locked():
        raise HTTPException(status_code=503, detail="Research service busy")
    async with research_slots:
        query = await assistant_json(request, ResearchInput)
        try:
            result = await assistant_service().research(
                scope, query.question, query.public_query, query.source_urls, query.document_ids,
            )
        except (AssistantRecordNotFound, DocumentNotFound):
            raise HTTPException(status_code=404, detail="Assistant session or document not found") from None
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from None
    status = {
        "provider_unavailable": 503, "provider_not_configured": 503, "provider_blocked": 503,
        "research_unavailable": 503, "research_timeout": 504, "sources_unavailable": 502,
    }.get(result["status"], 200)
    return JSONResponse(result, status_code=status)


async def owned_task_work(action, *args):
    try:
        return await run_in_threadpool(action, *args)
    except (AssistantRecordNotFound, OwnedTaskNotFound):
        raise HTTPException(status_code=404, detail="Assistant task or session not found") from None
    except TaskRequestConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


@app.post(assistant_prefix + "/tasks", status_code=202)
async def create_assistant_task(request: Request, scope: ConversationScope):
    parameters = await assistant_json(request, AssistantTaskInput)
    supervisor = assistant_service().supervisor
    return await owned_task_work(
        supervisor.create, scope, [step.model_dump() for step in parameters.steps], parameters.request_key,
    )


@app.get(assistant_prefix + "/tasks")
async def list_assistant_tasks(scope: ConversationScope):
    return await owned_task_work(assistant_service().supervisor.store.list, scope)


@app.get(assistant_prefix + "/tasks/{task_id}")
async def inspect_assistant_task(task_id: str, scope: ConversationScope):
    return await owned_task_work(assistant_service().supervisor.store.inspect, scope, task_id)


@app.post(assistant_prefix + "/tasks/{task_id}/cancel")
async def cancel_assistant_task(task_id: str, scope: ConversationScope):
    return await owned_task_work(assistant_service().supervisor.store.cancel, scope, task_id)


class ApprovalDecision(AssistantInput):
    decision: Literal["approve", "deny"]
    preview_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class ApprovalResume(AssistantInput):
    grant: dict


def require_local_approver(request: Request, scope: AssistantSession):
    try:
        local = request.client is not None and ipaddress.ip_address(request.client.host).is_loopback
    except ValueError:
        local = False
    forwarded = any(name in request.headers for name in ("Forwarded", "X-Forwarded-For", "X-Real-IP"))
    if not local or forwarded or PRINCIPAL_METADATA.get(scope.principal, {}).get("role") != "OWNER":
        raise HTTPException(status_code=403, detail="Local authenticated owner approval required")


@app.get(assistant_prefix + "/approvals")
async def list_assistant_approvals(scope: ConversationScope):
    return await owned_task_work(assistant_service().supervisor.store.list_operations, scope)


@app.get(assistant_prefix + "/approvals/{operation_id}")
async def inspect_assistant_approval(operation_id: str, scope: ConversationScope):
    return await owned_task_work(assistant_service().supervisor.store.inspect_operation, scope, operation_id)


@app.post(assistant_prefix + "/approvals/{operation_id}/decision")
async def decide_assistant_approval(operation_id: str, request: Request, scope: ConversationScope):
    require_local_approver(request, scope)
    decision = await assistant_json(request, ApprovalDecision)
    service = assistant_service()
    await owned_task_work(service.memory.require_session, scope)
    result = await owned_task_work(
        service.supervisor.store.decide_operation, scope, operation_id, decision.preview_sha256, decision.decision,
    )
    security_audit.log_security_event("M10_APPROVAL_DECISION", "INFO", "M10_ASSISTANT",
                                      {"operation_id": operation_id}, result["status"])
    return result


@app.post(assistant_prefix + "/approvals/{operation_id}/resume", status_code=202)
async def resume_assistant_approval(operation_id: str, request: Request, scope: ConversationScope):
    require_local_approver(request, scope)
    resume = await assistant_json(request, ApprovalResume)
    service = assistant_service()
    await owned_task_work(service.memory.require_session, scope)
    result = await owned_task_work(service.supervisor.store.resume_operation, scope, operation_id, resume.grant)
    security_audit.log_security_event("M10_APPROVAL_REDEEMED", "INFO", "M10_ASSISTANT",
                                      {"operation_id": operation_id}, "redeemed")
    return result


class TelegramBindingInput(AssistantInput):
    bot_id: int = Field(gt=0, lt=2**52)
    user_id: int = Field(gt=0, lt=2**52)
    chat_id: int = Field(gt=0, lt=2**52)


@app.put("/api/m10/telegram/binding")
async def bind_telegram_owner(request: Request, scope: ConversationScope):
    require_local_approver(request, scope)
    binding = await assistant_json(request, TelegramBindingInput)
    await owned_task_work(assistant_service().memory.require_session, scope)
    try:
        return await run_in_threadpool(
            configured_telegram_state().bind, scope, binding.bot_id, binding.user_id, binding.chat_id,
        )
    except PermissionError:
        raise HTTPException(status_code=403, detail="Telegram binding cannot be changed by this principal") from None


@app.get("/api/m10/telegram/binding")
async def inspect_telegram_owner(request: Request, scope: ConversationScope):
    require_local_approver(request, scope)
    row = await run_in_threadpool(configured_telegram_state().binding)
    if row and (row["principal"], row["project"], row["session_id"]) == scope.coordinates():
        return row
    raise HTTPException(status_code=404, detail="Telegram binding not found")


@app.delete("/api/m10/telegram/binding", status_code=204)
async def remove_telegram_owner(request: Request, scope: ConversationScope):
    require_local_approver(request, scope)
    await run_in_threadpool(configured_telegram_state().unbind, scope)
    return Response(status_code=204)


def enforce_tenant_access(request: Request, company_id: Optional[str] = None, project_id: Optional[str] = None) -> str:
    """
    Enforces per-principal tenant authorization across all M7 endpoints.
    Returns authenticated principal_id, or raises HTTPException(403).
    Caller-supplied role strings in headers or body are strictly ignored for tenant boundaries.
    """
    principal_id = get_authenticated_principal(request)
    sys_m7 = business_operations.get_business_operations_system()
    try:
        sys_m7.registry.validate_principal_access(principal_id=principal_id, company_id=company_id, project_id=project_id)
    except PermissionError as pe:
        raise HTTPException(status_code=403, detail=str(pe))
    return principal_id

@app.get("/api/m7/business/status")
async def get_m7_business_status(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    sys_m7 = business_operations.get_business_operations_system()
    status_data = sys_m7.get_system_status()
    return JSONResponse({"success": True, "status": status_data})

@app.get("/api/m7/companies")
async def list_m7_companies(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    principal_id = get_authenticated_principal(request)
    sys_m7 = business_operations.get_business_operations_system()
    auth_comp_ids = sys_m7.registry.list_authorized_companies(principal_id)
    if not auth_comp_ids:
        return JSONResponse({"success": True, "companies": []})
    placeholders = ",".join("?" for _ in auth_comp_ids)
    rows = sys_m7.conn.execute(f"SELECT * FROM companies WHERE company_id IN ({placeholders}) ORDER BY created_at ASC", auth_comp_ids).fetchall()
    companies = [dict(r) for r in rows]
    return JSONResponse({"success": True, "companies": companies})

@app.post("/api/m7/companies")
async def register_m7_company(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    principal_id = get_authenticated_principal(request)
    body = await request.json()
    sys_m7 = business_operations.get_business_operations_system()
    comp = sys_m7.registry.register_company(
        company_id=body.get("company_id", f"comp_{secrets.token_hex(4)}"),
        name=body.get("name", "New Venture"),
        industry=body.get("industry", "Software & Technology"),
        description=body.get("description", ""),
        settings=body.get("settings", {}),
        owner_principal_id=principal_id
    )
    return JSONResponse({"success": True, "company": comp.to_dict()})

@app.get("/api/m7/projects")
async def list_m7_projects(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    principal_id = get_authenticated_principal(request)
    company_id = request.query_params.get("company_id")
    if company_id:
        enforce_tenant_access(request, company_id=company_id)
    sys_m7 = business_operations.get_business_operations_system()
    projects = sys_m7.registry.list_projects(company_id=company_id, principal_id=principal_id)
    return JSONResponse({"success": True, "projects": [p.to_dict() for p in projects]})

@app.post("/api/m7/projects")
async def register_m7_project(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    body = await request.json()
    company_id = body.get("company_id", "comp_zenith")
    enforce_tenant_access(request, company_id=company_id)
    sys_m7 = business_operations.get_business_operations_system()
    try:
        proj = sys_m7.registry.register_project(
            project_id=body.get("project_id", f"proj_{secrets.token_hex(4)}"),
            company_id=company_id,
            name=body.get("name", "Zenith"),
            description=body.get("description", ""),
            owner=body.get("owner", "Founder & CEO"),
            budget_usd=float(body.get("budget_usd", 10000.0)),
            operating_cadence=body.get("operating_cadence", business_operations.CadenceType.WEEKLY_BUSINESS_REVIEW.value),
            metadata=body.get("metadata", {})
        )
        return JSONResponse({"success": True, "project": proj.to_dict()})
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/api/m7/projects/active")
async def set_m7_active_project(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    body = await request.json()
    project_id = body.get("project_id")
    enforce_tenant_access(request, project_id=project_id)
    sys_m7 = business_operations.get_business_operations_system()
    try:
        sys_m7.registry.set_active_project(project_id)
        return JSONResponse({"success": True, "active_project_id": project_id})
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/api/m7/planning/goals")
async def create_m7_goal(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    body = await request.json()
    project_id = body.get("project_id", "proj_zenith")
    enforce_tenant_access(request, project_id=project_id)
    sys_m7 = business_operations.get_business_operations_system()
    sys_m7.check_emergency_stop()
    try:
        goal, milestones = sys_m7.planner.create_goal_from_objective(
            project_id=project_id,
            objective_text=body.get("objective", "Launch Onboarding Flow Redesign"),
            target_metric=body.get("target_metric", "Day-7 Retention"),
            target_value=float(body.get("target_value", 25.0)),
            current_value=float(body.get("current_value", 18.0)),
            deadline_days=int(body.get("deadline_days", 30))
        )
        return JSONResponse({
            "success": True,
            "goal": goal.to_dict(),
            "milestones": [m.to_dict() for m in milestones]
        })
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/api/m7/planning/milestones")
async def list_m7_milestones(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    project_id = request.query_params.get("project_id", "proj_zenith")
    enforce_tenant_access(request, project_id=project_id)
    sys_m7 = business_operations.get_business_operations_system()
    ms = sys_m7.planner.list_milestones(project_id=project_id)
    return JSONResponse({"success": True, "milestones": [m.to_dict() for m in ms]})

@app.post("/api/m7/research/competitor")
async def analyze_m7_competitor(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    body = await request.json()
    project_id = body.get("project_id", "proj_zenith")
    enforce_tenant_access(request, project_id=project_id)
    sys_m7 = business_operations.get_business_operations_system()
    sys_m7.check_emergency_stop()
    try:
        insight = sys_m7.research.analyze_competitor(
            project_id=project_id,
            competitor_name=body.get("competitor_name", "FocusMate"),
            target_domain=body.get("target_domain", "deep-work"),
            public_source_data=body.get("source_data"),
            allow_offline_fallback=body.get("allow_offline_fallback", False)
        )
        return JSONResponse({"success": True, "insight": insight.to_dict()})
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/api/m7/research/insights")
async def list_m7_insights(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    project_id = request.query_params.get("project_id", "proj_zenith")
    enforce_tenant_access(request, project_id=project_id)
    sys_m7 = business_operations.get_business_operations_system()
    insights = sys_m7.research.list_insights(project_id=project_id)
    return JSONResponse({"success": True, "insights": [i.to_dict() for i in insights]})

@app.post("/api/m7/analytics/ingest")
async def ingest_m7_analytics(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    body = await request.json()
    project_id = body.get("project_id", "proj_zenith")
    enforce_tenant_access(request, project_id=project_id)
    sys_m7 = business_operations.get_business_operations_system()
    sys_m7.check_emergency_stop()
    try:
        res = sys_m7.analytics.ingest_sessions_csv(
            project_id=project_id,
            csv_content=body.get("csv_content", ""),
            is_synthetic_fixture=body.get("is_synthetic_fixture", False)
        )
        return JSONResponse({"success": True, "analytics": res})
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/api/m7/analytics/kpis")
async def list_m7_kpis(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    project_id = request.query_params.get("project_id", "proj_zenith")
    enforce_tenant_access(request, project_id=project_id)
    sys_m7 = business_operations.get_business_operations_system()
    kpis = sys_m7.analytics.list_kpis(project_id=project_id)
    return JSONResponse({"success": True, "kpis": [k.to_dict() for k in kpis]})

@app.post("/api/m7/support/tickets")
async def triage_m7_ticket(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    body = await request.json()
    project_id = body.get("project_id", "proj_zenith")
    enforce_tenant_access(request, project_id=project_id)
    sys_m7 = business_operations.get_business_operations_system()
    sys_m7.check_emergency_stop()
    try:
        ticket = sys_m7.support.triage_ticket(
            project_id=project_id,
            customer_id=body.get("customer_id", "cust_101"),
            customer_email=body.get("customer_email", "user@example.com"),
            subject=body.get("subject", "Issue with focus session"),
            body=body.get("body", "Unable to complete session.")
        )
        return JSONResponse({"success": True, "ticket": ticket.to_dict()})
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/api/m7/support/tickets")
async def list_m7_tickets(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    project_id = request.query_params.get("project_id", "proj_zenith")
    enforce_tenant_access(request, project_id=project_id)
    sys_m7 = business_operations.get_business_operations_system()
    tickets = sys_m7.support.list_tickets(project_id=project_id)
    return JSONResponse({"success": True, "tickets": [t.to_dict() for t in tickets]})

@app.post("/api/m7/documents/wbr")
async def generate_m7_wbr(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    body = await request.json()
    project_id = body.get("project_id", "proj_zenith")
    enforce_tenant_access(request, project_id=project_id)
    sys_m7 = business_operations.get_business_operations_system()
    sys_m7.check_emergency_stop()
    proj = sys_m7.registry.get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found.")
    kpis = sys_m7.analytics.list_kpis(project_id)
    milestones = sys_m7.planner.list_milestones(project_id)
    insights = sys_m7.research.list_insights(project_id)
    doc = sys_m7.writer.generate_weekly_business_review(proj, kpis, milestones, insights)
    return JSONResponse({"success": True, "document": doc.to_dict()})

@app.post("/api/m7/documents/memo")
async def generate_m7_memo(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    body = await request.json()
    project_id = body.get("project_id", "proj_zenith")
    enforce_tenant_access(request, project_id=project_id)
    sys_m7 = business_operations.get_business_operations_system()
    sys_m7.check_emergency_stop()
    proj = sys_m7.registry.get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found.")
    doc = sys_m7.writer.generate_decision_memo(
        project=proj,
        title=body.get("title", "Strategic Option Memo"),
        context=body.get("context", "Evaluation of platform onboarding architecture"),
        options=body.get("options", []),
        recommended_option=body.get("recommended_option", "Option A")
    )
    return JSONResponse({"success": True, "document": doc.to_dict()})

@app.get("/api/m7/approvals")
async def list_m7_approvals(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    principal_id = get_authenticated_principal(request)
    project_id = request.query_params.get("project_id")
    sys_m7 = business_operations.get_business_operations_system()
    if project_id:
        enforce_tenant_access(request, project_id=project_id)
        approvals = sys_m7.approvals.list_pending_approvals(project_id=project_id)
    else:
        auth_companies = sys_m7.registry.list_authorized_companies(principal_id)
        all_apps = sys_m7.approvals.list_pending_approvals()
        approvals = []
        for a in all_apps:
            proj = sys_m7.registry.get_project(a.project_id)
            if proj and proj.company_id in auth_companies:
                approvals.append(a)
    return JSONResponse({"success": True, "pending_approvals": [a.to_dict() for a in approvals]})

@app.post("/api/m7/approvals/stage")
async def stage_m7_approval(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    body = await request.json()
    project_id = body.get("project_id", "proj_zenith")
    enforce_tenant_access(request, project_id=project_id)
    sys_m7 = business_operations.get_business_operations_system()
    sys_m7.check_emergency_stop()
    try:
        approval = sys_m7.approvals.stage_outbound_action(
            project_id=project_id,
            action_type=body.get("action_type", "EMAIL_DISPATCH"),
            target=body.get("target", "user@example.com"),
            payload=body.get("payload", {}),
            idempotency_key=body.get("idempotency_key", f"idemp_{secrets.token_hex(6)}")
        )
        return JSONResponse({"success": True, "pending_approval": approval.to_dict()})
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/api/m7/approvals/{approval_id}/dispatch")
async def dispatch_m7_approval(approval_id: str, request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    sys_m7 = business_operations.get_business_operations_system()
    appr_row = sys_m7.conn.execute("SELECT project_id FROM pending_approvals WHERE approval_id = ?", (approval_id,)).fetchone()
    if not appr_row:
        raise HTTPException(status_code=404, detail=f"Approval '{approval_id}' not found.")
    enforce_tenant_access(request, project_id=appr_row["project_id"])
    body = await request.json()
    authority_token = body.get("authority_token")
    caller_role = body.get("caller_role", "SUPERVISOR")
    if not authority_token:
        raise HTTPException(status_code=400, detail="Missing required authority_token dictionary.")
    sys_m7.check_emergency_stop()
    try:
        res = sys_m7.approvals.approve_and_dispatch(
            approval_id=approval_id,
            authority_token_dict=authority_token,
            caller_role=caller_role
        )
        return JSONResponse(res)
    except PermissionError as pe:
        raise HTTPException(status_code=403, detail=str(pe))
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/api/m7/approvals/{approval_id}/reject")
async def reject_m7_approval(approval_id: str, request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    sys_m7 = business_operations.get_business_operations_system()
    appr_row = sys_m7.conn.execute("SELECT project_id FROM pending_approvals WHERE approval_id = ?", (approval_id,)).fetchone()
    if not appr_row:
        raise HTTPException(status_code=404, detail=f"Approval '{approval_id}' not found.")
    enforce_tenant_access(request, project_id=appr_row["project_id"])
    body = await request.json()
    reason = body.get("reason", "Operator rejected request")
    try:
        sys_m7.approvals.reject_action(approval_id=approval_id, reason=reason)
        return JSONResponse({"success": True, "approval_id": approval_id, "status": "DENIED"})
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/api/m7/delegation/engineering")
async def delegate_m7_engineering(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    body = await request.json()
    project_id = body.get("project_id", "proj_zenith")
    enforce_tenant_access(request, project_id=project_id)
    sys_m7 = business_operations.get_business_operations_system()
    sys_m7.check_emergency_stop()
    try:
        res = sys_m7.delegator.delegate_engineering_task(
            project_id=project_id,
            task_title=body.get("task_title", "Implement feature"),
            feature_prompt=body.get("feature_prompt", "Scaffold module"),
            target_repo_path=body.get("target_repo_path", "/tmp/demo_repo"),
            operator_authority_token=body.get("operator_authority_token"),
            acceptance_tests=body.get("acceptance_tests"),
            allow_remote_push=body.get("allow_remote_push", False),
            allow_demo_fixture=body.get("allow_demo_fixture", False),
            idempotency_key=body.get("idempotency_key")
        )
        return JSONResponse({"success": True, "delegation_result": res})
    except PermissionError as pe:
        raise HTTPException(status_code=403, detail=str(pe))
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/api/m7/cadence/trigger")
async def trigger_m7_cadence(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    sys_m7 = business_operations.get_business_operations_system()
    sys_m7.check_emergency_stop()
    triggered = sys_m7.cadence.trigger_due_cadences()
    return JSONResponse({"success": True, "triggered_cadences": triggered})

@app.post("/api/m7/emergency_stop")
async def m7_emergency_stop(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    body = await request.json() if request.headers.get("content-type") == "application/json" else {}
    reason = body.get("reason", "Operator tripped Chief-of-Staff emergency stop")
    sys_m7 = business_operations.get_business_operations_system()
    sys_m7.trip_emergency_stop(reason)
    await broadcast_m4_event({
        "type": "emergency_stop",
        "state": "EMERGENCY_STOP",
        "message": f"M7 Business Operations Emergency Stop Tripped: {reason}"
    })
    return JSONResponse({"success": True, "status": "HALTED", "reason": reason})

@app.post("/api/m7/emergency_stop/reset")
async def m7_emergency_stop_reset(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    sys_m7 = business_operations.get_business_operations_system()
    sys_m7.reset_emergency_stop()
    await broadcast_m4_event({
        "type": "emergency_stop_reset",
        "state": "OPERATIONAL",
        "message": "M7 Business Operations Emergency Stop Reset to Operational."
    })
    return JSONResponse({"success": True, "status": "OPERATIONAL"})


# =========================================================================
# Milestone M8: Controlled Capability Expansion & Self-Improvement Routes
# =========================================================================

@app.get("/api/m8/capabilities")
def m8_list_capabilities(request: Request, category: Optional[str] = None, status: Optional[str] = None):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    sys_m8 = capability_expansion.get_capability_expansion_system()
    caps = sys_m8.inventory.list_capabilities(category=category, status=status)
    return JSONResponse({"capabilities": [c.to_dict() for c in caps]})


@app.get("/api/m8/capabilities/{capability_id}")
def m8_get_capability(request: Request, capability_id: str):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    sys_m8 = capability_expansion.get_capability_expansion_system()
    cap = sys_m8.inventory.get_capability(capability_id)
    if not cap:
        raise HTTPException(status_code=404, detail="Capability not found")
    return JSONResponse(cap.to_dict())


@app.post("/api/m8/gap_analysis")
async def m8_gap_analysis(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    body = await request.json() if request.headers.get("content-type") == "application/json" else {}
    req_text = body.get("request", "")
    sys_m8 = capability_expansion.get_capability_expansion_system()
    res = sys_m8.gap_analyzer.analyze_gap(req_text)
    return JSONResponse(res.to_dict())


@app.post("/api/m8/propose")
async def m8_propose_capability(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    body = await request.json() if request.headers.get("content-type") == "application/json" else {}
    cap_id = body.get("capability_id", "utility.rfc4122_uuidv7")
    prompt = body.get("prompt", "")
    scopes = body.get("permission_scopes", ["runtime:execute"])
    sys_m8 = capability_expansion.get_capability_expansion_system()
    if cap_id == "utility.rfc4122_uuidv7":
        code, manifest = sys_m8.generator.generate_uuidv7_adapter()
    else:
        try:
            code, manifest = sys_m8.generator.generate_custom_adapter(cap_id, prompt, scopes)
        except PermissionError as pe:
            return JSONResponse({"error": str(pe)}, status_code=403)
    return JSONResponse({"manifest": manifest.to_dict(), "code_preview": code[:500]})


@app.post("/api/m8/evaluate")
async def m8_evaluate_capability(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    body = await request.json() if request.headers.get("content-type") == "application/json" else {}
    cap_id = body.get("capability_id", "utility.rfc4122_uuidv7")
    sys_m8 = capability_expansion.get_capability_expansion_system()
    code, manifest = sys_m8.generator.generate_uuidv7_adapter()
    eval_res = sys_m8.evaluator.evaluate_uuidv7_capability(code, manifest)
    return JSONResponse(eval_res.to_dict())


@app.get("/api/m8/approvals")
def m8_list_approvals(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    sys_m8 = capability_expansion.get_capability_expansion_system()
    cursor = sys_m8.conn.cursor()
    cursor.execute("SELECT * FROM capability_approvals ORDER BY created_at DESC LIMIT 50")
    rows = [dict(r) for r in cursor.fetchall()]
    return JSONResponse({"approvals": rows})


@app.post("/api/m8/approvals/{approval_id}/decide")
async def m8_decide_approval(request: Request, approval_id: str):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    body = await request.json() if request.headers.get("content-type") == "application/json" else {}
    decision = body.get("decision", "APPROVED")
    token = body.get("operator_token", "")
    decided_by = body.get("decided_by", "operator")
    sys_m8 = capability_expansion.get_capability_expansion_system()
    try:
        res = sys_m8.approval_gate.decide_approval(approval_id, decision, token, decided_by)
        return JSONResponse(res)
    except PermissionError as pe:
        return JSONResponse({"error": str(pe)}, status_code=403)
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=400)


@app.post("/api/m8/rollback")
async def m8_rollback(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    body = await request.json() if request.headers.get("content-type") == "application/json" else {}
    rollout_id = body.get("rollout_id")
    reason = body.get("reason", "Operator requested rollback")
    if not rollout_id:
        return JSONResponse({"error": "rollout_id is required"}, status_code=400)
    sys_m8 = capability_expansion.get_capability_expansion_system()
    try:
        res = sys_m8.rollout_pipeline.rollback(rollout_id, reason)
        return JSONResponse(res)
    except KeyError as ke:
        return JSONResponse({"error": str(ke)}, status_code=404)


@app.get("/api/m8/improvement/report")
def m8_improvement_report(request: Request, iterations: int = 100):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    sys_m8 = capability_expansion.get_capability_expansion_system()
    report = sys_m8.improvement_engine.benchmark_index_optimization(iterations=iterations)
    return JSONResponse(report.to_dict())


@app.post("/api/m8/demo/e2e_uuidv7")
async def m8_demo_e2e_uuidv7(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    body = await request.json() if request.headers.get("content-type") == "application/json" else {}
    token = body.get("operator_token") or body.get("authority_token")
    sys_m8 = capability_expansion.get_capability_expansion_system()
    if not token or (isinstance(token, str) and not token.startswith("{")):
        from filesystem_policy import AuthorityToken
        _, m = sys_m8.generator.generate_uuidv7_adapter()
        token = AuthorityToken.create(
            principal_id="Sir",
            role="OWNER",
            ttl_seconds=300,
            action="CAPABILITY_APPROVAL",
            target=f"{m.capability_id}:{m.integrity_hash}"
        )
    try:
        res = sys_m8.execute_e2e_uuidv7_demo(token)
        return JSONResponse(res)
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=400)


@app.post("/api/m8/demo/e2e_json_normalizer")
async def m8_demo_e2e_json_normalizer(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    body = await request.json() if request.headers.get("content-type") == "application/json" else {}
    token = body.get("operator_token") or body.get("authority_token")
    sys_m8 = capability_expansion.get_capability_expansion_system()
    if not token or (isinstance(token, str) and not token.startswith("{")):
        from filesystem_policy import AuthorityToken
        _, m = sys_m8.generator.generate_custom_adapter(
            capability_id="utility.json_normalizer",
            prompt="Implement an autonomous JsonNormalizer utility in json_normalizer.py supporting recursive key sorting, null stripping, canonical datetime/float formatting, and circular reference error CIRCULAR_REFERENCE_DETECTED",
            scopes=["runtime:text:process", "runtime:utility:crypto_random"],
            target_filename="json_normalizer.py"
        )
        token = AuthorityToken.create(
            principal_id="Sir",
            role="OWNER",
            ttl_seconds=300,
            action="CAPABILITY_APPROVAL",
            target=f"{m.capability_id}:{m.integrity_hash}"
        )
    try:
        res = sys_m8.execute_e2e_json_normalizer_demo(token)
        return JSONResponse(res)
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=400)


# ----------------------------------------------------------------------
# Multilingual Language Intelligence Endpoints (Issue #16 / Issue #19)
# ----------------------------------------------------------------------

@app.get("/api/language/preferences")
async def get_language_preferences(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    prefs = language_intelligence.language_policy.get_preferences()
    return JSONResponse({"success": True, "preferences": prefs.to_dict()})

@app.post("/api/language/preferences")
async def update_language_preferences(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON")

    updated = language_intelligence.language_policy.update_preferences(
        default_language=body.get("default_language"),
        reply_mode=body.get("reply_mode"),
        current_session_language=body.get("current_session_language"),
        voice_language=body.get("voice_language"),
        preferred_native_voice=body.get("preferred_native_voice"),
        translation_mode=body.get("translation_mode")
    )
    await broadcast_m4_event({
        "type": "language_preferences_updated",
        "preferences": updated.to_dict()
    })
    return JSONResponse({"success": True, "preferences": updated.to_dict()})

@app.post("/api/language/detect")
async def detect_utterance_language(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON")
    text = body.get("text", "")
    res = language_intelligence.detect_language(text)
    return JSONResponse({"success": True, "detection": res.to_dict()})

@app.post("/api/language/translate")
async def translate_endpoint(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON")
    text = body.get("text", "").strip()
    target_lang = body.get("target_language", "english").strip()
    source_lang = body.get("source_language")

    res = language_intelligence.translate_text(text, target_lang, source_lang)
    if not res.get("success"):
        return JSONResponse(res, status_code=400)
    return JSONResponse(res)

@app.get("/api/language/capabilities")
async def get_language_capabilities(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    matrix = {
        k: v.to_dict()
        for k, v in language_intelligence.get_runtime_provider_matrix().items()
    }
    return JSONResponse({"success": True, "capabilities": matrix})


# ----------------------------------------------------------------------
# AI/ML Experimentation Pipeline Endpoints (Issue #31 Milestone M9)
# ----------------------------------------------------------------------

@app.post("/api/ml/experiments/classification")
async def run_ml_classification(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON")

    csv_text = body.get("csv_data", "").strip()
    target_column = body.get("target_column", "").strip()
    name = body.get("name", "classification_experiment")
    timestamp_column = body.get("timestamp_column")
    test_ratio = float(body.get("test_ratio", 0.25))
    hyperparameters = body.get("hyperparameters")
    provenance = body.get("data_provenance", "LIVE_VERIFIED")

    if not csv_text or not target_column:
        raise HTTPException(status_code=400, detail="csv_data and target_column are required.")

    try:
        pipe = ml_experimentation.get_ml_pipeline()
        record = pipe.run_classification_experiment(
            csv_text=csv_text,
            target_column=target_column,
            name=name,
            timestamp_column=timestamp_column,
            test_ratio=test_ratio,
            hyperparameters=hyperparameters,
            provenance=provenance
        )
        return JSONResponse({"success": True, "experiment": record.to_dict()})
    except ml_experimentation.LeakageDetectedError as e:
        return JSONResponse({"success": False, "error": str(e), "code": "LEAKAGE_DETECTED"}, status_code=400)
    except ml_experimentation.DatasetValidationError as e:
        return JSONResponse({"success": False, "error": str(e), "code": "DATASET_VALIDATION_ERROR"}, status_code=400)
    except Exception as e:
        return JSONResponse({"success": False, "error": str(e)}, status_code=500)

@app.post("/api/ml/experiments/regression")
async def run_ml_regression(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON")

    csv_text = body.get("csv_data", "").strip()
    target_column = body.get("target_column", "").strip()
    name = body.get("name", "quant_regression_experiment")
    timestamp_column = body.get("timestamp_column")
    test_ratio = float(body.get("test_ratio", 0.25))
    hyperparameters = body.get("hyperparameters")
    provenance = body.get("data_provenance", "LIVE_VERIFIED")

    if not csv_text or not target_column:
        raise HTTPException(status_code=400, detail="csv_data and target_column are required.")

    try:
        pipe = ml_experimentation.get_ml_pipeline()
        record = pipe.run_regression_experiment(
            csv_text=csv_text,
            target_column=target_column,
            name=name,
            timestamp_column=timestamp_column,
            test_ratio=test_ratio,
            hyperparameters=hyperparameters,
            provenance=provenance
        )
        return JSONResponse({"success": True, "experiment": record.to_dict()})
    except ml_experimentation.LeakageDetectedError as e:
        return JSONResponse({"success": False, "error": str(e), "code": "LEAKAGE_DETECTED"}, status_code=400)
    except ml_experimentation.DatasetValidationError as e:
        return JSONResponse({"success": False, "error": str(e), "code": "DATASET_VALIDATION_ERROR"}, status_code=400)
    except Exception as e:
        return JSONResponse({"success": False, "error": str(e)}, status_code=500)

@app.get("/api/ml/experiments/{experiment_id}")
async def get_ml_experiment(request: Request, experiment_id: str):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    pipe = ml_experimentation.get_ml_pipeline()
    record = pipe.get_experiment(experiment_id)
    if not record:
        raise HTTPException(status_code=404, detail=f"Experiment '{experiment_id}' not found.")
    return JSONResponse({"success": True, "experiment": record.to_dict()})

@app.post("/api/ml/experiments/{experiment_id}/promote")
async def promote_ml_model(request: Request, experiment_id: str):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON")

    target_stage = body.get("target_stage", "CANDIDATE")
    authority_token = body.get("authority_token")
    if not authority_token:
        raise HTTPException(status_code=400, detail="authority_token is required for model promotion.")

    try:
        pipe = ml_experimentation.get_ml_pipeline()
        res = pipe.promote_model_to_production(
            experiment_id=experiment_id,
            target_stage=target_stage,
            authority_token=authority_token
        )
        return JSONResponse(res)
    except ml_experimentation.MLSecurityError as e:
        return JSONResponse({"success": False, "error": str(e), "code": "SECURITY_VIOLATION"}, status_code=403)
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        return JSONResponse({"success": False, "error": str(e)}, status_code=500)


# ----------------------------------------------------------------------
# WorldQuant BRAIN Alpha Simulation Pipeline Endpoints (Issue #34 M9-Q)
# ----------------------------------------------------------------------

@app.get("/api/quant/brain/status")
async def get_brain_status(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    sys_brain = brain_simulation_engine.get_brain_system()
    return JSONResponse({"success": True, "status": sys_brain.get_system_status()})


@app.post("/api/quant/brain/queue")
async def enqueue_brain_simulation(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON")

    expression = body.get("expression", "").strip()
    settings = body.get("settings", {})
    priority = int(body.get("priority", 1))
    provenance = body.get("data_provenance", brain_simulation_engine.SimulationProvenance.LIVE_PLATFORM_VERIFIED.value)

    if not expression:
        raise HTTPException(status_code=400, detail="expression is required.")

    try:
        sys_brain = brain_simulation_engine.get_brain_system()
        rec, is_dup = sys_brain.queue.enqueue_alpha(
            expression=expression,
            settings=settings,
            priority=priority,
            provenance=provenance
        )
        return JSONResponse({"success": True, "record": rec.to_dict(), "is_duplicate": is_dup})
    except brain_simulation_engine.BrainValidationError as e:
        return JSONResponse({"success": False, "error": str(e), "code": "VALIDATION_ERROR"}, status_code=400)
    except brain_simulation_engine.BrainSecurityError as e:
        return JSONResponse({"success": False, "error": str(e), "code": "SECURITY_VIOLATION"}, status_code=403)
    except Exception as e:
        return JSONResponse({"success": False, "error": str(e)}, status_code=500)


@app.get("/api/quant/brain/queue")
async def list_brain_simulations(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    status = request.query_params.get("status")
    limit = int(request.query_params.get("limit", 50))
    sys_brain = brain_simulation_engine.get_brain_system()
    sims = sys_brain.queue.list_simulations(status=status, limit=limit)
    return JSONResponse({"success": True, "simulations": [s.to_dict() for s in sims]})


@app.get("/api/quant/brain/shortlisted")
async def list_shortlisted_alphas(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    sys_brain = brain_simulation_engine.get_brain_system()
    shortlisted = sys_brain.queue.get_shortlisted_alphas()
    return JSONResponse({"success": True, "shortlisted": [s.to_dict() for s in shortlisted]})


@app.post("/api/quant/brain/cancel/{alpha_id}")
async def cancel_brain_simulation(request: Request, alpha_id: str):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    sys_brain = brain_simulation_engine.get_brain_system()
    ok = sys_brain.queue.cancel_alpha(alpha_id)
    if not ok:
        raise HTTPException(status_code=404, detail=f"Alpha '{alpha_id}' not found or cannot be cancelled.")
    return JSONResponse({"success": True, "alpha_id": alpha_id, "status": "CANCELLED"})


@app.post("/api/quant/brain/emergency_stop")
async def emergency_stop_brain(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    sys_brain = brain_simulation_engine.get_brain_system()
    cancelled = sys_brain.queue.emergency_stop()
    return JSONResponse({"success": True, "emergency_stop_active": True, "cancelled_simulations": cancelled})


@app.post("/api/quant/brain/reset_emergency_stop")
async def reset_emergency_stop_brain(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    sys_brain = brain_simulation_engine.get_brain_system()
    sys_brain.queue.reset_emergency_stop()
    return JSONResponse({"success": True, "emergency_stop_active": False})


@app.post("/api/quant/brain/submit/{alpha_id}")
async def submit_brain_alpha(request: Request, alpha_id: str):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON")

    authority_token = body.get("authority_token")
    if not authority_token:
        raise HTTPException(status_code=400, detail="authority_token is required for BRAIN alpha submission.")

    sys_brain = brain_simulation_engine.get_brain_system()
    try:
        res = sys_brain.submission_gate.submit_alpha_to_platform(
            alpha_id=alpha_id,
            authority_token=authority_token,
            queue=sys_brain.queue,
            client=sys_brain.client
        )
        return JSONResponse(res)
    except brain_simulation_engine.BrainSecurityError as e:
        return JSONResponse({"success": False, "error": str(e), "code": "SECURITY_VIOLATION"}, status_code=403)
    except brain_simulation_engine.BrainPlatformError as e:
        return JSONResponse({"success": False, "error": str(e), "code": "PLATFORM_SUBMISSION_UNAVAILABLE"}, status_code=503)
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        return JSONResponse({"success": False, "error": str(e)}, status_code=500)


@app.post("/api/quant/brain/worker/process")
async def process_brain_worker_step(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    sys_brain = brain_simulation_engine.get_brain_system()
    rec = sys_brain.run_worker_step()
    if rec:
        return JSONResponse({"success": True, "processed": True, "record": rec.to_dict()})
    return JSONResponse({"success": True, "processed": False, "message": "No queued simulations or emergency stop active."})


@app.get("/api/quant/brain/throughput")
async def get_brain_throughput(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    sys_brain = brain_simulation_engine.get_brain_system()
    metrics = brain_simulation_engine.BrainCapacityEngine.benchmark_capacity(
        queue=sys_brain.queue,
        rate_limiter=sys_brain.rate_limiter
    )
    return JSONResponse({"success": True, "capacity_metrics": metrics})


@app.post("/api/quant/brain/probe")
async def probe_brain_connectivity(request: Request):
    if not is_authenticated(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    sys_brain = brain_simulation_engine.get_brain_system()
    conn_ok, conn_msg = sys_brain.client.check_platform_connectivity()
    creds_ok = brain_simulation_engine.BrainCredentialsProvider.is_configured()

    receipt = {
        "platform_url": brain_simulation_engine.BRAIN_BASE_URL,
        "dns_connectivity": conn_ok,
        "dns_message": conn_msg,
        "credentials_configured": creds_ok,
        "status": "LIVE_AUTHORIZED" if (conn_ok and creds_ok) else "BLOCKED_ACCESS",
        "instructions": (
            "To connect WorldQuant BRAIN: Configure your official consultant credentials in "
            "macOS Keychain (service: 'worldquant_brain'), ~/.openjarvis/.state/brain_credentials.json (mode 0600), "
            "or WORLDQUANT_BRAIN_EMAIL and WORLDQUANT_BRAIN_PASSWORD environment variables."
        ) if not creds_ok else "Platform credentials authenticated."
    }
    return JSONResponse({"success": True, "probe_receipt": receipt})


if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("ORION_PORT", "8420"))
    lock = ensure_single_instance(f"orion_dashboard_{port}")
    print(f"[{datetime.now().strftime('%H:%M:%S')}] ORION Dashboard launching on http://127.0.0.1:{port}...", flush=True)
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
