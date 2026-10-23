# P3 Local Demonstration Guide

Run the P3 demo from VS Code without Docker or terminal commands. Use synthetic
identities and data only.

## Prerequisites

- VS Code with the Python and Python Debugger extensions.
- A selected Python 3.12 environment with `backend/requirements.txt` installed.
- A running local PostgreSQL service on port `5433`. The VS Code profiles use
  `::1` as the database host and load the local database credentials from the
  ignored `.env`. This guide does not require viewing or changing `.env`.
- The app launcher uses a valid configured session key or generates an
  owner-only local session key.

P3 requires PostgreSQL through `psycopg`; SQLite is not supported. The current
schema does not require the `pgvector` extension.

## Prepare the local database and accounts

1. In VS Code, use **Python: Create Environment** from the Command Palette and
   select Python 3.12. Select the new `.venv` interpreter.
2. Use **Python: Install Requirements** and choose
   `backend/requirements.txt`.
3. Initialize/start the local PostgreSQL service with its graphical manager
   on port `5433`.
4. In **Run and Debug**, choose **P3: Prepare local PostgreSQL**. It creates
   the configured least-privilege role and `p3_dev` database only when absent;
   existing roles and databases are left unchanged. Postgres.app may ask you
   to allow VS Code's local passwordless connection; allow that specific app
   for this server if prompted, and keep the global permission prompt enabled.
5. Choose **P3: Inspect local database**. It reports the public tables and
   current Alembic revision without changing data.
6. Choose **P3: Apply database migration**. An empty database receives both
   revisions. A database at `20261023_0001` receives the additive role-policy
   revision, which preserves existing users, tickets, comments, and passwords.
   If tables exist without an Alembic revision, stop and review that database.
7. Choose **P3: Prepare demo accounts**. It prepares exactly three featured
   synthetic accounts with separate random passwords and Argon2 hashes. Find
   their passwords in the ignored, owner-only
   `p3-demo-credentials.local.json` file. Existing demo passwords are
   preserved. If an older `approver.demo` user exists, it remains in the
   database but is not shown on the sign-in page.

## Start and sign in

1. Choose **P3: Run application** in **Run and Debug**. VS Code opens the
   FastAPI-served page when the server starts; do not use Live Server.
2. If the browser did not open, visit
   [http://127.0.0.1:8000/](http://127.0.0.1:8000/).
3. Select the desired account card. It fills only the account name.
4. Enter the matching password from `p3-demo-credentials.local.json` and
   submit **Sign in**. The normal password authentication flow runs; the
   browser cannot set the account's role.
5. Log out before selecting another account.

## Demonstrate each role

- **Employee (`employee.demo`):** create a ticket with fictional content. The
  employee sees and comments only on tickets they own. The backend derives the
  owner from the signed-in account.
- **Support (`support.demo`):** view and comment on tickets owned by synthetic
  demo accounts, including the employee ticket. The account cannot create
  tickets, manage accounts or roles, or change ticket status. Support access
  excludes tickets whose owner is not marked synthetic.
- **CEO Demo (`administrator.demo`, role `administrator`):** use **Synthetic demo accounts** to
  list accounts, create another `.demo` account, assign one of the four
  approved roles to another synthetic account, and activate/deactivate it.
  Creating an account shows a random password once; save it before leaving the
  page. The administrator has no ticket-content access from this role and
  cannot change their own role or active status. Account changes are recorded
  in the local database audit table.
The `human_approver` role remains in the database role catalog. Its sensitive-
action review feature is not implemented, so it has no featured demo account
or simulated approval controls. Any prior `approver.demo` identity is
preserved, not deleted.

Ticket status changes are disabled for every role and are rejected by the API
without changing ticket data. The browser only hides controls for usability;
the backend independently checks permissions and ticket scope.

The app has no public sign-up, account deletion, password recovery, AI, RAG,
document repository, or audit viewer. Administrator-created passwords are
returned once and are not added to the local seeded-account credentials file.
