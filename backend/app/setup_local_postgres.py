"""Create the local P3 database and least-privilege role when absent.

This setup is intentionally limited to the separate Postgres.app server on
loopback port 5433. Existing PostgreSQL roles and databases are never changed.
"""

import getpass
import os
import sys

import psycopg
from psycopg import sql
from psycopg.rows import dict_row


LOCAL_PORT = 5433
P3_DATABASE = "p3_dev"


def _configured_app_role() -> tuple[str, str]:
    """Internal helper for the configured app role step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    role = os.environ.get("POSTGRES_USER", "")
    password = os.environ.get("POSTGRES_PASSWORD", "")
    if (
        not role
        or not password
        or len(role) > 63
        or "\x00" in role
        or "\x00" in password
    ):
        raise RuntimeError("The existing local database settings are incomplete.")
    if role == getpass.getuser():
        raise RuntimeError(
            "The application role must be separate from the local PostgreSQL administrator."
        )
    return role, password


def _ensure_role(connection: psycopg.Connection, role: str, password: str) -> bool:
    # Use the server-side database here so authorization and response data follow the persisted state.
    """Internal helper for the ensure role step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    existing = connection.execute(
        """
        SELECT rolcanlogin, rolsuper, rolcreatedb, rolcreaterole,
               rolreplication, rolbypassrls
        FROM pg_roles WHERE rolname = %s
        """,
        (role,),
    ).fetchone()
    if existing:
        if (
            not existing["rolcanlogin"]
            or existing["rolsuper"]
            or existing["rolcreatedb"]
            or existing["rolcreaterole"]
            or existing["rolreplication"]
            or existing["rolbypassrls"]
        ):
            raise RuntimeError(
                "The configured application role already exists with broader privileges; "
                "it was left unchanged."
            )
        return False

    connection.execute(
        sql.SQL(
            "CREATE ROLE {} LOGIN PASSWORD {} NOSUPERUSER NOCREATEDB "
            "NOCREATEROLE NOREPLICATION NOBYPASSRLS"
        ).format(sql.Identifier(role), sql.Literal(password))
    )
    return True


def _ensure_database(connection: psycopg.Connection, role: str) -> bool:
    # Use the server-side database here so authorization and response data follow the persisted state.
    """Internal helper for the ensure database step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    existing = connection.execute(
        """
        SELECT pg_get_userbyid(datdba) AS owner
        FROM pg_database WHERE datname = %s
        """,
        (P3_DATABASE,),
    ).fetchone()
    if existing:
        if existing["owner"] != role:
            raise RuntimeError(
                "An existing p3_dev database has a different owner; it was left unchanged."
            )
        return False

    connection.execute(
        sql.SQL("CREATE DATABASE {} OWNER {}").format(
            sql.Identifier(P3_DATABASE), sql.Identifier(role)
        )
    )
    return True


def main() -> int:
    """Run this module as a command-line entry point using the local configuration and validation rules below."""
    try:
        role, password = _configured_app_role()
        administrator = getpass.getuser()
        with psycopg.connect(
            host="/tmp",
            port=LOCAL_PORT,
            dbname=administrator,
            user=administrator,
            connect_timeout=3,
            autocommit=True,
            row_factory=dict_row,
        ) as connection:
            role_created = _ensure_role(connection, role, password)
            database_created = _ensure_database(connection, role)
    except (OSError, RuntimeError, ValueError, psycopg.Error):
        print(
            "Could not prepare local PostgreSQL. Check Postgres.app is running "
            "on port 5433 and that VS Code is allowed as a local client in "
            "Postgres.app settings. Keep permission prompts enabled.",
            file=sys.stderr,
        )
        return 1

    print("Local PostgreSQL setup complete on port 5433.")
    print("Application login role: " + ("created" if role_created else "preserved"))
    print("p3_dev database: " + ("created" if database_created else "preserved"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
