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


def test_administrator_can_read_all_tickets_but_cannot_comment(client, make_user, make_ticket):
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
    assert comment.status_code == 403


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
