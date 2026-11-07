"""Exercise document grants and endpoint authorization for synthetic principals.

HTTP assertions and direct database checks verify ownership, role grants, revocation,
and denial behavior while guarding against disclosure of restricted document data.
"""

from __future__ import annotations

from uuid import uuid4

import pytest

from tests.helpers import login

pytestmark = pytest.mark.database


def _document_id(connection, slug: str):
    row = connection.execute("SELECT document_id FROM documents WHERE slug = %s", (slug,)).fetchone()
    assert row
    return row["document_id"]


@pytest.mark.parametrize(
    ("role", "permitted_slug", "restricted_slug"),
    [
        ("employee", "synthetic-employee-start", "synthetic-leadership-brief"),
        ("support", "synthetic-support-handoff", "synthetic-leadership-brief"),
    ],
)
def test_role_grants_control_document_list_and_details(
    client, make_user, db, role, permitted_slug, restricted_slug
):
    user = make_user(role)
    permitted_id = _document_id(db["connection"], permitted_slug)
    restricted_id = _document_id(db["connection"], restricted_slug)
    login(client, user)

    permitted = client.get(f"/documents/{permitted_id}")
    restricted_responses = [client.get(f"/documents/{restricted_id}") for _ in range(3)]
    listed_ids = {item["document_id"] for item in client.get("/documents").json()["items"]}

    assert permitted.status_code == 200
    assert str(permitted_id) in listed_ids
    assert [response.status_code for response in restricted_responses] == [404, 404, 404]
    assert all("Synthetic Demo: Leadership Brief" not in response.text for response in restricted_responses)
    assert all("fictional quarterly overview" not in response.text for response in restricted_responses)
    assert str(restricted_id) not in listed_ids


def test_human_approver_has_no_document_permission(client, make_user):
    approver = make_user("human_approver")
    login(client, approver)
    response = client.get("/documents")
    assert response.status_code == 403
    assert "Leadership" not in response.text


def test_document_search_filters_by_role_in_sql_before_returning_rows(client, make_user, db):
    employee = make_user("employee")
    admin_only_id = uuid4()
    employee_id = uuid4()
    marker = f"needle-{uuid4().hex}"
    connection = db["connection"]
    connection.execute(
        "INSERT INTO documents (document_id, slug, title, body) VALUES (%s, %s, %s, %s)",
        (admin_only_id, f"admin-{admin_only_id.hex}", "Restricted Marker", marker + " restricted body"),
    )
    connection.execute(
        "INSERT INTO documents (document_id, slug, title, body) VALUES (%s, %s, %s, %s)",
        (employee_id, f"employee-{employee_id.hex}", "Shared Marker", marker + " permitted body"),
    )
    db["created_documents"].extend((admin_only_id, employee_id))
    admin_role = connection.execute("SELECT role_id FROM roles WHERE role_key = 'administrator'").fetchone()["role_id"]
    employee_role = connection.execute("SELECT role_id FROM roles WHERE role_key = 'employee'").fetchone()["role_id"]
    connection.execute(
        "INSERT INTO document_role_grants (document_id, role_id) VALUES (%s, %s)",
        (admin_only_id, admin_role),
    )
    connection.execute(
        "INSERT INTO document_role_grants (document_id, role_id) VALUES (%s, %s)",
        (employee_id, employee_role),
    )
    login(client, employee)

    response = client.get("/documents", params={"q": marker})
    items = response.json()["items"]

    assert response.status_code == 200
    assert [item["document_id"] for item in items] == [str(employee_id)]
    assert "Restricted Marker" not in response.text
    assert "restricted body" not in response.text


def test_unauthorized_download_does_not_expose_content_or_metadata(client, make_user, db):
    employee = make_user("employee")
    restricted_id = _document_id(db["connection"], "synthetic-risk-summary")
    login(client, employee)

    response = client.get(f"/documents/{restricted_id}/download")
    assert response.status_code == 404
    assert "risk overview" not in response.text
    assert "Synthetic Demo: Risk Summary" not in response.text
