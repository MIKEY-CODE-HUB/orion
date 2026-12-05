# ORION

ORION is a local personal assistant with a native macOS Console and Workbench.
See the [operator manual](ORION_OPERATOR_MANUAL.md) for the existing voice, desktop and messaging workflows.

## Try the M10 document assistant

Use Python 3.13 on macOS. The following setup runs a separate local dashboard with scratch state.

```sh
ORION_DEMO_VENV=$(mktemp -d)
python3 -m venv "$ORION_DEMO_VENV"
. "$ORION_DEMO_VENV/bin/activate"
python -m pip install -r requirements.txt

ORION_DEMO_HOME=$(mktemp -d)
export ORION_DEMO_HOME
HOME="$ORION_DEMO_HOME" ORION_DOCUMENT_DB="$ORION_DEMO_HOME/documents.sqlite3" \
  python -m uvicorn --app-dir src orion_dashboard:app --host 127.0.0.1 --port 8420
```

Run the remaining commands in a second terminal. Set `ORION_DEMO_HOME` to the scratch directory created above. Create `notes.md` with the heading `Launch` and the sentence `Aurora launch is scheduled for Thursday.`

```sh
orion_demo() {
  printf 'X-Orion-Token: %s\n' "$(cat "$ORION_DEMO_HOME/.openjarvis/.state/dashboard_token")" |
    curl --silent --show-error --fail-with-body --header @- "$@"
}

orion_demo --data-binary @notes.md \
  'http://127.0.0.1:8420/api/m10/documents?name=notes.md&project=personal'

orion_demo --header 'Content-Type: application/json' \
  --data '{"question":"When is the Aurora launch scheduled?"}' \
  'http://127.0.0.1:8420/api/m10/assistant/documents/answer?project=personal'
```

The answer contains the selected passage and a citation with its file name and section. PDF citations include a one-based page number. Uploads accept PDF, DOCX, Markdown and UTF-8 TXT. The assistant returns `insufficient_evidence` when its lexical coverage check fails.

See the [architecture](docs/orion-architecture.md), [verification](docs/orion-verification.md) and [capability audit](docs/orion-capability-audit.md) for API details and milestone status.
