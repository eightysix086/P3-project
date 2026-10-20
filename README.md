# P3-project

P3 is a fictional-company support-ticket system planned for authorized document retrieval and controlled actions in later phases. The current API is a local FastAPI/PostgreSQL connectivity foundation. The HTML/CSS prototype remains static and is not connected to the API.

## Local setup and startup

Requirements: Docker with the Compose plugin.

1. Create a local environment file from the placeholder template:

   ```sh
   cp .env.example .env
   ```

2. Replace `POSTGRES_PASSWORD` in `.env` with a local-only password. `.env` is ignored by Git; do not add it to version control or use production credentials.
3. Build and start the local services from the repository root:

   ```sh
   docker compose up --build -d
   ```

Compose starts PostgreSQL, waits for its health check, then starts the API. Both published ports bind to `127.0.0.1`: the API uses port `8000`, and PostgreSQL uses the host port in `DATABASE_PORT` (default `5432`). Inside Compose, the backend connects to host `db` on PostgreSQL's container port `5432`. Compose passes the same `POSTGRES_DB`, `POSTGRES_USER`, and `POSTGRES_PASSWORD` values to the database and backend. A backend process run directly on the host must be given the values from `.env`, including `DATABASE_HOST=127.0.0.1` and `DATABASE_PORT`.

## Database migrations

Alembic is configured in `backend/`, but there is currently no application schema revision. The requirements and architecture documents still require approval before schema migrations are created. The API does not run Alembic at startup or create tables when connecting to PostgreSQL.

Inspect the migration setup and current database revision with:

```sh
docker compose exec backend alembic history
docker compose exec backend alembic heads
docker compose exec backend alembic current
```

Once an approved migration revision has been added, apply it explicitly:

```sh
docker compose exec backend alembic upgrade head
```

Roll back one revision or return to the base revision with:

```sh
docker compose exec backend alembic downgrade -1
docker compose exec backend alembic downgrade base
```

There is no schema migration to apply or roll back yet. The Alembic configuration restricts migration connections to local hosts and the `p3_dev` or `p3_test` database.

## Document repository status

Document storage is not implemented in this checkout. There are no document upload, list, view, update, or archive API routes, no authentication or role model, no document schema migration, and no connected Documents view. The current local commands only start the health-check foundation; there is no document upload or access workflow to use locally. Keep any future test documents synthetic and out of the public HTML/CSS directory. The requirements remain Draft and the architecture remains Proposed; the file-storage method, upload limits, and role/ACL rules must be approved before implementation. See [Database Migrations](docs/database-migrations.md) for the open schema decisions.

## Agent capability status

No agent endpoint or ticket tools are implemented. Authentication, ticket APIs, and the document repository are also absent, so there is no server-derived user context or existing permission-checked tool contract for an agent to use. The architecture does not select an LLM provider; provider selection and integration remain open. No LLM provider key is needed for the current health-check foundation. Any later provider integration must keep its credentials server-side and must be approved with the authentication, ticket, and tool design before use.

## RAG status

Document ingestion and retrieval are not implemented. There is no document repository, authentication or policy service, agent, application schema, pgvector migration, or audit writer in this checkout. The architecture's proposed retrieval flow is to derive the user from the validated server session, resolve that user's document scope, apply document ACL and active-version filters before chunk text leaves the repository, then pass only authorized, bounded chunks to the agent as untrusted data. This is a design proposal, not working behavior; no prompt text is treated as an authorization control.

No embedding provider or model, vector dimension, distance metric, index, chunking policy, or retrieval size limit is selected. There is no embedding credential configuration or local ingestion command. These decisions, along with the document lifecycle and ACL rules, must be approved before RAG implementation; see [Database Migrations](docs/database-migrations.md). Only synthetic documents may be used, and they must stay outside the public HTML/CSS directory and `sources/`.

## Vulnerable baseline status

There is no vulnerable baseline profile or enable command. The current backend has no authenticated, permission-checked ticket, document, or agent behavior to compare against, so intentionally omitting controls now would only create an unsafe standalone service. The normal application has not been weakened. See [Security Baseline](docs/security-baseline.md) for the blocker and a proposed isolated design.

## Health checks

```sh
curl -i http://127.0.0.1:8000/health/live
curl -i http://127.0.0.1:8000/health/ready
```

`/health/live` reports that the API process is running. `/health/ready` runs a `SELECT 1` connectivity check and returns HTTP 200 when PostgreSQL is reachable or HTTP 503 with a generic database-unavailable response otherwise. It does not check or create application tables.

## Shutdown

Stop the services and keep the local database volume with:

```sh
docker compose down
```

The named `p3_postgres_data` volume remains so local database contents persist. This command does not remove the volume.

For more detail, see [Local Development Foundation](docs/development-foundation.md) and [Database Migrations](docs/database-migrations.md).

## Project report and demonstration

[Final Project Report](docs/final-report.md) records the implementation status, design traceability, and available security-evaluation evidence. The requirements and threat model remain Draft and the architecture/database design remains Proposed in the current checkout. No baseline attack results or secured retest results are recorded, so the report does not claim security-control effectiveness.

[Local Demo Guide](docs/demo-guide.md) gives the exact startup, health-check, migration-inspection, and shutdown steps. The current demonstration covers only the health-check foundation; authentication, ticket/document workflows, agent behavior, authorization outcomes, audit events, and baseline mode are not implemented.
