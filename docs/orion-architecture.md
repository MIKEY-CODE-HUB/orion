# M10 assistant architecture

The dashboard exposes the first M10 assistant operation through its existing authenticated FastAPI server. A dashboard session or registered credential resolves to the server-side principal. Action authority tokens cannot authenticate document requests. Every storage query uses that principal and a private project namespace. A project label can be reused by multiple principals with independent libraries.

| Method | Route | Input |
| --- | --- | --- |
| POST | `/api/m10/documents` | Raw file bytes and `name` query parameter |
| GET | `/api/m10/documents` | Optional `project` query parameter |
| PUT | `/api/m10/documents/{document_id}` | Replacement file bytes and `name` query parameter |
| DELETE | `/api/m10/documents/{document_id}` | Document identifier |
| POST | `/api/m10/assistant/documents/answer` | JSON object containing a `question` string |

Every endpoint accepts a `project` query parameter, defaulting to `personal`. Project names use 1–64 ASCII letters, digits, underscores or hyphens. Use PUT with the current source file to reindex under the same document ID.

The dashboard accepts two concurrent document operations per server process and rejects excess work with HTTP 503. It caps upload bodies at 5 MiB and times out body reads after 15 seconds. The parser runs in a separate process with a minimal environment, a 7-second wall clock timeout, a CPU limit and extraction limits of 200 sections or pages and 200,000 characters. PDF input must contain a text layer to be searchable. DOCX support covers main body text. The parser process provides a resource boundary for parsing. M8 code execution and its OS sandbox operate separately.

The index stores overlapping text chunks and sparse, L2-normalized term-frequency embeddings in SQLite. PDF pages and Markdown sections survive chunking. Retrieval requires every significant query term to occur in a chunk, ranks matching chunks by cosine similarity and returns up to three excerpts. A match shows relevant text and its location. It does not independently establish that a passage answers a nuanced question. Semantically equivalent queries with different terms may return insufficient evidence.

Every answer reports a correlation ID, retrieval status, citations, model call count and delegation count. Document text remains data throughout the request. This path has no model prompt or tool dispatch, including for text that tries to instruct the assistant. Clients should render excerpts as plain text.

The database defaults to `~/.local/share/orion/documents.sqlite3` and can be overridden with `ORION_DOCUMENT_DB`. It contains private extracted text and vectors, requires owner-only file permissions and uses SQLite secure deletion. PDF, DOCX and other original bytes are discarded after parsing. Replacement atomically installs the new index under the same ID. Delete removes the document, chunks and vectors together. Local backups, filesystem snapshots and previously exported answers can retain copies, and their retention is controlled outside ORION.

## Memory and conversation

The shared service adds three request modes: model conversation, exact memory recall and lexical document lookup. Dashboard authentication binds the principal independently of the request body. A server-issued conversation ID is a storage locator, and every operation checks the authenticated principal and project. Sessions persist across dashboard restarts, including their history and opt-in setting. Dashboard login sessions still expire under the existing authentication rules.

All routes below are relative to `/api/m10/assistant`. The `project` query parameter defaults to `personal`. For the memory routes, omit `session_id` for project memory or provide it for memory private to one conversation. Send JSON bodies as shown.

| Method and route | Input and behavior |
| --- | --- |
| POST /sessions | Creates a conversation and returns its `session_id`. |
| GET /sessions | Lists conversations for the authenticated principal and project. |
| PATCH /sessions | Requires `session_id`. Takes `{"auto_memory":true}` or `false`. |
| DELETE /sessions | Requires `session_id`. Removes the conversation's history and session-scoped memory. |
| POST /conversation | Requires `session_id`. Takes `{"message":"Hello"}`. |
| GET /history | Requires `session_id`. Returns successful conversation turns, oldest to newest. |
| GET /memory | Lists records in the exact selected scope. |
| PUT /memory | Takes `{"kind":"preference","key":"reply_style","value":"concise"}` to remember or replace a record. |
| POST /recall | Takes `{"kind":"preference","key":"reply_style"}`. Returns `memory_found` or `memory_unavailable` without a model call. |
| DELETE /memory | Takes the same key object as recall. Deletes the active record in the exact scope. |
| POST /conversation/documents | Requires `session_id`. Takes `{"question":"When is the Aurora launch scheduled?"}`. Returns the original cited excerpts without a model call. |

The separate memory SQLite file defaults to `~/.local/share/orion/assistant-memory.sqlite3` and is configurable through `ORION_ASSISTANT_MEMORY_DB`. Schema migrations use SQLite's schema version and a transaction. The service requires an owner-only regular file and fails closed if the private store is unavailable. It does not import unscoped legacy memories, read document content into memory, or open the legacy task store for a caller-supplied task ID.

Memory kinds are `preference`, `fact`, `project_context` and `task_reference`. Task references are user-saved durable task IDs. They confer no task access and carry no status assertion. Records preserve their creation time and have an update time and source marker. Updating the same case-insensitive key in the same scope and kind overwrites its active value. Opt-in auto-memory recognizes only an explicit English sentence of the form “I prefer concise replies” or “I prefer detailed replies” in a successful turn. It saves that preference to the conversation and records the originating request ID. Explicit preferences take precedence. Opting out disables future extraction. Use forget to remove saved records.

Only the allowlisted `reply_style` values `concise` and `detailed` become fixed model guidance. An explicit conversation style takes precedence over the project style, which takes precedence over an inferred conversation style. Free-text memory, task references and retrieved passages are returned as data without being placed in model prompts. Previous conversation turns are context and cannot dispatch actions. Clients should render retrieved or remembered text as plain text.

Conversation uses the existing routing classifier and Ollama provider with a numeric HTTP loopback address and an explicit port. It has no cloud or deterministic mock fallback. Each turn is limited to one model request, a 15-second provider deadline, a 4,096-token context window, a 512-token generation cap and bounded prompt and response bytes. The prompt includes the latest compatible turns and excludes history from before the most recent observed reply-style change. Per dashboard process, two turns may run concurrently and a second in-flight turn for the same conversation receives HTTP 409. Successful model replies are persisted and labeled `model_response`, with `verified_tool_result: false`. Provider unavailability, deadline expiry and rejected output have distinct receipt statuses. Conversation does not create tasks or grant tools.

The store limits each principal to 24 sessions and 200 memory records across projects. It retains the newest 40 successful turns per session. Memory values are capped at 512 characters and chat input at 2,000 characters. Labeled credentials, recognizable token formats and credential-like memory keys are rejected before persistence. Detecting every unlabeled or encoded secret in arbitrary text is impossible. Treat both memory and chat as unsuitable for credentials.

Forget removes the active record from the live database and future structured recall. Earlier transcripts can still contain text users or the model already said. Delete the session to remove those turns and its session-scoped records. SQLite secure deletion is enabled. External backups, snapshots, clients and exports can retain copies under their own retention rules.

Telegram, voice and native controls still use their existing paths. They can adopt this principal-bound service once their identity mapping and transcript handling are verified.

## Verifiable web research

`POST /api/m10/assistant/research` uses existing dashboard authentication and requires an owned `session_id` with the usual optional `project` query argument. For example:

```json
{
  "question": "What is .test recommended for in DNS?",
  "source_urls": ["https://www.rfc-editor.org/rfc/rfc2606.txt"]
}
```

For discovery, set `ORION_RESEARCH_PROVIDER=wikipedia` or `duckduckgo_html` in the dashboard environment and send a `public_query`. With no configured provider, explicit URLs still work and discovery returns `provider_not_configured`. Wikipedia discovery is restricted to its English article namespace. DuckDuckGo candidate ordering favors documentation-style hostnames, public-sector domains, and a small list of standards publishers. This is a ranking hint. Search titles and snippets never supply evidence. Only successfully fetched pages with relevant text receive citations. [MediaWiki search API](https://www.mediawiki.org/wiki/API%3ASearch)

The service allows two simultaneous research requests per dashboard process. Each runs with at most one search query, four candidate source fetches, two redirects per source, 128 KiB for discovery and 256 KiB for each source. Discovery cannot redirect. The bounded read may inspect one extra byte to detect overflow. The worker is terminated after an 18-second wall deadline, including DNS and parsing. It accepts only supported textual media and refuses encoded bodies. The worker inherits operator TLS trust configuration through `SSL_CERT_FILE` or `SSL_CERT_DIR`. It receives no proxy settings or credential environment variables. HTTPS connects to a validated public address on port 443 with the original hostname for SNI and certificate verification. Every redirect goes through the same checks. The worker only sends GET requests without authorization, cookies or referrers.

The response contains a correlation ID, `provider` status, request and byte counts, and separate citation lists. Web citations use `W` IDs and include the final HTTPS URL, UTC retrieval time, content SHA-256, and excerpts copied from normalized source text. Optional publication and modification dates are source claims. HTTP Last-Modified describes the fetched representation and is recorded separately from publication time. Unknown dates are null. Potential contradictions are flagged conservatively when similar wording changes a number or explicit negation. The API reports excerpts and uncertainty with `inference: null` and a zero-token model budget. Relevance and likely-primary ranking are lexical heuristics.

For mixed evidence, pass up to four selected `document_ids` from the same authenticated principal and project. Document citations use `D` IDs and retain the indexed page and section. The worker receives the question for local passage scoring, explicit source URLs and, when provided, a separate public query. Only the public query is sent for discovery. Local document chunks, conversation history, remembered facts, session IDs and dashboard credentials are outside the network request. Nothing retrieved is silently saved as memory or history. Render excerpts as plain text.

`evidence_found` and `partial_evidence` provide usable excerpts. `insufficient_evidence` reports a completed attempt with no relevant passages. Unavailable providers and failed sources return a structured receipt with empty evidence. If a timeout interrupts the worker, unobserved resource counts are null. Ordinary conversation continues on its existing endpoint and uses the local model budget without research or delegation.

## Durable specialist tasks

Tasks and children are bound to three coordinates from the authenticated assistant request: principal, project, and session. The private SQLite task database defaults to `~/.local/share/orion/assistant-tasks.sqlite3` and can be configured with `ORION_ASSISTANT_TASK_DB`. It contains versioned ownership fields, foreign keys, and opaque IDs. Ownerless tasks in the legacy M3 queue are outside the M10 API until a verified ownership migration exists.

All paths below are relative to `/api/m10/assistant` and require the `session_id` query parameter. Optional `project` defaults to `personal`.

| Method and path | Input and behavior |
| --- | --- |
| POST /tasks | Accepts a 32-character lowercase hexadecimal `request_key` and typed `steps`. Returns a persisted workflow with HTTP 202. Reusing the key with the same request returns the original workflow. A different request with the same key returns HTTP 409. |
| GET /tasks | Lists the newest 25 owned workflows for the supplied scope. |
| GET /tasks/{id} | Returns a workflow with its child statuses, exact source references, combined evidence, model usage and correlation ID, or the single owned child. A missing or out-of-scope ID returns the same HTTP 404. |
| POST /tasks/{id}/cancel | Cancels queued, running or held work in the owning workflow. Previously settled children retain their state and evidence. A child ID selects its owning workflow. |

```json
{
  "request_key": "1e168152868340d4b1ff3c6628c3e85f",
  "steps": [
    {"node":"notes","kind":"documents","question":"What is .test recommended for in DNS?"},
    {"node":"standards","kind":"research","question":"What is .test recommended for in DNS?","source_urls":["https://www.rfc-editor.org/rfc/rfc2606.txt"]},
    {"node":"follow_up","kind":"documents","question":"What testing policy applies to DNS?","depends_on":["notes","standards"]}
  ]
}
```

The deterministic planner turns named requests into a validated task graph. It rejects cycles, unknown or duplicate dependencies, duplicate nodes, more than four steps, and dependency chains deeper than three steps. The two independent steps in the example can run concurrently. The follow-up runs only after both prerequisites returned eligible evidence. Document steps accept selected `document_ids` and use the normal conversation document operation. Research steps use the Slice 3 research operation and accept explicit URLs or a separate `public_query`. They receive no document excerpts. A workflow answer combines attributed excerpts and retains each child task ID. It records evidence and provider status without generating a model conclusion.

Read-only workflows move through `queued`, `running`, and `succeeded` or `failed`. A workflow succeeds once all children return eligible evidence. Failed branches make the workflow fail, and any successful sibling evidence remains available with `partial_evidence`. The receipt marks `verified_action: false`. Ordinary conversation remains a separate endpoint. The supervisor neither invokes a model nor recursively delegates.

A dashboard lifespan worker claims steps through SQLite transactions. At most two owned children may run concurrently in the same database, including when dashboard processes share the file. A 22-second per-step execution timeout sits inside a 30-second claim lease and a two-minute workflow deadline. Lease fencing prevents stale workers from writing results. One abandoned read may be retried after lease expiry, and a second expiry fails the child. Successful children are never retried. Cancellation invalidates active leases and stops local workers on the next poll. A public GET already sent may reach its destination before cancellation takes effect. The queue retains up to eight active workflows per principal. Completed receipts remain in the local database.

Any plan containing an `engineering`, `deployment`, or `write` step enters `awaiting_approval` as a unit. The dashboard does not issue or accept approval tokens for these tasks in Slice 4. The dispatcher allows only research and document workers. Existing M6/M8 execution and sandbox boundaries remain separate.

## Human approval and restricted tools

Slices 1–4 continue to use the same authenticated assistant, document and research operations. Slice 5 adds a typed registry for state-changing operations. `workspace.create_text` accepts a root-level `.txt` filename and up to 2,048 UTF-8 bytes of reviewed content. It uses a fixed create-only data primitive. `engineering.patch` accepts a filename and instruction and can be reviewed, but it returns a BLOCKED receipt at execution. The existing M8 production gate has no validated host-read allowlist and kernel resource boundary, and the current M6 bridge cannot prove a confined provider handoff. No generated code runs. External messages, publishing, destructive operations, credential changes and other high-risk actions have no executable registry entry.

The operator configures `ORION_M10_WRITE_WORKSPACES` by principal and project. The request cannot name a filesystem root. The configured directory must be a canonical, owner-controlled linked Git worktree with valid Git metadata. The preview records its path, device and inode, the exact arguments and their SHA-256, side-effect category, execution limit and approval policy. Dispatch rechecks those bindings, current write permission and the emergency-stop state. The fixed write uses directory-relative exclusive creation and refuses existing files and symlinks. Independent descriptor readback verifies the inode and bytes before a verified receipt is committed. The receipt records the output path, change kind, size, SHA-256 and performed checks. This built-in data operation executes no subprocess or generated code, so the process exit status is null.

Add `"tool":"workspace.create_text","arguments":{"filename":"reviewed.txt","content":"Reviewed text."}` to a `write` task step. Read-only steps need no approval. All routes below use the existing assistant principal, session and project scope.

| Method and path under `/api/m10/assistant` | Behavior |
| --- | --- |
| GET /approvals | List pending exact previews owned by the selected session and project. |
| GET /approvals/{operation_id} | Inspect the preview, decision state and redacted tool receipt. |
| POST /approvals/{operation_id}/decision | Submit `{"decision":"approve","preview_sha256":"…"}` or `deny`. Approval returns a short-lived signed grant. Denial cancels the workflow before dispatch. |
| POST /approvals/{operation_id}/resume | Submit `{"grant":{…}}`. A valid single-use grant is consumed in the same SQLite transaction that makes the operation eligible for scheduling. |

Approval decisions and redemption require an authenticated owner on a direct loopback connection. Do not expose these endpoints through a reverse proxy. The existing HMAC authority infrastructure binds the grant to principal, project, session, workflow, operation, tool and canonical digests. Expiry is 60 seconds. Only a hash of the nonce, the decision and redemption timestamps, and the approved digest are persisted. Raw grants are not logged. Outstanding unredeemed grants must be reissued after a dashboard server restart, since the authority signing key is process-local. Pending previews and already-committed redemptions survive restart. Each sensitive child needs a separate grant.

The worker commits an execution fence before making a change. A lost lease or failure after that fence produces `NEEDS_RECONCILIATION` and no automatic retry. Cancellation and the existing emergency-stop operations invalidate pending work. The final fixed write and cancellation serialize through the SQLite writer lock. If cancellation wins before the write, the file remains untouched. If a verified write has completed, cancellation preserves its receipt. An interrupted execution is never reported as verified. The five-second tool deadline is checked at the write boundary and after verification. A blocking filesystem syscall may return after that deadline and require reconciliation.

### Slice 6 Telegram requirements

- Bind a configured Telegram user ID and private chat ID to an existing ORION principal. Reject group, channel, spoofed and unauthorized updates. Store bot credentials through the existing secret mechanism.
- Deduplicate Telegram update IDs durably and bind every conversation or task request to the mapped principal, selected project and session. Reuse the shared assistant endpoints or their service methods under the same scope checks.
- Support bounded chat, cited research and document lookup, task status, cancellation and redacted receipts. Handle Telegram delivery failures without repeating assistant actions.
- Show approval status and direct the operator to the local dashboard. Approval decisions, redemption and grants stay on the local authenticated API.
- Verify the above with fixture transport and an operator-authorized private-chat smoke test. Preserve the existing voice and native dashboard paths.

## Telegram remote adapter

Telegram is the remote transport for the same `AssistantService`, memory, document library, research pipeline and owned task queue. The dashboard owns task workers. The bot uses a single explicit binding containing bot ID, user ID, private chat ID, ORION principal, project and durable assistant session. The local authenticated owner sets it via `PUT /api/m10/telegram/binding?session_id=…&project=…`. GET inspects the current scope and DELETE revokes it. Use a separate session for each binding whose history should stay separate. Rebinding invalidates old queued responses, and other principals cannot take over the binding.

The bot requires `TELEGRAM_BOT_TOKEN` from protected runtime configuration, a matching configured bot ID, and the existing `telegram.remote` permission. It is disabled in test mode. It uses long polling against Telegram's fixed HTTPS origin with certificate validation, direct connections, and redirects disabled. It exposes no incoming webhook. Only fresh owner messages from the configured private chat are eligible. Old messages, forwarded messages, groups, channels, other identities and callback queries are ignored. Two durable states protect effects. The inbound SQLite journal claims an update before dispatch, and the outbound outbox assigns a stable response ID before attempting delivery. It records Telegram's confirmed message ID without retaining the sent text. After a crash, an interrupted update or ambiguous send is never automatically replayed. A pending confirmed-intent response can resume within one hour. Journal metadata is retained seven days. The protected SQLite file defaults to `~/.local/share/orion/telegram.sqlite3` and may be overridden with `ORION_TELEGRAM_DB`. [Telegram Bot API](https://core.telegram.org/bots/api#getupdates)

The owner gets five requests in a 30-second window, with a single rate-limit notice per active window. Operations are sequential with a 32-second response deadline and bounded long polling and download timeouts. Replies use plain text, disable link previews, and split across at most four Unicode-safe pages. Errors and replies include a local correlation reference. The bot does not log message bodies, credentials, grant objects or underlying HTTP errors. Recognizable credentials are filtered from input and replies. Treat uploaded files, Telegram and unknown free-form strings as unsuitable for secrets.

| Owner command | Operation |
| --- | --- |
| Plain text | Normal shared English/Hinglish conversation with model or unavailable status. |
| `/remember key=value`, `/update key=value`, `/recall key`, `/forget key` | Session-scoped memory. Prefix a key with `preference:` for preferences. |
| Attachment, `/docs`, `/ask question` | Shared validated document ingest, listing and cited lookup. |
| `/research public query`, `/source https://… question` | Shared verified research, with source URLs and retrieval dates. |
| `/task [{"node":"notes","kind":"documents","question":"Launch date?"}]` | Create a typed bounded read-only workflow. Add a research step for multiple specialists. |
| `/tasks`, `/task_status id`, `/cancel id` | Owned task list, child progress/status and cancellation. |
| `/task_evidence id`, `/approvals` | Explicit citation request and redacted approval status. Review full sensitive previews at the local dashboard. |

Approval and redemption commands always direct the operator to the local interface. The adapter has no dispatch path for grants, executable tools, messaging directives, publication or generated-code execution. Local guardian and watchdog diagnostics stay local. Requests to the bot produce the only outbound messages from this adapter.

The temporary research file issue came from native handoff in the legacy dossier writer. The regression wrote a Markdown file inside a temporary directory and called macOS `open`, then removed the directory while the viewer could still be loading. The shared presentation helper now leaves scratch/test reports with their caller, checks for a missing artifact, and preserves viewer handoff for durable reports. M10 research responses carry verified content and citations directly.
