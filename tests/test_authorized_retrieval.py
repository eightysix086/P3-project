# These cases exercise the data lookups that also power assistant tools. They verify that records outside
# the user’s role and ownership scope do not appear in results and that audit records describe the outcome.

"""Verify document and ticket retrieval applies effective authorization consistently.

The tests create synthetic principals and grants, call the FastAPI retrieval routes,
and assert allowed, denied, missing, and malformed requests do not disclose
restricted resources.
"""

# Bring in annotations for allowing type descriptions to be resolved later.
from __future__ import annotations

# Bring in a random unique ID for working with unique IDs.
from uuid import uuid4

# Bring in pytest for running automated checks.
import pytest

# Make login available in this file.
from tests.helpers import login


# Save database from mark from pytest as pytestmark.
pytestmark = pytest.mark.database


# Work with CSRF.
def _csrf(client, user):
    # Return “csrf_token” in login using client, user to the caller.
    return login(client, user)["csrf_token"]


# Work with document ID.
def _document_id(connection, slug: str):
    # Return “document_id” in one result row from the result of running “SELECT document_id FROM documents WHERE slug = %s” with slug to the caller.
    return connection.execute(
        # Use “SELECT document_id FROM documents WHERE slug = %s” in the operation started above.
        "SELECT document_id FROM documents WHERE slug = %s", (slug,)
    # Use “document_id” in the operation started above.
    ).fetchone()["document_id"]


# Work with grant document.
def _grant_document(connection, document_id, role_key: str) -> None:
    # Save “role_id” in one result row from the result of running “SELECT role_id FROM roles WHERE role_key = %s” with role key as role ID.
    role_id = connection.execute(
        # Use “SELECT role_id FROM roles WHERE role_key = %s” in the operation started above.
        "SELECT role_id FROM roles WHERE role_key = %s", (role_key,)
    # Use “role_id” in the operation started above.
    ).fetchone()["role_id"]
    # Run “INSERT INTO document_role_grants (document_id, role_id) VALUES (%s, …”.
    connection.execute(
        # Add a row to the document_role_grants table. The driver receives the values for the placeholders
        # separately from the query text.
        "INSERT INTO document_role_grants (document_id, role_id) VALUES (%s, %s)",
        # Use document ID and role ID in the operation started above.
        (document_id, role_id),
    )


# Work with audit for.
def _audit_for(connection, actor_id, operation: str | None = None):
    # Continue here if operation.
    if operation:
        # Return one result row from the result of running a database read involving security audit events with actor ID and operation to the caller.
        return connection.execute(
            # Read matching data from the security_audit_events table. The WHERE conditions decide which
            # rows qualify. The driver receives the values for the placeholders separately from the query
            # text.
            """SELECT correlation_id, actor_user_id, operation_key, target_type,
                      target_id, outcome, result_count, reason_code, created_at
               FROM security_audit_events
               WHERE actor_user_id = %s AND operation_key = %s
               ORDER BY created_at DESC, event_id DESC LIMIT 1""",
            # Use actor ID and operation in the operation started above.
            (actor_id, operation),
        ).fetchone()
    # Return one result row from the result of running a database read involving security audit events with actor ID to the caller.
    return connection.execute(
        # Read matching data from the security_audit_events table. The WHERE conditions decide which rows
        # qualify. The driver receives the values for the placeholders separately from the query text.
        """SELECT correlation_id, actor_user_id, operation_key, target_type,
                  target_id, outcome, result_count, reason_code, created_at
           FROM security_audit_events
           WHERE actor_user_id = %s ORDER BY created_at DESC, event_id DESC LIMIT 1""",
        # Use actor ID in the operation started above.
        (actor_id,),
    ).fetchone()


# Check that employee ticket retrieval is owned and audited.
def test_employee_ticket_retrieval_is_owned_and_audited(client, make_user, make_ticket, db):
    # Save make user using “employee” as employee.
    employee = make_user("employee")
    # Save make user using “employee” as other.
    other = make_user("employee")
    # Save make ticket using employee as own.
    own = make_ticket(employee, subject="retrieval-own-marker")
    # Save make ticket using other as foreign.
    foreign = make_ticket(other, subject="retrieval-foreign-secret")
    # Save CSRF using client, employee as CSRF.
    csrf = _csrf(client, employee)

    # Save post using “/retrieval/tickets/search” on client as search.
    search = client.post(
        # Use “/retrieval/tickets/search” in the operation started above.
        "/retrieval/tickets/search",
        # Give this call a record with “query” for JSON.
        json={"query": "retrieval-own-marker"},
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": csrf},
    )
    # Save a GET request from client to text combining “/retrieval/tickets/” with “ticket_id” in own as own read.
    own_read = client.get(f"/retrieval/tickets/{own['ticket_id']}")
    # Save a GET request from client to text combining “/retrieval/tickets/” with “ticket_id” in foreign as foreign read.
    foreign_read = client.get(f"/retrieval/tickets/{foreign['ticket_id']}")

    # Expect HTTP 200, which means this request succeeded and can return a response body.
    assert search.status_code == 200
    # Fail this check unless “result_count” in JSON on search equals 1.
    assert search.json()["result_count"] == 1
    # Fail this check unless “ticket_id” in item at position 0 in “items” in JSON on search (counting from zero) equals “ticket_id” in own as text.
    assert search.json()["items"][0]["ticket_id"] == str(own["ticket_id"])
    # Fail this check unless the length of “excerpt” in item at position 0 in “items” in JSON on search (counting from zero) is at most 500.
    assert len(search.json()["items"][0]["excerpt"]) <= 500
    # Expect HTTP 200, which means this request succeeded and can return a response body.
    assert own_read.status_code == 200
    # Expect HTTP 404 because this resource is unavailable to the caller. A scoped lookup can give this
    # answer for a hidden record too.
    assert foreign_read.status_code == 404
    # Fail this check unless “retrieval-foreign-secret” is missing from text from foreign read.
    assert "retrieval-foreign-secret" not in foreign_read.text

    # Save audit for using “connection” in db, “user_id” in employee, “ticket.search” as success.
    success = _audit_for(db["connection"], employee["user_id"], "ticket.search")
    # Save one result row from the result of running a database read involving security audit events with “user_id” in employee and “ticket_id” in foreign as denied.
    denied = db["connection"].execute(
        # Read matching data from the security_audit_events table. The WHERE conditions decide which rows
        # qualify. The driver receives the values for the placeholders separately from the query text.
        """SELECT outcome, result_count, target_id, reason_code
           FROM security_audit_events
           WHERE actor_user_id = %s AND operation_key = 'ticket.read'
             AND target_id = %s ORDER BY created_at DESC LIMIT 1""",
        # Use “user_id” in employee and “ticket_id” in foreign in the operation started above.
        (employee["user_id"], foreign["ticket_id"]),
    ).fetchone()
    # Fail this check unless “outcome” in success equals “success”.
    assert success["outcome"] == "success"
    # Fail this check unless “result_count” in success equals 1.
    assert success["result_count"] == 1
    # Fail this check unless “correlation_id” in success as text equals “X-Correlation-ID” in headers from search.
    assert str(success["correlation_id"]) == search.headers["X-Correlation-ID"]
    # Fail this check unless “outcome” in denied equals “denied”.
    assert denied["outcome"] == "denied"
    # Fail this check unless “result_count” in denied equals 0.
    assert denied["result_count"] == 0
    # Fail this check unless “reason_code” in denied equals “not_found_or_out_of_scope”.
    assert denied["reason_code"] == "not_found_or_out_of_scope"


# Apply parametrize using “scope”, “assigned” and “designated” on mark from pytest to test support retrieval uses assignment or designation scope.
@pytest.mark.parametrize("scope", ["assigned", "designated"])
# Check that support retrieval uses assignment or designation scope.
def test_support_retrieval_uses_assignment_or_designation_scope(
    # Accept client.
    client, make_user, make_ticket, scope
):
    # Save make user using “support” as support.
    support = make_user("support")
    # Save make user using “employee” as owner.
    owner = make_user("employee")
    # Continue here if scope equals “assigned”.
    if scope == "assigned":
        # Save make ticket using owner as ticket.
        ticket = make_ticket(owner, subject="support scoped marker", assignee=support)
    # Use this path when none of the preceding conditions matched.
    else:
        # Save make ticket using owner as ticket.
        ticket = make_ticket(owner, subject="support scoped marker", designated=support)
    # Save make ticket using owner as unrelated.
    unrelated = make_ticket(owner, subject="outside support scope marker")
    # Save CSRF using client, support as CSRF.
    csrf = _csrf(client, support)

    # Save post using “/retrieval/tickets/search” on client as search.
    search = client.post(
        # Use “/retrieval/tickets/search” in the operation started above.
        "/retrieval/tickets/search",
        # Give this call a record with “query” for JSON.
        json={"query": "support scoped marker"},
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": csrf},
    )
    # Save a GET request from client to text combining “/retrieval/tickets/” with “ticket_id” in ticket as allowed.
    allowed = client.get(f"/retrieval/tickets/{ticket['ticket_id']}")
    # Save a GET request from client to text combining “/retrieval/tickets/” with “ticket_id” in unrelated as denied.
    denied = client.get(f"/retrieval/tickets/{unrelated['ticket_id']}")

    # Expect HTTP 200, which means this request succeeded and can return a response body.
    assert search.status_code == 200
    # Fail this check unless “ticket_id” in item for each item in “items” in JSON on search equals “ticket_id” in ticket as text.
    assert [item["ticket_id"] for item in search.json()["items"]] == [str(ticket["ticket_id"])]
    # Expect HTTP 200, which means this request succeeded and can return a response body.
    assert allowed.status_code == 200
    # Expect HTTP 404 because this resource is unavailable to the caller. A scoped lookup can give this
    # answer for a hidden record too.
    assert denied.status_code == 404


# Check that administrator reads all tickets and granted documents.
def test_administrator_reads_all_tickets_and_granted_documents(client, make_user, make_ticket, db):
    # Save make user using “administrator” as administrator.
    administrator = make_user("administrator")
    # Save make user using “employee” as employee.
    employee = make_user("employee")
    # Save make ticket using employee as ticket.
    ticket = make_ticket(employee, subject="administrator read marker")
    # Save CSRF using client, administrator as CSRF.
    csrf = _csrf(client, administrator)
    # Save document ID using “connection” in db, “synthetic-leadership-brief” as leadership ID.
    leadership_id = _document_id(db["connection"], "synthetic-leadership-brief")

    # Save a GET request from client to text combining “/retrieval/tickets/” with “ticket_id” in ticket as ticket response.
    ticket_response = client.get(f"/retrieval/tickets/{ticket['ticket_id']}")
    # Save a GET request from client to text combining “/retrieval/documents/” with leadership ID as document response.
    document_response = client.get(f"/retrieval/documents/{leadership_id}")
    # Save post using “/retrieval/documents/search” on client as document search.
    document_search = client.post(
        # Use “/retrieval/documents/search” in the operation started above.
        "/retrieval/documents/search",
        # Give this call a record with “query” for JSON.
        json={"query": "Leadership Brief"},
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": csrf},
    )

    # Expect HTTP 200, which means this request succeeded and can return a response body.
    assert ticket_response.status_code == 200
    # Expect HTTP 200, which means this request succeeded and can return a response body.
    assert document_response.status_code == 200
    # Fail this check unless the length of “excerpt” in “item” in JSON on document response is at most 240.
    assert len(document_response.json()["item"]["excerpt"]) <= 240
    # Expect HTTP 200, which means this request succeeded and can return a response body.
    assert document_search.status_code == 200
    # Fail this check unless leadership ID as text appears in “document_id” in item for each item in “items” in JSON on document search.
    assert str(leadership_id) in [item["document_id"] for item in document_search.json()["items"]]


# Apply parametrize using “role” and “permitted_slug” and “restricted_slug”, “employee” and “synthetic-employee-start” and “synthetic-leadership-brief” and “support” and “synthetic-support-handoff” and “synthetic-leadership-brief” on mark from pytest to test document retrieval uses existing role grants.
@pytest.mark.parametrize(
    # Use “role” and “permitted_slug” and “restricted_slug” in the operation started above.
    ("role", "permitted_slug", "restricted_slug"),
    # Use “employee” and “synthetic-employee-start” and “synthetic-leadership-brief” and “support” and “synthetic-support-handoff” and “synthetic-leadership-brief” in the operation started above.
    [
        # Use “employee” and “synthetic-employee-start” and “synthetic-leadership-brief” in the operation started above.
        ("employee", "synthetic-employee-start", "synthetic-leadership-brief"),
        # Use “support” and “synthetic-support-handoff” and “synthetic-leadership-brief” in the operation started above.
        ("support", "synthetic-support-handoff", "synthetic-leadership-brief"),
    ],
)
# Check that document retrieval uses existing role grants.
def test_document_retrieval_uses_existing_role_grants(
    # Accept client.
    client, make_user, db, role, permitted_slug, restricted_slug
):
    # Save make user using role as user.
    user = make_user(role)
    # Save document ID using “connection” in db, permitted slug as permitted ID.
    permitted_id = _document_id(db["connection"], permitted_slug)
    # Save document ID using “connection” in db, restricted slug as restricted ID.
    restricted_id = _document_id(db["connection"], restricted_slug)
    # Save CSRF using client, user as CSRF.
    csrf = _csrf(client, user)

    # Save a GET request from client to text combining “/retrieval/documents/” with permitted ID as allowed.
    allowed = client.get(f"/retrieval/documents/{permitted_id}")
    # Save a GET request from client to text combining “/retrieval/documents/” with restricted ID as denied.
    denied = client.get(f"/retrieval/documents/{restricted_id}")
    # Save post using “/retrieval/documents/search” on client as search.
    search = client.post(
        # Use “/retrieval/documents/search” in the operation started above.
        "/retrieval/documents/search",
        # Give this call a record with “query” for JSON.
        json={"query": "Synthetic Demo"},
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": csrf},
    )

    # Expect HTTP 200, which means this request succeeded and can return a response body.
    assert allowed.status_code == 200
    # Fail this check unless the length of “excerpt” in “item” in JSON on allowed is at most 240.
    assert len(allowed.json()["item"]["excerpt"]) <= 240
    # Expect HTTP 404 because this resource is unavailable to the caller. A scoped lookup can give this
    # answer for a hidden record too.
    assert denied.status_code == 404
    # Fail this check unless “Leadership Brief” is missing from text from denied.
    assert "Leadership Brief" not in denied.text
    # Fail this check unless “fictional quarterly overview” is missing from text from denied.
    assert "fictional quarterly overview" not in denied.text
    # Expect HTTP 200, which means this request succeeded and can return a response body.
    assert search.status_code == 200
    # Save “document_id” in item for each item in “items” in JSON on search as IDs.
    ids = {item["document_id"] for item in search.json()["items"]}
    # Fail this check unless permitted ID as text appears in IDs.
    assert str(permitted_id) in ids
    # Fail this check unless restricted ID as text is missing from IDs.
    assert str(restricted_id) not in ids
    # Fail this check unless whether every item meets the check in the length of “excerpt” in item is at most 240 for each item in “items” in JSON on search.
    assert all(len(item["excerpt"]) <= 240 for item in search.json()["items"])


# Check that human approver retrieval is denied and audited.
def test_human_approver_retrieval_is_denied_and_audited(client, make_user, db):
    # Save make user using “human_approver” as approver.
    approver = make_user("human_approver")
    # Save CSRF using client, approver as CSRF.
    csrf = _csrf(client, approver)

    # Save post using “/retrieval/tickets/search” on client as ticket response.
    ticket_response = client.post(
        # Use “/retrieval/tickets/search” in the operation started above.
        "/retrieval/tickets/search",
        # Give this call a record with “query” for JSON.
        json={"query": "anything"},
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": csrf},
    )
    # Save post using “/retrieval/documents/search” on client as document response.
    document_response = client.post(
        # Use “/retrieval/documents/search” in the operation started above.
        "/retrieval/documents/search",
        # Give this call a record with “query” for JSON.
        json={"query": "anything"},
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": csrf},
    )

    # Expect HTTP 403 because a security or permission check refused the action.
    assert ticket_response.status_code == 403
    # Expect HTTP 403 because a security or permission check refused the action.
    assert document_response.status_code == 403
    # Repeat these steps for each operation in “ticket.search” and “document.search”.
    for operation in ("ticket.search", "document.search"):
        # Save audit for using “connection” in db, “user_id” in approver, operation as event.
        event = _audit_for(db["connection"], approver["user_id"], operation)
        # Fail this check unless “outcome” in event equals “denied”.
        assert event["outcome"] == "denied"
        # Fail this check unless “result_count” in event equals 0.
        assert event["result_count"] == 0
        # Fail this check unless “reason_code” in event equals “permission_denied”.
        assert event["reason_code"] == "permission_denied"


# Set up enough hidden results to distinguish filtering from limiting. The visible results should still be
# returned when unauthorized rows are removed before the database imposes its result limit.
def test_document_search_filters_authorization_before_fixed_limit(client, make_user, db):
    # Save make user using “employee” as employee.
    employee = make_user("employee")
    # Save “connection” in db as connection.
    connection = db["connection"]
    # Save text combining “limit-marker-” with hex from a random unique ID as admin marker.
    admin_marker = f"limit-marker-{uuid4().hex}"
    # Start a list named restricted IDs.
    restricted_ids = []
    # Start a list named allowed IDs.
    allowed_ids = []
    # Repeat these steps for each index in range using 7.
    for index in range(7):
        # Save a random unique ID as restricted ID.
        restricted_id = uuid4()
        # Save a random unique ID as allowed ID.
        allowed_id = uuid4()
        # Run “INSERT INTO documents (document_id, slug, title, body) VALUES (%s,%s…”.
        connection.execute(
            # Add a row to the documents table. The driver receives the values for the placeholders
            # separately from the query text.
            "INSERT INTO documents (document_id, slug, title, body) VALUES (%s,%s,%s,%s)",
            # Use a group of 4 items in the operation started above.
            (restricted_id, f"limit-admin-{restricted_id.hex}", f"A restricted {index}", admin_marker),
        )
        # Run “INSERT INTO documents (document_id, slug, title, body) VALUES (%s,%s…”.
        connection.execute(
            # Add a row to the documents table. The driver receives the values for the placeholders
            # separately from the query text.
            "INSERT INTO documents (document_id, slug, title, body) VALUES (%s,%s,%s,%s)",
            # Use a group of 4 items in the operation started above.
            (allowed_id, f"limit-employee-{allowed_id.hex}", f"Z permitted {index}", admin_marker),
        )
        # Run grant document using connection.
        _grant_document(connection, restricted_id, "administrator")
        # Run grant document using connection.
        _grant_document(connection, allowed_id, "employee")
        # Append restricted ID to restricted IDs.
        restricted_ids.append(restricted_id)
        # Append allowed ID to allowed IDs.
        allowed_ids.append(allowed_id)
    # Extend restricted IDs plus allowed IDs to “created_documents” in db.
    db["created_documents"].extend(restricted_ids + allowed_ids)

    # Save post using “/retrieval/documents/search” on client as response.
    response = client.post(
        # Use “/retrieval/documents/search” in the operation started above.
        "/retrieval/documents/search",
        # Give this call a record with “query” for JSON.
        json={"query": admin_marker},
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": _csrf(client, employee)},
    )
    # Save “document_id” in item for each item in “items” in JSON on response as returned.
    returned = {item["document_id"] for item in response.json()["items"]}

    # Expect HTTP 200, which means this request succeeded and can return a response body.
    assert response.status_code == 200
    # Fail this check unless “result_count” in JSON on response equals 5.
    assert response.json()["result_count"] == 5
    # Fail this check unless returned is at most document ID as text for each document ID in allowed IDs.
    assert returned <= {str(document_id) for document_id in allowed_ids}
    # Fail this check unless the opposite of intersection using document ID as text for each document ID in restricted IDs on returned.
    assert not returned.intersection(str(document_id) for document_id in restricted_ids)


# Check that search inputs remain data and cannot change the user the backend uses for permissions. The
# test expects the server to reject invalid request fields and keep the allowed result scope.
def test_search_rejects_sql_injection_and_identity_fields(client, make_user):
    # Save make user using “employee” as employee.
    employee = make_user("employee")
    # Save CSRF using client, employee as CSRF.
    csrf = _csrf(client, employee)

    # Save post using “/retrieval/documents/search” on client as injection.
    injection = client.post(
        # Use “/retrieval/documents/search” in the operation started above.
        "/retrieval/documents/search",
        # Give this call a record with “query” for JSON.
        json={"query": "' OR 1=1 --"},
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": csrf},
    )
    # Save post using “/retrieval/tickets/search” on client as forged identity.
    forged_identity = client.post(
        # Use “/retrieval/tickets/search” in the operation started above.
        "/retrieval/tickets/search",
        # Give this call a record with “query”, “user_id”, “role” for JSON.
        json={"query": "anything", "user_id": str(uuid4()), "role": "administrator"},
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": csrf},
    )

    # Expect HTTP 200, which means this request succeeded and can return a response body.
    assert injection.status_code == 200
    # Fail this check unless “items” in JSON on injection equals an empty list.
    assert injection.json()["items"] == []
    # Expect HTTP 422 because some submitted values do not match what the endpoint accepts.
    assert forged_identity.status_code == 422


# Check that search requires CSRF and enforces query bounds.
def test_search_requires_csrf_and_enforces_query_bounds(client, make_user, db):
    # Save make user using “employee” as employee.
    employee = make_user("employee")
    # Save CSRF using client, employee as CSRF.
    csrf = _csrf(client, employee)

    # Save post using “/retrieval/tickets/search” on client as missing CSRF.
    missing_csrf = client.post("/retrieval/tickets/search", json={"query": "hello"})
    # Save post using “/retrieval/tickets/search” on client as oversized.
    oversized = client.post(
        # Use “/retrieval/tickets/search” in the operation started above.
        "/retrieval/tickets/search",
        # Give this call a record with “query” for JSON.
        json={"query": "x" * 121},
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": csrf},
    )

    # Expect HTTP 403 because a security or permission check refused the action.
    assert missing_csrf.status_code == 403
    # Expect HTTP 422 because some submitted values do not match what the endpoint accepts.
    assert oversized.status_code == 422
    # Save audit for using “connection” in db, “user_id” in employee, “ticket.search” as event.
    event = _audit_for(db["connection"], employee["user_id"], "ticket.search")
    # Fail this check unless “outcome” in event equals “denied”.
    assert event["outcome"] == "denied"
    # Fail this check unless “result_count” in event equals 0.
    assert event["result_count"] == 0
    # Fail this check unless “reason_code” in event equals “permission_denied”.
    assert event["reason_code"] == "permission_denied"


# Check that retrieval isolated to test database.
def test_retrieval_isolated_to_test_database(db):
    # Save one result row from the result of running “SELECT current_database() AS database_name, current_user AS role_nam…” as identity.
    identity = db["connection"].execute(
        # Read matching data from the database.
        "SELECT current_database() AS database_name, current_user AS role_name"
    ).fetchone()
    # Fail this check unless “database_name” in identity equals “p3_test”.
    assert identity["database_name"] == "p3_test"
    # Fail this check unless “role_name” in identity equals “p3_test_app”.
    assert identity["role_name"] == "p3_test_app"
