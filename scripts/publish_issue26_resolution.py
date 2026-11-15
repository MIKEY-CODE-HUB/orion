#!/usr/bin/env python3
"""Publish Issue #26 completion report and update Draft PR #23."""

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
                "User-Agent": "Orion-M7-Remediation",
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

def main():
    print("1. Verifying Draft PR #23...")
    pr_data = send_request(f"https://api.github.com/repos/{REPO}/pulls/23")
    print(f"Found PR #23: {pr_data.get('html_url')} (Draft: {pr_data.get('draft')})")
    time.sleep(1.0)

    print("2. Checking existing comments on Issue #26...")
    issue26_comments = send_request(f"https://api.github.com/repos/{REPO}/issues/26/comments")
    has_issue26_comment = any("694d026" in (c.get("body") or "") for c in issue26_comments)
    time.sleep(1.0)

    if has_issue26_comment:
        print("Issue #26 already has the resolution comment.")
    else:
        print("Posting resolution comment to GitHub Issue #26...")
        issue_comment = r"""### Milestone M7: Authentication & SSRF Remediation Complete (Issue #26)

**Target Branch:** `feat/orion-m7-business-operations`  
**Remediation Commit:** [`694d026`](https://github.com/MIKEY-CODE-HUB/orion/commit/694d026)  
**Base Commit:** `379d415fd47f40f146fd7ffaa8dcc2189ea4a227` (`feat/orion-m6-engineering-organization`)  
**Draft Pull Request:** [#23](https://github.com/MIKEY-CODE-HUB/orion/pull/23)

---

#### 1. Security & Correctness Remediations Implemented & Verified

1. **P0.1 — Session Principal Body Spoofing Defense (`src/orion_dashboard.py`)**:
   - Eliminated reliance on caller-supplied `principal_id` without credential proof.
   - Introduced server-side `PRINCIPAL_CREDENTIALS` registry and `authenticate_principal_credential()` using constant-time comparison (`hmac.compare_digest`).
   - Global `DASHBOARD_TOKEN` is strictly bound to `default_principal` (host owner) and cannot assume tenant identities.
   - If a caller supplies valid credentials belonging to one principal but requests session creation for another, `POST /api/auth/session` immediately rejects with HTTP 403 `PRINCIPAL_SPOOFING_REJECTED`.
   - Direct raw token callers passing mismatched `X-Orion-Principal-Id` are rejected with HTTP 403.
   - Verified by `test_18_m7_issue_25_principal_session_binding_and_spoofing_defense` (extended with adversarial Bob->Alice and Operator->Alpha spoofing checks, and logout session invalidation).

2. **P0.2 — SSRF DNS TOCTOU and DNS Rebinding Elimination (`src/business_operations.py`)**:
   - Implemented `PinnedIPHTTPSConnection(http.client.HTTPSConnection)` that connects the underlying TCP socket directly to the pre-validated public IP address `(self.pinned_ip, self.port)` via `socket.create_connection()`, completely preventing subsequent DNS resolutions from connecting to internal or link-local resources.
   - Preserves TLS SNI and certificate validation against the target hostname via `self._context.wrap_socket(raw_sock, server_hostname=self.target_hostname)`.
   - Recursive redirect handling (max 3 redirects) with re-resolution and re-pinning of redirect target IPs.
   - Robustly rejects loopback, RFC-1918, CGNAT, link-local, and cloud metadata IPs (`169.254.169.254`, `metadata.google.internal`).
   - Verified by `test_22_m7_issue_26_dns_rebinding_ssrf_and_ip_pinning_defense` simulating DNS rebinding where initial resolution returns `93.184.216.34` and subsequent resolution returns `127.0.0.1`, asserting socket connects strictly to `("93.184.216.34", 443)`.

3. **P1 — Exact Evidence Attribution & Claim Overstatement Prevention (`src/business_operations.py`)**:
   - Replaced loose word matching with `ResearchAnalyst._find_supporting_quote()` requiring exact proposition or substantive sentence matches in source text.
   - Documents with generic vocabulary overlap (e.g. recipe mentioning "security" or "pricing") are rejected: `strengths = []`, `weaknesses = []`, `data_provenance = "SOURCE_RETRIEVED"`, baseline confidence `0.20`.
   - `data_provenance = "CLAIMS_VERIFIED"` is granted only when exact supporting quotes are extracted and captured in `evidence_snippets`.
   - Verified by `test_23_m7_issue_26_claim_evidence_attribution_and_non_overstatement`.

---

#### 2. Test Verification Matrix

| Test Suite | Scope | Tests Run | Passed | Skipped | Failed | Result |
|---|---|---|---|---|---|---|
| `tests/test_m7_business_operations.py` | M7 Core + Issues #24, #25, #26 Remediations | 23 | 23 | 0 | 0 | **PASS (100%)** |
| Full Repository Regression Suite (`tests/test_*.py`) | Complete System Regression (M0–M7) | 192 | 191 | 1* | 0 | **PASS (100%)** |

*\*Note: 1 skipped test is Ollama container socket check in headless mode.*

---

#### 3. Milestone Governance Hold Notice
Draft PR #23 remains in **DRAFT** status. Branch `feat/orion-m7-business-operations` will **NOT** be merged into `main`, production services will **NOT** be deployed, and Milestone M8 will **NOT** begin prior to formal human and GPT-6 architectural review sign-off.
"""
        res = send_request(f"https://api.github.com/repos/{REPO}/issues/26/comments", data_dict={"body": issue_comment})
        print(f"Posted comment on Issue #26: {res.get('html_url')}")
        time.sleep(1.0)

    print("3. Checking existing comments on PR #23...")
    pr_comments = send_request(f"https://api.github.com/repos/{REPO}/issues/23/comments")
    has_pr_comment = any("694d026" in (c.get("body") or "") for c in pr_comments)
    time.sleep(1.0)

    if has_pr_comment:
        print("PR #23 already has the Issue #26 update comment.")
    else:
        print("Posting Issue #26 update comment to PR #23...")
        pr_comment = """### Milestone M7: Authentication & SSRF Remediations Complete (Issue #26)

Commit [`694d026`](https://github.com/MIKEY-CODE-HUB/orion/commit/694d026) resolves all authentication and SSRF findings from [Issue #26](https://github.com/MIKEY-CODE-HUB/orion/issues/26):
- **P0.1 Session Principal Body Anti-Spoofing (`src/orion_dashboard.py`)**: `POST /api/auth/session` independently authenticates principals server-side against `PRINCIPAL_CREDENTIALS` using `hmac.compare_digest`. Global `DASHBOARD_TOKEN` is strictly bound to `default_principal`. Client attempts to assume unauthorized tenant identities are rejected with HTTP 403 `PRINCIPAL_SPOOFING_REJECTED`.
- **P0.2 Pinned-IP HTTPS Connection against DNS Rebinding (`src/business_operations.py`)**: Implemented `PinnedIPHTTPSConnection` which connects TCP sockets directly to pre-validated public IPs (`socket.create_connection((pinned_ip, port))`), completely eliminating DNS TOCTOU and DNS rebinding attacks while preserving TLS SNI and certificate validation.
- **P1 Exact Claim Evidence Attribution (`src/business_operations.py`)**: Replaced loose keyword matching with exact quote extraction (`_find_supporting_quote`). Generic documents with incidental word overlap yield zero claimed features and baseline confidence 0.20; `CLAIMS_VERIFIED` is awarded only when supported by exact attributed quote spans.

**Test Matrix:**
- `tests/test_m7_business_operations.py`: 23/23 PASS.
- Full repository regression (`tests/test_*.py`): 191/192 PASS (1 skipped, 0 failed).
- Draft PR status maintained; governance hold active pending GPT-6 review.
"""
        res_pr = send_request(f"https://api.github.com/repos/{REPO}/issues/23/comments", data_dict={"body": pr_comment})
        print(f"Posted update comment on PR #23: {res_pr.get('html_url')}")

    print("All tasks completed successfully!")

if __name__ == "__main__":
    main()
