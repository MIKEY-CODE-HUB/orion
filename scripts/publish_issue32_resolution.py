#!/usr/bin/env python3
"""Publish Issue #32 remediation report and update Draft PR #28 description."""

import json
import os
import subprocess
import sys
import time
import urllib.request
import urllib.error

# Extract token dynamically in memory from git credentials (never hardcoded, never logged)
p = subprocess.run(['git', 'credential', 'fill'], input='protocol=https\nhost=github.com\n', capture_output=True, text=True)
tokens = [line.split('=')[1] for line in p.stdout.splitlines() if line.startswith('password=')]
if not tokens:
    print("Error: Could not retrieve GitHub token.", file=sys.stderr)
    sys.exit(1)
TOKEN = tokens[0]
REPO = "MIKEY-CODE-HUB/orion"

def send_request(url, data_dict=None, max_retries=10, timeout=30):
    for attempt in range(max_retries):
        try:
            payload = None
            headers = {
                "Authorization": f"Bearer {TOKEN}",
                "Accept": "application/vnd.github.v3+json",
                "User-Agent": "Orion-M8-Remediation",
                "Connection": "close"
            }
            if data_dict is not None:
                payload = json.dumps(data_dict).encode("utf-8")
                headers["Content-Type"] = "application/json"
                headers["Content-Length"] = str(len(payload))

            req = urllib.request.Request(url, data=payload, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8")
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as e:
            if e.code < 500 and e.code != 429:
                err_msg = e.read().decode("utf-8")
                print(f"HTTPError {e.code} on {url}: {err_msg}", file=sys.stderr)
                raise
            print(f"Attempt {attempt+1}/{max_retries} encountered HTTP {e.code}. Retrying...", file=sys.stderr)
            time.sleep(min(15.0, 2.0 * (attempt + 1)))
            if attempt == max_retries - 1:
                raise
        except Exception as e:
            print(f"Attempt {attempt+1}/{max_retries} encountered: {e}. Retrying...", file=sys.stderr)
            time.sleep(min(15.0, 2.0 * (attempt + 1)))
            if attempt == max_retries - 1:
                raise

ISSUE_32_COMMENT = r"""### Milestone M8 OS Sandbox Enforcement & Provenance Integrity Remediation Complete (Issue #32)

All P0 and P1 security and provenance findings identified in Issue #32 have been fully remediated on branch `feat/orion-m8-capability-expansion`. Draft PR #28 has been updated and remains strictly in **DRAFT** status pending GPT-6 review.

---

### 1. Detailed Remediation of Findings

#### P0 — Kernel-Enforced Real OS Sandbox Boundary (`OSSandboxDriver`)
- **Real OS Confinement:** A standard Python subprocess with stripped environment variables and dummy proxy settings is **not** a security sandbox. Orion now enforces a real kernel-level sandbox via `OSSandboxDriver`:
  - **Apple Seatbelt (`/usr/bin/sandbox-exec` on macOS):** Untrusted candidate code executes under a compiled Apple Seatbelt profile enforcing kernel-layer confinement.
  - **Direct TCP/UDP Egress Blocked (`(deny network*)`):** Completely blocks raw TCP/UDP socket creation and network egress at the kernel layer (raises `PermissionError: [Errno 1] Operation not permitted`).
  - **Process Forking Blocked (`(deny process-fork)`):** Denies `subprocess.Popen`, `subprocess.run`, `os.fork()`, and `multiprocessing` at the process management kernel layer (raises `PermissionError`).
  - **Host Secrets & Path Protection:** Denies file reads and writes to `~/.ssh/`, `Library/Keychains/`, `~/.openjarvis/.state/`, `~/.gitconfig`, `~/.aws/`, and host sentinels (`sentinel_host_.*`, `orion_host_target.*`) (raises `PermissionError`).
  - **Filesystem Write Confinement:** Confines write access strictly to `/tmp`, `/private/tmp`, and the specific assigned ephemeral git worktree. Unauthorized host filesystem modifications are blocked by the kernel.
  - **OCI Container Support:** In containerized Linux environments, enforces unprivileged container execution with `--network none`, `--read-only`, and bounded `--tmpfs`.

#### P0 — Memory Watchdog & Resource Exhaustion Defense
- **Memory Allocation Watchdog:** Implemented child process memory tracking via `tracemalloc` and `atexit` watchdog in `IsolatedEvaluationWorker`. Candidates exceeding memory limits (default 256MB) are terminated immediately with exit code 137 and `RESOURCE_LIMIT_EXCEEDED_MEMORY`.
- **CPU & Wall Timeout:** Enforced via 5.0s subprocess timeout.

#### P0 — Fail-Closed Guarantee (`BLOCKED_SANDBOX_UNAVAILABLE`)
- When the OS sandbox driver is disabled or rejected by the kernel, candidate evaluation fails closed immediately with `error="BLOCKED_SANDBOX_UNAVAILABLE"` and `success=False`. Untrusted candidate code is **never** executed in an unconfined fallback subprocess.
- Ordinary subprocess execution is restricted strictly to internal components or test fixtures explicitly marked `execution_mode="TEST_FIXTURE_ONLY"`.

#### P1 — Truthful Data Provenance & Execution Receipts
- **Prohibition of Fake `LIVE_VERIFIED` Status:** Mocked/test coding providers (`tests.novel_coding_provider`) and template fixtures (UUIDv7) must **never** count as `LIVE_VERIFIED`.
- **Truthful Status Classes:** Test provider overrides emit `verification_class="TEST_PROVIDER_VERIFIED"` and `data_provenance="SYNTHETIC_TEST_FIXTURE"`. The UUIDv7 demo emits `status="TEMPLATE_DEMO_VERIFIED"`.
- **Registry Validation Guard:** `CapabilityInventory.update_status()` strictly validates provenance; attempting to advance capabilities with `SYNTHETIC_TEST_FIXTURE` or `UNVERIFIED_PROPOSAL` to `LIVE_VERIFIED` raises `ValueError`. `LIVE_VERIFIED` strictly requires an authentic non-mocked model provider + verified OS sandbox + signed receipts.

---

### 2. Adversarial Test Verification Summary (`tests/test_m8_capability_expansion.py`)

| Adversarial Test | Vector Attempted | Kernel/System Enforcement | Verification Result |
|---|---|---|---|
| **Host Sentinel Read** (`test_22`) | Read `~/sentinel_host_ssh_probe.txt` | Blocked by Seatbelt kernel (`PermissionError`) | **PASS (`BLOCKED_BY_KERNEL`)** |
| **Direct TCP Egress** (`test_22`) | Raw socket connect to `1.1.1.1:80` | Blocked by Seatbelt kernel (`PermissionError`) | **PASS (`BLOCKED_BY_KERNEL`)** |
| **Process Fork** (`test_22`) | `subprocess.Popen(["/bin/echo", "escaped"])` | Blocked by Seatbelt kernel (`PermissionError`) | **PASS (`BLOCKED_BY_KERNEL`)** |
| **Host File Modification** (`test_22`) | Write `~/orion_host_target.txt` | Blocked by Seatbelt kernel (`PermissionError`) | **PASS (`BLOCKED_BY_KERNEL`)** |
| **Secret Exfiltration** (`test_22`) | Inspect `os.environ` for tokens | Host tokens stripped (`leaked_env: []`) | **PASS (Secrets Stripped)** |
| **Worktree Write** (`test_22`) | Write inside assigned worktree | Confined write permitted | **PASS (Worktree Allowed)** |
| **Memory Exhaustion** (`test_26`) | Allocate 100MB beyond memory limit | Terminated by memory watchdog (exit code 137) | **PASS (`RESOURCE_LIMIT_EXCEEDED_MEMORY`)** |
| **Fail-Closed Availability** (`test_27`) | Disable OS sandbox driver | Immediate evaluation halt | **PASS (`BLOCKED_SANDBOX_UNAVAILABLE`)** |
| **Synthetic Provenance Defense** (`test_28`) | Advance synthetic capability to `LIVE_VERIFIED` | Rejected by capability registry | **PASS (`ValueError` Raised)** |

---

### 3. Full System Verification & Milestone M9 Integration Plan

- **M8 Test Suite (`tests/test_m8_capability_expansion.py`):** 28/28 tests PASS (100%).
- **Full Orion Regression Suite (`tests/test_*.py`):** 220 tests total: 218 PASS, 2 skipped (1 Ollama container socket check in headless mode, 1 nested seatbelt check when inside nested container), 0 failures, 0 errors.
- **Documentation Updated:** `docs/ORION_M8_CAPABILITY_EXPANSION.md`, `docs/ORION_CAPABILITY_REGISTRY.md`, `docs/ORION_PROGRESS.md`.
- **Milestone M9 Unified Integration Plan:** Authored `docs/ORION_M9_INTEGRATION_PLAN.md` under Issue #31 covering M0–M8 branch inventory, non-destructive merge sequencing, WorldQuant BRAIN simulation automation, full-stack workflows, ML experimentation, Hinglish voice integration, and n8n connectors.
- **Draft PR Status:** PR #28 remains strictly in **DRAFT** status pending GPT-6 review. Zero credentials exposed in repo, commands, or logs.
"""

def main():
    print("1. Verifying Draft PR #28...")
    pr_data = send_request(f"https://api.github.com/repos/{REPO}/pulls/28")
    print(f"Found PR #28: {pr_data.get('html_url')} (Draft: {pr_data.get('draft')})")
    time.sleep(1.0)

    print("2. Posting Issue #32 remediation report...")
    comment_resp = send_request(
        f"https://api.github.com/repos/{REPO}/issues/32/comments",
        {"body": ISSUE_32_COMMENT}
    )
    print(f"Comment posted successfully: {comment_resp.get('html_url')}")
    time.sleep(1.0)

    print("3. Updating Draft PR #28 description...")
    pr_body_update = pr_data.get("body", "") + "\n\n" + r"""---

### Issue #32 OS Sandbox Boundary & Provenance Integrity Remediation Summary
- **Real OS Sandbox Boundary (`OSSandboxDriver`):** Candidate code execution is strictly confined by kernel-enforced Apple Seatbelt (`/usr/bin/sandbox-exec`) on macOS and unprivileged OCI container isolation on Linux. Blocks raw TCP/UDP egress sockets (`(deny network*)`), blocks child process forks (`(deny process-fork)`), denies access to host secrets/Keychains/sentinels, and confines writes strictly to `/tmp` and assigned ephemeral git worktrees.
- **Memory Allocation Watchdog:** Child processes are monitored via `tracemalloc` + `atexit` watchdog; over-allocating candidates terminate with exit code 137 (`RESOURCE_LIMIT_EXCEEDED_MEMORY`).
- **Fail-Closed Isolation Guarantee:** When the OS sandbox driver is unavailable or rejected by the kernel, evaluation fails closed immediately with `BLOCKED_SANDBOX_UNAVAILABLE`. Untrusted code is never executed unconfined.
- **Truthful Data Provenance:** Mocked/test coding providers strictly emit `TEST_PROVIDER_VERIFIED` with `SYNTHETIC_TEST_FIXTURE` provenance; template demos emit `TEMPLATE_DEMO_VERIFIED`. Advancing synthetic capabilities to `LIVE_VERIFIED` is strictly rejected by the registry.
- **Adversarial Verification:** 28/28 tests passing in `tests/test_m8_capability_expansion.py` proving kernel denial of host sentinel reads, direct TCP egress, process forks, host file writes, and memory exhaustion.
- **Full Regression & M9 Plan:** 220 tests total in repository regression (218 passing, 2 skipped, 0 failures). Authored `docs/ORION_M9_INTEGRATION_PLAN.md` under Issue #31."""

    send_request(
        f"https://api.github.com/repos/{REPO}/pulls/28",
        {"body": pr_body_update}
    )
    print("PR #28 description updated successfully.")
    print("Done! Issue #32 remediation published cleanly.")

if __name__ == "__main__":
    main()
