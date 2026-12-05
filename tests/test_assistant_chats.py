"""Private persisted assistant conversation behavior."""

from __future__ import annotations

import json
from uuid import UUID, uuid4

import pytest
from psycopg.types.json import Jsonb

from app.assistant_provider import ProviderResponse
from tests.helpers import login


pytestmark = pytest.mark.database


class ChatProvider:
    model = "chat-test"

    def __init__(self):
        self.requests = []

    def create_response(self, *, instructions, input_items, tools):
        self.requests.append(json.loads(json.dumps(input_items)))
        return ProviderResponse("A useful answer.", [], [{"type": "message", "role": "assistant"}])


def _sign_in(client, user):
    return login(client, user)["csrf_token"]


def test_chat_crud_is_owner_scoped_and_deleted_messages_cascade(client, make_user, db):
    owner = make_user("employee")
    other = make_user("support")
    owner_csrf = _sign_in(client, owner)
    created = client.post("/assistant/chats", json={}, headers={"X-CSRF-Token": owner_csrf})
    assert created.status_code == 200
    chat_id = UUID(created.json()["conversation_id"])

    assert client.get("/assistant/chats").json()["items"][0]["conversation_id"] == str(chat_id)
    assert client.get(f"/assistant/chats/{chat_id}").status_code == 200

    client.post("/auth/logout", headers={"X-CSRF-Token": owner_csrf})
    _sign_in(client, other)
    assert client.get(f"/assistant/chats/{chat_id}").status_code == 404
    denied_chat_read = db["connection"].execute(
        """SELECT outcome, reason_code FROM security_audit_events
           WHERE actor_user_id = %s AND operation_key = 'assistant.chat.read'
             AND target_id = %s ORDER BY created_at DESC LIMIT 1""",
        (other["user_id"], chat_id),
    ).fetchone()
    assert denied_chat_read == {"outcome": "denied", "reason_code": "not_found_or_out_of_scope"}
    assert client.delete(f"/assistant/chats/{chat_id}", headers={"X-CSRF-Token": owner_csrf}).status_code in {401, 403}

    client.post("/auth/logout", headers={"X-CSRF-Token": login(client, other)["csrf_token"]})
    owner_csrf = _sign_in(client, owner)
    response = client.delete(f"/assistant/chats/{chat_id}", headers={"X-CSRF-Token": owner_csrf})
    assert response.status_code == 204
    assert db["connection"].execute(
        "SELECT count(*) AS n FROM assistant_conversations WHERE conversation_id = %s", (chat_id,)
    ).fetchone()["n"] == 0
    assert db["connection"].execute(
        "SELECT count(*) AS n FROM assistant_messages WHERE conversation_id = %s", (chat_id,)
    ).fetchone()["n"] == 0


def test_assistant_persists_chat_and_sends_bounded_history_on_follow_up(
    client, make_user, db, monkeypatch
):
    import app.assistant as assistant

    user = make_user("employee")
    csrf = _sign_in(client, user)
    provider = ChatProvider()
    monkeypatch.setattr(assistant, "get_provider", lambda: provider)
    chat = client.post("/assistant/chats", json={}, headers={"X-CSRF-Token": csrf}).json()
    chat_id = chat["conversation_id"]

    first = client.post(
        "/assistant/ask", json={"message": "Hello", "conversation_id": chat_id},
        headers={"X-CSRF-Token": csrf},
    )
    second = client.post(
        "/assistant/ask", json={"message": "How are you?", "conversation_id": chat_id},
        headers={"X-CSRF-Token": csrf},
    )
    assert first.status_code == second.status_code == 200
    assert first.json()["conversation_id"] == second.json()["conversation_id"] == chat_id
    serialized_history = json.dumps(provider.requests[1])
    assert "Hello" in serialized_history
    assert "A useful answer." in serialized_history
    assert "How are you?" in serialized_history

    loaded = client.get(f"/assistant/chats/{chat_id}").json()
    assert [(message["role"], message["content"]) for message in loaded["messages"]] == [
        ("user", "Hello"), ("assistant", "A useful answer."),
        ("user", "How are you?"), ("assistant", "A useful answer."),
    ]
    stored_audit = db["connection"].execute(
        """SELECT operation_key, result_count FROM security_audit_events
           WHERE actor_user_id = %s AND operation_key LIKE 'assistant.chat.%%'""",
        (user["user_id"],),
    ).fetchall()
    assert stored_audit
    assert "Hello" not in str(stored_audit)
    assert "A useful answer." not in str(stored_audit)


def test_chat_endpoints_require_authentication_and_csrf(client, make_user):
    assert client.get("/assistant/chats").status_code == 401
    user = make_user("employee")
    _sign_in(client, user)
    assert client.post("/assistant/chats", json={}).status_code == 403
    chat = client.post("/assistant/chats", json={}, headers={"X-CSRF-Token": login(client, user)["csrf_token"]})
    assert chat.status_code == 200
    assert client.delete(f"/assistant/chats/{chat.json()['conversation_id']}").status_code == 403


def test_historical_answer_is_redacted_after_document_permission_is_revoked(
    client, make_user, db, monkeypatch
):
    import app.assistant as assistant
    from app.assistant_chats import REVOKED_SOURCE_TEXT

    user = make_user("employee")
    csrf = _sign_in(client, user)
    chat_id = UUID(client.post("/assistant/chats", json={}, headers={"X-CSRF-Token": csrf}).json()["conversation_id"])
    document_id = uuid4()
    db["connection"].execute(
        "INSERT INTO documents (document_id, slug, title, body) VALUES (%s, %s, %s, %s)",
        (document_id, f"chat-source-{document_id.hex}", "Private chat source", "Synthetic content"),
    )
    role_id = db["connection"].execute(
        "SELECT role_id FROM roles WHERE role_key = 'employee'"
    ).fetchone()["role_id"]
    db["connection"].execute(
        "INSERT INTO document_role_grants (document_id, role_id) VALUES (%s, %s)",
        (document_id, role_id),
    )
    db["created_documents"].append(document_id)
    db["connection"].execute(
        """INSERT INTO assistant_messages (message_id, conversation_id, sequence_number, role, content, sources)
           VALUES (%s, %s, 1, 'assistant', %s, %s)""",
        (uuid4(), chat_id, "The answer includes synthetic private facts.", Jsonb([
            {"type": "document", "id": str(document_id), "label": "Private chat source"}
        ])),
    )
    assert "synthetic private facts" in client.get(f"/assistant/chats/{chat_id}").text

    db["connection"].execute(
        "DELETE FROM document_role_grants WHERE document_id = %s AND role_id = %s",
        (document_id, role_id),
    )
    provider = ChatProvider()
    monkeypatch.setattr(assistant, "get_provider", lambda: provider)
    response = client.post(
        "/assistant/ask",
        json={"message": "Hello again", "conversation_id": str(chat_id)},
        headers={"X-CSRF-Token": csrf},
    )
    assert response.status_code == 200
    assert REVOKED_SOURCE_TEXT in json.dumps(provider.requests[0])
    history_view = client.get(f"/assistant/chats/{chat_id}").json()["messages"]
    assert all("synthetic private facts" not in item["content"] for item in history_view)
    assert history_view[0]["content"] == REVOKED_SOURCE_TEXT
    assert history_view[0]["sources"] == []
