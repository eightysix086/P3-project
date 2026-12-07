# These cases exercise the protected audit search interface. They check the permissions and filters used to
# decide which audit records the requester receives.

"""Verify permission-gated, minimized, and audited access to audit review data."""

# Bring in annotations for allowing type descriptions to be resolved later.
from __future__ import annotations

# Bring in pytest for running automated checks.
import pytest

# Make login available in this file.
from tests.helpers import login


# Save database from mark from pytest as pytestmark.
pytestmark = pytest.mark.database


# Check that audit review is permission gated minimized and audited.
def test_audit_review_is_permission_gated_minimized_and_audited(client, make_user, db):
    # Save make user using “employee” as employee.
    employee = make_user("employee")
    # Save a GET request from client to “/admin/audit/events” as response.
    response = client.get("/admin/audit/events")
    # Expect HTTP 401 because this request did not establish an accepted sign-in.
    assert response.status_code == 401
    # Save “csrf_token” in login using client, employee as CSRF.
    csrf = login(client, employee)["csrf_token"]
    # Save a GET request from client to “/admin/audit/events” as denied.
    denied = client.get("/admin/audit/events")
    # Expect HTTP 403 because a security or permission check refused the action.
    assert denied.status_code == 403
    # Save one result row from the result of running “SELECT outcome, reason_code FROM security_audit_events WHERE actor_u…” with “user_id” in employee as denied event.
    denied_event = db["connection"].execute(
        # Read matching data from the security_audit_events table. The WHERE conditions decide which rows
        # qualify. The driver receives the values for the placeholders separately from the query text.
        "SELECT outcome, reason_code FROM security_audit_events "
        "WHERE actor_user_id = %s AND operation_key = 'audit.read'",
        # Use “user_id” in employee in the operation started above.
        (employee["user_id"],),
    ).fetchone()
    # Fail this check unless denied event equals a record with “outcome”, “reason_code”.
    assert denied_event == {"outcome": "denied", "reason_code": "permission_denied"}

    # Save make user using “human_approver” as admin.
    admin = make_user("human_approver")
    # Run post using “/auth/logout”.
    client.post("/auth/logout", headers={"X-CSRF-Token": csrf})
    # Run login using client.
    login(client, admin)
    # Save a GET request from client to “/admin/audit/events?limit=10” as events.
    events = client.get("/admin/audit/events?limit=10")
    # Expect HTTP 200, which means this request succeeded and can return a response body.
    assert events.status_code == 200
    # Fail this check unless “items” in JSON on events.
    assert events.json()["items"]
    # Fail this check unless whether every item meets the check in “password” is missing from key and “content” is missing from key for each item in “items” in JSON on events.
    assert all("password" not in key and "content" not in key for item in events.json()["items"] for key in item)
    # Save one result row from the result of running “SELECT outcome, result_count FROM security_audit_events WHERE actor_…” with “user_id” in admin as read event.
    read_event = db["connection"].execute(
        # Read matching data from the security_audit_events table. The WHERE conditions decide which rows
        # qualify. The driver receives the values for the placeholders separately from the query text.
        "SELECT outcome, result_count FROM security_audit_events "
        "WHERE actor_user_id = %s AND operation_key = 'audit.read' ORDER BY created_at DESC LIMIT 1",
        # Use “user_id” in admin in the operation started above.
        (admin["user_id"],),
    ).fetchone()
    # Fail this check unless “outcome” in read event equals “success”.
    assert read_event["outcome"] == "success"
    # Fail this check unless “result_count” in read event equals the length of “items” in JSON on events.
    assert read_event["result_count"] == len(events.json()["items"])


# Check that audit review query bounds are enforced.
def test_audit_review_query_bounds_are_enforced(client, make_user):
    # Save make user using “human_approver” as approver.
    approver = make_user("human_approver")
    # Run login using client.
    login(client, approver)
    # Fail this check unless status code from a GET request from client to “/admin/audit/events?limit=101” equals 422.
    assert client.get("/admin/audit/events?limit=101").status_code == 422
    # Fail this check unless status code from a GET request from client to “/admin/audit/events?offset=10001” equals 422.
    assert client.get("/admin/audit/events?offset=10001").status_code == 422
