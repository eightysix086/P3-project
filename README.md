# P3 Project

P3 is a fictional-company support demo using synthetic users, tickets, and
documents. It has local password login, server-side role permissions,
role-scoped document access, optional Google Calendar/Drive connections,
synthetic demo-account management, and an optional assistant backed by a local
Ollama model by default. Assistant provider calls
are disabled in new `.env` files until the local model is installed and an
explicit server-side switch is enabled; public registration, arbitrary file
writes, and ticket status changes are not enabled. Calendar event creation is
limited to a reviewed draft and explicit confirmation. A narrow human-reviewed workflow
can grant temporary access to one synthetic document.

## Local setup for all group members

Each member has an independent local PostgreSQL database. GitHub shares the
code and the intentionally public synthetic demo credentials below; it does
not synchronize database rows. The app requires PostgreSQL on loopback port
5433 and Python 3.12. Do not use real/customer data or expose the demo server
to the internet.

1. Clone this repository: `git clone https://github.com/eightysix086/P3-project.git`,
   then open the cloned folder in VS Code.
2. Create and select a Python 3.12 virtual environment (`.venv`) using **Python:
   Create Environment**, or run `py -3.12 -m venv .venv` in PowerShell. Install
   dependencies with **P3: Install backend requirements** in Run and Debug, or
   `..\.venv\Scripts\python.exe -m pip install -r requirements.txt` from
   `backend` (use `../.venv/bin/python -m pip install -r requirements.txt` on
   macOS/Linux).
3. Install/start local PostgreSQL and configure it to listen only on
   `127.0.0.1:5433`. In pgAdmin, connect to that local server as its database
   administrator. If `p3_dev` does not already exist, run the following as
   separate statements, replacing the placeholder with a unique local password:

   ```sql
   CREATE ROLE p3_dev LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD '<unique-local-password>';
   CREATE DATABASE p3_dev OWNER p3_dev;
   ```

   Run each statement only when its target is absent. If the role or database
   already exists, inspect it and preserve it; do not reset an existing
   password. Do not reuse a production role or database. Copy `.env.example`
   to the ignored `.env`; set `POSTGRES_USER` and
   `POSTGRES_PASSWORD` to that local role, keep `POSTGRES_DB=p3_dev`,
   `DATABASE_HOST=127.0.0.1`, `DATABASE_PORT=5433`, and replace the local
   `SESSION_SECRET` placeholder with a random value of at least 32 characters.
   Keep `.env` private and uncommitted. If either role or database already
   exists, inspect it and preserve its data rather than recreating it.
4. In VS Code Run and Debug, choose **P3: Inspect local database**. On a newly
   created empty `p3_dev`, choose **P3: Apply database migration**. If it has
   tables but no Alembic revision, stop and inspect it before migrating.
5. From `backend`, run the idempotent seed command:

   ```powershell
   ..\.venv\Scripts\python.exe -m app.seed_demo_accounts --target p3_dev --env-file ..\.env
   ```

   On macOS/Linux use `../.venv/bin/python -m app.seed_demo_accounts --target p3_dev --env-file ../.env`.
   It inserts only missing approved accounts. Matching existing accounts and
   passwords remain unchanged; mismatched existing accounts cause a safe stop.
   It refuses any database other than local `p3_dev` on port 5433 and refuses
   privileged database roles. It never seeds `p3_test`.
6. Choose **P3: Run application** in Run and Debug. VS Code opens the FastAPI
   app at [http://127.0.0.1:8000/](http://127.0.0.1:8000/); stop it with the
   VS Code Stop button. Five Server/Live Server serves only static files and
   does not start the backend.
7. Sign in as **Bob**, **John**, or **Michael** using the usernames and public
   synthetic passwords in [docs/demo-accounts.md](docs/demo-accounts.md).
   Selecting a card fills only the username; enter its password normally.

These are deliberately public, non-production demo credentials. Anyone who
can read the repository can use them; never use them for real accounts or
production. The repository's GitHub visibility was not verified, so the
credentials are treated as public. See [Local Demo Guide](docs/demo-guide.md)
for role capabilities and [Database Migrations](docs/database-migrations.md)
for migration details.

## Role permissions

| Account | Role | Capability |
|---|---|---|
| `administrator.demo` | CEO Demo (`administrator`) | View all tickets and five CEO-only documents; manage synthetic demo accounts and role assignments. |
| `support.demo` | Support | View and comment only on tickets assigned to this Support account or explicitly designated to it; access five shared documents. Cannot create tickets or change status. |
| `employee.demo` | Employee | Create tickets and view or comment only on tickets they own; access two shared documents. |

The `human_approver` role can review pending synthetic-document access requests
and read minimized security audit events. It receives no general ticket or
document access. Employees, Support, and Administrators can submit an access
request under their database permissions. A request never grants access by
itself: an approver other than the requester must approve the exact eight-hour
grant, then the requester must execute it within ten minutes. The grant expires
after eight hours; the request itself expires after 24 hours. Administrators
retain their existing ticket read scope, and no role can change ticket status.

The sign-in cards fill the username only. Each account still requires its
password and the normal authentication flow. Permissions are loaded from the
database and enforced by backend APIs; the browser cannot set a role. The
`human_approver` role has no featured login card; an Administrator can assign
it to a synthetic account for the limited approval and audit-review workflow.
New accounts created
by an administrator receive a random password shown once in the browser. The
administrator form accepts only synthetic `.demo` account names, derives its
display name and `example.test` email server-side, and does not accept a
display name, password, email, or synthetic-account flag from the browser.

Ticket status changes remain disabled and fail closed in the API for every
role. Ten synthetic documents live in PostgreSQL and are protected by
backend-enforced role grants for listing, search, details, and downloads.
Google Calendar and Drive connections belong to individual P3 users. OAuth
tokens remain server-side and encrypted. The assistant retrieves bounded
chunks only from Docs selected in Company X, and drafts Calendar events for
user confirmation before creating them. Calendar event creation requires the
user to reconnect Google and grant the event scope. Account
creation, role changes, activation changes, authentication, retrieval, and
approval events are audited. The restricted audit view filters minimized
events by correlation ID. Application routes do not edit or delete these rows,
but a database owner or compromised database credential could; retention is
unresolved. Account deletion, password recovery, vector embeddings, and
assistant memory are not implemented; current Google Docs retrieval uses fresh
title and lexical chunk matching rather than a persistent vector index.

See [Authentication and Ticket API](docs/authentication-and-tickets.md),
[Database Migrations](docs/database-migrations.md),
[Google Calendar and Drive setup](docs/google-integrations.md), and the
[Local Demo Guide](docs/demo-guide.md) for role-specific steps and API details.

## Optional local AI assistant

The assistant uses a local Ollama model by default, so prompts and selected
Google Doc excerpts stay on this computer and there are no per-token API
charges. Install Ollama from [ollama.com/download](https://ollama.com/download),
then download the configured model with `ollama pull qwen3.5:9b`. In the ignored
`.env`, set `ASSISTANT_LIVE_ENABLED=true` to enable the local assistant. To let
it answer from Docs explicitly selected in P3, also set
`ASSISTANT_GOOGLE_DOCS_ENABLED=true`; set
`ASSISTANT_GOOGLE_CALENDAR_ENABLED=true` when Calendar context and event
drafting are wanted. Restart the API after changing settings. Event creation
also requires reconnecting Google and approving the owned-calendar event scope;
each proposed event still waits for a confirmation click.

The optional OpenAI provider remains available by setting
`ASSISTANT_PROVIDER=openai` and configuring `OPENAI_API_KEY` in ignored `.env`.
That provider may incur charges and sends prompts plus retrieved excerpts to
OpenAI, so keep it disabled unless that data flow and billing are approved.
Never put provider keys in browser code, `tests/.env.test`, `.env.example`, or
Git. The Documents page uses a server-side Drive chooser; OAuth access tokens
stay on the server. Listing all Drive Docs requires the restricted read-only
`drive.readonly` scope. See the
[Phase 3 assistant and privacy notes](docs/phase3-llm-assistant.md) for the
retrieval boundaries, provider configuration, and limitations.

The assistant has a PostgreSQL-backed atomic fixed-window limit of five turns
per user per UTC-aligned minute, shared across API processes using the same
database. The limit is an abuse control, not a provider-token or spending
ceiling, and fixed-window boundary bursts are possible. The app sends one turn
at a time and does not persist conversations. Retrieval uses PostgreSQL text
search without vectors. Selected Google Docs use on-demand title and lexical
chunk retrieval; P3 does not persist an embeddings index. Calendar reads and
event proposals use the connected primary calendar; event writes require user
confirmation. A conditional assistant tool can only submit an access request
when the user explicitly asks and includes one document UUID; a human must
review it before any permission change. See the
[final report](docs/final-report.md) for the final security review and known
limitations.
