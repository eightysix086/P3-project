# Phase 1 Automated Test Baseline

**Status:** Test suite and isolated-database safeguards added; full baseline
execution completed against the dedicated PostgreSQL `p3_test` database.
**Scope:** Existing non-agent application only. No LLM, agent, RAG, provider,
or application behavior changes are included.

## Test environment

The test runner reads the ignored `tests/.env.test`, accepts only database
connection variables, and refuses database names other than `p3_test` and
hosts other than loopback. Pytest independently checks the connected database
name and refuses a PostgreSQL superuser. Fixtures use unique synthetic test
identities and remove only their own UUID-keyed test data. Migrations use a
separate wrapper that enforces `p3_test` before running Alembic. Setup and run
instructions are in [tests/README.md](../tests/README.md).

The test database is local PostgreSQL 18 on port 5433. Before migrating, the
connection was verified as `p3_test_app` connected to `p3_test`; the role is a
non-superuser, cannot create databases or roles, and owns the test database.
The test environment file is ignored by Git. The system Python is 3.14.3; the
workspace `.venv` has the pinned backend requirements, pytest, and Starlette's
supported `httpx2` TestClient dependency.

## Coverage added

- Authentication and sessions: unauthenticated rejection, login/logout,
  inactive accounts, unsupported roles, and database-derived permissions.
- CSRF and validation: missing/invalid tokens across state-changing route
  families, unknown fields, empty and oversized input, and query length bounds.
- Tickets: employee ownership, Support assignment/designation, administrator
  read scope, comment restrictions, and disabled status changes.
- Documents: role grants, denied ID/detail/download behavior, and role filtering
  of database search results.
- Account administration: non-admin denial, synthetic-only restrictions,
  self-change restrictions, and attributable mutation audit events.
- Frontend: source-level checks for safe text sinks in ticket, comment, and
  document renderers.

The current document search route has no result limit. Its query applies the
role-grant predicate and search predicate in SQL before returning rows. The
tests assert the authorization behavior in the database; there is no existing
limit whose order can be tested without changing application behavior.

## Run results

- Frontend source-sink checks: **3 passed** with pytest 8.4.2 on Python 3.14.3.
- Database-backed suite: **63 passed, 0 failed, 0 skipped, 13 warnings** on
  the final full run. The test database was migrated through revision
  `20261029_0003` using the test-only wrapper.
- An earlier run first exposed a test connection row-factory issue and
  incorrect test assumptions about the status route and seeded permissions.
  These were corrected in test code only. One subsequent run returned a 503
  for an unauthorized document request; the test passed in isolation and in
  later full runs.
- The 13 warnings are Starlette deprecation warnings for the application's
  `HTTP_422_UNPROCESSABLE_ENTITY` constant. No application code was changed.
- After the remediation follow-up, the full suite reported **64 passed, 0
  failed, 0 skipped, 7 warnings**. The focused ticket, CSRF, and document
  regression suite reported **42 passed, 0 failed, 5 warnings**.

The frontend checks are source guards, not a browser-level execution test.
There is no Node.js or browser automation test dependency in the current
workspace. Add a runtime DOM/XSS test only if a suitable test browser is
approved and available; do not treat source inspection alone as proof of
runtime safety.

## Existing limitations observed

- There is no login rate limiting or lockout. Repeated password attempts may
  support online guessing or consume application/database resources.
- The signed session cookie has an eight-hour lifetime and there is no
  server-side session revocation table. A copied cookie remains usable until it
  expires, including after logout.
- The ticket status route's path parameter defect has been fixed in the
  remediation follow-up below. Status changes remain disabled.

## Remediation follow-up

- Renamed the status handler's unused `_ticket_id` parameter to `ticket_id`.
  Regression tests now confirm that a valid ticket ID in the path reaches the
  handler, missing or invalid CSRF returns 403, and valid CSRF reaches the
  existing disabled-transition response (409). Tests also verify the status
  remains `open`.
- The unauthorized document lookup has no reproducible SQL or authorization
  failure. Its role-scoped query returns 404 for repeated attempts, including
  after a permitted document read. The PostgreSQL server reports no role or
  database connection limit, but its current log file is empty and the
  application maps psycopg errors to a generic 503 without recording the
  underlying exception. The original transient failure's precise cause could
  not be recovered; no cause is asserted without evidence.

## Phase 2 gate

Before Phase 2, review any remaining application weaknesses and record the
completed test results. Do not treat identified route defects as fixed by the
baseline tests.
