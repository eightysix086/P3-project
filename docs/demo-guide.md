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
2. Select **P3: Install backend requirements** in Run and Debug. It installs
   `backend/requirements.txt` using the project interpreter without requiring
   a terminal command.
3. Initialize/start the local PostgreSQL service with its graphical manager
   on port `5433`.
4. In **Run and Debug**, choose **P3: Prepare local PostgreSQL**. It creates
   the configured least-privilege role and `p3_dev` database only when absent;
   existing roles and databases are left unchanged. Postgres.app may ask you
   to allow VS Code's local passwordless connection; allow that specific app
   for this server if prompted, and keep the global permission prompt enabled.
5. Choose **P3: Inspect local database**. It reports the public tables and
   current Alembic revision without changing data.
6. Choose **P3: Apply database migration**. An empty database receives all
   three revisions. A database at `20261023_0001` or `20261023_0002` receives
   only the missing additive revisions, preserving existing users, tickets,
   comments, and passwords. If tables exist without an Alembic revision, stop
   and review that database.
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

- **Employee (`employee.demo`):** view and comment only on tickets owned by
  this account. Ticket creation remains available through the existing
  permission-checked API, but the signed-in interface has no manual creation
  control. The employee sees two of the ten synthetic documents.
- **Support (`support.demo`):** view and comment only on tickets assigned to
  this Support database user or explicitly designated to it. An owner being
  synthetic does not grant access by itself. Support sees five synthetic
  documents and cannot create tickets or change ticket status.
- **CEO Demo (`administrator.demo`, role `administrator`):** view every ticket
  and its comments, with ticket comments disabled. The administrator sees all
  ten documents and can manage synthetic accounts through the existing
  administrator-protected account API. Account changes are recorded in the
  local database audit table.

Documents are stored in PostgreSQL and their role grants are enforced on
listing, search, details, and downloads. The five administrator-only documents
are unavailable to Support and Employee; three are shared by Administrator and
Support; two are shared by all three featured roles.
The `human_approver` role remains in the database role catalog. Its sensitive-
action review feature is not implemented, so it has no featured demo account
or simulated approval controls. Any prior `approver.demo` identity is
preserved, not deleted.

Ticket status changes are disabled for every role and are rejected by the API
without changing ticket data. The browser only hides controls for usability;
the backend independently checks permissions and ticket scope.

Google is optional. If local Google credentials are not configured, the
Calendar and Documents pages say so and do not simulate a connection. After
setup, Calendar is read-only and Google Docs can be opened only after the
signed-in P3 user selects them through Picker. See
[Google Calendar and Drive setup](google-integrations.md).

The app has no public sign-up, account deletion, password recovery, AI, RAG,
or audit viewer. Administrator-created passwords are returned once and are
not added to the local seeded-account credentials file.
