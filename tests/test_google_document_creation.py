"""Approval and real-shaped Drive/Docs transport tests using no live writes."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from threading import Event
import json
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlparse
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from app import assistant, google, google_documents
from app.assistant_provider import ProviderResponse
from tests.helpers import login


pytestmark = pytest.mark.database
PROMPT = "Create a document called P3 Google Drive Security Test containing five cybersecurity recommendations."
TITLE = "P3 Google Drive Security Test"
BODY = "1. Enable MFA.\n2. Test backups.\n3. Patch promptly.\n4. Review access.\n5. Report suspicious activity."


@pytest.mark.parametrize("scenario", ["success", "declined", "consent", "switched", "partial", "uncertain", "disabled",
                                     "company", "company_share_failed"])
def test_default_document_workflow_is_bound_private_and_single_use(
    scenario, client, make_user, monkeypatch, db,
):
    company = scenario.startswith("company")
    owner = make_user("employee" if company else "administrator")
    other = make_user("employee")
    subject = "owner-drive-test"
    file_id = "p3-mock-doc"
    db["connection"].execute(
        """INSERT INTO google_connections (user_id, google_subject, google_email, token_ciphertext)
           VALUES (%s, %s, 'owner@example.test', %s)""",
        (owner["user_id"], subject, b"mock"),
    )
    granted = scenario != "consent"
    token_requests = []
    writes = []
    remote_body = ""
    meta = {}
    endpoints = []
    entered_create = Event()
    finish_create = Event()
    recipient = google_documents.CompanyReader(email="ceo@example.test", binding="c" * 64)
    if company:
        monkeypatch.setattr(google_documents, "company_reader_for", lambda user_id: recipient)

    class LocalProvider:
        def create_response(self, *, instructions, input_items, tools):
            assert not tools
            if "Summarize" in input_items[0]["content"]:
                assert "Freshly changed Google text" in input_items[0]["content"]
                return ProviderResponse("It contains freshly changed Google text.", [], [])
            return ProviderResponse(json.dumps({"title": TITLE, "body": BODY}), [], [])

    def token(user_id, *, expected_google_subject, required_scope=None):
        assert user_id == owner["user_id"] and expected_google_subject == subject
        if required_scope:
            assert granted and required_scope == google.DRIVE_FILE_SCOPE
        token_requests.append(required_scope)
        return "mock-oauth", 600

    def fake_transport(url, *, method="GET", headers=None, body=None):
        nonlocal remote_body
        assert headers["Authorization"] == "Bearer mock-oauth"
        parsed = urlparse(url)
        path = parsed.path
        endpoints.append((method, path))
        if parsed.netloc == "docs.googleapis.com" and parsed.query == "fields=documentId":
            status = 403 if scenario == "disabled" else 404
            raise google.GoogleServiceError from HTTPError(url, status, "Readiness check", None, None)
        if path.endswith("/files/root"):
            return b'{"id":"owner-root"}'
        if path.endswith("/files") and method == "POST":
            payload = json.loads(body)
            assert payload["parents"] == ["owner-root"] and "permissions" not in payload
            writes.append("create")
            if scenario == "success":
                entered_create.set()
                assert finish_create.wait(10)
            meta.update(id=file_id, name=TITLE, mimeType=google.DOCS_MIME_TYPE, owners=[],
                        createdTime="2026-12-09T12:00:00Z", ownedByMe=True, parents=["owner-root"],
                        appProperties=payload["appProperties"])
            if scenario == "uncertain":
                raise google.GoogleServiceError
            return json.dumps(meta).encode()
        if path.endswith("/files") and method == "GET":
            assert scenario == "uncertain" and "p3ActionTicket" in parse_qs(parsed.query)["q"][0]
            return json.dumps({"files": [meta]}).encode()
        if path.endswith(":batchUpdate"):
            writes.append("insert")
            payload = json.loads(body)
            assert payload["writeControl"]["requiredRevisionId"] == "initial-revision"
            assert payload["requests"] == [{"insertText": {"location": {"index": 1}, "text": BODY}}]
            if scenario == "partial":
                raise google.GoogleServiceError
            remote_body = BODY
            return b'{}'
        if path.endswith(f"documents/{file_id}"):
            return json.dumps({"documentId": file_id, "title": TITLE, "revisionId": "initial-revision",
                               "body": {"content": [{"paragraph": {"elements": [
                                   {"textRun": {"content": remote_body + "\n"}},
                               ]}}]}}).encode()
        if path.endswith(f"/files/{file_id}/export"):
            return remote_body.encode()
        if path.endswith(f"/files/{file_id}/permissions") and company:
            if method == "GET":
                return b'{"permissions":[]}'
            assert parse_qs(parsed.query)["sendNotificationEmail"] == ["false"]
            assert json.loads(body) == {"type": "user", "role": "reader", "emailAddress": recipient.email}
            assert remote_body == BODY
            writes.append("share")
            if scenario == "company_share_failed":
                raise google.GoogleServiceError
            return json.dumps({"id": "reader-permission", **json.loads(body)}).encode()
        if path.endswith(f"/files/{file_id}"):
            return json.dumps(meta).encode()
        raise AssertionError((method, url))

    monkeypatch.setattr(assistant, "get_provider", LocalProvider)
    monkeypatch.setattr(google, "_fresh_access_token", token)
    monkeypatch.setattr(google, "_has_granted_scope", lambda *_args: granted)
    monkeypatch.setattr(google, "_google_request", fake_transport)
    monkeypatch.setenv("ASSISTANT_GOOGLE_DOCS_ENABLED", "true")
    headers = {"X-CSRF-Token": login(client, owner)["csrf_token"]}
    prepared = client.post("/assistant/ask", headers=headers, json={"message": PROMPT})
    assert prepared.status_code == 200, prepared.text
    ticket = prepared.json()["action_tickets"][0]
    assert ticket["status"] == "pending" and ticket["operation_key"] == "google.document.create"
    expected_parameters = {"title": TITLE, "body": BODY, "destination": "my_drive_root"}
    if company:
        expected_parameters["company_reader"] = {"email": recipient.email}
    assert ticket["parameters"] == expected_parameters
    assert ticket["calendar_identity"] == "owner@example.test"
    assert not endpoints and not token_requests
    url = f"/action-tickets/{ticket['ticket_id']}/decision"

    if scenario == "declined":
        assert client.post(url, headers=headers, json={"decision": "decline"}).json()["status"] == "declined"
        assert not endpoints
        return
    if scenario == "switched":
        db["connection"].execute("UPDATE google_connections SET google_subject = 'other-subject' WHERE user_id = %s",
                                 (owner["user_id"],))
        assert client.post(url, headers=headers, json={"decision": "approve"}).status_code == 409
        assert not endpoints
        return
    if scenario == "consent":
        assert ticket["drive_access"] is False
        rejected = client.post(url, headers=headers, json={"decision": "approve"})
        assert rejected.status_code == 409
        assert client.get("/action-tickets").json()["items"][0]["status"] == "pending"
        assert not endpoints
        granted = True
    assert client.post(url, headers=headers, json={"decision": "approve", "body": "changed"}).status_code == 422
    outsider = {"X-CSRF-Token": login(client, other)["csrf_token"]}
    assert client.post(url, headers=outsider, json={"decision": "approve"}).status_code == 409
    assert not endpoints
    headers = {"X-CSRF-Token": login(client, owner)["csrf_token"]}
    if scenario == "success":
        # Hold the only outbound create while a second authenticated approval arrives.
        with TestClient(client.app) as duplicate, ThreadPoolExecutor(max_workers=1) as pool:
            duplicate.cookies.update(client.cookies)
            initial = pool.submit(client.post, url, headers=headers, json={"decision": "approve"})
            try:
                assert entered_create.wait(5)
                assert duplicate.post(url, headers=headers, json={"decision": "approve"}).status_code == 409
            finally:
                finish_create.set()
            decision = initial.result(timeout=10)
    else:
        decision = client.post(url, headers=headers, json={"decision": "approve"})
    assert decision.status_code == 200, decision.text
    outcome = decision.json()
    if scenario == "disabled":
        assert outcome["status"] == "failed"
        assert "No document was created" in outcome["outcome"]["message"]
        assert not writes
        return
    assert outcome["status"] == ("failed" if scenario == "partial" else "executed")
    assert outcome["outcome"]["google_doc_id"] == file_id
    assert outcome["outcome"]["google_doc_url"] == f"https://docs.google.com/document/d/{file_id}/edit"
    expected_writes = ["create", "insert", "share"] if company else ["create", "insert"]
    assert writes == expected_writes
    if company:
        wanted = "reader_granted" if scenario == "company" else "unconfirmed"
        assert outcome["outcome"]["company_access"] == wanted
        assert any(row.get("file_id") == file_id for row in client.get("/company-documents").json()["items"])
    assert meta["appProperties"]["p3ActionTicket"] == ticket["ticket_id"]
    assert client.post(url, headers=headers, json={"decision": "approve"}).status_code == 409
    assert writes == expected_writes
    selected = client.get("/google/drive/files").json()["items"]
    if scenario == "partial":
        assert not selected
        assert "could not be verified" in outcome["outcome"]["message"]
    else:
        assert datetime.fromisoformat(selected[0]["created_at"]) == datetime.fromisoformat("2026-12-09T12:00:00Z")
        assert selected[0]["file_id"] == file_id
        remote_body = "Freshly changed Google text"
        assert client.get(f"/google/drive/files/{file_id}").json()["body"] == remote_body
        summarized = client.post("/assistant/ask", headers=headers, json={"message": f"Summarize the Google Doc called {TITLE}."})
        assert summarized.status_code == 200, summarized.text
        assert any(source["id"] == file_id for source in summarized.json()["sources"])
    login(client, other)
    assert client.get("/google/drive/files").json()["items"] == []
    assert client.get(f"/google/drive/files/{file_id}").status_code == 404


def test_creation_consent_is_incremental_and_cannot_switch_the_account(client, make_user, monkeypatch, db):
    user = make_user("administrator")
    db["connection"].execute(
        """INSERT INTO google_connections (user_id, google_subject, token_ciphertext)
           VALUES (%s, 'old-subject', %s)""", (user["user_id"], b"untouched"),
    )
    login(client, user)
    monkeypatch.setattr(google, "_oauth_settings", lambda: ("test-client", "test-secret"))
    start = client.get("/google/oauth/start", follow_redirects=False)
    assert google.DRIVE_FILE_SCOPE not in parse_qs(urlparse(start.headers["location"]).query)["scope"][0].split()
    start = client.get("/google/oauth/start?drive_write=true", follow_redirects=False)
    query = parse_qs(urlparse(start.headers["location"]).query)
    assert set(query["scope"][0].split()) == set(google.OAUTH_SCOPES) | {google.DRIVE_FILE_SCOPE}
    monkeypatch.setattr(google, "_form_post", lambda *_: {
        "access_token": "mock-token", "refresh_token": "mock-refresh", "expires_in": 600,
        "scope": query["scope"][0],
    })
    monkeypatch.setattr(google, "_google_json", lambda *_: {"sub": "different-subject"})
    failed = client.get("/google/oauth/callback", params={"state": query["state"][0], "code": str(uuid4())},
                        follow_redirects=False)
    assert "identity_mismatch" in failed.headers["location"]
    assert google._connection(user["user_id"])["token_ciphertext"] == b"untouched"


def test_incremental_callback_stores_only_an_explicitly_returned_write_grant(client, make_user, monkeypatch):
    user = make_user("administrator")
    login(client, user)
    monkeypatch.setattr(google, "_oauth_settings", lambda: ("test-client", "test-secret"))
    monkeypatch.setattr(google, "_google_json", lambda *_: {"sub": "dedicated-subject", "email": "owner@example.test"})
    provider = {"access_token": "mock-token", "refresh_token": "mock-refresh", "expires_in": 600}
    monkeypatch.setattr(google, "_form_post", lambda *_: provider.copy())

    def consent():
        start = client.get("/google/oauth/start?drive_write=true", follow_redirects=False)
        state = parse_qs(urlparse(start.headers["location"]).query)["state"][0]
        return client.get("/google/oauth/callback", params={"state": state, "code": str(uuid4())},
                          follow_redirects=False)

    assert "drive_write_scope_missing" in consent().headers["location"]
    assert google._connection(user["user_id"]) is None
    provider["scope"] = " ".join((*google.OAUTH_SCOPES, google.DRIVE_FILE_SCOPE))
    assert "google=connected#documents" in consent().headers["location"]
    assert client.get("/google/status").json()["drive_write_available"] is True
