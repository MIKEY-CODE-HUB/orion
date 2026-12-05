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
