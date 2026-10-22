# P3 Local Demonstration Guide

This walkthrough demonstrates the implemented local login and ticket flows
with synthetic identities. The Docker Compose database is local only. No real
company data or production credentials are used.

## 1. Configure local services

From the repository root:

```sh
cp .env.example .env
```

Edit `.env` and replace `POSTGRES_PASSWORD` with a local-only password and
`SESSION_SECRET` with the output of `openssl rand -hex 32`. Keep `.env`
uncommitted. Keep `SESSION_COOKIE_SECURE=false` for loopback HTTP.

Start the local services:

```sh
docker compose up --build -d
docker compose ps
```

The app and PostgreSQL ports bind to `127.0.0.1`. Check service health:

```sh
curl -i http://127.0.0.1:8000/health/live
curl -i http://127.0.0.1:8000/health/ready
```

Liveness returns HTTP 200 when FastAPI is responding. Readiness returns HTTP
200 after PostgreSQL answers `SELECT 1`, or HTTP 503 with a generic database
message. These checks do not apply migrations.

## 2. Inspect and apply the schema

Do not reset the database volume. Inspect the local table list and migration
state first:

```sh
docker compose exec db sh -lc 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "\\dt"'
docker compose exec backend alembic history
docker compose exec backend alembic current
```

If this is an empty, safe local development database, apply revision
`20261023_0001` explicitly:

```sh
docker compose exec backend alembic upgrade head
```

The migration creates users, roles, permissions, user/role links,
role/permission links, tickets, and ticket comments. It seeds the role names
but creates no user accounts. The migration has not been applied in the current
workspace because Docker and `.env` were unavailable to confirm a safe local
database state.

## 3. Create synthetic accounts

Create one employee account. The command prompts for a password and does not
take it as an argument:

```sh
docker compose exec backend python -m app.provision_user \
  --identity-subject employee.demo \
  --display-name "Synthetic Employee" \
  --email employee@example.test \
  --role employee
```

Create a second synthetic employee with a distinct identity for the
owner-scope demonstration:

```sh
docker compose exec backend python -m app.provision_user \
  --identity-subject employee.other \
  --display-name "Synthetic Colleague" \
  --email colleague@example.test \
  --role employee
```

Use synthetic names, `.test` emails, and local-only passwords. There are no
default credentials. Passwords are stored only as Argon2 hashes.

## 4. Sign in and use tickets

1. Open [http://127.0.0.1:8000/](http://127.0.0.1:8000/) and sign in as
   `employee.demo` with the password entered during provisioning.
2. Create a synthetic ticket with a subject and description. The server uses
   the authenticated account as both creator and owner; request data cannot
   set a user or role.
3. Select the created ticket to view its text and add a comment. Ticket text
   and comments are inserted as text nodes, not HTML.
4. Log out, then sign in as `employee.other`. The second account sees only its
   own ticket list. If you copy the first ticket's UUID from the browser's
   Network panel and request `GET /tickets/<uuid>` while signed in as the
   second user, the API returns 404 without returning the ticket contents.

The session cookie is HttpOnly and SameSite=Lax. State-changing requests use a
CSRF token returned by the API. The frontend keeps that token in memory and
does not use browser local storage for credentials or tokens.

## 5. Status-change and audit limits

New tickets start in `open`. The design does not define an approved set of
status transitions or priority values. The status control is disabled, and
`PATCH /tickets/{ticket_id}/status` returns HTTP 409 without changing data.
The API returns 404 for tickets outside the current user's owner scope.

No audit writer or audit table is included in this milestone, so the demo has
no persisted audit outcome to show. This implementation has not undergone
the proposed attack campaign or a baseline-versus-secured retest. Do not present
the absence of an observed bypass as a security test result.

## 6. Stop the services

```sh
docker compose down
```

This keeps the named PostgreSQL volume. Do not use `docker compose down -v`
for this walkthrough.
