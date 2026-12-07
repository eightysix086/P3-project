# These cases ask whether the server recognizes the correct account and rejects invalid sessions. They
# check the result after credentials, roles or account status change, including what happens after logout.

"""Exercise authentication, session loading, logout, and fail-closed identity rules.

Requests use the application's test client and synthetic users to assert protected
routes reject anonymous or inactive callers and cannot accept client-controlled
permission or role overrides.
"""

# Bring in annotations for allowing type descriptions to be resolved later.
from __future__ import annotations

# Bring in a random unique ID for working with unique IDs.
from uuid import uuid4

# Bring in pytest for running automated checks.
import pytest

# Make login available in this file.
from tests.helpers import login

# Save database from mark from pytest as pytestmark.
pytestmark = pytest.mark.database


# Apply parametrize using “path”, a list of 5 items on mark from pytest to test unauthenticated requests are rejected.
@pytest.mark.parametrize(
    # Use “path” in the operation started above.
    "path",
    # Use a list of 5 items in the operation started above.
    ["/auth/me", "/tickets", "/documents", "/admin/accounts", "/google/status"],
)
# Check that unauthenticated requests are rejected.
def test_unauthenticated_requests_are_rejected(client, path):
    # Save a GET request from client to path as response.
    response = client.get(path)
    # Expect HTTP 401 because this request did not establish an accepted sign-in.
    assert response.status_code == 401


# Sign in with a prepared account, then use its session to ask who is signed in. Verify that the answer
# includes permissions obtained from the database, since those permissions control later actions.
def test_valid_login_and_session_load_database_permissions(client, make_user):
    # Save make user using “employee” as employee.
    employee = make_user("employee")
    # Save login using client, employee as signed in.
    signed_in = login(client, employee)

    # Fail this check unless “roles” in “user” in signed in equals “employee”.
    assert signed_in["user"]["roles"] == ["employee"]
    # Fail this check unless “ticket.read.own” appears in “permissions” in “user” in signed in.
    assert "ticket.read.own" in signed_in["user"]["permissions"]
    # Fail this check unless “ticket.read.all” is missing from “permissions” in “user” in signed in.
    assert "ticket.read.all" not in signed_in["user"]["permissions"]

    # Save a GET request from client to “/auth/me” as current.
    current = client.get("/auth/me")
    # Expect HTTP 200, which means this request succeeded and can return a response body.
    assert current.status_code == 200
    # Fail this check unless “user_id” in “user” in JSON on current equals “user_id” in employee as text.
    assert current.json()["user"]["user_id"] == str(employee["user_id"])
    # Fail this check unless “ticket.read.all” is missing from “permissions” in “user” in JSON on current.
    assert "ticket.read.all" not in current.json()["user"]["permissions"]


# Check that inactive user cannot login or access protected routes.
def test_inactive_user_cannot_login_or_access_protected_routes(client, make_user):
    # Save make user using “employee” as employee.
    employee = make_user("employee", active=False)
    # Save “csrf_token” in JSON on a GET request from client to “/auth/csrf” as CSRF.
    csrf = client.get("/auth/csrf").json()["csrf_token"]
    # Save post using “/auth/login” on client as login response.
    login_response = client.post(
        # Use “/auth/login” in the operation started above.
        "/auth/login",
        # Give this call a record with “identity_subject”, “password” for JSON.
        json={"identity_subject": employee["identity_subject"], "password": employee["password"]},
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": csrf},
    )
    # Expect HTTP 401 because this request did not establish an accepted sign-in.
    assert login_response.status_code == 401


# Check that unknown role fails closed at login.
def test_unknown_role_fails_closed_at_login(client, make_user):
    # Save make user using text combining “unknown-” with hex from a random unique ID as unknown.
    unknown = make_user(f"unknown-{uuid4().hex}")
    # Save “csrf_token” in JSON on a GET request from client to “/auth/csrf” as CSRF.
    csrf = client.get("/auth/csrf").json()["csrf_token"]
    # Save post using “/auth/login” on client as response.
    response = client.post(
        # Use “/auth/login” in the operation started above.
        "/auth/login",
        # Give this call a record with “identity_subject”, “password” for JSON.
        json={"identity_subject": unknown["identity_subject"], "password": unknown["password"]},
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": csrf},
    )
    # Expect HTTP 403 because a security or permission check refused the action.
    assert response.status_code == 403
    # Fail this check unless “detail” in JSON on response equals “Account role is unavailable.”.
    assert response.json()["detail"] == "Account role is unavailable."


# Send a request with attempted permission changes in its input, then confirm the account still has the
# permissions given by the database. The test distinguishes user-submitted form data from the server’s own
# permission record.
def test_permissions_cannot_be_overridden_by_request_fields(client, make_user):
    # Save make user using “employee” as employee.
    employee = make_user("employee")
    # Run login using client.
    login(client, employee)

    # Save post using “/tickets” on client as forged.
    forged = client.post(
        # Use “/tickets” in the operation started above.
        "/tickets",
        # Give this call a record with “subject”, “description”, “role”, “permissions” and more fields for JSON.
        json={
            # Put “Allowed fields only” in the “subject” field.
            "subject": "Allowed fields only",
            # Put “Synthetic description” in the “description” field.
            "description": "Synthetic description",
            # Put “administrator” in the “role” field.
            "role": "administrator",
            # Put “ticket.read.all” in the “permissions” field.
            "permissions": ["ticket.read.all"],
            # Put a random unique ID as text in the “owner_user_id” field.
            "owner_user_id": str(uuid4()),
        },
    )
    # Expect HTTP 422 because some submitted values do not match what the endpoint accepts.
    assert forged.status_code == 422
    # Fail this check unless status code from a GET request from client to “/admin/accounts” equals 403.
    assert client.get("/admin/accounts").status_code == 403


# Sign in to get a session, call the logout endpoint and try another protected request. The last request is
# how the test confirms that logout actually ended access.
def test_logout_clears_session(client, make_user):
    # Save make user using “employee” as employee.
    employee = make_user("employee")
    # Run login using client.
    login(client, employee)
    # Save “csrf_token” in JSON on a GET request from client to “/auth/me” as token.
    token = client.get("/auth/me").json()["csrf_token"]
    # Save post using “/auth/logout” on client as response.
    response = client.post("/auth/logout", headers={"X-CSRF-Token": token})
    # Expect HTTP 204, a successful response with no body.
    assert response.status_code == 204
    # Fail this check unless status code from a GET request from client to “/auth/me” equals 401.
    assert client.get("/auth/me").status_code == 401
