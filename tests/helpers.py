"""Small HTTP and SQL helpers shared by tests of the application modules.

The login helper obtains the application's CSRF token before asserting a successful
session response; the permission helper reads effective role permissions directly
from the isolated test database so endpoint assertions can verify authorization
state without changing production code.
"""

from __future__ import annotations

from uuid import UUID

from fastapi.testclient import TestClient


def login(client: TestClient, user: dict) -> dict:
    """Authenticate a synthetic user through the same CSRF-protected API as clients."""
    csrf = client.get("/auth/csrf").json()["csrf_token"]
    response = client.post(
        "/auth/login",
        json={"identity_subject": user["identity_subject"], "password": user["password"]},
        headers={"X-CSRF-Token": csrf},
    )
    assert response.status_code == 200, response.text
    return response.json()


def raw_user_permissions(db, user_id: UUID) -> set[str]:
    """Return active permissions resolved from the test database's role assignments."""
    row = db["connection"].execute(
        """SELECT COALESCE(array_agg(DISTINCT p.permission_key)
                    FILTER (WHERE p.permission_key IS NOT NULL), ARRAY[]::text[]) AS keys
           FROM users AS u
           LEFT JOIN user_roles AS ur ON ur.user_id = u.user_id
           LEFT JOIN roles AS r ON r.role_id = ur.role_id AND r.is_active
           LEFT JOIN role_permissions AS rp ON rp.role_id = r.role_id
           LEFT JOIN permissions AS p ON p.permission_id = rp.permission_id
           WHERE u.user_id = %s GROUP BY u.user_id""",
        (user_id,),
    ).fetchone()
    return set(row["keys"])
