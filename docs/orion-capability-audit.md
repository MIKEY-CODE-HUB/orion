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
| Discord | NOT_IMPLEMENTED | Add opt-in user, guild and channel authorization and offline isolation tests. Live credentials have yet to be verified. |
| Voice and desktop | INCOMPLETE | `language_intelligence` provides Hinglish defaults and matching. `orion_dashboard` serves Console and Workbench and the Swift app hosts them in native windows. Wire document and task controls and run real voice and desktop smoke tests. |
| Reliability | INCOMPLETE | Existing durable tasks provide recovery primitives. Add redacted correlation across the assistant, controlled jobs and shutdown verification. |
| BRAIN | BLOCKED | `brain_simulation_engine` provides credentials, queue, client, worker and submission gate. Last reported authentication was HTTP 401. Live authentication and simulations require operator authorization. |

## First slice

| Area | Status | Evidence and next work |
| --- | --- | --- |
| Shared execution | INCOMPLETE | Principal-bound HTTP document assistance returns bounded, structured receipts. Connect conversation, model budgets, task routing and the other entry points. |
| Document indexing and extractive retrieval | TESTED_OFFLINE | API tests cover PDF page citations, missing evidence, scope isolation, DOCX, untrusted text, replacement and deletion. Add native library controls and evaluate relevance on less literal queries. |

The remaining capability statuses follow the baseline table. No capability in this slice has been marked VERIFIED_LIVE.
