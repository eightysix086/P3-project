# P3 Local Demonstration Guide

Run the P3 demo locally with synthetic identities and data only. Each project member has a separate database; GitHub does not synchronize database rows.

## Recommended: Native PostgreSQL setup

- VS Code with the Python and Python Debugger extensions.
- Python 3.12 and `backend/requirements.txt` installed in `.venv`.
- A local PostgreSQL 18 service listening on `127.0.0.1:5433`, with a least-
  privilege application role and local `p3_dev` database.
- An ignored local `.env` configured from `.env.example`. Keep its database
  password and session key private.

P3 requires PostgreSQL through `psycopg`; SQLite is not supported. The schema
does not require `pgvector`.

## Prepare the local database and accounts

1. Clone the repository and open it in VS Code.
2. Create and select a Python 3.12 `.venv` using **Python: Create Environment**.
   Select **P3: Install backend requirements**, or from `backend` run
   `..\.venv\Scripts\python.exe -m pip install -r requirements.txt` on
   Windows (`../.venv/bin/python -m pip install -r requirements.txt` on
   macOS/Linux).
3. Start local PostgreSQL on port `5433`. Create a least-privilege app role and
   an empty database named `p3_dev` owned by that role. Copy `.env.example` to
   `.env` and set that role's credentials, `POSTGRES_DB=p3_dev`,
   `DATABASE_HOST=127.0.0.1`, `DATABASE_PORT=5433`, and a random local
   `SESSION_SECRET` of at least 32 characters. Never commit `.env`. If either
   role or database already exists, inspect it and preserve its data.
4. In VS Code Run and Debug, choose **P3: Inspect local database**. For a new
   empty database, choose **P3: Apply database migration**. For an existing
   database with an older Alembic revision, back it up and apply the pending
   migrations. If tables exist without an Alembic revision, review the
   database before migrating.
5. From `backend`, run this command on Windows:
   `..\.venv\Scripts\python.exe -m app.seed_demo_accounts --target p3_dev --env-file ..\.env`
   On macOS/Linux use:
   `../.venv/bin/python -m app.seed_demo_accounts --target p3_dev --env-file ../.env`
   It inserts only missing approved accounts. Matching accounts are left
   alone; password, role, active-state, or identity mismatches cause a safe
   stop. It refuses `p3_test`, remote hosts, privileged roles, and any target
   other than `p3_dev` at port `5433`.

## Start and sign in

1. Choose **P3: Run application** in **Run and Debug**. VS Code opens the
   FastAPI-served page when the server starts; do not use Live Server.
2. If the browser did not open, visit
   [http://127.0.0.1:8000/](http://127.0.0.1:8000/).
3. Select Bob, John, or Michael. The card fills only the username.
4. Enter the public synthetic demo password from
   [demo-accounts.md](demo-accounts.md) and submit **Sign in**. The normal
   password authentication flow runs; the browser cannot set the account role.
5. Log out before selecting another account.

## Demonstrate each role

- **Employee John (`employee.demo`):** open **Tickets**, enter a short subject
  and issue description, then select **Create ticket**. The ticket is owned by
  John and appears in his list; he can open it and add comments. Employees can
  see and comment only on tickets they own. The employee sees two of the ten
  synthetic documents.
- **Support (`support.demo`):** view and comment only on tickets assigned to
  this Support database user or explicitly designated to it. An owner being
  synthetic does not grant access by itself. Support sees five synthetic
  documents and cannot create tickets or change ticket status.
- **Bob (CEO Demo, `administrator.demo`, role `administrator`):** view every ticket
  and comment on any ticket, assign or unassign tickets to active Support
  accounts, and view all ten documents. Bob can also manage synthetic accounts
  through the existing administrator-protected account API. Account and ticket
  assignment changes are recorded in local audit tables.

Ticket status changes are disabled for every role. In an empty local database,
the ticket list starts empty; John can create the first ticket. Bob can select
the ticket, choose Michael (or another active Support account) in **Assigned
Support user**, and save. Michael can then see and comment on that ticket.
These role restrictions are enforced by the backend, not just by the page
controls.

### Submit and review a request from the assistant

1. As John, ask “Create a meeting ticket about onboarding on Tuesday at 10” or
   “Create a support ticket for the broken projector.”
2. Edit the ticket subject and details if needed, then select **Submit ticket**.
   The ticket appears in **Tickets** as **Pending review**.
3. As Bob, open that ticket and select **Approve request** or **Reject request**.
   John can see the decision. Michael can see the ticket after it is assigned
   or designated to him.

This decision is separate from the ticket's support status. To book on the
connected Google Calendar, ask “Create a meeting on 7 December at 15–16.”
Check the date and time in the draft and select **Confirm and add to Google
Calendar**. After Google confirms creation, the assistant shows the event
and links to its month in the Company X Calendar.

Documents are stored in PostgreSQL and their role grants are enforced on
listing, search, details, and downloads. The five administrator-only documents
are unavailable to Support and Employee; three are shared by Administrator and
Support; two are shared by all three featured roles.
The `human_approver` role has no featured login card, but an Administrator can
assign it to a synthetic account for the limited document-access review and
audit-reading functions. Employees, Support, and Administrators with the
database grant may submit requests for temporary access to a document by UUID.
A request does not grant access. A Human Approver or Administrator reviews the
request; only the requester can execute the approved eight-hour grant within
the ten-minute approval window. The access request expires after 24 hours.
Any prior `approver.demo` identity is preserved, not deleted.

Ticket status changes are disabled for every role and are rejected by the API
without changing ticket data. The browser only hides controls for usability;
the backend independently checks permissions and ticket scope.

Google is optional. If local Google credentials are not configured, the
Calendar and Documents pages say so and do not simulate a connection. After
setup, Calendar access is scoped to that P3 user's connected Google account.
Events are created only after you review and confirm a draft; reconnect Google
to grant event creation access. OAuth tokens remain server-side and encrypted.
The Documents page uses a server-side Drive chooser; only Docs selected in
Company X enter assistant retrieval.
Previously selected files are read only when bound to the same currently
connected Google identity. See
[Google Calendar and Drive setup](google-integrations.md).

The app has no public sign-up, account deletion, password recovery, or vector
embeddings. Assistant chat history is stored locally per Company X account.
Live provider calls are disabled by default. Private Google Docs and Calendar
content are separately excluded from the provider until documented and
approved. Authorized reviewers can inspect
minimized security events by correlation ID; account change audit records
remain in their existing table. Administrator-created passwords are returned
once and are not added to the local seeded-account credentials file.


