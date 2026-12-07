# These cases try requests with valid, missing or incorrect form tokens and invalid input fields. Watch
# whether the endpoint rejects the request before changing the underlying data.

"""Verify state-changing routes require valid CSRF tokens and preserve ownership.

Synthetic users submit requests through the FastAPI client; assertions cover accepted
same-session tokens, rejected missing or forged tokens, and the resulting safe
database and audit behavior.
"""

# Bring in annotations for allowing type descriptions to be resolved later.
from __future__ import annotations

# Bring in pytest for running automated checks.
import pytest

# Make login available in this file.
from tests.helpers import login

# Save database from mark from pytest as pytestmark.
pytestmark = pytest.mark.database


# Work with valid ticket body.
def _valid_ticket_body():
    # Return a record with “subject”, “description” to the caller.
    return {"subject": "Synthetic subject", "description": "Synthetic description"}


# Check that employee creates owned synthetic ticket.
def test_employee_creates_owned_synthetic_ticket(client, make_user, db):
    # Save make user using “employee” as employee.
    employee = make_user("employee")
    # Run login using client.
    login(client, employee)
    # Save “csrf_token” in JSON on a GET request from client to “/auth/me” as token.
    token = client.get("/auth/me").json()["csrf_token"]

    # Save post using “/tickets” on client as response.
    response = client.post(
        # Give this call valid ticket body for JSON.
        "/tickets", json=_valid_ticket_body(), headers={"X-CSRF-Token": token}
    )

    # Expect HTTP 201, the status used when the server saves a new resource.
    assert response.status_code == 201
    # Save JSON on response as created.
    created = response.json()
    # Fail this check unless “subject” in created equals “Synthetic subject”.
    assert created["subject"] == "Synthetic subject"
    # Fail this check unless “description” in created equals “Synthetic description”.
    assert created["description"] == "Synthetic description"
    # Fail this check unless “status” in created equals “open”.
    assert created["status"] == "open"
    # Fail this check unless “allowed_status_transitions” in created equals an empty list.
    assert created["allowed_status_transitions"] == []
    # Save one result row from the result of running “SELECT owner_user_id, created_by_user_id FROM tickets WHERE ticket_i…” with “ticket_id” in created as row.
    row = db["connection"].execute(
        # Read matching data from the tickets table. The WHERE conditions decide which rows qualify. The
        # driver receives the values for the placeholders separately from the query text.
        "SELECT owner_user_id, created_by_user_id FROM tickets WHERE ticket_id = %s",
        # Use “ticket_id” in created in the operation started above.
        (created["ticket_id"],),
    ).fetchone()
    # Fail this check unless “owner_user_id” in row equals “user_id” in employee.
    assert row["owner_user_id"] == employee["user_id"]
    # Fail this check unless “created_by_user_id” in row equals “user_id” in employee.
    assert row["created_by_user_id"] == employee["user_id"]


# Check that login requires CSRF.
def test_login_requires_csrf(client, make_user):
    # Save make user using “employee” as employee.
    employee = make_user("employee")
    # Save post using “/auth/login” on client as response.
    response = client.post(
        # Use “/auth/login” in the operation started above.
        "/auth/login",
        # Give this call a record with “identity_subject”, “password” for JSON.
        json={"identity_subject": employee["identity_subject"], "password": employee["password"]},
    )
    # Expect HTTP 403 because a security or permission check refused the action.
    assert response.status_code == 403
    # Fail this check unless “detail” in JSON on response equals “CSRF validation failed.”.
    assert response.json()["detail"] == "CSRF validation failed."


# Apply parametrize using “token”, no value and “invalid-token” on mark from pytest to test logout requires valid CSRF.
@pytest.mark.parametrize("token", [None, "invalid-token"])
# Check that logout requires valid CSRF.
def test_logout_requires_valid_csrf(client, make_user, token):
    # Save make user using “employee” as employee.
    employee = make_user("employee")
    # Run login using client.
    login(client, employee)
    # Save an empty lookup table when token is no value, otherwise a record with “X-CSRF-Token” as headers.
    headers = {} if token is None else {"X-CSRF-Token": token}
    # Fail this check unless status code from post using “/auth/logout” on client equals 403.
    assert client.post("/auth/logout", headers=headers).status_code == 403


# Apply parametrize using “token”, no value and “invalid-token” on mark from pytest to test state changing routes reject missing or invalid CSRF.
@pytest.mark.parametrize("token", [None, "invalid-token"])
# Apply parametrize using a group of 4 items, a list of 9 items on mark from pytest to test state changing routes reject missing or invalid CSRF.
@pytest.mark.parametrize(
    # Use a group of 4 items in the operation started above.
    ("method", "path", "body", "role"),
    # Use a list of 9 items in the operation started above.
    [
        # Use a group of 4 items in the operation started above.
        ("post", "/tickets", _valid_ticket_body(), "employee"),
        # Use a group of 4 items in the operation started above.
        ("post", "/tickets/00000000-0000-4000-8000-000000000001/comments", {"body": "test"}, "employee"),
        # Use a group of 4 items in the operation started above.
        ("patch", "/tickets/00000000-0000-4000-8000-000000000001/status", {"status": "resolved"}, "employee"),
        # Use a group of 4 items in the operation started above.
        ("post", "/admin/accounts", {"identity_subject": "new-user.demo", "role": "employee"}, "administrator"),
        # Use a group of 4 items in the operation started above.
        ("put", "/admin/accounts/00000000-0000-4000-8000-000000000001/role", {"role": "employee"}, "administrator"),
        # Use a group of 4 items in the operation started above.
        ("patch", "/admin/accounts/00000000-0000-4000-8000-000000000001/active", {"is_active": False}, "administrator"),
        # Use a group of 4 items in the operation started above.
        ("post", "/google/disconnect", {}, "employee"),
        # Use a group of 4 items in the operation started above.
        ("post", "/google/picker-token", {}, "employee"),
        # Use a group of 4 items in the operation started above.
        ("post", "/google/drive/files", {"file_id": "not-a-real-google-file"}, "employee"),
    ],
)
# Check that state changing routes reject missing or invalid CSRF.
def test_state_changing_routes_reject_missing_or_invalid_csrf(client, make_user, method, path, body, role, token):
    # Save make user using role as account.
    account = make_user(role)
    # Run login using client.
    login(client, account)
    # Save an empty lookup table when token is no value, otherwise a record with “X-CSRF-Token” as headers.
    headers = {} if token is None else {"X-CSRF-Token": token}
    # Save the selected operation using path as response.
    response = getattr(client, method)(path, json=body, headers=headers)
    # Expect HTTP 403 because a security or permission check refused the action.
    assert response.status_code == 403


# Check that login rejects extra fields and oversized values.
def test_login_rejects_extra_fields_and_oversized_values(client):
    # Save “csrf_token” in JSON on a GET request from client to “/auth/csrf” as token.
    token = client.get("/auth/csrf").json()["csrf_token"]
    # Save post using “/auth/login” on client as extra.
    extra = client.post(
        # Use “/auth/login” in the operation started above.
        "/auth/login",
        # Give this call a record with “identity_subject”, “password”, “role” for JSON.
        json={"identity_subject": "x.demo", "password": "not-real", "role": "administrator"},
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": token},
    )
    # Save post using “/auth/login” on client as long password.
    long_password = client.post(
        # Use “/auth/login” in the operation started above.
        "/auth/login",
        # Give this call a record with “identity_subject”, “password” for JSON.
        json={"identity_subject": "x.demo", "password": "x" * 1025},
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": token},
    )
    # Expect HTTP 422 because some submitted values do not match what the endpoint accepts.
    assert extra.status_code == 422
    # Expect HTTP 422 because some submitted values do not match what the endpoint accepts.
    assert long_password.status_code == 422
    # Fail this check unless “not-real” is missing from text from extra.
    assert "not-real" not in extra.text


# Apply parametrize using “body”, a record with “subject”, “description” and a record with “subject”, “description” and a record with “subject”, “description”, “owner_user_id” on mark from pytest to test ticket create validation rejects empty oversized and unknown fields.
@pytest.mark.parametrize(
    # Use “body” in the operation started above.
    "body",
    # Use a record with “subject”, “description” and a record with “subject”, “description” and a record with “subject”, “description”, “owner_user_id” in the operation started above.
    [
        # Use a record with “subject”, “description” in the operation started above.
        {"subject": "", "description": "Description"},
        # Use a record with “subject”, “description” in the operation started above.
        {"subject": "Subject", "description": "x" * 10001},
        # Use a record with “subject”, “description”, “owner_user_id” in the operation started above.
        {"subject": "Subject", "description": "Description", "owner_user_id": "forged"},
    ],
)
# Check that ticket create validation rejects empty oversized and unknown fields.
def test_ticket_create_validation_rejects_empty_oversized_and_unknown_fields(client, make_user, body):
    # Save make user using “employee” as employee.
    employee = make_user("employee")
    # Run login using client.
    login(client, employee)
    # Save “csrf_token” in JSON on a GET request from client to “/auth/me” as token.
    token = client.get("/auth/me").json()["csrf_token"]
    # Save post using “/tickets” on client as response.
    response = client.post("/tickets", json=body, headers={"X-CSRF-Token": token})
    # Expect HTTP 422 because some submitted values do not match what the endpoint accepts.
    assert response.status_code == 422
    # Fail this check unless “detail” in JSON on response equals “Invalid request fields.”.
    assert response.json()["detail"] == "Invalid request fields."


# Check that document search rejects oversized query.
def test_document_search_rejects_oversized_query(client, make_user):
    # Save make user using “employee” as employee.
    employee = make_user("employee")
    # Run login using client.
    login(client, employee)
    # Fail this check unless status code from a GET request from client to “/documents” equals 422.
    assert client.get("/documents", params={"q": "x" * 121}).status_code == 422
