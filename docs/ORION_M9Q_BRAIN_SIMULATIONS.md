# ORION Milestone M9-Q: WorldQuant BRAIN Alpha Simulation Engine
**Date:** 2026-11-15  
**Milestone:** M9-Q (WorldQuant BRAIN Simulation Engine & 1,500/Week Throughput Modeling)  
**Branch:** `feat/orion-m9q-brain-simulations`  
**GitHub Issue:** [#34](https://github.com/MIKEY-CODE-HUB/orion/issues/34)  

---

## 1. Executive Summary & Core Objective

Milestone M9-Q delivers an authorized, rate-limited, and durable WorldQuant BRAIN Alpha simulation subsystem for Orion. It establishes a disciplined quantitative pipeline capable of formulating, validating, pacing, simulating, and evaluating alpha signals on the official WorldQuant BRAIN platform (`https://api.worldquantbrain.com`) while strictly adhering to platform terms of use, consultant account entitlements, rate-limit policies, and cryptographic security boundaries.

### Key Deliverables:
1. **Secure Multi-Tier Credential Provider:** Secure lookup across macOS Keychain (`orion_worldquant_brain`), sanitized environment variables (`WORLDQUANT_BRAIN_EMAIL`/`PASSWORD`), and `~/.openjarvis/.state/brain_credentials.json` (strictly enforcing `0600` permissions).
2. **Fail-Closed Truthful Provenance:** When credentials are absent or unconfigured, the system reports `BLOCKED_ACCESS` with actionable setup guidance. Synthetic test fixtures are strictly labeled `SYNTHETIC_TEST_FIXTURE` and barred from `LIVE_PLATFORM_VERIFIED`.
3. **FastExpr AST Validator & Canonical Deduplication:** Validates expression grammar across Time-Series, Cross-Sectional, Group, and Mathematical operators. Enforces canonical normalization and SHA-256 `alpha_hash` deduplication (`DUPLICATE_ALPHA_IGNORED`).
4. **50-Alpha Offline Fixture:** Comprehensive catalog of 50 legitimate quantitative formulas spanning Momentum, Mean Reversion, Volume/Liquidity, Fundamentals, and Multi-Factor models.
5. **Durable Transactional Queue (`brain_simulation_queue.db`):** 4-table SQLite schema with atomic batch claims, worker lease heartbeats, crash/reboot recovery, granular cancellation, and global emergency stop circuit breaker (`emergency_stop`).
6. **Concurrency Limiting & 429 Backoff:** Strict concurrency limit of 3 simulations, sliding-window token bucket (60 req/min), and exponential backoff with randomized jitter on HTTP 429 (`Retry-After`).
7. **Consultant Qualification Gate:** Filters simulation results against standard criteria: Sharpe $\ge 1.25$, Fitness $\ge 1.0$, Turnover $1\% \le T \le 70\%$, Drawdown $\le 25\%$.
8. **Cryptographic AuthorityToken Submission Gate:** Action and target bound `AuthorityToken` (`action="BRAIN_ALPHA_SUBMISSION"`) with single-use nonce consumption in SQLite and strict denial of autonomous agent self-authorization (`SELF_AUTHORIZATION_REJECTED`).
9. **Throughput Reporting:** Count unique authenticated terminal successes and forecast against 1,500 per rolling week once sustainable account throughput and operating hours are verified.
10. **Native UI & REST API:** Integrated status cards into Operator Console and Strategic Workbench adhering strictly to dark navy / ice blue / cyan / gold styling (zero orange). Added 10 authenticated REST endpoints and conversational Hinglish voice dispatch.

---

## 2. WorldQuant BRAIN Platform & API Architecture

### Platform Discovery & API Investigation
- **Official Base URL:** `https://api.worldquantbrain.com`
- **DNS Resolution:** Verified resolvable to `44.205.107.73` (AWS us-east-1).
- **Authentication:** `POST /authentication` accepting HTTP Basic Auth (`email:password`). Returns user session cookie / token.
- **Simulation Submission:** `POST /simulations` with payload:
  ```json
  {
    "type": "REGULAR",
    "settings": {
      "instrumentType": "EQUITY",
      "region": "USA",
      "universe": "TOP3000",
      "delay": 1,
      "decay": 5,
      "neutralization": "INDUSTRY",
      "truncation": 0.08,
      "pasteurization": "ON",
      "unitHandling": "VERIFY",
      "nanHandling": "OFF",
      "language": "FASTEXPR",
      "visualization": false
    },
    "regular": "rank(ts_rank(volume, 10)) * group_zscore(returns, industry)"
  }
  ```
  Returns HTTP 201 with `Location: https://api.worldquantbrain.com/simulations/{id}` header.
- **Simulation Polling:** `GET /simulations/{id}` until `status` transitions to `COMPLETE` or `ERROR`. Responses provide `Retry-After` headers during processing.
- **Result Metrics:** Ingestion extracts `sharpe`, `fitness`, `turnover`, `drawdown`, `margin`, `returns`, and platform `checks`.

### Safe Credential Storage & Lookup Order
1. **Sanitized Environment:** `WORLDQUANT_BRAIN_EMAIL` and `WORLDQUANT_BRAIN_PASSWORD`.
2. **Secure Credentials File:** `~/.openjarvis/.state/brain_credentials.json` (file mode strictly validated for `0600`; world-readable files are rejected with `BrainSecurityError`).
3. **macOS Keychain:** `security find-generic-password -s "orion_worldquant_brain" -g`.

When no credentials are found, `BrainCredentialsProvider.is_configured()` returns `False`, and all client simulation calls fail closed with `BrainCredentialsMissingError` (`BLOCKED_ACCESS`).

---

## 3. FastExpr Validation & Canonical Deduplication

### Supported Grammar & Operator Categories
- **Time-Series (TS) Operators:** `ts_rank`, `ts_corr`, `ts_covariance`, `ts_std_dev`, `ts_decay_linear`, `ts_delay`, `ts_delta`, `ts_mean`, `ts_sum`, `ts_min`, `ts_max`, `ts_argmax`, `ts_argmin`, `ts_product`, `ts_zscore`, `ts_skewness`, `ts_kurtosis`.
- **Cross-Sectional (CS) Operators:** `rank`, `scale`, `zscore`, `quantile`, `normalize`, `densify`.
- **Group Operators:** `group_zscore`, `group_rank`, `group_neutralize`, `group_mean`, `group_sum`, `group_max`, `group_min`.
- **Mathematical & Arithmetic:** `abs`, `log`, `sign`, `signed_power`, `sqrt`, `min`, `max`, `+`, `-`, `*`, `/`.
- **Logical & Conditional:** `? :` ternary operator, `<`, `<=`, `>`, `>=`, `==`, `!=`, `&&`, `||`, `!`.
- **Supported Fields:** `open`, `high`, `low`, `close`, `volume`, `vwap`, `returns`, `cap`, `sharesout`, `industry`, `sector`, `subindustry`.

### Security Hardening
- Prohibits semicolons, statement terminators, dunder methods (`__`), OS commands, quotes, and unlisted identifiers (`BrainValidationError`).
- Validates balanced parentheses and ternary operators.

### Canonical Deduplication (`alpha_hash`)
Expressions and settings are normalized:
- Lowercase tokens and whitespace collapsing.
- Deterministic alphabetical JSON serialization of simulation settings (`region`, `universe`, `delay`, `decay`, `neutralization`, etc.).
- Computes SHA-256 fingerprint:
  $$\text{alpha\_hash} = \text{SHA256}(\text{normalized\_expression} + "::" + \text{canonical\_settings\_json})$$
Identical expressions formatted with varying whitespace or casing generate the exact same `alpha_hash`, preventing duplicate compute waste.

---

## 4. Durable Transactional Queue Schema

All simulation states are persisted in SQLite at `~/.openjarvis/.state/brain_simulation_queue.db`.

```mermaid
erDiagram
    BRAIN_SIMULATION_QUEUE ||--o| BRAIN_SIMULATION_RESULTS : produces
    BRAIN_SIMULATION_QUEUE ||--o| BRAIN_ALPHA_SUBMISSIONS : submitted_as
    
    BRAIN_SIMULATION_QUEUE {
        string alpha_id PK
        string alpha_hash UK
        string expression
        string settings_json
        string status
        int priority
        string lease_worker
        float lease_expires_at
        int retry_count
        string error_message
        string created_at
        string updated_at
    }
    
    BRAIN_SIMULATION_RESULTS {
        string alpha_id PK, FK
        string alpha_hash
        string platform_sim_id
        string status
        float sharpe
        float fitness
        float turnover
        float drawdown
        float margin
        float returns
        string metrics_json
        string checks_json
        int is_shortlisted
        string provenance
        string raw_receipt_json
        string completed_at
    }
    
    BRAIN_ALPHA_SUBMISSIONS {
        string submission_id PK
        string alpha_id FK
        string platform_alpha_id
        string operator_principal
        string authority_token_hash
        string token_nonce_consumed UK
        string status
        string submitted_at
    }

    BRAIN_RATE_LIMIT_EVENTS {
        string event_id PK
        float timestamp
        int status_code
        float retry_after_sec
    }
```

### Queue Mechanics & Fault Tolerance
1. **Atomic Batch Claims:** `claim_batch` claims up to $N$ pending alphas using `BEGIN IMMEDIATE` and assigns worker leases (`lease_expires_at`).
2. **Worker Lease Heartbeats:** Long-running simulations renew their lease via `heartbeat_lease` to prevent premature recovery.
3. **Crash & Reboot Recovery:** `recover_abandoned_leases` identifies abandoned `RUNNING` tasks whose lease has expired and restores them to `QUEUED` while incrementing `retry_count`.
4. **Granular Cancellation:** `cancel_alpha` transitions queued or running alphas to `CANCELLED`.
5. **Emergency Stop Circuit Breaker:** `emergency_stop` trips the global interlock, cancelling all active runs and rejecting new queue admissions with `EMERGENCY_STOP_ACTIVE`.

---

## 5. Concurrency Pacing & Rate Limit Engine

Adheres to WorldQuant BRAIN platform acceptable use and queue policies:
- **Maximum Concurrent Simulations:** $3$ active simulations.
- **Sliding-Window Token Bucket:** $60$ requests per minute.
- **Minimum Request Spacing:** $0.5$ seconds between consecutive HTTP requests.
- **HTTP 429 Rate Limit Handling:** Parses `Retry-After` header (or applies exponential backoff $2.0 \times 1.5^{\text{attempt}}$) with randomized jitter ($0.2\text{s} - 1.0\text{s}$). Records incident in `brain_rate_limit_events`.

---

## 6. Candidate Evaluation & Qualification Rules

Completed simulation results are evaluated against BRAIN consultant qualification rules:
$$\text{Qualified} \iff (\text{Sharpe} \ge 1.25) \land (\text{Fitness} \ge 1.0) \land (1\% \le \text{Turnover} \le 70\%) \land (\text{Drawdown} \le 25\%)$$

Qualified alphas are flagged with `is_shortlisted = 1` and made available for operator review in the Workbench and REST API (`GET /api/quant/brain/shortlisted`).

---

## 7. Scoped AuthorityToken Submission Gate

To protect account standing and maintain strict human oversight, alphas cannot be submitted to the WorldQuant BRAIN platform autonomously.

### Gate Requirements:
1. **Cryptographic Token Verification:** Verified via `verify_scoped_authority_token()`.
2. **Action Binding:** Token action must strictly equal `"BRAIN_ALPHA_SUBMISSION"`.
3. **Target Binding:** Token target must strictly equal `f"brain_alpha:{alpha_id}"`.
4. **Anti-Replay Nonce Registry:** The token nonce is consumed and stored with a unique constraint in SQLite `brain_alpha_submissions`. Replaying a token fails with `TOKEN_REPLAY_DETECTED`.
5. **Agent Self-Authorization Denial:** If the token principal is `"agent"`, `"autonomous_agent"`, or `"orion_agent"`, the submission fails immediately with `SELF_AUTHORIZATION_REJECTED`.

---

## 8. 1,500 Completed Simulations / Week Capacity Modeling

### Arithmetic Targets:
$$\text{Weekly Target} = 1,500 \text{ completed simulations}$$
$$\text{Daily Target} = \frac{1,500}{7} \approx 214.28 \text{ simulations / day}$$
$$\text{Hourly Target} = \frac{214.28}{24} \approx 8.93 \text{ simulations / hour} \quad (\approx 1 \text{ simulation completed every } 6.71 \text{ minutes})$$

### Measured capacity

The rolling 168-hour ledger counts distinct authenticated terminal successes. The
forecast multiplies verified sustainable completions per hour by permitted
operating hours per week. Account concurrency, request limits, and daily
simulation quotas require account-specific verification. The current live
preflight has recorded zero completions and capacity remains unmeasured.

---

## 9. Native UI Integration & REST Endpoints

### UI Cards (Operator Console & Strategic Workbench)
Styled with standard tokens: `--bg-base: #08111F`, `--cyan-core: #38C8DF`, `--ice-blue: #80B9F3`, `--gold-primary: #D8B46A` (zero orange):
- **Live Status Badge:** `AUTHENTICATED` or `BLOCKED_ACCESS`.
- **Queue Telemetry:** Real-time counters for Queued, Running, Completed, and Shortlisted alphas.
- **Pacing Metrics:** Active concurrent worker count (max 3) and sliding window rate limits.
- **Weekly Capacity Monitor:** Verified rolling 168-hour completions and the forecast when measured capacity is available.
- **Circuit Breaker Controls:** Instant Emergency Stop and Reset buttons.

### REST API Endpoints:
| Method | Path | Security | Description |
|---|---|---|---|
| `GET` | `/api/quant/brain/status` | Token / Cookie | Platform connectivity, credentials, queue counts, and status label. |
| `POST` | `/api/quant/brain/queue` | Token / Cookie | Validate and enqueue an alpha expression with deduplication. |
| `GET` | `/api/quant/brain/queue` | Token / Cookie | List recent simulations with pagination and status filters. |
| `GET` | `/api/quant/brain/shortlisted` | Token / Cookie | Retrieve alphas qualifying under Sharpe $\ge 1.25$ and Fitness $\ge 1.0$. |
| `POST` | `/api/quant/brain/cancel/{alpha_id}` | Token / Cookie | Cancel a queued or running simulation. |
| `POST` | `/api/quant/brain/emergency_stop` | Token / Cookie | Trip emergency circuit breaker, aborting queued/running tasks. |
| `POST` | `/api/quant/brain/reset_emergency_stop` | Token / Cookie | Reset circuit breaker interlock. |
| `POST` | `/api/quant/brain/submit/{alpha_id}` | Scoped AuthorityToken | Submit shortlisted alpha with anti-replay and agent denial. |
| `GET` | `/api/quant/brain/throughput` | Token / Cookie | Empirical throughput metrics and 1,500/week feasibility model. |
| `POST` | `/api/quant/brain/probe` | Token / Cookie | Perform platform connectivity probe and report status. |

---

## 10. Issue #36 P0 / P1 Remediation & Architecture Hardening

Following independent P0 architectural audit under GitHub Issue #36, the M9-Q BRAIN subsystem was hardened with the following strict controls:

### 1. Elimination of Fake Alpha Submission Receipts (P0.1)
- Replaced synthetic random `alpha_wq_` ID generation in `BrainSubmissionGate`.
- Decoupled approval recording from external platform acceptance: operator `AuthorityToken` approval is recorded in SQLite table `brain_alpha_submissions` as `APPROVED_PENDING_PLATFORM_SUBMISSION`.
- External platform submission fails closed with `BLOCKED_PLATFORM_SUBMISSION_UNAVAILABLE` unless an authenticated platform adapter explicitly confirms platform acceptance and returns an authentic platform receipt.

### 2. Multi-Tier Credential Provider Security Enforcements (P0.2)
- Lookup priority strictly favors macOS Keychain (`worldquant_brain` or `orion_worldquant_brain`) over file storage.
- **Anti-Prompt-Storm Safeguards:**
  - `BrainCredentialsProvider.is_configured()` performs non-intrusive metadata checks only (never requests the password blob `-w`), eliminating background GUI prompts entirely.
  - Process-level mutex lock (`_lock`) prevents concurrent credential reads across threads.
  - Controlled single lookup per authentication attempt; on timeout or denial, enters a 60-second backoff cooldown to prevent prompt storms.
- File-based credentials (`~/.openjarvis/.state/brain_credentials.json`) enforce fail-closed security checks:
  - Rejects symbolic links (`BrainSecurityError("...is a symbolic link...")`).
  - Rejects non-regular files (FIFOs, device nodes, directories).
  - Enforces current process UID ownership (`st.st_uid == os.getuid()`).
  - Enforces strict file mode permissions: only `0600` or `0400` are permitted (`(st.st_mode & 0o077) != 0` raises `BrainSecurityError`).

### 3. Safe Polling Origin & Elimination of Fake Simulation IDs (P0.3)
- Purged all `secrets.token_hex(8)` fallback generation in `WorldQuantBrainClient.submit_simulation`. If platform responses lack a valid `id` or `Location` simulation identifier, the client raises `BrainPlatformError("UNKNOWN_PROVIDER_RECEIPT: ...")`.
- Authenticated polling targets are validated via `_validate_poll_url`: must target exact HTTPS scheme, trusted hostname (`api.worldquantbrain.com`), and path beginning with `/simulations/`. Foreign hosts or schemes raise `BrainSecurityError("UNTRUSTED_POLL_ORIGIN")`.
- Implemented `SafeBrainRedirectHandler` prohibiting HTTP redirects from switching to foreign domains or insecure schemes (`UNTRUSTED_REDIRECT`), preventing session cookie and authorization header leakage.

### 4. Durable Bounded Queue Worker (`BrainSimulationWorker`) (P0.4)
- Implemented a dedicated background worker linking durable SQLite queue records to authenticated BRAIN API calls.
- Enforces atomic batch claims with worker leases (`lease_expires_at`) and continuous heartbeat renewal during polling (`heartbeat_lease`).
- Respects mid-flight task cancellation and emergency stop circuit breaker tripping.
- **In-Memory Session Caching:** `WorldQuantBrainClient` securely caches authenticated session cookies in memory for their 2-hour lifetime, completely eliminating redundant Keychain lookups and file reads during active sessions.
- **Crash Recovery Without Duplicate POSTs:** When recovering an abandoned task that already has a recorded `platform_simulation_id`, the worker resumes GET polling directly without re-issuing a duplicate charged `POST /simulations`.
- **Ambiguous Timeout Reconciliation:** Network timeouts occurring after request transmission raise `BrainAmbiguousSubmissionError`, transitioning the task to `AMBIGUOUS_RECONCILIATION_REQUIRED` to prevent duplicate billing against daily consultant quotas.

### 5. Empirical Capacity Modeling & Client-Side Pacing Caps (P1)
- `BrainCapacityEngine.benchmark_capacity()` returns `status="INSUFFICIENT_LIVE_DATA"`, `target_feasible=None`, and `observed_avg_latency_sec=None` until verified live completions, sustainable throughput, and authorized operating hours are available.
- Excludes synthetic fixtures and legacy rows without verified terminal provenance.
- Clearly identifies concurrency limits (3) and rate limits (60/min) as internal client pacing caps rather than official platform limits.

---

## 11. Verification & Test Evidence

All functionality is verified by `tests/test_m9q_brain_simulations.py` (22 comprehensive unit, network-contract, and adversarial tests):
1. `test_01_fast_expr_validation_and_canonical_deduplication`: FastExpr syntax check, operator allowlist, canonical SHA-256 invariant.
2. `test_02_50_diverse_alpha_expressions_offline_fixture`: Ingestion of 50 legitimate quantitative formulas without errors.
3. `test_03_duplicate_submission_prevention`: Rejects duplicate expressions regardless of spacing or key order.
4. `test_04_atomic_batch_claims_and_worker_leases`: Atomic queue claims, worker assignments, lease expirations.
5. `test_05_crash_and_reboot_lease_recovery`: Recovers expired leases to `QUEUED` with incremented retry count.
6. `test_06_cancellation_and_emergency_stop_circuit_breaker`: Granular alpha cancellation and global circuit breaker trip.
7. `test_07_rate_limiter_concurrency_and_429_backoff`: Concurrency ceiling (3), token bucket pacing, 429 `Retry-After` sleep.
8. `test_08_candidate_alpha_evaluation_and_shortlisting`: Evaluation against Sharpe, Fitness, Turnover, and Drawdown thresholds.
9. `test_09_scoped_authority_token_submission_and_replay_defense`: Scoped authority token gate, single-use nonce consumption, agent self-authorization denial, and fail-closed unconfirmed platform API.
10. `test_10_empirical_throughput_and_1500_per_week_benchmark`: Insufficient live data reporting and exclusion of fixture outcomes.
11. `test_11_real_platform_connectivity_and_fail_closed_blocked_access`: Truthful fail-closed `BLOCKED_ACCESS` reporting when unconfigured.
12. `test_12_dashboard_rest_api_and_template_dom`: Verification of all 10 REST endpoints and HTML template cards.
13. `test_13_conversational_hinglish_command_dispatch`: Natural Hinglish routing ("BRAIN status check karo", "Alpha queue status kya hai").
14. `test_14_adversarial_security_and_injection_defense`: Adversarial prompt injection, token replay, forbidden syntax, cross-account access.
15. `test_15_network_contract_wire_simulation_worker`: End-to-end network contract verification: Basic auth, POST /simulations with Location header, poll with Retry-After backoff, terminal result SQLite persistence.
16. `test_16_worker_crash_recovery_without_duplicate_post`: Crash recovery resumes polling an existing `platform_simulation_id` without issuing duplicate POST requests.
17. `test_17_ambiguous_post_timeout_handling`: Network timeouts after POST mark status `AMBIGUOUS_RECONCILIATION_REQUIRED` and block blind duplicate claims.
18. `test_18_poll_url_security_and_cookie_leakage_defense`: Polling URL origin validation rejecting foreign hosts, insecure schemes, and foreign paths; `SafeBrainRedirectHandler` blocking foreign redirects.
19. `test_19_credential_file_security_enforcement`: Rejection of symlinks, non-regular files, non-current UID, and mode violations (rejects 0644, accepts 0600).
20. `test_20_live_simulation_probe_truthful_fail_closed`: Verifies that without configured credentials, live simulation fails closed with `BLOCKED_ACCESS`.
21. `test_21_keychain_prompt_storm_prevention_and_cooldown`: Verifies metadata-only checks for `is_configured` (zero `-w`), single serialized lookup, and 60s backoff cooldown on timeout.
22. `test_22_session_caching_and_zero_duplicate_credential_reads`: Verifies in-memory authenticated session caching and zero duplicate credential or Keychain reads.

**Suite Results:**
- `tests/test_m9q_brain_simulations.py`: **22 / 22 passed (100%)** in 0.49s.
- **Full Repository Regression Suite:** **270 / 270 passed (2 skipped for container isolation)** across 23 test suites in 23.49s. Zero failures. Zero errors.

## First live simulation and offline research

The authentication audit reads the local Keychain item in memory and sends one
sign-in POST to the official API. For an operator-authorized, authentication-only
check, run this in an interactive macOS terminal from the M9-Q worktree:

```bash
env -u ORION_TEST_MODE python3 scripts/check_brain_auth.py --authentication-only --open-persona
```

For a Persona challenge, the audit resolves Location against the original HTTPS
response URL and opens the validated BRAIN API URL in the default browser. Complete
that challenge, then type `VERIFIED` at the terminal prompt. The audit sends one
completion POST to the documented Persona endpoint with the same credentials and
session cookies. It reports only redacted metadata and skips the entitlement probe
in authentication-only mode.

The recorded live audit returned HTTP 401 with `INVALID_CREDENTIALS`, a Bearer
challenge scheme, and no Location. Account-specific simulation access, quotas,
catalogs, and eligibility rules remain unverified. WorldQuant presents API
access among advanced consultant features in its
[consultant program overview](https://worldquantbrain.com/).

The authenticated ORION dashboard endpoint `GET /api/quant/brain/research-preview`
provides offline hypothesis previews with candidate expressions, settings,
rationales and separate expression complexity counts. The single-expression
analyzer handles function calls and a limited arithmetic grammar. Dataset
provenance comes from the profile's field-to-dataset mapping. Instrument
coverage requires observed BRAIN data. The preview profile leaves eligibility
unverified and applies no universal five-operator or five-field limit.

Before running the first simulation, verify an account-scoped settings and
eligibility profile against the signed-in platform documentation and catalog.
Review the exact candidate and collect explicit approval for that payload.
The client binds the approval to one in-memory POST attempt. The generic
dashboard worker does not grant approval. Reconcile an uncertain outcome
against BRAIN history before considering a later attempt.

The throughput report counts distinct authenticated terminal simulation IDs
inside the rolling 168-hour window. Existing unverified rows and mock results
do not contribute. A capacity forecast requires verified sustained completions
per hour and permitted operating hours. Review the first real simulation and
authorize a bounded measurement run before considering scheduled workloads.


### Read-only preflight after authentication

An authentication-only run ends with its in-memory session. In a separately
authorized interactive run, use the command below to keep authentication and
preflight in the same process.

```bash
env -u ORION_TEST_MODE python3 scripts/check_brain_auth.py --open-persona --simulation-preflight
```

The preflight reads `GET /authentication` and, if that confirms a session,
`OPTIONS /simulations`. It reports permission labels and supported setting
metadata while withholding account IDs and tokens. POST in the Allow header
indicates that the endpoint advertises the method. Account-specific authorization,
compatible settings, and verified operator and field access still determine
whether a candidate can be presented for approval.


### Preview and catalog evidence for the first candidate

Run the offline preview from the M9-Q worktree to see the exact proposed
simulation JSON. It does not open Keychain or make network requests.

```bash
python3 scripts/check_brain_auth.py --first-candidate-preview
```

After authorization for authentication and read-only checks, use this command
to authenticate and collect the account preflight and candidate catalog in
one process. It uses GET and OPTIONS after sign-in and does not create a
simulation.

```bash
env -u ORION_TEST_MODE python3 scripts/check_brain_auth.py --open-persona --first-candidate-catalog
```

The catalog report filters for the proposed operators and an exact matching
field in the proposed instrument, region, universe, and delay. Check the
reported dataset and Regular operator scopes against the proposed payload.
Review the account settings schema and explicit single-simulation authorization
before asking for a separate simulation approval. An empty field result from
the bounded search leaves availability unresolved. Local validation and the
catalog lookup do not evaluate Consultant qualification.

### Interactive first simulation

Run this from an interactive macOS terminal when ready to check the account and
review exactly one simulation:

```bash
cd /private/tmp/orion-m9q-first
env -u ORION_TEST_MODE .venv/bin/python scripts/check_brain_auth.py --first-live-simulation
```

The command reads the Keychain credential and uses the same in-memory BRAIN
session for Persona completion, the account preflight, catalog verification, and
the approved request. Each verdict reports its API source and HTTP status.
Schema verification follows the instrument and region dependencies; missing
descriptors, ambiguous catalog responses, and unverified settings block the POST.

When the verdicts pass, type `VERIFIED` only if BRAIN's signed-in account
documentation or Support confirms your account can create a single simulation
through the API. Then review the payload and type `YES` only to approve that
simulation. An authenticated OPTIONS response describes settings and the
advertised method. It does not establish Consultant qualification or replace the
account authorization check.

The SQLite ledger records an uncertain outcome before the POST and retains the
platform simulation ID before polling. Polling observes Retry-After and stops
after 100 checks or a ten-minute polling budget. A duplicate or ambiguous ledger
record is a stop condition. Reconcile it using BRAIN history or the recorded
simulation ID. The command does not formally submit an Alpha.
