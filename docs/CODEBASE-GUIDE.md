# P3 Codebase Guide

This guide explains the working P3 project in simple English. P3 is a local
support-portal demonstration for fictional company data. It is intentionally
not a production deployment and must not be used with real customer data.

## 1. The system in one picture

```text
Human
  |
  v
index.html + app.js + style.css
  |  same-origin JSON requests and CSRF header
  v
FastAPI application (backend/app/main.py)
  |
  +--> session authentication and database permission lookup
  +--> rate limiting, request validation, policy checks, audit events
  |
  +--> tickets, documents, approvals, Google adapters
  |       |
  |       v
  |    PostgreSQL
  |
  +--> optional assistant (backend/app/assistant.py)
          |
          +--> authorized retrieval tools
          +--> optional OpenAI provider (disabled by default)
```

The browser is an untrusted presentation layer. It can hide a button, but it
cannot grant a role or make an unauthorized query safe. Every protected
backend operation derives the user from the signed session cookie and reloads
roles and permissions from PostgreSQL.

## 2. Folder structure

* Root `index.html`, `app.js`, and `style.css` are the static user interface.
* `backend/app/` contains the FastAPI application and its service modules.
* `backend/migrations/` contains Alembic's versioned database changes.
* `tests/` contains API, authorization, security, assistant, and browser tests.
* `docs/` contains design decisions, threat analysis, demonstrations, and this
  beginner-oriented reference.
* `.vscode/launch.json` contains the supported local Run and Debug commands.
* `compose.yaml` can start PostgreSQL and the backend in Docker.

Generated caches, virtual environments, installed packages, compiled files,
and private local files are not part of the application source. In particular,
never commit `.env`, local session-secret files, or local credential files.

## 3. Starting the application

1. Install Python 3.12 and create `.venv`.
2. Install `backend/requirements.txt`.
3. Run PostgreSQL on `127.0.0.1:5433`, create the local `p3_dev` database, and
   copy `.env.example` to the ignored `.env`.
4. Set a random local `SESSION_SECRET` (at least 32 characters) and local
   database credentials. Keep all secrets server-side.
5. Use **P3: Inspect local database**, then **P3: Apply database migration** for
   a new empty database.
6. Run `python -m app.seed_demo_accounts --target p3_dev --env-file ../.env`
   from `backend` using the selected virtual environment.
7. Use **P3: Run application**. The browser opens
   `http://127.0.0.1:8000/`. Do not use Live Server as a replacement for the
   FastAPI server: FastAPI serves the static files and the API routes together.

The application does not create tables at startup. Alembic migrations must be
applied deliberately. The seed command is restricted to the local development
database and refuses unsafe targets.

## 4. Browser request flow

`index.html` defines login, navigation, ticket, document, Google, approval,
audit, and assistant controls. `app.js` attaches event handlers and keeps
temporary display state in memory.

1. `initialize()` asks `GET /auth/csrf` for a CSRF token and `GET /auth/me`
   for the current session.
2. The login form sends identity and password to `POST /auth/login`.
3. The server returns a user summary and rotates the CSRF token. The browser
   stores only the token and display data; it does not choose the role.
4. `api()` sends same-origin cookies, JSON headers, `Cache-Control: no-store`
   responses, and `X-CSRF-Token` for state-changing requests.
5. `routeToCurrentPage()` calls the endpoint needed for the selected page.
6. Rendering uses `textContent` and created DOM nodes for returned text. This
   avoids treating ticket, document, or model text as browser HTML.
7. Logout clears local state and calls the protected logout endpoint.

Request identifiers in `app.js` prevent a slow response for an old account or
page from overwriting newer state. The browser's page visibility is a
convenience only; backend authorization is repeated on every request.

## 5. Backend responsibilities

`backend/app/main.py` creates the FastAPI app, serves the static interface, and
defines HTTP routes. The modules below separate sensitive responsibilities:

* `auth.py` handles password verification, signed HttpOnly sessions, CSRF
  tokens, and the `CurrentUser` dependency.
* `database.py` opens PostgreSQL connections and supplies parameterized query
  helpers.
* `policy.py` maps roles to permissions and supplies centralized authorization
  decisions.
* `tickets.py` enforces owner/assignee scope for ticket reads and comments.
  Ticket status changes are deliberately rejected for every role.
* `documents.py` enforces role grants for synthetic document list, search,
  detail, and download operations.
* `retrieval.py` provides bounded, authorized ticket/document results for the
  assistant. Retrieval filters in SQL before content is returned.
* `assistant.py` validates one prompt, applies the tool allow-list and budgets,
  calls the provider adapter, and returns bounded sources.
* `assistant_provider.py` lazily uses the optional OpenAI SDK. Live calls
  require both an API key and `ASSISTANT_LIVE_ENABLED=true`.
* `access_requests.py` and the approval parts of `main.py` implement a narrow
  temporary-document-access workflow.
* `audit.py` writes minimized security events; `audit_review.py` exposes the
  permission-gated reviewer view.
* `rate_limit.py` implements the PostgreSQL-backed five-turn-per-UTC-minute
  assistant limit.
* `accounts.py` manages synthetic accounts and role assignment.
* `google.py` handles per-user Calendar/Drive access, read views, and
  user-confirmed Calendar event creation.

The remaining modules are operational helpers: `seed_demo_accounts.py` creates
approved local users, `provision_user.py` creates a safe database role,
`setup_local_postgres.py` prepares local PostgreSQL, `inspect_local_database.py`
prints safe database metadata, and `vscode_runner.py` starts Uvicorn.

## 6. Authentication, sessions, and RBAC

Passwords are checked with Argon2 through `pwdlib`; only encoded hashes are
stored in `users.password_hash`. A successful login creates a signed
`p3_session` cookie. The cookie is HttpOnly, SameSite=Lax, and expires after
the configured session lifetime. A session identifies a user, but does not
carry authoritative roles.

On each protected request, the backend loads the active user and role
permissions from `users`, `user_roles`, `roles`, `permissions`, and
`role_permissions`. This prevents a stale browser claim from granting access.
A missing session, inactive user, missing permission, or uncertain policy
decision fails closed.

The CSRF token is returned by the CSRF endpoint and placed in the
`X-CSRF-Token` header for non-safe methods. Same-origin cookies alone are not
enough to prove that a state-changing request came from the application UI.
CSRF is not authentication and does not replace permission checks.

The main roles are:

* Employee: create tickets, read/comment on owned tickets, and read two shared
  documents.
* Support: read/comment on tickets assigned or explicitly designated to that
  support user, and read five shared documents.
* Administrator: read and comment on all tickets, assign them to active
  Support accounts, read all ten documents, and manage synthetic accounts.
* Human approver: review pending access requests and minimized audit events,
  with no general ticket or document access.

## 7. Tickets and documents

The ticket endpoints accept only the fields intended for that operation.
Creation sets the authenticated creator/owner on the server. Employee queries
filter by owner; Support queries filter by assignee or an explicit support
grant; Administrator queries have all-ticket read permission. The API never
trusts an owner, role, or status supplied by the browser.

Ticket assignment requires an administrator permission and CSRF token, checks
the selected account's active Support role in PostgreSQL, clears stale Support
designations when assignment changes, and writes an append-only assignment
audit row.

Ticket and comment text is untrusted plain text. The browser renders it as
text, and database queries use parameters instead of string-built SQL.
Tickets begin as `open`; no role can change status and the API returns a
conflict without changing the row.

The document tables contain ten synthetic documents. `document_role_grants`
maps documents to roles. The same authorization predicate is applied to list,
search, detail, download, and assistant retrieval. Human approvers do not
automatically receive document access. This prevents a search result or
download URL from becoming an ACL bypass.

## 8. Google integration

Google is optional and disabled until local credentials are configured.
`google.py` validates the signed OAuth state, stores encrypted tokens per P3
user, and exposes Calendar and Drive operations. Calendar reads and user-
confirmed event creation are limited to the user's primary calendar. The Drive
chooser lists Docs with the restricted read-only `drive.readonly` scope; only
selected files are bound to the P3 user and opened by Company X. Google Picker
remains disabled so no access token is sent to browser JavaScript.

The backend creates Calendar events only after a separate user confirmation.
It does not edit, share, or delete Google data. Disconnect
removes the current user's stored connection and selected-file references.
Access/refresh tokens never enter browser JavaScript, prompts, audit events,
or source files.

When `ASSISTANT_GOOGLE_CALENDAR_ENABLED=true`, calendar-related assistant
questions read the current user's primary calendar before model synthesis.
The default window is the next 30 days; explicit ISO date ranges are bounded
to 93 days. The backend may retrieve up to 50 events and passes at most 10
summaries to the model. A scheduling request can retain the separately
confirmed event-draft flow.

## 9. Assistant request flow

```text
Prompt textarea
  -> app.js POST /assistant/ask
  -> session + CSRF + permission + rate-limit checks
  -> assistant.py validates prompt and tool policy
  -> model proposes only fixed retrieval functions
  -> retrieval.py queries authorized tickets/documents
  -> bounded results return to assistant/provider
  -> answer + trusted backend source labels
  -> app.js renders text
```

`GET /assistant/status` reveals whether the assistant is available and whether
separately gated Google tools are available to this user; it exposes no
credentials. The ask endpoint accepts one message of at most 2,000 characters and rejects extra
JSON fields. The provider receives neither the session cookie, CSRF token,
database settings, API key, user ID, nor role list.

The model has no SQL, shell, filesystem, web, or arbitrary write tool. Its four
core tools are authorized ticket search/detail and synthetic-document
search/detail. Four Google Docs and Calendar tools are separately
server-gated and remain off until private-content sharing has been reviewed
and approved. Google Docs tools search, list, and read only identity-bound
selected files; search returns bounded excerpts and rechecks Google access. The
Calendar context is fetched before model synthesis for calendar-related
questions, with a default 30-day window or an explicit ISO range bounded to 93
days. Each tool name, JSON shape, identifier, date range, call count, output
size, and total request size is checked again by the backend. There are at
most three provider round trips and six tool calls. Assistant conversations
and visible user/assistant messages are stored in owner-scoped PostgreSQL tables;
the UI lists, switches, and deletes chats. At most eight stored messages and
6,000 characters are added as conversation context, and source-backed replies
are checked against current resource permissions before reuse. A no-evidence
result becomes a fixed no-evidence answer, and
model-generated citations are not trusted.

The optional fifth proposal tool can create a pending request for one
document UUID when the user explicitly asks for access. It cannot grant access.
The live provider is off by default, uses `store=False`, and still has
provider-retention/privacy limits that must be reviewed before enabling it.
The rate limit is an abuse control, not a token-spending guarantee; fixed
window boundaries can still permit bursts.

## 10. Human approval workflow

An authenticated user with `access_request.create` submits exactly one
temporary-document-access request. The UUID is validated and the request is
stored without exposing whether a guessed document exists. A reviewer with
`action_approval.review` approves the canonical action, target, and parameters.
The requester cannot approve their own request.

Approval expires after ten minutes, the request after 24 hours, and an
executed grant lasts eight hours. Only the original requester can execute the
approved action, and execution rechecks the target and approval before creating
the per-user grant. A request by itself never grants access. Every important
decision is minimized and correlated in the audit table.

## 11. Database and migrations

Alembic revisions in `backend/migrations/versions/` build the schema in order:

1. Identity, roles, permissions, tickets, and comments.
2. Synthetic accounts, Support, permission grants, and account audit events.
3. Support assignment scope, ten documents, role ACLs, and Google records.
4. Security audit events.
5. Assistant audit event categories.
6. Access requests, approvals, executions, and temporary user grants.
7. Shared PostgreSQL assistant rate limiting.
8. Google selection identity binding and assistant Google read audit categories.
9. Assistant Google Docs search audit category.

Migrations are additive or guarded when possible. The app does not silently
create tables. Database operations use PostgreSQL parameters and explicit
permission/scope predicates. Application routes append audit events but do not
offer audit deletion or editing; a database owner could still alter rows, so
retention and tamper evidence remain deployment concerns.

## 12. Audit logging and errors

Authentication, retrieval, account changes, assistant requests/tool calls,
approval decisions, executions, and audit review are recorded with minimized
operation, outcome, reason, actor/resource references, and correlation IDs.
Secrets, passwords, full prompts, and unauthorized content are excluded.
Errors returned to the browser are generic where revealing existence or
internal details would be unsafe. Tests also verify that failures do not
produce success-shaped authorization results.

## 13. Testing

Run the unit/API suite from the repository root with the selected Python
environment:

```powershell
pytest
```

Database tests use the isolated `p3_test` PostgreSQL database and the migration
script in `tests/migrate-test-db.ps1`. The suite covers authentication, CSRF,
ticket/document scope, accounts, approvals, audit review, rate limits,
assistant/provider behavior, frontend escaping, and browser interactions.
`tests/test_google.py` mocks Google OAuth callback interactions to verify
mismatched, expired, cross-user, and replayed state are rejected before Google
requests, and that mocked successful responses result in encrypted token
storage. These tests do not verify the live Google integration. Tests force
live assistant calls off and use a fake provider where needed.

## 14. Known boundaries

This project has no public registration, password recovery, account deletion,
semantic/vector RAG, persistent assistant memory, arbitrary SQL, shell
execution, ticket status changes, or Google write operations. The frontend is
not a security boundary. The assistant can produce an incorrect answer even
when the retrieval controls work; authorization is therefore performed before
data reaches the model and independently of the model.
