# Pytest reads this file automatically. A fixture is reusable setup that a test can request by naming it as
# a parameter. This file prepares the HTTP client, accounts and database records used by tests. It checks
# the database name, host and account before running database cases to protect other local data.

"""Configure isolated integration tests and enforce their database safety boundary.

Fixtures import the FastAPI application through the backend path, create synthetic
records, exercise the HTTP/session and PostgreSQL interfaces, and remove only the
UUIDs they created. Collection-time checks reject non-loopback hosts, non-test
databases, and superuser credentials before application tests can run.
"""

# Bring in annotations for allowing type descriptions to be resolved later.
from __future__ import annotations

# Bring in os for reading operating-system settings.
import os
# Make sys available in this file.
import sys
# Bring in path for handling file and folder paths.
from pathlib import Path
# Bring in uuid, a random unique ID for working with unique IDs.
from uuid import UUID, uuid4

# Bring in psycopg for communicating with PostgreSQL.
import psycopg
# Bring in pytest for running automated checks.
import pytest
# Bring in test client for receiving web requests and sending responses.
from fastapi.testclient import TestClient
# Make password hash available in this file.
from pwdlib import PasswordHash
# Bring in dict row for communicating with PostgreSQL.
from psycopg.rows import dict_row


# Save item at position 1 in parents from resolve on a filesystem path using file (counting from zero) as root.
ROOT = Path(__file__).resolve().parents[1]
# Save root divided by “backend” as backend.
BACKEND = ROOT / "backend"
# Run insert using 0.
sys.path.insert(0, str(BACKEND))

# Save “127.0.0.1” and “localhost” and “::1” as allowed hosts.
_ALLOWED_HOSTS = {"127.0.0.1", "localhost", "::1"}
# Save “Phase1-Synthetic-Test-Password-42!” as password.
_PASSWORD = "Phase1-Synthetic-Test-Password-42!"
# Save recommended on password hash as hasher.
_hasher = PasswordHash.recommended()


# Load test environment.
def _load_test_environment() -> None:
    # Save with name using “.env.test” on a filesystem path using file as env file.
    env_file = Path(__file__).with_name(".env.test")
    # Continue here if the check for is file on env file fails.
    if not env_file.is_file():
        # Stop this path by raising runtime error using “Missing tests/.env.test. Copy tests/env.test.example, configure a de…”.
        raise RuntimeError(
            # Use “Missing tests/.env.test. Copy tests/env.test.example, configure a de…” in the operation started above.
            "Missing tests/.env.test. Copy tests/env.test.example, configure a "
            "dedicated p3_test role, and retry."
        )
    # Save a set of 5 items as allowed keys.
    allowed_keys = {
        # Use “POSTGRES_DB” in the operation started above.
        "POSTGRES_DB",
        # Use “POSTGRES_USER” in the operation started above.
        "POSTGRES_USER",
        # Use “POSTGRES_PASSWORD” in the operation started above.
        "POSTGRES_PASSWORD",
        # Use “DATABASE_HOST” in the operation started above.
        "DATABASE_HOST",
        # Use “DATABASE_PORT” in the operation started above.
        "DATABASE_PORT",
    }
    # Start a lookup table named values.
    values: dict[str, str] = {}
    # Repeat these steps for each line number and line in enumerate using the individual lines of read text using encoding set to “utf-8” on env file, 1.
    for line_number, line in enumerate(env_file.read_text(encoding="utf-8").splitlines(), 1):
        # Save line with surrounding spaces removed as stripped.
        stripped = line.strip()
        # Continue here if the opposite of stripped or startswith using “#” on stripped.
        if not stripped or stripped.startswith("#"):
            # Skip the rest of these steps and go to the next item.
            continue
        # Save partition using “=” on stripped as key and separator and value.
        key, separator, value = stripped.partition("=")
        # Continue here if the opposite of separator or key is missing from allowed keys.
        if not separator or key not in allowed_keys:
            # Stop this path by raising runtime error using text combining “Invalid setting in tests/.env.test at line” with line number.
            raise RuntimeError(f"Invalid setting in tests/.env.test at line {line_number}.")
        # Save value with surrounding spaces removed as key in values.
        values[key] = value.strip()

    # Continue here if “POSTGRES_DB” from values if present differs from “p3_test”.
    if values.get("POSTGRES_DB") != "p3_test":
        # Stop this path by raising runtime error using “Tests refuse to run unless POSTGRES_DB is exactly p3_test.”.
        raise RuntimeError("Tests refuse to run unless POSTGRES_DB is exactly p3_test.")
    # Continue here if “DATABASE_HOST” from values if present is missing from allowed hosts.
    if values.get("DATABASE_HOST") not in _ALLOWED_HOSTS:
        # Stop this path by raising runtime error using “Tests are restricted to loopback PostgreSQL hosts.”.
        raise RuntimeError("Tests are restricted to loopback PostgreSQL hosts.")
    # Repeat these steps for each key in “POSTGRES_USER” and “POSTGRES_PASSWORD” and “DATABASE_PORT”.
    for key in ("POSTGRES_USER", "POSTGRES_PASSWORD", "DATABASE_PORT"):
        # Continue here if the check for key from values if present fails.
        if not values.get(key):
            # Stop this path by raising runtime error using text combining “Missing” with key.
            raise RuntimeError(f"Missing {key} in tests/.env.test.")
    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Save “DATABASE_PORT” in values as a whole number as port.
        port = int(values["DATABASE_PORT"])
    # Use this recovery path if value error occurs.
    except ValueError as error:
        # Stop this path by raising runtime error using “DATABASE_PORT in tests/.env.test must be an integer.”.
        raise RuntimeError("DATABASE_PORT in tests/.env.test must be an integer.") from error
    # Continue here if the check for 1 is at most port is at most 65535 fails.
    if not 1 <= port <= 65535:
        # Stop this path by raising runtime error using “DATABASE_PORT in tests/.env.test is outside the valid range.”.
        raise RuntimeError("DATABASE_PORT in tests/.env.test is outside the valid range.")

    # Update values to environ from os.
    os.environ.update(values)
    # Save “phase1-test-only-session-secret-32-bytes-minimum” as “SESSION_SECRET” in environ from os.
    os.environ["SESSION_SECRET"] = "phase1-test-only-session-secret-32-bytes-minimum"
    # Save “false” as “SESSION_COOKIE_SECURE” in environ from os.
    os.environ["SESSION_COOKIE_SECURE"] = "false"
    # Save “false” as “ASSISTANT_LIVE_ENABLED” in environ from os.
    os.environ["ASSISTANT_LIVE_ENABLED"] = "false"


# Save “phase1-test-only-session-secret-32-bytes-minimum” as “SESSION_SECRET” in environ from os.
os.environ["SESSION_SECRET"] = "phase1-test-only-session-secret-32-bytes-minimum"
# Save “false” as “SESSION_COOKIE_SECURE” in environ from os.
os.environ["SESSION_COOKIE_SECURE"] = "false"
# Save “false” as “ASSISTANT_LIVE_ENABLED” in environ from os.
os.environ["ASSISTANT_LIVE_ENABLED"] = "false"


# Connect only after verifying exact database and non-superuser identity.
def _connect_test_db() -> psycopg.Connection:
    """Connect only after verifying exact database and non-superuser identity."""
    # Continue here if the “POSTGRES_DB” setting from the environment differs from “p3_test”.
    if os.environ.get("POSTGRES_DB") != "p3_test":
        # Stop this path by raising runtime error using “Refusing database access outside p3_test.”.
        raise RuntimeError("Refusing database access outside p3_test.")
    # Continue here if the “DATABASE_HOST” setting from the environment is missing from allowed hosts.
    if os.environ.get("DATABASE_HOST") not in _ALLOWED_HOSTS:
        # Stop this path by raising runtime error using “Refusing non-loopback test database access.”.
        raise RuntimeError("Refusing non-loopback test database access.")
    # Save connect on psycopg as connection.
    connection = psycopg.connect(
        # Give this call “DATABASE_HOST” in environ from os for host.
        host=os.environ["DATABASE_HOST"],
        # Give this call “DATABASE_PORT” in environ from os as a whole number for port.
        port=int(os.environ["DATABASE_PORT"]),
        # Give this call “p3_test” for dbname.
        dbname="p3_test",
        # Give this call “POSTGRES_USER” in environ from os for user.
        user=os.environ["POSTGRES_USER"],
        # Give this call “POSTGRES_PASSWORD” in environ from os for password.
        password=os.environ["POSTGRES_PASSWORD"],
        # Give this call 3 for connect timeout.
        connect_timeout=3,
        # Give this call yes for autocommit.
        autocommit=True,
        # Give this call dict row for row factory.
        row_factory=dict_row,
    )
    # Save one result row from the result of running a database read involving pg roles as row.
    row = connection.execute(
        # Read matching data from the pg_roles table. The WHERE conditions decide which rows qualify.
        """
        SELECT current_database() AS database_name, current_user AS role_name,
               role.rolsuper AS is_superuser
        FROM pg_roles AS role
        WHERE role.rolname = current_user
        """
    ).fetchone()
    # Continue here if the opposite of row or “database_name” in row differs from “p3_test”.
    if not row or row["database_name"] != "p3_test":
        # Close connection.
        connection.close()
        # Stop this path by raising runtime error using “Connected database identity is not p3_test.”.
        raise RuntimeError("Connected database identity is not p3_test.")
    # Continue here if “is_superuser” in row.
    if row["is_superuser"]:
        # Close connection.
        connection.close()
        # Stop this path by raising runtime error using “Tests refuse to connect using a PostgreSQL superuser.”.
        raise RuntimeError("Tests refuse to connect using a PostgreSQL superuser.")
    # Return connection to the caller.
    return connection


# Preflight p3_test before any database-backed item can execute.
def pytest_collection_modifyitems(session, config, items) -> None:
    """Preflight p3_test before any database-backed item can execute."""
    # Save item for each item in items where get closest marker using “database” on item as database items.
    database_items = [item for item in items if item.get_closest_marker("database")]
    # Continue here if the check for database items fails.
    if not database_items:
        # Leave this routine here.
        return
    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Load test environment.
        _load_test_environment()
        # Open or temporarily use connect test db as connection for the indented steps, then clean up on exit.
        with _connect_test_db() as connection:
            # Save one result row from the result of running “SELECT version_num FROM alembic_version” as revision.
            revision = connection.execute(
                # Read matching data from the alembic_version table.
                "SELECT version_num FROM alembic_version"
            ).fetchone()
            # Continue here if the check for revision fails.
            if not revision:
                # Stop this path by raising runtime error using “p3_test has no Alembic revision; migrate p3_test first.”.
                raise RuntimeError("p3_test has no Alembic revision; migrate p3_test first.")
    # Use this recovery path if a group of 5 items occurs.
    except (OSError, psycopg.Error, RuntimeError, KeyError, ValueError) as error:
        # Stop this path by raising usage error using text combining “Test database safety check failed:” with error on pytest.
        raise pytest.UsageError(f"Test database safety check failed: {error}") from error


# Apply fixture from pytest to db.
@pytest.fixture
# Work with db.
def db():
    # Save connect test db as connection.
    connection = _connect_test_db()
    # Start a list named created users.
    created_users: list[UUID] = []
    # Start a list named created roles.
    created_roles: list[UUID] = []
    # Start a list named created documents.
    created_documents: list[UUID] = []
    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Hand over a record with “connection”, “created_users”, “created_roles”, “created_documents” and resume here when it is finished.
        yield {
            # Put connection in the “connection” field.
            "connection": connection,
            # Put created users in the “created_users” field.
            "created_users": created_users,
            # Put created roles in the “created_roles” field.
            "created_roles": created_roles,
            # Put created documents in the “created_documents” field.
            "created_documents": created_documents,
        }
    # Run these cleanup steps whether the preceding operation succeeds or fails.
    finally:
        # Continue here if created documents.
        if created_documents:
            # Run “DELETE FROM document_role_grants WHERE document_id = ANY(%s)”.
            connection.execute(
                # Remove the matching records from the document_role_grants table. The WHERE conditions
                # decide which rows qualify. The driver receives the values for the placeholders separately
                # from the query text.
                "DELETE FROM document_role_grants WHERE document_id = ANY(%s)",
                # Use created documents in the operation started above.
                (created_documents,),
            )
            # Run “DELETE FROM documents WHERE document_id = ANY(%s)”.
            connection.execute("DELETE FROM documents WHERE document_id = ANY(%s)", (created_documents,))
        # Continue here if created users.
        if created_users:
            # Run “DELETE FROM document_user_grants WHERE user_id = ANY(%s) OR granted_…”.
            connection.execute(
                # Remove the matching records from the document_user_grants table. The WHERE conditions
                # decide which rows qualify. The driver receives the values for the placeholders separately
                # from the query text.
                "DELETE FROM document_user_grants WHERE user_id = ANY(%s) "
                "OR granted_by_user_id = ANY(%s)",
                # Use created users and created users in the operation started above.
                (created_users, created_users),
            )
            # Run “DELETE FROM action_executions WHERE executor_user_id = ANY(%s) OR ap…”.
            connection.execute(
                # Remove the matching records from the action_executions table. The WHERE conditions decide
                # which rows qualify. The driver receives the values for the placeholders separately from
                # the query text.
                "DELETE FROM action_executions WHERE executor_user_id = ANY(%s) "
                "OR approver_user_id = ANY(%s)",
                # Use created users and created users in the operation started above.
                (created_users, created_users),
            )
            # Run “DELETE FROM action_approvals WHERE approver_user_id = ANY(%s) OR req…”.
            connection.execute(
                # Remove the matching records from the action_approvals table. The WHERE conditions decide
                # which rows qualify. The driver receives the values for the placeholders separately from
                # the query text.
                "DELETE FROM action_approvals WHERE approver_user_id = ANY(%s) "
                "OR request_id IN (SELECT request_id FROM access_requests "
                "WHERE requester_user_id = ANY(%s))",
                # Use created users and created users in the operation started above.
                (created_users, created_users),
            )
            # Run “DELETE FROM access_requests WHERE requester_user_id = ANY(%s)”.
            connection.execute(
                # Remove the matching records from the access_requests table. The WHERE conditions decide
                # which rows qualify. The driver receives the values for the placeholders separately from
                # the query text.
                "DELETE FROM access_requests WHERE requester_user_id = ANY(%s)",
                # Use created users in the operation started above.
                (created_users,),
            )
            # Run “DELETE FROM security_audit_events WHERE actor_user_id = ANY(%s)”.
            connection.execute(
                # Remove the matching records from the security_audit_events table. The WHERE conditions
                # decide which rows qualify. The driver receives the values for the placeholders separately
                # from the query text.
                "DELETE FROM security_audit_events WHERE actor_user_id = ANY(%s)",
                # Use created users in the operation started above.
                (created_users,),
            )
            # Run “DELETE FROM demo_account_audit_events WHERE actor_user_id = ANY(%s) …”.
            connection.execute(
                # Remove the matching records from the demo_account_audit_events table. The WHERE
                # conditions decide which rows qualify. The driver receives the values for the placeholders
                # separately from the query text.
                "DELETE FROM demo_account_audit_events "
                "WHERE actor_user_id = ANY(%s) OR target_user_id = ANY(%s)",
                # Use created users and created users in the operation started above.
                (created_users, created_users),
            )
            # Run a database deletion involving ticket assignment audit events, tickets.
            connection.execute(
                # Remove the matching records from the ticket_assignment_audit_events table. The WHERE
                # conditions decide which rows qualify. The driver receives the values for the placeholders
                # separately from the query text.
                """DELETE FROM ticket_assignment_audit_events
                   WHERE actor_user_id = ANY(%s)
                      OR previous_support_user_id = ANY(%s)
                      OR new_support_user_id = ANY(%s)
                      OR ticket_id IN (
                          SELECT ticket_id FROM tickets
                          WHERE owner_user_id = ANY(%s) OR created_by_user_id = ANY(%s)
                             OR assignee_user_id = ANY(%s)
                      )""",
                # Use a group of 6 items in the operation started above.
                (created_users, created_users, created_users, created_users, created_users, created_users),
            )
            # Run “DELETE FROM ticket_support_user_grants WHERE support_user_id = ANY(%…”.
            connection.execute(
                # Remove the matching records from the ticket_support_user_grants table. The WHERE
                # conditions decide which rows qualify. The driver receives the values for the placeholders
                # separately from the query text.
                "DELETE FROM ticket_support_user_grants "
                "WHERE support_user_id = ANY(%s) OR designated_by_user_id = ANY(%s)",
                # Use created users and created users in the operation started above.
                (created_users, created_users),
            )
            # Run “DELETE FROM ticket_comments WHERE author_user_id = ANY(%s)”.
            connection.execute("DELETE FROM ticket_comments WHERE author_user_id = ANY(%s)", (created_users,))
            # Run “DELETE FROM ticket_comments WHERE ticket_id IN (SELECT ticket_id FRO…”.
            connection.execute(
                # Remove the matching records from the ticket_comments table. The WHERE conditions decide
                # which rows qualify. The driver receives the values for the placeholders separately from
                # the query text.
                "DELETE FROM ticket_comments WHERE ticket_id IN "
                "(SELECT ticket_id FROM tickets WHERE owner_user_id = ANY(%s) "
                "OR created_by_user_id = ANY(%s) OR assignee_user_id = ANY(%s))",
                # Use created users and created users and created users in the operation started above.
                (created_users, created_users, created_users),
            )
            # Run “DELETE FROM tickets WHERE owner_user_id = ANY(%s) OR created_by_user…”.
            connection.execute(
                # Remove the matching records from the tickets table. The WHERE conditions decide which
                # rows qualify. The driver receives the values for the placeholders separately from the
                # query text.
                "DELETE FROM tickets WHERE owner_user_id = ANY(%s) "
                "OR created_by_user_id = ANY(%s) OR assignee_user_id = ANY(%s)",
                # Use created users and created users and created users in the operation started above.
                (created_users, created_users, created_users),
            )
            # Run “DELETE FROM user_roles WHERE user_id = ANY(%s)”.
            connection.execute("DELETE FROM user_roles WHERE user_id = ANY(%s)", (created_users,))
            # Run “DELETE FROM users WHERE user_id = ANY(%s)”.
            connection.execute("DELETE FROM users WHERE user_id = ANY(%s)", (created_users,))
        # Continue here if created roles.
        if created_roles:
            # Run “DELETE FROM roles WHERE role_id = ANY(%s)”.
            connection.execute("DELETE FROM roles WHERE role_id = ANY(%s)", (created_roles,))
        # Close connection.
        connection.close()


# Apply fixture from pytest to client.
@pytest.fixture
# Work with client.
def client():
    # Use app from the project’s main file.
    from app.main import app

    # Open or temporarily use test client using app as test client for the indented steps, then clean up on exit.
    with TestClient(app) as test_client:
        # Hand over test client and resume here when it is finished.
        yield test_client


# Apply fixture from pytest to make user.
@pytest.fixture
# Make user.
def make_user(db):
    # Create.
    def create(role_key: str, *, active: bool = True, synthetic: bool = True) -> dict:
        # Save “connection” in db as connection.
        connection = db["connection"]
        # Save a random unique ID as user ID.
        user_id = uuid4()
        # Save the part of hex from a random unique ID from the beginning up to 12 as suffix.
        suffix = uuid4().hex[:12]
        # Save text combining “test-” with suffix as identity.
        identity = f"test-{suffix}.demo"
        # Save one result row from the result of running “SELECT role_id FROM roles WHERE role_key = %s” with role key as role.
        role = connection.execute(
            # Use “SELECT role_id FROM roles WHERE role_key = %s” in the operation started above.
            "SELECT role_id FROM roles WHERE role_key = %s", (role_key,)
        ).fetchone()
        # Continue here if the check for role fails.
        if not role:
            # Save a random unique ID as role ID.
            role_id = uuid4()
            # Run “INSERT INTO roles (role_id, role_key, display_name) VALUES (%s, %s, …”.
            connection.execute(
                # Add a row to the roles table. The driver receives the values for the placeholders
                # separately from the query text.
                "INSERT INTO roles (role_id, role_key, display_name) VALUES (%s, %s, %s)",
                # Use role ID and role key and text combining “Test” with role key in the operation started above.
                (role_id, role_key, f"Test {role_key}"),
            )
            # Append role ID to “created_roles” in db.
            db["created_roles"].append(role_id)
        # Use this path when none of the preceding conditions matched.
        else:
            # Save “role_id” in role as role ID.
            role_id = role["role_id"]
        # Run a database insert involving users.
        connection.execute(
            # Add a row to the users table. The driver receives the values for the placeholders separately
            # from the query text.
            """INSERT INTO users (
                   user_id, identity_subject, display_name, email, password_hash,
                   is_active, is_synthetic
               ) VALUES (%s, %s, %s, %s, %s, %s, %s)""",
            # Use a group of 7 items in the operation started above.
            (
                # Use user ID in the operation started above.
                user_id,
                # Use identity in the operation started above.
                identity,
                # Use text combining “Test User” with suffix in the operation started above.
                f"Test User {suffix}",
                # Use text combining “@example.test” with identity in the operation started above.
                f"{identity}@example.test",
                # Use hash using password on hasher in the operation started above.
                _hasher.hash(_PASSWORD),
                # Use active in the operation started above.
                active,
                # Use synthetic in the operation started above.
                synthetic,
            ),
        )
        # Run “INSERT INTO user_roles (user_id, role_id) VALUES (%s, %s)”.
        connection.execute(
            # Add a row to the user_roles table. The driver receives the values for the placeholders
            # separately from the query text.
            "INSERT INTO user_roles (user_id, role_id) VALUES (%s, %s)",
            # Use user ID and role ID in the operation started above.
            (user_id, role_id),
        )
        # Append user ID to “created_users” in db.
        db["created_users"].append(user_id)
        # Return a record with “user_id”, “identity_subject”, “password”, “role” and more fields to the caller.
        return {
            # Put user ID in the “user_id” field.
            "user_id": user_id,
            # Put identity in the “identity_subject” field.
            "identity_subject": identity,
            # Put password in the “password” field.
            "password": _PASSWORD,
            # Put role key in the “role” field.
            "role": role_key,
            # Put synthetic in the “synthetic” field.
            "synthetic": synthetic,
        }

    # Return create to the caller.
    return create


# Apply fixture from pytest to make ticket.
@pytest.fixture
# Make ticket.
def make_ticket(db, make_user):
    # Create.
    def create(owner: dict, *, subject: str = "Synthetic test issue", assignee=None, designated=None) -> dict:
        # Save “connection” in db as connection.
        connection = db["connection"]
        # Save a random unique ID as ticket ID.
        ticket_id = uuid4()
        # Save text combining “TST-” with the part of hex from ticket ID from the beginning up to 12 in uppercase as ticket number.
        ticket_number = f"TST-{ticket_id.hex[:12].upper()}"
        # Run a database insert involving tickets.
        connection.execute(
            # Add a row to the tickets table. The driver receives the values for the placeholders
            # separately from the query text.
            """INSERT INTO tickets (
                   ticket_id, ticket_number, created_by_user_id, owner_user_id,
                   assignee_user_id, subject, description, status
               ) VALUES (%s, %s, %s, %s, %s, %s, %s, 'open')""",
            # Use a group of 7 items in the operation started above.
            (
                # Use ticket ID in the operation started above.
                ticket_id,
                # Use ticket number in the operation started above.
                ticket_number,
                # Use “user_id” in owner in the operation started above.
                owner["user_id"],
                # Use “user_id” in owner in the operation started above.
                owner["user_id"],
                # Use “user_id” in assignee when assignee, otherwise no value in the operation started above.
                assignee["user_id"] if assignee else None,
                # Use subject in the operation started above.
                subject,
                # Use “Synthetic test description” in the operation started above.
                "Synthetic test description",
            ),
        )
        # Continue here if designated.
        if designated:
            # Run a database insert involving ticket support user grants.
            connection.execute(
                # Add a row to the ticket_support_user_grants table. The driver receives the values for the
                # placeholders separately from the query text.
                """INSERT INTO ticket_support_user_grants (
                       ticket_id, support_user_id, designated_by_user_id
                   ) VALUES (%s, %s, %s)""",
                # Use ticket ID and “user_id” in designated and “user_id” in owner in the operation started above.
                (ticket_id, designated["user_id"], owner["user_id"]),
            )
        # Return a record with “ticket_id”, “ticket_number” to the caller.
        return {"ticket_id": ticket_id, "ticket_number": ticket_number}

    # Return create to the caller.
    return create


# Apply fixture from pytest to login as.
@pytest.fixture
# Work with login as.
def login_as(client):
    # Work with login.
    def login(user: dict) -> dict:
        # Save a GET request from client to “/auth/csrf” as CSRF.
        csrf = client.get("/auth/csrf")
        # Expect HTTP 200, which means this request succeeded and can return a response body.
        assert csrf.status_code == 200
        # Save post using “/auth/login” on client as response.
        response = client.post(
            # Use “/auth/login” in the operation started above.
            "/auth/login",
            # Give this call a record with “identity_subject”, “password” for JSON.
            json={"identity_subject": user["identity_subject"], "password": user["password"]},
            # Give this call a record with “X-CSRF-Token” for headers.
            headers={"X-CSRF-Token": csrf.json()["csrf_token"]},
        )
        # Expect HTTP 200, which means this request succeeded and can return a response body.
        assert response.status_code == 200, response.text
        # Return JSON on response to the caller.
        return response.json()

    # Return login to the caller.
    return login


# Create a route-owned target that test teardown can safely remove.
def create_synthetic_user(connection, db, role_key: str, identity: str | None = None) -> tuple[UUID, str, str]:
    """Create a route-owned target that test teardown can safely remove."""
    # Save a random unique ID as user ID.
    user_id = uuid4()
    # Save identity or text combining “target-” with the part of hex from a random unique ID from the beginning up to 12 as identity.
    identity = identity or f"target-{uuid4().hex[:12]}.demo"
    # Save one result row from the result of running “SELECT role_id FROM roles WHERE role_key = %s” with role key as role.
    role = connection.execute("SELECT role_id FROM roles WHERE role_key = %s", (role_key,)).fetchone()
    # Run a database insert involving users.
    connection.execute(
        # Add a row to the users table. The driver receives the values for the placeholders separately from
        # the query text.
        """INSERT INTO users (
               user_id, identity_subject, display_name, email, password_hash,
               is_active, is_synthetic
           ) VALUES (%s, %s, %s, %s, %s, TRUE, TRUE)""",
        # Use a group of 5 items in the operation started above.
        (user_id, identity, "Synthetic API Target", f"{identity}@example.test", _hasher.hash(_PASSWORD)),
    )
    # Run “INSERT INTO user_roles (user_id, role_id) VALUES (%s, %s)”.
    connection.execute("INSERT INTO user_roles (user_id, role_id) VALUES (%s, %s)", (user_id, role["role_id"]))
    # Append user ID to “created_users” in db.
    db["created_users"].append(user_id)
    # Return user ID and identity and password to the caller.
    return user_id, identity, _PASSWORD
