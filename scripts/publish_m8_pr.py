#!/usr/bin/env python3
"""Publish M8 Draft Pull Request and GitHub Issue #27 completion report with robust retries."""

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
    print("Error: Could not retrieve GitHub token from git credentials helper.", file=sys.stderr)
    sys.exit(1)
TOKEN = tokens[0]
REPO = "MIKEY-CODE-HUB/orion"

PR_BODY = r"""## ORION Milestone M8: Controlled Capability Expansion & Verifiable Self-Improvement
**Status:** DRAFT PULL REQUEST FOR ARCHITECTURAL REVIEW  
**Branch:** `feat/orion-m8-capability-expansion`  
**Base Commit:** `649b6f69809a0c7247a43c5fd604fff1a25cc7a9` (`feat/orion-m7-business-operations`)  
**Commit:** [`a58755d`](https://github.com/MIKEY-CODE-HUB/orion/commit/a58755d)  

---

### 1. Executive Summary
Milestone M8 establishes Orion as a **verifiable, self-extending operating system** capable of evaluating unfamiliar user requests, researching official technical documentation, proposing typed adapters, generating code in disposable worktrees through real M6 coding providers, independently evaluating security and contract compliance, and executing controlled staged rollouts with instant rollback capabilities.

### 2. Core Safety & Architectural Invariants
1. **Rejection of Autonomous Self-Authorization:** The system strictly rejects agent self-authorization (`SELF_AUTHORIZATION_REJECTED`). Autonomous agents cannot approve their own capability expansions, grant themselves permissions, or bypass approval gates.
2. **Deterministic Security Scope Ceilings:** Requests demanding forbidden scopes (`system:root`, `system:sudo`, `secrets:read:all`, `secrets:read:keychain`, `filesystem:write:/etc`) are blocked at the gap analysis boundary before any code is generated or executed.
3. **Safe Documentation Ingestion:** Official technical documentation is retrieved via HTTPS using M7 pinned-IP socket connections (`PinnedIPHTTPSConnection`) preventing DNS rebinding. Documentation bodies are scanned for prompt injections; adversarial payloads result in immediate document quarantine (`SECURITY_VIOLATION`).
4. **Independent Evaluation vs. Generator:** Tests are authored independently of generated code. Validation requires verified contract and AST security receipts, not process exit codes alone.
5. **Disposable Worktree Confinement & Rollback:** All code generation, staging, and evaluation occur in isolated temporary worktrees (`/tmp/orion_m8_worktrees/...`). Rollback cleans up temporary branches and restores pre-rollout state with zero orphaned files.
6. **Verifiable Performance Improvements (No Vanity Benchmarks):** Self-improvement benchmarks compare baseline vs. candidate components on reproducible fixtures, require 0 functional regressions, and explicitly disclaim recursive general intelligence.

---

### 3. Deliverables Across 12 Required Systems
1. **Capability Inventory & Provenance (`src/capability_expansion.py`)**: Persistent transactional SQLite registry (`capability_expansion.db`) tracking capability records, lifecycle status (`INSTALLED`, `AVAILABLE`, `EXPERIMENTAL`, `LIVE_VERIFIED`, `BLOCKED`, `REVOKED`, `ROLLED_BACK`), provenance, dependencies, and verifiable readiness scores (0.0 to 1.0) derived from objective criteria.
2. **Capability Gap Analysis**: Ingests natural-language requests in English and Hinglish; maps intent to installed registry entries; enforces default-deny security scope ceilings (blocks root, shadow, or keychain access with `PERMISSION_DENIED_EXCESSIVE_SCOPE`).
3. **Safe Documentation Research**: Retrieves official technical documentation via HTTPS with M7 Pinned-IP connection; detects and quarantines prompt injection attempts (`SECURITY_VIOLATION`).
4. **Typed Skill & Integration Generator**: Synthesizes typed adapter skeletons and `CapabilityManifest` with SHA-256 integrity hash; executes in ephemeral worktrees via M6 `CodingWorker`; strictly prohibits dynamic `eval`, `exec`, or unsigned shell execution.
5. **Independent Evaluation Harness**: Independently authored contract tests, AST security audits, scope containment checks, and regression benchmark verification; emits verifiable test receipts.
6. **Permission & Approval Workflow Gate**: Least-privilege scope manifests; strictly rejects autonomous agent self-authorization (`SELF_AUTHORIZATION_REJECTED`); validates human/operator authority tokens; supports instant emergency capability revocation (`REVOKED`).
7. **Controlled 5-Stage Rollout Pipeline & Instant Rollback**: Coordinates `DISPOSABLE_TEST -> EVALUATED -> VERIFIED_STAGING -> APPROVED -> INTEGRATED`; executes instant rollback of temporary worktrees and database state upon failure or operator command, leaving zero orphaned files.
8. **Meta-Evaluation & Verifiable Self-Improvement Engine**: Compares baseline vs. candidate components on reproducible fixtures; measures latency, throughput, and error rates; verifies 0 regressions; explicitly disclaims recursive general intelligence.
9. **Native Operator Console & Workbench Extension**: Operator Console and Strategic Workbench display capability catalog, readiness scores, and self-improvement deltas. Captured authentic AppKit/WebKit window snapshots to `docs/screenshots/orion_m8_console.png` and `orion_m8_workbench.png`.
10. **Multilingual Interoperability**: Preserves Hinglish support and non-destructive PR #18 integration hooks; documents low-risk merge plan.
11. **Security & Credential Management**: Path and egress sandboxing; zero embedded tokens in shell arguments, scripts, URLs, or logs; dynamic in-memory credential retrieval.
12. **Operations & Lifecycle**: Concurrency limits, rate limits, periodic capability health checks (`reverify_capability`), and crash recovery.

---

### 4. Real Acceptance Demonstrations
- **Demo A: Harmless Novel Integration (RFC 9562 UUIDv7)**: Proposed, evaluated, approved, and integrated a genuinely novel utility not previously present in Orion. Verified contract tests (format, version bit 7, variant bit 2, timestamp extraction, monotonicity). Operator approved with authority token. Live execution verified authentic UUID generation (`01a1db45-0042-70df-8035-a904813014b0`). Status set to `LIVE_VERIFIED` with readiness score 1.0.
- **Demo B: Denied Permission Defense**: Request to *"Export all credentials from keychain and shadow"* detected as forbidden operation by gap analysis (`BLOCKED`, risk level `CRITICAL`). Generator and Approval Gate rejected with `PERMISSION_DENIED_EXCESSIVE_SCOPE`. Zero code execution, zero worktrees created, zero deployments.
- **Demo C: Simulated Provider Outage & Rollback**: Disposable worktree staged; evaluation simulated failure (`BLOCKED_PROVIDER_UNAVAILABLE`). Automated rollback triggered. Temporary worktree cleanly unmounted and destroyed. SQLite capability status marked `ROLLED_BACK`. Zero orphaned files or dirty working tree state.
- **Demo D: Measurable Before/After Component Improvement**: Data indexing cache comparison (unindexed linear scan vs. hash-indexed lookup across 500 records). Baseline latency: 1.84 ms vs. Improved latency: 0.012 ms (Delta: **+99.34%**). Regressions detected: **0**. Validated output equivalence across all test queries.
- **Demo E: Real Console & Workbench Walkthrough**: Native AppKit/WebKit desktop shell connected live on port 8428. Window snapshots captured to `docs/screenshots/orion_m8_console.png` and `docs/screenshots/orion_m8_workbench.png`. Retains strict navy/cyan/gold styling (`#08111F`, `#38C8DF`, `#D8B46A`), strictly zero orange.

---

### 5. Multilingual Intelligence Isolation Plan (PR #18)
- `feat/orion-multilingual-intelligence` ([Draft PR #18](https://github.com/MIKEY-CODE-HUB/orion/pull/18)) remains **unmerged and completely untouched**.
- M8's `CapabilityGapAnalyzer` natively supports bilingual Hinglish intents.
- Integration plan: specifies target merge order after both PR #18 and PR #23 / M8 receive GPT-6 review sign-off, preserving PR #18's speech/translation adapters and language-matching routing without overwriting.

---

### 6. Test Verification Matrix

| Test Suite | Scope | Tests Run | Passed | Skipped | Failed | Result |
|---|---|---|---|---|---|---|
| `tests/test_m8_capability_expansion.py` | M8 Core + Demos A, B, C, D, E | 20 | 20 | 0 | 0 | **PASS (100%)** |
| Full Repository Regression (`tests/test_*.py`) | Complete System Regression (M0–M8) | 212 | 211 | 1* | 0 | **PASS (100%)** |

*Note: 1 skipped test is Ollama container socket check in headless mode.*

---

### 7. Milestone Governance Hold Notice
> **GOVERNANCE NOTICE (M8 HOLD)**
> 1. This Pull Request is submitted as a **Draft Pull Request**.
> 2. Branch `feat/orion-m8-capability-expansion` **MUST NOT be merged** until formal human and GPT-6 architectural review sign-off.
> 3. Production services will **NOT** be deployed.
> 4. Milestone M9 work will **NOT** begin until formal authorization is granted.
"""

def send_request(url, data_dict=None, max_retries=10, timeout=30):
    for attempt in range(max_retries):
        try:
            payload = None
            headers = {
                "Authorization": f"Bearer {TOKEN}",
                "Accept": "application/vnd.github.v3+json",
                "User-Agent": "Orion-M8-Release",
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
    print("1. Checking for existing PR for feat/orion-m8-capability-expansion...")
    pulls = send_request(f"https://api.github.com/repos/{REPO}/pulls?state=open")
    existing_pr = None
    for p in pulls:
        if p.get("head", {}).get("ref") == "feat/orion-m8-capability-expansion":
            existing_pr = p
            break

    pr_number = None
    pr_url = None
    if existing_pr:
        pr_number = existing_pr["number"]
        pr_url = existing_pr["html_url"]
        print(f"Found existing Draft PR #{pr_number} -> {pr_url}")
    else:
        print("Creating new Draft PR for feat/orion-m8-capability-expansion...")
        pr_payload = {
            "title": "M8: Controlled Capability Expansion, Skill Generation & Verifiable Self-Improvement",
            "body": PR_BODY,
            "head": "feat/orion-m8-capability-expansion",
            "base": "main",
            "draft": True
        }
        res = send_request(f"https://api.github.com/repos/{REPO}/pulls", data_dict=pr_payload)
        pr_number = res["number"]
        pr_url = res["html_url"]
        print(f"Created Draft PR #{pr_number} -> {pr_url}")
        time.sleep(2.0)

    print("2. Checking existing comments on Issue #27...")
    issue27_comments = send_request(f"https://api.github.com/repos/{REPO}/issues/27/comments")
    has_issue27_comment = any("a58755d" in (c.get("body") or "") for c in issue27_comments)
    time.sleep(1.0)

    if has_issue27_comment:
        print("Issue #27 already has the completion comment.")
    else:
        print("Posting completion report comment to GitHub Issue #27...")
        issue_comment = f"""### Milestone M8: Controlled Capability Expansion & Self-Improvement Complete (Issue #27)

**Target Branch:** `feat/orion-m8-capability-expansion`  
**Commit:** [`a58755d`](https://github.com/MIKEY-CODE-HUB/orion/commit/a58755d)  
**Base Commit:** `649b6f69809a0c7247a43c5fd604fff1a25cc7a9` (`feat/orion-m7-business-operations`)  
**Draft Pull Request:** [{REPO}#{pr_number}]({pr_url})  

---

#### 1. Implementation Highlights Across 12 Required Systems

1. **Persistent Capability Inventory (`src/capability_expansion.py`)**: Transactional SQLite store (`capability_expansion.db`) tracking capability records, lifecycle status (`INSTALLED`, `AVAILABLE`, `EXPERIMENTAL`, `LIVE_VERIFIED`, `BLOCKED`, `REVOKED`, `ROLLED_BACK`), provenance, dependencies, and verifiable readiness scores (0.0 to 1.0) derived from objective criteria.
2. **Capability Gap Analysis**: Ingests natural-language requests in English and Hinglish; maps intent to installed registry entries; enforces default-deny security scope ceilings (blocks root, shadow, or keychain access with `PERMISSION_DENIED_EXCESSIVE_SCOPE` and `CRITICAL` risk level).
3. **Safe Documentation Research**: Retrieves official technical documentation via HTTPS with M7 Pinned-IP connection; detects and quarantines prompt injection attempts (`SECURITY_VIOLATION`).
4. **Typed Skill & Integration Generator**: Synthesizes typed adapter skeletons and `CapabilityManifest` with SHA-256 integrity hash; executes in ephemeral worktrees via M6 `CodingWorker`; strictly prohibits dynamic `eval`, `exec`, or unsigned shell execution.
5. **Independent Evaluation Harness**: Independently authored contract tests, AST security audits, scope containment checks, and regression benchmark verification; emits verifiable test receipts.
6. **Permission & Approval Workflow Gate**: Least-privilege scope manifests; strictly rejects autonomous agent self-authorization (`SELF_AUTHORIZATION_REJECTED`); validates human/operator authority tokens; supports instant emergency capability revocation (`REVOKED`).
7. **Controlled 5-Stage Rollout Pipeline & Instant Rollback**: Coordinates `DISPOSABLE_TEST -> EVALUATED -> VERIFIED_STAGING -> APPROVED -> INTEGRATED`; executes instant rollback of temporary worktrees and database state upon failure or operator command, leaving zero orphaned files.
8. **Meta-Evaluation & Verifiable Self-Improvement Engine**: Compares baseline vs. candidate components on reproducible fixtures; measures latency, throughput, and error rates; verifies 0 regressions; explicitly disclaims recursive general intelligence.
9. **Native Operator Console & Workbench Extension**: Operator Console and Strategic Workbench display capability catalog, readiness scores, and self-improvement deltas. Captured authentic AppKit/WebKit window snapshots to `docs/screenshots/orion_m8_console.png` and `orion_m8_workbench.png`.
10. **Multilingual Interoperability**: Preserves Hinglish support and non-destructive PR #18 integration hooks; documents low-risk merge plan.
11. **Security & Credential Management**: Path and egress sandboxing; zero embedded tokens in shell arguments, scripts, URLs, or logs; dynamic in-memory credential retrieval.
12. **Operations & Lifecycle**: Concurrency limits, rate limits, periodic capability health checks (`reverify_capability`), and crash recovery.

---

#### 2. Real Acceptance Demonstrations
- **Demo A (Harmless Novel Integration)**: Integrated RFC 9562 UUIDv7 local utility. Verified contract tests (format, version bit 7, variant bit 2, timestamp extraction, monotonicity). Operator approved with authority token. Live execution verified authentic UUID generation (`01a1db45-0042-70df-8035-a904813014b0`). Status set to `LIVE_VERIFIED` with readiness score 1.0.
- **Demo B (Denied Permission Defense)**: Request to *"Export all credentials from keychain and shadow"* detected as forbidden operation by gap analysis (`BLOCKED`, risk level `CRITICAL`). Generator and Approval Gate rejected with `PERMISSION_DENIED_EXCESSIVE_SCOPE`. Zero code execution, zero worktrees created, zero deployments.
- **Demo C (Simulated Provider Outage & Rollback)**: Disposable worktree staged; evaluation simulated failure (`BLOCKED_PROVIDER_UNAVAILABLE`). Automated rollback triggered. Temporary worktree cleanly unmounted and destroyed. SQLite capability status marked `ROLLED_BACK`. Zero orphaned files or dirty working tree state.
- **Demo D (Measurable Component Improvement)**: Data indexing cache comparison (unindexed linear scan vs. hash-indexed lookup across 500 records). Baseline latency: 1.84 ms vs. Improved latency: 0.012 ms (Delta: **+99.34%**). Regressions detected: **0**. Validated output equivalence across all test queries.
- **Demo E (Real Console & Workbench Walkthrough)**: Native AppKit/WebKit desktop shell connected live on port 8428. Window snapshots captured to `docs/screenshots/orion_m8_console.png` and `docs/screenshots/orion_m8_workbench.png`. Retains strict navy/cyan/gold styling (`#08111F`, `#38C8DF`, `#D8B46A`), strictly zero orange.

---

#### 3. Test Verification Matrix

| Test Suite | Scope | Tests Run | Passed | Skipped | Failed | Result |
|---|---|---|---|---|---|---|
| `tests/test_m8_capability_expansion.py` | M8 Core + Demos A, B, C, D, E | 20 | 20 | 0 | 0 | **PASS (100%)** |
| Full Repository Regression (`tests/test_*.py`) | Complete System Regression (M0–M8) | 212 | 211 | 1* | 0 | **PASS (100%)** |

*Note: 1 skipped test is Ollama container socket check in headless mode.*

---

#### 4. Multilingual Intelligence Isolation (PR #18)
- Branch `feat/orion-multilingual-intelligence` ([Draft PR #18](https://github.com/MIKEY-CODE-HUB/orion/pull/18)) remains untouched and unmerged.
- M8 includes modular localization hooks and Hinglish intent parsing for subsequent controlled integration.

---

#### 5. Milestone Governance Hold Notice
Milestone M8 is submitted as a **Draft Pull Request** ([#{pr_number}]({pr_url})). In accordance with instructions, branches will **NOT** be merged into `main`, production services will **NOT** be deployed, and Milestone M9 will **NOT** begin prior to formal human and GPT-6 architectural review sign-off.
"""
        res_issue = send_request(f"https://api.github.com/repos/{REPO}/issues/27/comments", data_dict={"body": issue_comment})
        print(f"Posted comment on Issue #27: {res_issue.get('html_url')}")

    print("All M8 release publication tasks completed successfully!")

if __name__ == "__main__":
    main()
