# Authentication and Ticket API

This document describes the local authentication and owner-scoped ticket
implementation. It is limited to synthetic accounts and data; it does not add
document storage, an agent, RAG, or an audit service.

## Authentication choices

- Local synthetic accounts are created only through
  `python -m app.provision_user`; there is no public registration route and no
  password is stored in source files.
- Passwords are hashed with `pwdlib`'s recommended Argon2 implementation. The
  `users.password_hash` column stores the resulting encoded hash.
- Starlette `SessionMiddleware` provides a signed cookie session named
  `p3_session`. The cookie is HttpOnly, SameSite=Lax, and expires after eight
  hours. Roles are loaded from PostgreSQL on every authenticated request; no
  role value from the browser or session cookie is accepted as authority.
- Session cookies are signed, not encrypted; their identity and CSRF fields are
  readable to the browser but cannot be modified without invalidating the
  signature. The cookie is not accessible to JavaScript. The session signing
  key is required in `SESSION_SECRET` and must be a local random value of at
  least 32 characters. Local HTTP uses `SESSION_COOKIE_SECURE=false`; HTTPS
  environments should set it to `true`.
- State-changing login, logout, ticket creation, comments, and status requests
  require the `X-CSRF-Token` header returned by `GET /auth/csrf` or the login
  and current-user responses.
- Logout clears the browser cookie. There is no server-side session table, so
  a copied cookie is not revocable by logout and remains valid until its
  eight-hour expiration. Server-side revocation is an open follow-up decision.

## User and role provisioning

The migration seeds role records with these keys: `employee`, `administrator`,
and `human_approver`. It does not create user accounts or passwords. From the
repository root, after local Compose services are running and the schema has
been applied, run:

```sh
docker compose exec backend python -m app.provision_user \
  --identity-subject employee.demo \
  --display-name "Synthetic Employee" \
  --email employee@example.test \
  --role employee
```

The command prompts twice for the password, requires 12–1024 characters, and
connects only to the local `p3_dev` or `p3_test` database. Use synthetic
identities and credentials only. Repeat with a distinct identity and the
selected role for other local demonstrations. There is no hard-coded account
or password.

## Ticket access rules

- Ticket creation sets `created_by_user_id` and `owner_user_id` to the
  authenticated user. Request fields cannot set a requester, owner, assignee,
  or role.
- Listing, viewing, and commenting are limited to tickets whose
  `owner_user_id` matches the authenticated user. Administrators and human
  approvers do not receive implicit cross-user ticket access.
- Comments use the authenticated user as `author_user_id` and `web` as their
  source. Comment text and ticket text are untrusted plain text.
- New tickets start in `open`. The design does not define a reviewed set of
  status values or a transition map. The database only permits the initial
  `open` state, the UI disables status changes, and `PATCH /tickets/{id}/status`
  returns HTTP 409 without changing data. Priority is constrained to remain
  unset because its allow-list is also undefined.
- Assignment, role-specific ticket permissions, broader administrator access,
  and audit logging are not implemented. Unknown or out-of-scope ticket access
  returns the same 404 response as a missing ticket.

These are deliberately narrow implementation boundaries. The project
documents still leave the full role/permission matrix and status workflow
unresolved; no broader access is inferred from a role name.

## Routes

| Method and route | Behavior |
|---|---|
| `GET /auth/csrf` | Create or return a CSRF token for same-origin state-changing requests. |
| `POST /auth/login` | Authenticate `identity_subject` and password; returns current user and rotated CSRF token. |
| `GET /auth/me` | Return current active user and database-resolved roles. |
| `POST /auth/logout` | Require CSRF validation and clear the local session cookie. |
| `POST /tickets` | Create an `open` ticket owned by the current user. Accepts only `subject` and `description`. |
| `GET /tickets` | List tickets owned by the current user. |
| `GET /tickets/{ticket_id}` | Return an owned ticket and its comments. |
| `POST /tickets/{ticket_id}/comments` | Add a comment as the current user to an owned ticket. |
| `PATCH /tickets/{ticket_id}/status` | Confirm ticket ownership, then fail closed with HTTP 409 because no approved transition map exists. |

Request bodies reject unknown fields. Ticket subject, description, and comment
limits are 200, 10,000, and 5,000 characters respectively. Validation errors
do not echo submitted values. Database access is parameterized and restricted
to local hosts and the `p3_dev` or `p3_test` database names.

## Remaining decisions

- Select and document server-side session revocation and lifetime behavior.
- Approve the full role/permission matrix and ticket scope, including whether
  assignment or any administrator capability grants access.
- Approve the status and priority allow-lists and valid status transitions.
- Decide whether security-relevant events must be audited in this milestone;
  no audit table or writer is included in this implementation.
- Define account recovery, password change, and deactivation workflows.

The session mechanism uses [Starlette SessionMiddleware](https://www.starlette.io/middleware/).
Password hashing uses the maintained [pwdlib](https://pypi.org/project/pwdlib/)
Argon2 integration recommended in the [FastAPI security documentation](https://fastapi.tiangolo.com/tutorial/security/oauth2-jwt/).
