# P3 Local Development Foundation

The VS Code Run and Debug profiles start the FastAPI application, inspect and
migrate the local database, and prepare the synthetic demo accounts. The app
serves the static interface and implements local authentication, database-
resolved role permissions, scoped ticket operations, and synthetic-account
administration. It does not migrate or create tables at app startup.

## Database requirement

PostgreSQL is required by the application data layer and current migration.
The code uses `psycopg`, and the migration defines PostgreSQL UUID columns; do
not substitute SQLite. The current schema does not require installing
`pgvector`. A native local PostgreSQL service provides a no-Docker setup while
preserving the required database technology.

The VS Code profiles load the existing ignored `.env`, set the database host
to IPv4 loopback `127.0.0.1`, and use port `5433` to avoid the common port 5432. The
**P3: Prepare local PostgreSQL** profile creates the configured least-privilege
application role and `p3_dev` database only when they are absent. Existing
roles and databases are preserved. The app launcher uses a valid configured
`SESSION_SECRET` or creates an ignored, owner-only local session-key file; it
does not change `.env`. The workspace should use Python 3.12 and the packages
in `backend/requirements.txt`.

## VS Code workflow

1. Install the Python and Python Debugger extensions. Create a `.venv` with
   Python 3.12 using the VS Code Command Palette, select it, and use **Python:
   Install Requirements** for `backend/requirements.txt`.
2. Start the local PostgreSQL service from its graphical manager on port 5433.
   Postgres.app may ask you to allow VS Code's local connection without a
   password; approve VS Code for this local server if prompted. Do not disable
   the permission prompt globally.
3. Choose **P3: Prepare local PostgreSQL**, then **P3: Inspect local database**
   in **Run and Debug**. Database preparation creates only missing local
   objects; inspection reads the public table list and Alembic revision.
4. If the expected local database is empty, choose **P3: Apply database
   migration**. Review any existing tables before applying an initial
   migration to an existing database.
5. Run the documented seed command in the [Local Demo Guide](demo-guide.md).
   It uses the tracked public synthetic credentials and only inserts missing
   accounts. Existing passwords are never overwritten. Existing
   `approver.demo` data is left intact but is not featured.
6. Choose **P3: Run application**. VS Code opens the FastAPI page at
   `http://127.0.0.1:8000/`; Live Server is not the application entry point.

The app and database are loopback-only. Runtime and migration connections
reject non-local hosts and database names other than `p3_dev` or `p3_test`.
`.env` is read by VS Code, is not part of this workflow's source changes, and
must remain uncommitted.

## Current application boundary

Health checks, login/logout/current-user, ticket creation/list/detail/comments,
and the local interface are implemented. The backend resolves permissions
from the authenticated database user and enforces ticket scope on every ticket
API. Employees may access only tickets they own. Support may read and comment
only on tickets assigned to their authenticated account or explicitly
designated to it. Administrators may view all tickets; ticket comments remain
disabled for administrators. Ticket status changes remain disabled for every
role. Account role/active changes are audited.

The app stores ten synthetic documents in PostgreSQL and checks role grants
for listing, search, details, and downloads. Google Calendar and Drive
connections are per P3 user; Drive access is limited to user-selected Google
Docs. The local assistant uses Ollama, retrieves bounded chunks from selected
Docs on demand, and can draft Calendar events. A Calendar event is created
only after the user confirms it; Google must grant the event scope. There is
no account deletion, password recovery, or assistant memory.

`/health/live` confirms that the API process responds. `/health/ready` runs
only a `SELECT 1` connectivity check and returns a generic HTTP 503 if
PostgreSQL is unavailable. Neither endpoint creates or checks application
tables.

The interface uses text-safe DOM rendering for ticket subjects, descriptions,
comments, and account details. Sign-in cards fill only an account name; the
user still completes password login. Seeded synthetic passwords remain outside
source control. A newly created account's generated password is returned once
to the authenticated administrator and is never stored in frontend source.

