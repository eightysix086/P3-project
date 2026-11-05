# Phase 2: Authorized Retrieval and Audit Logging

**Status:** Implemented; no LLM, agent, RAG, vector search, or write-capable
assistant functionality is included.

This describes the Phase 2 retrieval and audit layer before the Phase 3
assistant was added. The current assistant integration is documented in
[Phase 3: LLM Integration and Read-only Assistant](./phase3-llm-assistant.md).

## Current implementation

The existing FastAPI application now exposes four read-only retrieval routes:

- `POST /retrieval/tickets/search`
- `GET /retrieval/tickets/{ticket_id}`
- `POST /retrieval/documents/search`
- `GET /retrieval/documents/{document_id}`

They use the existing session-backed `CurrentUser`, CSRF validation for POST,
ticket permission scope (`_read_scope` / `_ticket_select`), and document role
grant predicate (`_ACCESS_CLAUSE` / `_visible_document`). Resource access is
filtered in parameterized PostgreSQL queries before `LIMIT`. Search requests
reject extra fields, require a non-empty query of at most 120 characters, and
return no more than five results. Responses omit ticket comments and bound
ticket and document excerpts to 500 and 240 characters respectively. Direct
lookups return the same generic 404 for missing and unauthorized resources.
No user identity or role is accepted from request fields.

Search currently uses escaped PostgreSQL `ILIKE` text matching. It does not
use embeddings, pgvector, or an external retrieval service.

## Audit events

The `security_audit_events` table records actor, operation, outcome, result
count, optional resource identifier, reason code, correlation ID, and server
timestamp. It excludes queries, prompts, retrieved content, credentials, and
cookies. Authenticated successful retrievals and authorization/not-found/CSRF
denials are recorded. Malformed requests rejected by FastAPI validation are
rejected before the endpoint and are not audited. Retrieval data is returned
only after the audit insert commits. A failed audit insert fails the retrieval
closed with a generic 503;
the service attempts a minimized error event in a separate transaction and
otherwise emits a safe operational warning containing only server-side IDs
and fixed labels.

The application exposes no audit read route or update/delete helper. This is
application-level append-only protection only: the current database runtime
role owns the schema and can still alter or delete rows through direct SQL or
a compromised database credential. Stronger database role separation,
external tamper-evident storage, and retention/deletion policy are not part of
this phase. Audit events are not automatically deleted; retention remains an
unresolved policy decision.

## Database change

Migration `20261104_0004` creates the audit table, checks operation/outcome
and reason values, restricts actor deletion while events refer to the actor,
and adds indexes for correlation, actor chronology, and event chronology.
It was applied through `tests/migrate-test-db.ps1` to `p3_test` only. Its
downgrade intentionally refuses to drop the table while events remain, to
avoid accidental audit destruction. No retrieval index, embedding column, or
other application table change was needed.

## Verification

The full Phase 1 and Phase 2 suite passed on the dedicated local PostgreSQL
test database: **80 passed, 0 failed, 0 skipped, 9 warnings**. The warnings
are existing Starlette deprecations for `HTTP_422_UNPROCESSABLE_ENTITY`.
The focused retrieval/audit run passed **16 tests**, and the isolated database
identity check passed, confirming `current_database() = p3_test` and
`current_user = p3_test_app`. No production or development database was used.

Security tests cover employee ownership, Support assignment/designation,
administrator scope, Human Approver denial, direct ID access, SQL-injection
strings, forged identity fields, CSRF and query bounds, filtering before the
five-result limit, unauthorized metadata/content non-disclosure, minimized
audit records, denial/error audit events, audit-write failure behavior, and
absence of an audit read API.

## Limitations and next decisions

- The routes provide bounded retrieval primitives only. They do not accept
  natural-language prompts or call a model.
- PostgreSQL `ILIKE` is simple and auditable but is not semantic search; test
  whether synthetic project documents need more relevance before considering
  embeddings or a vector index.
- The database credential used by the existing app can modify audit rows.
  Consider a separately constrained writer role or external tamper-evident
  storage only if the threat model and project scope justify the added setup.
- Define audit retention and deletion requirements before production use.
- Human approval workflows and ticket/document write operations remain out of
  scope. Review FR-08 when planning later agent capabilities.
