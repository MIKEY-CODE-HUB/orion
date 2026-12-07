# ORION M10 capability audit

Base verified against origin at `11c258ba00d8e1937813008d2ace0b6078b0eef8`.
Reviewed the architecture, security guide, dependency list, macOS CI configuration and [open issues](https://github.com/MIKEY-CODE-HUB/orion/issues).
Issues #4, #8, #21, #25, #26, #29, #32 and #36 define relevant release gates.
The checkout had no README or AGENTS.md. The three local M9-Q edits are operator work.

| Area | Status at baseline | Finding and remaining work |
| --- | --- | --- |
| Assistant | INCOMPLETE | `orion_core` dispatches commands from separate dashboard, Telegram and voice entry points. `orion_session` persists a local singleton. `model_adapter` supports provider routing. Add a principal-bound service, isolated conversation history and explicit per-request budgets. |
| Documents | NOT_IMPLEMENTED | Add size-bounded extraction, page and section metadata, scoped retrieval, replacement and deletion, and evidence-only responses. |
| Memory | INCOMPLETE | `memory_namespaces` wraps SQLite in `persistent_memory`. Legacy facts and several ID-based operations lack a caller scope. Add user-bound CRUD, conflict handling and explicit retention rules before using it across channels. |
| Research | INCOMPLETE | `web_researcher` trusts search results as references, disables TLS verification for search and falls back to generic links. Reuse the M7 research boundary for public-address checks and pinned retrieval, and cite fetched passages with retrieval dates. |
| Delegation | INCOMPLETE | `engineering_org` provides specialist workflows. `task_orchestrator` and `durable_task_store` provide leased claims, cancellation and recovery. Add a bounded assistant supervisor with dependencies, narrow roles and independent result checks. |
| Tools and approvals | INCOMPLETE | `permission_manager` handles capability tiers and `filesystem_policy` provides signed authority and nonce consumption. Integrate typed, task-bound approval and resume. Preserve fail-closed M8 OS confinement. |
| Telegram | INCOMPLETE | `telegram_bot` has an owner check and a direct core command path. Bind verified private chat identity to the assistant and add progress, cancellation and approvals. |
| Discord | NOT_IMPLEMENTED | Remote messaging scope is Telegram only. |
| Voice and desktop | INCOMPLETE | `language_intelligence` provides Hinglish defaults and matching. `orion_dashboard` serves Console and Workbench and the Swift app hosts them in native windows. Wire document and task controls and run real voice and desktop smoke tests. |
| Reliability | INCOMPLETE | Existing durable tasks provide recovery primitives. Add redacted correlation across the assistant, controlled jobs and shutdown verification. |
| BRAIN | BLOCKED | `brain_simulation_engine` provides credentials, queue, client, worker and submission gate. Last reported authentication was HTTP 401. Live authentication and simulations require operator authorization. |

## First slice

| Area | Status | Evidence and next work |
| --- | --- | --- |
| Shared execution | INCOMPLETE | Principal-bound HTTP document assistance returns bounded, structured receipts. Connect conversation, model budgets, task routing and the other entry points. |
| Document indexing and extractive retrieval | TESTED_OFFLINE | API tests cover PDF page citations, missing evidence, scope isolation, DOCX, untrusted text, replacement and deletion. Add native library controls and evaluate relevance on less literal queries. |

## Second slice

| Area | Status | Evidence and next work |
| --- | --- | --- |
| Authenticated HTTP conversation | VERIFIED_LIVE | Real local Qwen inference succeeded through the authenticated dashboard. Replies, provider failure and timeouts have distinct receipts. Voice, messaging and native clients still need channel-specific integration. |
| User-controlled memory | TESTED_OFFLINE | Actual SQLite storage and HTTP restart demo verified remember, recall, update, forget and transcript persistence. API tests cover identity scope, quotas, secret exclusion and narrowly opt-in preferences. |
| Conversation document lookup | TESTED_OFFLINE | Returns exact cited passages with zero model calls. The original document endpoints remain available. |
| Durable task integration | INCOMPLETE | The assistant stores user-entered task references. Task lookup requires a durable principal/project ownership binding before it can expose task state. |
| Research and authority | INCOMPLETE | Add a bounded cited research operation using the M7 fetch boundary. Then integrate assistant-scoped durable tasks and approvals with verified results. |

Other capability statuses follow the baseline table.

## Third slice

| Area | Status | Evidence and remaining work |
| --- | --- | --- |
| Authenticated public-source research | VERIFIED_LIVE | The dashboard fetched and cited RFC 2606 and returned the final URL, retrieval time, exact normalized passage and content hash. Independent HTTPS fetch matched the response hash. |
| Search discovery | VERIFIED_LIVE | Wikipedia discovery returned a real article, which ORION fetched separately before citing. DuckDuckGo returned HTTP 202 in the live environment and is currently blocked there. |
| Research network boundary | TESTED_OFFLINE | Deterministic tests cover DNS pinning, private and transition addresses, per-hop revalidation, TLS failures, body limits, concurrency and worker termination. |
| Mixed document and web evidence | TESTED_OFFLINE | Selected documents stay scoped to the session's principal and project. Tests verify distinct citation IDs and public-query-only discovery. |
| Assistant task and approval integration | INCOMPLETE | The service exposes bounded, read-only research. Slice 4 should add principal/project ownership for durable tasks, scoped approval pause/resume, and verification of task results before any delegated side effects. |

### Research boundary inspection

- The original `web_researcher` discovery disabled TLS certificate verification. Its dossier treated search links as sources, substituted generic links when discovery failed, and drafted without retrieved passages. The updated module uses pinned discovery and writes a status-bearing evidence report.
- M7 already validated public DNS answers, pinned TCP to a validated numeric IP, preserved the original TLS hostname, and revalidated redirects. Its timeout was per socket operation, it did not reject encoded responses explicitly, and its interface omitted the final URL. The shared transport now requires supported media types and identity encoding, blocks credentialed and nonstandard-port URLs and IPv6 transition ranges, and returns final URLs and observable response metadata. The M10 worker deadline also covers DNS, parsing and slow connections.
- M8's production documentation reader expected bytes from M7's text/hash tuple. It now unpacks that interface. M7 keeps its existing external-source injection rejection and test fixture policy.
- The legacy `orion_core` and `capability_registry` model-generated briefings and the task orchestrator's structural file verifier remain separate from verified M10 research. The M10 API does not invoke those paths, engineering delegation, filesystem authority tokens, or any write-capable tool.

## Fourth slice

| Area | Status | Evidence and remaining work |
| --- | --- | --- |
| Owned tasks and durable lifecycle | TESTED_OFFLINE | SQLite persists principal/project/session scope, task dependencies, attempts, and receipts. Tests cover idempotency, global claims, cancelled leases, deadline fencing and restart. Legacy rows lack trusted ownership and stay outside the API. |
| Bounded specialist supervisor | VERIFIED_LIVE | A real dashboard workflow ran local Markdown retrieval and a pinned HTTPS RFC fetch in parallel and restored both receipts after restart. Ordinary conversation bypasses the supervisor. |
| Engineering, deployment and write approvals | INCOMPLETE | The planner durably holds these workflows at `awaiting_approval`. Slice 5 needs scoped approval issuance, single-use redemption, safe resumption, and a verified M6/M8 restricted execution handoff. |
| Channel integration | INCOMPLETE | Native macOS voice and UI keep their existing paths. The remote messaging roadmap is Telegram only. |

## Fifth slice

| Area | Status | Evidence and remaining work |
| --- | --- | --- |
| Local approvals and durable pause/resume | TESTED_OFFLINE | Exact previews, signed scoped grants, atomic redemption, deny, replay rejection, expiry and reconciliation are exercised through authenticated APIs and SQLite. |
| Restricted local artifact creation | VERIFIED_LIVE | A real scratch dashboard and linked Git worktree produced a verified create-only artifact. The demo restarted the dashboard while approval was pending. |
| Generated-code execution | BLOCKED | M8 production host-read and resource validation remains disabled. The inspected M6 provider bridge does not enforce the required boundary. Approved engineering previews produce a BLOCKED receipt without invoking that provider. |
| Telegram transport | INCOMPLETE | Slice 6 requires private-chat identity binding, durable deduplication, shared assistant dispatch and evidence receipts, with approvals kept local. |

## Sixth slice

| Area | Status | Evidence and remaining work |
| --- | --- | --- |
| Telegram owner binding and shared dispatch | TESTED_OFFLINE | Fixture transport exercised authenticated local binding, owner-only private chat, memory, document ingest and citations, research, owned tasks, redacted approval status and restart deduplication. Operator authorization and a fresh bot credential are required for a live private-chat smoke test. |
| Local approval boundary | TESTED_OFFLINE | Telegram has no authorization path for decisions or grant redemption. The local API remains the decision point. |
| Bundled Telegram credentials | INCOMPLETE | Current sources and the rebuilt tracked Guardian binary no longer contain the old bundled credential. Historical Git and any previously installed runtime copies are outside this change. Rotate that credential and stop the older consumer before enabling the new adapter. |
| Temporary research artifacts | TESTED_OFFLINE | Traced the regression's temporary report to the legacy macOS viewer handoff. Scratch reports skip external launch and stale paths return an unavailable status. |
| Native and generated-code validation | INCOMPLETE | Preserve voice and Console/Workbench. Slice 7 should verify interactive native flows, expose shared task and approval status in the native workbench, and validate release/transport readiness. Generated code stays blocked pending the M8/M6 production boundary. |
