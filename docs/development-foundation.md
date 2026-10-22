# P3 Local Development Foundation

The local Compose environment runs PostgreSQL and the FastAPI application.
The API serves the static interface, health checks, synthetic-user
authentication, and owner-scoped ticket operations. It does not run migrations
or create tables at startup.

## Configure and start

1. Copy `.env.example` to `.env` and set a local PostgreSQL password plus a
   random `SESSION_SECRET` of at least 32 characters. For example, generate a
   signing value with `openssl rand -hex 32` and copy it into `.env`.
2. Keep `.env` out of Git. Use `SESSION_COOKIE_SECURE=false` only for the local
   loopback HTTP setup; use HTTPS and set it to `true` in an HTTPS deployment.
3. Start the local services from the repository root:

   ```sh
   docker compose up --build -d
   ```

4. Inspect tables and Alembic state before applying revision `20261023_0001`.
   Apply it explicitly only when the configured local development database is
   confirmed empty and safe. See [Database Migrations](database-migrations.md).
5. Create a synthetic user with `docker compose exec backend python -m
   app.provision_user ...`. The command prompts for a password and connects
   only to local `p3_dev` or `p3_test`.
6. Open `http://127.0.0.1:8000/`. The page calls the same-origin API and does
   not store passwords or session tokens in local storage.

The API and database ports bind to `127.0.0.1`. Compose sets the backend
database host to `db` and its port to `5432`. Both runtime and migration
connections reject non-local hosts and database names other than `p3_dev` and
`p3_test`.

## Current application boundary

Health checks, login/logout/current-user, ticket creation/list/detail/comments,
and the local interface are implemented. Ticket access is restricted to the
authenticated owner; role names do not widen access. Status starts at `open`,
but the supplied design does not define a transition map, so status changes
fail closed. Password reset, account management APIs, assignment, audit,
document storage, agent/RAG, and baseline mode are not implemented.

`/health/live` confirms the API process responds. `/health/ready` runs only a
`SELECT 1` connectivity check and returns a generic HTTP 503 if PostgreSQL is
unavailable. Neither endpoint creates or checks application tables.

## Source and prototype boundaries

The interface retains the prototype's dashboard styling and uses text-safe DOM
rendering for ticket subjects, descriptions, and comments. The previous merge
markers in `index.html` have been removed as part of connecting the page.
Synthetic account and ticket data only; no real company data is loaded.
