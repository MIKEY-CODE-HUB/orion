# M10 document assistant architecture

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

The initial service handles document requests via HTTP. Interactive conversation, tools, durable task routing, messaging and native window controls still need the integration specified in the capability audit.
