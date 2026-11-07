"""Verify permission-gated, minimized, and audited access to audit review data."""

from __future__ import annotations

import pytest

from tests.helpers import login


pytestmark = pytest.mark.database


def test_audit_review_is_permission_gated_minimized_and_audited(client, make_user, db):
    employee = make_user("employee")
    response = client.get("/admin/audit/events")
    assert response.status_code == 401
    csrf = login(client, employee)["csrf_token"]
    denied = client.get("/admin/audit/events")
    assert denied.status_code == 403
    denied_event = db["connection"].execute(
        "SELECT outcome, reason_code FROM security_audit_events "
        "WHERE actor_user_id = %s AND operation_key = 'audit.read'",
        (employee["user_id"],),
    ).fetchone()
    assert denied_event == {"outcome": "denied", "reason_code": "permission_denied"}

    admin = make_user("human_approver")
    client.post("/auth/logout", headers={"X-CSRF-Token": csrf})
    login(client, admin)
    events = client.get("/admin/audit/events?limit=10")
    assert events.status_code == 200
    assert events.json()["items"]
    assert all("password" not in key and "content" not in key for item in events.json()["items"] for key in item)
    read_event = db["connection"].execute(
        "SELECT outcome, result_count FROM security_audit_events "
        "WHERE actor_user_id = %s AND operation_key = 'audit.read' ORDER BY created_at DESC LIMIT 1",
        (admin["user_id"],),
    ).fetchone()
    assert read_event["outcome"] == "success"
    assert read_event["result_count"] == len(events.json()["items"])


def test_audit_review_query_bounds_are_enforced(client, make_user):
    approver = make_user("human_approver")
    login(client, approver)
    assert client.get("/admin/audit/events?limit=101").status_code == 422
    assert client.get("/admin/audit/events?offset=10001").status_code == 422
