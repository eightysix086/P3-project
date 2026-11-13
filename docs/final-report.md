# P3 Project Report

**Status:** Implementation and final automated readiness review are complete
through the read-only assistant, controlled synthetic-document approval,
audit review, shared request limiting, and browser interaction tests. No live
OpenAI request has been made. See the [OWASP and project-completion review](owasp-agentic-security-review.md)
for requirement and OWASP coverage.

**Data and isolation:** Automated testing used synthetic users, tickets, and
documents on the isolated local `p3_test` database. The test runner enforces
the database name, loopback host, and non-superuser role. Live provider calls
remain disabled in tests. No development or production database was accessed
for this review.

## Implemented scope

- The existing FastAPI/PostgreSQL application and static frontend remain in
  place. Existing authentication, database-derived roles, ticket scope,
  document grants, Google integration, and account administration are retained.
- Ticket and document retrieval applies server-side authorization in SQL,
  parameterizes user input, limits results, and bounds excerpts. Document
  search uses PostgreSQL text retrieval; no vector database or embeddings are
  installed.
- `/assistant/status` and `/assistant/ask` provide a stateless assistant with
  four retrieval tools and one conditional tool that can submit a pending
  temporary document-access request. The provider is disabled unless
  explicitly enabled with server configuration. No tool changes ticket status
  or directly grants access.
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
- The frontend uses text-only DOM sinks for user-controlled ticket/document
  content. Browser tests exercise request/review/execution and audit UI flow,
  access-gated navigation, disabled live-assistant state, and HTML injection
  canaries.

## Model and provider boundary

The adapter uses the OpenAI Python SDK Responses API, default model
`gpt-6.1-sol`, `store=false`, a 20-second default timeout bounded to 1–60
seconds, disabled retries, and 600 output tokens per Responses call. Model
availability, quota, account data controls, and billing permissions are
account-specific and remain unverified. No API key was present, no live call
was made, and no provider charge was incurred.

Potential provider inputs are the current user question, fixed instructions
and tool schemas, model-generated tool arguments, authorized ticket/document
excerpts, and prior-round Responses items/tool results within the same turn.
These can contain sensitive user-entered or ticket/document text. The
application excludes credentials, cookies, permission lists, unrelated user
fields, ticket comments, and conversation history. `store=false` does not
promise zero retention; see [Phase 3.5 preparation](phase3.5-live-evaluation.md)
before any live use.

## Verification results

Full Phase 1–3.5 suite on 2026-11-05, run through `tests/run-tests.ps1` against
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

### Latest verification — 2026-11-13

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
  production database roles, deployment/TLS/security headers, supply-chain
  scans, multi-instance load, and complete accessibility/performance behavior.
- **Workflow scope:** Approval covers only the fixed temporary document grant.
  Ticket status changes, comments, external actions, and general role changes
  remain outside agent execution scope. Audit retention/deletion policy is
  unresolved.

## Reproduction

From PowerShell at the repository root, with the already configured ignored
`tests/.env.test` and a local Chrome/Edge executable:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tests\migrate-test-db.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tests\run-tests.ps1 -q
```

The wrappers validate their target. Do not substitute a development or
production environment file. Never print `.env.test` or its password.
