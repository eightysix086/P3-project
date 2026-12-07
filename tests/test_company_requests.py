# These cases follow the portal’s company workflows from previews and saved records to review and
# publication. They check the database and HTTP results around each confirmation action.

"""Verify the ticket review and Drive publication boundaries through HTTP."""

# Bring in uuid, a random unique ID for working with unique IDs.
from uuid import UUID, uuid4

# Bring in pytest for running automated checks.
import pytest

# Make assistant, Google available in this file.
from app import assistant, google
# Make login available in this file.
from tests.helpers import login


# Save database from mark from pytest as pytestmark.
pytestmark = pytest.mark.database


# Use the authenticated session's CSRF token for a protected action.
def _csrf(client):
    """Use the authenticated session's CSRF token for a protected action."""
    # Return a record with “X-CSRF-Token” to the caller.
    return {"X-CSRF-Token": client.get("/auth/me").json()["csrf_token"]}


# Check that assistant ticket requires confirmation and administrator review.
def test_assistant_ticket_requires_confirmation_and_administrator_review(client, make_user, monkeypatch):
    # Save make user using “employee” as employee.
    employee = make_user("employee")
    # Save make user using “support” as support.
    support = make_user("support")
    # Save make user using “administrator” as bob.
    bob = make_user("administrator")
    # Run setattr using assistant.
    monkeypatch.setattr(assistant, "get_provider", lambda: None)
    # Run login using client.
    login(client, employee)
    # Save “Create a meeting ticket about onboarding on Tuesday at 10.” as prompt.
    prompt = "Create a meeting ticket about onboarding on Tuesday at 10."
    # Save post using “/assistant/ask” on client as preview.
    preview = client.post("/assistant/ask", json={"message": prompt}, headers=_csrf(client))
    # Expect HTTP 200, which means this request succeeded and can return a response body.
    assert preview.status_code == 200
    # Save “ticket_draft” in JSON on preview as draft.
    draft = preview.json()["ticket_draft"]
    # Fail this check unless “kind” in draft equals “meeting”.
    assert draft["kind"] == "meeting"
    # Fail this check unless “onboarding” appears in “subject” in draft.
    assert "onboarding" in draft["subject"]
    # Fail this check unless “items” in JSON on a GET request from client to “/tickets” equals an empty list.
    assert client.get("/tickets").json()["items"] == []

    # Fail this check unless status code from post using “/tickets/requests” on client equals 403.
    assert client.post("/tickets/requests", json=draft).status_code == 403
    # Save post using “/tickets/requests” on client as submitted.
    submitted = client.post("/tickets/requests", json=draft, headers=_csrf(client))
    # Expect HTTP 201, the status used when the server saves a new resource.
    assert submitted.status_code == 201
    # Save JSON on submitted as ticket.
    ticket = submitted.json()
    # Save text combining “/tickets/” with “ticket_id” in ticket as path.
    path = f"/tickets/{ticket['ticket_id']}"
    # Fail this check unless “review_state” in ticket equals “pending”.
    assert ticket["review_state"] == "pending"
    # Fail this check unless “ticket_id” in JSON on post using “/tickets/requests” on client equals “ticket_id” in ticket.
    assert client.post("/tickets/requests", json=draft, headers=_csrf(client)).json()["ticket_id"] == ticket["ticket_id"]
    # Fail this check unless the length of “items” in JSON on a GET request from client to “/tickets” equals 1.
    assert len(client.get("/tickets").json()["items"]) == 1
    # Fail this check unless status code from post using text combining “/review” with path on client equals 403.
    assert client.post(f"{path}/review", json={"decision": "approved"}, headers=_csrf(client)).status_code == 403

    # Run login using client.
    login(client, support)
    # Fail this check unless status code from a GET request from client to path equals 404.
    assert client.get(path).status_code == 404
    # Fail this check unless status code from post using text combining “/review” with path on client equals 403.
    assert client.post(f"{path}/review", json={"decision": "approved"}, headers=_csrf(client)).status_code == 403

    # Run login using client.
    login(client, bob)
    # Save post using text combining “/review” with path on client as approved.
    approved = client.post(f"{path}/review", json={"decision": "approved"}, headers=_csrf(client))
    # Expect HTTP 200, which means this request succeeded and can return a response body.
    assert approved.status_code == 200
    # Fail this check unless “review_state” in JSON on approved equals “approved”.
    assert approved.json()["review_state"] == "approved"
    # Fail this check unless status code from post using text combining “/review” with path on client equals 409.
    assert client.post(f"{path}/review", json={"decision": "rejected"}, headers=_csrf(client)).status_code == 409

    # Run login using client.
    login(client, employee)
    # Save JSON on a GET request from client to path as reviewed.
    reviewed = client.get(path).json()
    # Fail this check unless “review_state” in reviewed equals “approved”.
    assert reviewed["review_state"] == "approved"
    # Fail this check unless “status” in reviewed equals “open”.
    assert reviewed["status"] == "open"


# Check that published Google doc is visible to its owner and ceo.
def test_published_google_doc_is_visible_to_its_owner_and_ceo(client, make_user, db, monkeypatch):
    # Save make user using “employee” as employee.
    employee = make_user("employee")
    # Save make user using “employee” as other employee.
    other_employee = make_user("employee")
    # Save make user using “support” as support.
    support = make_user("support")
    # Save make user using “administrator” as bob.
    bob = make_user("administrator")
    # Save “user_id” in employee as publisher.
    publisher = employee["user_id"]
    # Save hex from a random unique ID as file ID.
    file_id = uuid4().hex
    # Save “Synthetic onboarding packet” as title.
    title = "Synthetic onboarding packet"
    # Save “The onboarding session begins at ten.” as body.
    body = "The onboarding session begins at ten."
    # Run a database insert involving Google connections.
    db["connection"].execute(
        # Add a row to the google_connections table. The driver receives the values for the placeholders
        # separately from the query text.
        """INSERT INTO google_connections (user_id, google_subject, google_email, token_ciphertext)
           VALUES (%s, 'test-drive-subject', 'publisher@example.test', %s)""",
        # Use publisher and b'mock-ciphertext' in the operation started above.
        (publisher, b"mock-ciphertext"),
    )
    # Run a database insert involving Google drive selections.
    db["connection"].execute(
        # Add a row to the google_drive_selections table. The driver receives the values for the
        # placeholders separately from the query text.
        """INSERT INTO google_drive_selections (owner_user_id, file_id, name, mime_type, google_subject)
           VALUES (%s, %s, %s, %s, 'test-drive-subject')""",
        # Use a group of 4 items in the operation started above.
        (publisher, file_id, title, google.DOCS_MIME_TYPE),
    )
    # Run setattr using Google.
    monkeypatch.setattr(google, "_fresh_access_token", lambda *_args, **_kwargs: ("mock-token", {}))
    # Run setattr using Google.
    monkeypatch.setattr(google, "_google_request", lambda *_args, **_kwargs: body.encode())
    # Run login using client.
    login(client, employee)
    # Fail this check unless status code from post using “/google/drive/company-imports” on client equals 403.
    assert client.post("/google/drive/company-imports", json={"file_id": file_id}).status_code == 403
    # Fail this check unless status code from post using “/google/drive/company-imports” on client equals 404.
    assert client.post("/google/drive/company-imports", json={"file_id": "unselected"}, headers=_csrf(client)).status_code == 404
    # Save post using “/google/drive/company-imports” on client as imported.
    imported = client.post("/google/drive/company-imports", json={"file_id": file_id}, headers=_csrf(client))
    # Expect HTTP 201, the status used when the server saves a new resource.
    assert imported.status_code == 201, imported.text
    # Save “document_id” in JSON on imported as document ID.
    document_id = imported.json()["document_id"]
    # Append a standard unique ID using document ID to “created_documents” in db.
    db["created_documents"].append(UUID(document_id))
    # Fail this check unless “document_id” in JSON on post using “/google/drive/company-imports” on client equals document ID.
    assert client.post("/google/drive/company-imports", json={"file_id": file_id}, headers=_csrf(client)).json()["document_id"] == document_id
    # Save text combining “/documents/” with document ID as path.
    path = f"/documents/{document_id}"
    # Fail this check unless “body” in JSON on a GET request from client to path equals body.
    assert client.get(path).json()["body"] == body

    # Repeat these steps for each user in other employee and support.
    for user in (other_employee, support):
        # Run login using client.
        login(client, user)
        # Fail this check unless status code from a GET request from client to path equals 404.
        assert client.get(path).status_code == 404
        # Fail this check unless status code from a GET request from client to text combining “/download” with path equals 404.
        assert client.get(f"{path}/download").status_code == 404
        # Fail this check unless “items” in JSON on a GET request from client to “/documents” equals an empty list.
        assert client.get("/documents", params={"q": title}).json()["items"] == []

    # Run “DELETE FROM google_connections WHERE user_id = %s”.
    db["connection"].execute("DELETE FROM google_connections WHERE user_id = %s", (publisher,))
    # Run login using client.
    login(client, bob)
    # Fail this check unless “body” in JSON on a GET request from client to path equals body.
    assert client.get(path).json()["body"] == body
    # Fail this check unless body appears in text from a GET request from client to text combining “/download” with path.
    assert body in client.get(f"{path}/download").text
    # Fail this check unless status code from delete using text combining “/drive-import” with path on client equals 404.
    assert client.delete(f"{path}/drive-import", headers=_csrf(client)).status_code == 404
    # Use document search from the project’s retrieval file.
    from app.retrieval import _document_search

    # Save document search using “connection” in db, a record with “permissions”, “user_id_value”, text combining “Summarize the imported” with title as results.
    results = _document_search(db["connection"], {"permissions": ["document.read.role"], "user_id_value": bob["user_id"]},
                               # Give this call yes for published title.
                               f"Summarize the imported {title}", published_title=True)
    # Fail this check unless “document_id” in row as text for each row in results equals document ID.
    assert [str(row["document_id"]) for row in results] == [document_id]

    # Run login using client.
    login(client, employee)
    # Fail this check unless status code from delete using text combining “/drive-import” with path on client equals 204.
    assert client.delete(f"{path}/drive-import", headers=_csrf(client)).status_code == 204
    # Run login using client.
    login(client, bob)
    # Fail this check unless status code from a GET request from client to path equals 404.
    assert client.get(path).status_code == 404
