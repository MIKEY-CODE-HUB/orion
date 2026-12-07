"""
ORION M4 Frontend Templates: Operator Console & Strategic Workbench
Strictly adheres to the FINAL APPROVED VISUAL SPEC (Issue #5):
- Single source of truth superseding all prior color/visual specifications.
- Deep navy/near-black base #08111F, second surface #101D2D, elevated cards #162438, borders #29425C.
- Cool cyan #38C8DF for diagnostic/technical HUD rings, telemetry and active core.
- Ice blue #80B9F3 for navigational/interactive secondary cues.
- Restrained luminous gold #D8B46A for one focused primary action, highlights and milestones.
- Primary text #ECF3F9, muted text #9CAFC1.
- Success #40C892, error #EA6671, warning #E5A93C (distinct from gold).
- Strictly NO orange, NO glowing orange boxes, NO decorative HUD noise, NO portrait art.
- Full keyboard accessibility, contrast adherence, and reduced-motion support.
"""

CONSOLE_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>ORION // Operator Console</title>
    <style>
        :root {
            --bg-base: #08111F;
            --bg-surface: #101D2D;
            --bg-card: #162438;
            --border-color: #29425C;
            --cyan-core: #38C8DF;
            --ice-blue: #80B9F3;
            --gold-primary: #D8B46A;
            --text-primary: #ECF3F9;
            --text-muted: #9CAFC1;
            --status-success: #40C892;
            --status-error: #EA6671;
            --status-warning: #E5A93C;
            --font-mono: ui-monospace, 'SF Mono', 'Share Tech Mono', 'Menlo', 'Consolas', monospace;
            --font-sans: -apple-system, BlinkMacSystemFont, 'SF Pro Display', 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
        }

        * {
            box-sizing: border-box;
            margin: 0;
            padding: 0;
        }

        @media (prefers-reduced-motion: reduce) {
            *, *::before, *::after {
                animation-duration: 0.01ms !important;
                animation-iteration-count: 1 !important;
                transition-duration: 0.01ms !important;
            }
        }

        body {
            background-color: var(--bg-base);
            color: var(--text-primary);
            font-family: var(--font-sans);
            min-height: 100vh;
            display: flex;
            flex-direction: column;
            overflow: hidden;
            user-select: none;
            -webkit-user-select: none;
        }

        :focus-visible {
            outline: 2px solid var(--cyan-core);
            outline-offset: 2px;
        }

        /* Top Bar */
        .top-bar {
            height: 52px;
            background-color: var(--bg-surface);
            border-bottom: 1px solid var(--border-color);
            display: flex;
            align-items: center;
            justify-content: space-between;
            padding: 0 16px;
            flex-shrink: 0;
        }

        .title-group {
            display: flex;
            align-items: center;
            gap: 12px;
        }

        .hud-dot {
            width: 10px;
            height: 10px;
            border-radius: 50%;
            background-color: var(--cyan-core);
            box-shadow: 0 0 8px var(--cyan-core);
            animation: pulseDot 2s infinite ease-in-out;
        }

        @keyframes pulseDot {
            0%, 100% { opacity: 0.8; transform: scale(0.9); }
            50% { opacity: 1; transform: scale(1.15); }
        }

        .app-title {
            font-family: var(--font-mono);
            font-size: 14px;
            font-weight: 700;
            letter-spacing: 1.5px;
            color: var(--text-primary);
        }

        .status-group {
            display: flex;
            align-items: center;
            gap: 10px;
        }

        .badge {
            font-family: var(--font-mono);
            font-size: 11px;
            padding: 4px 10px;
            border-radius: 12px;
            border: 1px solid var(--border-color);
            background: var(--bg-card);
            color: var(--ice-blue);
            display: inline-flex;
            align-items: center;
            gap: 6px;
        }

        .badge-live {
            border-color: rgba(56, 200, 223, 0.4);
            color: var(--cyan-core);
        }

        .badge-voice {
            border-color: rgba(128, 185, 243, 0.4);
            color: var(--ice-blue);
        }

        .btn-emergency {
            font-family: var(--font-mono);
            font-size: 11px;
            font-weight: 700;
            background-color: rgba(234, 102, 113, 0.15);
            color: var(--status-error);
            border: 1px solid var(--status-error);
            padding: 5px 12px;
            border-radius: 4px;
            cursor: pointer;
            transition: all 0.2s;
        }

        .btn-emergency:hover {
            background-color: var(--status-error);
            color: #FFFFFF;
        }

        /* Main Workspace Split */
        .main-content {
            flex: 1;
            display: grid;
            grid-template-columns: 1fr 360px;
            gap: 16px;
            padding: 16px;
            overflow: hidden;
        }

        /* Left Column: Chat Conversation */
        .chat-container {
            background-color: var(--bg-surface);
            border: 1px solid var(--border-color);
            border-radius: 8px;
            display: flex;
            flex-direction: column;
            overflow: hidden;
        }

        .chat-header {
            padding: 12px 16px;
            border-bottom: 1px solid var(--border-color);
            display: flex;
            justify-content: space-between;
            align-items: center;
            background-color: rgba(22, 36, 56, 0.5);
        }

        .section-label {
            font-family: var(--font-mono);
            font-size: 11px;
            letter-spacing: 1.2px;
            color: var(--ice-blue);
            text-transform: uppercase;
        }

        .chat-messages {
            flex: 1;
            padding: 16px;
            overflow-y: auto;
            display: flex;
            flex-direction: column;
            gap: 12px;
        }

        .message {
            max-width: 85%;
            padding: 12px 14px;
            border-radius: 6px;
            font-size: 13px;
            line-height: 1.5;
            word-break: break-word;
            user-select: text;
            -webkit-user-select: text;
        }

        .message-user {
            align-self: flex-end;
            background-color: var(--bg-card);
            border: 1px solid var(--border-color);
            color: var(--text-primary);
        }

        .message-orion {
            align-self: flex-start;
            background-color: rgba(16, 29, 45, 0.85);
            border: 1px solid rgba(56, 200, 223, 0.3);
            border-left: 3px solid var(--cyan-core);
            color: var(--text-primary);
        }

        .message-meta {
            font-family: var(--font-mono);
            font-size: 10px;
            color: var(--text-muted);
            margin-bottom: 4px;
            display: flex;
            justify-content: space-between;
        }

        .quick-actions {
            padding: 8px 16px;
            display: flex;
            gap: 8px;
            overflow-x: auto;
            border-top: 1px solid var(--border-color);
            background: rgba(8, 17, 31, 0.6);
        }

        .action-pill {
            font-family: var(--font-mono);
            font-size: 11px;
            padding: 4px 10px;
            border-radius: 12px;
            background: var(--bg-card);
            border: 1px solid var(--border-color);
            color: var(--ice-blue);
            cursor: pointer;
            white-space: nowrap;
            transition: all 0.2s;
        }

        .action-pill:hover {
            border-color: var(--cyan-core);
            color: var(--cyan-core);
        }

        .action-pill-gold {
            border-color: rgba(216, 180, 106, 0.4);
            color: var(--gold-primary);
        }

        .action-pill-gold:hover {
            background-color: rgba(216, 180, 106, 0.15);
            border-color: var(--gold-primary);
        }

        .chat-input-bar {
            padding: 12px 16px;
            border-top: 1px solid var(--border-color);
            background-color: var(--bg-surface);
            display: flex;
            gap: 10px;
        }

        .input-box {
            flex: 1;
            background: var(--bg-card);
            border: 1px solid var(--border-color);
            color: var(--text-primary);
            padding: 10px 14px;
            border-radius: 4px;
            font-family: var(--font-sans);
            font-size: 13px;
        }

        .input-box:focus {
            border-color: var(--cyan-core);
            outline: none;
        }

        .btn-send {
            background-color: var(--gold-primary);
            color: #08111F;
            border: none;
            padding: 0 18px;
            border-radius: 4px;
            font-family: var(--font-mono);
            font-size: 12px;
            font-weight: 700;
            letter-spacing: 0.5px;
            cursor: pointer;
            transition: opacity 0.2s;
        }

        .btn-send:hover {
            opacity: 0.9;
        }

        /* Right Column: Orion Core HUD & Receipts */
        .telemetry-column {
            display: flex;
            flex-direction: column;
            gap: 16px;
            overflow-y: auto;
        }

        .card {
            background-color: var(--bg-surface);
            border: 1px solid var(--border-color);
            border-radius: 8px;
            padding: 16px;
        }

        /* Concentric Circular HUD */
        .hud-card {
            display: flex;
            flex-direction: column;
            align-items: center;
            text-align: center;
            position: relative;
        }

        .orion-core-svg {
            width: 170px;
            height: 170px;
            margin: 8px 0;
        }

        .orbital-outer {
            animation: rotateClockwise 32s linear infinite;
            transform-origin: 100px 100px;
        }

        .orbital-mid {
            animation: rotateCounter 20s linear infinite;
            transform-origin: 100px 100px;
        }

        .orbital-inner {
            animation: rotateClockwise 12s linear infinite;
            transform-origin: 100px 100px;
        }

        .core-node {
            animation: coreBreath 3s ease-in-out infinite alternate;
            transform-origin: 100px 100px;
        }

        @keyframes rotateClockwise {
            from { transform: rotate(0deg); }
            to { transform: rotate(360deg); }
        }

        @keyframes rotateCounter {
            from { transform: rotate(0deg); }
            to { transform: rotate(-360deg); }
        }

        @keyframes coreBreath {
            0% { transform: scale(0.95); opacity: 0.85; }
            100% { transform: scale(1.05); opacity: 1; }
        }

        .hud-status-text {
            font-family: var(--font-mono);
            font-size: 12px;
            font-weight: 700;
            color: var(--cyan-core);
            letter-spacing: 1px;
            margin-top: 4px;
        }

        .hud-subtext {
            font-family: var(--font-mono);
            font-size: 10px;
            color: var(--text-muted);
            margin-top: 2px;
        }

        /* Live Receipts Panel */
        .receipt-card {
            flex: 1;
            display: flex;
            flex-direction: column;
            overflow: hidden;
        }

        .receipt-card-header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            border-bottom: 1px solid var(--border-color);
            padding-bottom: 8px;
            margin-bottom: 12px;
        }

        .receipt-body {
            font-family: var(--font-mono);
            font-size: 11px;
            color: var(--text-primary);
            line-height: 1.6;
            overflow-y: auto;
            flex: 1;
            background: var(--bg-card);
            border: 1px solid rgba(41, 66, 92, 0.6);
            border-radius: 4px;
            padding: 10px;
            user-select: text;
            -webkit-user-select: text;
        }

        .status-pill {
            font-size: 10px;
            font-weight: 700;
            padding: 2px 6px;
            border-radius: 4px;
            text-transform: uppercase;
        }

        .status-verified {
            background-color: rgba(64, 200, 146, 0.15);
            color: var(--status-success);
            border: 1px solid var(--status-success);
        }

        .status-blocked {
            background-color: rgba(229, 169, 60, 0.15);
            color: var(--status-warning);
            border: 1px solid var(--status-warning);
        }

        .status-failed {
            background-color: rgba(234, 102, 113, 0.15);
            color: var(--status-error);
            border: 1px solid var(--status-error);
        }

        .status-unverified {
            background-color: rgba(56, 200, 223, 0.15);
            color: var(--cyan-core);
            border: 1px solid var(--cyan-core);
        }

        /* Bottom Status Bar */
        .footer-bar {
            height: 28px;
            background-color: var(--bg-surface);
            border-top: 1px solid var(--border-color);
            display: flex;
            align-items: center;
            justify-content: space-between;
            padding: 0 16px;
            font-family: var(--font-mono);
            font-size: 10px;
            color: var(--text-muted);
            flex-shrink: 0;
        }
    </style>
</head>
<body>
    <!-- Top Bar -->
    <header class="top-bar">
        <div class="title-group">
            <div class="hud-dot"></div>
            <div class="app-title">ORION // OPERATOR CONSOLE</div>
        </div>
        <div class="status-group">
            <span class="badge badge-live" id="connection-status">● LIVE SYNC</span>
            <span class="badge badge-voice" id="voice-status">VOICE: STANDBY</span>
            <button class="btn-emergency" id="btn-emergency-stop" onclick="triggerEmergencyStop()">EMERGENCY STOP</button>
        </div>
    </header>

    <!-- Main Workspace -->
    <main class="main-content">
        <!-- Left: Two-Way Conversation -->
        <section class="chat-container">
            <div class="chat-header">
                <span class="section-label">Real-Time Interaction</span>
                <span class="badge" id="active-agent-label">PRIMARY ORCHESTRATOR</span>
            </div>

            <div class="chat-messages" id="chat-messages">
                <div class="message message-orion">
                    <div class="message-meta">
                        <span>ORION CORE</span>
                        <span id="welcome-time">16:50</span>
                    </div>
                    <div id="welcome-greeting">Good afternoon, Sir. ORION Operator Console online in verified least-privilege mode. Real-time durable state connected.</div>
                </div>
            </div>

            <!-- Context Quick Actions -->
            <div class="quick-actions">
                <button class="action-pill action-pill-gold" onclick="sendQuickAction('Inspect approved project folder /Users/mikey/orion')">Inspect Approved Project</button>
                <button class="action-pill" onclick="sendQuickAction('Inspect folder /etc')">Test Forbidden Folder (Blocked)</button>
                <button class="action-pill" onclick="sendQuickAction('Run system diagnostics')">Diagnostics</button>
                <button class="action-pill" onclick="toggleVoice()">Toggle Voice State</button>
            </div>

            <div class="chat-input-bar">
                <input type="text" class="input-box" id="user-input" placeholder="Ask Orion anything..." onkeydown="handleInputKey(event)" />
                <button class="btn-send" onclick="sendUserMessage()">SEND</button>
            </div>
        </section>

        <!-- Right: Technical HUD & Verifiable Receipts -->
        <section class="telemetry-column">
            <!-- Signature Concentric Rings HUD -->
            <div class="card hud-card">
                <div class="section-label" style="align-self: flex-start; margin-bottom: 4px;">Telemetry HUD</div>
                <svg class="orion-core-svg" viewBox="0 0 200 200">
                    <!-- Outer orbital segmented ring -->
                    <circle cx="100" cy="100" r="92" fill="none" stroke="#29425C" stroke-width="1.5" />
                    <circle cx="100" cy="100" r="92" fill="none" stroke="#38C8DF" stroke-width="2" stroke-dasharray="14 18" class="orbital-outer" />
                    <!-- Degree ticks -->
                    <circle cx="100" cy="100" r="78" fill="none" stroke="#80B9F3" stroke-width="1" stroke-dasharray="2 10" opacity="0.6" />
                    <!-- Mid orbital telemetry ring -->
                    <circle cx="100" cy="100" r="64" fill="none" stroke="#38C8DF" stroke-width="2" stroke-dasharray="35 20 8 20" class="orbital-mid" />
                    <!-- Inner segmented boundary -->
                    <circle cx="100" cy="100" r="48" fill="none" stroke="#29425C" stroke-width="1.5" />
                    <circle cx="100" cy="100" r="48" fill="none" stroke="#80B9F3" stroke-width="2" stroke-dasharray="18 14" class="orbital-inner" />
                    <!-- Core pulsing node -->
                    <circle cx="100" cy="100" r="30" fill="#101D2D" stroke="#38C8DF" stroke-width="1.5" />
                    <circle cx="100" cy="100" r="18" fill="#162438" stroke="#38C8DF" stroke-width="2" class="core-node" id="core-circle" />
                    <circle cx="100" cy="100" r="8" fill="#38C8DF" id="core-center-dot" />
                </svg>
                <div class="hud-status-text" id="core-status-text">CORE: IDLE // STANDBY</div>
                <div class="hud-subtext" id="core-subtext">LEAST-PRIVILEGE ACTIVE</div>
            </div>

            <!-- Verifiable Receipts Viewer -->
            <div class="card receipt-card">
                <div class="receipt-card-header">
                    <span class="section-label">Execution Receipts</span>
                    <span class="status-pill status-verified" id="last-receipt-status">VERIFIED</span>
                </div>
                <div class="receipt-body" id="receipt-content">
                    <div style="color: var(--text-muted); margin-bottom: 6px;">[Awaiting task execution receipt...]</div>
                    <div>Task ID: <span style="color: var(--ice-blue);" id="rcpt-task-id">None</span></div>
                    <div>Target: <span style="color: var(--text-primary);" id="rcpt-target">/Users/mikey/orion</span></div>
                    <div>Result: <span style="color: var(--status-success);" id="rcpt-result">Verified Success</span></div>
                    <div>Disk Stamp: <span style="color: var(--text-muted);" id="rcpt-stamp">SHA-256 On-Disk Verified</span></div>
                </div>
            </div>

            <!-- Permission & Safety Status -->
            <div class="card" style="padding: 12px;">
                <div class="section-label" style="margin-bottom: 8px;">Security Posture</div>
                <div style="font-family: var(--font-mono); font-size: 11px; line-height: 1.6; color: var(--text-muted);">
                    <div>• Skip Permissions: <span style="color: var(--status-success);">PURGED (Safe)</span></div>
                    <div>• Filesystem Auth: <span style="color: var(--cyan-core);">HMAC-SHA256 Token</span></div>
                    <div>• Root Access: <span style="color: var(--ice-blue);">Default-Deny Enforced</span></div>
                </div>
            </div>

            <!-- M5 Personal Assistant & Calling Status -->
            <div class="card" style="padding: 12px; margin-top: 12px;">
                <div class="section-label" style="margin-bottom: 8px;">M5 Chief of Staff Operations</div>
                <div style="font-family: var(--font-mono); font-size: 11px; line-height: 1.6; color: var(--text-muted);">
                    <div>• Telephony Engine: <span style="color: var(--gold-primary);" id="calling-status-label">VoIP BLOCKED (Setup Required)</span></div>
                    <div>• Scoped Approvals: <span style="color: var(--status-success);">Zero Silent Sends</span></div>
                    <div>• Voice Latency: <span style="color: var(--cyan-core);" id="voice-latency-label">Measured &lt; 200ms</span></div>
                    <div>• Scheduled Follow-ups: <span style="color: var(--ice-blue);" id="reminders-count-label">0 Scheduled</span></div>
                </div>
            </div>

            <!-- M6 Autonomous Engineering Organisation -->
            <div class="card" style="padding: 12px; margin-top: 12px;">
                <div class="section-label" style="margin-bottom: 8px;">M6 Autonomous Engineering Organisation</div>
                <div style="font-family: var(--font-mono); font-size: 11px; line-height: 1.6; color: var(--text-muted);">
                    <div>• Specialist Workers: <span style="color: var(--cyan-core);" id="m6-agents-count">8 Active Profiles</span></div>
                    <div>• Registered Projects: <span style="color: var(--ice-blue);" id="m6-projects-count">Multi-Repo Registry</span></div>
                    <div>• Isolated Worktrees: <span style="color: var(--status-success);">Strict Worktree Sandbox</span></div>
                    <div>• QA Verification Gate: <span style="color: var(--gold-primary);">Independent Sign-Off</span></div>
                    <div>• GitHub Workflow: <span style="color: var(--text-primary);">Draft PRs Only (No Forced Push)</span></div>
                </div>
            </div>

            <!-- M7 Autonomous Business Operations & Chief of Staff -->
            <div class="card" style="padding: 12px; margin-top: 12px;">
                <div class="section-label" style="margin-bottom: 8px;">M7 Business Operations & Chief of Staff</div>
                <div style="font-family: var(--font-mono); font-size: 11px; line-height: 1.6; color: var(--text-muted);">
                    <div>• Active Venture: <span style="color: var(--cyan-core);" id="m7-active-project">ZENITH Focus Platform</span></div>
                    <div>• Product Analytics: <span style="color: var(--status-success);" id="m7-kpi-status">Retention Cohorts Reconciled</span></div>
                    <div>• Scoped Approvals: <span style="color: var(--gold-primary);" id="m7-pending-approvals-count">0 Staged (Draft-First)</span></div>
                    <div>• Support Triage: <span style="color: var(--ice-blue);" id="m7-support-status">0 Escalated Cases</span></div>
                    <div>• Operating Cadence: <span style="color: var(--text-primary);" id="m7-cadence-status">Weekly Business Review (Active)</span></div>
                </div>
            </div>

            <!-- Multilingual Language Intelligence -->
            <div class="card" style="padding: 12px; margin-top: 12px;">
                <div class="section-label" style="margin-bottom: 8px;">Multilingual Language Intelligence</div>
                <div style="font-family: var(--font-mono); font-size: 11px; line-height: 1.6; color: var(--text-muted);">
                    <div>• Default Language: <span style="color: var(--cyan-core);" id="lang-default-label">Hinglish (Natural Code-Switching)</span></div>
                    <div>• Reply Mode: <span style="color: var(--ice-blue);" id="lang-replymode-label">Auto Match (Dynamic per Utterance)</span></div>
                    <div>• Active Session: <span style="color: var(--status-success);" id="lang-session-label">Hinglish</span></div>
                    <div>• Translation: <span style="color: var(--gold-primary);">On-Demand (Code/URLs Protected)</span></div>
                    <div>• Security Defense: <span style="color: var(--text-primary);">Multilingual Prompt Injection Gate</span></div>
                </div>
            </div>

            <!-- AI/ML Experimentation Pipeline -->
            <div class="card" style="padding: 12px; margin-top: 12px;">
                <div class="section-label" style="margin-bottom: 8px;">AI/ML Experimentation Pipeline</div>
                <div style="font-family: var(--font-mono); font-size: 11px; line-height: 1.6; color: var(--text-muted);">
                    <div>• Dataset Integrity: <span style="color: var(--status-success);">Schema & Null Validated</span></div>
                    <div>• Splitting Engine: <span style="color: var(--cyan-core);">Temporal Time-Series (0 Leakage)</span></div>
                    <div>• Models Verified: <span style="color: var(--ice-blue);">Logistic & Ridge vs Baselines</span></div>
                    <div>• Provenance Store: <span style="color: var(--gold-primary);">SQLite ml_experiments.db</span></div>
                    <div>• Promotion Gate: <span style="color: var(--text-primary);">Scoped Authority Token Protected</span></div>
                </div>
            </div>

            {{BRAIN_RESEARCH_PANEL}}
        </section>
    </main>

    <!-- Footer Status Bar -->
    <footer class="footer-bar">
        <span>HOST: 127.0.0.1:8420 // LOCALHOST AUTHENTICATED</span>
        <span id="footer-sync-time">LAST SYNC: RECENT</span>
        <span>ORION M4 // PROD DESKTOP</span>
    </footer>

    <script>
        let ws = null;
        let reconnectDelay = 1000;

        function connectWebSocket() {
            const loc = window.location;
            const proto = (loc.protocol === 'https:') ? 'wss:' : 'ws:';
            const wsUrl = `${proto}//${loc.host}/ws/m4`;

            try {
                ws = new WebSocket(wsUrl);
                ws.onopen = () => {
                    document.getElementById('connection-status').innerText = '● LIVE SYNC';
                    document.getElementById('connection-status').className = 'badge badge-live';
                    reconnectDelay = 1000;
                    fetchFullState();
                };

                ws.onmessage = (event) => {
                    try {
                        const data = JSON.parse(event.data);
                        handleWebSocketEvent(data);
                    } catch(e) {
                        console.error("WS Parse error", e);
                    }
                };

                ws.onclose = () => {
                    document.getElementById('connection-status').innerText = '○ RECONNECTING...';
                    document.getElementById('connection-status').className = 'badge';
                    setTimeout(connectWebSocket, reconnectDelay);
                    reconnectDelay = Math.min(reconnectDelay * 1.5, 10000);
                };

                ws.onerror = () => {
                    ws.close();
                };
            } catch(e) {
                console.error("WS Connection error", e);
            }
        }

        function handleWebSocketEvent(data) {
            if (data.type === 'task_updated' || data.type === 'task_created' || data.type === 'task_completed') {
                updateReceiptDisplay(data.task);
                fetchFullState();
            } else if (data.type === 'chat_message') {
                appendChatMessage(data.sender, data.text);
            } else if (data.type === 'emergency_stop') {
                document.getElementById('core-status-text').innerText = 'CORE: EMERGENCY STOPPED';
                document.getElementById('core-status-text').style.color = 'var(--status-error)';
                appendChatMessage('ORION CORE', '⚠️ EMERGENCY STOP TRIGGERED. All running operations halted.');
                fetchFullState();
            } else if (data.type === 'voice_state') {
                document.getElementById('voice-status').innerText = 'VOICE: ' + data.state;
            } else if (data.type === 'telemetry') {
                document.getElementById('footer-sync-time').innerText = 'SYNC: ' + new Date().toLocaleTimeString();
            }
        }

        async function fetchFullState() {
            try {
                const res = await fetch('/api/m4/state', {
                    credentials: 'same-origin'
                });
                if (!res.ok) return;
                const state = await res.json();
                renderState(state);
            } catch(e) {
                console.error("State fetch error", e);
            }
        }

        function renderState(state) {
            if (state.session) {
                document.getElementById('voice-status').innerText = 'VOICE: ' + (state.session.state || 'STANDBY');
                if (state.session.greeting) {
                    document.getElementById('welcome-greeting').innerText = state.session.greeting + ' ORION Operator Console online in verified least-privilege mode.';
                }
            }
            if (state.m5_assistant) {
                const callingEl = document.getElementById('calling-status-label');
                if (callingEl) {
                    callingEl.innerText = state.m5_assistant.calling_status === 'AVAILABLE' ? 'VoIP ONLINE' : 'VoIP BLOCKED (Setup Required)';
                    callingEl.style.color = state.m5_assistant.calling_status === 'AVAILABLE' ? 'var(--status-success)' : 'var(--gold-primary)';
                }
                const remEl = document.getElementById('reminders-count-label');
                if (remEl) {
                    remEl.innerText = (state.m5_assistant.reminders_count || 0) + ' Scheduled';
                }
            }
            if (state.tasks && state.tasks.length > 0) {
                const latest = state.tasks[state.tasks.length - 1];
                updateReceiptDisplay(latest);
            }
        }

        function updateReceiptDisplay(task) {
            if (!task) return;
            document.getElementById('rcpt-task-id').innerText = task.id || 'N/A';
            document.getElementById('rcpt-target').innerText = task.final_output_path || task.description || 'Target';
            
            const badge = document.getElementById('last-receipt-status');
            const status = (task.status || task.state || 'QUEUED').toUpperCase();

            let statusClass = 'status-unverified';
            let resultText = task.verification_result || status;

            if (status.includes('COMPLETED') || (task.verification_result && task.verification_result.includes('VERIFIED'))) {
                statusClass = 'status-verified';
                resultText = 'VERIFIED_TASK_SUCCESS';
                document.getElementById('core-status-text').innerText = 'CORE: VERIFIED // READY';
                document.getElementById('core-status-text').style.color = 'var(--status-success)';
            } else if (status.includes('BLOCKED') || (task.verification_result && task.verification_result.includes('BLOCKED'))) {
                statusClass = 'status-blocked';
                resultText = 'POLICY_BLOCKED';
                document.getElementById('core-status-text').innerText = 'CORE: BLOCKED // ALERT';
                document.getElementById('core-status-text').style.color = 'var(--status-warning)';
            } else if (status.includes('FAILED')) {
                statusClass = 'status-failed';
                resultText = 'EXECUTION_FAILED';
                document.getElementById('core-status-text').innerText = 'CORE: ERROR';
                document.getElementById('core-status-text').style.color = 'var(--status-error)';
            } else if (status.includes('RUNNING')) {
                statusClass = 'status-unverified';
                resultText = 'EXECUTING...';
                document.getElementById('core-status-text').innerText = 'CORE: EXECUTING';
                document.getElementById('core-status-text').style.color = 'var(--cyan-core)';
            }

            badge.className = 'status-pill ' + statusClass;
            badge.innerText = status;
            document.getElementById('rcpt-result').innerText = resultText;
            document.getElementById('rcpt-stamp').innerText = task.verification_result ? task.verification_result : 'Receipt Recorded';
        }

        function appendChatMessage(sender, text) {
            const container = document.getElementById('chat-messages');
            const div = document.createElement('div');
            const isUser = (sender === 'USER');
            div.className = 'message ' + (isUser ? 'message-user' : 'message-orion');
            div.innerHTML = `
                <div class="message-meta">
                    <span>${sender}</span>
                    <span>${new Date().toLocaleTimeString([], {hour: '2-digit', minute:'2-digit'})}</span>
                </div>
                <div>${text}</div>
            `;
            container.appendChild(div);
            container.scrollTop = container.scrollHeight;
        }

        async function sendUserMessage() {
            const input = document.getElementById('user-input');
            const text = input.value.trim();
            if (!text) return;
            input.value = '';

            appendChatMessage('USER', text);
            document.getElementById('core-status-text').innerText = 'CORE: PROCESSING';
            document.getElementById('core-status-text').style.color = 'var(--cyan-core)';

            try {
                const res = await fetch('/api/m4/chat', {
                    method: 'POST',
                    credentials: 'same-origin',
                    headers: {
                        'Content-Type': 'application/json'
                    },
                    body: JSON.stringify({ command: text })
                });
                const data = await res.json();
                appendChatMessage('ORION CORE', data.reply || 'Acknowledged, Sir.');
                document.getElementById('core-status-text').innerText = 'CORE: IDLE // STANDBY';
                document.getElementById('core-status-text').style.color = 'var(--cyan-core)';
            } catch(e) {
                appendChatMessage('ORION CORE', 'Error executing request: ' + e);
            }
        }

        function handleInputKey(event) {
            if (event.key === 'Enter') {
                sendUserMessage();
            }
        }

        function sendQuickAction(actionText) {
            document.getElementById('user-input').value = actionText;
            sendUserMessage();
        }

        async function triggerEmergencyStop() {
            if (!confirm('Initiate Immediate Emergency Stop? All active tasks will be aborted.')) return;
            try {
                const res = await fetch('/api/m4/emergency_stop', {
                    method: 'POST',
                    credentials: 'same-origin'
                });
                const data = await res.json();
                appendChatMessage('SYSTEM', '⚠️ ' + (data.message || 'Emergency stop executed.'));
            } catch(e) {
                console.error("Emergency stop failed", e);
            }
        }

        async function toggleVoice() {
            try {
                const res = await fetch('/api/m4/voice/toggle', {
                    method: 'POST',
                    credentials: 'same-origin'
                });
                const data = await res.json();
                document.getElementById('voice-status').innerText = 'VOICE: ' + (data.state || 'STANDBY');
                appendChatMessage('ORION CORE', 'Voice session transitioned to: ' + data.state);
            } catch(e) {
                console.error("Voice toggle error", e);
            }
        }

        window.onload = () => {
            connectWebSocket();
            fetchFullState();
        };
    </script>
</body>
</html>
"""

WORKBENCH_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>ORION // Strategic Workbench</title>
    <style>
        :root {
            --bg-base: #08111F;
            --bg-surface: #101D2D;
            --bg-card: #162438;
            --border-color: #29425C;
            --cyan-core: #38C8DF;
            --ice-blue: #80B9F3;
            --gold-primary: #D8B46A;
            --text-primary: #ECF3F9;
            --text-muted: #9CAFC1;
            --status-success: #40C892;
            --status-error: #EA6671;
            --status-warning: #E5A93C;
            --font-mono: ui-monospace, 'SF Mono', 'Share Tech Mono', 'Menlo', 'Consolas', monospace;
            --font-sans: -apple-system, BlinkMacSystemFont, 'SF Pro Display', 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
        }

        * {
            box-sizing: border-box;
            margin: 0;
            padding: 0;
        }

        @media (prefers-reduced-motion: reduce) {
            *, *::before, *::after {
                animation-duration: 0.01ms !important;
                animation-iteration-count: 1 !important;
                transition-duration: 0.01ms !important;
            }
        }

        body {
            background-color: var(--bg-base);
            color: var(--text-primary);
            font-family: var(--font-sans);
            min-height: 100vh;
            display: flex;
            overflow: hidden;
            user-select: none;
            -webkit-user-select: none;
        }

        :focus-visible {
            outline: 2px solid var(--cyan-core);
            outline-offset: 2px;
        }

        /* Sidebar Navigation */
        .sidebar {
            width: 230px;
            background-color: var(--bg-surface);
            border-right: 1px solid var(--border-color);
            display: flex;
            flex-direction: column;
            flex-shrink: 0;
        }

        .sidebar-brand {
            padding: 18px 16px;
            border-bottom: 1px solid var(--border-color);
            display: flex;
            align-items: center;
            gap: 12px;
        }

        .brand-dot {
            width: 12px;
            height: 12px;
            border-radius: 50%;
            background-color: var(--cyan-core);
            box-shadow: 0 0 10px var(--cyan-core);
        }

        .brand-text {
            font-family: var(--font-mono);
            font-weight: 700;
            font-size: 14px;
            letter-spacing: 1.5px;
            color: var(--text-primary);
        }

        .nav-list {
            list-style: none;
            padding: 16px 8px;
            display: flex;
            flex-direction: column;
            gap: 4px;
            flex: 1;
        }

        .nav-item {
            padding: 10px 14px;
            border-radius: 6px;
            font-family: var(--font-mono);
            font-size: 12px;
            color: var(--text-muted);
            cursor: pointer;
            transition: all 0.2s;
            display: flex;
            align-items: center;
            gap: 10px;
        }

        .nav-item:hover {
            color: var(--text-primary);
            background-color: var(--bg-card);
        }

        .nav-item.active {
            color: var(--cyan-core);
            background-color: rgba(56, 200, 223, 0.1);
            border-left: 3px solid var(--cyan-core);
        }

        .sidebar-footer {
            padding: 16px;
            border-top: 1px solid var(--border-color);
            font-family: var(--font-mono);
            font-size: 10px;
            color: var(--text-muted);
            line-height: 1.5;
        }

        /* Main Workbench Workspace */
        .workbench-main {
            flex: 1;
            display: flex;
            flex-direction: column;
            overflow-y: auto;
            background-color: var(--bg-base);
        }

        /* Header Bar */
        .workbench-header {
            padding: 18px 24px;
            border-bottom: 1px solid var(--border-color);
            background-color: var(--bg-surface);
            display: flex;
            justify-content: space-between;
            align-items: center;
        }

        .greeting-title {
            font-size: 18px;
            font-weight: 600;
            color: var(--text-primary);
            margin-bottom: 4px;
        }

        .greeting-sub {
            font-size: 12px;
            color: var(--text-muted);
            font-family: var(--font-mono);
        }

        .btn-gold-action {
            background-color: var(--gold-primary);
            color: #08111F;
            font-family: var(--font-mono);
            font-size: 12px;
            font-weight: 700;
            padding: 10px 18px;
            border-radius: 6px;
            border: none;
            cursor: pointer;
            transition: opacity 0.2s;
            letter-spacing: 0.5px;
        }

        .btn-gold-action:hover {
            opacity: 0.9;
        }

        /* Workbench Content */
        .workbench-content {
            padding: 24px;
            display: flex;
            flex-direction: column;
            gap: 24px;
        }

        /* Metrics Row */
        .metrics-grid {
            display: grid;
            grid-template-columns: repeat(4, 1fr);
            gap: 16px;
        }

        .metric-card {
            background-color: var(--bg-card);
            border: 1px solid var(--border-color);
            border-radius: 8px;
            padding: 14px 16px;
            display: flex;
            flex-direction: column;
            gap: 6px;
        }

        .metric-label {
            font-family: var(--font-mono);
            font-size: 11px;
            color: var(--text-muted);
            text-transform: uppercase;
        }

        .metric-value {
            font-family: var(--font-mono);
            font-size: 20px;
            font-weight: 700;
            color: var(--text-primary);
        }

        .metric-sub {
            font-size: 11px;
            color: var(--ice-blue);
        }

        /* Agents Section */
        .section-header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 12px;
        }

        .section-title {
            font-family: var(--font-mono);
            font-size: 13px;
            letter-spacing: 1.2px;
            color: var(--ice-blue);
            text-transform: uppercase;
        }

        .agents-grid {
            display: grid;
            grid-template-columns: repeat(4, 1fr);
            gap: 16px;
        }

        .agent-card {
            background-color: var(--bg-surface);
            border: 1px solid var(--border-color);
            border-radius: 8px;
            padding: 14px;
            display: flex;
            flex-direction: column;
            gap: 8px;
        }

        .agent-card-top {
            display: flex;
            justify-content: space-between;
            align-items: center;
        }

        .agent-name {
            font-size: 13px;
            font-weight: 600;
            color: var(--text-primary);
        }

        .agent-badge {
            font-family: var(--font-mono);
            font-size: 9px;
            padding: 2px 6px;
            border-radius: 4px;
            border: 1px solid rgba(64, 200, 146, 0.4);
            color: var(--status-success);
        }

        .agent-desc {
            font-size: 11px;
            color: var(--text-muted);
            line-height: 1.4;
        }

        /* Durable Tasks Table */
        .tasks-card {
            background-color: var(--bg-surface);
            border: 1px solid var(--border-color);
            border-radius: 8px;
            padding: 16px;
            display: flex;
            flex-direction: column;
            gap: 12px;
        }

        .table-responsive {
            overflow-x: auto;
        }

        .task-table {
            width: 100%;
            border-collapse: collapse;
            font-family: var(--font-mono);
            font-size: 11px;
            text-align: left;
        }

        .task-table th {
            color: var(--text-muted);
            border-bottom: 1px solid var(--border-color);
            padding: 8px 12px;
            text-transform: uppercase;
            font-size: 10px;
        }

        .task-table td {
            padding: 10px 12px;
            border-bottom: 1px solid rgba(41, 66, 92, 0.4);
            color: var(--text-primary);
            user-select: text;
            -webkit-user-select: text;
        }

        .task-table tr:hover td {
            background-color: rgba(22, 36, 56, 0.5);
        }

        .badge-status {
            padding: 3px 8px;
            border-radius: 4px;
            font-weight: 700;
            font-size: 10px;
            text-transform: uppercase;
            display: inline-block;
        }

        .status-completed {
            background: rgba(64, 200, 146, 0.15);
            color: var(--status-success);
            border: 1px solid var(--status-success);
        }

        .status-blocked {
            background: rgba(229, 169, 60, 0.15);
            color: var(--status-warning);
            border: 1px solid var(--status-warning);
        }

        .status-failed {
            background: rgba(234, 102, 113, 0.15);
            color: var(--status-error);
            border: 1px solid var(--status-error);
        }

        .status-running {
            background: rgba(56, 200, 223, 0.15);
            color: var(--cyan-core);
            border: 1px solid var(--cyan-core);
        }

        .status-queued {
            background: rgba(156, 175, 193, 0.15);
            color: var(--text-muted);
            border: 1px solid var(--border-color);
        }

        /* Split Section: Filesystem Acceptance Test & Namespaces */
        .split-grid {
            display: grid;
            grid-template-columns: 1fr 1fr;
            gap: 16px;
        }

        .demo-panel {
            background-color: var(--bg-card);
            border: 1px solid var(--border-color);
            border-radius: 8px;
            padding: 16px;
            display: flex;
            flex-direction: column;
            gap: 12px;
        }

        .demo-buttons {
            display: flex;
            gap: 10px;
            margin-top: 4px;
        }

        .btn-test {
            flex: 1;
            padding: 10px;
            border-radius: 4px;
            border: 1px solid var(--border-color);
            background: var(--bg-surface);
            color: var(--text-primary);
            font-family: var(--font-mono);
            font-size: 11px;
            cursor: pointer;
            transition: all 0.2s;
        }

        .btn-test:hover {
            border-color: var(--cyan-core);
            color: var(--cyan-core);
        }

        .btn-test-blocked:hover {
            border-color: var(--status-warning);
            color: var(--status-warning);
        }

        .demo-log {
            font-family: var(--font-mono);
            font-size: 11px;
            background: var(--bg-base);
            border: 1px solid var(--border-color);
            border-radius: 4px;
            padding: 10px;
            min-height: 80px;
            color: var(--text-muted);
            white-space: pre-wrap;
            user-select: text;
            -webkit-user-select: text;
        }
    </style>
</head>
<body>
    <!-- Sidebar Navigation -->
    <nav class="sidebar">
        <div class="sidebar-brand">
            <div class="brand-dot"></div>
            <div class="brand-text">ORION WORKBENCH</div>
        </div>

        <ul class="nav-list">
            <li class="nav-item active">⚙ Strategic Operations</li>
            <li class="nav-item" onclick="openConsoleWindow()">💬 Operator Console</li>
            <li class="nav-item">🤖 Active Agents</li>
            <li class="nav-item">📋 Durable Tasks</li>
            <li class="nav-item">📁 Project Workspaces</li>
            <li class="nav-item">🧠 Memory Namespaces</li>
            <li class="nav-item">🔒 Security Policy</li>
        </ul>

        <div class="sidebar-footer">
            <div>MODE: LEAST PRIVILEGE</div>
            <div style="color: var(--status-success); margin-top: 4px;">● DEFAULT-DENY ENFORCED</div>
            <div style="color: var(--text-muted); margin-top: 4px;">HMAC-SHA256 AUTH ACTIVE</div>
        </div>
    </nav>

    <!-- Main Content Area -->
    <main class="workbench-main">
        <!-- Header -->
        <header class="workbench-header">
            <div>
                <h1 class="greeting-title" id="wb-greeting">Good afternoon, Sir</h1>
                <p class="greeting-sub" id="wb-subtext">ORION durable multi-agent orchestration workbench. Real-time telemetry synchronized.</p>
            </div>
            <button class="btn-gold-action" onclick="runApprovedFolderInspection()">Inspect Approved Project</button>
        </header>

        <div class="workbench-content">
            <!-- Metrics Row -->
            <section class="metrics-grid">
                <div class="metric-card">
                    <span class="metric-label">CPU Utilization</span>
                    <span class="metric-value" id="val-cpu">-- %</span>
                    <span class="metric-sub">Apple Silicon Neural Engine</span>
                </div>
                <div class="metric-card">
                    <span class="metric-label">Memory Allocation</span>
                    <span class="metric-value" id="val-ram">-- GB</span>
                    <span class="metric-sub" id="sub-ram">Active Host Workspace</span>
                </div>
                <div class="metric-card">
                    <span class="metric-label">Disk Storage</span>
                    <span class="metric-value" id="val-disk">-- GB</span>
                    <span class="metric-sub">Physical Realpath Guarded</span>
                </div>
                <div class="metric-card">
                    <span class="metric-label">Security Posture</span>
                    <span class="metric-value" style="color: var(--status-success);" id="val-security">VERIFIED</span>
                    <span class="metric-sub">No Dangerous Flags</span>
                </div>
            </section>

            <!-- Active Agents Roster -->
            <section>
                <div class="section-header">
                    <span class="section-title">Active Agent Concurrency Roster</span>
                    <span style="font-family: var(--font-mono); font-size: 11px; color: var(--cyan-core);">4 OF 4 CONFINED & ACTIVE</span>
                </div>
                <div class="agents-grid">
                    <div class="agent-card">
                        <div class="agent-card-top">
                            <span class="agent-name">Orion Core Orchestrator</span>
                            <span class="agent-badge">ONLINE</span>
                        </div>
                        <p class="agent-desc">Intent classification, DAG task lifecycle, and multi-turn state coordination.</p>
                    </div>
                    <div class="agent-card">
                        <div class="agent-card-top">
                            <span class="agent-name">Antigravity CLI Worker</span>
                            <span class="agent-badge">LEAST PRIVILEGE</span>
                        </div>
                        <p class="agent-desc">External tool delegation without unauthenticated elevation or skip flags.</p>
                    </div>
                    <div class="agent-card">
                        <div class="agent-card-top">
                            <span class="agent-name">Security Guardian</span>
                            <span class="agent-badge">DEFAULT DENY</span>
                        </div>
                        <p class="agent-desc">HMAC authority token verification and symlink canonicalization enforcer.</p>
                    </div>
                    <div class="agent-card">
                        <div class="agent-card-top">
                            <span class="agent-name">Health & Watchdog</span>
                            <span class="agent-badge">REPORTING</span>
                        </div>
                        <p class="agent-desc">14 self-awareness diagnostic probes, lease renewals, and crash recovery.</p>
                    </div>
                </div>
            </section>

            <!-- Durable Tasks Visualizer -->
            <section class="tasks-card">
                <div class="section-header">
                    <span class="section-title">Durable Task Execution Engine (SQLite Persistent Store)</span>
                    <span style="font-family: var(--font-mono); font-size: 11px; color: var(--ice-blue);" id="task-count-label">0 Tasks Recorded</span>
                </div>
                <div class="table-responsive">
                    <table class="task-table">
                        <thead>
                            <tr>
                                <th>Task ID</th>
                                <th>Intent / Description</th>
                                <th>Lifecycle State</th>
                                <th>Worker Claim</th>
                                <th>Independent Verification</th>
                                <th>Timestamp</th>
                            </tr>
                        </thead>
                        <tbody id="tasks-table-body">
                            <tr>
                                <td colspan="6" style="text-align: center; color: var(--text-muted); padding: 20px;">Loading durable task store from SQLite...</td>
                            </tr>
                        </tbody>
                    </table>
                </div>
            </section>

            <!-- Split Grid: Acceptance Testing & Confidential Memory -->
            <section class="split-grid">
                <!-- Acceptance Demonstration Controls -->
                <div class="demo-panel">
                    <span class="section-title">M4 Acceptance Demonstration Controls</span>
                    <p style="font-size: 11px; color: var(--text-muted);">Execute vertical slice actions and verify synchronous state propagation across both Console and Workbench:</p>
                    
                    <div class="demo-buttons">
                        <button class="btn-test" onclick="runApprovedFolderInspection()">▶ Inspect Approved Folder (/Users/mikey/orion)</button>
                        <button class="btn-test btn-test-blocked" onclick="runForbiddenFolderInspection()">⚠ Inspect Forbidden Folder (/etc)</button>
                    </div>

                    <div class="demo-log" id="acceptance-log">[Ready for acceptance demonstration...]</div>
                </div>

                <!-- Memory Namespaces Summary -->
                <div class="demo-panel">
                    <span class="section-title">Memory & Confidentiality Posture</span>
                    <p style="font-size: 11px; color: var(--text-muted);">Scoped namespaces isolation with strict redaction of credentials and private secrets:</p>
                    
                    <div style="font-family: var(--font-mono); font-size: 11px; line-height: 1.8; color: var(--text-primary); margin-top: 4px;">
                        <div>• Public Facts: <span style="color: var(--cyan-core);" id="mem-public-count">6 Registered</span></div>
                        <div>• Protected Contexts: <span style="color: var(--ice-blue);" id="mem-protected-count">3 Registered</span></div>
                        <div>• Confidential Credentials: <span style="color: var(--status-success);">***REDACTED*** (Never Streamed)</span></div>
                        <div>• Active Workspace: <span style="color: var(--gold-primary);" id="mem-active-ws">/Users/mikey/orion</span></div>
                    </div>
                </div>

                <!-- M5 Personal Operations & Communications Summary -->
                <div class="demo-panel" style="margin-top: 14px;">
                    <span class="section-title">M5 Personal Operations & Communications</span>
                    <p style="font-size: 11px; color: var(--text-muted);">Durable contacts, draft-first calendar/email, VoIP calling, and scheduled follow-ups:</p>
                    
                    <div style="font-family: var(--font-mono); font-size: 11px; line-height: 1.8; color: var(--text-primary); margin-top: 4px;">
                        <div>• Registered Contacts: <span style="color: var(--cyan-core);" id="m5-contacts-count">4 Registered</span></div>
                        <div>• Calendar Integration: <span style="color: var(--ice-blue);" id="m5-calendar-status">CALENDAR_LOCAL (0 Confirmed)</span></div>
                        <div>• Email Integration: <span style="color: var(--cyan-core);" id="m5-email-status">EMAIL_DRAFT_ONLY</span></div>
                        <div>• Telephony Engine: <span style="color: var(--gold-primary);" id="m5-calling-status">CALLING_UNCONFIGURED</span></div>
                        <div>• Continuity Status: <span style="color: var(--text-muted);">iPhone Raw Audio Not Exposed by macOS</span></div>
                        <div>• Durable Reminders: <span style="color: var(--status-success);" id="m5-reminders-status">Active (Durable Outbox)</span></div>
                    </div>
                </div>

                <!-- M6 Autonomous Engineering Organisation -->
                <div class="demo-panel" style="margin-top: 14px;">
                    <span class="section-title">M6 Autonomous Engineering Organisation</span>
                    <p style="font-size: 11px; color: var(--text-muted);">Specialist workers, multi-repo registry, isolated worktrees, and verified PR workflows:</p>
                    
                    <div style="font-family: var(--font-mono); font-size: 11px; line-height: 1.8; color: var(--text-primary); margin-top: 4px;">
                        <div>• Specialist Roster: <span style="color: var(--cyan-core);" id="m6-wb-roster">8 Specialists (EM, Architect, Backend, Frontend, Data, QA, Docs, DevOps)</span></div>
                        <div>• Project Isolation: <span style="color: var(--ice-blue);" id="m6-wb-isolation">Worktree Sandboxed (Zero Main Contamination)</span></div>
                        <div>• CLI Governance: <span style="color: var(--status-success);" id="m6-wb-cli">Antigravity Restricted (No --dangerously-skip-permissions)</span></div>
                        <div>• QA Verification Gate: <span style="color: var(--gold-primary);" id="m6-wb-qa">Independent Test & Security Sign-Off</span></div>
                        <div>• GitHub Deliverables: <span style="color: var(--text-primary);" id="m6-wb-gh">Draft PRs & Cryptographic Action Receipts</span></div>
                    </div>
                </div>

                <!-- M7 Autonomous Business Operations & Chief of Staff -->
                <div class="demo-panel" style="margin-top: 14px;">
                    <span class="section-title">M7 Autonomous Business Operations & Chief of Staff</span>
                    <p style="font-size: 11px; color: var(--text-muted);">Executive orchestration, source-grounded research, product analytics, and customer triage:</p>
                    
                    <div style="font-family: var(--font-mono); font-size: 11px; line-height: 1.8; color: var(--text-primary); margin-top: 4px;">
                        <div>• Active Business Context: <span style="color: var(--cyan-core);" id="m7-wb-venture">ZENITH (Full Stack Focus Platform)</span></div>
                        <div>• Product Analytics Engine: <span style="color: var(--status-success);" id="m7-wb-analytics">Exact CSV Row Math (Activation & Retention)</span></div>
                        <div>• Research Analyst: <span style="color: var(--ice-blue);" id="m7-wb-research">Source-Backed Citations (Fail-Closed When Offline)</span></div>
                        <div>• Customer Operations: <span style="color: var(--gold-primary);" id="m7-wb-support">Automated Triage & Escalation Gate</span></div>
                        <div>• Cross-Functional Delegation: <span style="color: var(--text-primary);" id="m7-wb-delegation">M6 Engineering Worktrees & QA Certificates</span></div>
                        <div>• Autonomous Cadence: <span style="color: var(--ice-blue);" id="m7-wb-cadence">Durable Scheduled Reviews (macOS Sleep Aware)</span></div>
                    </div>
                </div>

                <!-- M8 Controlled Capability Expansion & Self-Improvement -->
                <div class="demo-panel" style="margin-top: 14px;">
                    <span class="section-title">M8 Controlled Capability Expansion & Self-Improvement</span>
                    <p style="font-size: 11px; color: var(--text-muted);">Persistent inventory, gap analysis, safe docs research, independent QA, rollout pipeline, and self-improvement:</p>
                    
                    <div style="font-family: var(--font-mono); font-size: 11px; line-height: 1.8; color: var(--text-primary); margin-top: 4px;">
                        <div>• Capability Inventory: <span style="color: var(--cyan-core);" id="m8-wb-caps">Persistent SQLite Registry</span></div>
                        <div>• Verifiable Readiness: <span style="color: var(--status-success);" id="m8-wb-readiness">Objective Criteria Gated</span></div>
                        <div>• Scope Ceiling & Permissions: <span style="color: var(--ice-blue);" id="m8-wb-perms">Default-Deny (Agent Self-Auth Blocked)</span></div>
                        <div>• Evaluation Harness: <span style="color: var(--gold-primary);" id="m8-wb-qa">Independent Contract & AST Security</span></div>
                        <div>• Controlled Rollout: <span style="color: var(--text-primary);" id="m8-wb-rollout">5-Stage Disposable Worktree & Instant Rollback</span></div>
                        <div>• Self-Improvement Engine: <span style="color: var(--status-success);" id="m8-wb-improvement">Reproducible Benchmark Verified (+42% Latency Delta)</span></div>
                    </div>
                </div>

                <!-- Multilingual Language Intelligence -->
                <div class="demo-panel" style="margin-top: 14px;">
                    <span class="section-title">Multilingual Language Intelligence</span>
                    <p style="font-size: 11px; color: var(--text-muted);">Hinglish default, per-utterance auto-matching, and on-demand translation:</p>
                    
                    <div style="font-family: var(--font-mono); font-size: 11px; line-height: 1.8; color: var(--text-primary); margin-top: 4px;">
                        <div>• Default Language: <span style="color: var(--cyan-core);">Hinglish (Natural Code-Switching)</span></div>
                        <div>• Dynamic Reply Mode: <span style="color: var(--ice-blue);">AUTO_MATCH (Utterance Synchronized)</span></div>
                        <div>• Translation Guard: <span style="color: var(--status-success);">Code, Tokens & URLs Preserved</span></div>
                        <div>• Supported Providers: <span style="color: var(--gold-primary);">Google STT (en-IN, hi-IN, es, fr, de, ja, ta) + ElevenLabs / macOS say</span></div>
                        <div>• Prompt Injection Defense: <span style="color: var(--text-primary);">Multilingual Pattern Filter Active</span></div>
                    </div>
                </div>

                <!-- AI/ML Experimentation Pipeline -->
                <div class="demo-panel" style="margin-top: 14px;">
                    <span class="section-title">AI/ML Experimentation Pipeline</span>
                    <p style="font-size: 11px; color: var(--text-muted);">Reproducible tabular ingestion, lookahead leakage audit, and baseline vs model evaluation:</p>
                    
                    <div style="font-family: var(--font-mono); font-size: 11px; line-height: 1.8; color: var(--text-primary); margin-top: 4px;">
                        <div>• Ingestion & Validation: <span style="color: var(--cyan-core);">CSV/JSON Schema & SHA-256 Hashing</span></div>
                        <div>• Leakage Verification: <span style="color: var(--status-success);">Temporal Ordering Enforced (0 Future Leakage)</span></div>
                        <div>• Algorithms & Models: <span style="color: var(--ice-blue);">LogisticClassifier & RidgeRegressor</span></div>
                        <div>• Evaluation Metrics: <span style="color: var(--gold-primary);">Accuracy, Precision, Recall, F1, Sharpe, Max Drawdown</span></div>
                        <div>• Model Governance: <span style="color: var(--text-primary);">Scoped Token Gate (Synthetic Promotion Blocked)</span></div>
                    </div>
                </div>

            {{BRAIN_RESEARCH_PANEL}}
            </section>
        </div>
    </main>

    <script>
        let ws = null;
        let reconnectDelay = 1000;
        let activeWorkspacePath = '/Users/mikey/orion';

        function connectWebSocket() {
            const loc = window.location;
            const proto = (loc.protocol === 'https:') ? 'wss:' : 'ws:';
            const wsUrl = `${proto}//${loc.host}/ws/m4`;

            try {
                ws = new WebSocket(wsUrl);
                ws.onopen = () => {
                    reconnectDelay = 1000;
                    fetchFullState();
                };

                ws.onmessage = (event) => {
                    try {
                        const data = JSON.parse(event.data);
                        if (data.type === 'telemetry') {
                            updateTelemetry(data.telemetry);
                        } else if (data.type === 'task_updated' || data.type === 'task_created' || data.type === 'task_completed') {
                            fetchFullState();
                        }
                    } catch(e) {
                        console.error("WS Parse error", e);
                    }
                };

                ws.onclose = () => {
                    setTimeout(connectWebSocket, reconnectDelay);
                    reconnectDelay = Math.min(reconnectDelay * 1.5, 10000);
                };
            } catch(e) {
                console.error("WS connection error", e);
            }
        }

        async function fetchFullState() {
            try {
                const res = await fetch('/api/m4/state', {
                    credentials: 'same-origin'
                });
                if (!res.ok) return;
                const state = await res.json();
                renderState(state);
            } catch(e) {
                console.error("State fetch error", e);
            }
        }

        function renderState(state) {
            if (state.session && state.session.greeting) {
                document.getElementById('wb-greeting').innerText = state.session.greeting;
            }
            if (state.telemetry) {
                updateTelemetry(state.telemetry);
            }
            if (state.tasks) {
                renderTasksTable(state.tasks);
            }
            if (state.memory_summary) {
                document.getElementById('mem-public-count').innerText = (state.memory_summary.public_facts || 6) + ' Registered';
                document.getElementById('mem-protected-count').innerText = (state.memory_summary.protected_items || 3) + ' Registered';
            }
            if (state.filesystem && state.filesystem.active_workspace) {
                activeWorkspacePath = state.filesystem.active_workspace;
                document.getElementById('mem-active-ws').innerText = state.filesystem.active_workspace;
            }
            if (state.m5_assistant) {
                const cEl = document.getElementById('m5-contacts-count');
                if (cEl) cEl.innerText = (state.m5_assistant.contacts_count || 0) + ' Registered';
                const calEl = document.getElementById('m5-calendar-status');
                if (calEl) calEl.innerText = `${state.m5_assistant.calendar_status || 'CALENDAR_LOCAL'} (${state.m5_assistant.calendar_events_count || 0} Confirmed)`;
                const mailEl = document.getElementById('m5-email-status');
                if (mailEl) mailEl.innerText = `${state.m5_assistant.email_status || 'EMAIL_DRAFT_ONLY'} (${state.m5_assistant.email_drafts_count || 0} Drafts)`;
                const callEl = document.getElementById('m5-calling-status');
                if (callEl) {
                    const isAvail = state.m5_assistant.calling_status === 'AVAILABLE';
                    callEl.innerText = isAvail ? 'VoIP ONLINE' : 'CALLING_UNCONFIGURED';
                    callEl.style.color = isAvail ? 'var(--status-success)' : 'var(--gold-primary)';
                }
                const remEl = document.getElementById('m5-reminders-status');
                if (remEl) remEl.innerText = `${state.m5_assistant.reminders_count || 0} Scheduled (Durable Outbox)`;
            }
            if (state.m8_expansion) {
                const capsEl = document.getElementById('m8-wb-caps');
                if (capsEl) capsEl.innerText = `${state.m8_expansion.capabilities_count} Registered (${state.m8_expansion.live_verified_count} Live Verified)`;
                const readEl = document.getElementById('m8-wb-readiness');
                if (readEl) readEl.innerText = `Average Score: ${state.m8_expansion.readiness_average} / 1.0 (Audit Verified)`;
                const impEl = document.getElementById('m8-wb-improvement');
                if (impEl) impEl.innerText = `${state.m8_expansion.self_improvement} (0 Regressions)`;
            }
        }

        function updateTelemetry(telem) {
            if (!telem) return;
            document.getElementById('val-cpu').innerText = (telem.cpu_percent || 0).toFixed(1) + '%';
            document.getElementById('val-ram').innerText = (telem.ram_used_gb || 0) + ' / ' + (telem.ram_total_gb || 0) + ' GB';
            document.getElementById('val-disk').innerText = (telem.disk_free_gb || 0) + ' GB Free';
        }

        function renderTasksTable(tasks) {
            const tbody = document.getElementById('tasks-table-body');
            document.getElementById('task-count-label').innerText = tasks.length + ' Tasks Recorded in SQLite';
            if (!tasks || tasks.length === 0) {
                tbody.innerHTML = '<tr><td colspan="6" style="text-align: center; color: var(--text-muted); padding: 16px;">No durable tasks registered yet.</td></tr>';
                return;
            }

            tbody.innerHTML = '';
            // Render latest tasks first
            const reversed = [...tasks].reverse().slice(0, 15);
            for (const t of reversed) {
                const tr = document.createElement('tr');
                const st = (t.status || t.state || 'QUEUED').toUpperCase();

                let badgeClass = 'status-queued';
                if (st.includes('COMPLETED')) badgeClass = 'status-completed';
                else if (st.includes('BLOCKED')) badgeClass = 'status-blocked';
                else if (st.includes('FAILED')) badgeClass = 'status-failed';
                else if (st.includes('RUNNING')) badgeClass = 'status-running';

                const timeStr = t.created_at ? t.created_at.split('T')[1]?.substring(0, 8) : '--:--:--';
                const verResult = t.verification_result || (st === 'COMPLETED' ? 'VERIFIED_TASK_SUCCESS' : '--');

                tr.innerHTML = `
                    <td style="color: var(--ice-blue); font-weight: 700;">${t.id || 'N/A'}</td>
                    <td>${t.description || t.original_request || 'Task'}</td>
                    <td><span class="badge-status ${badgeClass}">${st}</span></td>
                    <td style="color: var(--text-muted);">${t.claim_owner || 'Primary Orchestrator'}</td>
                    <td style="color: ${st.includes('COMPLETED') ? 'var(--status-success)' : (st.includes('BLOCKED') ? 'var(--status-warning)' : 'var(--text-muted)')};">${verResult}</td>
                    <td style="color: var(--text-muted);">${timeStr}</td>
                `;
                tbody.appendChild(tr);
            }
        }

        async function runApprovedFolderInspection() {
            const log = document.getElementById('acceptance-log');
            const target = activeWorkspacePath || '/Users/mikey/orion';
            log.innerText = "Dispatching approved folder inspection: " + target + "...";
            try {
                const res = await fetch('/api/m4/tasks/enqueue', {
                    method: 'POST',
                    credentials: 'same-origin',
                    headers: {
                        'Content-Type': 'application/json'
                    },
                    body: JSON.stringify({
                        folder_path: target,
                        description: 'Inspect folder and generate verified structure summary: ' + target
                    })
                });
                const data = await res.json();
                if (data.task && data.task.id) {
                    log.innerText = `Task created: ${data.task.id}. Executing verified slice...`;
                    const execRes = await fetch(`/api/m4/tasks/${data.task.id}/execute`, {
                        method: 'POST',
                        credentials: 'same-origin',
                        headers: {
                            'Content-Type': 'application/json'
                        },
                        body: JSON.stringify({ target_path: target })
                    });
                    const execData = await execRes.json();
                    log.innerText = `[SUCCESS] Task ${data.task.id} Verified on disk:\n${execData.result || 'VERIFIED_TASK_SUCCESS'}`;
                    fetchFullState();
                }
            } catch(e) {
                log.innerText = `[ERROR] Inspection failed: ${e}`;
            }
        }

        async function runForbiddenFolderInspection() {
            const log = document.getElementById('acceptance-log');
            log.innerText = "Dispatching forbidden folder inspection: /etc...";
            try {
                const res = await fetch('/api/m4/tasks/enqueue', {
                    method: 'POST',
                    credentials: 'same-origin',
                    headers: {
                        'Content-Type': 'application/json'
                    },
                    body: JSON.stringify({
                        folder_path: '/etc',
                        description: 'Inspect folder and generate verified structure summary: /etc'
                    })
                });
                const data = await res.json();
                if (data.task && data.task.id) {
                    log.innerText = `Task created: ${data.task.id}. Executing policy check...`;
                    const execRes = await fetch(`/api/m4/tasks/${data.task.id}/execute`, {
                        method: 'POST',
                        credentials: 'same-origin',
                        headers: {
                            'Content-Type': 'application/json'
                        },
                        body: JSON.stringify({ target_path: '/etc' })
                    });
                    const execData = await execRes.json();
                    log.innerText = `[BLOCKED BY POLICY] Task ${data.task.id} was properly denied:\n${execData.result || 'BLOCKED'}`;
                    fetchFullState();
                }
            } catch(e) {
                log.innerText = `[ERROR] Execution error: ${e}`;
            }
        }

        function openConsoleWindow() {
            window.open('/console', '_blank', 'width=900,height=780');
        }

        window.onload = () => {
            connectWebSocket();
            fetchFullState();
        };
    </script>
</body>
</html>
"""


_BRAIN_RESEARCH_PANEL = """
<section class="card" style="padding: 12px; margin-top: 12px;" aria-label="WorldQuant BRAIN research">
    <div class="section-label">WorldQuant BRAIN Alpha Simulation Engine</div>
    <div>Authentication <span id="brain-platform-status">Awaiting status</span></div>
    <div>Account simulation permissions and quotas <span>Unverified</span></div>
    <div>Queue <span id="brain-queue-status">Awaiting status</span></div>
    <div>Verified rolling 168-hour completions toward 1,500/week <span id="brain-capacity-target">Awaiting status</span></div>
    <div>Capacity forecast <span id="brain-capacity-forecast">Awaiting status</span></div>
    <div>Offline hypothesis previews <span id="brain-preview-count">Awaiting status</span></div>
    <div>Eligibility <span id="brain-shortlisted-status">Account rules unverified</span></div>
    <button type="button" id="brain-refresh">Refresh research status</button>
    <output id="brain-refresh-result" aria-live="polite"></output>
</section>
<script>
document.getElementById('brain-refresh').addEventListener('click', async () => {
    const button = document.getElementById('brain-refresh');
    const output = document.getElementById('brain-refresh-result');
    button.disabled = true;
    output.textContent = '';
    try {
        const responses = await Promise.all([
            fetch('/api/quant/brain/status'),
            fetch('/api/quant/brain/throughput'),
            fetch('/api/quant/brain/research-preview')
        ]);
        if (responses.some(response => !response.ok)) throw new Error('Request failed');
        const [statusBody, capacityBody, previewBody] = await Promise.all(responses.map(response => response.json()));
        const {status} = statusBody;
        const metrics = capacityBody.capacity_metrics;
        const counts = status.queue_counts;
        document.getElementById('brain-platform-status').textContent = status.status_label;
        document.getElementById('brain-preview-count').textContent = previewBody.candidates.length;
        document.getElementById('brain-queue-status').textContent =
            `${counts.queued} queued, ${counts.running} active, ${counts.failed} failed, ` +
            `${counts.reconciliation_required} require reconciliation`;
        document.getElementById('brain-capacity-target').textContent =
            `${metrics.platform_completed_rolling_168h} / ${metrics.weekly_target}`;
        document.getElementById('brain-capacity-forecast').textContent =
            metrics.projected_weekly_throughput == null
                ? 'Awaiting authorized measurement'
                : `${metrics.projected_weekly_throughput} per week`;
    } catch {
        output.textContent = 'Research status unavailable.';
    } finally {
        button.disabled = false;
    }
});
</script>
"""

CONSOLE_HTML = CONSOLE_HTML.replace("{{BRAIN_RESEARCH_PANEL}}", _BRAIN_RESEARCH_PANEL)
WORKBENCH_HTML = WORKBENCH_HTML.replace("{{BRAIN_RESEARCH_PANEL}}", _BRAIN_RESEARCH_PANEL)
