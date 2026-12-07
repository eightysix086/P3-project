# These helper functions let tests perform the same repeated setup steps, such as getting a session token
# and signing in through the HTTP endpoints. Using the endpoints makes test requests follow the same
# session checks as the browser.

"""Small HTTP and SQL helpers shared by tests of the application modules.

The login helper obtains the application's CSRF token before asserting a successful
session response; the permission helper reads effective role permissions directly
from the isolated test database so endpoint assertions can verify authorization
state without changing production code.
"""

# Bring in annotations for allowing type descriptions to be resolved later.
from __future__ import annotations

# Bring in uuid for working with unique IDs.
from uuid import UUID

# Bring in test client for receiving web requests and sending responses.
from fastapi.testclient import TestClient


# Authenticate a synthetic user through the same CSRF-protected API as clients.
def login(client: TestClient, user: dict) -> dict:
    """Authenticate a synthetic user through the same CSRF-protected API as clients."""
    # Save “csrf_token” in JSON on a GET request from client to “/auth/csrf” as CSRF.
    csrf = client.get("/auth/csrf").json()["csrf_token"]
    # Save post using “/auth/login” on client as response.
    response = client.post(
        # Use “/auth/login” in the operation started above.
        "/auth/login",
        # Give this call a record with “identity_subject”, “password” for JSON.
        json={"identity_subject": user["identity_subject"], "password": user["password"]},
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": csrf},
    )
    # Expect HTTP 200, which means this request succeeded and can return a response body.
    assert response.status_code == 200, response.text
    # Return JSON on response to the caller.
    return response.json()


# Return active permissions resolved from the test database's role assignments.
def raw_user_permissions(db, user_id: UUID) -> set[str]:
    """Return active permissions resolved from the test database's role assignments."""
    # Save one result row from the result of running a database read involving users, user roles, roles, role permissions, permissions with user ID as row.
    row = db["connection"].execute(
        # Read matching data from the users table. The WHERE conditions decide which rows qualify. The
        # driver receives the values for the placeholders separately from the query text.
        """SELECT COALESCE(array_agg(DISTINCT p.permission_key)
                    FILTER (WHERE p.permission_key IS NOT NULL), ARRAY[]::text[]) AS keys
           FROM users AS u
           LEFT JOIN user_roles AS ur ON ur.user_id = u.user_id
           LEFT JOIN roles AS r ON r.role_id = ur.role_id AND r.is_active
           LEFT JOIN role_permissions AS rp ON rp.role_id = r.role_id
           LEFT JOIN permissions AS p ON p.permission_id = rp.permission_id
           WHERE u.user_id = %s GROUP BY u.user_id""",
        # Use user ID in the operation started above.
        (user_id,),
    ).fetchone()
    # Return the unique items in “keys” in row to the caller.
    return set(row["keys"])
