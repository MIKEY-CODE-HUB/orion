# ANTIGRAVITY — ORION IMPLEMENTATION HANDOFF (M0 + M1)

You are the implementation lead for the existing Orion project.
Repository: https://github.com/MIKEY-CODE-HUB/orion
Primary operating environment: user's macOS computer.

MISSION
Build the first *real, verified*, end-to-end autonomous task execution slice. Preserve existing code. Treat the accompanying `ORION_ARCHITECT_BLUEPRINT.md` as proposed architecture, not a description of implemented functionality. Read it carefully before making architectural changes.

OPERATION RULES
1. Begin in the already-open local Orion repository. Print its absolute local path, current branch and Git status. Do not assume the remote URL is accessible.
2. Inspect actual files, entry points, configs, schemas, and tests. Enumerate existing working functionality. Do not trust README claims without supporting code and tests.
3. Do not reinitialise Git, delete source, overwrite credentials, rewrite working subsystems, or execute risky system commands.
4. Work on a new branch (e.g. `feat/orion-m1-execution-spine`) and commit meaningful validated increments. Do not commit secrets or generated caches.
5. Use the existing project's stack when it can meet the milestone. Introduce frameworks only with a documented justification.
6. Implement directly, test, repair, and re-test. Do not stop at a conceptual plan unless a real blocker prevents implementation.
7. Execute read-only commands and non-destructive builds autonomously. Ask approval for actions beyond the granted project scope.
8. NEVER claim completion unless the action actually ran and its output was verified.
9. Do not silently weaken tests or bypass policy gates.
10. Maintain `docs/ORION_PROGRESS.md` and `docs/ORION_TEST_RESULTS.md` with exact commands, outputs (redacted as needed), and remaining failures.

M0 — BASELINE AUDIT
A. Discover repository architecture: languages, build, runtime, controllers, data models, providers, agents, integrations, voice, Mac hooks, tests, deployments.
B. Trace request -> model -> tool -> result (or identify where the chain breaks).
C. Run existing safe test/build/lint commands, preserving raw results.
D. List current capabilities and classify VERIFIED / PARTIAL / STUB / MISSING / BLOCKED with file paths and evidence.
E. Produce `docs/ORION_AUDIT.md`, `docs/ORION_ARCHITECTURE.md`, and `docs/ORION_DECISIONS.md`.
F. Compare the blueprint with reality; update proposed design without introducing duplicate infrastructure.

M1 — IMPLEMENT ONE COMPLETE VERTICAL SLICE
User command: `Inspect my approved Orion project folder and give a verified structure summary.`

Requirements:
- A real task record is persisted before execution.
- Task has ID, goal, state, timestamps, permissions, evidence, errors and retries.
- A policy module checks filesystem allowed roots.
- The executor uses a registered read-only `inspect_project_folder` capability with typed input/output contracts.
- The action runs on a real approved local folder.
- Executor returns actual entries and structured execution receipt.
- Verifier checks that returned entries correspond to actual filesystem observations.
- Status reflects actual output: COMPLETED only when verified, otherwise FAILED/BLOCKED.
- Result and timeline are retrievable after application restart.
- Users can cancel pending tasks; no duplicate execution on retry.
- Provide an interface using existing CLI or UI; do not build a full desktop app in this milestone.

TESTS (MUST RUN)
1. Unit test for valid folder request.
2. Unit test for path outside allowed root (denied).
3. Input validation test for malformed request.
4. Integration test for persisted lifecycle and result.
5. Integration test for duplicate request idempotency.
6. Restart/recovery test.
7. Failure/timeout test.
8. Smoke test using a real safe local directory.
9. Existing regression tests.

DEFINITION OF DONE
All above tests run with recorded outcomes; code actually executes the slice; files and records are inspectable; no secrets are leaked; docs are current; implementation is committed to the feature branch.
If some tests cannot execute because of unavailable credentials, platform limitations or dependencies, mark BLOCKED accurately, specify exactly what is required, and keep the rest working. Do not report 100% success falsely.

DELIVERABLES
1. Actual implementation diff.
2. Test reports and reproducible commands.
3. `docs/ORION_AUDIT.md`
4. `docs/ORION_ARCHITECTURE.md`
5. `docs/ORION_DECISIONS.md`
6. `docs/ORION_PROGRESS.md`
7. `docs/ORION_TEST_RESULTS.md`
8. `docs/ORION_CAPABILITY_REGISTRY.md`
9. A short M2 plan based on verified outcomes.

END-OF-RUN REPORT
- What worked before you changed anything.
- What you implemented.
- What tests actually ran, with pass/fail counts.
- What is blocked and why.
- Commit hashes and branch.
- How to run the new user-facing feature.
- The first remaining architectural risk.

Begin M0 immediately and then implement M1 unless a concrete blocker makes safe implementation impossible. Do not ask for confirmation between ordinary safe development steps. Do not proceed into M2 or later milestones.
