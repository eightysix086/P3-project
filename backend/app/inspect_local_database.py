"""Show the local P3 schema state without changing database contents."""

import sys

import psycopg

from app.database import connect_local_database


FEATURED_IDENTITIES = (
    "administrator.demo",
    "support.demo",
    "employee.demo",
)


def main() -> int:
    """Run this module as a command-line entry point using the local configuration and validation rules below."""
    try:
        with connect_local_database() as connection:
            # Use the server-side database here so authorization and response data follow the persisted state.
            database_name = connection.execute(
                "SELECT current_database() AS name"
            ).fetchone()["name"]
            tables = connection.execute(
                """
                SELECT table_name
                FROM information_schema.tables
                WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
                ORDER BY table_name
                """
            ).fetchall()
            table_names = [row["table_name"] for row in tables]
            revision = None
            if "alembic_version" in table_names:
                revision = connection.execute(
                    "SELECT version_num FROM alembic_version ORDER BY version_num"
                ).fetchall()
            featured_accounts = []
            document_access = []
            google_connection_count = None
            if {"users", "user_roles", "roles"}.issubset(table_names):
                featured_accounts = connection.execute(
                    """SELECT u.identity_subject,
                              COALESCE(array_agg(DISTINCT r.role_key ORDER BY r.role_key)
                                  FILTER (WHERE r.role_key IS NOT NULL), ARRAY[]::text[]) AS roles
                       FROM users AS u
                       LEFT JOIN user_roles AS ur ON ur.user_id = u.user_id
                       LEFT JOIN roles AS r ON r.role_id = ur.role_id AND r.is_active
                       WHERE u.identity_subject = ANY(%s)
                       GROUP BY u.user_id ORDER BY u.identity_subject""",
                    (list(FEATURED_IDENTITIES),),
                ).fetchall()
            if {"documents", "document_role_grants", "roles"}.issubset(table_names):
                document_access = connection.execute(
                    """SELECT r.role_key, count(DISTINCT drg.document_id) AS document_count
                       FROM roles AS r
                       LEFT JOIN document_role_grants AS drg ON drg.role_id = r.role_id
                       WHERE r.role_key IN ('administrator', 'support', 'employee')
                       GROUP BY r.role_key ORDER BY r.role_key"""
                ).fetchall()
            if "google_connections" in table_names:
                google_connection_count = connection.execute(
                    "SELECT count(*) AS connection_count FROM google_connections"
                ).fetchone()["connection_count"]
    except (KeyError, RuntimeError, ValueError, psycopg.Error):
        print(
            "Could not inspect the local database. Check the local PostgreSQL "
            "service and VS Code environment configuration.",
            file=sys.stderr,
        )
        return 1

    print(f"Database: {database_name}")
    if table_names:
        print("Public tables: " + ", ".join(table_names))
    else:
        print("Public schema is empty.")

    if revision is None:
        if table_names:
            print("No Alembic revision is recorded; inspect existing tables before migrating.")
        else:
            print("No Alembic revision is recorded; this database is ready for initial migration.")
    elif len(revision) == 1:
        print(f"Alembic revision: {revision[0]['version_num']}")
    else:
        versions = ", ".join(row["version_num"] for row in revision)
        print(f"Alembic revisions: {versions}")

    if featured_accounts:
        print("Featured demo identities and database roles:")
        for account in featured_accounts:
            roles = ", ".join(account["roles"]) or "no active role"
            print(f"  {account['identity_subject']}: {roles}")
    if document_access:
        counts = ", ".join(
            f"{row['role_key']}={row['document_count']}"
            for row in document_access
        )
        print(f"Role-authorized document counts: {counts}")
    if google_connection_count is not None:
        print(f"Google connections stored: {google_connection_count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
