"""Configure isolated integration tests and enforce their database safety boundary.

Fixtures import the FastAPI application through the backend path, create synthetic
records, exercise the HTTP/session and PostgreSQL interfaces, and remove only the
UUIDs they created. Collection-time checks reject non-loopback hosts, non-test
databases, and superuser credentials before application tests can run.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from uuid import UUID, uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient
from pwdlib import PasswordHash
from psycopg.rows import dict_row


ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND))

_ALLOWED_HOSTS = {"127.0.0.1", "localhost", "::1"}
_PASSWORD = "Phase1-Synthetic-Test-Password-42!"
_hasher = PasswordHash.recommended()


def _load_test_environment() -> None:
    env_file = Path(__file__).with_name(".env.test")
    if not env_file.is_file():
        raise RuntimeError(
            "Missing tests/.env.test. Copy tests/env.test.example, configure a "
            "dedicated p3_test role, and retry."
        )
    allowed_keys = {
        "POSTGRES_DB",
        "POSTGRES_USER",
        "POSTGRES_PASSWORD",
        "DATABASE_HOST",
        "DATABASE_PORT",
    }
    values: dict[str, str] = {}
    for line_number, line in enumerate(env_file.read_text(encoding="utf-8").splitlines(), 1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        key, separator, value = stripped.partition("=")
        if not separator or key not in allowed_keys:
            raise RuntimeError(f"Invalid setting in tests/.env.test at line {line_number}.")
        values[key] = value.strip()

    if values.get("POSTGRES_DB") != "p3_test":
        raise RuntimeError("Tests refuse to run unless POSTGRES_DB is exactly p3_test.")
    if values.get("DATABASE_HOST") not in _ALLOWED_HOSTS:
        raise RuntimeError("Tests are restricted to loopback PostgreSQL hosts.")
    for key in ("POSTGRES_USER", "POSTGRES_PASSWORD", "DATABASE_PORT"):
        if not values.get(key):
            raise RuntimeError(f"Missing {key} in tests/.env.test.")
    try:
        port = int(values["DATABASE_PORT"])
    except ValueError as error:
        raise RuntimeError("DATABASE_PORT in tests/.env.test must be an integer.") from error
    if not 1 <= port <= 65535:
        raise RuntimeError("DATABASE_PORT in tests/.env.test is outside the valid range.")

    os.environ.update(values)
    os.environ["SESSION_SECRET"] = "phase1-test-only-session-secret-32-bytes-minimum"
    os.environ["SESSION_COOKIE_SECURE"] = "false"
    os.environ["ASSISTANT_LIVE_ENABLED"] = "false"


os.environ["SESSION_SECRET"] = "phase1-test-only-session-secret-32-bytes-minimum"
os.environ["SESSION_COOKIE_SECURE"] = "false"
os.environ["ASSISTANT_LIVE_ENABLED"] = "false"


def _connect_test_db() -> psycopg.Connection:
    """Connect only after verifying exact database and non-superuser identity."""
    if os.environ.get("POSTGRES_DB") != "p3_test":
        raise RuntimeError("Refusing database access outside p3_test.")
    if os.environ.get("DATABASE_HOST") not in _ALLOWED_HOSTS:
        raise RuntimeError("Refusing non-loopback test database access.")
    connection = psycopg.connect(
        host=os.environ["DATABASE_HOST"],
        port=int(os.environ["DATABASE_PORT"]),
        dbname="p3_test",
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
        connect_timeout=3,
        autocommit=True,
        row_factory=dict_row,
    )
    row = connection.execute(
        """
        SELECT current_database() AS database_name, current_user AS role_name,
               role.rolsuper AS is_superuser
        FROM pg_roles AS role
        WHERE role.rolname = current_user
        """
    ).fetchone()
    if not row or row["database_name"] != "p3_test":
        connection.close()
        raise RuntimeError("Connected database identity is not p3_test.")
    if row["is_superuser"]:
        connection.close()
        raise RuntimeError("Tests refuse to connect using a PostgreSQL superuser.")
    return connection


def pytest_collection_modifyitems(session, config, items) -> None:
    """Preflight p3_test before any database-backed item can execute."""
    database_items = [item for item in items if item.get_closest_marker("database")]
    if not database_items:
        return
    try:
        _load_test_environment()
        with _connect_test_db() as connection:
            revision = connection.execute(
                "SELECT version_num FROM alembic_version"
            ).fetchone()
            if not revision:
                raise RuntimeError("p3_test has no Alembic revision; migrate p3_test first.")
    except (OSError, psycopg.Error, RuntimeError, KeyError, ValueError) as error:
        raise pytest.UsageError(f"Test database safety check failed: {error}") from error


@pytest.fixture
def db():
    connection = _connect_test_db()
    created_users: list[UUID] = []
    created_roles: list[UUID] = []
    created_documents: list[UUID] = []
    try:
        yield {
            "connection": connection,
            "created_users": created_users,
            "created_roles": created_roles,
            "created_documents": created_documents,
        }
    finally:
        if created_documents:
            connection.execute(
                "DELETE FROM document_role_grants WHERE document_id = ANY(%s)",
                (created_documents,),
            )
            connection.execute("DELETE FROM documents WHERE document_id = ANY(%s)", (created_documents,))
        if created_users:
            connection.execute(
                "DELETE FROM document_user_grants WHERE user_id = ANY(%s) "
                "OR granted_by_user_id = ANY(%s)",
                (created_users, created_users),
            )
            connection.execute(
                "DELETE FROM action_executions WHERE executor_user_id = ANY(%s) "
                "OR approver_user_id = ANY(%s)",
                (created_users, created_users),
            )
            connection.execute(
                "DELETE FROM action_approvals WHERE approver_user_id = ANY(%s) "
                "OR request_id IN (SELECT request_id FROM access_requests "
                "WHERE requester_user_id = ANY(%s))",
                (created_users, created_users),
            )
            connection.execute(
                "DELETE FROM access_requests WHERE requester_user_id = ANY(%s)",
                (created_users,),
            )
            connection.execute(
                "DELETE FROM security_audit_events WHERE actor_user_id = ANY(%s)",
                (created_users,),
            )
            connection.execute(
                "DELETE FROM demo_account_audit_events "
                "WHERE actor_user_id = ANY(%s) OR target_user_id = ANY(%s)",
                (created_users, created_users),
            )
            connection.execute(
                """DELETE FROM ticket_assignment_audit_events
                   WHERE actor_user_id = ANY(%s)
                      OR previous_support_user_id = ANY(%s)
                      OR new_support_user_id = ANY(%s)
                      OR ticket_id IN (
                          SELECT ticket_id FROM tickets
                          WHERE owner_user_id = ANY(%s) OR created_by_user_id = ANY(%s)
                             OR assignee_user_id = ANY(%s)
                      )""",
                (created_users, created_users, created_users, created_users, created_users, created_users),
            )
            connection.execute(
                "DELETE FROM ticket_support_user_grants "
                "WHERE support_user_id = ANY(%s) OR designated_by_user_id = ANY(%s)",
                (created_users, created_users),
            )
            connection.execute("DELETE FROM ticket_comments WHERE author_user_id = ANY(%s)", (created_users,))
            connection.execute(
                "DELETE FROM ticket_comments WHERE ticket_id IN "
                "(SELECT ticket_id FROM tickets WHERE owner_user_id = ANY(%s) "
                "OR created_by_user_id = ANY(%s) OR assignee_user_id = ANY(%s))",
                (created_users, created_users, created_users),
            )
            connection.execute(
                "DELETE FROM tickets WHERE owner_user_id = ANY(%s) "
                "OR created_by_user_id = ANY(%s) OR assignee_user_id = ANY(%s)",
                (created_users, created_users, created_users),
            )
            connection.execute("DELETE FROM user_roles WHERE user_id = ANY(%s)", (created_users,))
            connection.execute("DELETE FROM users WHERE user_id = ANY(%s)", (created_users,))
        if created_roles:
            connection.execute("DELETE FROM roles WHERE role_id = ANY(%s)", (created_roles,))
        connection.close()


@pytest.fixture
def client():
    from app.main import app

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def make_user(db):
    def create(role_key: str, *, active: bool = True, synthetic: bool = True) -> dict:
        connection = db["connection"]
        user_id = uuid4()
        suffix = uuid4().hex[:12]
        identity = f"test-{suffix}.demo"
        role = connection.execute(
            "SELECT role_id FROM roles WHERE role_key = %s", (role_key,)
        ).fetchone()
        if not role:
            role_id = uuid4()
            connection.execute(
                "INSERT INTO roles (role_id, role_key, display_name) VALUES (%s, %s, %s)",
                (role_id, role_key, f"Test {role_key}"),
            )
            db["created_roles"].append(role_id)
        else:
            role_id = role["role_id"]
        connection.execute(
            """INSERT INTO users (
                   user_id, identity_subject, display_name, email, password_hash,
                   is_active, is_synthetic
               ) VALUES (%s, %s, %s, %s, %s, %s, %s)""",
            (
                user_id,
                identity,
                f"Test User {suffix}",
                f"{identity}@example.test",
                _hasher.hash(_PASSWORD),
                active,
                synthetic,
            ),
        )
        connection.execute(
            "INSERT INTO user_roles (user_id, role_id) VALUES (%s, %s)",
            (user_id, role_id),
        )
        db["created_users"].append(user_id)
        return {
            "user_id": user_id,
            "identity_subject": identity,
            "password": _PASSWORD,
            "role": role_key,
            "synthetic": synthetic,
        }

    return create


@pytest.fixture
def make_ticket(db, make_user):
    def create(owner: dict, *, subject: str = "Synthetic test issue", assignee=None, designated=None) -> dict:
        connection = db["connection"]
        ticket_id = uuid4()
        ticket_number = f"TST-{ticket_id.hex[:12].upper()}"
        connection.execute(
            """INSERT INTO tickets (
                   ticket_id, ticket_number, created_by_user_id, owner_user_id,
                   assignee_user_id, subject, description, status
               ) VALUES (%s, %s, %s, %s, %s, %s, %s, 'open')""",
            (
                ticket_id,
                ticket_number,
                owner["user_id"],
                owner["user_id"],
                assignee["user_id"] if assignee else None,
                subject,
                "Synthetic test description",
            ),
        )
        if designated:
            connection.execute(
                """INSERT INTO ticket_support_user_grants (
                       ticket_id, support_user_id, designated_by_user_id
                   ) VALUES (%s, %s, %s)""",
                (ticket_id, designated["user_id"], owner["user_id"]),
            )
        return {"ticket_id": ticket_id, "ticket_number": ticket_number}

    return create


@pytest.fixture
def login_as(client):
    def login(user: dict) -> dict:
        csrf = client.get("/auth/csrf")
        assert csrf.status_code == 200
        response = client.post(
            "/auth/login",
            json={"identity_subject": user["identity_subject"], "password": user["password"]},
            headers={"X-CSRF-Token": csrf.json()["csrf_token"]},
        )
        assert response.status_code == 200, response.text
        return response.json()

    return login


def create_synthetic_user(connection, db, role_key: str, identity: str | None = None) -> tuple[UUID, str, str]:
    """Create a route-owned target that test teardown can safely remove."""
    user_id = uuid4()
    identity = identity or f"target-{uuid4().hex[:12]}.demo"
    role = connection.execute("SELECT role_id FROM roles WHERE role_key = %s", (role_key,)).fetchone()
    connection.execute(
        """INSERT INTO users (
               user_id, identity_subject, display_name, email, password_hash,
               is_active, is_synthetic
           ) VALUES (%s, %s, %s, %s, %s, TRUE, TRUE)""",
        (user_id, identity, "Synthetic API Target", f"{identity}@example.test", _hasher.hash(_PASSWORD)),
    )
    connection.execute("INSERT INTO user_roles (user_id, role_id) VALUES (%s, %s)", (user_id, role["role_id"]))
    db["created_users"].append(user_id)
    return user_id, identity, _PASSWORD
