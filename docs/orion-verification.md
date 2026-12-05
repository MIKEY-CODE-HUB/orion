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

The full cross-feature demonstration still requires cited research, a specialist supervisor and approvals. Live Telegram and Discord integration and interactive native voice and window verification need separate evidence. BRAIN authentication, simulations and submission were outside this verification run.
