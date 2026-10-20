# P3 Local Development Foundation

This foundation provides a small FastAPI process and a local PostgreSQL service using the project's PostgreSQL/pgvector direction. The API exposes liveness and database-readiness checks only. It does not implement authentication, ticket operations, authorization, document retrieval, an LLM, an agent, or external integrations. No application tables or company data are created automatically.

## Configure and start

Requirements: Docker with the Compose plugin.

1. Copy `.env.example` to `.env`:

   ```sh
   cp .env.example .env
   ```

2. Replace `POSTGRES_PASSWORD` with a local-only value. Keep `.env` out of version control; never use production credentials here.
3. Start the local services from the repository root:

   ```sh
   docker compose up --build -d
   ```

4. Check `http://127.0.0.1:8000/health/live` for API process health and `http://127.0.0.1:8000/health/ready` for API plus PostgreSQL connectivity. The ready endpoint returns HTTP 503 with a generic response when the database is unavailable; it does not disclose connection details.
5. Stop the services with `docker compose down`. The named local database volume remains.

The database and API ports bind to loopback only. Compose uses `DATABASE_PORT` as the host-published PostgreSQL port, then sets the backend connection to `db:5432` inside the Compose network. The PostgreSQL credentials come from the local `.env` file and are passed to both containers as `POSTGRES_DB`, `POSTGRES_USER`, and `POSTGRES_PASSWORD`. The backend readiness check remains a narrow `SELECT 1`; app startup and connectivity checks do not apply migrations or create tables. Alembic is configured for explicit local use and rejects non-local hosts and database names other than `p3_dev` and `p3_test`.

## Migration approval gate

No schema revision is present. The [requirements and threat model](REQUIREMENTS-THREAT-MODEL.md) is marked Draft, and the [architecture and database design](architecture-and-database-design.md) says no schema is approved. Its §4.2 entities and constraints are proposals, with important decisions still open. The migration framework is ready, but create an application schema revision only after those documents are approved. See [Database Migrations](database-migrations.md) for inspection commands, the commands to use once a revision is approved, and the unresolved decisions.

No `vector` extension is enabled by migration at this stage. The architecture names `pgvector` as a planned direction, but does not approve the schema's vector column, embedding dimensions, index strategy, or exact extension setup.

## Source and prototype boundaries

The static `index.html` and `style.css` prototype remain unchanged and are not connected to this API. Everything under `sources/` remains read-only; no source material or real company data is loaded. All future local sample data must be synthetic.
