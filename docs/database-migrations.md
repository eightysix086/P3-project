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
assignee lookup, and ticket comment ordering. The downgrade removes only the
tables and indexes created by this revision. It does not remove PostgreSQL
extensions.

The design requires a reviewed status and priority allow-list, but the supplied
documents do not name one. The migration initializes and constrains tickets to
`open`; no other state can be written. Priority is nullable, constrained to
remain unset, and omitted from API input.
The API rejects status changes until a transition map is defined. A later
approved workflow will need a new migration to expand the status constraint.

The chosen Starlette signed-cookie session approach does not require a session
table. Password hashes live with user records because this milestone uses
local synthetic passwords rather than an external identity provider. No
pgvector extension, vector column, or RAG schema is added.

## Inspect local state before applying

Create `.env` from `.env.example`, set local-only values, and start Compose.
Inspect the configured development database and the current revision before
applying an initial migration to any existing volume:

```sh
docker compose exec db sh -lc 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "\\dt"'
docker compose exec backend alembic history
docker compose exec backend alembic current
```

If the database is the expected empty local database and it is safe to add the
schema, apply explicitly:

```sh
docker compose exec backend alembic upgrade head
```

Roll back the initial revision with:

```sh
docker compose exec backend alembic downgrade -1
```

This checkout has not applied the migration: Docker and `.env` were unavailable
to confirm that a local database was empty and safe. No volume has been reset
or database modified.

## Local-only synthetic users

After the migration is applied, create accounts interactively:

```sh
docker compose exec backend python -m app.provision_user \
  --identity-subject employee.demo \
  --display-name "Synthetic Employee" \
  --email employee@example.test \
  --role employee
```

The CLI requires `DATABASE_HOST` to be a local host and `POSTGRES_DB` to be
`p3_dev` or `p3_test`. It prompts for a password and confirmation and does not
include credentials in source code or command-line arguments.
