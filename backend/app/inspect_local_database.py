# This helper is for checking the local database setup from the command line. It reads configuration and
# reports what it finds so a developer can tell what database the app would connect to and inspect the
# local setup.

"""Show the local P3 schema state without changing database contents."""

# Make sys available in this file.
import sys

# Bring in psycopg for communicating with PostgreSQL.
import psycopg

# Use connect local database from the project’s database file.
from app.database import connect_local_database


# Save “administrator.demo” and “support.demo” and “employee.demo” as featured identities.
FEATURED_IDENTITIES = (
    # Use “administrator.demo” in the operation started above.
    "administrator.demo",
    # Use “support.demo” in the operation started above.
    "support.demo",
    # Use “employee.demo” in the operation started above.
    "employee.demo",
)


# Run this module as a command-line entry point using the local configuration and validation rules below.
def main() -> int:
    """Run this module as a command-line entry point using the local configuration and validation rules below."""
    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Open or temporarily use connect local database as connection for the indented steps, then clean up on exit.
        with connect_local_database() as connection:
            # Save “name” in one result row from the result of running “SELECT current_database() AS name” as database name.
            database_name = connection.execute(
                # Read matching data from the database.
                "SELECT current_database() AS name"
            # Use “name” in the operation started above.
            ).fetchone()["name"]
            # Save all result rows from the result of running a database read involving information schema.tables as tables.
            tables = connection.execute(
                # Read matching data from the information_schema.tables table. The WHERE conditions decide
                # which rows qualify.
                """
                SELECT table_name
                FROM information_schema.tables
                WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
                ORDER BY table_name
                """
            ).fetchall()
            # Save “table_name” in row for each row in tables as table names.
            table_names = [row["table_name"] for row in tables]
            # Start with an empty value for revision.
            revision = None
            # Continue here if “alembic_version” appears in table names.
            if "alembic_version" in table_names:
                # Save all result rows from the result of running “SELECT version_num FROM alembic_version ORDER BY version_num” as revision.
                revision = connection.execute(
                    # Read matching data from the alembic_version table.
                    "SELECT version_num FROM alembic_version ORDER BY version_num"
                ).fetchall()
            # Start a list named featured accounts.
            featured_accounts = []
            # Start a list named document access.
            document_access = []
            # Start with an empty value for Google connection count.
            google_connection_count = None
            # Continue here if issubset using table names on “users” and “user_roles” and “roles”.
            if {"users", "user_roles", "roles"}.issubset(table_names):
                # Save all result rows from the result of running a database read involving users, user roles, roles with a list made from featured identities as featured accounts.
                featured_accounts = connection.execute(
                    # Read matching data from the users table. The WHERE conditions decide which rows
                    # qualify. The driver receives the values for the placeholders separately from the
                    # query text.
                    """SELECT u.identity_subject,
                              COALESCE(array_agg(DISTINCT r.role_key ORDER BY r.role_key)
                                  FILTER (WHERE r.role_key IS NOT NULL), ARRAY[]::text[]) AS roles
                       FROM users AS u
                       LEFT JOIN user_roles AS ur ON ur.user_id = u.user_id
                       LEFT JOIN roles AS r ON r.role_id = ur.role_id AND r.is_active
                       WHERE u.identity_subject = ANY(%s)
                       GROUP BY u.user_id ORDER BY u.identity_subject""",
                    # Use a list made from featured identities in the operation started above.
                    (list(FEATURED_IDENTITIES),),
                ).fetchall()
            # Continue here if issubset using table names on “documents” and “document_role_grants” and “roles”.
            if {"documents", "document_role_grants", "roles"}.issubset(table_names):
                # Save all result rows from the result of running a database read involving roles, document role grants as document access.
                document_access = connection.execute(
                    # Read matching data from the roles table. The WHERE conditions decide which rows
                    # qualify.
                    """SELECT r.role_key, count(DISTINCT drg.document_id) AS document_count
                       FROM roles AS r
                       LEFT JOIN document_role_grants AS drg ON drg.role_id = r.role_id
                       WHERE r.role_key IN ('administrator', 'support', 'employee')
                       GROUP BY r.role_key ORDER BY r.role_key"""
                ).fetchall()
            # Continue here if “google_connections” appears in table names.
            if "google_connections" in table_names:
                # Save “connection_count” in one result row from the result of running “SELECT count(*) AS connection_count FROM google_connections” as Google connection count.
                google_connection_count = connection.execute(
                    # Read matching data from the google_connections table.
                    "SELECT count(*) AS connection_count FROM google_connections"
                # Use “connection_count” in the operation started above.
                ).fetchone()["connection_count"]
    # Use this recovery path if a group of 4 items occurs.
    except (KeyError, RuntimeError, ValueError, psycopg.Error):
        # Run print.
        print(
            # Use “Could not inspect the local database. Check the local PostgreSQL ser…” in the operation started above.
            "Could not inspect the local database. Check the local PostgreSQL "
            "service and VS Code environment configuration.",
            # Give this call stderr from sys for file.
            file=sys.stderr,
        )
        # Return 1 to the caller.
        return 1

    # Run print using text combining “Database:” with database name.
    print(f"Database: {database_name}")
    # Continue here if table names.
    if table_names:
        # Run print using “Public tables:” plus join using table names on “,”.
        print("Public tables: " + ", ".join(table_names))
    # Use this path when none of the preceding conditions matched.
    else:
        # Run print using “Public schema is empty.”.
        print("Public schema is empty.")

    # Continue here if revision is no value.
    if revision is None:
        # Continue here if table names.
        if table_names:
            # Run print using “No Alembic revision is recorded; inspect existing tables before migr…”.
            print("No Alembic revision is recorded; inspect existing tables before migrating.")
        # Use this path when none of the preceding conditions matched.
        else:
            # Run print using “No Alembic revision is recorded; this database is ready for initial …”.
            print("No Alembic revision is recorded; this database is ready for initial migration.")
    # If the previous checks failed, try this case when the length of revision equals 1.
    elif len(revision) == 1:
        # Run print using text combining “Alembic revision:” with “version_num” in item at position 0 in revision (counting from zero).
        print(f"Alembic revision: {revision[0]['version_num']}")
    # Use this path when none of the preceding conditions matched.
    else:
        # Save join using “version_num” in row for each row in revision on “,” as versions.
        versions = ", ".join(row["version_num"] for row in revision)
        # Run print using text combining “Alembic revisions:” with versions.
        print(f"Alembic revisions: {versions}")

    # Continue here if featured accounts.
    if featured_accounts:
        # Run print using “Featured demo identities and database roles:”.
        print("Featured demo identities and database roles:")
        # Repeat these steps for each account in featured accounts.
        for account in featured_accounts:
            # Save join using “roles” in account on “,” or “no active role” as roles.
            roles = ", ".join(account["roles"]) or "no active role"
            # Run print using text combining “:” with “identity_subject” in account, roles.
            print(f"  {account['identity_subject']}: {roles}")
    # Continue here if document access.
    if document_access:
        # Save join using text combining “=” with “role_key” in row, “document_count” in row for each row in document access on “,” as counts.
        counts = ", ".join(
            # Use text combining “=” with “role_key” in row, “document_count” in row in the operation started above.
            f"{row['role_key']}={row['document_count']}"
            # Use row in the operation started above.
            for row in document_access
        )
        # Run print using text combining “Role-authorized document counts:” with counts.
        print(f"Role-authorized document counts: {counts}")
    # Continue here if Google connection count is different from no value.
    if google_connection_count is not None:
        # Run print using text combining “Google connections stored:” with Google connection count.
        print(f"Google connections stored: {google_connection_count}")
    # Return 0 to the caller.
    return 0


# Continue here if name equals “__main__”.
if __name__ == "__main__":
    # Stop this path by raising system exit using main.
    raise SystemExit(main())
