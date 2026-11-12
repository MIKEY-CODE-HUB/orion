# ORION — Progress Tracker & Milestone Status
**Repository:** https://github.com/MIKEY-CODE-HUB/orion  
**Branch:** `feat/orion-m1-execution-spine`  
**Last Updated:** 2026-11-12  

---

## Current Status: M0 COMPLETE → M1 IN PROGRESS

```mermaid
gantt
    title Orion Milestone Progression
    dateFormat  YYYY-MM-DD
    section Milestones
    M0 Baseline Audit & Discovery           :done,    m0, 2026-11-12, 1d
    M1 Vertical Slice (Folder Inspection)   :active,  m1, 2026-11-12, 1d
    M2 Memory + Model Abstraction           :planned, m2, 2026-11-13, 1d
    M3 Durable Multi-Agent & Antigravity    :planned, m3, 2026-11-14, 1d
```

---

## Completed Tasks (M0 Baseline Audit)
- [x] Cloned/inspected local Orion repository at `/Users/mikey/orion`.
- [x] Verified clean working tree on `main` and created isolated feature branch `feat/orion-m1-execution-spine`.
- [x] Read handoff documentation: `ANTIGRAVITY_IMPLEMENTATION_PROMPT_M0_M1.md` and `ORION_ARCHITECT_BLUEPRINT.md`.
- [x] Copied handoff specifications to `docs/architecture-handoff/`.
- [x] Identified Python 3.13 arm64 virtualenv at `/Users/mikey/.openjarvis/.venv/bin/python`.
- [x] Executed full baseline test suite: 65 tests across 10 test files (63 passed, 2 skipped, 0 failed).
- [x] Traced end-to-end execution flow: Request -> Model -> Tool -> Verifier -> Result.
- [x] Produced required baseline documentation:
  - `docs/ORION_AUDIT.md`: Baseline architecture, capabilities table, pipeline analysis.
  - `docs/ORION_ARCHITECTURE.md`: Blueprint vs reality mapping, invariants, M1 slice specification.
  - `docs/ORION_DECISIONS.md`: ADRs for stack preservation, filesystem policy, typed contracts, verifier pattern, idempotency.
  - `docs/ORION_CAPABILITY_REGISTRY.md`: Catalog of 25 capabilities, statuses, security tiers, and verification methods.
  - `docs/ORION_TEST_RESULTS.md`: Detailed baseline test execution report.

---

## Active Tasks (Milestone M1 — Verified Vertical Slice)
- [ ] Implement `src/filesystem_policy.py`:
  - Allowed roots configuration (approved projects, `~/Documents`, `~/Desktop`, `~/Downloads`, test roots).
  - Strict canonical path resolution (`os.path.realpath`) and traversal defense (`..` / symlink escapes).
  - Typed policy decision contract (`PolicyDecision`).
- [ ] Implement `src/folder_inspector.py`:
  - Typed contracts: `InspectFolderInput`, `FolderInspectionReceipt`.
  - Read-only scanning with bounded depth and file counting.
  - SHA256 observation fingerprint calculation.
  - Independent verifier: `verify_folder_inspection_receipt()`.
- [ ] Register `capability.inspect_project_folder` in `src/capability_manager.py`.
- [ ] Integrate into `src/task_orchestrator.py` and `src/task_state.py`:
  - Enforce `idempotency_key` deduplication.
  - Persist task record in `QUEUED` before running.
  - Invoke policy module before any filesystem access.
  - Record execution receipt and verifier evidence.
  - Transition to `COMPLETED` only if verifier confirms filesystem observation.
  - Support cancellation and restart recovery.
- [ ] Implement user command in `src/orion_core.py`:
  - Handle `Inspect my approved Orion project folder and give a verified structure summary.`
- [ ] Implement comprehensive M1 test suite (`tests/test_m1_vertical_slice.py`):
  1. Valid folder request (unit test).
  2. Path outside allowed root denied (unit test).
  3. Malformed request input validation (unit test).
  4. Persisted lifecycle and result (integration test).
  5. Duplicate request idempotency (integration test).
  6. Restart/recovery test (integration test).
  7. Failure/timeout test (integration test).
  8. Smoke test against safe local directory.
  9. Regression test across existing test suites.

---

## Blockers & Platform Constraints
- **Ollama Socket Restriction in Sandboxed Test Containers:** In isolated testing sandboxes, direct UNIX sockets or localhost port connections to the background Ollama daemon may be blocked; graceful fallback logic is tested and verified.
- **Audio Output Device:** PyAudio audio buffer calibration displays `AudioQueueStart (-66680)` in headless terminal environments without an active audio output session; handled safely with offline `say` fallback.

---

## Test Evidence
- **Baseline Test Suite:** 65 tests, 63 PASS, 2 SKIP, 0 FAIL.
- **Full logs:** Recorded in `docs/ORION_TEST_RESULTS.md`.

---

## Next Priorities (Post-M1)
- **Milestone M2:** Model router abstraction and persistent multi-user memory namespaces.
- Do not proceed to M2 until all M1 tests are written, verified, and committed.
