<!-- This guide documents the isolated test setup, safety checks, and local runners. -->

# Phase 1 test baseline

These tests use only synthetic test records and a dedicated local PostgreSQL
database named `p3_test`. The runner and pytest preflight reject any database
name other than `p3_test`, any non-loopback database host, and a PostgreSQL
superuser account. Fixture cleanup deletes only UUIDs created by that test.
The suite never truncates tables or connects to `p3_dev`.

## One-time test database setup

Create a separate PostgreSQL login role `p3_test_app` and database `p3_test`
using the local PostgreSQL administrator or graphical administration tool.
Make `p3_test_app` the owner of `p3_test`, give it no superuser, role-creation,
or database-creation privileges, and use a password that is not used by
`p3_dev`. Inspect whether `p3_test` already exists before creating it; do not
drop or recreate any database. Do not grant the test login ownership of or
write access to `p3_dev`.

Copy `tests/env.test.example` to `tests/.env.test`, then enter the dedicated
test database role credentials and the loopback host/port for the PostgreSQL
test server. `tests/.env.test` is ignored by Git. It accepts only the five
database settings shown in the example. Do not copy the development `.env`
file into this location.

## Migrate and run

From the repository root in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tests\migrate-test-db.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tests\run-tests.ps1
```

The migration wrapper loads only `tests/.env.test` and requires
`POSTGRES_DB=p3_test` and a loopback host before invoking Alembic. Never run
`alembic upgrade head` with the development `.env` when the target is the test
suite. The test runner performs a second connection/database/role check before
database-backed tests are collected for execution.
The process-scoped PowerShell execution-policy override is needed on systems
that block local scripts; it does not change the system policy or bypass the
database checks in either wrapper.

The test runner forcibly sets `ASSISTANT_LIVE_ENABLED=false`. Assistant
integration tests use mock providers and a local mock HTTP transport; they do
not send requests to OpenAI even if an API key exists in the parent process.
All assistant database fixtures still use only `p3_test`.

`tests/test_google.py` uses mocks to verify OAuth callback rejection for
mismatched, expired, cross-user, and replayed state, plus token saving from
mocked successful responses. It does not contact Google and does not establish
that the live Google integration works.

To run only the frontend source-sink regression checks without PostgreSQL:

```powershell
.\.venv\Scripts\python.exe -m pytest tests\test_frontend_security.py -q
```

The frontend checks guard the current safe DOM text sinks in the source. They
are not a browser execution or DOM integration test.
