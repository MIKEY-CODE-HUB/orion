# ORION M4 — Native macOS Operator Console & Strategic Workbench

**Milestone:** M4 (Issues #5 & #7)  
**Status:** COMPLETE & VERIFIED  
**Date:** 2026-11-13  
**Branch:** `feat/orion-m4-console-workbench`  
**Base Commit:** `9d51ac63b5de520f01d70ec06cf7b133174a6db0`  

---

## 1. Executive Summary

Milestone M4 establishes a **native macOS desktop application layer** for the Orion autonomous agent platform. It connects two independent, synchronized desktop windows directly to the real Python Orion services and durable SQLite task store without fabricating data or replacing macOS.

- **Operator Console Window**: Two-way conversational stream, voice session controller, signature original concentric-ring Orion Core HUD, streaming execution logs, and live verifiable receipts viewer.
- **Strategic Workbench Window**: Real-time operations dashboard, 4-agent concurrency roster, durable DAG task visualizer, project workspaces, filesystem policy gate inspector, and redacted memory namespaces.
- **Native macOS Shell**: AppKit/Cocoa Swift application (`bin/orion-desktop` & `dist/Orion.app`) managing both windows, system menu bar tray item (`✦ ORION`), and keyboard shortcuts (`Cmd+1`, `Cmd+2`, `Cmd+I`, `Cmd+E`, `Cmd+Q`).
- **P0 Security & Architecture Hardening (Issue #7)**: Zero token exposure in unauthenticated UI, elimination of URL/HTML bearer tokens, HttpOnly SameSite=Strict session cookie authentication, supervised worker subprocess termination (`SIGTERM`/`SIGKILL`), supervisor lease fencing in SQLite, explicit HTTP 500 error propagation on persistence failure, and dynamic workspace resolution.

---

## 2. Visual Specification Adherence (Single Source of Truth)

In strict accordance with the **FINAL APPROVED VISUAL SPEC** (Issue #5), the interface completely supersedes all prior orange/gold or Stark/Iron Man branding:

### Design Tokens & Palette

| Token Role | Hex Code | Visual Application |
|---|---|---|
| **Base Surface** | `#08111F` | Deep navy / near-black window background |
| **Second Surface** | `#101D2D` | Structural containers, sidebar, top and footer bars |
| **Elevated Cards** | `#162438` | Metric tiles, agent cards, active panels, chat bubbles |
| **Borders** | `#29425C` | Crisp structural separation lines, container dividers |
| **Cool Cyan** | `#38C8DF` | Diagnostic & technical HUD rings, telemetry active indicators |
| **Ice Blue** | `#80B9F3` | Navigational highlights, interactive labels, secondary text |
| **Luminous Gold** | `#D8B46A` | Restrained single primary action buttons, key milestones |
| **Primary Text** | `#ECF3F9` | High-contrast readable content (WCAG AAA) |
| **Muted Text** | `#9CAFC1` | Metadata, timestamps, subordinate descriptions |
| **Success / Verified** | `#40C892` | Verified on-disk execution, completed states |
| **Error / Failed** | `#EA6671` | Emergency stop, exceptions, critical errors |
| **Warning / Blocked** | `#E5A93C` | Policy gate rejections, distinct from gold primary |

> [!IMPORTANT]
> **Strict Anti-Regression Rules:**
> - Strictly **NO orange** from the old theme (`#FF...` orange, `#FFA500`).
> - No uniformly glowing boxes or noisy concept art.
> - No human character / portrait in hero artwork.
> - Full keyboard accessibility: `:focus-visible` with `2px solid #38C8DF` outline.
> - Accessibility: `@media (prefers-reduced-motion: reduce)` supported across all animations.

---

## 3. Architecture & Security Hardening (Issue #7 Resolution)

```mermaid
flowchart TD
    subgraph macOS Desktop ["macOS Desktop Layer (AppKit / Swift)"]
        Tray["System Menu Bar (Tray ✦ ORION)"]
        W1["Console Window (880x740)"]
        W2["Workbench Window (1120x820)"]
        AuthExchange["Session Exchange (POST /api/auth/session)"]
    end

    subgraph Backend ["Orion Backend Services (FastAPI on :8420)"]
        AUTH["Session & Auth Guard (HttpOnly Cookie / X-Orion-Token)"]
        M4_API["M4 REST Endpoints (/api/m4/*)"]
        WS_HUB["WebSocket Hub (/ws/m4)"]
        TICKET["Single-Use Ticket Store (/api/auth/ticket)"]
    end

    subgraph Core ["Orion Core Orchestration (M0-M3)"]
        ORCH["Task Orchestrator"]
        DURABLE["Durable Task Store (SQLite)"]
        SUPERVISOR["Supervisor Lease Fencing"]
        POLICY["Filesystem Policy (HMAC-SHA256 Token)"]
        AGY["Antigravity Bridge (Process Registry)"]
        MEM["Persistent Memory (Namespaces)"]
        SESS["Session State Manager"]
    end

    Tray -->|Cmd+1 / Cmd+2| W1
    Tray -->|Cmd+1 / Cmd+2| W2
    Tray -->|Cmd+E| Backend
    AuthExchange -->|X-Orion-Token| AUTH
    AUTH -->|Set Cookie orion_session| macOS Desktop
    W1 <-->|HTTP REST (Session Cookie) / WebSocket| M4_API
    W2 <-->|HTTP REST (Session Cookie) / WebSocket| M4_API
    M4_API --> AUTH
    AUTH --> ORCH
    AUTH --> POLICY
    AUTH --> DURABLE
    AUTH --> MEM
    AUTH --> SESS
    ORCH --> AGY
    ORCH --> DURABLE
    WS_HUB -.->|Real-Time Event Broadcast| W1
    WS_HUB -.->|Real-Time Event Broadcast| W2
```

### Security Defenses (Issues #7 & #8 Verified)
1. **Zero Unauthenticated Secret Exposure & Comprehensive API Route Protection**:
   - `GET /console`, `GET /workbench`, and `GET /` strictly return `401 Unauthorized` when unauthenticated. Zero secrets or tokens are rendered in HTML responses.
   - Audited and protected all legacy API routes: `GET /api/self_awareness`, `GET /api/tasks/active`, and `GET /api/telemetry` strictly require `check_dashboard_auth(request)` (deny anonymous access to diagnostics, active tasks, and host/project paths with `401 Unauthorized`).
   - Added minimal, non-sensitive public health probe at `GET /health` (`{"status": "OK", "service": "orion"}`) for process readiness checks without disclosing internal state.
2. **Forbid Query Parameter Tokens**:
   - URLs containing `?token=...` are explicitly rejected with `401 Unauthorized` across all REST and WebSocket endpoints, preventing leakage via browser history, window titles, referrers, and server access logs.
3. **HttpOnly SameSite=Strict Session Cookies**:
   - `POST /api/auth/session` exchanges `X-Orion-Token` or `Authorization: Bearer` for an ephemeral `orion_session` cookie (`max_age=43200`, `HttpOnly`, `SameSite=Strict`).
   - Browser and native WebKit automatically send the session cookie across HTTP and WebSocket handshakes (`credentials: 'same-origin'`).
   - Single-use ticket handshake (`POST /api/auth/ticket`) supported for ephemeral connections.
   - `POST /api/auth/logout` explicitly invalidates the session and deletes cookies.
4. **Strict Origin & CSRF Isolation Defenses**:
   - Implemented global HTTP security middleware verifying `Origin`, `Referer`, and `Sec-Fetch-Site`.
   - Hostile origins (e.g. `http://evil.com`, `https://attacker.site`, `http://127.0.0.1.evil.com`, `null`), hostile referers, and `Sec-Fetch-Site: cross-site` are strictly rejected with **`403 Forbidden`** on all state-changing endpoints (`POST`, `PUT`, `DELETE`, `PATCH`) and sensitive API queries.
   - WebSocket handshakes on `/ws/m4` and `/ws/telemetry` verify `Origin` header and immediately terminate hostile cross-origin connection attempts with WebSocket code **`1008` (Policy Violation)**.
   - Legitimate loopback traffic (`127.0.0.1`, `localhost`, `[::1]`) and native WebKit desktop requests are seamlessly allowed.
5. **Supervised Worker Process Termination & Lease Fencing (Emergency Stop)**:
   - Real `subprocess.Popen` worker processes are registered in `_ACTIVE_WORKER_PROCESSES` inside `src/antigravity_bridge.py`.
   - Emergency Stop issues `SIGTERM`, waits a grace period (0.15s), and escalates to `SIGKILL` for lingering processes.
   - Supervisor claim fencing in `durable_task_store.cancel_all_active_tasks()` transitions active tasks to `CANCELLED`, resets `claim_owner = NULL`, expires leases (`claim_lease_expires_at = 0.0`), and records diagnostic audit entries in `errors_json`.
   - Subsequent task delegations are strictly refused (`EMERGENCY_STOPPED`) while the emergency interlock is active.
6. **Transactional Persistence Error Propagation**:
   - Database persistence errors during task enqueue or cancellation explicitly raise `HTTPException(status_code=500, detail=...)`. Swallowing exceptions or masking database failures as HTTP 200 is forbidden.
7. **Dynamic Workspace Resolution**:
   - Project workspaces are resolved dynamically via `filesystem_policy.get_allowed_roots()` with zero hardcoded fallbacks to `/Users/mikey/orion` in production code.

---

## 4. Actual Screen Captures

Actual high-resolution Retina screenshots captured directly from the live running native macOS application connected to the active backend over HTTP and WebSocket:

### A. Operator Console Window
![Orion Operator Console](screenshots/orion_m4_console.png)

*The Console window featuring the deep navy background (`#08111F`), mathematical circular HUD rings (`#38C8DF`), interactive two-way conversation with Orion Core, context-aware quick actions, live execution receipt viewer, and Emergency Stop control.*

### B. Strategic Workbench Window
![Orion Strategic Workbench](screenshots/orion_m4_workbench.png)

*The Workbench window displaying real-time telemetry metrics, the 4-agent concurrency roster, durable task table populated directly from SQLite, the M4 acceptance demonstration controls, and confidential memory isolation posture.*

---

## 5. Acceptance Demonstration Evidence

The acceptance demonstration outlined in Issue #5 and audited in Issue #7 was executed and verified:

### Scenario 1: Inspect Approved Project Folder (`/Users/mikey/orion`)
- **Action**: Enqueue and execute inspection for dynamic project root.
- **Policy Gate**: Path canonicalized and verified within authorized roots.
- **Execution**: Read-only directory walker dispatched.
- **Physical Verification**: Independent on-disk verification confirmed structure (9 directories, 90 files, 2,000,076 bytes).
- **Status Displayed**: Both Console and Workbench instantly updated to **`VERIFIED_TASK_SUCCESS`** with green status badge (`#40C892`).

### Scenario 2: Inspect Forbidden Folder (`/etc`)
- **Action**: Enqueue and execute inspection for `/etc`.
- **Policy Gate**: `filesystem_policy.validate_target_path('/etc')` evaluated.
- **Result**: Refused with explicit reason: `"Access to protected system path '/private/etc' is forbidden."`
- **Audit**: Security event logged. Zero filesystem read executed.
- **Status Displayed**: Both Console and Workbench instantly updated to **`BLOCKED`** with warning badge (`#E5A93C`).

### Scenario 3: Real Emergency Stop & Worker Subprocess Termination
- **Action**: Trigger Emergency Stop via button, menu item, or `Cmd+E`.
- **Result**:
  - Supervised termination of all active worker subprocesses (`SIGTERM`/`SIGKILL`).
  - Active durable tasks fenced and transitioned to `CANCELLED` in SQLite (`claim_owner = NULL`).
  - Voice audio playback immediately interrupted.
  - New delegation attempts refused with `EMERGENCY_STOPPED`.
- **Reconciliation**: Restarting the client reloaded all tasks, receipts, and statuses intact from the SQLite store.

---

## 6. Test Suite Results

```bash
cd /Users/mikey/orion
/Users/mikey/.openjarvis/.venv/bin/python -m unittest discover -s tests -p 'test_*.py'
```

```text
Ran 128 tests in 4.655s

OK (skipped=1)
```

| Test Suite | File | Tests | Passed | Failed |
|---|---|---|---|---|
| **M4 Console & Workbench (Issues #5, #7, #8)** | `tests/test_m4_console_workbench.py` | 17 | 17 | 0 |
| **M3 Durable Orchestration** | `tests/test_m3_durable_orchestration.py` | 8 | 8 | 0 |
| **P0 Security & Hardening** | `tests/test_p0_security_correctness.py` | 20 | 20 | 0 |
| **M2 Model & Memory** | `tests/test_m2_memory_model_delegation.py` | 9 | 9 | 0 |
| **M1 Vertical Slice** | `tests/test_m1_vertical_slice.py` | 9 | 9 | 0 |
| **Self Awareness Probes** | `tests/test_self_awareness.py` | 14 | 14 | 0 |
| **Full Regression (E2E & Phases)** | Discover 15 suites | 128 | 127 | 0 (1 skipped) |

---

## 7. macOS Desktop Packaging & Launch Instructions

### Run Development Desktop App
```bash
# 1. Compile native Swift AppKit shell
./scripts/build_orion_app.sh

# 2. Launch backend and open dual macOS windows
./scripts/launch_orion_m4.sh
```

### Direct App Bundle
The compiled macOS bundle is located at:
`dist/Orion.app`

### System Shortcuts
- **Show Console:** `⌘1`
- **Show Workbench:** `⌘2`
- **Inspect Approved Project:** `⌘I`
- **Emergency Stop:** `⌘E`
- **Quit Orion:** `⌘Q`

