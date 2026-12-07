# These cases compare ticket views and changes across employees, Support and administrators. They create
# ticket records for different accounts so the test can tell the difference between a visible and hidden
# ticket.

"""Verify ticket visibility, mutation, support grants, and ownership boundaries.

Synthetic users and tickets are exercised through the application's HTTP routes so
assertions cover allowed access, denial responses, and protection from cross-user
disclosure or unauthorized changes.
"""

# Bring in annotations for allowing type descriptions to be resolved later.
from __future__ import annotations

# Bring in pytest for running automated checks.
import pytest

# Make login available in this file.
from tests.helpers import login

# Save database from mark from pytest as pytestmark.
pytestmark = pytest.mark.database


# Check that employee can read only owned tickets.
def test_employee_can_read_only_owned_tickets(client, make_user, make_ticket):
    # Save make user using “employee” as employee.
    employee = make_user("employee")
    # Save make user using “employee” as other.
    other = make_user("employee")
    # Save make ticket using employee as own ticket.
    own_ticket = make_ticket(employee, subject="Own synthetic issue")
    # Save make ticket using other as other ticket.
    other_ticket = make_ticket(other, subject="Other synthetic issue")
    # Run login using client.
    login(client, employee)

    # Save a GET request from client to text combining “/tickets/” with “ticket_id” in own ticket as own.
    own = client.get(f"/tickets/{own_ticket['ticket_id']}")
    # Save a GET request from client to text combining “/tickets/” with “ticket_id” in other ticket as other response.
    other_response = client.get(f"/tickets/{other_ticket['ticket_id']}")
    # Save “items” in JSON on a GET request from client to “/tickets” as listed.
    listed = client.get("/tickets").json()["items"]

    # Expect HTTP 200, which means this request succeeded and can return a response body.
    assert own.status_code == 200
    # Fail this check unless “subject” in JSON on own equals “Own synthetic issue”.
    assert own.json()["subject"] == "Own synthetic issue"
    # Expect HTTP 404 because this resource is unavailable to the caller. A scoped lookup can give this
    # answer for a hidden record too.
    assert other_response.status_code == 404
    # Fail this check unless “Other synthetic issue” is missing from text from other response.
    assert "Other synthetic issue" not in other_response.text
    # Fail this check unless “ticket_id” in item for each item in listed equals “ticket_id” in own ticket as text.
    assert {item["ticket_id"] for item in listed} == {str(own_ticket["ticket_id"])}


# Check that employee cannot comment on other users ticket.
def test_employee_cannot_comment_on_other_users_ticket(client, make_user, make_ticket):
    # Save make user using “employee” as employee.
    employee = make_user("employee")
    # Save make user using “employee” as other.
    other = make_user("employee")
    # Save make ticket using other as ticket.
    ticket = make_ticket(other)
    # Run login using client.
    login(client, employee)
    # Save “csrf_token” in JSON on a GET request from client to “/auth/me” as token.
    token = client.get("/auth/me").json()["csrf_token"]

    # Save post using text combining “/tickets/” with “ticket_id” in ticket on client as response.
    response = client.post(
        # Use text combining “/tickets/” with “ticket_id” in ticket in the operation started above.
        f"/tickets/{ticket['ticket_id']}/comments",
        # Give this call a record with “body” for JSON.
        json={"body": "Should not be visible"},
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": token},
    )
    # Expect HTTP 404 because this resource is unavailable to the caller. A scoped lookup can give this
    # answer for a hidden record too.
    assert response.status_code == 404
    # Fail this check unless “Should not be visible” is missing from text from response.
    assert "Should not be visible" not in response.text


# Apply parametrize using “scope”, “assigned” and “designated” on mark from pytest to test support can read assigned or designated tickets.
@pytest.mark.parametrize("scope", ["assigned", "designated"])
# Check that support can read assigned or designated tickets.
def test_support_can_read_assigned_or_designated_tickets(client, make_user, make_ticket, scope):
    # Save make user using “support” as support.
    support = make_user("support")
    # Save make user using “employee” as owner.
    owner = make_user("employee")
    # Continue here if scope equals “assigned”.
    if scope == "assigned":
        # Save make ticket using owner as ticket.
        ticket = make_ticket(owner, assignee=support)
    # Use this path when none of the preceding conditions matched.
    else:
        # Save make ticket using owner as ticket.
        ticket = make_ticket(owner, designated=support)
    # Run login using client.
    login(client, support)

    # Save a GET request from client to text combining “/tickets/” with “ticket_id” in ticket as response.
    response = client.get(f"/tickets/{ticket['ticket_id']}")
    # Expect HTTP 200, which means this request succeeded and can return a response body.
    assert response.status_code == 200
    # Fail this check unless “ticket_id” in JSON on response equals “ticket_id” in ticket as text.
    assert response.json()["ticket_id"] == str(ticket["ticket_id"])


# Check that support cannot read ticket outside assignment scope.
def test_support_cannot_read_ticket_outside_assignment_scope(client, make_user, make_ticket):
    # Save make user using “support” as support.
    support = make_user("support")
    # Save make user using “employee” as owner.
    owner = make_user("employee")
    # Save make ticket using owner as ticket.
    ticket = make_ticket(owner)
    # Run login using client.
    login(client, support)

    # Save a GET request from client to text combining “/tickets/” with “ticket_id” in ticket as response.
    response = client.get(f"/tickets/{ticket['ticket_id']}")
    # Expect HTTP 404 because this resource is unavailable to the caller. A scoped lookup can give this
    # answer for a hidden record too.
    assert response.status_code == 404
    # Fail this check unless “Synthetic test issue” is missing from text from response.
    assert "Synthetic test issue" not in response.text


# Check that administrator can read and comment on all tickets.
def test_administrator_can_read_and_comment_on_all_tickets(client, make_user, make_ticket):
    # Save make user using “administrator” as administrator.
    administrator = make_user("administrator")
    # Save make user using “employee” as employee.
    employee = make_user("employee")
    # Save make ticket using employee as ticket.
    ticket = make_ticket(employee)
    # Run login using client.
    login(client, administrator)
    # Save “csrf_token” in JSON on a GET request from client to “/auth/me” as token.
    token = client.get("/auth/me").json()["csrf_token"]

    # Save a GET request from client to text combining “/tickets/” with “ticket_id” in ticket as detail.
    detail = client.get(f"/tickets/{ticket['ticket_id']}")
    # Save post using text combining “/tickets/” with “ticket_id” in ticket on client as comment.
    comment = client.post(
        # Use text combining “/tickets/” with “ticket_id” in ticket in the operation started above.
        f"/tickets/{ticket['ticket_id']}/comments",
        # Give this call a record with “body” for JSON.
        json={"body": "Administrator comment"},
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": token},
    )

    # Expect HTTP 200, which means this request succeeded and can return a response body.
    assert detail.status_code == 200
    # Expect HTTP 201, the status used when the server saves a new resource.
    assert comment.status_code == 201
    # Fail this check unless “body” in JSON on comment equals “Administrator comment”.
    assert comment.json()["body"] == "Administrator comment"


# Check that only administrator can assign to active support and reassignment revokes old scope.
def test_only_administrator_can_assign_to_active_support_and_reassignment_revokes_old_scope(
    # Accept client.
    client, make_user, make_ticket, db
):
    # Save make user using “administrator” as administrator.
    administrator = make_user("administrator")
    # Save make user using “employee” as owner.
    owner = make_user("employee")
    # Save make user using “support” as former support.
    former_support = make_user("support")
    # Save make user using “support” as designated support.
    designated_support = make_user("support")
    # Save make user using “support” as new support.
    new_support = make_user("support")
    # Save make user using “support” as inactive support.
    inactive_support = make_user("support", active=False)
    # Save make ticket using owner as ticket.
    ticket = make_ticket(owner, assignee=former_support, designated=designated_support)

    # Run login using client.
    login(client, administrator)
    # Save “csrf_token” in JSON on a GET request from client to “/auth/me” as token.
    token = client.get("/auth/me").json()["csrf_token"]
    # Save a GET request from client to “/tickets/assignable-support-users” as eligible.
    eligible = client.get("/tickets/assignable-support-users")
    # Save “user_id” in item for each item in “items” in JSON on eligible as eligible IDs.
    eligible_ids = {item["user_id"] for item in eligible.json()["items"]}
    # Expect HTTP 200, which means this request succeeded and can return a response body.
    assert eligible.status_code == 200
    # Fail this check unless “user_id” in new support as text appears in eligible IDs.
    assert str(new_support["user_id"]) in eligible_ids
    # Fail this check unless “user_id” in inactive support as text is missing from eligible IDs.
    assert str(inactive_support["user_id"]) not in eligible_ids

    # Save put using text combining “/tickets/” with “ticket_id” in ticket on client as missing CSRF.
    missing_csrf = client.put(
        # Use text combining “/tickets/” with “ticket_id” in ticket in the operation started above.
        f"/tickets/{ticket['ticket_id']}/assignment",
        # Give this call a record with “support_user_id” for JSON.
        json={"support_user_id": str(new_support["user_id"])},
    )
    # Expect HTTP 403 because a security or permission check refused the action.
    assert missing_csrf.status_code == 403

    # Save put using text combining “/tickets/” with “ticket_id” in ticket on client as invalid target.
    invalid_target = client.put(
        # Use text combining “/tickets/” with “ticket_id” in ticket in the operation started above.
        f"/tickets/{ticket['ticket_id']}/assignment",
        # Give this call a record with “support_user_id” for JSON.
        json={"support_user_id": str(owner["user_id"])},
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": token},
    )
    # Expect HTTP 422 because some submitted values do not match what the endpoint accepts.
    assert invalid_target.status_code == 422

    # Save put using text combining “/tickets/” with “ticket_id” in ticket on client as reassigned.
    reassigned = client.put(
        # Use text combining “/tickets/” with “ticket_id” in ticket in the operation started above.
        f"/tickets/{ticket['ticket_id']}/assignment",
        # Give this call a record with “support_user_id” for JSON.
        json={"support_user_id": str(new_support["user_id"])},
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": token},
    )
    # Expect HTTP 200, which means this request succeeded and can return a response body.
    assert reassigned.status_code == 200
    # Fail this check unless “support_user_id” in JSON on reassigned equals “user_id” in new support as text.
    assert reassigned.json()["support_user_id"] == str(new_support["user_id"])
    # Fail this check unless “count” in one result row from the result of running “SELECT count(*) AS count FROM ticket_support_user_grants WHERE ticke…” with “ticket_id” in ticket equals 0.
    assert db["connection"].execute(
        # Read matching data from the ticket_support_user_grants table. The WHERE conditions decide which
        # rows qualify. The driver receives the values for the placeholders separately from the query text.
        "SELECT count(*) AS count FROM ticket_support_user_grants WHERE ticket_id = %s",
        # Use “ticket_id” in ticket in the operation started above.
        (ticket["ticket_id"],),
    # Use 0 in the operation started above.
    ).fetchone()["count"] == 0
    # Save one result row from the result of running a database read involving ticket assignment audit events with “ticket_id” in ticket as audit.
    audit = db["connection"].execute(
        # Read matching data from the ticket_assignment_audit_events table. The WHERE conditions decide
        # which rows qualify. The driver receives the values for the placeholders separately from the query
        # text.
        """SELECT actor_user_id, previous_support_user_id, new_support_user_id
           FROM ticket_assignment_audit_events WHERE ticket_id = %s""",
        # Use “ticket_id” in ticket in the operation started above.
        (ticket["ticket_id"],),
    ).fetchone()
    # Fail this check unless audit equals a record with “actor_user_id”, “previous_support_user_id”, “new_support_user_id”.
    assert audit == {
        # Put “user_id” in administrator in the “actor_user_id” field.
        "actor_user_id": administrator["user_id"],
        # Put “user_id” in former support in the “previous_support_user_id” field.
        "previous_support_user_id": former_support["user_id"],
        # Put “user_id” in new support in the “new_support_user_id” field.
        "new_support_user_id": new_support["user_id"],
    }
    # Save all result rows from the result of running a database read involving security audit events with “user_id” in administrator and “ticket_id” in ticket as audit outcomes.
    audit_outcomes = db["connection"].execute(
        # Read matching data from the security_audit_events table. The WHERE conditions decide which rows
        # qualify. The driver receives the values for the placeholders separately from the query text.
        """SELECT outcome FROM security_audit_events
           WHERE actor_user_id = %s AND operation_key = 'ticket.assign' AND target_id = %s
           ORDER BY created_at""",
        # Use “user_id” in administrator and “ticket_id” in ticket in the operation started above.
        (administrator["user_id"], ticket["ticket_id"]),
    ).fetchall()
    # Fail this check unless “outcome” in row for each row in audit outcomes equals “denied” and “denied” and “success”.
    assert [row["outcome"] for row in audit_outcomes] == ["denied", "denied", "success"]

    # Run login using client.
    login(client, former_support)
    # Fail this check unless status code from a GET request from client to text combining “/tickets/” with “ticket_id” in ticket equals 404.
    assert client.get(f"/tickets/{ticket['ticket_id']}").status_code == 404
    # Run login using client.
    login(client, designated_support)
    # Fail this check unless status code from a GET request from client to text combining “/tickets/” with “ticket_id” in ticket equals 404.
    assert client.get(f"/tickets/{ticket['ticket_id']}").status_code == 404
    # Run login using client.
    login(client, new_support)
    # Fail this check unless status code from a GET request from client to text combining “/tickets/” with “ticket_id” in ticket equals 200.
    assert client.get(f"/tickets/{ticket['ticket_id']}").status_code == 200


# Apply parametrize using “role”, “employee” and “support” and “human_approver” on mark from pytest to test non administrators cannot assign tickets.
@pytest.mark.parametrize("role", ["employee", "support", "human_approver"])
# Check that non administrators cannot assign tickets.
def test_non_administrators_cannot_assign_tickets(client, make_user, make_ticket, db, role):
    # Save make user using role as actor.
    actor = make_user(role)
    # Save make user using “employee” as owner.
    owner = make_user("employee")
    # Save make user using “support” as support.
    support = make_user("support")
    # Save make ticket using owner as ticket.
    ticket = make_ticket(owner)
    # Run login using client.
    login(client, actor)
    # Save “csrf_token” in JSON on a GET request from client to “/auth/me” as token.
    token = client.get("/auth/me").json()["csrf_token"]

    # Save put using text combining “/tickets/” with “ticket_id” in ticket on client as response.
    response = client.put(
        # Use text combining “/tickets/” with “ticket_id” in ticket in the operation started above.
        f"/tickets/{ticket['ticket_id']}/assignment",
        # Give this call a record with “support_user_id” for JSON.
        json={"support_user_id": str(support["user_id"])},
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": token},
    )

    # Expect HTTP 403 because a security or permission check refused the action.
    assert response.status_code == 403
    # Save one result row from the result of running a database read involving security audit events with “user_id” in actor and “ticket_id” in ticket as audit.
    audit = db["connection"].execute(
        # Read matching data from the security_audit_events table. The WHERE conditions decide which rows
        # qualify. The driver receives the values for the placeholders separately from the query text.
        """SELECT outcome, reason_code FROM security_audit_events
           WHERE actor_user_id = %s AND operation_key = 'ticket.assign'
             AND target_id = %s ORDER BY created_at DESC LIMIT 1""",
        # Use “user_id” in actor and “ticket_id” in ticket in the operation started above.
        (actor["user_id"], ticket["ticket_id"]),
    ).fetchone()
    # Fail this check unless audit equals a record with “outcome”, “reason_code”.
    assert audit == {"outcome": "denied", "reason_code": "permission_denied"}


# Apply parametrize using “role”, a list of 4 items on mark from pytest to test ticket status changes remain disabled for every role.
@pytest.mark.parametrize("role", ["employee", "support", "administrator", "human_approver"])
# Check that ticket status changes remain disabled for every role.
def test_ticket_status_changes_remain_disabled_for_every_role(client, make_user, make_ticket, db, role):
    # Save make user using role as actor.
    actor = make_user(role)
    # Save actor when role equals “employee”, otherwise make user using “employee” as owner.
    owner = actor if role == "employee" else make_user("employee")
    # Save make ticket using owner as ticket.
    ticket = make_ticket(owner, assignee=actor if role == "support" else None)
    # Run login using client.
    login(client, actor)
    # Save “csrf_token” in JSON on a GET request from client to “/auth/me” as token.
    token = client.get("/auth/me").json()["csrf_token"]

    # Save patch using text combining “/tickets/” with “ticket_id” in ticket on client as response.
    response = client.patch(
        # Use text combining “/tickets/” with “ticket_id” in ticket in the operation started above.
        f"/tickets/{ticket['ticket_id']}/status",
        # Give this call a record with “status” for JSON.
        json={"status": "resolved"},
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": token},
    )
    # Save “status” in one result row from the result of running “SELECT status FROM tickets WHERE ticket_id = %s” with “ticket_id” in ticket as current status.
    current_status = db["connection"].execute(
        # Use “SELECT status FROM tickets WHERE ticket_id = %s” in the operation started above.
        "SELECT status FROM tickets WHERE ticket_id = %s", (ticket["ticket_id"],)
    # Use “status” in the operation started above.
    ).fetchone()["status"]
    # Expect HTTP 409 because the operation conflicts with the current record or workflow state.
    assert response.status_code == 409
    # Fail this check unless current status equals “open”.
    assert current_status == "open"


# Check that status route uses ticket ID from path and checks CSRF before disabled response.
def test_status_route_uses_ticket_id_from_path_and_checks_csrf_before_disabled_response(
    # Accept client.
    client, make_user, make_ticket
):
    # Save make user using “employee” as employee.
    employee = make_user("employee")
    # Save make ticket using employee as ticket.
    ticket = make_ticket(employee)
    # Run login using client.
    login(client, employee)

    # Save patch using text combining “/tickets/” with “ticket_id” in ticket on client as missing CSRF.
    missing_csrf = client.patch(
        # Give this call a record with “status” for JSON.
        f"/tickets/{ticket['ticket_id']}/status", json={"status": "resolved"}
    )
    # Save “csrf_token” in JSON on a GET request from client to “/auth/me” as token.
    token = client.get("/auth/me").json()["csrf_token"]
    # Save patch using text combining “/tickets/” with “ticket_id” in ticket on client as valid CSRF.
    valid_csrf = client.patch(
        # Use text combining “/tickets/” with “ticket_id” in ticket in the operation started above.
        f"/tickets/{ticket['ticket_id']}/status",
        # Give this call a record with “status” for JSON.
        json={"status": "resolved"},
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": token},
    )

    # Expect HTTP 403 because a security or permission check refused the action.
    assert missing_csrf.status_code == 403
    # Fail this check unless “detail” in JSON on missing CSRF equals “CSRF validation failed.”.
    assert missing_csrf.json()["detail"] == "CSRF validation failed."
    # Expect HTTP 409 because the operation conflicts with the current record or workflow state.
    assert valid_csrf.status_code == 409
    # Fail this check unless “detail” in JSON on valid CSRF equals “Ticket status transitions are not configured.”.
    assert valid_csrf.json()["detail"] == "Ticket status transitions are not configured."
