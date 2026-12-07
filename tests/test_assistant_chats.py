# These cases check which user owns a conversation, which messages can be fetched after a permission change
# and what happens when a chat is deleted.

"""Private persisted assistant conversation behavior."""

# Bring in annotations for allowing type descriptions to be resolved later.
from __future__ import annotations

# Bring in JSON for reading and writing JSON data.
import json
# Bring in uuid, a random unique ID for working with unique IDs.
from uuid import UUID, uuid4

# Bring in pytest for running automated checks.
import pytest
# Bring in jsonb for communicating with PostgreSQL.
from psycopg.types.json import Jsonb

# Use provider response from the project’s assistant provider file.
from app.assistant_provider import ProviderResponse
# Make login available in this file.
from tests.helpers import login


# Save database from mark from pytest as pytestmark.
pytestmark = pytest.mark.database


# Define the fields and behavior for chat provider.
class ChatProvider:
    # Save “chat-test” as model.
    model = "chat-test"

    # Work with init.
    def __init__(self):
        # Start a list named requests from self.
        self.requests = []

    # Create response.
    def create_response(self, *, instructions, input_items, tools):
        # Append loads using dumps using input items on JSON on JSON to requests from self.
        self.requests.append(json.loads(json.dumps(input_items)))
        # Return provider response using “A useful answer.”, an empty list, a record with “type”, “role” to the caller.
        return ProviderResponse("A useful answer.", [], [{"type": "message", "role": "assistant"}])


# Work with sign in.
def _sign_in(client, user):
    # Return “csrf_token” in login using client, user to the caller.
    return login(client, user)["csrf_token"]


# Check that chat crud is owner scoped and deleted messages cascade.
def test_chat_crud_is_owner_scoped_and_deleted_messages_cascade(client, make_user, db):
    # Save make user using “employee” as owner.
    owner = make_user("employee")
    # Save make user using “support” as other.
    other = make_user("support")
    # Save sign in using client, owner as owner CSRF.
    owner_csrf = _sign_in(client, owner)
    # Save post using “/assistant/chats” on client as created.
    created = client.post("/assistant/chats", json={}, headers={"X-CSRF-Token": owner_csrf})
    # Expect HTTP 200, which means this request succeeded and can return a response body.
    assert created.status_code == 200
    # Save a standard unique ID using “conversation_id” in JSON on created as chat ID.
    chat_id = UUID(created.json()["conversation_id"])

    # Fail this check unless “conversation_id” in item at position 0 in “items” in JSON on a GET request from client to “/assistant/chats” (counting from zero) equals chat ID as text.
    assert client.get("/assistant/chats").json()["items"][0]["conversation_id"] == str(chat_id)
    # Fail this check unless status code from a GET request from client to text combining “/assistant/chats/” with chat ID equals 200.
    assert client.get(f"/assistant/chats/{chat_id}").status_code == 200

    # Run post using “/auth/logout”.
    client.post("/auth/logout", headers={"X-CSRF-Token": owner_csrf})
    # Run sign in using client.
    _sign_in(client, other)
    # Fail this check unless status code from a GET request from client to text combining “/assistant/chats/” with chat ID equals 404.
    assert client.get(f"/assistant/chats/{chat_id}").status_code == 404
    # Save one result row from the result of running a database read involving security audit events with “user_id” in other and chat ID as denied chat read.
    denied_chat_read = db["connection"].execute(
        # Read matching data from the security_audit_events table. The WHERE conditions decide which rows
        # qualify. The driver receives the values for the placeholders separately from the query text.
        """SELECT outcome, reason_code FROM security_audit_events
           WHERE actor_user_id = %s AND operation_key = 'assistant.chat.read'
             AND target_id = %s ORDER BY created_at DESC LIMIT 1""",
        # Use “user_id” in other and chat ID in the operation started above.
        (other["user_id"], chat_id),
    ).fetchone()
    # Fail this check unless denied chat read equals a record with “outcome”, “reason_code”.
    assert denied_chat_read == {"outcome": "denied", "reason_code": "not_found_or_out_of_scope"}
    # Fail this check unless status code from delete using text combining “/assistant/chats/” with chat ID on client appears in 401 and 403.
    assert client.delete(f"/assistant/chats/{chat_id}", headers={"X-CSRF-Token": owner_csrf}).status_code in {401, 403}

    # Run post using “/auth/logout”.
    client.post("/auth/logout", headers={"X-CSRF-Token": login(client, other)["csrf_token"]})
    # Save sign in using client, owner as owner CSRF.
    owner_csrf = _sign_in(client, owner)
    # Save delete using text combining “/assistant/chats/” with chat ID on client as response.
    response = client.delete(f"/assistant/chats/{chat_id}", headers={"X-CSRF-Token": owner_csrf})
    # Expect HTTP 204, a successful response with no body.
    assert response.status_code == 204
    # Fail this check unless “n” in one result row from the result of running “SELECT count(*) AS n FROM assistant_conversations WHERE conversation…” with chat ID equals 0.
    assert db["connection"].execute(
        # Use “SELECT count(*) AS n FROM assistant_conversations WHERE conversation…” in the operation started above.
        "SELECT count(*) AS n FROM assistant_conversations WHERE conversation_id = %s", (chat_id,)
    # Use 0 in the operation started above.
    ).fetchone()["n"] == 0
    # Fail this check unless “n” in one result row from the result of running “SELECT count(*) AS n FROM assistant_messages WHERE conversation_id =…” with chat ID equals 0.
    assert db["connection"].execute(
        # Use “SELECT count(*) AS n FROM assistant_messages WHERE conversation_id =…” in the operation started above.
        "SELECT count(*) AS n FROM assistant_messages WHERE conversation_id = %s", (chat_id,)
    # Use 0 in the operation started above.
    ).fetchone()["n"] == 0


# Check that assistant persists chat and sends bounded history on follow up.
def test_assistant_persists_chat_and_sends_bounded_history_on_follow_up(
    # Accept client.
    client, make_user, db, monkeypatch
):
    # Use assistant from the project’s assistant file.
    import app.assistant as assistant

    # Save make user using “employee” as user.
    user = make_user("employee")
    # Save sign in using client, user as CSRF.
    csrf = _sign_in(client, user)
    # Save chat provider as provider.
    provider = ChatProvider()
    # Run setattr using assistant.
    monkeypatch.setattr(assistant, "get_provider", lambda: provider)
    # Save JSON on post using “/assistant/chats” on client as chat.
    chat = client.post("/assistant/chats", json={}, headers={"X-CSRF-Token": csrf}).json()
    # Save “conversation_id” in chat as chat ID.
    chat_id = chat["conversation_id"]

    # Save post using “/assistant/ask” on client as first.
    first = client.post(
        # Give this call a record with “message”, “conversation_id” for JSON.
        "/assistant/ask", json={"message": "Hello", "conversation_id": chat_id},
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": csrf},
    )
    # Save post using “/assistant/ask” on client as second.
    second = client.post(
        # Give this call a record with “message”, “conversation_id” for JSON.
        "/assistant/ask", json={"message": "How are you?", "conversation_id": chat_id},
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": csrf},
    )
    # Fail this check unless status code from first equals status code from second equals 200.
    assert first.status_code == second.status_code == 200
    # Fail this check unless “conversation_id” in JSON on first equals “conversation_id” in JSON on second equals chat ID.
    assert first.json()["conversation_id"] == second.json()["conversation_id"] == chat_id
    # Save dumps using item at position 1 in requests from provider (counting from zero) on JSON as serialized history.
    serialized_history = json.dumps(provider.requests[1])
    # Fail this check unless “Hello” appears in serialized history.
    assert "Hello" in serialized_history
    # Fail this check unless “A useful answer.” appears in serialized history.
    assert "A useful answer." in serialized_history
    # Fail this check unless “How are you?” appears in serialized history.
    assert "How are you?" in serialized_history

    # Save JSON on a GET request from client to text combining “/assistant/chats/” with chat ID as loaded.
    loaded = client.get(f"/assistant/chats/{chat_id}").json()
    # Fail this check unless “role” in message and “content” in message for each message in “messages” in loaded equals a list of 4 items.
    assert [(message["role"], message["content"]) for message in loaded["messages"]] == [
        # Use “user” and “Hello” in the operation started above.
        ("user", "Hello"), ("assistant", "A useful answer."),
        # Use “user” and “How are you?” in the operation started above.
        ("user", "How are you?"), ("assistant", "A useful answer."),
    ]
    # Save all result rows from the result of running a database read involving security audit events with “user_id” in user as stored audit.
    stored_audit = db["connection"].execute(
        # Read matching data from the security_audit_events table. The WHERE conditions decide which rows
        # qualify. The driver receives the values for the placeholders separately from the query text.
        """SELECT operation_key, result_count FROM security_audit_events
           WHERE actor_user_id = %s AND operation_key LIKE 'assistant.chat.%%'""",
        # Use “user_id” in user in the operation started above.
        (user["user_id"],),
    ).fetchall()
    # Fail this check unless stored audit.
    assert stored_audit
    # Fail this check unless “Hello” is missing from stored audit as text.
    assert "Hello" not in str(stored_audit)
    # Fail this check unless “A useful answer.” is missing from stored audit as text.
    assert "A useful answer." not in str(stored_audit)


# Check that chat endpoints require authentication and CSRF.
def test_chat_endpoints_require_authentication_and_csrf(client, make_user):
    # Fail this check unless status code from a GET request from client to “/assistant/chats” equals 401.
    assert client.get("/assistant/chats").status_code == 401
    # Save make user using “employee” as user.
    user = make_user("employee")
    # Run sign in using client.
    _sign_in(client, user)
    # Fail this check unless status code from post using “/assistant/chats” on client equals 403.
    assert client.post("/assistant/chats", json={}).status_code == 403
    # Save post using “/assistant/chats” on client as chat.
    chat = client.post("/assistant/chats", json={}, headers={"X-CSRF-Token": login(client, user)["csrf_token"]})
    # Expect HTTP 200, which means this request succeeded and can return a response body.
    assert chat.status_code == 200
    # Fail this check unless status code from delete using text combining “/assistant/chats/” with “conversation_id” in JSON on chat on client equals 403.
    assert client.delete(f"/assistant/chats/{chat.json()['conversation_id']}").status_code == 403


# Check that historical answer is redacted after document permission is revoked.
def test_historical_answer_is_redacted_after_document_permission_is_revoked(
    # Accept client.
    client, make_user, db, monkeypatch
):
    # Use assistant from the project’s assistant file.
    import app.assistant as assistant
    # Use revoked source text from the project’s assistant chats file.
    from app.assistant_chats import REVOKED_SOURCE_TEXT

    # Save make user using “employee” as user.
    user = make_user("employee")
    # Save sign in using client, user as CSRF.
    csrf = _sign_in(client, user)
    # Save a standard unique ID using “conversation_id” in JSON on post using “/assistant/chats” on client as chat ID.
    chat_id = UUID(client.post("/assistant/chats", json={}, headers={"X-CSRF-Token": csrf}).json()["conversation_id"])
    # Save a random unique ID as document ID.
    document_id = uuid4()
    # Run “INSERT INTO documents (document_id, slug, title, body) VALUES (%s, %…”.
    db["connection"].execute(
        # Add a row to the documents table. The driver receives the values for the placeholders separately
        # from the query text.
        "INSERT INTO documents (document_id, slug, title, body) VALUES (%s, %s, %s, %s)",
        # Use a group of 4 items in the operation started above.
        (document_id, f"chat-source-{document_id.hex}", "Private chat source", "Synthetic content"),
    )
    # Save “role_id” in one result row from the result of running “SELECT role_id FROM roles WHERE role_key = 'employee'” as role ID.
    role_id = db["connection"].execute(
        # Read matching data from the roles table. The WHERE conditions decide which rows qualify.
        "SELECT role_id FROM roles WHERE role_key = 'employee'"
    # Use “role_id” in the operation started above.
    ).fetchone()["role_id"]
    # Run “INSERT INTO document_role_grants (document_id, role_id) VALUES (%s, …”.
    db["connection"].execute(
        # Add a row to the document_role_grants table. The driver receives the values for the placeholders
        # separately from the query text.
        "INSERT INTO document_role_grants (document_id, role_id) VALUES (%s, %s)",
        # Use document ID and role ID in the operation started above.
        (document_id, role_id),
    )
    # Append document ID to “created_documents” in db.
    db["created_documents"].append(document_id)
    # Run a database insert involving assistant messages.
    db["connection"].execute(
        # Add a row to the assistant_messages table. The driver receives the values for the placeholders
        # separately from the query text.
        """INSERT INTO assistant_messages (message_id, conversation_id, sequence_number, role, content, sources)
           VALUES (%s, %s, 1, 'assistant', %s, %s)""",
        # Use a group of 4 items in the operation started above.
        (uuid4(), chat_id, "The answer includes synthetic private facts.", Jsonb([
            # Use a record with “type”, “id”, “label” in the operation started above.
            {"type": "document", "id": str(document_id), "label": "Private chat source"}
        ])),
    )
    # Fail this check unless “synthetic private facts” appears in text from a GET request from client to text combining “/assistant/chats/” with chat ID.
    assert "synthetic private facts" in client.get(f"/assistant/chats/{chat_id}").text

    # Run “DELETE FROM document_role_grants WHERE document_id = %s AND role_id …”.
    db["connection"].execute(
        # Remove the matching records from the document_role_grants table. The WHERE conditions decide
        # which rows qualify. The driver receives the values for the placeholders separately from the query
        # text.
        "DELETE FROM document_role_grants WHERE document_id = %s AND role_id = %s",
        # Use document ID and role ID in the operation started above.
        (document_id, role_id),
    )
    # Save chat provider as provider.
    provider = ChatProvider()
    # Run setattr using assistant.
    monkeypatch.setattr(assistant, "get_provider", lambda: provider)
    # Save post using “/assistant/ask” on client as response.
    response = client.post(
        # Use “/assistant/ask” in the operation started above.
        "/assistant/ask",
        # Give this call a record with “message”, “conversation_id” for JSON.
        json={"message": "Hello again", "conversation_id": str(chat_id)},
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": csrf},
    )
    # Expect HTTP 200, which means this request succeeded and can return a response body.
    assert response.status_code == 200
    # Fail this check unless revoked source text appears in dumps using item at position 0 in requests from provider (counting from zero) on JSON.
    assert REVOKED_SOURCE_TEXT in json.dumps(provider.requests[0])
    # Save “messages” in JSON on a GET request from client to text combining “/assistant/chats/” with chat ID as history view.
    history_view = client.get(f"/assistant/chats/{chat_id}").json()["messages"]
    # Fail this check unless whether every item meets the check in “synthetic private facts” is missing from “content” in item for each item in history view.
    assert all("synthetic private facts" not in item["content"] for item in history_view)
    # Fail this check unless “content” in item at position 0 in history view (counting from zero) equals revoked source text.
    assert history_view[0]["content"] == REVOKED_SOURCE_TEXT
    # Fail this check unless “sources” in item at position 0 in history view (counting from zero) equals an empty list.
    assert history_view[0]["sources"] == []
