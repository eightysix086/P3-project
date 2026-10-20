# Database Migrations

The architecture does not select a migration tool, so the Python backend uses Alembic. The Alembic environment is configured under `backend/`; there are currently no application schema revisions because the requirements and database design documents have not approved a schema. Alembic commands run only when explicitly invoked. The API startup path and `/health/ready` connectivity check never create or change tables.

## Inspect the migration state locally

From the repository root, start the local services with a `.env` created from `.env.example` and a local-only password:

```sh
docker compose up --build -d
docker compose exec backend alembic history
docker compose exec backend alembic heads
docker compose exec backend alembic current
```

The history and heads commands list revisions once approved revisions have been added. With no schema revision, there is nothing to apply or roll back.

## Create, apply, and roll back after design approval

After an approved revision has been added under `backend/migrations/versions/` with reversible `upgrade()` and `downgrade()` operations, apply it explicitly:

```sh
docker compose exec backend alembic upgrade head
```

Roll back one revision or return to the pre-migration state with:

```sh
docker compose exec backend alembic downgrade -1
docker compose exec backend alembic downgrade base
```

These commands target only local `p3_dev` or `p3_test` databases. The migration runner permits the Compose hostname `db` and loopback hosts only. Keep credentials in `.env`; do not use production hosts or credentials. No database was connected or changed while setting up the migration framework.

## Unresolved design decisions

The design documents do not explicitly approve any schema objects, so this setup creates no app tables, constraints, indexes, or extensions. Before a schema revision is written, the owner needs to approve or resolve at least:

- The proposed entities and their final field types, nullability, key names, delete behavior, and indexes.
- Ticket status and priority values, document classification and lifecycle values, review and action state values, and the action-key allow-list.
- Role/permission matrix, direct user permission grants, ticket resource scope, and whether database roles or row-level security are needed.
- Document ACL allow/deny semantics, grant history and revocation behavior, plus handling of multiple principals and overlapping grants.
- Document repository decisions: where original files are stored, how generated storage names map to metadata, which file types are accepted, the maximum upload size, and how document update, version, and archive operations behave. The proposed `documents`, `document_versions`, and `document_chunks` entities do not specify storage for original uploaded files or upload limits.
- Document authorization decisions: which roles or groups may add, update, or archive documents; how classifications map to access; and how ACL inheritance, revocation, and administrator access work. No broad employee or administrator access is implied by the proposed logical model.
- RAG decisions: embedding provider and model, credential configuration, chunk size and overlap, re-embedding/version lifecycle, retrieval count and byte limits, and citation fields. Vector dimension, distance metric, and index type also remain open; the proposed schema does not approve a pgvector column or extension migration.
- High-impact actions, approval thresholds and expiry, parameter digest format, action target representation, and immutability rules.
- Audit approval references, retention, deletion, append-only enforcement, and tamper-evidence requirements.
- Whether to enable `vector`, the vector column dimension, distance metric, and vector index type.

Until those decisions are approved in the design, Alembic remains an empty migration framework and the pgvector extension is not enabled by migration.
