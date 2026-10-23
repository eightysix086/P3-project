# Authentication, Permissions, and Ticket API

This document describes the local synthetic-account demo. Permissions are
resolved by the backend from database role and permission assignments on each
authenticated request. There is no AI, document retrieval, public registration,
or sensitive-action approval workflow.

## Authentication and role resolution

- The developer-only **P3: Prepare demo accounts** Run/Debug profile prepares
  three featured synthetic users. It is not an HTTP endpoint and does not add public
  registration.
- Passwords use `pwdlib`'s recommended Argon2 hashing. The database stores
  only encoded hashes. Seeded passwords live in the ignored, owner-only
  `p3-demo-credentials.local.json` file.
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
| `employee` | Create tickets; read and comment on owned tickets. | Cannot read/comment on another owner's ticket or manage accounts. |
| `support` | Read and comment on tickets owned by synthetic demo accounts. | Cannot create tickets, manage accounts/roles, access tickets owned by non-synthetic accounts, or change status. |
| `administrator` | List/create synthetic demo accounts; assign roles and activate/deactivate other synthetic accounts. | No ticket permissions from this role alone; cannot change its own role or active status. |
| `human_approver` | No general ticket or account permissions. | Sensitive-action review is not implemented; no approval action is simulated. |

The `human_approver` role remains in the database role catalog, but it has no
featured demo account while sensitive-action review is unimplemented. A
previously created `approver.demo` user is preserved and is not shown as a
sign-in card.

The initial role grants are seeded into `permissions` and `role_permissions` by
Alembic revision `20261023_0002`. A user with multiple database roles receives
the union of their explicit grants. The admin API assigns one role to a target
account at a time. Status transitions are disabled for all roles, and there is
no status-change permission.

Every account managed through the admin API must have `users.is_synthetic =
TRUE`. The upgrade marks only the three existing seeded demo identities. New
admin-managed identities must match the synthetic `.demo` naming rule, and the
backend sets their `example.test` email and synthetic flag itself. The admin
API does not delete accounts; deactivation preserves the user and ticket
records. Role and active-state changes are recorded in
`demo_account_audit_events`. The demo does not include an audit viewer.

## Ticket enforcement

- Ticket creation accepts only `subject` and `description`; the backend sets
  creator and owner to the authenticated user.
- Employee listing, detail, and comment queries require the ticket's
  `owner_user_id` to match the authenticated user.
- Support listing, detail, and comment queries additionally require the ticket
  owner to be marked synthetic. Other roles do not receive this access.
- Administrator and Human Approver roles receive no implicit ticket access.
- Ticket and comment text are untrusted plain text and rendered as text.
- New tickets start `open`. The database permits only `open`, and the API
  rejects status-change requests for all roles with HTTP 409 without changing
  ticket data. Priority remains unset.
- Out-of-scope ticket identifiers return the same 404 response as a missing
  ticket.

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
| `PATCH /tickets/{ticket_id}/status` | Reject with HTTP 409 for every role; no state change occurs. |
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
parameterized and restricted to local hosts and the `p3_dev` or `p3_test`
database names. The project still has no password recovery, account deletion,
audit viewer, agent, RAG, or implemented human approval flow.
