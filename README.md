# P3 Project

P3 is a fictional-company support demo using synthetic users, tickets, and
documents. It has local password login, server-side role permissions,
role-scoped document access, optional Google Calendar/Drive connections,
synthetic demo-account management, and an optional assistant backed by local
Ollama. Assistant provider calls and Google content are disabled by default;
OpenAI is an optional provider that may incur charges. Public registration,
arbitrary file writes, and ticket status changes are not enabled. Calendar
event creation uses an expiring server-side approval for the exact reviewed event. A
narrow human-reviewed workflow can grant temporary access to one synthetic
document.

Employees can draft support or meeting tickets from the assistant and
confirm submission. Administrators approve or reject submitted requests
from **Tickets**. A selected Google Doc can be published to the Company X
library with **Import for CEO**, making the local copy available to the
publisher and administrators. Administrators, Support and Employees can also
draft an internal document in the assistant. For example, enter
“Create a document called Meeting Notes with content: Review on Friday.”
Review the editable title and body, then select **Save document**. The saved
document is visible to its author and Company X administrators. See the [local demo guide](docs/demo-guide.md)
and [Google integration guide](docs/google-integrations.md).

## Recommended setup: local PostgreSQL

Each group member keeps a separate local database. GitHub shares code and the
intentionally public synthetic demo credentials, not database rows. This
workflow uses the same PostgreSQL 18 release and repository migrations on
Windows and macOS. Each database stays local; Git does not synchronize rows.
This avoids machine-specific full database backups and does not require Docker
or WSL. The test database `p3_test` remains separate.

Prerequisites: local PostgreSQL 18, VS Code, Python 3.12, and the Python/Python
Debugger extensions. Follow the [native PostgreSQL setup](#native-postgresql-setup)
below. Each member applies the same schema migrations and synthetic account
seed to their own local `p3_dev` database. Do not copy or restore another
member's database backup; encrypted Google OAuth tokens are tied to the
originating local session secret.

Docker Compose remains an optional alternative. It has a separate PostgreSQL
volume on port `55432`; on Windows, Docker Desktop may require WSL 2. See
[development-foundation.md](docs/development-foundation.md) if the group later
chooses that route. Five Server/Live Server serves static files only; use the
**P3: Run application** profile to start FastAPI. Keep the demo bound to
localhost, use synthetic data, and do not restore another member's database
backup. Member-specific Google OAuth tokens are encrypted with that local
installation's session key and do not transfer correctly.

## Native PostgreSQL setup

Use this setup on Windows or macOS. It keeps the application and database
local, while migrations and the guarded seed process make the schema and demo
accounts consistent across group members.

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
   created empty `p3_dev`, choose **P3: Apply database migration**. For an
   existing database on an older Alembic revision, back it up and apply the
   pending migrations. If it has tables but no revision, review it first.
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
<<<<<<< HEAD
| `administrator.demo` | CEO Demo (`administrator`) | View and comment on all tickets, assign them to active Support users, review submitted requests, read all built-in documents and company Drive imports, and manage synthetic demo accounts. |
=======
| `administrator.demo` | CEO Demo (`administrator`) | View and comment on all tickets; assign or unassign tickets to active Support accounts; manage synthetic demo accounts and role assignments; access all ten documents, including five CEO-only documents. |
>>>>>>> 49954b30b43c33828bbf99ec8a81c7a3efc84448
| `support.demo` | Support | View and comment only on tickets assigned to this Support account or explicitly designated to it; access five shared documents. Cannot create tickets or change status. |
| `employee.demo` | Employee | Create tickets and view or comment only on tickets they own; access two shared documents. |

The `human_approver` role can review pending synthetic-document access requests
and read minimized security audit events. It receives no general ticket or
document access. Employees, Support, and Administrators can submit an access
request under their database permissions. A request never grants access by
itself: an approver other than the requester must approve the exact eight-hour
grant, then the requester must execute it within ten minutes. The grant expires
<<<<<<< HEAD
after eight hours; the request itself expires after 24 hours. No role can
change ticket status.
=======
after eight hours; the request itself expires after 24 hours. Administrators
can read and comment on all tickets and assign them to active Support accounts.
No role can change ticket status.
>>>>>>> 49954b30b43c33828bbf99ec8a81c7a3efc84448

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

Ticket lifecycle status changes remain disabled. The request review
records a separate decision. Signing out revokes the active server-side session. Sessions expire after
eight hours, and upgrading to the new session schema requires signing in again.
Password verification is limited to eight attempts per source and account
name per five-minute window. Ten built-in synthetic documents live in PostgreSQL and are protected by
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
unresolved. Google Docs retrieval uses fresh title and lexical chunk matching.
Account deletion, password recovery, and vector embeddings remain outside the
demo's scope.

See [Authentication and Ticket API](docs/authentication-and-tickets.md),
[Database Migrations](docs/database-migrations.md),
[Google Calendar and Drive setup](docs/google-integrations.md), and the
[Local Demo Guide](docs/demo-guide.md) for role-specific steps and API details.

## Optional local AI assistant

The assistant provider is configured for local Ollama by default, but calls
remain disabled until explicitly enabled. Ollama runs on the developer's host;
download `qwen3.5:9b` there with `ollama pull qwen3.5:9b`. For the native
**P3: Run application** profile, set assistant flags in ignored root `.env`;
for **P3: Start Docker Demo**, set them in ignored `.env.compose`. The Docker
Demo profile runs FastAPI on the host and reaches host Ollama through its
loopback address. In the environment file used by the selected profile, set
`ASSISTANT_LIVE_ENABLED=true` to enable local calls. To let the assistant
answer from Docs explicitly selected in P3, also set
`ASSISTANT_GOOGLE_DOCS_ENABLED=true`; set
`ASSISTANT_GOOGLE_CALENDAR_ENABLED=true` to enable Calendar context. Restart
the corresponding VS Code profile after changing settings. Calendar questions
read the signed-in user's primary calendar for the next 30 days by default.
Today, tomorrow and next week use the browser's time zone. The assistant also
accepts explicit ISO date ranges (up to 93 days). Event creation also
requires reconnecting Google and approving the owned-calendar event scope;
each proposed event still waits for a confirmation click.

The optional OpenAI provider remains available by setting
`ASSISTANT_PROVIDER=openai` and configuring `OPENAI_API_KEY` in ignored
`.env.compose` (Docker Demo) or native `.env` (P3: Run application). That
provider may incur charges and sends the
question plus authorized excerpts to OpenAI. Leave assistant calls disabled
unless the team explicitly approves the data flow and billing. Never put
provider keys in browser code, `tests/.env.test`, example files, or Git. The
Documents page uses a server-side Drive chooser; OAuth access tokens stay on
the server. Listing all Drive Docs requires the restricted read-only
`drive.readonly` scope. See the
[Phase 3 assistant and privacy notes](docs/phase3-llm-assistant.md) for the
retrieval boundaries, provider configuration, and limitations.

The assistant has a PostgreSQL-backed atomic fixed-window limit of five turns
per user per UTC-aligned minute, shared across API processes using the same
database. The limit is an abuse control, not a provider-token or spending
ceiling, and fixed-window boundary bursts are possible. Assistant chats and
visible user/assistant messages are stored in the local PostgreSQL database,
scoped to the signed-in user, and can be deleted from the chat list. Up to four
recent exchanges are supplied as bounded context in follow-up turns; chats are
not shared between accounts. Retrieval uses PostgreSQL text
search without vectors. Selected Google Docs use on-demand title and lexical
chunk retrieval; P3 does not persist an embeddings index. Calendar reads and
event proposals use the connected primary calendar; event writes require user
confirmation. A conditional assistant tool can only submit an access request
when the user explicitly asks and includes one document UUID; a human must
review it before any permission change. See the
[final report](docs/final-report.md) for the final security review and known
limitations.
