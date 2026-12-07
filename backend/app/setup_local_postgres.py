# This helper prepares native PostgreSQL for the local demo. The setup step and the application connection
# have different responsibilities, so the app itself can connect using its own account.

"""Create the local P3 database and least-privilege role when absent.

This setup is intentionally limited to the separate Postgres.app server on
loopback port 5433. Existing PostgreSQL roles and databases are never changed.
"""

# Make getpass available in this file.
import getpass
# Bring in os for reading operating-system settings.
import os
# Make sys available in this file.
import sys

# Bring in psycopg for communicating with PostgreSQL.
import psycopg
# Bring in SQL for communicating with PostgreSQL.
from psycopg import sql
# Bring in dict row for communicating with PostgreSQL.
from psycopg.rows import dict_row


# Save 5433 as local port.
LOCAL_PORT = 5433
# Save “p3_dev” as p3 database.
P3_DATABASE = "p3_dev"


# Internal helper for the configured app role step.
def _configured_app_role() -> tuple[str, str]:
    """Internal helper for the configured app role step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    # Save the “POSTGRES_USER” setting from the environment, using empty text when it is missing as role.
    role = os.environ.get("POSTGRES_USER", "")
    # Save the “POSTGRES_PASSWORD” setting from the environment, using empty text when it is missing as password.
    password = os.environ.get("POSTGRES_PASSWORD", "")
    # Continue here if the opposite of role or the opposite of password or the length of role is greater than 63 or “\x00” appears in role or “\x00” appears in password.
    if (
        # Use the opposite of role or the opposite of password or the length of role is greater than 63 or “\x00” appears in role or “\x00” appears in password in the operation started above.
        not role
        # Include this condition in the check above.
        or not password
        # Include this condition in the check above.
        or len(role) > 63
        # Include this condition in the check above.
        or "\x00" in role
        # Include this condition in the check above.
        or "\x00" in password
    ):
        # Stop this path by raising runtime error using “The existing local database settings are incomplete.”.
        raise RuntimeError("The existing local database settings are incomplete.")
    # Continue here if role equals getuser on getpass.
    if role == getpass.getuser():
        # Stop this path by raising runtime error using “The application role must be separate from the local PostgreSQL admi…”.
        raise RuntimeError(
            # Use “The application role must be separate from the local PostgreSQL admi…” in the operation started above.
            "The application role must be separate from the local PostgreSQL administrator."
        )
    # Return role and password to the caller.
    return role, password


# Internal helper for the ensure role step.
def _ensure_role(connection: psycopg.Connection, role: str, password: str) -> bool:
    """Internal helper for the ensure role step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    # Save one result row from the result of running a database read involving pg roles with role as existing.
    existing = connection.execute(
        # Read matching data from the pg_roles table. The WHERE conditions decide which rows qualify. The
        # driver receives the values for the placeholders separately from the query text.
        """
        SELECT rolcanlogin, rolsuper, rolcreatedb, rolcreaterole,
               rolreplication, rolbypassrls
        FROM pg_roles WHERE rolname = %s
        """,
        # Use role in the operation started above.
        (role,),
    ).fetchone()
    # Continue here if existing.
    if existing:
        # Continue here if the opposite of “rolcanlogin” in existing or “rolsuper” in existing or “rolcreatedb” in existing or “rolcreaterole” in existing or “rolreplication” in existing or “rolbypassrls” in existing.
        if (
            # Use the opposite of “rolcanlogin” in existing or “rolsuper” in existing or “rolcreatedb” in existing or “rolcreaterole” in existing or “rolreplication” in existing or “rolbypassrls” in existing in the operation started above.
            not existing["rolcanlogin"]
            # Include this condition in the check above.
            or existing["rolsuper"]
            # Include this condition in the check above.
            or existing["rolcreatedb"]
            # Include this condition in the check above.
            or existing["rolcreaterole"]
            # Include this condition in the check above.
            or existing["rolreplication"]
            # Include this condition in the check above.
            or existing["rolbypassrls"]
        ):
            # Stop this path by raising runtime error using “The configured application role already exists with broader privileg…”.
            raise RuntimeError(
                # Use “The configured application role already exists with broader privileg…” in the operation started above.
                "The configured application role already exists with broader privileges; "
                "it was left unchanged."
            )
        # Return no to the caller.
        return False

    # Run format using identifier using role on SQL, literal using password on SQL on SQL using “CREATE ROLE {} LOGIN PASSWORD {} NOSUPERUSER NOCREATEDB NOCREATEROLE…” on SQL.
    connection.execute(
        # Use format using identifier using role on SQL, literal using password on SQL on SQL using “CREATE ROLE {} LOGIN PASSWORD {} NOSUPERUSER NOCREATEDB NOCREATEROLE…” on SQL in the operation started above.
        sql.SQL(
            # Use “CREATE ROLE {} LOGIN PASSWORD {} NOSUPERUSER NOCREATEDB NOCREATEROLE…” in the operation started above.
            "CREATE ROLE {} LOGIN PASSWORD {} NOSUPERUSER NOCREATEDB "
            "NOCREATEROLE NOREPLICATION NOBYPASSRLS"
        # Use identifier using role on SQL in the operation started above.
        ).format(sql.Identifier(role), sql.Literal(password))
    )
    # Return yes to the caller.
    return True


# Internal helper for the ensure database step.
def _ensure_database(connection: psycopg.Connection, role: str) -> bool:
    """Internal helper for the ensure database step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    # Save one result row from the result of running a database read involving pg database with p3 database as existing.
    existing = connection.execute(
        # Read matching data from the pg_database table. The WHERE conditions decide which rows qualify.
        # The driver receives the values for the placeholders separately from the query text.
        """
        SELECT pg_get_userbyid(datdba) AS owner
        FROM pg_database WHERE datname = %s
        """,
        # Use p3 database in the operation started above.
        (P3_DATABASE,),
    ).fetchone()
    # Continue here if existing.
    if existing:
        # Continue here if “owner” in existing differs from role.
        if existing["owner"] != role:
            # Stop this path by raising runtime error using “An existing p3_dev database has a different owner; it was left uncha…”.
            raise RuntimeError(
                # Use “An existing p3_dev database has a different owner; it was left uncha…” in the operation started above.
                "An existing p3_dev database has a different owner; it was left unchanged."
            )
        # Return no to the caller.
        return False

    # Run format using identifier using p3 database on SQL, identifier using role on SQL on SQL using “CREATE DATABASE {} OWNER {}” on SQL.
    connection.execute(
        # Use format using identifier using p3 database on SQL, identifier using role on SQL on SQL using “CREATE DATABASE {} OWNER {}” on SQL in the operation started above.
        sql.SQL("CREATE DATABASE {} OWNER {}").format(
            # Use identifier using p3 database on SQL in the operation started above.
            sql.Identifier(P3_DATABASE), sql.Identifier(role)
        )
    )
    # Return yes to the caller.
    return True


# Run this module as a command-line entry point using the local configuration and validation rules below.
def main() -> int:
    """Run this module as a command-line entry point using the local configuration and validation rules below."""
    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Save configured app role as role and password.
        role, password = _configured_app_role()
        # Save getuser on getpass as administrator.
        administrator = getpass.getuser()
        # Open or temporarily use connect on psycopg as connection for the indented steps, then clean up on exit.
        with psycopg.connect(
            # Give this call “/tmp” for host.
            host="/tmp",
            # Give this call local port for port.
            port=LOCAL_PORT,
            # Give this call administrator for dbname.
            dbname=administrator,
            # Give this call administrator for user.
            user=administrator,
            # Give this call 3 for connect timeout.
            connect_timeout=3,
            # Give this call yes for autocommit.
            autocommit=True,
            # Give this call dict row for row factory.
            row_factory=dict_row,
        # Use connection in the operation started above.
        ) as connection:
            # Save ensure role using connection, role, password as role created.
            role_created = _ensure_role(connection, role, password)
            # Save ensure database using connection, role as database created.
            database_created = _ensure_database(connection, role)
    # Use this recovery path if a group of 4 items occurs.
    except (OSError, RuntimeError, ValueError, psycopg.Error):
        # Run print.
        print(
            # Use “Could not prepare local PostgreSQL. Check Postgres.app is running on…” in the operation started above.
            "Could not prepare local PostgreSQL. Check Postgres.app is running "
            "on port 5433 and that VS Code is allowed as a local client in "
            "Postgres.app settings. Keep permission prompts enabled.",
            # Give this call stderr from sys for file.
            file=sys.stderr,
        )
        # Return 1 to the caller.
        return 1

    # Run print using “Local PostgreSQL setup complete on port 5433.”.
    print("Local PostgreSQL setup complete on port 5433.")
    # Run print using “Application login role:” plus “created” when role created, otherwise “preserved”.
    print("Application login role: " + ("created" if role_created else "preserved"))
    # Run print using “p3_dev database:” plus “created” when database created, otherwise “preserved”.
    print("p3_dev database: " + ("created" if database_created else "preserved"))
    # Return 0 to the caller.
    return 0


# Continue here if name equals “__main__”.
if __name__ == "__main__":
    # Stop this path by raising system exit using main.
    raise SystemExit(main())
