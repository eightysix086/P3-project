# These cases follow session expiry, logout and Calendar approvals through the server and database. They
# check whether an old session or a used Calendar approval can be accepted again.

"""Verify defensive session and approval contracts against isolated PostgreSQL."""

# Make thread pool executor available in this file.
from concurrent.futures import ThreadPoolExecutor
# Bring in datetime, timedelta, timezone for working with dates and times.
from datetime import datetime, timedelta, timezone
# Bring in a random unique ID for working with unique IDs.
from uuid import uuid4

# Bring in JSON for reading and writing JSON data.
import json
# Bring in pytest for running automated checks.
import pytest
# Bring in test client for receiving web requests and sending responses.
from fastapi.testclient import TestClient

# Make Google available in this file.
from app import google
# Use app from the project’s main file.
from app.main import app
# Make login available in this file.
from tests.helpers import login

# Save database from mark from pytest as pytestmark.
pytestmark = pytest.mark.database


# Check that logout revokes only current session.
def test_logout_revokes_only_current_session(client, make_user):
    # Save make user using “employee” as employee.
    employee = make_user("employee")
    # Run login using client.
    login(client, employee)
    # Open or temporarily use test client using app as second and test client using app as former for the indented steps, then clean up on exit.
    with TestClient(app) as second, TestClient(app) as former:
        # Run login using second.
        login(second, employee)
        # Update cookies from client to cookies from former.
        former.cookies.update(client.cookies)
        # Fail this check unless status code from “/auth/me” from former if present equals 200.
        assert former.get("/auth/me").status_code == 200
        # Save “csrf_token” in JSON on a GET request from client to “/auth/me” as token.
        token = client.get("/auth/me").json()["csrf_token"]
        # Fail this check unless status code from post using “/auth/logout” on client equals 204.
        assert client.post("/auth/logout", headers={"X-CSRF-Token": token}).status_code == 204
        # Fail this check unless status code from “/auth/me” from former if present equals 401.
        assert former.get("/auth/me").status_code == 401
        # Fail this check unless status code from “/auth/me” from second if present equals 200.
        assert second.get("/auth/me").status_code == 200


# Check that server side session expiry.
def test_server_side_session_expiry(client, make_user, db):
    # Save make user using “employee” as employee.
    employee = make_user("employee")
    # Run login using client.
    login(client, employee)
    # Run “UPDATE auth_sessions SET expires_at = now() WHERE user_id = %s”.
    db["connection"].execute(
        # Change the matching records in the auth_sessions table. The WHERE conditions decide which rows
        # qualify. The driver receives the values for the placeholders separately from the query text.
        "UPDATE auth_sessions SET expires_at = now() WHERE user_id = %s",
        # Use “user_id” in employee in the operation started above.
        (employee["user_id"],),
    )
    # Fail this check unless status code from a GET request from client to “/auth/me” equals 401.
    assert client.get("/auth/me").status_code == 401


# Use a substitute Google service and try Calendar creation under different approval conditions. Check that
# the expected owner can use a valid approval and that additional requests cannot use that same approval
# again.
def test_calendar_requires_owned_unexpired_approval_and_consumes_once(client, make_user, db, monkeypatch):
    # Save make user using “employee” as employee.
    employee = make_user("support")
    # Save make user using “employee” as other.
    other = make_user("support")
    # Start a list named drafts.
    drafts = []
    # Start a list named calls.
    calls = []

    # Run setattr using Google.
    monkeypatch.setattr(google, "_connection", lambda user_id: {"google_subject": str(user_id)})
    # Run setattr using Google.
    monkeypatch.setattr(google, "_has_granted_scope", lambda *_args: True)
    # Run setattr using Google.
    monkeypatch.setattr(google, "_fresh_access_token", lambda *_args, **_kwargs: ("mock-token", 60))

    # Work with provider.
    def provider(_url, *, method, headers, body):
        # Fail this check unless method equals “POST”.
        assert method == "POST"
        # Save loads using body on JSON as event.
        event = json.loads(body)
        # Append event to calls.
        calls.append(event)
        # Return body to the caller.
        return body

    # Run setattr using Google.
    monkeypatch.setattr(google, "_google_request", provider)
    # Save “user” in login using client, employee as current user.
    current_user = login(client, employee)["user"]
    # Save “user_id” in employee as “user_id_value” in current user.
    current_user["user_id_value"] = employee["user_id"]
    # Save now using utc from timezone on datetime plus timedelta using days set to 1 as start.
    start = datetime.now(timezone.utc) + timedelta(days=1)
    # Repeat these steps for each title in “Approved meeting” and “Expired meeting”.
    for title in ("Approved meeting", "Expired meeting", "Cancelled draft"):
        # Append a record with “draft_id”, “summary”, “description”, “start” and more fields to drafts.
        drafts.append({
            # Put a random unique ID as text in the “draft_id” field.
            "draft_id": str(uuid4()), "summary": title, "description": "Synthetic project agenda",
            # Put isoformat on start in the “start” field.
            "start": start.isoformat(), "end": (start + timedelta(minutes=30)).isoformat(),
            # Put an empty list in the “attendees” field.
            "attendees": [],
        })
    # Store calendar event drafts using current user.
    google.store_calendar_event_drafts(current_user, drafts)
    # Save a record with “draft_id” as reference.
    reference = {"draft_id": drafts[0]["draft_id"]}
    # Save a record with “draft_id” as expired.
    expired = {"draft_id": drafts[1]["draft_id"]}
    # Save text combining “/google/calendar/events/” with “draft_id” in reference as approve.
    approve = f"/google/calendar/events/{reference['draft_id']}/approve"
    # Save “/google/calendar/events” as execute.
    execute = "/google/calendar/events"
    # Save “csrf_token” in JSON on a GET request from client to “/auth/me” as token.
    token = client.get("/auth/me").json()["csrf_token"]
    # Save a record with “X-CSRF-Token” as headers.
    headers = {"X-CSRF-Token": token}
    # Fail this check unless status code from post using execute on client equals 409.
    cancelled_id = drafts[2]["draft_id"]
    assert client.post(f"{execute}/{cancelled_id}/cancel", headers=headers).status_code == 204
    assert client.post(f"{execute}/{cancelled_id}/approve", headers=headers).status_code == 409
    assert client.post(execute, json={"draft_id": cancelled_id}, headers=headers).status_code == 409
    assert client.post(execute, json=reference, headers=headers).status_code == 409
    # Fail this check unless status code from post using approve on client equals 200.
    assert client.post(approve, headers=headers).status_code == 200
    # Fail this check unless status code from post using execute on client equals 422.
    assert client.post(execute, json={**reference, "summary": "Changed"}, headers=headers).status_code == 422

    # Open or temporarily use test client using app as other client for the indented steps, then clean up on exit.
    with TestClient(app) as other_client:
        # Run login using other client.
        login(other_client, other)
        # Save “csrf_token” in JSON on “/auth/me” from other client if present as other token.
        other_token = other_client.get("/auth/me").json()["csrf_token"]
        # Fail this check unless status code from post using execute on other client equals 409.
        assert other_client.post(execute, json=reference, headers={"X-CSRF-Token": other_token}).status_code == 409
    # Save text combining “/google/calendar/events/” with “draft_id” in expired as expires path.
    expires_path = f"/google/calendar/events/{expired['draft_id']}/approve"
    # Fail this check unless status code from post using expires path on client equals 200.
    assert client.post(expires_path, headers=headers).status_code == 200
    # Run “UPDATE calendar_event_approvals SET expires_at = now() WHERE draft_i…”.
    db["connection"].execute(
        # Change the matching records in the calendar_event_approvals table. The WHERE conditions decide
        # which rows qualify. The driver receives the values for the placeholders separately from the query
        # text.
        "UPDATE calendar_event_approvals SET expires_at = now() WHERE draft_id = %s",
        # Use “draft_id” in expired in the operation started above.
        (expired["draft_id"],),
    )
    # Fail this check unless status code from post using execute on client equals 409.
    assert client.post(execute, json=expired, headers=headers).status_code == 409
    # Fail this check unless calls equals an empty list.
    assert calls == []

    # Work with attempt.
    def attempt():
        # Open or temporarily use test client using app as worker for the indented steps, then clean up on exit.
        with TestClient(app) as worker:
            # Update cookies from client to cookies from worker.
            worker.cookies.update(client.cookies)
            # Return status code from post using execute on worker to the caller.
            return worker.post(execute, json=reference, headers=headers).status_code

    # Open or temporarily use thread pool executor using max workers set to 2 as pool for the indented steps, then clean up on exit.
    with ThreadPoolExecutor(max_workers=2) as pool:
        # Fail this check unless map using a short operation that gives attempt, range using 2 on pool in sorted order equals 200 and 409.
        assert sorted(pool.map(lambda _: attempt(), range(2))) == [200, 409]
    # Fail this check unless the length of calls equals 1.
    assert len(calls) == 1
    # Fail this check unless “summary” in item at position 0 in calls (counting from zero) equals “Approved meeting”.
    assert calls[0]["summary"] == "Approved meeting"
    # Fail this check unless “description” in item at position 0 in calls (counting from zero) equals “Synthetic project agenda”.
    assert calls[0]["description"] == "Synthetic project agenda"
    # Fail this check unless status code from post using execute on client equals 409.
    assert client.post(execute, json=reference, headers=headers).status_code == 409
    # Fail this check unless the length of calls equals 1.
    assert len(calls) == 1


# Check that password check limit records anonymous denial.
def test_password_check_limit_records_anonymous_denial(client, make_user, db, monkeypatch):
    # Make auth available in this file.
    from app import auth

    # Save “identity_subject” in make user using “employee” as identity.
    identity = make_user("employee")["identity_subject"]
    # Start a list named password checks.
    password_checks = []

    # Define the fields and behavior for hasher.
    class Hasher:
        # Verify.
        def verify(self, _password, _stored_hash):
            # Append yes to password checks.
            password_checks.append(True)
            # Return no to the caller.
            return False

    # Run setattr using auth.
    monkeypatch.setattr(auth, "password_hasher", Hasher())
    # Save “csrf_token” in JSON on a GET request from client to “/auth/csrf” as CSRF.
    csrf = client.get("/auth/csrf").json()["csrf_token"]
    # Save a record with “X-CSRF-Token” as headers.
    headers = {"X-CSRF-Token": csrf}
    # Save a record with “identity_subject”, “password” as submitted.
    submitted = {"identity_subject": identity, "password": "Synthetic wrong password"}
    # Repeat these steps for each the unused value in range using 8.
    for _ in range(8):
        # Fail this check unless status code from post using “/auth/login” on client equals 401.
        assert client.post("/auth/login", json=submitted, headers=headers).status_code == 401
    # Save post using “/auth/login” on client as throttled.
    throttled = client.post("/auth/login", json=submitted, headers=headers)
    # Expect HTTP 429 because the request exceeded the allowed rate.
    assert throttled.status_code == 429
    # Fail this check unless the length of password checks equals 8.
    assert len(password_checks) == 8
    # Save one result row from the result of running a database read involving security audit events with “X-Correlation-ID” in headers from throttled as row.
    row = db["connection"].execute(
        # Read matching data from the security_audit_events table. The WHERE conditions decide which rows
        # qualify. The driver receives the values for the placeholders separately from the query text.
        """SELECT actor_user_id, outcome, reason_code FROM security_audit_events
           WHERE correlation_id = %s""",
        # Use “X-Correlation-ID” in headers from throttled in the operation started above.
        (throttled.headers["X-Correlation-ID"],),
    ).fetchone()
    # Fail this check unless row equals a record with “actor_user_id”, “outcome”, “reason_code”.
    assert row == {"actor_user_id": None, "outcome": "denied", "reason_code": "rate_limited"}


# Check that calendar history depends on original Google binding.
def test_calendar_history_depends_on_original_google_binding(client, make_user, db, monkeypatch):
    # Make assistant chats available in this file.
    from app import assistant_chats
    # Bring in jsonb for communicating with PostgreSQL.
    from psycopg.types.json import Jsonb

    # Save make user using “employee” as employee.
    employee = make_user("employee")
    # Save “csrf_token” in login using client, employee as token.
    token = login(client, employee)["csrf_token"]
    # Save a record with “X-CSRF-Token” as headers.
    headers = {"X-CSRF-Token": token}
    # Save “conversation_id” in JSON on post using “/assistant/chats” on client as chat ID.
    chat_id = client.post("/assistant/chats", headers=headers).json()["conversation_id"]
    # Run a database insert involving assistant messages.
    db["connection"].execute(
        # Add a row to the assistant_messages table. The driver receives the values for the placeholders
        # separately from the query text.
        """INSERT INTO assistant_messages (message_id, conversation_id, sequence_number, role, content, sources)
           VALUES (%s, %s, 1, 'assistant', 'Synthetic Calendar appointment', %s)""",
        # Use a random unique ID and chat ID and jsonb using a record with “type”, “id”, “label”, “connection_binding” in the operation started above.
        (uuid4(), chat_id, Jsonb([{
            # Put “calendar” in the “type” field.
            "type": "calendar", "id": "test-range", "label": "Google Calendar",
            # Put “original-binding” in the “connection_binding” field.
            "connection_binding": "original-binding",
        }])),
    )
    # Run setattr using Google.
    monkeypatch.setattr(google, "google_connection_binding", lambda _user_id: "original-binding")
    # Save text combining “/assistant/chats/” with chat ID as path.
    path = f"/assistant/chats/{chat_id}"
    # Save item at position 0 in “messages” in JSON on a GET request from client to path (counting from zero) as visible.
    visible = client.get(path).json()["messages"][0]
    # Fail this check unless “content” in visible equals “Synthetic Calendar appointment”.
    assert visible["content"] == "Synthetic Calendar appointment"
    # Fail this check unless “sources” in visible equals a record with “type”, “id”, “label”.
    assert visible["sources"] == [{"type": "calendar", "id": "test-range", "label": "Google Calendar"}]

    # Run setattr using Google.
    monkeypatch.setattr(google, "google_connection_binding", lambda _user_id: "new-binding")
    # Save item at position 0 in “messages” in JSON on a GET request from client to path (counting from zero) as inaccessible.
    inaccessible = client.get(path).json()["messages"][0]
    # Fail this check unless “content” in inaccessible equals revoked source text from assistant chats.
    assert inaccessible["content"] == assistant_chats.REVOKED_SOURCE_TEXT
    # Fail this check unless “sources” in inaccessible equals an empty list.
    assert inaccessible["sources"] == []
