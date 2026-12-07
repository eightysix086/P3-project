# These cases create documents with different grants and compare what an account can list, open, search or
# download. Both a response code and its contents can matter, because metadata can reveal a hidden document
# too.

"""Exercise document grants and endpoint authorization for synthetic principals.

HTTP assertions and direct database checks verify ownership, role grants, revocation,
and denial behavior while guarding against disclosure of restricted document data.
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


# Work with document ID.
def _document_id(connection, slug: str):
    # Save one result row from the result of running “SELECT document_id FROM documents WHERE slug = %s” with slug as row.
    row = connection.execute("SELECT document_id FROM documents WHERE slug = %s", (slug,)).fetchone()
    # Fail this check unless row.
    assert row
    # Return “document_id” in row to the caller.
    return row["document_id"]


# Apply parametrize using “role” and “permitted_slug” and “restricted_slug”, “employee” and “synthetic-employee-start” and “synthetic-leadership-brief” and “support” and “synthetic-support-handoff” and “synthetic-leadership-brief” on mark from pytest to test role grants control document list and details.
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
# Check that role grants control document list and details.
def test_role_grants_control_document_list_and_details(
    # Accept client.
    client, make_user, db, role, permitted_slug, restricted_slug
):
    # Save make user using role as user.
    user = make_user(role)
    # Save document ID using “connection” in db, permitted slug as permitted ID.
    permitted_id = _document_id(db["connection"], permitted_slug)
    # Save document ID using “connection” in db, restricted slug as restricted ID.
    restricted_id = _document_id(db["connection"], restricted_slug)
    # Run login using client.
    login(client, user)

    # Save a GET request from client to text combining “/documents/” with permitted ID as permitted.
    permitted = client.get(f"/documents/{permitted_id}")
    # Save a GET request from client to text combining “/documents/” with restricted ID for each the unused value in range using 3 as restricted responses.
    restricted_responses = [client.get(f"/documents/{restricted_id}") for _ in range(3)]
    # Save “document_id” in item for each item in “items” in JSON on a GET request from client to “/documents” as listed IDs.
    listed_ids = {item["document_id"] for item in client.get("/documents").json()["items"]}

    # Expect HTTP 200, which means this request succeeded and can return a response body.
    assert permitted.status_code == 200
    # Fail this check unless permitted ID as text appears in listed IDs.
    assert str(permitted_id) in listed_ids
    # Fail this check unless status code from response for each response in restricted responses equals 404 and 404 and 404.
    assert [response.status_code for response in restricted_responses] == [404, 404, 404]
    # Fail this check unless whether every item meets the check in “Synthetic Demo: Leadership Brief” is missing from text from response for each response in restricted responses.
    assert all("Synthetic Demo: Leadership Brief" not in response.text for response in restricted_responses)
    # Fail this check unless whether every item meets the check in “fictional quarterly overview” is missing from text from response for each response in restricted responses.
    assert all("fictional quarterly overview" not in response.text for response in restricted_responses)
    # Fail this check unless restricted ID as text is missing from listed IDs.
    assert str(restricted_id) not in listed_ids


# Check that human approver has no document permission.
def test_human_approver_has_no_document_permission(client, make_user):
    # Save make user using “human_approver” as approver.
    approver = make_user("human_approver")
    # Run login using client.
    login(client, approver)
    # Save a GET request from client to “/documents” as response.
    response = client.get("/documents")
    # Expect HTTP 403 because a security or permission check refused the action.
    assert response.status_code == 403
    # Fail this check unless “Leadership” is missing from text from response.
    assert "Leadership" not in response.text


# Check that document search filters by role in SQL before returning rows.
def test_document_search_filters_by_role_in_sql_before_returning_rows(client, make_user, db):
    # Save make user using “employee” as employee.
    employee = make_user("employee")
    # Save a random unique ID as admin only ID.
    admin_only_id = uuid4()
    # Save a random unique ID as employee ID.
    employee_id = uuid4()
    # Save text combining “needle-” with hex from a random unique ID as marker.
    marker = f"needle-{uuid4().hex}"
    # Save “connection” in db as connection.
    connection = db["connection"]
    # Run “INSERT INTO documents (document_id, slug, title, body) VALUES (%s, %…”.
    connection.execute(
        # Add a row to the documents table. The driver receives the values for the placeholders separately
        # from the query text.
        "INSERT INTO documents (document_id, slug, title, body) VALUES (%s, %s, %s, %s)",
        # Use a group of 4 items in the operation started above.
        (admin_only_id, f"admin-{admin_only_id.hex}", "Restricted Marker", marker + " restricted body"),
    )
    # Run “INSERT INTO documents (document_id, slug, title, body) VALUES (%s, %…”.
    connection.execute(
        # Add a row to the documents table. The driver receives the values for the placeholders separately
        # from the query text.
        "INSERT INTO documents (document_id, slug, title, body) VALUES (%s, %s, %s, %s)",
        # Use a group of 4 items in the operation started above.
        (employee_id, f"employee-{employee_id.hex}", "Shared Marker", marker + " permitted body"),
    )
    # Extend admin only ID and employee ID to “created_documents” in db.
    db["created_documents"].extend((admin_only_id, employee_id))
    # Save “role_id” in one result row from the result of running “SELECT role_id FROM roles WHERE role_key = 'administrator'” as admin role.
    admin_role = connection.execute("SELECT role_id FROM roles WHERE role_key = 'administrator'").fetchone()["role_id"]
    # Save “role_id” in one result row from the result of running “SELECT role_id FROM roles WHERE role_key = 'employee'” as employee role.
    employee_role = connection.execute("SELECT role_id FROM roles WHERE role_key = 'employee'").fetchone()["role_id"]
    # Run “INSERT INTO document_role_grants (document_id, role_id) VALUES (%s, …”.
    connection.execute(
        # Add a row to the document_role_grants table. The driver receives the values for the placeholders
        # separately from the query text.
        "INSERT INTO document_role_grants (document_id, role_id) VALUES (%s, %s)",
        # Use admin only ID and admin role in the operation started above.
        (admin_only_id, admin_role),
    )
    # Run “INSERT INTO document_role_grants (document_id, role_id) VALUES (%s, …”.
    connection.execute(
        # Add a row to the document_role_grants table. The driver receives the values for the placeholders
        # separately from the query text.
        "INSERT INTO document_role_grants (document_id, role_id) VALUES (%s, %s)",
        # Use employee ID and employee role in the operation started above.
        (employee_id, employee_role),
    )
    # Run login using client.
    login(client, employee)

    # Save a GET request from client to “/documents” as response.
    response = client.get("/documents", params={"q": marker})
    # Save “items” in JSON on response as items.
    items = response.json()["items"]

    # Expect HTTP 200, which means this request succeeded and can return a response body.
    assert response.status_code == 200
    # Fail this check unless “document_id” in item for each item in items equals employee ID as text.
    assert [item["document_id"] for item in items] == [str(employee_id)]
    # Fail this check unless “Restricted Marker” is missing from text from response.
    assert "Restricted Marker" not in response.text
    # Fail this check unless “restricted body” is missing from text from response.
    assert "restricted body" not in response.text


# Check that unauthorized download does not expose content or metadata.
def test_unauthorized_download_does_not_expose_content_or_metadata(client, make_user, db):
    # Save make user using “employee” as employee.
    employee = make_user("employee")
    # Save document ID using “connection” in db, “synthetic-risk-summary” as restricted ID.
    restricted_id = _document_id(db["connection"], "synthetic-risk-summary")
    # Run login using client.
    login(client, employee)

    # Save a GET request from client to text combining “/documents/” with restricted ID as response.
    response = client.get(f"/documents/{restricted_id}/download")
    # Expect HTTP 404 because this resource is unavailable to the caller. A scoped lookup can give this
    # answer for a hidden record too.
    assert response.status_code == 404
    # Fail this check unless “risk overview” is missing from text from response.
    assert "risk overview" not in response.text
    # Fail this check unless “Synthetic Demo: Risk Summary” is missing from text from response.
    assert "Synthetic Demo: Risk Summary" not in response.text
