"""Exercise the shared approval workflow and both Google document access checks."""

from datetime import datetime
from io import BytesIO
import json
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import pytest

from app import assistant, google
from app.assistant_provider import ProviderResponse
from tests.helpers import login

pytestmark = pytest.mark.database


@pytest.mark.parametrize("scenario", ["approve", "reject", "google_denies_expiry", "google_account_changed"])
def test_temporary_google_access_requires_both_permissions(client, db, make_user, monkeypatch, scenario):
    bob = make_user("administrator")
    john = make_user("employee")
    michael = make_user("support")
    connection = db["connection"]
    for user, name in ((bob, "Bob"), (john, "John"), (michael, "Michael")):
        connection.execute("UPDATE users SET display_name = %s WHERE user_id = %s", (name, user["user_id"]))
        connection.execute(
            """INSERT INTO google_connections (user_id, google_subject, google_email, token_ciphertext)
               VALUES (%s, %s, %s, %s)""", (user["user_id"], name, f"{name}@example.test", b"fixture-token"),
        )
    document_id = uuid4()
    file_id = "registered-expiry-doc-01"
    title = "P3 Friday Recovery Checklist"
    text = "The engineers will verify a fictional restore and log its duration."
    connection.execute(
        """INSERT INTO assistant_action_tickets (ticket_id,owner_user_id,requester_roles,original_request,operation,
                parameters,google_subject,expires_at,status,drive_file_id,result)
            VALUES (%s,%s,ARRAY['employee'],'test','google.document.create','{}','John',now(),'executed',%s,%s)""",
        (document_id, john["user_id"], file_id, json.dumps({"title": title, "google_doc_id": file_id})),
    )
    # A previous Drive selection cannot grant access to another employee's registered company file.
    connection.execute(
        """INSERT INTO google_drive_selections (owner_user_id,file_id,name,mime_type,google_subject)
           VALUES (%s,%s,%s,%s,'Michael')""", (michael["user_id"], file_id, title, google.DOCS_MIME_TYPE),
    )
    writes = []
    shared = None

    def fake_token(user_id, *, expected_google_subject, required_scope=None):
        if required_scope:
            assert user_id == john["user_id"] and required_scope == google.DRIVE_FILE_SCOPE
        return expected_google_subject, 600

    def remote(url, *, method="GET", headers=None, body=None):
        nonlocal shared
        parsed = urlsplit(url)
        token = headers["Authorization"].removeprefix("Bearer ")
        if parsed.path.endswith("/about"):
            assert token == "Michael"
            return json.dumps({"user": {"permissionId": "michael-perm", "emailAddress": "Michael@example.test"}}).encode()
        assert f"/files/{file_id}" in parsed.path
        if parsed.path.endswith("/permissions"):
            assert token == "John"
            if method == "POST":
                assert parse_qs(parsed.query)["sendNotificationEmail"] == ["false"]
                payload = json.loads(body)
                writes.append(payload)
                assert payload["type"] == "user" and payload["role"] == "reader"
                assert payload["emailAddress"] == "Michael@example.test" and payload["expirationTime"]
                if scenario == "google_denies_expiry":
                    error_body = BytesIO(b'{"error":{"errors":[{"reason":"cannotSetExpiration"}]}}')
                    raise google.GoogleServiceError from HTTPError(url, 403, "Forbidden", None, error_body)
                shared = {"id": "michael-perm", **payload}
                return json.dumps(shared).encode()
            return json.dumps({"permissions": [shared] if shared else []}).encode()
        if token == "Michael" and not shared:
            raise google.GoogleServiceError from HTTPError(url, 404, "Missing", None, None)
        if parsed.path.endswith("/export"):
            assert token == "Michael"
            return text.encode()
        return json.dumps({"id": file_id, "mimeType": google.DOCS_MIME_TYPE, "ownedByMe": token == "John",
                           "appProperties": {"p3ActionTicket": str(document_id)}}).encode()

    class Provider:
        def create_response(self, *, input_items, instructions, tools):
            evidence = json.loads(input_items[0]["content"])["documents"]
            return ProviderResponse(evidence[0]["text"], [], [])

    monkeypatch.setattr(google, "_fresh_access_token", fake_token)
    monkeypatch.setattr(google, "_google_request", remote)
    monkeypatch.setattr(assistant, "get_provider", Provider)
    monkeypatch.setenv("ASSISTANT_GOOGLE_DOCS_ENABLED", "true")

    csrf = login(client, michael)["csrf_token"]
    headers = {"X-CSRF-Token": csrf}
    doc_url = f"/company-documents/google/{document_id}"
    assert client.get(doc_url).status_code == 404
    payload = {"document_id": str(document_id), "justification": "Verify a fictional checklist during the test."}
    response = client.post("/access-requests", headers=headers, json=payload)
    assert response.status_code == 201, response.text
    access_id = response.json()["request_id"]
    assert response.json()["provider"] == "google"
    assert client.post("/access-requests", headers=headers, json=payload).json()["request_id"] == access_id
    assert client.get(doc_url).status_code == 404 and not writes
    assert not client.get("/google/drive/files").json()["items"]
    assert client.get(f"/google/drive/files/{file_id}").status_code == 404
    assert client.post(f"/access-requests/{access_id}/execute", headers=headers).status_code == 409

    if scenario == "google_account_changed":
        connection.execute("UPDATE google_connections SET google_subject = 'Michael-new' WHERE user_id = %s", (michael["user_id"],))
    headers = {"X-CSRF-Token": login(client, bob)["csrf_token"]}
    queued = next(row for row in client.get("/admin/approvals").json()["items"] if row["request_id"] == access_id)
    assert queued["document_title"] == title and queued["provider"] == "google"
    decision_url = f"/admin/approvals/{access_id}/decision"
    decision = {"decision": "reject" if scenario == "reject" else "approve", "activate": True}
    decision_result = client.post(decision_url, headers=headers, json=decision)
    assert decision_result.status_code == 200, decision_result.text
    result = decision_result.json()
    assert client.post(decision_url, headers=headers, json=decision).status_code == 409
    row = connection.execute("SELECT * FROM access_requests WHERE request_id = %s", (access_id,)).fetchone()
    if scenario != "approve":
        assert result["status"] == ("rejected" if scenario == "reject" else "failed")
        assert len(writes) == (1 if scenario == "google_denies_expiry" else 0)
        assert not row["google_permission_id"] and not row["google_grant_expires_at"] and not shared
        if scenario == "google_denies_expiry":
            assert row["google_grant_failure"] == "google_expiration_unavailable"
            assert "does not support expiring permissions" in result["execution_message"]
        login(client, michael)
        assert client.get(doc_url).status_code == 404
        return

    assert result["status"] == "executed" and len(writes) == 1
    assert datetime.fromisoformat(writes[0]["expirationTime"]) == row["google_grant_expires_at"]
    assert row["google_permission_id"] == "michael-perm"
    csrf = login(client, michael)["csrf_token"]
    assert client.get(doc_url).json()["body"] == text
    assert any(item["document_id"] == str(document_id) for item in client.get("/company-documents").json()["items"])
    answer = client.post("/assistant/ask", headers={"X-CSRF-Token": csrf},
                         json={"message": f"Summarize John's Google Doc called {title}."}).json()
    assert text in answer["answer"] and [item["id"] for item in answer["sources"]] == [str(document_id)]

    saved = shared
    history_url = f"/assistant/chats/{answer['conversation_id']}"
    shared = None
    assert client.get(doc_url).status_code == 403
    provider_revoked = client.get(history_url).json()["messages"][-1]
    assert not provider_revoked["sources"] and text not in provider_revoked["content"]
    shared = saved
    connection.execute("UPDATE access_requests SET google_grant_expires_at = now() WHERE request_id = %s", (access_id,))
    assert client.get(doc_url).status_code == 404
    assert all(item["document_id"] != str(document_id) for item in client.get("/company-documents").json()["items"])
    expired = client.get(history_url).json()["messages"][-1]
    assert not expired["sources"] and text not in expired["content"]
