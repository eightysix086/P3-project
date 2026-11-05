# Phase 3: LLM Integration and Read-only Assistant

**Status:** Implemented; complete Phase 1 and Phase 2/3 suite passed with 99
tests passed, 0 failed, 0 skipped (10 existing Starlette deprecation warnings)
in 33.30 seconds on 2026-11-04.
**Live provider calls:** Disabled by default; none were made during this phase.
**Data:** Synthetic project content only. Keep live calls disabled until the
provider data-sharing and cost configuration has explicit approval.

## Architecture and request flow

The existing FastAPI app remains the security boundary. The browser's
`POST /assistant/ask` request carries one message and the existing CSRF token.
FastAPI derives `CurrentUser` from the signed session and reloads permissions
from PostgreSQL. The assistant normally sends the message to the configured
provider with four retrieval function definitions. When the authenticated user
explicitly requests access and includes exactly one document UUID, a fifth
proposal-only function may be exposed. It creates a pending request and cannot
grant access. The provider never receives the user ID, role, permission list,
session cookie, CSRF token, database settings, or API key.

For each model function call, the backend validates the function name, JSON
shape, UUID/query bounds, and tool-call budgets. It executes only the fixed
allow-list through the shared Phase 2 retrieval service, which reuses ticket
scope or document ACLs and writes retrieval audit events. Tool output contains
only the already-bounded authorized API fields. The model has no database
connection and cannot invoke SQL, shell, filesystem, web, Google, or write
operations. The backend constructs source references from retrieved rows;
model-generated citations are not trusted.

The loop permits at most three Responses API round trips and six total tool
calls, with no more than 12,000 characters of tool output passed back to the
provider. Cumulative serialized UTF-8 request size, including repeated
instructions, tool schemas, context, and a fixed framing reserve, is also
bounded to 12,000 units per turn. A single message is limited to 2,000
characters; output is capped at 600 model tokens per Responses call and 6,000
characters. No conversation history is sent or persisted. A response with no
authorized retrieved evidence is replaced with a fixed no-evidence answer.
Proposal results are returned as request IDs/status and are never described as
approved or granted.

## API

### `GET /assistant/status`

Requires authentication and returns only whether the assistant is available:

```json
{"available": false}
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
  "action_requests": []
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

Direct IDs, malformed JSON, unknown tools, extra parameters, repeated call
IDs, or excess calls are denied before tool execution. A request to use an
excluded write tool receives a fixed read-only refusal. The authenticated
user's identity is never selected by the model.

## Provider and model choice

The implementation uses the official OpenAI Python SDK and the Responses API.
The default identifier `gpt-6.1-sol` is currently documented by OpenAI; its
model page lists the Responses endpoint and function calling, and states that
tool calling requires Responses. OpenAI describes Sol as near-Astra performance
at lower cost, making it the recommended balance for the project's bounded
tool orchestration. The official model page currently lists standard rates of
$2 per million input tokens and $10 per million output tokens; these can change
and no request was sent during implementation.

Other documented choices include `gpt-6.1-terra` at currently listed $1/$5
per million input/output tokens, a faster/efficient trade-off; `gpt-6-luna`
at $0.10/$0.50 for focused high-volume workloads; and `gpt-6-astra` at
$10/$50 for the highest capability and price. All are documented with
function calling support, but the application default remains `gpt-6.1-sol`.
The model is configurable by environment variable; changing it requires a
server restart and re-evaluation of the tool-calling tests.

The SDK call sets `store=False`, `max_output_tokens=600`, a bounded timeout
(20 seconds by default, accepted range 1–60), and `max_retries=0`. The SDK is
loaded lazily so the FastAPI application starts when no key or package is
available. The package range is `openai>=2.0,<3.0`.

Official evidence: [GPT-6.1 Sol model details](https://developers.openai.com/api/docs/models/gpt-6.1-sol),
[function calling with Responses](https://developers.openai.com/api/docs/guides/function-calling),
[OpenAI Python SDK](https://developers.openai.com/api/reference/python).

## Configuration and privacy boundary

Configuration is server-side only:

| Variable | Default | Purpose |
|---|---|---|
| `ASSISTANT_LIVE_ENABLED` | `false` | Required explicit switch for live provider calls; prevents accidental requests/cost. |
| `OPENAI_API_KEY` | unset | Server-side API credential. Never place in browser configuration, test env, committed files, logs, or prompts. |
| `OPENAI_MODEL` | `gpt-6.1-sol` | Model identifier. |
| `OPENAI_TIMEOUT_SECONDS` | `20` | Provider request timeout; values outside 1–60 leave the provider unavailable. |

When explicitly enabled, the provider receives the user's current message and
the authorized ticket/document results requested by model tool calls. These
may contain synthetic ticket subjects, ticket numbers, document titles, and
bounded excerpts. No request is made just by starting the app or loading
`/assistant/status`. Tests force `ASSISTANT_LIVE_ENABLED=false` and use a mock
provider; no live API calls or API charges occurred.

`store=False` disables Responses application-state storage for this request,
but does not mean zero provider retention. OpenAI's current data-controls page
states that `/v1/responses` may be subject to abuse-monitoring retention for up
to 30 days by default; eligible Zero Data Retention or Modified Abuse
Monitoring settings require account approval and configuration. OpenAI says
API data is not used to train models by default. These controls and terms must
be reviewed for the actual OpenAI organization before enabling the feature.
See [OpenAI API data controls](https://developers.openai.com/api/docs/guides/your-data).

For local setup, keep `ASSISTANT_LIVE_ENABLED=false` in the ignored local
`.env`. After data-sharing and cost approval, configure the key in that ignored
server environment, set the explicit enable flag, and restart the API. Never
put provider secrets in `tests/.env.test`, `.env.example`, JavaScript, HTML, or
Git. The current test runner forcibly disables live calls.

## Audit and storage

Migration `20261104_0005` extends `security_audit_events` operation/reason
constraints; it adds no conversation or prompt table. The audit ledger records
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
