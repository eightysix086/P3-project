"""Exercise authentication, session loading, logout, and fail-closed identity rules.

Requests use the application's test client and synthetic users to assert protected
routes reject anonymous or inactive callers and cannot accept client-controlled
permission or role overrides.
"""

from __future__ import annotations

from uuid import uuid4

import pytest

from tests.helpers import login

pytestmark = pytest.mark.database


@pytest.mark.parametrize(
    "path",
    ["/auth/me", "/tickets", "/documents", "/admin/accounts", "/google/status"],
)
def test_unauthenticated_requests_are_rejected(client, path):
    response = client.get(path)
    assert response.status_code == 401


def test_valid_login_and_session_load_database_permissions(client, make_user):
    employee = make_user("employee")
    signed_in = login(client, employee)

    assert signed_in["user"]["roles"] == ["employee"]
    assert "ticket.read.own" in signed_in["user"]["permissions"]
    assert "ticket.read.all" not in signed_in["user"]["permissions"]

    current = client.get("/auth/me")
    assert current.status_code == 200
    assert current.json()["user"]["user_id"] == str(employee["user_id"])
    assert "ticket.read.all" not in current.json()["user"]["permissions"]


def test_inactive_user_cannot_login_or_access_protected_routes(client, make_user):
    employee = make_user("employee", active=False)
    csrf = client.get("/auth/csrf").json()["csrf_token"]
    login_response = client.post(
        "/auth/login",
        json={"identity_subject": employee["identity_subject"], "password": employee["password"]},
        headers={"X-CSRF-Token": csrf},
    )
    assert login_response.status_code == 401


def test_unknown_role_fails_closed_at_login(client, make_user):
    unknown = make_user(f"unknown-{uuid4().hex}")
    csrf = client.get("/auth/csrf").json()["csrf_token"]
    response = client.post(
        "/auth/login",
        json={"identity_subject": unknown["identity_subject"], "password": unknown["password"]},
        headers={"X-CSRF-Token": csrf},
    )
    assert response.status_code == 403
    assert response.json()["detail"] == "Account role is unavailable."


def test_permissions_cannot_be_overridden_by_request_fields(client, make_user):
    employee = make_user("employee")
    login(client, employee)

    forged = client.post(
        "/tickets",
        json={
            "subject": "Allowed fields only",
            "description": "Synthetic description",
            "role": "administrator",
            "permissions": ["ticket.read.all"],
            "owner_user_id": str(uuid4()),
        },
    )
    assert forged.status_code == 422
    assert client.get("/admin/accounts").status_code == 403


def test_logout_clears_session(client, make_user):
    employee = make_user("employee")
    login(client, employee)
    token = client.get("/auth/me").json()["csrf_token"]
    response = client.post("/auth/logout", headers={"X-CSRF-Token": token})
    assert response.status_code == 204
    assert client.get("/auth/me").status_code == 401
