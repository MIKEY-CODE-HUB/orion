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

## Try persistent memory and conversation

With the Python environment activated, run the memory lifecycle demo. It starts two scratch dashboard processes and verifies recall across a restart, replacement and forget.

```sh
python scripts/demo_m10_memory.py
```

For a real model turn as part of the demo, start a local Ollama server with `qwen2.5:1.5b` installed. Run:

```sh
OLLAMA_HOST=http://127.0.0.1:11434 python scripts/demo_m10_memory.py --with-model
```

The assistant uses an existing dashboard credential or session cookie. Create a durable conversation with `POST /api/m10/assistant/sessions`, then send `{"message":"Hello"}` to `POST /api/m10/assistant/conversation?session_id=<id>`. Use `GET /api/m10/assistant/history?session_id=<id>` to inspect its saved turns. Model replies are unverified text, and model outages return explicit error receipts.

Use `PUT /api/m10/assistant/memory` to remember or replace a record, `POST /api/m10/assistant/recall` to recall a key, and `DELETE /api/m10/assistant/memory` to forget it. See the [memory request formats and retention rules](docs/orion-architecture.md#memory-and-conversation).

## Try verifiable web research

```sh
python scripts/demo_m10_research.py
python scripts/demo_m10_research.py --search wikipedia
```

The first command fetches an RFC directly from its publisher. The second uses live Wikipedia discovery and fetches the resulting article pages. Both use a scratch dashboard and report source or provider failures in the receipt.

For an existing dashboard, set `ORION_RESEARCH_PROVIDER=wikipedia` before starting it to enable Wikipedia discovery, or use `duckduckgo_html` for general search when that provider is reachable. Create an authenticated assistant session and call `POST /api/m10/assistant/research?session_id=<id>` with a `question` and either `source_urls` or a deliberately public `public_query`. Supply `document_ids` to include evidence from selected indexed documents. Keep private project details in `question`. The search provider only receives `public_query`. [Request and receipt details](docs/orion-architecture.md#verifiable-web-research)

## Try durable specialist tasks

```sh
python scripts/demo_m10_multiagent.py
python scripts/demo_m10_multiagent.py --documents-only
```

The first demo runs local document retrieval and a direct RFC fetch in parallel. It checks both receipts after restarting a scratch dashboard. The second runs without public network access.

Create an authenticated assistant session, then send a `request_key` and one to four typed `steps` to `POST /api/m10/assistant/tasks?session_id=<id>`. Inspect or cancel the returned task using its ID. Research and document specialists collect attributable evidence. Plans containing engineering, deployment, or write work enter `awaiting_approval`. [Task request examples and state transitions](docs/orion-architecture.md#durable-specialist-tasks)

## Try local tool approvals

```sh
python scripts/demo_m10_approvals.py
```

The demo creates a scratch linked Git worktree and an awaiting-approval task, restarts the dashboard, reviews the exact operation, approves and resumes it, then verifies the artifact. It also checks denial and replay rejection.

To enable the fixed text-file tool for a real project, the dashboard operator must configure `ORION_M10_WRITE_WORKSPACES` as JSON mapping authenticated principal IDs to project names and canonical linked worktree paths. For example:

```sh
export ORION_M10_WRITE_WORKSPACES='{"default_principal":{"personal":"/absolute/path/to/linked-worktree"}}'
```

The supported live write creates one new root-level `.txt` file. Approval and redemption require an authenticated local owner. Generated-code execution stays blocked pending a verified sandboxed M6 provider handoff. [API and recovery details](docs/orion-architecture.md#human-approval-and-restricted-tools)

## Telegram-only remote access

Run the offline demonstration first. It uses an in-process Telegram transport fixture and real local dashboard authentication, document indexing and SQLite state.

```sh
python scripts/demo_m10_telegram.py
```

Rotate any credential used by the old bundled Telegram integrations before enabling this adapter. Stop any older polling instance. The legacy guardian and watchdog now record local events without Telegram notifications. The M10 bot replies only to authorized private-chat updates.

Start the dashboard on loopback and use a local owner credential to create a dedicated session and bind the numeric bot, owner and private chat IDs. Obtain those IDs from trusted operator records. The bot ID is the numeric prefix of the replacement Telegram token. In a private chat, the chat ID is the owner's Telegram user ID.

```sh
python -m uvicorn --app-dir src orion_dashboard:app --host 127.0.0.1 --port 8420
```

In a separate shell:

```sh
orion_local() {
  printf 'X-Orion-Token: %s\n' "$(cat "$HOME/.openjarvis/.state/dashboard_token")" |
    curl --silent --show-error --fail-with-body --header @- "$@"
}
ORION_LOCAL=http://127.0.0.1:8420
ORION_SESSION=$(orion_local --request POST "$ORION_LOCAL/api/m10/assistant/sessions?project=personal" |
  python -c 'import json,sys; print(json.load(sys.stdin)["session_id"])')
read -r 'ORION_BOT_ID?Numeric bot ID: '
read -r 'ORION_TELEGRAM_OWNER_ID?Numeric owner and private chat ID: '
ORION_BINDING="$ORION_LOCAL/api/m10/telegram/binding?session_id=$ORION_SESSION&project=personal"
orion_local --request PUT --header 'Content-Type: application/json' \
  --data "{\"bot_id\":$ORION_BOT_ID,\"user_id\":$ORION_TELEGRAM_OWNER_ID,\"chat_id\":$ORION_TELEGRAM_OWNER_ID}" \
  "$ORION_BINDING"

read -rs 'TELEGRAM_BOT_TOKEN?Replacement Telegram bot token: '
printf '\n'
export TELEGRAM_BOT_TOKEN
python src/telegram_bot.py
unset TELEGRAM_BOT_TOKEN
```

The credential prompt uses zsh. Supply the token through protected runtime configuration for unattended operation. Run the dashboard and bot under the same OS account with the same assistant database settings. Use Ctrl-C to stop the bot, and `orion_local --request DELETE "$ORION_BINDING"` to revoke the binding locally. Keep approvals on the local dashboard. [Commands, behavior and limits](docs/orion-architecture.md#telegram-remote-adapter)
