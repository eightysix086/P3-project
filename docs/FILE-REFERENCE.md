# P3 Complete File Reference

This is a map of the maintained source, configuration, migration, test, and
documentation files. Caches, virtual environments, installed dependencies,
compiled output, and private local credential files are intentionally omitted.

## Root and browser files

| File | Purpose and connections | Security importance / next step |
|---|---|---|
| `README.md` | Local setup, roles, assistant privacy, and project boundaries. Links to the detailed docs. | High: follow it before starting; next read `docs/CODEBASE-GUIDE.md`. |
| `PROJECT_SPEC.md` | Shared scope, roles, security principles, and agent requirements. | High: source of intended policy; compare implementation in `backend/app/policy.py`. |
| `PROJECT_PROMPT.md.md` | Original project assignment and expected deliverables. | Context only; read before changing scope. |
| `UPDATE.md` | Historical progress note. | Context only; current behavior is in the code and newer docs. |
| `index.html` | Login and authenticated portal markup. `app.js` fills and routes its controls. | Medium: browser is untrusted; next read `app.js`. |
| `app.js` | Browser API client, state, navigation, rendering, CSRF header, and forms. Calls FastAPI routes. | High: safe DOM rendering and request handling; next read `backend/app/main.py`. |
| `style.css` | Layout, responsive design, focus styles, and visual states for `index.html`. | Low for authorization; next read `index.html`. |
| `.env.example` | Names and safe placeholders for server configuration. Real `.env` is ignored. | Critical configuration boundary; never put secrets in this file. |
| `compose.yaml` | Optional local PostgreSQL and backend containers. Uses `.env` interpolation. | High: database credentials and network binding; next read `backend/Dockerfile`. |
| `.vscode/launch.json` | Supported database, migration, seed, dependency, and app launch profiles. | High: controls local commands and environment; next read `docs/demo-guide.md`. |
| `.gitignore` | Keeps local environments, secrets, caches, and generated files out of version control. | High: prevents accidental secret publication; read before creating local files. |
| `.gitattributes` | Repository-wide text/line-ending behavior. | Low; affects source presentation, not runtime behavior. |
| `backend/Dockerfile` | Builds a non-root Python image and copies backend/static files. | High deployment boundary; next read `backend/app/main.py`. |
| `backend/requirements.txt` | Runtime Python packages for FastAPI, PostgreSQL, migrations, password hashing, Google, and optional OpenAI support. | Medium: dependency supply chain; install only in the isolated environment. |
| `backend/requirements-dev.txt` | Development/test packages added to the runtime set. | Medium: test tooling only; next read `tests/README.md`. |
| `backend/alembic.ini` | Points Alembic at `backend/migrations`. | High schema tooling; next read `backend/migrations/env.py`. |
| `pytest.ini` | Test discovery and the `database` marker. | Medium; next read `tests/README.md`. |
| `demo-accounts.public.json` | Public synthetic account manifest used by seeding. | Sensitive only in the sense that it defines demo identities; never use in production. |

## Backend application

| File | Responsibility and communication | Security-critical? |
|---|---|---|
| `backend/app/main.py` | Creates FastAPI routes, dependencies, startup/static serving, and endpoint orchestration. Calls every service module. | Yes: primary HTTP boundary. |
| `backend/app/auth.py` | Password hashing/checking, session cookie, CSRF, current-user lookup. Reads users/roles/permissions. | Yes: authentication and session trust. |
| `backend/app/policy.py` | Central permission names and role-policy decisions. Used by protected routes. | Yes: authorization boundary. |
| `backend/app/database.py` | PostgreSQL connection/configuration and query transaction helpers. Used by all data services. | Yes: secret handling and SQL boundary. |
| `backend/app/tickets.py` | Ticket/comment creation and scoped reads; rejects status changes. Uses database and policy. | Yes: object-level authorization. |
| `backend/app/documents.py` | Synthetic document search/list/detail/download and ACL predicates. Used directly and by retrieval. | Yes: retrieval authorization. |
| `backend/app/retrieval.py` | Bounded authorized ticket/document search for assistant tools. Calls tickets/documents/database. | Yes: prevents unauthorized RAG context. |
| `backend/app/assistant.py` | Prompt validation, tool allow-list, tool loop budgets, source construction, audit calls. | Yes: agent boundary. |
| `backend/app/assistant_provider.py` | Optional lazy OpenAI Responses adapter and availability checks. | Yes: external data-sharing and secret boundary. |
| `backend/app/rate_limit.py` | Atomic PostgreSQL fixed-window assistant limit. | Yes: abuse control, not a spending ceiling. |
| `backend/app/access_requests.py` | Creates and executes the temporary document-access workflow. | Yes: approval and privilege escalation boundary. |
| `backend/app/audit.py` | Writes minimized security and assistant events with correlation IDs. | Yes: security evidence. |
| `backend/app/audit_review.py` | Permission-gated, minimized audit event queries. | Yes: sensitive audit disclosure. |
| `backend/app/accounts.py` | Administrator-only synthetic account creation, activation, and role assignment. | Yes: identity administration. |
| `backend/app/google.py` | OAuth state, encrypted tokens, per-user Drive access, Calendar reads, and confirmed event creation. | Yes: external credentials and data. |
| `backend/app/seed_demo_accounts.py` | Safe, idempotent local synthetic account seeding. | Yes: refuses unsafe database/role targets. |
| `backend/app/provision_user.py` | Creates/checks a least-privilege local PostgreSQL login. | Yes: database administration. |
| `backend/app/setup_local_postgres.py` | Prepares local `p3_dev` without destroying existing data. | Yes: protects local database ownership/data. |
| `backend/app/inspect_local_database.py` | Read-only inspection of local tables and Alembic revision. | Medium: safe diagnostic boundary. |
| `backend/app/vscode_runner.py` | Starts Uvicorn for the VS Code profile. | Medium: startup wiring. |
| `backend/app/__init__.py` | Marks `app` as a Python package. | Low. |

## Migrations

| File | Schema contribution and consumers |
|---|---|
| `backend/migrations/env.py` | Alembic environment; loads database URL/config and runs upgrades/downgrades. |
| `backend/migrations/script.py.mako` | Template for future revision files. |
| `20261023_0001_identity_tickets.py` | Users, roles, permissions, role links, tickets, comments. Consumed by auth/tickets. |
| `20261023_0002_role_permissions_and_synthetic_accounts.py` | Synthetic flags, Support role, grants, account audit events. Consumed by accounts/policy. |
| `20261029_0003_documents_google_and_ticket_scope.py` | Ticket support grants, documents/ACLs, Google connection and selected-file tables. Consumed by tickets/documents/google. |
| `20261104_0004_security_audit_events.py` | Minimized security audit table and constraints. Consumed by audit/review. |
| `20261104_0005_assistant_audit_events.py` | Adds assistant operation/reason categories. Consumed by assistant/audit. |
| `20261104_0006_access_approvals_and_audit_review.py` | Requests, approvals, executions, temporary grants, review permissions. Consumed by approval routes. |
| `20261105_0007_shared_assistant_rate_limit.py` | Shared fixed-window assistant rate-limit state. Consumed by rate limiting. |

## Tests and test support

| File/group | What it verifies |
|---|---|
| `tests/conftest.py`, `tests/helpers.py` | Shared fixtures, database setup, authentication helpers, and response assertions. |
| `tests/test_authentication.py`, `test_csrf_validation.py` | Login, sessions, password behavior, CSRF, and fail-closed errors. |
| `tests/test_ticket_authorization.py`, `test_document_authorization.py`, `test_authorized_retrieval.py` | Owner/assignee/role ACLs and retrieval filtering. |
| `tests/test_assistant.py`, `test_assistant_provider.py`, `test_rate_limit.py` | Assistant validation, tool restrictions, provider isolation, budgets, and limits. |
| `tests/test_google.py` | Mocked Google OAuth callback state-mismatch, expiry, cross-user, and replay rejection, plus successful token storage; does not test live Google APIs. |
| `tests/test_access_approvals.py`, `test_audit_review.py`, `test_audit_logging.py` | Human approval lifecycle, audit minimization, and correlation events. |
| `tests/test_account_administration.py`, `test_demo_account_setup.py` | Synthetic account provisioning and administrator policy. |
| `tests/test_frontend_security.py`, `test_browser_interactions.py` | Escaping, browser flow, and visible behavior. |
| `tests/README.md` | Test prerequisites and commands. |
| `tests/migrate-test-db.ps1` | Applies migrations to isolated `p3_test`. |
| `tests/run-tests.ps1` | Windows test runner and environment setup. |
| `tests/env.test.example` | Safe test-environment template; no live provider secret. |
| `tests/__init__.py` | Marks the test directory as a Python package. |

## Existing project documentation

The remaining `docs/` files are supporting references: `development-foundation.md`
and `demo-accounts.md` explain setup/data; `authentication-and-tickets.md`,
`database-migrations.md`, `google-integrations.md`, and `phase3-llm-assistant.md`
describe implemented behavior; `REQUIREMENTS-THREAT-MODEL.md`,
`security-baseline.md`, and `owasp-agentic-security-review.md` explain risks;
`future_improvements.md` records deferred work; the phase reports and
`final-report.md` preserve project evidence. The RBAC verification checklist
is maintained as a DOCX document in the project Google Drive, not in this
repository.
`docs/reference/` files are external/course reference material, not executable
application code.

## Intentionally excluded

`p3-demo-credentials.local.json`, `p3-session-secret.local`, `.env`, test
secret files, `.pytest_cache`, `__pycache__`, virtual environments, package
installations, and compiled/generated output are excluded because they are
private, ephemeral, or third-party rather than maintained source. Credentials
and tokens are never reproduced in comments or documentation.
