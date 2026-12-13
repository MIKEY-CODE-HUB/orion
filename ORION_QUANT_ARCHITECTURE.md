# ORION Quant — implementation and release contract

Status: initial bridge, read-only observer and regression tests committed; autonomous research worker, final-check ledger and voice/Telegram routing are NOT released. Alpha Harness v2026.12.4 is the current reference contract. This is a research system, not a live trading system.

## Ownership and boundaries
- While standalone V3 is running, it owns simulation writes. ORION may only observe.
- The production worker must acquire the same exclusive lock as V3 or migrate ownership explicitly after V3 exits. No competing writers. A lock is not sufficient to coordinate unrelated external clients, so check Harness active tasks and reconcile after every write.
- Keep the Harness listener on loopback, deny redirects and proxies, validate the service's OpenAPI contract, and never read or export BRAIN credentials. Reuse the signed-in Harness session and respect identity checks.
- quant.read grants observation. quant.simulate is opt-in and requires explicit bounded budget. Approval and permission checks remain in the existing ORION security architecture.
- Harness has deliberately no submission endpoint. Use its official check workflow and present the official BRAIN link for human submission. Do not treat a shortlist, warning-only response, or disappearance from a local list as submitted. No browser automation or unsupported endpoints for final submission.

## Components
1. Catalog discovery: scope by instrument/region/delay/universe; cache field IDs, types, coverage, date coverage, usage, and permitted operator definitions with version and timestamps. Expand across account-supported scopes only. Lower usage is a heuristic, not proof of underutilized eligibility.
2. Hypothesis planner: versioned economic rationale, data dependencies, expected direction, time horizon and falsification criterion. Model output is a structured proposal, never executable code. Separate hypothesis generation from deterministic validation.
3. Typed compiler: allowlisted Fast Expression AST, account-specific signatures, required named arguments, MATRIX/VECTOR conversion, valid lookbacks, grouping keys and market availability. Reject unknown nodes and operators. Canonicalize expression plus fully resolved settings and use SHA-256 identity. Track all prior identities; avoid unintentional repeat runs.
4. Execution worker: validate local API contract and permission, use catalog and preview endpoints, freeze preview and manifest, require verified quota and session, create a task once, persist returned task ID, run once and reconcile. The existing standalone V3 uses the Paste Alphas adapter. Task create/run can have ambiguous outcomes; stop and inspect existing tasks before retrying any write. Back off only safe reads on transient failures and honor server rate limits.
5. Evaluation: collect official metrics, period splits, check names, values, limits and results. Screen on account/competition-specific limits, not one universal Sharpe. Use held-out and rolling stability, risk neutralized and investability results, turnover, drawdown, costs, production/self/pool correlation and exposure concentration. Preserve a final untouched holdout; repeated tuning on test data invalidates that holdout.
6. Optimization: allocate budget across independent economic families; prioritize quality adjusted for uncertainty and novelty. Generate small local mutations of robust seeds and separate exploration of new fields. Never optimize solely for submission threshold or in-sample Sharpe. Record parent and mutation rationale.
7. Submission review: rate-limit calls to /api/alphas/{alpha_id}/check, preserve exact check payload, require every applicable mandatory check resolved and passing and known competition requirements. Explicitly separate warnings requiring review. Official page must confirm submitted state; record timestamp and status only from authoritative evidence. If competition membership/rules cannot be verified, block readiness.
8. Research ledger: SQLite WAL, transactionally record experiment manifests, canonical IDs, task IDs, metrics, checks, source versions, random seeds, permission decisions and failure fingerprints. Redact credentials and avoid storing raw personal session profiles.

## Proposed lifecycle
PROPOSED -> VALIDATED -> PREVIEWED -> CREATE_INTENT -> TASK_CREATED -> RUN_INTENT -> RUNNING -> EVALUATED -> CHECK_PENDING -> REVIEW_READY -> SUBMITTED_CONFIRMED
Terminal/holding states: REJECTED, ERROR, PAUSED, UNKNOWN_WRITE, AUTH_REQUIRED, QUOTA_EXHAUSTED.
A task ID is not completion. Any ambiguous write enters UNKNOWN_WRITE and blocks further dispatch until reconciled.

## API references (v2026.12.4)
GET /openapi.json; GET /api/today; GET /api/lab-tasks; POST /api/catalog/fields with scope query; GET /api/template-lab/options; POST /api/tools/paste-alphas/preview; POST /api/tools/paste-alphas/tasks; POST /api/lab-tasks/{task_id}/run; POST /api/lab-tasks/{task_id}/pause; GET /api/lab-tasks/{task_id}/top; GET /api/alphas/{alpha_id}/check; GET /api/alphas/{alpha_id}/page.
Each release must verify method, schema, response fields and semantics against installed Harness; do not assume future versions.

## Release gates
G0: read-only supervisor works while V3 owns execution. No write calls from observer.
G1: offline compiler, ledger, mock API and permission tests; fail closed on unknown schema, missing arguments, duplicate identities, expired permission, invalid quota, rate limit, interrupted process and ambiguous create/run response.
G2: local test with Harness and owner approval: 10 canaries, then 30, then up to 100 only after successful prior batches. Pause on technical errors, diagnose and never silently discard failed trials.
G3: restart/recovery, multiple-process exclusion, correlation and final-check integration; no automatic submission.
G4: supervised scale-up within verified quota, measured technical reliability with denominators and confidence intervals, and measured research yield separately. 0.01% error rate is a target, not a promise. With zero errors in 100 independent trials the approximate 95% upper bound is 3%, and approximately 30,000 zero-error trials are needed for a 0.01% upper bound; independence and stable conditions are assumptions.
G5: integrate voice/Telegram/dashboard only through the normal permission-gated ORION command routing and run full existing regression suite before merge. Never expose the local Harness API publicly.

## Current branch usage
From the ORION checkout with Alpha Harness running: python3 src/quant_observer.py
This only reads status and task counters, and writes an observation into ~/.openjarvis/.state/quant_observations.sqlite3. Aggregates cover the currently returned task registry, not just this day or V3; processed includes failed trials and may include cache hits. No live test has been performed by the remote development session.
Offline tests: python3 -m unittest discover -s tests -p test_quant_observer.py
Do not run the older bridge's bulk run command alongside V3. Main remains unchanged. The earlier core dispatcher update was blocked; no alternate routing bypass is included.
