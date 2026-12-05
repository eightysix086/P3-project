# Database Migrations

Alembic manages application schema changes. The API and its health checks do
not create or modify tables at startup. Migration connections are restricted to
local hosts and the `p3_dev` or `p3_test` database.

## Recommended cross-platform local development

Each member runs PostgreSQL 18 locally on loopback port `5433`, applies
`alembic upgrade head` to their local `p3_dev`, then runs the guarded synthetic
account seed. Git does not synchronize database rows. Do not restore a group
member's database backup or connect to `p3_test` for application setup. An
optional Docker Compose workflow uses its separate port `55432` and volume.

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

## Revision `20261029_0003`

The third revision is additive. It:

- replaces Support's broad synthetic-owner ticket grant with assignment-based
  access and adds an explicit per-Support-user designation table;
- grants administrators read access to all tickets while leaving administrator
  ticket comments disabled; employee ownership and status restrictions remain;
- creates ten clearly labeled fictional documents in PostgreSQL with role ACLs:
  five administrator-only, three administrator-and-support, and two for the
  administrator, support, and employee roles;
- adds per-P3-user Google connection storage and per-user Google Drive selection
  records. OAuth token bytes are encrypted by the application before storage;
- adds named role permissions for ticket access and the role-scoped document
  library.

No existing ticket, comment, user, role assignment, or account audit data is
deleted or rewritten. Previously broad Support grants are removed so the new
assignment policy applies immediately. Existing tickets keep their current
assignees; unassigned tickets are not automatically exposed to Support. The
downgrade refuses to remove connected Google accounts or explicit ticket
grants.

## Revision `20261104_0004`

This revision adds `security_audit_events` for minimized retrieval events,
with actor/resource references, correlation IDs, fixed operation/outcome and
reason constraints, and investigation indexes. It is applied to the isolated
`p3_test` database. It has not been applied to `p3_dev` as part of Phase 3.
Its downgrade refuses to drop audit history while any events remain.

## Revision `20261104_0005`

This revision extends the existing audit operation and reason constraints for
assistant request and tool events. It adds no database tables or conversation
storage. It was applied through `tests/migrate-test-db.ps1` to `p3_test` only.
Its downgrade refuses to remove the assistant event categories while those
events are present.

## Revision `20261104_0006`

This additive revision supports the approved, narrowly scoped FR-07/FR-08/FR-09
workflow. It seeds `access_request.create`, `action_approval.review`, and
`audit.read` permissions; creates `access_requests`, `action_approvals`, and
`action_executions`; and adds expiring per-user document grants in
`document_user_grants`. Request parameters are constrained to the single
`grant_temporary_document_access` action and an eight-hour grant. The request's
document UUID intentionally has no foreign key, so submitting a guessed UUID
does not reveal document existence. A reviewer and executor recheck the target
before any grant is created. Approval is bound to the canonical action digest
and expires after ten minutes. Request records expire after 24 hours. Unique
constraints prevent duplicate open requests and repeated execution.

The revision extends audit operation, target, and reason constraints for
approval, authentication, audit review, and the assistant request proposal
tool. It contains no audit read/write payloads, credentials, prompts, or
retrieved contents. Application routes do not provide audit modification or
deletion operations; this is application-level append-only behavior and does
not protect against a database owner or compromised database credentials.
Retention and external tamper evidence remain unresolved. Revision 0006 was
applied by `tests/migrate-test-db.ps1` to `p3_test` only during this work;
`p3_dev` and production were not accessed.

The chosen Starlette signed-cookie session approach does not require a session
table. Password hashes live with user records because this milestone uses
local synthetic passwords rather than an external identity provider. No
pgvector extension, vector column, or RAG schema is added.

## Revision `20261105_0007`

This revision adds `assistant_rate_limit_windows`, which stores per-user
assistant rate-limit state shared by application processes using the same
database. The user ID is the primary key and references `users`; the request
count is constrained to 1–6. Its downgrade refuses to drop the table while
rate-limit records remain.

## Revision `20261113_0008`

This additive revision adds nullable `google_subject` to
`google_drive_selections` and extends the audit operation constraint for the
assistant's Google read tools. It does not delete or rewrite selection rows or
audit events. New file selections are bound to the connected Google identity;
reads require the same identity to remain connected. Older selection rows are
left unbound and are not returned by list/read operations until a safe new
selection is made. The migration does not add credentials, prompts, document
content, or OAuth tokens to the database.

## Revision `20261113_0009`

This additive revision adds `assistant.tool.search_google_docs` to the
security-audit operation constraint. It does not change existing audit rows or
Google selections. Its downgrade refuses to remove the operation key while
search events exist.

## Revision `20261114_0010`

This additive revision expands the minimized security-audit operation
constraint to include Calendar event-draft and confirmed event-creation
records. It changes no audit rows and adds no event or conversation table.
Its downgrade refuses to remove the new keys while Calendar action audit rows
exist.

The repository migration head is now `20261114_0010`. The existing local
`p3_dev` database was inspected at revision `20261105_0007` on 2026-11-13. It
contained four synthetic users, ten documents, no Google connections, and no
Drive selections. Revisions `20261113_0008` and `20261113_0009` were applied
to `p3_dev` additively. Revision `20261114_0010` was then applied to permit the
new Calendar audit keys. No tables, users, documents, tickets, or audit events
were reset. The isolated `p3_test` database remains at `20261105_0007`.

### Latest verification — 2026-11-13

The full test suite was rerun on 2026-11-13, before the Google assistant code
changes and migrations `20261113_0008`–`20261114_0010`, and reported
**142 passed, 0 failed, 3 skipped**.
The skipped tests were in `tests/test_browser_interactions.py` because
Chrome/Edge was not configured. This run does not verify those browser
interactions. It includes five mocked OAuth callback tests covering state
rejection and token storage; no live Google requests were made. It does not
cover the current Google assistant changes.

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
3. Select **P3: Apply database migration** when a development migration is
   needed. It upgrades the configured local database through
   the latest revision. An empty database receives all current revisions; an
   older database receives only missing additive revisions. This follow-up
   applied `20261113_0008`–`0009` to `p3_dev`. If application tables exist
   without an Alembic revision, stop and review the database before applying
   anything.

Revisions `20261113_0008`–`20261114_0010` are already applied to this
workspace's `p3_dev`. For another local checkout, inspect its database before
applying the additive revisions. Do not reset the database; prior Google
selection rows are retained. This workspace does not have pytest or
`tests/.env.test`, so the follow-up RAG and Calendar changes have not had a full
automated test run here. Python compilation, JavaScript parsing, focused
no-network behavior checks, and `git diff --check` passed. No live Calendar
event write was made.

Do not reset or drop an existing database to apply the additive revision.

## Revisions `20261204_0011`–`20261204_0012`

These additive revisions create `assistant_conversations` and
`assistant_messages`, with owner and cascade relationships, bounded titles and
message/source shapes, and indexes for per-user chat lists. They add the
`assistant.chat.*` minimized audit operations and `assistant_chat` target type
while retaining the existing `user` and `access_request` audit target types.
The down migration refuses to discard chat audit events or message history.
Only `p3_test` was migrated while implementing this feature; use the existing
local-development migration task on another developer database only as part of
that developer's normal setup.

## Local-only synthetic users

After the migration is applied, run the seed command in the [Local Demo
Guide](demo-guide.md). It reads the tracked public synthetic account manifest
and inserts missing users with Argon2 password hashes. It never changes
existing passwords, roles, or active states. If an existing account differs
from the approved definition, the command refuses before changing any
account. A prior `approver.demo` user is preserved but not recreated or
featured.

## Revision `20261204_0013`

This additive revision grants administrators `ticket.comment.all` and
`ticket.assign`. It creates `ticket_assignment_audit_events`, which retains
the actor, ticket, previous Support assignee, new Support assignee, and time.
The downgrade refuses to discard assignment history. It was applied to this
workspace's local `p3_dev` and isolated `p3_test` databases at
`127.0.0.1:5433`; it does not change ticket rows or automatically assign
existing tickets. Test migration and suite execution use the guarded scripts
in `tests/`.
