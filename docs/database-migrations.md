# Database Migrations

Alembic manages application schema changes. The API and its health checks do
not create or modify tables at startup. Migration connections are restricted to
local hosts and the `p3_dev` or `p3_test` database.

## Revision `20261023_0001`

The initial revision creates:

- `users`, including a local-login `password_hash` field containing only the
  Argon2-encoded hash;
- `roles`, seeded with `employee`, `administrator`, and `human_approver`;
- `permissions`, `user_roles`, and `role_permissions`;
- `tickets`, with requester/owner/optional assignee references;
- `ticket_comments`, with the human author, channel, and correlation ID.

It defines primary and foreign keys, unique constraints, initial-state and
non-empty text checks, and indexes for role lookup, owner ticket listing,
assignee lookup, and ticket comment ordering.

The migration initializes and constrains tickets to `open`; no other state can
be written. Priority is nullable, constrained to remain unset, and omitted from
API input. Ticket status changes remain disabled for all roles.

## Revision `20261023_0002`

The second revision is additive. It:

- adds `users.is_synthetic`, defaulting to false, and marks only the three
  existing seeded demo identities (`employee.demo`, `administrator.demo`, and
  `approver.demo`) synthetic;
- adds the `support` role without changing or removing the existing roles or
  user-role assignments;
- seeds named permissions and their role grants for employees, support, and
  administrators; `human_approver` receives no general ticket or account
  management grants;
- adds `demo_account_audit_events` for synthetic account creation, activation,
  deactivation, and role changes.

The upgrade does not delete, reset, or reassign existing users, tickets, or
comments. The downgrade refuses to proceed if support assignments, additional
synthetic accounts, or account audit events exist, so those records are not
silently discarded.

The chosen Starlette signed-cookie session approach does not require a session
table. Password hashes live with user records because this milestone uses
local synthetic passwords rather than an external identity provider. No
pgvector extension, vector column, or RAG schema is added.

## Inspect and apply from VS Code

P3 requires PostgreSQL; SQLite is not supported. For a no-Docker workflow,
initialize a native local PostgreSQL service on port `5433`, then use the VS
Code profiles in `.vscode/launch.json`. They load the existing ignored `.env`
and connect only to a loopback host and the `p3_dev` or `p3_test` database.

1. Select **P3: Prepare local PostgreSQL** in Run and Debug. This creates the
   configured least-privilege application login and `p3_dev` database only if
   they are absent. Existing roles and databases are preserved; the profile
   stops if the configured role already has elevated privileges or the
   existing database has a different owner.
2. Select **P3: Inspect local database**. It prints the public
   table list and recorded Alembic revision without changing the database.
3. Select **P3: Apply database migration** to upgrade through the latest
   revision. An empty database receives both revisions; a database already at
   `20261023_0001` receives only the additive `20261023_0002` revision. If
   application tables exist without an Alembic revision, stop and review the
   database before applying anything.

Do not reset or drop an existing database to apply the additive revision.

## Local-only synthetic users

After the migration is applied, select **P3: Prepare demo accounts** in Run
and Debug. The action prepares exactly three featured synthetic demo users
and stores password hashes in the database. New random passwords are written
to the ignored, owner-only `p3-demo-credentials.local.json` file. Existing
passwords are preserved; if a featured account exists without its local
credential, setup refuses to reset it. A prior `approver.demo` user and its
credential are preserved but not recreated or featured.
