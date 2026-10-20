# P3 Local Demonstration Guide

## What this demonstration covers

This guide demonstrates only the current local foundation: PostgreSQL startup,
the FastAPI liveness endpoint, the database readiness endpoint, and migration
state inspection. Use a local development database and a locally chosen test
password only.

There are no synthetic user accounts, ticket/document fixtures, login flow,
application allow/deny decisions, approval flow, audit events, or agent
features in the current checkout. Do not present the static dashboard as a
working application: `index.html` contains unresolved merge-conflict markers
and is not connected to the API. The vulnerable-baseline and secured attack
demonstrations are unavailable; baseline mode is documented as blocked, and
no attack campaign or retest has recorded results.

## 1. Configure the local environment

Requirements: Docker with the Compose plugin. From the repository root:

```sh
cp .env.example .env
```

Edit `.env` and replace `POSTGRES_PASSWORD` with a local-only value. Keep `.env`
uncommitted. Do not use production systems, credentials, or real company data.
The committed `.env.example` is a placeholder template.

## 2. Start the services

```sh
docker compose up --build -d
docker compose ps
```

Compose starts the PostgreSQL service and then the API after the database
health check passes. Host ports bind to `127.0.0.1`; inside Compose the API
connects to PostgreSQL at `db:5432`.

## 3. Demonstrate the health endpoints

```sh
curl -i http://127.0.0.1:8000/health/live
curl -i http://127.0.0.1:8000/health/ready
```

Expected from the current code when the services are available:

- `/health/live`: HTTP 200 with `{"status":"ok"}` when the API process
  answers.
- `/health/ready`: HTTP 200 with `{"status":"ok","dependency":"database"}`
  when PostgreSQL answers the `SELECT 1` connectivity check; HTTP 503 with a
  generic unavailable response when it does not.

The readiness check does not inspect or create application tables. These
responses demonstrate process/database connectivity only; they are not
authentication, authorization, or security allow/deny outcomes.

## 4. Inspect the migration state

```sh
docker compose exec backend alembic history
docker compose exec backend alembic heads
docker compose exec backend alembic current
```

Alembic is configured, but this checkout has no application schema revision.
There are currently no application tables or pgvector extension migration to
apply. Do not describe an empty revision history as a completed database
schema. Once approved revisions are added, the documented local commands are:

```sh
docker compose exec backend alembic upgrade head
docker compose exec backend alembic downgrade -1
docker compose exec backend alembic downgrade base
```

Only run the upgrade/downgrade commands when there are reviewed revisions to
apply or roll back. They are explicit operations and are not part of API
startup.

## 5. State the unavailable demonstrations accurately

At this stage there is no valid synthetic login to show and no protected
resource on which to demonstrate an allow or deny. There is no application
audit mechanism from which to show an authorization or approval event. Do not
invent credentials, permissions, tickets, outcomes, or audit evidence. The
security-baseline instructions also provide no enable command; do not run
attack inputs against the normal foundation.

The recorded project state is that no baseline attack campaign has run and no
secured retest was performed because the isolated secure application and
dedicated test database could not be confirmed. The detailed evidence status
and traceability are in the [project report](final-report.md),
[security baseline notes](security-baseline.md), and
[requirements/threat model](REQUIREMENTS-THREAT-MODEL.md).

## 6. Shut down

```sh
docker compose down
```

This stops the local services and retains the named PostgreSQL volume. Do not
use `docker compose down -v` for this walkthrough.
