# These cases follow temporary access requests through creation, review and activation. Different accounts
# are used to verify that the requester and reviewer have distinct responsibilities.

"""Verify access-request approval lifecycles, authorization, expiry, and auditing.

These database-backed tests call the FastAPI endpoints with synthetic users and
documents, then inspect state and audit rows to ensure requests do not grant access
until valid approval and execution checks have completed.
"""

# Bring in annotations for allowing type descriptions to be resolved later.
from __future__ import annotations

# Bring in pytest for running automated checks.
import pytest

# Make login available in this file.
from tests.helpers import login


# Save database from mark from pytest as pytestmark.
pytestmark = pytest.mark.database


# Work with CSRF login.
def _csrf_login(client, user):
    # Return “csrf_token” in login using client, user to the caller.
    return login(client, user)["csrf_token"]


# Work with document ID.
def _document_id(connection):
    # Return “document_id” in one result row from the result of running “SELECT document_id FROM documents WHERE slug = 'synthetic-leadership…” to the caller.
    return connection.execute(
        # Read matching data from the documents table. The WHERE conditions decide which rows qualify.
        "SELECT document_id FROM documents WHERE slug = 'synthetic-leadership-brief'"
    # Use “document_id” in the operation started above.
    ).fetchone()["document_id"]


# Check that access request does not grant until approved and executed.
def test_access_request_does_not_grant_until_approved_and_executed(
    # Accept client.
    client, make_user, db
):
    # Save make user using “employee” as employee.
    employee = make_user("employee")
    # Save make user using “human_approver” as approver.
    approver = make_user("human_approver")
    # Save document ID using “connection” in db as document ID.
    document_id = _document_id(db["connection"])
    # Save CSRF login using client, employee as employee CSRF.
    employee_csrf = _csrf_login(client, employee)

    # Fail this check unless status code from a GET request from client to text combining “/documents/” with document ID equals 404.
    assert client.get(f"/documents/{document_id}").status_code == 404
    # Save post using “/access-requests” on client as request response.
    request_response = client.post(
        # Use “/access-requests” in the operation started above.
        "/access-requests",
        # Give this call a record with “document_id”, “justification” for JSON.
        json={"document_id": str(document_id), "justification": "Need this synthetic document for my assigned exercise."},
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": employee_csrf},
    )
    # Save “request_id” in JSON on request response as request ID.
    request_id = request_response.json()["request_id"]

    # Expect HTTP 201, the status used when the server saves a new resource.
    assert request_response.status_code == 201
    # Fail this check unless “status” in JSON on request response equals “pending”.
    assert request_response.json()["status"] == "pending"
    # Fail this check unless “grant_duration_hours” in JSON on request response equals 8.
    assert request_response.json()["grant_duration_hours"] == 8
    # Fail this check unless status code from a GET request from client to text combining “/documents/” with document ID equals 404.
    assert client.get(f"/documents/{document_id}").status_code == 404

    # Run post using “/auth/logout”.
    client.post("/auth/logout", headers={"X-CSRF-Token": employee_csrf})
    # Save CSRF login using client, approver as approver CSRF.
    approver_csrf = _csrf_login(client, approver)
    # Save a GET request from client to “/admin/approvals” as queue.
    queue = client.get("/admin/approvals")
    # Expect HTTP 200, which means this request succeeded and can return a response body.
    assert queue.status_code == 200
    # Save next using item for each item in “items” in JSON on queue where “request_id” in item equals request ID as item.
    item = next(item for item in queue.json()["items"] if item["request_id"] == request_id)
    # Fail this check unless “document_title” in item equals “Synthetic Demo: Leadership Brief”.
    assert item["document_title"] == "Synthetic Demo: Leadership Brief"
    # Fail this check unless “grant_duration_hours” in item equals 8.
    assert item["grant_duration_hours"] == 8

    # Save post using text combining “/admin/approvals/” with request ID on client as decision.
    decision = client.post(
        # Use text combining “/admin/approvals/” with request ID in the operation started above.
        f"/admin/approvals/{request_id}/decision",
        # Give this call a record with “decision” for JSON.
        json={"decision": "approve"},
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": approver_csrf},
    )
    # Expect HTTP 200, which means this request succeeded and can return a response body.
    assert decision.status_code == 200
    # Fail this check unless “status” in JSON on decision equals “approved”.
    assert decision.json()["status"] == "approved"
    # Fail this check unless “approval_expires_at” in JSON on decision is different from no value.
    assert decision.json()["approval_expires_at"] is not None
    # Fail this check unless status code from a GET request from client to text combining “/documents/” with document ID equals 403.
    assert client.get(f"/documents/{document_id}").status_code == 403

    # Run post using “/auth/logout”.
    client.post("/auth/logout", headers={"X-CSRF-Token": approver_csrf})
    # Save CSRF login using client, employee as employee CSRF.
    employee_csrf = _csrf_login(client, employee)
    # Save post using text combining “/access-requests/” with request ID on client as executed.
    executed = client.post(
        # Use text combining “/access-requests/” with request ID in the operation started above.
        f"/access-requests/{request_id}/execute",
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": employee_csrf},
    )
    # Expect HTTP 200, which means this request succeeded and can return a response body.
    assert executed.status_code == 200
    # Fail this check unless “status” in JSON on executed equals “executed”.
    assert executed.json()["status"] == "executed"
    # Fail this check unless status code from a GET request from client to text combining “/documents/” with document ID equals 200.
    assert client.get(f"/documents/{document_id}").status_code == 200
    # Fail this check unless document ID as text appears in “document_id” in item for each item in “items” in JSON on a GET request from client to “/documents”.
    assert str(document_id) in {
        # Use “document_id” in item in the operation started above.
        item["document_id"] for item in client.get("/documents").json()["items"]
    }

    # Save post using text combining “/access-requests/” with request ID on client as replay.
    replay = client.post(
        # Use text combining “/access-requests/” with request ID in the operation started above.
        f"/access-requests/{request_id}/execute",
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": employee_csrf},
    )
    # Expect HTTP 409 because the operation conflicts with the current record or workflow state.
    assert replay.status_code == 409
    # Save one result row from the result of running “SELECT granted_by_user_id, expires_at > now() AS active FROM documen…” with request ID as grant.
    grant = db["connection"].execute(
        # Read matching data from the document_user_grants table. The WHERE conditions decide which rows
        # qualify. The driver receives the values for the placeholders separately from the query text.
        "SELECT granted_by_user_id, expires_at > now() AS active FROM document_user_grants WHERE source_request_id = %s",
        # Use request ID in the operation started above.
        (request_id,),
    ).fetchone()
    # Fail this check unless “granted_by_user_id” in grant equals “user_id” in approver.
    assert grant["granted_by_user_id"] == approver["user_id"]
    # Fail this check unless “active” in grant is yes.
    assert grant["active"] is True


# Check that unauthorized role cannot review and requester cannot approve self.
def test_unauthorized_role_cannot_review_and_requester_cannot_approve_self(
    # Accept client.
    client, make_user, db
):
    # Save make user using “employee” as employee.
    employee = make_user("employee")
    # Save document ID using “connection” in db as document ID.
    document_id = _document_id(db["connection"])
    # Save CSRF login using client, employee as employee CSRF.
    employee_csrf = _csrf_login(client, employee)
    # Save post using “/access-requests” on client as requested.
    requested = client.post(
        # Use “/access-requests” in the operation started above.
        "/access-requests",
        # Give this call a record with “document_id”, “justification” for JSON.
        json={"document_id": str(document_id), "justification": "Need this synthetic document for my assigned exercise."},
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": employee_csrf},
    )
    # Save “request_id” in JSON on requested as request ID.
    request_id = requested.json()["request_id"]
    # Fail this check unless status code from post using text combining “/admin/approvals/” with request ID on client equals 403.
    assert client.post(
        # Use text combining “/admin/approvals/” with request ID in the operation started above.
        f"/admin/approvals/{request_id}/decision",
        # Give this call a record with “decision” for JSON.
        json={"decision": "approve"},
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": employee_csrf},
    # Use 403 in the operation started above.
    ).status_code == 403

    # Save “role_id” in one result row from the result of running “SELECT role_id FROM roles WHERE role_key = 'human_approver'” as approver role.
    approver_role = db["connection"].execute(
        # Read matching data from the roles table. The WHERE conditions decide which rows qualify.
        "SELECT role_id FROM roles WHERE role_key = 'human_approver'"
    # Use “role_id” in the operation started above.
    ).fetchone()["role_id"]
    # Run “INSERT INTO user_roles (user_id, role_id) VALUES (%s, %s)”.
    db["connection"].execute(
        # Add a row to the user_roles table. The driver receives the values for the placeholders separately
        # from the query text.
        "INSERT INTO user_roles (user_id, role_id) VALUES (%s, %s)",
        # Use “user_id” in employee and approver role in the operation started above.
        (employee["user_id"], approver_role),
    )
    # Run post using “/auth/logout”.
    client.post("/auth/logout", headers={"X-CSRF-Token": employee_csrf})
    # Save CSRF login using client, employee as employee CSRF.
    employee_csrf = _csrf_login(client, employee)
    # Save post using text combining “/admin/approvals/” with request ID on client as self approval.
    self_approval = client.post(
        # Use text combining “/admin/approvals/” with request ID in the operation started above.
        f"/admin/approvals/{request_id}/decision",
        # Give this call a record with “decision” for JSON.
        json={"decision": "approve"},
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": employee_csrf},
    )
    # Expect HTTP 403 because a security or permission check refused the action.
    assert self_approval.status_code == 403
    # Fail this check unless “status” in one result row from the result of running “SELECT status FROM access_requests WHERE request_id = %s” with request ID equals “pending”.
    assert db["connection"].execute(
        # Use “SELECT status FROM access_requests WHERE request_id = %s” in the operation started above.
        "SELECT status FROM access_requests WHERE request_id = %s", (request_id,)
    # Use “pending” in the operation started above.
    ).fetchone()["status"] == "pending"


# Check that expired approval cannot execute and is audited.
def test_expired_approval_cannot_execute_and_is_audited(client, make_user, db):
    # Save make user using “employee” as employee.
    employee = make_user("employee")
    # Save make user using “human_approver” as approver.
    approver = make_user("human_approver")
    # Save document ID using “connection” in db as document ID.
    document_id = _document_id(db["connection"])
    # Save CSRF login using client, employee as employee CSRF.
    employee_csrf = _csrf_login(client, employee)
    # Save “request_id” in JSON on post using “/access-requests” on client as request ID.
    request_id = client.post(
        # Use “/access-requests” in the operation started above.
        "/access-requests",
        # Give this call a record with “document_id”, “justification” for JSON.
        json={"document_id": str(document_id), "justification": "Need this synthetic document for my assigned exercise."},
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": employee_csrf},
    # Use “request_id” in the operation started above.
    ).json()["request_id"]
    # Run post using “/auth/logout”.
    client.post("/auth/logout", headers={"X-CSRF-Token": employee_csrf})
    # Save CSRF login using client, approver as approver CSRF.
    approver_csrf = _csrf_login(client, approver)
    # Fail this check unless status code from post using text combining “/admin/approvals/” with request ID on client equals 200.
    assert client.post(
        # Use text combining “/admin/approvals/” with request ID in the operation started above.
        f"/admin/approvals/{request_id}/decision",
        # Give this call a record with “decision” for JSON.
        json={"decision": "approve"},
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": approver_csrf},
    # Use 200 in the operation started above.
    ).status_code == 200
    # Run “UPDATE action_approvals SET expires_at = now() - interval '1 second'…”.
    db["connection"].execute(
        # Change the matching records in the action_approvals table. The WHERE conditions decide which rows
        # qualify. The driver receives the values for the placeholders separately from the query text.
        "UPDATE action_approvals SET expires_at = now() - interval '1 second' WHERE request_id = %s",
        # Use request ID in the operation started above.
        (request_id,),
    )
    # Run post using “/auth/logout”.
    client.post("/auth/logout", headers={"X-CSRF-Token": approver_csrf})
    # Save CSRF login using client, employee as employee CSRF.
    employee_csrf = _csrf_login(client, employee)
    # Save post using text combining “/access-requests/” with request ID on client as response.
    response = client.post(
        # Use text combining “/access-requests/” with request ID in the operation started above.
        f"/access-requests/{request_id}/execute",
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": employee_csrf},
    )
    # Expect HTTP 409 because the operation conflicts with the current record or workflow state.
    assert response.status_code == 409
    # Fail this check unless the opposite of one result row from the result of running “SELECT 1 FROM document_user_grants WHERE source_request_id = %s” with request ID.
    assert not db["connection"].execute(
        # Use “SELECT 1 FROM document_user_grants WHERE source_request_id = %s” in the operation started above.
        "SELECT 1 FROM document_user_grants WHERE source_request_id = %s", (request_id,)
    ).fetchone()

    # Save one result row from the result of running “SELECT reason_code FROM security_audit_events WHERE actor_user_id = …” with “user_id” in employee as event.
    event = db["connection"].execute(
        # Read matching data from the security_audit_events table. The WHERE conditions decide which rows
        # qualify. The driver receives the values for the placeholders separately from the query text.
        "SELECT reason_code FROM security_audit_events WHERE actor_user_id = %s "
        "AND operation_key = 'access.execute' ORDER BY created_at DESC LIMIT 1",
        # Use “user_id” in employee in the operation started above.
        (employee["user_id"],),
    ).fetchone()
    # Fail this check unless “reason_code” in event equals “approval_expired”.
    assert event["reason_code"] == "approval_expired"


# Check that nonexistent resource request does not confirm document existence.
def test_nonexistent_resource_request_does_not_confirm_document_existence(
    # Accept client.
    client, make_user
):
    # Save make user using “employee” as employee.
    employee = make_user("employee")
    # Save CSRF login using client, employee as CSRF.
    csrf = _csrf_login(client, employee)
    # Save post using “/access-requests” on client as response.
    response = client.post(
        # Use “/access-requests” in the operation started above.
        "/access-requests",
        # Give this call a record with “document_id”, “justification” for JSON.
        json={"document_id": "00000000-0000-4000-8000-000000009999", "justification": "Need this synthetic document for my assigned exercise."},
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": csrf},
    )
    # Expect HTTP 201, the status used when the server saves a new resource.
    assert response.status_code == 201
    # Fail this check unless “status” in JSON on response equals “pending”.
    assert response.json()["status"] == "pending"


# Check that access request CSRF denial is audited without creating request.
def test_access_request_csrf_denial_is_audited_without_creating_request(
    # Accept client.
    client, make_user, db
):
    # Save make user using “employee” as employee.
    employee = make_user("employee")
    # Run login using client.
    login(client, employee)
    # Save document ID using “connection” in db as document ID.
    document_id = _document_id(db["connection"])
    # Save post using “/access-requests” on client as response.
    response = client.post(
        # Use “/access-requests” in the operation started above.
        "/access-requests",
        # Give this call a record with “document_id”, “justification” for JSON.
        json={"document_id": str(document_id), "justification": "Need this synthetic document for my exercise."},
    )
    # Expect HTTP 403 because a security or permission check refused the action.
    assert response.status_code == 403
    # Fail this check unless the opposite of one result row from the result of running “SELECT 1 FROM access_requests WHERE requester_user_id = %s” with “user_id” in employee.
    assert not db["connection"].execute(
        # Use “SELECT 1 FROM access_requests WHERE requester_user_id = %s” in the operation started above.
        "SELECT 1 FROM access_requests WHERE requester_user_id = %s", (employee["user_id"],)
    ).fetchone()
    # Save one result row from the result of running “SELECT outcome, reason_code FROM security_audit_events WHERE actor_u…” with “user_id” in employee as event.
    event = db["connection"].execute(
        # Read matching data from the security_audit_events table. The WHERE conditions decide which rows
        # qualify. The driver receives the values for the placeholders separately from the query text.
        "SELECT outcome, reason_code FROM security_audit_events "
        "WHERE actor_user_id = %s AND operation_key = 'access.request' "
        "ORDER BY created_at DESC LIMIT 1",
        # Use “user_id” in employee in the operation started above.
        (employee["user_id"],),
    ).fetchone()
    # Fail this check unless “outcome” in event equals “denied”.
    assert event["outcome"] == "denied"
    # Fail this check unless “reason_code” in event equals “permission_denied”.
    assert event["reason_code"] == "permission_denied"


# Check that pending or other users approval cannot be executed.
def test_pending_or_other_users_approval_cannot_be_executed(client, make_user, db):
    # Save make user using “employee” as requester.
    requester = make_user("employee")
    # Save make user using “employee” as other employee.
    other_employee = make_user("employee")
    # Save make user using “human_approver” as approver.
    approver = make_user("human_approver")
    # Save document ID using “connection” in db as document ID.
    document_id = _document_id(db["connection"])
    # Save CSRF login using client, requester as requester CSRF.
    requester_csrf = _csrf_login(client, requester)
    # Save “request_id” in JSON on post using “/access-requests” on client as request ID.
    request_id = client.post(
        # Use “/access-requests” in the operation started above.
        "/access-requests",
        # Give this call a record with “document_id”, “justification” for JSON.
        json={"document_id": str(document_id), "justification": "Need this synthetic document for my assigned exercise."},
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": requester_csrf},
    # Use “request_id” in the operation started above.
    ).json()["request_id"]
    # Fail this check unless status code from post using text combining “/access-requests/” with request ID on client equals 409.
    assert client.post(
        # Use text combining “/access-requests/” with request ID in the operation started above.
        f"/access-requests/{request_id}/execute",
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": requester_csrf},
    # Use 409 in the operation started above.
    ).status_code == 409
    # Fail this check unless the opposite of one result row from the result of running “SELECT 1 FROM document_user_grants WHERE source_request_id = %s” with request ID.
    assert not db["connection"].execute(
        # Use “SELECT 1 FROM document_user_grants WHERE source_request_id = %s” in the operation started above.
        "SELECT 1 FROM document_user_grants WHERE source_request_id = %s", (request_id,)
    ).fetchone()

    # Run post using “/auth/logout”.
    client.post("/auth/logout", headers={"X-CSRF-Token": requester_csrf})
    # Save CSRF login using client, approver as approver CSRF.
    approver_csrf = _csrf_login(client, approver)
    # Fail this check unless status code from post using text combining “/admin/approvals/” with request ID on client equals 200.
    assert client.post(
        # Use text combining “/admin/approvals/” with request ID in the operation started above.
        f"/admin/approvals/{request_id}/decision",
        # Give this call a record with “decision” for JSON.
        json={"decision": "approve"},
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": approver_csrf},
    # Use 200 in the operation started above.
    ).status_code == 200
    # Run post using “/auth/logout”.
    client.post("/auth/logout", headers={"X-CSRF-Token": approver_csrf})
    # Save CSRF login using client, other employee as other CSRF.
    other_csrf = _csrf_login(client, other_employee)
    # Fail this check unless status code from post using text combining “/access-requests/” with request ID on client equals 404.
    assert client.post(
        # Use text combining “/access-requests/” with request ID in the operation started above.
        f"/access-requests/{request_id}/execute",
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": other_csrf},
    # Use 404 in the operation started above.
    ).status_code == 404
    # Save one result row from the result of running “SELECT outcome, reason_code FROM security_audit_events WHERE actor_u…” with “user_id” in other employee as denied event.
    denied_event = db["connection"].execute(
        # Read matching data from the security_audit_events table. The WHERE conditions decide which rows
        # qualify. The driver receives the values for the placeholders separately from the query text.
        "SELECT outcome, reason_code FROM security_audit_events "
        "WHERE actor_user_id = %s AND operation_key = 'access.execute' "
        "ORDER BY created_at DESC LIMIT 1",
        # Use “user_id” in other employee in the operation started above.
        (other_employee["user_id"],),
    ).fetchone()
    # Fail this check unless “outcome” in denied event equals “denied”.
    assert denied_event["outcome"] == "denied"
    # Fail this check unless “reason_code” in denied event equals “not_found_or_out_of_scope”.
    assert denied_event["reason_code"] == "not_found_or_out_of_scope"
    # Fail this check unless the opposite of one result row from the result of running “SELECT 1 FROM document_user_grants WHERE source_request_id = %s” with request ID.
    assert not db["connection"].execute(
        # Use “SELECT 1 FROM document_user_grants WHERE source_request_id = %s” in the operation started above.
        "SELECT 1 FROM document_user_grants WHERE source_request_id = %s", (request_id,)
    ).fetchone()


# Check that approval is invalidated when approver loses authority.
def test_approval_is_invalidated_when_approver_loses_authority(client, make_user, db):
    # Save make user using “employee” as requester.
    requester = make_user("employee")
    # Save make user using “human_approver” as approver.
    approver = make_user("human_approver")
    # Save document ID using “connection” in db as document ID.
    document_id = _document_id(db["connection"])
    # Save CSRF login using client, requester as requester CSRF.
    requester_csrf = _csrf_login(client, requester)
    # Save “request_id” in JSON on post using “/access-requests” on client as request ID.
    request_id = client.post(
        # Use “/access-requests” in the operation started above.
        "/access-requests",
        # Give this call a record with “document_id”, “justification” for JSON.
        json={"document_id": str(document_id), "justification": "Need this synthetic document for my exercise."},
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": requester_csrf},
    # Use “request_id” in the operation started above.
    ).json()["request_id"]
    # Run post using “/auth/logout”.
    client.post("/auth/logout", headers={"X-CSRF-Token": requester_csrf})
    # Save CSRF login using client, approver as approver CSRF.
    approver_csrf = _csrf_login(client, approver)
    # Fail this check unless status code from post using text combining “/admin/approvals/” with request ID on client equals 200.
    assert client.post(
        # Use text combining “/admin/approvals/” with request ID in the operation started above.
        f"/admin/approvals/{request_id}/decision",
        # Give this call a record with “decision” for JSON.
        json={"decision": "approve"},
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": approver_csrf},
    # Use 200 in the operation started above.
    ).status_code == 200
    # Run “DELETE FROM user_roles WHERE user_id = %s”.
    db["connection"].execute("DELETE FROM user_roles WHERE user_id = %s", (approver["user_id"],))

    # Run post using “/auth/logout”.
    client.post("/auth/logout", headers={"X-CSRF-Token": approver_csrf})
    # Save CSRF login using client, requester as requester CSRF.
    requester_csrf = _csrf_login(client, requester)
    # Save post using text combining “/access-requests/” with request ID on client as response.
    response = client.post(
        # Use text combining “/access-requests/” with request ID in the operation started above.
        f"/access-requests/{request_id}/execute",
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": requester_csrf},
    )

    # Expect HTTP 409 because the operation conflicts with the current record or workflow state.
    assert response.status_code == 409
    # Fail this check unless “status” in one result row from the result of running “SELECT status FROM access_requests WHERE request_id = %s” with request ID equals “expired”.
    assert db["connection"].execute(
        # Use “SELECT status FROM access_requests WHERE request_id = %s” in the operation started above.
        "SELECT status FROM access_requests WHERE request_id = %s", (request_id,)
    # Use “expired” in the operation started above.
    ).fetchone()["status"] == "expired"
    # Fail this check unless the opposite of one result row from the result of running “SELECT 1 FROM document_user_grants WHERE source_request_id = %s” with request ID.
    assert not db["connection"].execute(
        # Use “SELECT 1 FROM document_user_grants WHERE source_request_id = %s” in the operation started above.
        "SELECT 1 FROM document_user_grants WHERE source_request_id = %s", (request_id,)
    ).fetchone()
    # Save one result row from the result of running “SELECT outcome, reason_code FROM security_audit_events WHERE actor_u…” with “user_id” in requester as event.
    event = db["connection"].execute(
        # Read matching data from the security_audit_events table. The WHERE conditions decide which rows
        # qualify. The driver receives the values for the placeholders separately from the query text.
        "SELECT outcome, reason_code FROM security_audit_events "
        "WHERE actor_user_id = %s AND operation_key = 'access.execute' "
        "ORDER BY created_at DESC LIMIT 1",
        # Use “user_id” in requester in the operation started above.
        (requester["user_id"],),
    ).fetchone()
    # Fail this check unless “outcome” in event equals “denied”.
    assert event["outcome"] == "denied"
    # Fail this check unless “reason_code” in event equals “permission_denied”.
    assert event["reason_code"] == "permission_denied"


# Check that expired access request cannot execute even if approval is fresh.
def test_expired_access_request_cannot_execute_even_if_approval_is_fresh(
    # Accept client.
    client, make_user, db
):
    # Save make user using “employee” as requester.
    requester = make_user("employee")
    # Save make user using “human_approver” as approver.
    approver = make_user("human_approver")
    # Save document ID using “connection” in db as document ID.
    document_id = _document_id(db["connection"])
    # Save CSRF login using client, requester as requester CSRF.
    requester_csrf = _csrf_login(client, requester)
    # Save “request_id” in JSON on post using “/access-requests” on client as request ID.
    request_id = client.post(
        # Use “/access-requests” in the operation started above.
        "/access-requests",
        # Give this call a record with “document_id”, “justification” for JSON.
        json={"document_id": str(document_id), "justification": "Need this synthetic document for my exercise."},
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": requester_csrf},
    # Use “request_id” in the operation started above.
    ).json()["request_id"]
    # Run post using “/auth/logout”.
    client.post("/auth/logout", headers={"X-CSRF-Token": requester_csrf})
    # Save CSRF login using client, approver as approver CSRF.
    approver_csrf = _csrf_login(client, approver)
    # Fail this check unless status code from post using text combining “/admin/approvals/” with request ID on client equals 200.
    assert client.post(
        # Use text combining “/admin/approvals/” with request ID in the operation started above.
        f"/admin/approvals/{request_id}/decision",
        # Give this call a record with “decision” for JSON.
        json={"decision": "approve"},
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": approver_csrf},
    # Use 200 in the operation started above.
    ).status_code == 200
    # Run “UPDATE access_requests SET expires_at = now() - interval '1 second' …”.
    db["connection"].execute(
        # Change the matching records in the access_requests table. The WHERE conditions decide which rows
        # qualify. The driver receives the values for the placeholders separately from the query text.
        "UPDATE access_requests SET expires_at = now() - interval '1 second' WHERE request_id = %s",
        # Use request ID in the operation started above.
        (request_id,),
    )
    # Run post using “/auth/logout”.
    client.post("/auth/logout", headers={"X-CSRF-Token": approver_csrf})
    # Save CSRF login using client, requester as requester CSRF.
    requester_csrf = _csrf_login(client, requester)

    # Save post using text combining “/access-requests/” with request ID on client as response.
    response = client.post(
        # Use text combining “/access-requests/” with request ID in the operation started above.
        f"/access-requests/{request_id}/execute",
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": requester_csrf},
    )

    # Expect HTTP 409 because the operation conflicts with the current record or workflow state.
    assert response.status_code == 409
    # Fail this check unless the opposite of one result row from the result of running “SELECT 1 FROM document_user_grants WHERE source_request_id = %s” with request ID.
    assert not db["connection"].execute(
        # Use “SELECT 1 FROM document_user_grants WHERE source_request_id = %s” in the operation started above.
        "SELECT 1 FROM document_user_grants WHERE source_request_id = %s", (request_id,)
    ).fetchone()
