# P3 Local Development Foundation

**Status:** Minimal connectivity foundation; schema and migrations are pending design approval.

This foundation adds a small FastAPI process and a local PostgreSQL service using the project's planned PostgreSQL/pgvector direction. The API exposes liveness and database-readiness checks only. It does not implement authentication, ticket operations, authorization, document retrieval, an LLM, an agent, or external integrations. The database starts empty and contains no company data.

## Configure and start

Requirements: Docker with the Compose plugin.

1. Copy `.env.example` to `.env`:

   ```sh
   cp .env.example .env
   ```

2. Replace `POSTGRES_PASSWORD` with a local-only value. Keep `.env` out of version control; never use production credentials here.
3. Start the services from the repository root:

   ```sh
   docker compose up --build
   ```

4. Check `http://127.0.0.1:8000/health/live` for API process health and `http://127.0.0.1:8000/health/ready` for API plus PostgreSQL connectivity. The ready endpoint returns HTTP 503 with a generic response when the database is unavailable; it does not disclose connection details.
5. Stop the services with `Ctrl+C`, then run `docker compose down`. The named local database volume remains. To remove this local database and its contents, use `docker compose down --volumes`.

The database and API ports bind to loopback only. PostgreSQL credentials are read from the local `.env` file and passed to the backend container. The backend uses a narrow connectivity probe (`SELECT 1`); it does not run schema changes automatically. The pgvector-enabled image is selected for the planned database direction, but this foundation does not enable the extension or create vector tables.

## Schema and migration approval gate

No migration is included because the source design documents do not approve a database schema. `docs/REQUIREMENTS-THREAT-MODEL.md` is marked as a draft and says approval is required before application code, deployment configuration, tables, and permissions are finalized. `docs/architecture-and-database-design.md` is marked as a proposed design and explicitly states that no schema or implementation is approved. Its logical entities are proposals; key constraints, document ACL semantics, permission precedence, approval target representation, database roles/RLS, and vector details remain open.

This task directs a narrow startup and connectivity scaffold despite the documents' draft status. Treat this bootstrap as provisional; it does not approve the requirements, architecture, or any product behavior. The implementation creates no tables, migration framework, seed data, or database initialization script. Before adding versioned migrations or security-sensitive application behavior, the project owner must approve the requirements and logical model, resolve the listed database/permission decisions, and select the migration workflow. This records the conflict with the requested “approved schema” prerequisite rather than silently treating a proposal as approval.

## Source and prototype boundaries

The static `index.html` and `style.css` prototype remain unchanged and are not connected to this API. Everything under `sources/` remains read-only; no source material or real company data is loaded. All future local sample data must be synthetic.
