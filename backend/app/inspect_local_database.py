"""Show the local P3 schema state without changing database contents."""

import sys

import psycopg

from app.database import connect_local_database


def main() -> int:
    try:
        with connect_local_database() as connection:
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
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
