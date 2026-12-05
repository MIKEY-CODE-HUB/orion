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

The cross-feature demonstration remains pending. It requires the M10 memory, research, specialist supervisor and approvals. Current tests exercise offline document retrieval only. Live provider research, Telegram and Discord integration, and native voice and window verification need separate evidence. BRAIN authentication, simulations and submission were outside this verification run.
