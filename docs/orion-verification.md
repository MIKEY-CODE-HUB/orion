# M10 verification

```sh
ORION_TEST_HOME=$(mktemp -d)
HOME="$ORION_TEST_HOME" ORION_TEST_MODE=1 \
  python -m unittest discover -s tests -p 'test_m10_personal_documents.py' -v
```

The suite runs real file extraction and SQLite persistence through the authenticated dashboard API.

| Check | Evidence |
| --- | --- |
| PDF ingestion and page citation | Generates a two-page PDF, ingests it over HTTP and checks the cited passage on page 2. |
| Missing evidence | Asks a question about the same project whose subject is absent from the index. |
| Replace, reindex and delete | Verifies failed replacement preserves the old index, then checks successful replacement, Markdown section citation and cascading deletion. |
| User and project isolation | Exercises distinct credentials, a second private project, forged identity, action-token rejection and cross-user writes. |
| Untrusted content | Indexes a DOCX with embedded instructions and verifies the answer path treats the instructions as quoted text without calling the legacy core. |
| Input bounds | Checks unsupported extensions, path-shaped file names, empty input and the upload size limit. |

A separate loopback Uvicorn run uploaded Markdown over HTTP and returned `evidence_found` with the `Launch` section and zero model calls.

Run the full milestone regression with an isolated home.

```sh
ORION_TEST_HOME=$(mktemp -d)
mkdir "$ORION_TEST_HOME/Downloads"
HOME="$ORION_TEST_HOME" ORION_TEST_MODE=1 \
  python -m unittest discover -s tests -p 'test_*.py' -v
```

The clean implementation snapshot ran 276 local tests. 275 passed and the live web-search test was skipped because the test sandbox restricted network access. The Downloads audit requires the empty scratch folder created above. GitHub's implementation-commit run passed the native build and regression suite. [CI run 89](https://github.com/MIKEY-CODE-HUB/orion/actions/runs/47564530949)

## Slice 2

```sh
ORION_TEST_HOME=$(mktemp -d)
HOME="$ORION_TEST_HOME" ORION_TEST_MODE=1 \
  python -m unittest discover -s tests -p 'test_m10_*.py' -v
python scripts/demo_m10_memory.py
```

The local M10 suite passed all 14 tests. The clean full regression ran 286 tests, with 285 passes and one network-dependent skip. The assistant tests exercise real dashboard authentication, SQLite state and document extraction. The restart contract starts two real dashboard processes. Conversation tests mock only the external Ollama HTTP transport to check scoped history, input exclusion, concurrency, timeouts, unavailable models and rejected tool calls. The test model's generated prose is simulated.

A separate macOS loopback run of `python scripts/demo_m10_memory.py --with-model` used a real local Ollama `qwen2.5:1.5b`. It received a model reply, recalled the preference and found the original conversation turn after restarting the dashboard. It verified one active value after an update and `memory_unavailable` after forget. This verifies the local model path, not cloud inference or the factual quality of the reply.

The full cross-feature demonstration still requires cited research, a specialist supervisor and approvals. Live Telegram integration and interactive native voice and window verification need separate evidence. BRAIN authentication, simulations and submission were outside this verification run.

## Slice 3

```sh
ORION_TEST_HOME=$(mktemp -d)
HOME="$ORION_TEST_HOME" ORION_TEST_MODE=1   python -m unittest discover -s tests -p 'test_m10_*.py' -v
python scripts/demo_m10_research.py
python scripts/demo_m10_research.py --search wikipedia
python scripts/demo_m10_research.py --search duckduckgo_html
```

The 16 new tests cover provider discovery and independently fetched fixture pages, date claims, contradictory numbers, final redirects, public DNS pinning and re-resolution, certificate failures, rejected media and encodings, request budgets, process termination, read concurrency, hostile-page instructions, and principal/project/session isolation. Network security tests use deterministic DNS, TLS, or HTTP fixtures. The provider-unconfigured and timeout contracts also exercise the real worker process. The M10 suite has 30 tests. The clean full regression ran 302 tests, with 301 passes and one legacy network-dependent DuckDuckGo skip.

| Live dashboard probe | Result |
| --- | --- |
| Direct RFC Editor fetch at 2026-12-05 22:50 UTC | `evidence_found`. One HTTPS request, 8,008 bytes. The returned SHA-256 was `b6869c8984701701bc2e6973b6ffc750d497f845cc1a65a106e9301590a13ab0`. An independent direct HTTPS fetch matched the hash and confirmed the passage about the .test domain. [RFC 2606](https://www.rfc-editor.org/rfc/rfc2606.txt) |
| Wikipedia discovery at 2026-12-05 22:53 UTC | `partial_evidence`. One successful discovery call, one cited article, two candidates without relevant text and one over the byte limit. An independent HTTPS fetch matched article SHA-256 `37ffe48bc0860e369e4f56a4d63f487f8f6db112db2e088e53beb8ef3b923b30`. [Retrieved .test article](https://en.wikipedia.org/wiki/.test) |
| DuckDuckGo discovery | HTTP 202. The receipt returned `provider_unavailable` with zero citations and no fabricated fallback. |

## Slice 4

```sh
ORION_TEST_HOME=$(mktemp -d)
HOME="$ORION_TEST_HOME" ORION_TEST_MODE=1 \
  python -m unittest discover -s tests -p 'test_m10_supervisor.py' -v
python scripts/demo_m10_multiagent.py
python scripts/demo_m10_multiagent.py --documents-only
```

The clean local regression ran 312 tests, with 311 passes and one legacy network-dependent skip. The native macOS application packaged successfully during the suite.

The ten supervisor tests cover ordinary conversation bypass, simultaneous read workers, dependency validation and blocking, scoped task access, idempotency, cancellation, deadline and lease fencing, partial evidence, the engineering hold, and persistence across actual dashboard processes. Deterministic research tests substitute the HTTPS response or exercise unconfigured discovery. The conversation test substitutes the model boundary. SQLite, task scheduling, API authentication, local indexing and retrieval are real in these tests.

The live dashboard demo produced a succeeded workflow at **2026-12-06 17:00 UTC** with correlation ID `cfa1cb5821f64b4f9f8b465339665f15`. Both children started at `17:00:52.085470+00:00`. Document retrieval cited `project-note.md`, section `Test DNS`. Research retrieved RFC 2606 at `17:00:52.685240+00:00` with SHA-256 `b6869c8984701701bc2e6973b6ffc750d497f845cc1a65a106e9301590a13ab0`. Both receipts were identical after restart. The same RFC hash was independently verified during Slice 3. [RFC 2606](https://www.rfc-editor.org/rfc/rfc2606.txt)

## Slice 5

```sh
ORION_TEST_HOME=$(mktemp -d)
HOME="$ORION_TEST_HOME" ORION_TEST_MODE=1 python -m unittest discover -s tests -p 'test_m10_approvals.py' -v
python scripts/demo_m10_approvals.py
```

The clean regression ran 324 tests with 323 passes and one legacy network-dependent skip. Native macOS packaging succeeded.

The 12 focused approval tests exercise exact preview, deny, forge and expiry rejection, changed arguments, cross-principal/project access, concurrent redemption, per-child authorization, migration, restart, cancellation, emergency stop, filesystem escape, engineering blocking, and approval-free reads. A crash fixture performs a real file write and interrupts receipt persistence. Recovery produces `NEEDS_RECONCILIATION` with one execution attempt and preserves the actual file for inspection.

A real local demo ran two authenticated dashboard processes and created `approved.txt` in a disposable linked worktree. Independent readback confirmed 25 bytes and SHA-256 `29c582ccf319b8eb2dd3db3f1e41104ec5a35e31f1ff31472407b054893b6b5c`. The denied operation produced no file and replay returned HTTP 409. No provider was mocked for this write. Engineering tests probe the blocked policy and do not claim model or sandboxed code execution.

## Slice 6

```sh
ORION_TEST_HOME=$(mktemp -d)
HOME="$ORION_TEST_HOME" ORION_TEST_MODE=1 python -m unittest discover -s tests -p 'test_m10_telegram.py' -v
python scripts/demo_m10_telegram.py
swiftc -typecheck src/security_guardian.swift
```

The clean local regression ran 336 tests with 335 passes and one legacy network-dependent skip. Native macOS packaging and Guardian typechecking succeeded. The tracked Guardian executable was rebuilt and checked for the removed credential.

The 12 focused tests exercise private-owner acceptance, denied channel/group/users, scoped memory, document citations and validation, web citations and untrusted text, task ownership and cancellation, local-only approvals, duplicate and interrupted updates, ambiguous delivery, Unicode pagination, rate limits, malformed input, and credential-safe failures. Local dashboard binding and SQLite persistence are real. Telegram, provider failures and source pages use fixtures. The offline demo used the actual shared index and memory with an HTTP fixture, including an unauthorized update and a repeated batch across a new adapter instance. No Telegram API calls or messages were sent.

The Slice 4 regression's phase-4 report test created a temporary destination and invoked the legacy research writer. That writer launched the default macOS viewer before the directory was cleaned up. This establishes a reproducible stale-handoff path consistent with the dialog. The exact deleted file is unavailable. The regression checks that scratch reports do not launch a viewer and deleted reports produce `artifact_unavailable`.
