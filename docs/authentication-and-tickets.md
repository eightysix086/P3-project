# Authentication, Permissions, and Ticket API

This document describes the local synthetic-account demo. Permissions are
resolved by the backend from database role and permission assignments on each
authenticated request. The optional stateless assistant, restricted document
access approval, and minimized audit review are described here alongside the
existing authentication and ticket boundaries. There is no public registration.

## Authentication and role resolution

- The developer-only `app.seed_demo_accounts` command prepares three featured
  synthetic users. It is not an HTTP endpoint and does not add public
  registration.
- Passwords use `pwdlib`'s recommended Argon2 hashing. The database stores
  only encoded hashes. The three synthetic demo passwords are intentionally
  public in [demo-accounts.md](demo-accounts.md); they are not production
  credentials. Seeding inserts missing accounts and refuses to overwrite a
  mismatched existing password or role.
- The app uses a signed HttpOnly `p3_session` cookie, SameSite=Lax, with an
  eight-hour lifetime. Roles and permission grants are reloaded from PostgreSQL
  for each request; the browser and cookie do not supply authoritative roles.
- State-changing requests require the `X-CSRF-Token` returned by the CSRF,
  login, or current-user endpoints.
- Administrator-created account passwords are randomly generated, hashed, and
  returned once to the authenticated administrator with `Cache-Control:
  no-store`. The browser cannot submit a password hash or synthetic-account
  flag. If the one-time password is lost, the demo has no password-reset flow.

## Approved demo role policy

| Role | Database permission grants | Explicit exclusions |
|---|---|---|
| `employee` | Create tickets; read and comment on owned tickets; access employee-shared documents. | Cannot read/comment on another owner's ticket or manage accounts. |
| `support` | Read and comment only on tickets assigned to the authenticated Support user or explicitly designated to that user; access Support-shared documents. | Cannot create tickets, manage accounts/roles, access unassigned tickets, or change status. |
| `administrator` | Read and comment on all tickets; assign tickets to active Support accounts; access all ten role-scoped documents; list/create synthetic demo accounts; assign roles and activate/deactivate other synthetic accounts. | Cannot change ticket status or its own role/active status. |
| `human_approver` | Review pending temporary document-access requests; read minimized security audit events. | No general ticket or account permissions; cannot approve own request; cannot execute a request on another user's behalf. |

The `human_approver` role remains in the database role catalog but has no
featured sign-in card. An Administrator may assign it to a synthetic account.
A previously created `approver.demo` user is preserved and is not shown as a
sign-in card.

The initial role grants are seeded into `permissions` and `role_permissions` by
Alembic revisions `20261023_0002` and `20261029_0003`. A user with multiple
database roles receives the union of their explicit grants. The admin API
assigns one role to a target account at a time. Status transitions are disabled
for all roles, and there is no status-change permission.

Every account managed through the admin API must have `users.is_synthetic =
TRUE`. The upgrade marks only the three existing seeded demo identities. New
admin-managed identities must match the synthetic `.demo` naming rule, and the
backend sets their `example.test` email and synthetic flag itself. The admin
API does not delete accounts; deactivation preserves the user and ticket
records. Role and active-state changes are recorded in
`demo_account_audit_events`. Security events are available through the
permission-gated `/admin/audit/events` endpoint and frontend audit view; account
administration history remains in its existing table and is not merged into
that endpoint.

## Ticket enforcement

- Ticket creation accepts only `subject` and `description`; the backend sets
  creator and owner to the authenticated user.
- Employee listing, detail, and comment queries require the ticket's
  `owner_user_id` to match the authenticated user.
- Support listing, detail, and comment queries require `assignee_user_id` to
  equal the authenticated support user's database ID, or a matching row in
  `ticket_support_user_grants`. A username, browser-supplied role, or ticket
  owner being synthetic does not grant Support access.
- Administrators receive `ticket.read.all` and can view every ticket and its
  comments; `ticket.comment.all` allows them to comment on any ticket. The
  separate `ticket.assign` permission lets them assign a ticket to an active
  account with the Support role. Human Approver receives no general ticket
  access.
- `GET /tickets/assignable-support-users` returns active Support account IDs
  and display names to administrators only. `PUT /tickets/{ticket_id}/assignment`
  accepts only `support_user_id` (or `null` to unassign), requires CSRF and the
  `ticket.assign` permission, and validates the target's active Support role
  in the database. Assignment changes and prior/new assignees are recorded in
  `ticket_assignment_audit_events`. Reassignment clears previous explicit
  Support designations so they do not retain ticket access. Status changes
  remain disabled.
- Ticket and comment text are untrusted plain text and rendered as text.
- The web shell and static assets send a restrictive Content Security Policy,
  deny framing, disable MIME sniffing, and use a no-referrer policy.
- New tickets start `open`. The database permits only `open`, and the API
  rejects status-change requests for all roles with HTTP 409 without changing
  ticket data. Priority remains unset.
- Out-of-scope ticket identifiers return the same 404 response as a missing
  ticket.

## Documents and Google connections

- Ten synthetic documents are stored in PostgreSQL, outside the public static
  frontend directory. `document_role_grants` maps documents to database roles;
  list, search, detail, and download routes apply the same server-side ACL.
- The ten documents are grouped as five administrator-only, three shared by
  administrator and support, and two shared by administrator, support, and
  employee. The Human Approver role receives no document grant.
- Google connections are stored by authenticated `users.user_id`. The backend
  encrypts server-flow OAuth access/refresh tokens with AES-GCM using a key
  derived from the local session secret. No Google OAuth token is exposed to
  browser JavaScript. The Documents chooser lists Google Docs through the
  server-side read-only Drive scope; only selected Docs are bound to P3.
- Calendar reads the user's primary calendar with the narrow
  `calendar.events.owned.readonly` scope. Drive selections are stored per P3
  user and bound to the Google `sub` that selected the file. List and detail
  reads require the same Google identity to remain connected and recheck access
  through that user's server-side token before exporting plain text. The app
  does not create, edit, share, or delete Google events or files.
- OAuth state is validated against the signed session and is time-limited. If
  Google credentials are absent, the UI reports that Google is not configured.

## Routes

| Method and route | Behavior |
|---|---|
| `GET /auth/csrf` | Create or return the CSRF token for same-origin state changes. |
| `POST /auth/login` | Authenticate identity and password; return the current user, role permissions, and rotated CSRF token. |
| `GET /auth/me` | Return current active user and database-resolved roles/permissions. |
| `POST /auth/logout` | Validate CSRF and clear the local session cookie. |
| `POST /tickets` | Require `ticket.create.own`; create an `open` ticket owned by the current user. |
| `GET /tickets` | Require own-read or support-read permission; list only in-scope tickets. |
| `GET /tickets/{ticket_id}` | Require read permission and enforce the matching owner/synthetic scope. |
| `POST /tickets/{ticket_id}/comments` | Require comment permission and enforce the matching owner/synthetic scope. |
| `GET /tickets/assignable-support-users` | Require `ticket.assign`; return only active Support identities. |
| `PUT /tickets/{ticket_id}/assignment` | Require `ticket.assign` and CSRF; assign to an active Support account or unassign; record the change. |
| `PATCH /tickets/{ticket_id}/status` | Reject with HTTP 409 for every role; no state change occurs. |
| `GET /documents?q=...` | List/search only documents granted to the authenticated user's database roles. |
| `GET /documents/{document_id}` | Return a document only when its role ACL allows access. |
| `GET /documents/{document_id}/download` | Download only a document allowed by the same role ACL. |
| `GET /google/status` | Report optional Google setup and the current user's connection state. |
| `GET /google/oauth/start` and `/google/oauth/callback` | Start and validate the signed-session OAuth flow. |
| `POST /google/disconnect` | Revoke the current P3 user's Google grant when possible, then remove that user's tokens and selected file references. |
| `GET /google/calendar/events` | Read events from the connected user's primary Google Calendar. |
| `POST /google/picker-token` | Legacy route; after CSRF and document-permission checks it returns 503 and never returns a token. |
| `GET/POST /google/drive/files` | List identity-bound selections or server-verify a submitted file ID. The UI selection flow is currently disabled. |
| `GET /google/drive/files/{file_id}` | Return plain text only for a file selected by this P3 user under the currently connected Google identity. |
| `GET /admin/accounts` | Require `demo_accounts.read`; list synthetic accounts only. |
| `POST /admin/accounts` | Require `demo_accounts.create`; create one synthetic account with an approved role and a generated one-time password. |
| `PUT /admin/accounts/{user_id}/role` | Require `demo_accounts.assign_role`; replace the role of another synthetic account and audit the change. |
| `PATCH /admin/accounts/{user_id}/active` | Require `demo_accounts.set_active`; activate/deactivate another synthetic account and audit the change. |

Admin API bodies reject unknown fields. Account creation accepts only a
synthetic `.demo` account name and approved role. The backend derives a
synthetic display name and `example.test` email; it never accepts an account
ID, display name, email, active flag, or password from the browser. Role
assignment accepts a single role key; the acting administrator's own role and
active status cannot be changed through these routes.

Validation errors do not echo submitted values. Database access is
parameterized and migrations are restricted to local P3 databases. The project
has no password recovery, account deletion, semantic/vector RAG, persistent
assistant memory, or ticket status transitions. See [Google Calendar and
Drive setup](google-integrations.md) for OAuth configuration and the current
Picker limitation.

