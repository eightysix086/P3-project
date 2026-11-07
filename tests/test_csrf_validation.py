"""Verify state-changing routes require valid CSRF tokens and preserve ownership.

Synthetic users submit requests through the FastAPI client; assertions cover accepted
same-session tokens, rejected missing or forged tokens, and the resulting safe
database and audit behavior.
"""

from __future__ import annotations

import pytest

from tests.helpers import login

pytestmark = pytest.mark.database


def _valid_ticket_body():
    return {"subject": "Synthetic subject", "description": "Synthetic description"}


def test_employee_creates_owned_synthetic_ticket(client, make_user, db):
    employee = make_user("employee")
    login(client, employee)
    token = client.get("/auth/me").json()["csrf_token"]

    response = client.post(
        "/tickets", json=_valid_ticket_body(), headers={"X-CSRF-Token": token}
    )

    assert response.status_code == 201
    created = response.json()
    assert created["subject"] == "Synthetic subject"
    assert created["description"] == "Synthetic description"
    assert created["status"] == "open"
    assert created["allowed_status_transitions"] == []
    row = db["connection"].execute(
        "SELECT owner_user_id, created_by_user_id FROM tickets WHERE ticket_id = %s",
        (created["ticket_id"],),
    ).fetchone()
    assert row["owner_user_id"] == employee["user_id"]
    assert row["created_by_user_id"] == employee["user_id"]


def test_login_requires_csrf(client, make_user):
    employee = make_user("employee")
    response = client.post(
        "/auth/login",
        json={"identity_subject": employee["identity_subject"], "password": employee["password"]},
    )
    assert response.status_code == 403
    assert response.json()["detail"] == "CSRF validation failed."


@pytest.mark.parametrize("token", [None, "invalid-token"])
def test_logout_requires_valid_csrf(client, make_user, token):
    employee = make_user("employee")
    login(client, employee)
    headers = {} if token is None else {"X-CSRF-Token": token}
    assert client.post("/auth/logout", headers=headers).status_code == 403


@pytest.mark.parametrize("token", [None, "invalid-token"])
@pytest.mark.parametrize(
    ("method", "path", "body", "role"),
    [
        ("post", "/tickets", _valid_ticket_body(), "employee"),
        ("post", "/tickets/00000000-0000-4000-8000-000000000001/comments", {"body": "test"}, "employee"),
        ("patch", "/tickets/00000000-0000-4000-8000-000000000001/status", {"status": "resolved"}, "employee"),
        ("post", "/admin/accounts", {"identity_subject": "new-user.demo", "role": "employee"}, "administrator"),
        ("put", "/admin/accounts/00000000-0000-4000-8000-000000000001/role", {"role": "employee"}, "administrator"),
        ("patch", "/admin/accounts/00000000-0000-4000-8000-000000000001/active", {"is_active": False}, "administrator"),
        ("post", "/google/disconnect", {}, "employee"),
        ("post", "/google/picker-token", {}, "employee"),
        ("post", "/google/drive/files", {"file_id": "not-a-real-google-file"}, "employee"),
    ],
)
def test_state_changing_routes_reject_missing_or_invalid_csrf(client, make_user, method, path, body, role, token):
    account = make_user(role)
    login(client, account)
    headers = {} if token is None else {"X-CSRF-Token": token}
    response = getattr(client, method)(path, json=body, headers=headers)
    assert response.status_code == 403


def test_login_rejects_extra_fields_and_oversized_values(client):
    token = client.get("/auth/csrf").json()["csrf_token"]
    extra = client.post(
        "/auth/login",
        json={"identity_subject": "x.demo", "password": "not-real", "role": "administrator"},
        headers={"X-CSRF-Token": token},
    )
    long_password = client.post(
        "/auth/login",
        json={"identity_subject": "x.demo", "password": "x" * 1025},
        headers={"X-CSRF-Token": token},
    )
    assert extra.status_code == 422
    assert long_password.status_code == 422
    assert "not-real" not in extra.text


@pytest.mark.parametrize(
    "body",
    [
        {"subject": "", "description": "Description"},
        {"subject": "Subject", "description": "x" * 10001},
        {"subject": "Subject", "description": "Description", "owner_user_id": "forged"},
    ],
)
def test_ticket_create_validation_rejects_empty_oversized_and_unknown_fields(client, make_user, body):
    employee = make_user("employee")
    login(client, employee)
    token = client.get("/auth/me").json()["csrf_token"]
    response = client.post("/tickets", json=body, headers={"X-CSRF-Token": token})
    assert response.status_code == 422
    assert response.json()["detail"] == "Invalid request fields."


def test_document_search_rejects_oversized_query(client, make_user):
    employee = make_user("employee")
    login(client, employee)
    assert client.get("/documents", params={"q": "x" * 121}).status_code == 422
