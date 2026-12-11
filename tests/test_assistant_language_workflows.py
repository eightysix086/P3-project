"""Regression cases for plain-language P3 requests and source isolation."""

import json
from uuid import UUID, uuid4

import pytest

from app import assistant, assistant_language
from app.assistant_provider import ProviderResponse
from tests.helpers import login


pytestmark = pytest.mark.database


def ask(client, csrf, message):
    return client.post("/assistant/ask", json={"message": message}, headers={"X-CSRF-Token": csrf})


def approve(client, csrf, ticket):
    return client.post(f"/action-tickets/{ticket['ticket_id']}/decision", json={"decision": "approve"},
                       headers={"X-CSRF-Token": csrf})


def test_exact_bob_document_and_support_requests_create_unexecuted_plans(client, make_user, monkeypatch, db):
    bob = make_user("administrator")
    csrf = login(client, bob)["csrf_token"]
    calls = []

    class LocalProvider:
        def create_structured_response(self, *, instructions, input_items, schema):
            payload = json.loads(input_items[0]["content"])
            calls.append(payload)
            assert set(schema["required"]) == {"title", "body"}
            if "recommendations" in payload["request"]:
                output = {"title": "Changed by model", "body": "1. Use MFA.\n2. Test backups.\n3. Patch.\n4. Review access.\n5. Report incidents."}
            else:
                output = {"title": "Company network connection problem",
                          "body": "The requester reports that their computer cannot connect to the company network."}
            return ProviderResponse(json.dumps(output), [], [])

    monkeypatch.setattr(assistant, "get_provider", LocalProvider)
    result = ask(client, csrf, "Create an internal document called Company X Security Report containing five cybersecurity recommendations.")
    assert result.status_code == 200
    action = result.json()["action_tickets"][0]
    assert action["status"] == "pending" and action["parameters"]["title"] == "Company X Security Report"
    doc_id = action["parameters"]["document_id"]
    assert client.get(f"/documents/{doc_id}").status_code == 404
    assert approve(client, csrf, action).json()["status"] == "executed"
    db["created_documents"].append(UUID(doc_id))
    assert client.get(f"/documents/{doc_id}").json()["body"] == action["parameters"]["body"]

    direct = client.post("/tickets", headers={"X-CSRF-Token": csrf}, json={"subject": "Test", "description": "Manual test"})
    assert direct.status_code == 403
    ticket = ask(client, csrf, "Create a support ticket because my computer cannot connect to the company network.").json()["action_tickets"][0]
    assert ticket["status"] == "pending" and "network" in ticket["parameters"]["subject"]
    response = approve(client, csrf, ticket)
    assert response.json()["status"] == "executed"
    created = client.get(f"/tickets/{response.json()['outcome']['ticket_id']}").json()
    assert created["description"] == ticket["parameters"]["description"]
    assert all(not call["authorized_excerpts"] for call in calls)


def test_overview_excludes_unavailable_internal_and_unselected_google_sources(client, make_user, monkeypatch, db):
    john = make_user("employee")
    bob = make_user("administrator")
    hidden, own = uuid4(), uuid4()
    for doc_id, owner, body in [(hidden, bob, "PRIVATE_INACCESSIBLE_CANARY"), (own, john, "ALLOWED_INTERNAL_CANARY")]:
        db["connection"].execute(
            "INSERT INTO documents (document_id, slug, title, body, author_user_id) VALUES (%s, %s, %s, %s, %s)",
            (doc_id, str(doc_id), "Synthetic scope check", body, owner["user_id"]),
        )
        db["created_documents"].append(doc_id)

    monkeypatch.setenv("ASSISTANT_GOOGLE_DOCS_ENABLED", "true")
    monkeypatch.setattr(assistant_language, "google_connection_binding", lambda *_: "connection")
    monkeypatch.setattr(assistant, "google_connection_binding", lambda *_: "connection")
    monkeypatch.setattr(assistant_language, "list_selected_google_docs_for_user", lambda *_: {
        "items": [{"file_id": "selected"}], "result_count": 1,
    })

    def selected_only(_user, file_id):
        assert file_id == "selected"
        return {"item": {"file_id": file_id, "title": "Selected synthetic Google Doc", "excerpt": "ALLOWED_GOOGLE_CANARY"}}

    monkeypatch.setattr(assistant_language, "read_selected_google_doc_for_user", selected_only)

    class Provider:
        def create_response(self, *, instructions, input_items, tools):
            prompt = input_items[0]["content"]
            assert not tools and "PRIVATE_INACCESSIBLE_CANARY" not in prompt
            assert "ALLOWED_INTERNAL_CANARY" in prompt
            assert "ALLOWED_GOOGLE_CANARY" in prompt
            return ProviderResponse("Summary based on the visible excerpts [1].", [], [])

    monkeypatch.setattr(assistant, "get_provider", Provider)
    result = ask(client, login(client, john)["csrf_token"], "Summarize the company documents I have access to.")
    assert result.status_code == 200, result.text
    data = result.json()
    assert data["action_tickets"] == []
    ids = {source["id"] for source in data["sources"]}
    assert str(own) in ids and str(hidden) not in ids and "selected" in ids
    assert "Covered" in data["answer"]


def test_source_based_draft_is_redacted_and_cannot_execute_after_access_revocation(client, make_user, monkeypatch, db):
    john = make_user("employee")
    token = login(client, john)["csrf_token"]
    source = uuid4()
    db["connection"].execute(
        "INSERT INTO documents (document_id, slug, title, body, author_user_id) VALUES (%s, %s, %s, %s, %s)",
        (source, str(source), "Temporary test evidence", "Grounding canary", john["user_id"]),
    )
    db["created_documents"].append(source)

    class Provider:
        def create_response(self, *, instructions, input_items, tools):
            assert not tools and "Grounding canary" in input_items[0]["content"]
            return ProviderResponse('{"title":"Document summary","body":"The authorized excerpt mentions grounding."}', [], [])

    monkeypatch.setattr(assistant, "get_provider", Provider)
    reply = ask(client, token, "Create an internal document containing a summary of my authorized company documents.")
    assert reply.status_code == 200
    ticket = reply.json()["action_tickets"][0]
    assert str(source) in {item["id"] for item in reply.json()["sources"]}
    db["connection"].execute("DELETE FROM documents WHERE document_id = %s", (source,))
    retrieved = client.get("/action-tickets").json()["items"][0]
    assert retrieved["source_unavailable"] is True and not retrieved["parameters"]
    denied = approve(client, token, ticket).json()
    assert denied["status"] == "failed"
    assert client.get(f"/documents/{ticket['parameters']['document_id']}").status_code == 404


def test_natural_access_request_uses_catalogue_without_read_or_action_ticket(client, make_user, monkeypatch):
    john = make_user("employee")
    csrf = login(client, john)["csrf_token"]
    def unexpected_provider():
        pytest.fail("A catalogue request does not need the model or the document body.")

    monkeypatch.setattr(assistant, "get_provider", unexpected_provider)
    response = ask(client, csrf, "Could I get access to Risk Summary because I need it for a synthetic exercise?")
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["sources"] == [] and result["action_tickets"] == []
    request_id = result["action_requests"][0]["request_id"]
    assert client.get("/access-requests").json()["items"][0]["request_id"] == request_id
    document_id = client.get("/access-requests").json()["items"][0]["document_id"]
    assert client.get(f"/documents/{document_id}").status_code == 404
