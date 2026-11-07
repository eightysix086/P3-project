"""Verify document and ticket retrieval applies effective authorization consistently.

The tests create synthetic principals and grants, call the FastAPI retrieval routes,
and assert allowed, denied, missing, and malformed requests do not disclose
restricted resources.
"""

from __future__ import annotations

from uuid import uuid4

import pytest

from tests.helpers import login


pytestmark = pytest.mark.database


def _csrf(client, user):
    return login(client, user)["csrf_token"]


def _document_id(connection, slug: str):
    return connection.execute(
        "SELECT document_id FROM documents WHERE slug = %s", (slug,)
    ).fetchone()["document_id"]


def _grant_document(connection, document_id, role_key: str) -> None:
    role_id = connection.execute(
        "SELECT role_id FROM roles WHERE role_key = %s", (role_key,)
    ).fetchone()["role_id"]
    connection.execute(
        "INSERT INTO document_role_grants (document_id, role_id) VALUES (%s, %s)",
        (document_id, role_id),
    )


def _audit_for(connection, actor_id, operation: str | None = None):
    if operation:
        return connection.execute(
            """SELECT correlation_id, actor_user_id, operation_key, target_type,
                      target_id, outcome, result_count, reason_code, created_at
               FROM security_audit_events
               WHERE actor_user_id = %s AND operation_key = %s
               ORDER BY created_at DESC, event_id DESC LIMIT 1""",
            (actor_id, operation),
        ).fetchone()
    return connection.execute(
        """SELECT correlation_id, actor_user_id, operation_key, target_type,
                  target_id, outcome, result_count, reason_code, created_at
           FROM security_audit_events
           WHERE actor_user_id = %s ORDER BY created_at DESC, event_id DESC LIMIT 1""",
        (actor_id,),
    ).fetchone()


def test_employee_ticket_retrieval_is_owned_and_audited(client, make_user, make_ticket, db):
    employee = make_user("employee")
    other = make_user("employee")
    own = make_ticket(employee, subject="retrieval-own-marker")
    foreign = make_ticket(other, subject="retrieval-foreign-secret")
    csrf = _csrf(client, employee)

    search = client.post(
        "/retrieval/tickets/search",
        json={"query": "retrieval-own-marker"},
        headers={"X-CSRF-Token": csrf},
    )
    own_read = client.get(f"/retrieval/tickets/{own['ticket_id']}")
    foreign_read = client.get(f"/retrieval/tickets/{foreign['ticket_id']}")

    assert search.status_code == 200
    assert search.json()["result_count"] == 1
    assert search.json()["items"][0]["ticket_id"] == str(own["ticket_id"])
    assert len(search.json()["items"][0]["excerpt"]) <= 500
    assert own_read.status_code == 200
    assert foreign_read.status_code == 404
    assert "retrieval-foreign-secret" not in foreign_read.text

    success = _audit_for(db["connection"], employee["user_id"], "ticket.search")
    denied = db["connection"].execute(
        """SELECT outcome, result_count, target_id, reason_code
           FROM security_audit_events
           WHERE actor_user_id = %s AND operation_key = 'ticket.read'
             AND target_id = %s ORDER BY created_at DESC LIMIT 1""",
        (employee["user_id"], foreign["ticket_id"]),
    ).fetchone()
    assert success["outcome"] == "success"
    assert success["result_count"] == 1
    assert str(success["correlation_id"]) == search.headers["X-Correlation-ID"]
    assert denied["outcome"] == "denied"
    assert denied["result_count"] == 0
    assert denied["reason_code"] == "not_found_or_out_of_scope"


@pytest.mark.parametrize("scope", ["assigned", "designated"])
def test_support_retrieval_uses_assignment_or_designation_scope(
    client, make_user, make_ticket, scope
):
    support = make_user("support")
    owner = make_user("employee")
    if scope == "assigned":
        ticket = make_ticket(owner, subject="support scoped marker", assignee=support)
    else:
        ticket = make_ticket(owner, subject="support scoped marker", designated=support)
    unrelated = make_ticket(owner, subject="outside support scope marker")
    csrf = _csrf(client, support)

    search = client.post(
        "/retrieval/tickets/search",
        json={"query": "support scoped marker"},
        headers={"X-CSRF-Token": csrf},
    )
    allowed = client.get(f"/retrieval/tickets/{ticket['ticket_id']}")
    denied = client.get(f"/retrieval/tickets/{unrelated['ticket_id']}")

    assert search.status_code == 200
    assert [item["ticket_id"] for item in search.json()["items"]] == [str(ticket["ticket_id"])]
    assert allowed.status_code == 200
    assert denied.status_code == 404


def test_administrator_reads_all_tickets_and_granted_documents(client, make_user, make_ticket, db):
    administrator = make_user("administrator")
    employee = make_user("employee")
    ticket = make_ticket(employee, subject="administrator read marker")
    csrf = _csrf(client, administrator)
    leadership_id = _document_id(db["connection"], "synthetic-leadership-brief")

    ticket_response = client.get(f"/retrieval/tickets/{ticket['ticket_id']}")
    document_response = client.get(f"/retrieval/documents/{leadership_id}")
    document_search = client.post(
        "/retrieval/documents/search",
        json={"query": "Leadership Brief"},
        headers={"X-CSRF-Token": csrf},
    )

    assert ticket_response.status_code == 200
    assert document_response.status_code == 200
    assert len(document_response.json()["item"]["excerpt"]) <= 240
    assert document_search.status_code == 200
    assert str(leadership_id) in [item["document_id"] for item in document_search.json()["items"]]


@pytest.mark.parametrize(
    ("role", "permitted_slug", "restricted_slug"),
    [
        ("employee", "synthetic-employee-start", "synthetic-leadership-brief"),
        ("support", "synthetic-support-handoff", "synthetic-leadership-brief"),
    ],
)
def test_document_retrieval_uses_existing_role_grants(
    client, make_user, db, role, permitted_slug, restricted_slug
):
    user = make_user(role)
    permitted_id = _document_id(db["connection"], permitted_slug)
    restricted_id = _document_id(db["connection"], restricted_slug)
    csrf = _csrf(client, user)

    allowed = client.get(f"/retrieval/documents/{permitted_id}")
    denied = client.get(f"/retrieval/documents/{restricted_id}")
    search = client.post(
        "/retrieval/documents/search",
        json={"query": "Synthetic Demo"},
        headers={"X-CSRF-Token": csrf},
    )

    assert allowed.status_code == 200
    assert len(allowed.json()["item"]["excerpt"]) <= 240
    assert denied.status_code == 404
    assert "Leadership Brief" not in denied.text
    assert "fictional quarterly overview" not in denied.text
    assert search.status_code == 200
    ids = {item["document_id"] for item in search.json()["items"]}
    assert str(permitted_id) in ids
    assert str(restricted_id) not in ids
    assert all(len(item["excerpt"]) <= 240 for item in search.json()["items"])


def test_human_approver_retrieval_is_denied_and_audited(client, make_user, db):
    approver = make_user("human_approver")
    csrf = _csrf(client, approver)

    ticket_response = client.post(
        "/retrieval/tickets/search",
        json={"query": "anything"},
        headers={"X-CSRF-Token": csrf},
    )
    document_response = client.post(
        "/retrieval/documents/search",
        json={"query": "anything"},
        headers={"X-CSRF-Token": csrf},
    )

    assert ticket_response.status_code == 403
    assert document_response.status_code == 403
    for operation in ("ticket.search", "document.search"):
        event = _audit_for(db["connection"], approver["user_id"], operation)
        assert event["outcome"] == "denied"
        assert event["result_count"] == 0
        assert event["reason_code"] == "permission_denied"


def test_document_search_filters_authorization_before_fixed_limit(client, make_user, db):
    employee = make_user("employee")
    connection = db["connection"]
    admin_marker = f"limit-marker-{uuid4().hex}"
    restricted_ids = []
    allowed_ids = []
    for index in range(7):
        restricted_id = uuid4()
        allowed_id = uuid4()
        connection.execute(
            "INSERT INTO documents (document_id, slug, title, body) VALUES (%s,%s,%s,%s)",
            (restricted_id, f"limit-admin-{restricted_id.hex}", f"A restricted {index}", admin_marker),
        )
        connection.execute(
            "INSERT INTO documents (document_id, slug, title, body) VALUES (%s,%s,%s,%s)",
            (allowed_id, f"limit-employee-{allowed_id.hex}", f"Z permitted {index}", admin_marker),
        )
        _grant_document(connection, restricted_id, "administrator")
        _grant_document(connection, allowed_id, "employee")
        restricted_ids.append(restricted_id)
        allowed_ids.append(allowed_id)
    db["created_documents"].extend(restricted_ids + allowed_ids)

    response = client.post(
        "/retrieval/documents/search",
        json={"query": admin_marker},
        headers={"X-CSRF-Token": _csrf(client, employee)},
    )
    returned = {item["document_id"] for item in response.json()["items"]}

    assert response.status_code == 200
    assert response.json()["result_count"] == 5
    assert returned <= {str(document_id) for document_id in allowed_ids}
    assert not returned.intersection(str(document_id) for document_id in restricted_ids)


def test_search_rejects_sql_injection_and_identity_fields(client, make_user):
    employee = make_user("employee")
    csrf = _csrf(client, employee)

    injection = client.post(
        "/retrieval/documents/search",
        json={"query": "' OR 1=1 --"},
        headers={"X-CSRF-Token": csrf},
    )
    forged_identity = client.post(
        "/retrieval/tickets/search",
        json={"query": "anything", "user_id": str(uuid4()), "role": "administrator"},
        headers={"X-CSRF-Token": csrf},
    )

    assert injection.status_code == 200
    assert injection.json()["items"] == []
    assert forged_identity.status_code == 422


def test_search_requires_csrf_and_enforces_query_bounds(client, make_user, db):
    employee = make_user("employee")
    csrf = _csrf(client, employee)

    missing_csrf = client.post("/retrieval/tickets/search", json={"query": "hello"})
    oversized = client.post(
        "/retrieval/tickets/search",
        json={"query": "x" * 121},
        headers={"X-CSRF-Token": csrf},
    )

    assert missing_csrf.status_code == 403
    assert oversized.status_code == 422
    event = _audit_for(db["connection"], employee["user_id"], "ticket.search")
    assert event["outcome"] == "denied"
    assert event["result_count"] == 0
    assert event["reason_code"] == "permission_denied"


def test_retrieval_isolated_to_test_database(db):
    identity = db["connection"].execute(
        "SELECT current_database() AS database_name, current_user AS role_name"
    ).fetchone()
    assert identity["database_name"] == "p3_test"
    assert identity["role_name"] == "p3_test_app"
