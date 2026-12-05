# Phase 3: Local Assistant, RAG, and Confirmed Calendar Actions

**Status:** Local Ollama assistant and selected-Doc retrieval are implemented.
Calendar event drafts require a user confirmation click before Google writes.
The historical test run predates these latest changes; the isolated test
database is not configured in this workspace.
**Live provider calls:** Disabled by default; none were made during this phase.
**Data:** Synthetic project content only. Keep live calls disabled until the
provider data-sharing and cost configuration has explicit approval.

## Architecture and request flow

The existing FastAPI app remains the security boundary. The browser's
`POST /assistant/ask` request carries one message, an optional owner-scoped chat
UUID, and the existing CSRF token. The frontend lists, opens, starts, and
deletes conversations through `/assistant/chats`; every SQL lookup includes
the authenticated backend user ID. Foreign chat IDs return the same 404 as
unknown IDs.
FastAPI derives `CurrentUser` from the signed session and reloads permissions
from PostgreSQL. When a user asks about Google Docs, P3 checks the selected
files bound to that user's current Google identity, ranks title/body chunks,
and sends bounded excerpts to the model before synthesis. This live lexical
RAG path avoids depending on the local model to select a Drive tool and does
not persist a second document copy or embeddings index. When the user asks to
schedule a meeting, a strict calendar draft tool prepares an event for the
confirmation card. The provider never receives the user ID, role,
permission list, session cookie, CSRF token, database settings, or API key.

For each model function call, the backend validates the function name, JSON
shape, UUID/query bounds, and tool-call budgets. It executes only the fixed
allow-list through the shared Phase 2 retrieval service, which reuses ticket
scope or document ACLs and writes retrieval audit events. Tool output contains
only the already-bounded authorized API fields. The model has no database
connection and cannot invoke SQL, shell, filesystem, web, unrestricted network,
ticket writes, or document writes. Calendar event creation is a separate
server route called only after the user confirms the exact draft. Google
access is limited to selected Docs and the connected primary Calendar. The
backend constructs source references from retrieved rows;
model-generated citations are not trusted.

The loop permits at most three Responses API round trips and six total tool
calls, with no more than 12,000 characters of tool output passed back to the
provider. Cumulative serialized UTF-8 request size, including repeated
instructions, tool schemas, context, and a fixed framing reserve, is also
bounded to 12,000 units per turn. A single message is limited to 2,000
characters; output is capped at 600 model tokens per Responses call and 6,000
characters. Chat history is persisted locally in PostgreSQL under the owning
user. At most eight recent messages and 6,000 characters of visible history
are sent with a follow-up request; source-backed assistant replies are
re-authorized before they are displayed or reused. Conversation messages are
deleted with the parent chat; minimized audit events retain only actor,
operation, outcome, result count and opaque chat UUID. A response with no
authorized retrieved evidence or conversation context is replaced with a fixed
no-evidence answer.
Proposal results are returned as request IDs/status and are never described as
approved or granted.

## API

### `GET /assistant/status`

Requires authentication and returns whether the assistant is available plus
user-specific Google tool availability, without exposing credentials:

```json
{"available": false, "google_docs_available": false, "google_calendar_available": false}
```

It does not reveal the configured key or account details.

### `POST /assistant/ask`

Requires authentication, `X-CSRF-Token`, and a strict JSON body with no extra
fields:

```json
{"message": "What does my ticket say about the access issue?"}
```

The message must be non-empty and at most 2,000 characters. Successful
responses have this shape:

```json
{
  "answer": "The authorized ticket describes ...",
  "sources": [{"type": "ticket", "id": "...", "label": "P3-...: ..."}],
  "result_count": 1,
  "action_requests": [],
  "calendar_event_drafts": []
}
```

`result_count` counts authorized result rows passed through the assistant
tools. Provider, tool-budget, or audit failures return a generic 503. The
response includes the Phase 2 `X-Correlation-ID` and `Cache-Control: no-store`.

## Tool allow-list

All schemas use strict function calling, require their complete parameter set,
and set `additionalProperties` to false. The backend repeats validation even
when the model/provider reports a schema-valid call.

| Function | Input | Backend operation and permission boundary |
|---|---|---|
| `search_authorized_tickets` | `query`: string, 1–120 characters | Existing ticket search scope for this authenticated user; at most five rows; 500-character excerpts; comments omitted. |
| `get_authorized_ticket` | `ticket_id`: UUID string | Existing scoped ticket detail read; generic not-found response for unauthorized IDs; 500-character excerpt. |
| `search_authorized_documents` | `query`: string, 1–120 characters | Existing document role grant predicate in SQL before limit; at most five rows; 240-character excerpts. |
| `get_authorized_document` | `document_id`: UUID string | Existing authorized document lookup; generic not-found response for unauthorized IDs; 240-character excerpt. |

Google Doc retrieval is performed by the backend before model synthesis, using
only selected files bound to the current Google identity. Calendar questions
are read by the backend before model synthesis: the default range is the next
30 days; an explicit ISO range can be used up to 93 days. At most 10 event
summaries are included in provider input (the underlying Google query is capped
at 50 events). The calendar draft tool prepares an event and checks for
overlaps; it never writes to Google. A user confirmation calls the separate
event-creation route, which supports idempotent retries and records a minimized
audit event. Guest invitations require exact email addresses from the user's
prompt and the same explicit confirmation.

Malformed JSON, unknown tools, extra parameters, repeated call IDs, excess
calls, and guessed invitee addresses are rejected before unsafe execution. The
authenticated user's identity is never selected by the model.

## Provider and model choice

The recommended local provider is Ollama with `qwen3.5:9b`. The runtime and
model run on the P3 host; no model API key or per-token provider charge is
needed. P3 calls Ollama's native loopback `/api/chat` endpoint. Qwen 3.5 can
put its completion in a private reasoning field and leave visible answer text
empty when thinking is enabled; P3 sets Ollama's documented top-level
`think: false` option and uses only `message.content`. This also reduces time
spent producing unused reasoning. Native tool calls remain supported. Local
performance depends on available memory and hardware. The current development
Mac has 16 GB unified memory, so the 9B quantized model is a reasonable starting
point. The model artifact is approximately 6–8 GB; check the model license
before wider commercial distribution.

The optional OpenAI provider remains supported by the same provider contract.
It uses the official Python SDK with the Responses API and defaults to
`gpt-6.1-sol`; selecting it requires an API key and may create usage charges.
Its call sets `store=False`, `max_output_tokens=600`, a 20-second timeout by
default, and `max_retries=0`. The local provider uses the configured
`OLLAMA_TIMEOUT_SECONDS` (120 seconds by default) and never falls back to
OpenAI if Ollama is unavailable. Both providers use the same server-side
retrieval and authorization loop.

Official references: [Ollama thinking controls](https://github.com/ollama/ollama/blob/main/docs/capabilities/thinking.mdx),
[Ollama native chat and tool calling](https://github.com/ollama/ollama/blob/main/docs/capabilities/tool-calling.mdx),
[Qwen3.5 9B model and license](https://huggingface.co/Qwen/Qwen3.5-9B).

## Configuration and privacy boundary

Configuration is server-side only:

| Variable | Default | Purpose |
|---|---|---|
| `ASSISTANT_LIVE_ENABLED` | `false` | Required explicit switch for live provider calls; prevents accidental requests/cost. |
| `ASSISTANT_PROVIDER` | `ollama` | `ollama` for local inference; `openai` to explicitly select the paid cloud provider. |
| `OLLAMA_BASE_URL` | `http://127.0.0.1:11434/v1` | Loopback-only local service URL. |
| `OLLAMA_MODEL` | `qwen3.5:9b` | Model tag installed in Ollama. |
| `OLLAMA_TIMEOUT_SECONDS` | `120` | Local inference timeout; accepted range 1–180. |
| `OPENAI_API_KEY` | unset | Server-side API credential. Never place in browser configuration, test env, committed files, logs, or prompts. |
| `OPENAI_MODEL` | `gpt-6.1-sol` | Model identifier. |
| `OPENAI_TIMEOUT_SECONDS` | `20` | Provider request timeout; values outside 1–60 leave the provider unavailable. |

When Ollama is selected, the user's current message and bounded authorized
retrieval results are sent only to the local Ollama process. Google Docs and
Calendar tools have separate opt-in flags and require the authenticated user's
Google connection. Google content remains excluded by default in new installs.
When OpenAI is explicitly selected, the same prompt and retrieved excerpts
leave the host and are sent to OpenAI; review its retention and billing terms
before enabling that provider. No request is made just by starting the app or
loading `/assistant/status`; the local status check sends no user content.
Tests force `ASSISTANT_LIVE_ENABLED=false` and use a mock provider.

Local Ollama inference has no cloud-provider retention, though normal P3 and
Google data handling still applies. The OpenAI adapter sets `store=False`, but
that does not mean zero provider retention. Review the actual account's
controls and terms before choosing OpenAI. See
[OpenAI API data controls](https://developers.openai.com/api/docs/guides/your-data).

For local setup, install Ollama and download the configured model, then set
`ASSISTANT_LIVE_ENABLED=true` in the ignored `.env`. Set
`ASSISTANT_GOOGLE_DOCS_ENABLED=true` only when the selected Google Docs should
be available to the assistant; this sends only bounded excerpts to the
selected provider. Select `ASSISTANT_PROVIDER=openai` only after separately
approving cloud data sharing and billing. Never put provider secrets in
`tests/.env.test`, `.env.example`, JavaScript, HTML, or Git. The current test
runner forcibly disables live calls.

## Audit and storage

Migration `20261104_0005` extends `security_audit_events` operation/reason
constraints. Migrations `20261204_0011` and `20261204_0012` add private
conversation/message tables and the minimized chat audit operation types. The audit ledger records
the authenticated actor, correlation ID, request/tool operation, outcome,
result count, optional authorized resource ID/type, reason code, and timestamp.
It never records the prompt, complete response, retrieved excerpt, tool
arguments, API key, or session token. Each retrieval keeps its existing Phase
2 audit event; each assistant tool call and overall assistant request also
gets a minimized event. Audit write failures prevent the answer from being
returned. There is no audit read API. Application-level append-only behavior
does not prevent a database owner or compromised database credential from
altering rows. Retention remains unresolved and events are not automatically
deleted.

## Security evaluation and tests

`tests/test_assistant.py` exercises authentication/CSRF, all existing roles,
authorized search and direct IDs, unauthorized employee ticket IDs, strict
argument validation, unknown and write-tool rejection, prompt injection in a
ticket, three-round/six-call limits, provider failures, no-evidence handling,
audit minimization/fail-closed behavior, and unchanged ticket/comment counts.
`tests/test_assistant_provider.py` tests the SDK adapter and a mock HTTP
transport only. Frontend tests assert answer/source rendering uses text sinks.
All database tests use the isolated `p3_test` database; the test runner sets
live provider calls off even if an API key exists in the host environment.

These are control tests using mocked model outputs, not a claim that prompt
injection is solved or a live model has passed a behavioral evaluation. The
security boundary is the tool allow-list, backend argument validation,
authenticated retrieval authorization, bounded context, and absence of
write-capable tools. The model may still hallucinate or be influenced by
untrusted content. Model evaluation remains a separate, explicitly approved
step and must not use project data before data-sharing approval.

## Current limitations

- A PostgreSQL-backed atomic fixed-window throttle allows five turns per user
  per UTC-aligned minute and is shared across API instances using the same
  database. It can allow up to ten requests around adjacent-window boundaries
  and does not cap provider spending. Keep live calls disabled until a
  dedicated provider project and account spending controls are reviewed and a
  live request is explicitly authorized.
- Retrieval is PostgreSQL `ILIKE` text search, not semantic RAG. No embeddings,
  pgvector, or vector service was added.
- One human-reviewed temporary document grant is implemented with a
  permission-gated review queue and audit review endpoint. Other approval
  actions remain out of scope. Application-level append-only audit behavior
  does not protect against a database owner or compromised DB credentials;
  retention is unresolved.
- Persistent memory, streaming, and ticket status changes remain out of scope.
- No live provider compatibility, privacy, or cost evaluation was performed.

## Google read-tool integration — 2026-11-13

The assistant now has optional allow-listed tools to list the current P3 user's
Google Docs selections, read one selected Doc, and read events from that user's
connected primary Calendar. Google Docs reads require `document.read.role`, a
selection row whose bound `google_subject` matches the current connection, and
a successful server-side Drive export. Calendar reads use the current P3
user's connection and primary calendar. A calendar-related question with no
explicit range defaults to the next 30 days; an explicit ISO range, for
example `2026-11-20 to 2026-11-24`, is honored up to the 93-day cap. The
backend derives the range from the user message, returns at most 50 events from
Google, and includes at most 10 event summaries for model synthesis. It never
accepts an account/calendar identifier from the model. Empty ranges return a
bounded no-events response without a model call.

Private Google content is excluded by default through the independent
`ASSISTANT_GOOGLE_DOCS_ENABLED=false` and
`ASSISTANT_GOOGLE_CALENDAR_ENABLED=false` settings. For local Ollama, selected
Docs can be enabled without sending excerpts to a cloud model. For OpenAI,
enable Docs only after explicitly approving that provider data flow and its
billing. Local live calls require an installed model and
`ASSISTANT_LIVE_ENABLED=true`; OpenAI calls require a server-side API key.

Drive selection uses a server-side chooser with restricted read-only
`drive.readonly` access. OAuth access tokens remain on the server and are not
returned to browser JavaScript. Migrations `20261113_0008` and `20261113_0009`
bind selections to the Google `sub` and allow the new search audit operation.
Older rows remain in place but are not served because their Google identity
cannot be proven.

This addendum describes code changes only. The 2026-11-13 historical test
result predates these changes; no tests or live Google/OpenAI requests were run
for this addendum.
