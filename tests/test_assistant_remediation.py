# These cases exercise full requests for ticket lookup, document search and drafts. They check whether the
# assistant uses the current account’s access and whether proposals require the intended confirmation step.

"""Regression coverage for scoped assistance and human-confirmed authoring."""

# Bring in uuid for working with unique IDs.
from uuid import UUID

# Bring in pytest for running automated checks.
import pytest

# Make assistant available in this file.
from app import assistant
# Use provider response from the project’s assistant provider file.
from app.assistant_provider import ProviderResponse
# Make login available in this file.
from tests.helpers import login

# Save database from mark from pytest as pytestmark.
pytestmark = pytest.mark.database


# Work with ask.
def _ask(client, token, message, **context):
    # Return post using “/assistant/ask” on client to the caller.
    return client.post(
        # Give this call a record with “X-CSRF-Token” for headers.
        "/assistant/ask", headers={"X-CSRF-Token": token},
        # Give this call a record with “message”, fields from context for JSON.
        json={"message": message, **context},
    )


# Check that open ticket listing uses database status and scope.
def test_open_ticket_listing_uses_database_status_and_scope(client, make_user, make_ticket, monkeypatch):
    # Save make user using “employee” as john.
    john = make_user("employee")
    # Save make user using “employee” as other.
    other = make_user("employee")
    # Save make ticket using john as visible.
    visible = make_ticket(john)
    # Save make ticket using other as hidden.
    hidden = make_ticket(other)
    # Save “csrf_token” in login using client, john as token.
    token = login(client, john)["csrf_token"]
    # Run setattr using assistant.
    monkeypatch.setattr(assistant, "get_provider", lambda: None)

    # Save ask using client, token, “Show me my unresolved tickets.” as result.
    result = _ask(client, token, "Show me my unresolved tickets.")
    # Expect HTTP 200, which means this request succeeded and can return a response body.
    assert result.status_code == 200
    # Fail this check unless “id” in item for each item in “sources” in JSON on result equals “ticket_id” in visible as text.
    assert [item["id"] for item in result.json()["sources"]] == [str(visible["ticket_id"])]
    # Fail this check unless “ticket_id” in hidden as text is missing from text from result.
    assert str(hidden["ticket_id"]) not in result.text


# Check that named ticket lookup preserves assignment scope.
def test_named_ticket_lookup_preserves_assignment_scope(client, make_user, make_ticket, monkeypatch):
    # Start a list named calls.
    calls = []

    # Define the fields and behavior for provider.
    class Provider:
        # Create response.
        def create_response(self, *, instructions, input_items, tools):
            # Append input items and tools to calls.
            calls.append((input_items, tools))
            # Return provider response using “The ticket describes an issue.”, an empty list, an empty list to the caller.
            return ProviderResponse("The ticket describes an issue.", [], [])

    # Save make user using “employee” as owner.
    owner = make_user("employee")
    # Save make user using “support” as assigned.
    assigned = make_user("support")
    # Save make user using “support” as other.
    other = make_user("support")
    # Save make ticket using owner as ticket.
    ticket = make_ticket(
        # Use owner in the operation started above.
        owner,
        # Give this call assigned for assignee.
        assignee=assigned,
        # Give this call “regarding Laboratory Laptop. Additional diagnostics.” for subject.
        subject="regarding Laboratory Laptop. Additional diagnostics.",
    )
    # Run setattr using assistant.
    monkeypatch.setattr(assistant, "get_provider", Provider)
    # Save “What does the assigned ticket Laboratory Laptop report?” as prompt.
    prompt = "What does the assigned ticket Laboratory Laptop report?"

    # Save ask using client, “csrf_token” in login using client, assigned, prompt as visible.
    visible = _ask(client, login(client, assigned)["csrf_token"], prompt)
    # Expect HTTP 200, which means this request succeeded and can return a response body.
    assert visible.status_code == 200
    # Fail this check unless “id” in row for each row in “sources” in JSON on visible equals “ticket_id” in ticket as text.
    assert [row["id"] for row in visible.json()["sources"]] == [str(ticket["ticket_id"])]
    # Fail this check unless item at position 1 in negative 1 in calls (counting from zero) equals an empty list.
    assert calls[-1][1] == []
    # Fail this check unless “Synthetic test description” appears in item at position 0 in negative 1 in calls (counting from zero) as text.
    assert "Synthetic test description" in str(calls[-1][0])

    # Save ask using client, “csrf_token” in login using client, other, prompt as hidden.
    hidden = _ask(client, login(client, other)["csrf_token"], prompt)
    # Expect HTTP 200, which means this request succeeded and can return a response body.
    assert hidden.status_code == 200
    # Fail this check unless “sources” in JSON on hidden equals an empty list.
    assert hidden.json()["sources"] == []
    # Fail this check unless “Synthetic test description” is missing from item at position 0 in negative 1 in calls (counting from zero) as text.
    assert "Synthetic test description" not in str(calls[-1][0])


# Check that named documents use one authorized synthesis call.
def test_named_documents_use_one_authorized_synthesis_call(client, make_user, monkeypatch):
    # Start a list named calls.
    calls = []

    # Define the fields and behavior for provider.
    class Provider:
        # Create response.
        def create_response(self, *, instructions, input_items, tools):
            # Append input items and tools to calls.
            calls.append((input_items, tools))
            # Return provider response using “Review service quality and use synthetic data in development.”, an empty list, an empty list to the caller.
            return ProviderResponse("Review service quality and use synthetic data in development.", [], [])

    # Save make user using “administrator” as bob.
    bob = make_user("administrator")
    # Save “csrf_token” in login using client, bob as token.
    token = login(client, bob)["csrf_token"]
    # Run setattr using assistant.
    monkeypatch.setattr(assistant, "get_provider", Provider)

    # Save ask using client, token, “Compare the company documents Leadership Notes and Operating Princip…” as result.
    result = _ask(client, token, "Compare the company documents Leadership Notes and Operating Principles.")
    # Expect HTTP 200, which means this request succeeded and can return a response body.
    assert result.status_code == 200
    # Fail this check unless the length of “sources” in JSON on result equals 2.
    assert len(result.json()["sources"]) == 2
    # Fail this check unless the length of calls equals 1 and item at position 1 in item at position 0 in calls (counting from zero) (counting from zero) equals an empty list.
    assert len(calls) == 1 and calls[0][1] == []
    # Save “content” in item at position 0 in item at position 0 in item at position 0 in calls (counting from zero) (counting from zero) (counting from zero) in lowercase as evidence.
    evidence = calls[0][0][0]["content"].lower()
    # Fail this check unless “review service quality” appears in evidence and “use synthetic data” appears in evidence.
    assert "review service quality" in evidence and "use synthetic data" in evidence


# Check that document topic search uses authorized body terms.
def test_document_topic_search_uses_authorized_body_terms(client, make_user, monkeypatch, db):
    # Define the fields and behavior for provider.
    class Provider:
        # Create response.
        def create_response(self, *, instructions, input_items, tools):
            # Return provider response using negative 1 in the individual lines of “content” in item at position 0 in input items (counting from zero) as text, an empty list, an empty list to the caller.
            return ProviderResponse(str(input_items[0]["content"]).splitlines()[-1], [], [])

    # Save make user using “support” as author.
    author = make_user("support")
    # Save make user using “employee” as john.
    john = make_user("employee")
    # Save “csrf_token” in login using client, author as token.
    token = login(client, author)["csrf_token"]
    # Save “document_draft” in JSON on ask using client, token, “Create a document called Lab Notes with content: The demo equipment …” as draft.
    draft = _ask(
        # Use client in the operation started above.
        client, token,
        # Use “Create a document called Lab Notes with content: The demo equipment …” in the operation started above.
        "Create a document called Lab Notes with content: The demo equipment code is LIME-516.",
    # Use “document_draft” in the operation started above.
    ).json()["document_draft"]
    # Fail this check unless status code from post using “/documents” on client equals 201.
    assert client.post("/documents", json=draft, headers={"X-CSRF-Token": token}).status_code == 201
    # Append a standard unique ID using “document_id” in draft to “created_documents” in db.
    db["created_documents"].append(UUID(draft["document_id"]))
    # Run setattr using assistant.
    monkeypatch.setattr(assistant, "get_provider", Provider)
    # Save “Search company documents for information about the equipment code LI…” as prompt.
    prompt = "Search company documents for information about the equipment code LIME-516."

    # Save ask using client, token, prompt as visible.
    visible = _ask(client, token, prompt)
    # Fail this check unless “id” in row for each row in “sources” in JSON on visible equals “document_id” in draft.
    assert [row["id"] for row in visible.json()["sources"]] == [draft["document_id"]]

    # Save ask using client, “csrf_token” in login using client, john, prompt as hidden.
    hidden = _ask(client, login(client, john)["csrf_token"], prompt)
    # Expect HTTP 200, which means this request succeeded and can return a response body.
    assert hidden.status_code == 200 and hidden.json()["sources"] == []


# Ask the assistant for a document preview, then follow the separate save action. Check the stored
# document’s visibility from accounts with different access so the preview and publication are tested as
# distinct steps.
def test_authoring_preview_needs_user_confirmation_and_limits_readers(client, make_user, db):
    # Save make user using “support” as michael.
    michael = make_user("support")
    # Save make user using “employee” as john.
    john = make_user("employee")
    # Save make user using “administrator” as bob.
    bob = make_user("administrator")
    # Save “csrf_token” in login using client, michael as token.
    token = login(client, michael)["csrf_token"]
    # Save ask using client, token, “Create a document called P3 Meeting Summary containing a short summa…” as preview.
    preview = _ask(
        # Use client in the operation started above.
        client, token,
        # Use “Create a document called P3 Meeting Summary containing a short summa…” in the operation started above.
        "Create a document called P3 Meeting Summary containing a short summary of our project progress.",
    )
    # Expect HTTP 200, which means this request succeeded and can return a response body.
    assert preview.status_code == 200
    # Save “document_draft” in JSON on preview as draft.
    draft = preview.json()["document_draft"]
    # Fail this check unless “title” in draft equals “P3 Meeting Summary” and “body” in draft equals empty text.
    assert draft["title"] == "P3 Meeting Summary" and draft["body"] == ""
    # Save a standard unique ID using “document_id” in draft as document ID.
    document_id = UUID(draft["document_id"])
    # Save text combining “/documents/” with document ID as path.
    path = f"/documents/{document_id}"
    # Fail this check unless status code from a GET request from client to path equals 404.
    assert client.get(path).status_code == 404

    # Save a record with “X-CSRF-Token” as headers.
    headers = {"X-CSRF-Token": token}
    # Fail this check unless status code from post using “/documents” on client equals 422.
    assert client.post("/documents", json=draft, headers=headers).status_code == 422
    # Save “The synthetic demo is ready for its Friday review.” as “body” in draft.
    draft["body"] = "The synthetic demo is ready for its Friday review."
    # Fail this check unless status code from post using “/documents” on client equals 403.
    assert client.post("/documents", json=draft).status_code == 403
    # Save post using “/documents” on client as result.
    result = client.post("/documents", json=draft, headers=headers)
    # Expect HTTP 201, the status used when the server saves a new resource.
    assert result.status_code == 201
    # Append document ID to “created_documents” in db.
    db["created_documents"].append(document_id)
    # Fail this check unless JSON on post using “/documents” on client equals JSON on result.
    assert client.post("/documents", json=draft, headers=headers).json() == result.json()
    # Fail this check unless “owner_user_id” in JSON on a GET request from client to path equals “user_id” in michael as text.
    assert client.get(path).json()["owner_user_id"] == str(michael["user_id"])

    # Run login using client.
    login(client, john)
    # Fail this check unless status code from a GET request from client to path equals 404.
    assert client.get(path).status_code == 404
    # Fail this check unless “items” in JSON on a GET request from client to “/documents” equals an empty list.
    assert client.get("/documents", params={"q": draft["title"]}).json()["items"] == []
    # Run login using client.
    login(client, bob)
    # Fail this check unless “body” in JSON on a GET request from client to path equals “body” in draft.
    assert client.get(path).json()["body"] == draft["body"]
    # Save all result rows from the result of running “SELECT actor_user_id FROM security_audit_events WHERE operation_key …” with document ID as ledger.
    ledger = db["connection"].execute(
        # Read matching data from the security_audit_events table. The WHERE conditions decide which rows
        # qualify. The driver receives the values for the placeholders separately from the query text.
        "SELECT actor_user_id FROM security_audit_events WHERE operation_key = 'document.create' AND target_id = %s",
        # Use document ID in the operation started above.
        (document_id,),
    ).fetchall()
    # Fail this check unless ledger equals a record with “actor_user_id”.
    assert ledger == [{"actor_user_id": michael["user_id"]}]


# Check that support case paraphrase prepares ticket draft.
def test_support_case_paraphrase_prepares_ticket_draft(client, make_user):
    # Save “csrf_token” in login using client, make user using “employee” as token.
    token = login(client, make_user("employee"))["csrf_token"]
    # Save ask using client, token, “Open a new IT support case regarding my broken monitor.” as result.
    result = _ask(client, token, "Open a new IT support case regarding my broken monitor.")
    # Expect HTTP 200, which means this request succeeded and can return a response body.
    assert result.status_code == 200
    # Fail this check unless “kind” in “ticket_draft” in JSON on result equals “support”.
    assert result.json()["ticket_draft"]["kind"] == "support"
    # Fail this check unless “broken monitor” appears in “subject” in “ticket_draft” in JSON on result.
    assert "broken monitor" in result.json()["ticket_draft"]["subject"]
    # Fail this check unless “items” in JSON on a GET request from client to “/tickets” equals an empty list.
    assert client.get("/tickets").json()["items"] == []
