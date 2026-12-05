# P3 Project Report

**Current status (2026-12-04):** The local application includes selected-Doc
on-demand retrieval, bounded ticket and synthetic-document retrieval,
controlled document-access approval, minimized audit review, shared request
limiting, and an optional Calendar read/draft/confirm workflow. Ollama is the
local provider in the current `.env`; no OpenAI data flow is configured.
Selected Docs use title and lexical chunk ranking, not embeddings. Calendar
questions default to the next 30 days unless the user gives an explicit ISO
date range (maximum 93 days); at most 10 event summaries are sent to the model.
New Calendar event creation requires the appropriate Google consent scope and
explicit confirmation in the UI. The full mock-provider suite now covers the
selected-Doc follow-up and Calendar prefetch behavior; it does not verify live
Google or model behavior.
See the [OWASP and project-completion review](owasp-agentic-security-review.md)
for the earlier requirement and OWASP coverage.

**Data and isolation:** Automated testing used synthetic users, tickets, and
documents on the isolated local `p3_test` database. The test runner enforces
the database name, loopback host, and non-superuser role. Live provider calls
remain disabled in tests. The local `p3_dev` and isolated `p3_test` databases
are now at revision `20261204_0013`; the test database was migrated through
its guarded wrapper. No production database was accessed and no existing data
was reset.

## Implemented scope

- The existing FastAPI/PostgreSQL application and static frontend remain in
  place. Existing authentication, database-derived roles, ticket scope,
  document grants, Google integration, and account administration are retained.
- Ticket and document retrieval applies server-side authorization in SQL,
  parameterizes user input, limits results, and bounds excerpts. Document
  search uses PostgreSQL text retrieval; no vector database or embeddings are
  installed.
- `/assistant/status` and `/assistant/ask` provide a stateless assistant with
  four base retrieval tools, one conditional tool that can submit a pending
  temporary document-access request, and Google retrieval. Google access
  requires a server-side flag and the signed-in P3 user's Google connection;
  Calendar reads default to the next 30 days or use an explicit date range. The event draft tool checks
  overlaps and produces a proposal only. The user must confirm the exact event
  in the UI before P3 writes it to Google.
  Drive selection uses a server-side chooser and restricted read-only
  `drive.readonly` access; no OAuth access token is sent to browser JavaScript.
  No tool changes ticket status or directly grants access.
- `/access-requests`, `/admin/approvals`, and the execution route implement
  one fixed action: an eight-hour temporary grant to a synthetic document.
  The requester cannot self-approve. Execution rechecks requester permission,
  approver authority, exact action digest, request expiry, approval expiry, and
  target existence in a row-locked transaction. Unique records prevent replay.
- `/admin/audit/events` gives authorized reviewers bounded, minimized records.
  No route updates or deletes audit events. This application-level behavior
  does not protect against the database/table owner or compromised database
  credentials; audit retention is unresolved.
- The assistant limiter uses an atomic PostgreSQL upsert, shared across app
  processes using the same database. It allows five turns per authenticated
  user in each UTC-aligned 60-second fixed window. It is not a spend limit and
  permits up to ten calls around adjacent-window boundaries.
- Assistant conversations are now persisted in owner-scoped tables. The
  authenticated API supports listing, reading, creating and deleting chats;
  deleting a conversation cascades to its messages. The visible UI uses
  `textContent` rendering, and bounded previous turns enter the model context
  only when continuing that chat.
- The frontend uses text-only DOM sinks for user-controlled ticket/document
  content. Browser tests exercise request/review/execution and audit UI flow,
  access-gated navigation, disabled live-assistant state, and HTML injection
  canaries. The FastAPI application also emits a restrictive same-origin
  Content Security Policy and standard browser security headers.

## Model and provider boundary

The current local provider is Ollama with `qwen3.5:9b`, reached through its
native chat endpoint on loopback. P3 disables Qwen's thinking channel because
this installed model can return an empty visible answer while using that
channel; the adapter reads only final message content and supports native tool
calls. It does not require an OpenAI API key or incur per-token OpenAI charges.
The optional OpenAI provider remains available but is not selected in the
current local configuration; it requires a server-side key, sends the prompt
and authorized excerpts to OpenAI, and may incur usage charges. Its adapter
uses `store=false` and disabled retries; provider retention and billing
controls remain dependent on the OpenAI account.

Potential provider inputs are the current user question, fixed instructions
and tool schemas, model-generated tool arguments, authorized ticket/document
excerpts, and prior-round chat messages/tool results within the same turn.
Selected Google Doc excerpts or Calendar events can also be sent if their
separate settings are enabled after data-handling and retention review and
approval. The application excludes credentials, cookies, permission lists,
unrelated user fields, and ticket comments. Saved chats contribute up to eight
recent visible messages (6,000 characters maximum) to follow-up requests; with
local Ollama these remain on the host, while the optional OpenAI provider
receives them along with the current request. `store=false`
does not promise zero retention; see [Phase 3.5 preparation](phase3.5-live-evaluation.md)
before any live use.

## Chat history follow-up (2026-12-04)

This follow-up adds owner-scoped persistent chats with create/list/read/delete
routes, bounded history context, and source-access revalidation. It retains
prompt and answer text locally in PostgreSQL until the user deletes the chat;
deletion cascades to messages while minimized security audit rows remain. If
the optional OpenAI provider is selected, up to eight visible messages and
6,000 characters are part of the request. No live OpenAI call was made.
The follow-up suite completed with 172 passed, 0 failed, and 0 skipped; the
browser interaction suite completed with 6 passed. The new schema was migrated
and verified on `p3_test` at revision `20261204_0012` before the later ticket
workflow migration.

## Latest verification — 2026-12-04

After the ticket administration and browser-security review, the complete suite
was run through `tests/run-tests.ps1` against `p3_test`:

- **177 passed, 0 failed, 0 skipped** in **68.25 seconds**, with no warnings.
- The browser interaction tests account for **6 passing Playwright tests**;
  they ran in the same full-suite execution.
- `git diff --check` completed without whitespace errors. Git reported only
  expected LF-to-CRLF working-copy notices on Windows.
- No live OpenAI or Google API calls were made.

The local `p3_dev` and `p3_test` databases are at revision
`20261204_0013`. Deployment TLS and reverse-proxy behavior remain unverified.

## Verification results

Historical Phase 1–3.5 suite on 2026-11-05, run through `tests/run-tests.ps1` against
`p3_test`:

- **125 passed, 0 failed, 0 skipped**
- **11 Starlette deprecation warnings** for `HTTP_422_UNPROCESSABLE_ENTITY`
- **98.93 seconds**
- Browser-only Playwright run: **2 passed** in **7.85 seconds**; those tests are
  included in the full-suite count.

Coverage includes authentication/session and CSRF controls, ticket and
document authorization, SQL filtering/injection, request validation, assistant
tool validation/limits, prompt-injection mock cases, cumulative input budget,
provider timeout behavior, audit failures and permissions, approval expiry,
replay and role-change cases, browser rendering, database isolation, and
concurrent limiter behavior. Mock tests do not prove live model quality or
resistance to prompt injection.

The browser tests require the Playwright development dependency and local
Chrome/Edge. They skip when no browser executable is available; CI should
provide a browser and treat a skip as a readiness gap.

### Historical verification — 2026-11-13

The full test suite was rerun against the isolated `p3_test` database on
2026-11-13. It reported:

- **142 passed, 0 failed, 3 skipped**
- The skipped tests were in `tests/test_browser_interactions.py` because
  Chrome/Edge was not configured.
- The run emitted 11 Starlette deprecation warnings.

This result includes five mocked OAuth callback tests in
`tests/test_google.py`: mismatched, expired, cross-user, and replayed state
rejection, plus token storage from mocked successful responses. These tests do
not make Google requests and do not verify the live Google integration. The
2026-11-05 result above remains historical.
This latest run does not verify the skipped browser interactions or establish
live OpenAI behavior.

The 2026-11-13 Google read-tool code and migrations `20261113_0008`–`0009` were
added after that test run. On 2026-11-14, selected-Doc RAG and the Calendar
draft flow were extended; migration `20261114_0010` was applied to local
`p3_dev`. Python compilation, JavaScript parsing, focused no-network behavior
checks, and a diff whitespace check passed. Full pytest could not run because
pytest and `tests/.env.test` are unavailable here. No Calendar event was
created by this follow-up. This was an intermediate historical result; the
latest run is recorded below.

### Latest verification — 2026-12-04

The full suite ran through `tests/run-tests.ps1`, which enforces the isolated
`p3_test` database. Result: **161 passed, 0 failed, 0 skipped** in 110.18
seconds. The five browser interaction tests ran in that full suite and passed.
No live OpenAI or Google API calls were made. There were 11 Starlette 422
deprecation warnings and one non-fatal pytest cache-path warning on Windows.
The cache warning does not affect the test result; it is a local pytest cache
directory issue. The 422 warnings identify an upstream deprecated status
constant and can be cleaned up separately.

## Findings and limitations

- **Audit database integrity:** Inspection of the configured `p3_test` role
  found it is non-superuser and lacks role/database creation privileges, but
  it owns the database and audit table and can update/delete audit rows.
  Stronger protection requires separately provisioned audit ownership and a
  narrowly scoped insert mechanism. This review did not change role grants.
- **Rate limiting:** Fixed-window burst behavior and lack of provider spend
  controls remain. A rolling-window/token-bucket policy and provider-side
  budget controls are future operational decisions.
- **Login protection:** Login attempts are not rate-limited and no lockout
  mechanism is implemented. This authentication improvement was deferred due
  to regression risk; see [Future Improvements](future_improvements.md).
- **OWASP coverage:** ASI01, ASI06, ASI08, and ASI09 have partial evidence;
  ASI04 supply-chain controls are weak; ASI07 is outside the current single
  agent architecture; ASI05 and ASI10 have reduced exposure but lack
  independent sandbox/autonomy tests. See the detailed risk matrix.
- **Unverified:** Live model response quality, model/account access, provider
  retention settings, account spending controls, external identity systems,
  production database roles, deployment TLS and reverse-proxy configuration, supply-chain
  scans, multi-instance load, and complete accessibility/performance behavior.
- **Workflow scope:** The assistant can draft a primary-calendar event, but
  creation is limited to the separate confirmed event route. It cannot edit or
  delete events. Approval covers only the fixed temporary document grant.
  Ticket status changes and general role changes remain outside
  agent execution scope. Audit retention/deletion policy is unresolved.

## Reproduction

From PowerShell at the repository root, with the already configured ignored
`tests/.env.test` and a local Chrome/Edge executable:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tests\migrate-test-db.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tests\run-tests.ps1 -q
```

The wrappers validate their target. Do not substitute a development or
production environment file. Never print `.env.test` or its password.
