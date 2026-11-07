"""Verify access-request approval lifecycles, authorization, expiry, and auditing.

These database-backed tests call the FastAPI endpoints with synthetic users and
documents, then inspect state and audit rows to ensure requests do not grant access
until valid approval and execution checks have completed.
"""

from __future__ import annotations

import pytest

from tests.helpers import login


pytestmark = pytest.mark.database


def _csrf_login(client, user):
    return login(client, user)["csrf_token"]


def _document_id(connection):
    return connection.execute(
        "SELECT document_id FROM documents WHERE slug = 'synthetic-leadership-brief'"
    ).fetchone()["document_id"]


def test_access_request_does_not_grant_until_approved_and_executed(
    client, make_user, db
):
    employee = make_user("employee")
    approver = make_user("human_approver")
    document_id = _document_id(db["connection"])
    employee_csrf = _csrf_login(client, employee)

    assert client.get(f"/documents/{document_id}").status_code == 404
    request_response = client.post(
        "/access-requests",
        json={"document_id": str(document_id), "justification": "Need this synthetic document for my assigned exercise."},
        headers={"X-CSRF-Token": employee_csrf},
    )
    request_id = request_response.json()["request_id"]

    assert request_response.status_code == 201
    assert request_response.json()["status"] == "pending"
    assert request_response.json()["grant_duration_hours"] == 8
    assert client.get(f"/documents/{document_id}").status_code == 404

    client.post("/auth/logout", headers={"X-CSRF-Token": employee_csrf})
    approver_csrf = _csrf_login(client, approver)
    queue = client.get("/admin/approvals")
    assert queue.status_code == 200
    item = next(item for item in queue.json()["items"] if item["request_id"] == request_id)
    assert item["document_title"] == "Synthetic Demo: Leadership Brief"
    assert item["grant_duration_hours"] == 8

    decision = client.post(
        f"/admin/approvals/{request_id}/decision",
        json={"decision": "approve"},
        headers={"X-CSRF-Token": approver_csrf},
    )
    assert decision.status_code == 200
    assert decision.json()["status"] == "approved"
    assert decision.json()["approval_expires_at"] is not None
    assert client.get(f"/documents/{document_id}").status_code == 403

    client.post("/auth/logout", headers={"X-CSRF-Token": approver_csrf})
    employee_csrf = _csrf_login(client, employee)
    executed = client.post(
        f"/access-requests/{request_id}/execute",
        headers={"X-CSRF-Token": employee_csrf},
    )
    assert executed.status_code == 200
    assert executed.json()["status"] == "executed"
    assert client.get(f"/documents/{document_id}").status_code == 200
    assert str(document_id) in {
        item["document_id"] for item in client.get("/documents").json()["items"]
    }

    replay = client.post(
        f"/access-requests/{request_id}/execute",
        headers={"X-CSRF-Token": employee_csrf},
    )
    assert replay.status_code == 409
    grant = db["connection"].execute(
        "SELECT granted_by_user_id, expires_at > now() AS active FROM document_user_grants WHERE source_request_id = %s",
        (request_id,),
    ).fetchone()
    assert grant["granted_by_user_id"] == approver["user_id"]
    assert grant["active"] is True


def test_unauthorized_role_cannot_review_and_requester_cannot_approve_self(
    client, make_user, db
):
    employee = make_user("employee")
    document_id = _document_id(db["connection"])
    employee_csrf = _csrf_login(client, employee)
    requested = client.post(
        "/access-requests",
        json={"document_id": str(document_id), "justification": "Need this synthetic document for my assigned exercise."},
        headers={"X-CSRF-Token": employee_csrf},
    )
    request_id = requested.json()["request_id"]
    assert client.post(
        f"/admin/approvals/{request_id}/decision",
        json={"decision": "approve"},
        headers={"X-CSRF-Token": employee_csrf},
    ).status_code == 403

    approver_role = db["connection"].execute(
        "SELECT role_id FROM roles WHERE role_key = 'human_approver'"
    ).fetchone()["role_id"]
    db["connection"].execute(
        "INSERT INTO user_roles (user_id, role_id) VALUES (%s, %s)",
        (employee["user_id"], approver_role),
    )
    client.post("/auth/logout", headers={"X-CSRF-Token": employee_csrf})
    employee_csrf = _csrf_login(client, employee)
    self_approval = client.post(
        f"/admin/approvals/{request_id}/decision",
        json={"decision": "approve"},
        headers={"X-CSRF-Token": employee_csrf},
    )
    assert self_approval.status_code == 403
    assert db["connection"].execute(
        "SELECT status FROM access_requests WHERE request_id = %s", (request_id,)
    ).fetchone()["status"] == "pending"


def test_expired_approval_cannot_execute_and_is_audited(client, make_user, db):
    employee = make_user("employee")
    approver = make_user("human_approver")
    document_id = _document_id(db["connection"])
    employee_csrf = _csrf_login(client, employee)
    request_id = client.post(
        "/access-requests",
        json={"document_id": str(document_id), "justification": "Need this synthetic document for my assigned exercise."},
        headers={"X-CSRF-Token": employee_csrf},
    ).json()["request_id"]
    client.post("/auth/logout", headers={"X-CSRF-Token": employee_csrf})
    approver_csrf = _csrf_login(client, approver)
    assert client.post(
        f"/admin/approvals/{request_id}/decision",
        json={"decision": "approve"},
        headers={"X-CSRF-Token": approver_csrf},
    ).status_code == 200
    db["connection"].execute(
        "UPDATE action_approvals SET expires_at = now() - interval '1 second' WHERE request_id = %s",
        (request_id,),
    )
    client.post("/auth/logout", headers={"X-CSRF-Token": approver_csrf})
    employee_csrf = _csrf_login(client, employee)
    response = client.post(
        f"/access-requests/{request_id}/execute",
        headers={"X-CSRF-Token": employee_csrf},
    )
    assert response.status_code == 409
    assert not db["connection"].execute(
        "SELECT 1 FROM document_user_grants WHERE source_request_id = %s", (request_id,)
    ).fetchone()

    event = db["connection"].execute(
        "SELECT reason_code FROM security_audit_events WHERE actor_user_id = %s "
        "AND operation_key = 'access.execute' ORDER BY created_at DESC LIMIT 1",
        (employee["user_id"],),
    ).fetchone()
    assert event["reason_code"] == "approval_expired"


def test_nonexistent_resource_request_does_not_confirm_document_existence(
    client, make_user
):
    employee = make_user("employee")
    csrf = _csrf_login(client, employee)
    response = client.post(
        "/access-requests",
        json={"document_id": "00000000-0000-4000-8000-000000009999", "justification": "Need this synthetic document for my assigned exercise."},
        headers={"X-CSRF-Token": csrf},
    )
    assert response.status_code == 201
    assert response.json()["status"] == "pending"


def test_access_request_csrf_denial_is_audited_without_creating_request(
    client, make_user, db
):
    employee = make_user("employee")
    login(client, employee)
    document_id = _document_id(db["connection"])
    response = client.post(
        "/access-requests",
        json={"document_id": str(document_id), "justification": "Need this synthetic document for my exercise."},
    )
    assert response.status_code == 403
    assert not db["connection"].execute(
        "SELECT 1 FROM access_requests WHERE requester_user_id = %s", (employee["user_id"],)
    ).fetchone()
    event = db["connection"].execute(
        "SELECT outcome, reason_code FROM security_audit_events "
        "WHERE actor_user_id = %s AND operation_key = 'access.request' "
        "ORDER BY created_at DESC LIMIT 1",
        (employee["user_id"],),
    ).fetchone()
    assert event["outcome"] == "denied"
    assert event["reason_code"] == "permission_denied"


def test_pending_or_other_users_approval_cannot_be_executed(client, make_user, db):
    requester = make_user("employee")
    other_employee = make_user("employee")
    approver = make_user("human_approver")
    document_id = _document_id(db["connection"])
    requester_csrf = _csrf_login(client, requester)
    request_id = client.post(
        "/access-requests",
        json={"document_id": str(document_id), "justification": "Need this synthetic document for my assigned exercise."},
        headers={"X-CSRF-Token": requester_csrf},
    ).json()["request_id"]
    assert client.post(
        f"/access-requests/{request_id}/execute",
        headers={"X-CSRF-Token": requester_csrf},
    ).status_code == 409
    assert not db["connection"].execute(
        "SELECT 1 FROM document_user_grants WHERE source_request_id = %s", (request_id,)
    ).fetchone()

    client.post("/auth/logout", headers={"X-CSRF-Token": requester_csrf})
    approver_csrf = _csrf_login(client, approver)
    assert client.post(
        f"/admin/approvals/{request_id}/decision",
        json={"decision": "approve"},
        headers={"X-CSRF-Token": approver_csrf},
    ).status_code == 200
    client.post("/auth/logout", headers={"X-CSRF-Token": approver_csrf})
    other_csrf = _csrf_login(client, other_employee)
    assert client.post(
        f"/access-requests/{request_id}/execute",
        headers={"X-CSRF-Token": other_csrf},
    ).status_code == 404
    denied_event = db["connection"].execute(
        "SELECT outcome, reason_code FROM security_audit_events "
        "WHERE actor_user_id = %s AND operation_key = 'access.execute' "
        "ORDER BY created_at DESC LIMIT 1",
        (other_employee["user_id"],),
    ).fetchone()
    assert denied_event["outcome"] == "denied"
    assert denied_event["reason_code"] == "not_found_or_out_of_scope"
    assert not db["connection"].execute(
        "SELECT 1 FROM document_user_grants WHERE source_request_id = %s", (request_id,)
    ).fetchone()


def test_approval_is_invalidated_when_approver_loses_authority(client, make_user, db):
    requester = make_user("employee")
    approver = make_user("human_approver")
    document_id = _document_id(db["connection"])
    requester_csrf = _csrf_login(client, requester)
    request_id = client.post(
        "/access-requests",
        json={"document_id": str(document_id), "justification": "Need this synthetic document for my exercise."},
        headers={"X-CSRF-Token": requester_csrf},
    ).json()["request_id"]
    client.post("/auth/logout", headers={"X-CSRF-Token": requester_csrf})
    approver_csrf = _csrf_login(client, approver)
    assert client.post(
        f"/admin/approvals/{request_id}/decision",
        json={"decision": "approve"},
        headers={"X-CSRF-Token": approver_csrf},
    ).status_code == 200
    db["connection"].execute("DELETE FROM user_roles WHERE user_id = %s", (approver["user_id"],))

    client.post("/auth/logout", headers={"X-CSRF-Token": approver_csrf})
    requester_csrf = _csrf_login(client, requester)
    response = client.post(
        f"/access-requests/{request_id}/execute",
        headers={"X-CSRF-Token": requester_csrf},
    )

    assert response.status_code == 409
    assert db["connection"].execute(
        "SELECT status FROM access_requests WHERE request_id = %s", (request_id,)
    ).fetchone()["status"] == "expired"
    assert not db["connection"].execute(
        "SELECT 1 FROM document_user_grants WHERE source_request_id = %s", (request_id,)
    ).fetchone()
    event = db["connection"].execute(
        "SELECT outcome, reason_code FROM security_audit_events "
        "WHERE actor_user_id = %s AND operation_key = 'access.execute' "
        "ORDER BY created_at DESC LIMIT 1",
        (requester["user_id"],),
    ).fetchone()
    assert event["outcome"] == "denied"
    assert event["reason_code"] == "permission_denied"


def test_expired_access_request_cannot_execute_even_if_approval_is_fresh(
    client, make_user, db
):
    requester = make_user("employee")
    approver = make_user("human_approver")
    document_id = _document_id(db["connection"])
    requester_csrf = _csrf_login(client, requester)
    request_id = client.post(
        "/access-requests",
        json={"document_id": str(document_id), "justification": "Need this synthetic document for my exercise."},
        headers={"X-CSRF-Token": requester_csrf},
    ).json()["request_id"]
    client.post("/auth/logout", headers={"X-CSRF-Token": requester_csrf})
    approver_csrf = _csrf_login(client, approver)
    assert client.post(
        f"/admin/approvals/{request_id}/decision",
        json={"decision": "approve"},
        headers={"X-CSRF-Token": approver_csrf},
    ).status_code == 200
    db["connection"].execute(
        "UPDATE access_requests SET expires_at = now() - interval '1 second' WHERE request_id = %s",
        (request_id,),
    )
    client.post("/auth/logout", headers={"X-CSRF-Token": approver_csrf})
    requester_csrf = _csrf_login(client, requester)

    response = client.post(
        f"/access-requests/{request_id}/execute",
        headers={"X-CSRF-Token": requester_csrf},
    )

    assert response.status_code == 409
    assert not db["connection"].execute(
        "SELECT 1 FROM document_user_grants WHERE source_request_id = %s", (request_id,)
    ).fetchone()
