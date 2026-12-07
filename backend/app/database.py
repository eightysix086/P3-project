# The app shares these connection rules wherever it needs PostgreSQL. A database session is a short
# transaction, which lets a handler complete related writes together and roll them back if the code inside
# the session raises an error. The readiness check makes a small query to distinguish a working web server
# from an application ready to use its data.

"""PostgreSQL access for the local P3 application."""

# Bring in os for reading operating-system settings.
import os
# Make contextmanager available in this file.
from contextlib import contextmanager
# Bring in iterator for describing what kind of values the code expects.
from typing import Iterator

# Bring in psycopg for communicating with PostgreSQL.
import psycopg
# Bring in HTTP exception for receiving web requests and sending responses.
from fastapi import HTTPException
# Bring in dict row for communicating with PostgreSQL.
from psycopg.rows import dict_row


# Save a set of 4 items as allowed database hosts.
ALLOWED_DATABASE_HOSTS = {"db", "localhost", "127.0.0.1", "::1"}
# Save “p3_dev” and “p3_test” as allowed database names.
ALLOWED_DATABASE_NAMES = {"p3_dev", "p3_test"}


# Read the connection settings from the environment, check that they point to an allowed local database,
# and give them to psycopg, the Python driver that talks to PostgreSQL. These checks protect against
# accidentally pointing the demo or tests at a different database.
def connect_local_database() -> psycopg.Connection:
    """Open only a configured local P3 development or test database."""
    # Save the “DATABASE_HOST” setting from the environment, using empty text when it is missing as host.
    host = os.environ.get("DATABASE_HOST", "")
    # Save the “POSTGRES_DB” setting from the environment, using empty text when it is missing as database.
    database = os.environ.get("POSTGRES_DB", "")
    # Continue here if host is missing from allowed database hosts.
    if host not in ALLOWED_DATABASE_HOSTS:
        # Stop this path by raising runtime error using “Database access is restricted to local hosts.”.
        raise RuntimeError("Database access is restricted to local hosts.")
    # Continue here if database is missing from allowed database names.
    if database not in ALLOWED_DATABASE_NAMES:
        # Stop this path by raising runtime error using “Database access is restricted to p3_dev or p3_test.”.
        raise RuntimeError("Database access is restricted to p3_dev or p3_test.")

    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Save the “DATABASE_PORT” setting from the environment, using “5432” when it is missing as a whole number as port.
        port = int(os.environ.get("DATABASE_PORT", "5432"))
    # Use this recovery path if value error occurs.
    except ValueError as error:
        # Stop this path by raising runtime error using “DATABASE_PORT must be an integer.”.
        raise RuntimeError("DATABASE_PORT must be an integer.") from error
    # Continue here if the check for 1 is at most port is at most 65535 fails.
    if not 1 <= port <= 65535:
        # Stop this path by raising runtime error using “DATABASE_PORT is outside the valid range.”.
        raise RuntimeError("DATABASE_PORT is outside the valid range.")

    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Return connect on psycopg to the caller.
        return psycopg.connect(
            # Give this call host for host.
            host=host,
            # Give this call port for port.
            port=port,
            # Give this call database for dbname.
            dbname=database,
            # Give this call “POSTGRES_USER” in environ from os for user.
            user=os.environ["POSTGRES_USER"],
            # Give this call “POSTGRES_PASSWORD” in environ from os for password.
            password=os.environ["POSTGRES_PASSWORD"],
            # Give this call 3 for connect timeout.
            connect_timeout=3,
            # Give this call dict row for row factory.
            row_factory=dict_row,
        )
    # Use this recovery path if key error occurs.
    except KeyError as error:
        # Stop this path by raising runtime error using “A local database setting is missing.”.
        raise RuntimeError("A local database setting is missing.") from error


# Apply contextmanager to database session.
@contextmanager
# Give a route one open connection for its database work. The connection context commits the work if it
# finishes normally and rolls it back if an exception leaves it. Translate supported configuration or
# database errors into a simple availability message for the browser.
def database_session() -> Iterator[psycopg.Connection]:
    """Yield a short transaction and map database failures to a safe response."""
    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Open or temporarily use connect local database as connection for the indented steps, then clean up on exit.
        with connect_local_database() as connection:
            # Hand over connection and resume here when it is finished.
            yield connection
    # Use this recovery path if a group of 4 items occurs.
    except (KeyError, ValueError, RuntimeError, psycopg.Error) as error:
        # Stop this path by raising a web error response using status code set to 503, detail set to “Database unavailable.”.
        raise HTTPException(
            # Give this call 503 for status code.
            status_code=503,
            # Give this call “Database unavailable.” for detail.
            detail="Database unavailable.",
        # Use error in the operation started above.
        ) from error


# Try a connection and run a query that returns the number one. This tests that PostgreSQL is accepting
# requests and can answer a query before FastAPI reports that the app is ready.
def database_is_ready() -> bool:
    """Return whether PostgreSQL accepts a simple connection and query."""
    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Open or temporarily use connect local database as connection for the indented steps, then clean up on exit.
        with connect_local_database() as connection:
            # Return “ready” in one result row from the result of running “SELECT 1 AS ready” equals 1 to the caller.
            return connection.execute("SELECT 1 AS ready").fetchone()["ready"] == 1
    # Use this recovery path if a group of 4 items occurs.
    except (KeyError, ValueError, RuntimeError, psycopg.Error):
        # Return no to the caller.
        return False
