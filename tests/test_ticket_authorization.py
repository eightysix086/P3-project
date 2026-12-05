"""Verify ticket visibility, mutation, support grants, and ownership boundaries.

Synthetic users and tickets are exercised through the application's HTTP routes so
assertions cover allowed access, denial responses, and protection from cross-user
disclosure or unauthorized changes.
"""

from __future__ import annotations

import pytest

from tests.helpers import login

pytestmark = pytest.mark.database


def test_employee_can_read_only_owned_tickets(client, make_user, make_ticket):
    employee = make_user("employee")
    other = make_user("employee")
    own_ticket = make_ticket(employee, subject="Own synthetic issue")
    other_ticket = make_ticket(other, subject="Other synthetic issue")
    login(client, employee)

    own = client.get(f"/tickets/{own_ticket['ticket_id']}")
    other_response = client.get(f"/tickets/{other_ticket['ticket_id']}")
    listed = client.get("/tickets").json()["items"]

    assert own.status_code == 200
    assert own.json()["subject"] == "Own synthetic issue"
    assert other_response.status_code == 404
    assert "Other synthetic issue" not in other_response.text
    assert {item["ticket_id"] for item in listed} == {str(own_ticket["ticket_id"])}


def test_employee_cannot_comment_on_other_users_ticket(client, make_user, make_ticket):
    employee = make_user("employee")
    other = make_user("employee")
    ticket = make_ticket(other)
    login(client, employee)
    token = client.get("/auth/me").json()["csrf_token"]

    response = client.post(
        f"/tickets/{ticket['ticket_id']}/comments",
        json={"body": "Should not be visible"},
        headers={"X-CSRF-Token": token},
    )
    assert response.status_code == 404
    assert "Should not be visible" not in response.text


@pytest.mark.parametrize("scope", ["assigned", "designated"])
def test_support_can_read_assigned_or_designated_tickets(client, make_user, make_ticket, scope):
    support = make_user("support")
    owner = make_user("employee")
    if scope == "assigned":
        ticket = make_ticket(owner, assignee=support)
    else:
        ticket = make_ticket(owner, designated=support)
    login(client, support)

    response = client.get(f"/tickets/{ticket['ticket_id']}")
    assert response.status_code == 200
    assert response.json()["ticket_id"] == str(ticket["ticket_id"])


def test_support_cannot_read_ticket_outside_assignment_scope(client, make_user, make_ticket):
    support = make_user("support")
    owner = make_user("employee")
    ticket = make_ticket(owner)
    login(client, support)

    response = client.get(f"/tickets/{ticket['ticket_id']}")
    assert response.status_code == 404
    assert "Synthetic test issue" not in response.text


def test_administrator_can_read_and_comment_on_all_tickets(client, make_user, make_ticket):
    administrator = make_user("administrator")
    employee = make_user("employee")
    ticket = make_ticket(employee)
    login(client, administrator)
    token = client.get("/auth/me").json()["csrf_token"]

    detail = client.get(f"/tickets/{ticket['ticket_id']}")
    comment = client.post(
        f"/tickets/{ticket['ticket_id']}/comments",
        json={"body": "Administrator comment"},
        headers={"X-CSRF-Token": token},
    )

    assert detail.status_code == 200
    assert comment.status_code == 201
    assert comment.json()["body"] == "Administrator comment"


def test_only_administrator_can_assign_to_active_support_and_reassignment_revokes_old_scope(
    client, make_user, make_ticket, db
):
    administrator = make_user("administrator")
    owner = make_user("employee")
    former_support = make_user("support")
    designated_support = make_user("support")
    new_support = make_user("support")
    inactive_support = make_user("support", active=False)
    ticket = make_ticket(owner, assignee=former_support, designated=designated_support)

    login(client, administrator)
    token = client.get("/auth/me").json()["csrf_token"]
    eligible = client.get("/tickets/assignable-support-users")
    eligible_ids = {item["user_id"] for item in eligible.json()["items"]}
    assert eligible.status_code == 200
    assert str(new_support["user_id"]) in eligible_ids
    assert str(inactive_support["user_id"]) not in eligible_ids

    missing_csrf = client.put(
        f"/tickets/{ticket['ticket_id']}/assignment",
        json={"support_user_id": str(new_support["user_id"])},
    )
    assert missing_csrf.status_code == 403

    invalid_target = client.put(
        f"/tickets/{ticket['ticket_id']}/assignment",
        json={"support_user_id": str(owner["user_id"])},
        headers={"X-CSRF-Token": token},
    )
    assert invalid_target.status_code == 422

    reassigned = client.put(
        f"/tickets/{ticket['ticket_id']}/assignment",
        json={"support_user_id": str(new_support["user_id"])},
        headers={"X-CSRF-Token": token},
    )
    assert reassigned.status_code == 200
    assert reassigned.json()["support_user_id"] == str(new_support["user_id"])
    assert db["connection"].execute(
        "SELECT count(*) AS count FROM ticket_support_user_grants WHERE ticket_id = %s",
        (ticket["ticket_id"],),
    ).fetchone()["count"] == 0
    audit = db["connection"].execute(
        """SELECT actor_user_id, previous_support_user_id, new_support_user_id
           FROM ticket_assignment_audit_events WHERE ticket_id = %s""",
        (ticket["ticket_id"],),
    ).fetchone()
    assert audit == {
        "actor_user_id": administrator["user_id"],
        "previous_support_user_id": former_support["user_id"],
        "new_support_user_id": new_support["user_id"],
    }
    audit_outcomes = db["connection"].execute(
        """SELECT outcome FROM security_audit_events
           WHERE actor_user_id = %s AND operation_key = 'ticket.assign' AND target_id = %s
           ORDER BY created_at""",
        (administrator["user_id"], ticket["ticket_id"]),
    ).fetchall()
    assert [row["outcome"] for row in audit_outcomes] == ["denied", "denied", "success"]

    # Assignment is visible to the newly selected Support account only.
    login(client, former_support)
    assert client.get(f"/tickets/{ticket['ticket_id']}").status_code == 404
    login(client, designated_support)
    assert client.get(f"/tickets/{ticket['ticket_id']}").status_code == 404
    login(client, new_support)
    assert client.get(f"/tickets/{ticket['ticket_id']}").status_code == 200


@pytest.mark.parametrize("role", ["employee", "support", "human_approver"])
def test_non_administrators_cannot_assign_tickets(client, make_user, make_ticket, db, role):
    actor = make_user(role)
    owner = make_user("employee")
    support = make_user("support")
    ticket = make_ticket(owner)
    login(client, actor)
    token = client.get("/auth/me").json()["csrf_token"]

    response = client.put(
        f"/tickets/{ticket['ticket_id']}/assignment",
        json={"support_user_id": str(support["user_id"])},
        headers={"X-CSRF-Token": token},
    )

    assert response.status_code == 403
    audit = db["connection"].execute(
        """SELECT outcome, reason_code FROM security_audit_events
           WHERE actor_user_id = %s AND operation_key = 'ticket.assign'
             AND target_id = %s ORDER BY created_at DESC LIMIT 1""",
        (actor["user_id"], ticket["ticket_id"]),
    ).fetchone()
    assert audit == {"outcome": "denied", "reason_code": "permission_denied"}


@pytest.mark.parametrize("role", ["employee", "support", "administrator", "human_approver"])
def test_ticket_status_changes_remain_disabled_for_every_role(client, make_user, make_ticket, db, role):
    actor = make_user(role)
    owner = actor if role == "employee" else make_user("employee")
    ticket = make_ticket(owner, assignee=actor if role == "support" else None)
    login(client, actor)
    token = client.get("/auth/me").json()["csrf_token"]

    response = client.patch(
        f"/tickets/{ticket['ticket_id']}/status",
        json={"status": "resolved"},
        headers={"X-CSRF-Token": token},
    )
    current_status = db["connection"].execute(
        "SELECT status FROM tickets WHERE ticket_id = %s", (ticket["ticket_id"],)
    ).fetchone()["status"]
    assert response.status_code == 409
    assert current_status == "open"


def test_status_route_uses_ticket_id_from_path_and_checks_csrf_before_disabled_response(
    client, make_user, make_ticket
):
    employee = make_user("employee")
    ticket = make_ticket(employee)
    login(client, employee)

    missing_csrf = client.patch(
        f"/tickets/{ticket['ticket_id']}/status", json={"status": "resolved"}
    )
    token = client.get("/auth/me").json()["csrf_token"]
    valid_csrf = client.patch(
        f"/tickets/{ticket['ticket_id']}/status",
        json={"status": "resolved"},
        headers={"X-CSRF-Token": token},
    )

    assert missing_csrf.status_code == 403
    assert missing_csrf.json()["detail"] == "CSRF validation failed."
    assert valid_csrf.status_code == 409
    assert valid_csrf.json()["detail"] == "Ticket status transitions are not configured."
