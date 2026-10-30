# P3 Project

P3 is a fictional-company support demo using synthetic users, tickets, and
documents. It has local password login, server-side role permissions,
role-scoped document access, an optional read-only Google Calendar/Drive
connection, and synthetic demo-account management. It does not implement AI,
public registration, calendar/file writes, or sensitive-action approvals.

## Local setup in VS Code

The application requires PostgreSQL. Its data layer uses `psycopg`, and the
migrations use PostgreSQL types. SQLite is not supported. The current schema
does not require `pgvector`. A native local PostgreSQL server allows the app to
run without Docker.

The Run and Debug profiles load the existing ignored `.env` without printing
its contents or changing it. They use a native local PostgreSQL server on port
5433; API connections use IPv6 loopback `::1`, leaving the common port 5432
alone. The app uses a valid configured session key or creates a random,
ignored, owner-only `p3-session-secret.local` file.

1. In VS Code, install the Python and Python Debugger extensions. Use the
   Command Palette's **Python: Create Environment** action to create `.venv`
   with Python 3.12, then select that interpreter. In Run and Debug, select
   **P3: Install backend requirements** to install `backend/requirements.txt`
   without typing a terminal command.
2. Install and initialize a local PostgreSQL server using its graphical app.
   Set its port to `5433`; on this workstation Postgres.app is installed and
   the PostgreSQL 16 server is initialized on that port. Keep the server local
   and use synthetic data only.
3. Open **Run and Debug** and select **P3: Prepare local PostgreSQL**. This
   creates the configured least-privilege application role and `p3_dev` only
   when absent. It leaves existing roles and databases unchanged and stops if
   an existing `p3_dev` database has a different owner. Postgres.app may ask
   you to allow VS Code to connect without a password; approve that specific
   app for this local server if prompted. Keep Postgres.app's permission
   prompts enabled.
4. Select **P3: Inspect local database**. If the database is empty, select
   **P3: Apply database migration**. It applies the initial schema or the
   additive role, document, and Google integration revisions. If tables exist
   without an Alembic revision, stop and review the database.
5. Select **P3: Prepare demo accounts**. It prepares exactly three featured
   synthetic accounts. New passwords are random, unique, owner-only, and saved
   in the ignored `p3-demo-credentials.local.json` file. Existing passwords
   are preserved. A prior `approver.demo` user and credential, if present, are
   preserved but are not featured on the sign-in page.
6. Select **P3: Run application**. VS Code opens the FastAPI-served app at
   [http://127.0.0.1:8000/](http://127.0.0.1:8000/) when the server is ready.
   Stop the app with VS Code's Stop button; do not use Live Server for sign-in.

## Role permissions

| Account | Role | Capability |
|---|---|---|
| `administrator.demo` | CEO Demo (`administrator`) | View all tickets and five CEO-only documents; manage synthetic demo accounts and role assignments. |
| `support.demo` | Support | View and comment only on tickets assigned to this Support account or explicitly designated to it; access five shared documents. Cannot create tickets or change status. |
| `employee.demo` | Employee | Create tickets and view or comment only on tickets they own; access two shared documents. |

The sign-in cards fill the username only. Each account still requires its
password and the normal authentication flow. Permissions are loaded from the
database and enforced by backend APIs; the browser cannot set a role. The
`human_approver` role remains in the project catalog, but has no featured demo
account while sensitive-action review is unimplemented. New accounts created
by an administrator receive a random password shown once in the browser. The
administrator form accepts only synthetic `.demo` account names, derives its
display name and `example.test` email server-side, and does not accept a
display name, password, email, or synthetic-account flag from the browser.

Ticket status changes remain disabled and fail closed in the API for every
role. Ten synthetic documents live in PostgreSQL and are protected by
backend-enforced role grants for listing, search, details, and downloads.
Google Calendar is read-only. Google Docs can be selected with Picker and
viewed as plain text; selected files are scoped to the signed-in P3 user.
Google remains optional until local credentials are configured. Account
creation, role changes, and activation changes produce local account audit
records. There is no audit viewer, account deletion, password recovery, AI,
RAG, or human approval workflow.

See [Authentication and Ticket API](docs/authentication-and-tickets.md),
[Database Migrations](docs/database-migrations.md),
[Google Calendar and Drive setup](docs/google-integrations.md), and the
[Local Demo Guide](docs/demo-guide.md) for role-specific steps and API details.
