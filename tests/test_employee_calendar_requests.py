"""Verify persistent Calendar proposals require the owner's exact decision."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from threading import Event
import json
from zoneinfo import ZoneInfo
from uuid import UUID

from fastapi.testclient import TestClient
import pytest

from app import assistant, google
from tests.helpers import login


pytestmark = pytest.mark.database


@pytest.mark.parametrize(
    ("role", "decision", "condition", "status"),
    [
        ("employee", "approve", "concurrent", "executed"),
        ("employee", "decline", "ready", "declined"),
        ("employee", "approve", "reconnected", "failed"),
        ("employee", "approve", "revoked", "failed"),
        ("employee", "approve", "expired", "expired"),
        ("support", "approve", "ready", "executed"),
        ("administrator", "approve", "ready", "executed"),
    ],
)
def test_calendar_ticket_is_owned_bound_and_single_use(
    client, make_user, monkeypatch, db, role, decision, condition, status,
):
    owner = make_user(role)
    non_owner = make_user("administrator")
    subject = "original-google-account"
    db["connection"].execute(
        """INSERT INTO google_connections (user_id, google_subject, google_email, token_ciphertext)
           VALUES (%s, %s, 'owner@example.test', %s)""",
        (owner["user_id"], subject, b"synthetic-token-storage"),
    )
    writes = []
    entered_google = Event()
    allow_finish = Event()
    monkeypatch.setenv("ASSISTANT_GOOGLE_CALENDAR_ENABLED", "true")
    monkeypatch.setattr(assistant, "get_provider", lambda: None)
    monkeypatch.setattr(google, "_has_granted_scope", lambda *args: True)

    def unexpected_calendar_read(*args, **kwargs):
        pytest.fail("A pending Calendar proposal must not call Google.")

    monkeypatch.setattr(assistant, "read_calendar_events_for_user", unexpected_calendar_read)

    def token(user_id, *, expected_google_subject):
        assert user_id == owner["user_id"]
        assert expected_google_subject == subject
        return "owner-calendar-token", 600

    def write_event(url, *, method, headers, body):
        assert url.endswith("/calendars/primary/events?sendUpdates=none")
        assert method == "POST"
        assert headers["Authorization"] == "Bearer owner-calendar-token"
        writes.append(json.loads(body))
        if condition == "concurrent":
            entered_google.set()
            assert allow_finish.wait(10)
        return body

    monkeypatch.setattr(google, "_fresh_access_token", token)
    monkeypatch.setattr(google, "_google_request", write_event)

    def headers(user):
        return {"X-CSRF-Token": login(client, user)["csrf_token"]}

    owner_headers = headers(owner)
    zone = ZoneInfo("Europe/Copenhagen")
    day = datetime.now(zone).date() + timedelta(days=3)
    message = f"can you crate meeting for me on {day:%B} {day.day}, {day.year} from 14:00 to 15:00 called 'Company Meeting'"
    reply = client.post("/assistant/ask", headers=owner_headers, json={"message": message, "time_zone": zone.key})
    assert reply.status_code == 200, reply.text
    result = reply.json()
    ticket = result["action_tickets"][0]
    draft_id = UUID(ticket["ticket_id"])
    parameters = ticket["parameters"]
    assert ticket["status"] == "pending"
    assert parameters["summary"] == "Company Meeting"
    assert parameters["start"] == datetime(day.year, day.month, day.day, 14, tzinfo=zone).isoformat()
    assert parameters["end"] == datetime(day.year, day.month, day.day, 15, tzinfo=zone).isoformat()
    assert not writes

    decision_url = f"/action-tickets/{draft_id}/decision"
    outsider = headers(non_owner)
    assert client.get("/action-tickets").json()["items"] == []
    assert client.post(decision_url, headers=outsider, json={"decision": "approve"}).status_code == 409
    owner_headers = headers(owner)
    assert client.post(decision_url, json={"decision": decision}).status_code == 403
    assert client.post(decision_url, headers=owner_headers, json={"decision": decision, "summary": "different"}).status_code == 422

    if condition == "reconnected":
        db["connection"].execute(
            "UPDATE google_connections SET google_subject = 'changed-account' WHERE user_id = %s",
            (owner["user_id"],),
        )
    if condition == "expired":
        db["connection"].execute(
            "UPDATE assistant_action_tickets SET expires_at = now() WHERE ticket_id = %s", (draft_id,),
        )
    if condition == "revoked":
        db["connection"].execute(
            "UPDATE user_roles SET role_id = (SELECT role_id FROM roles WHERE role_key = 'human_approver') WHERE user_id = %s",
            (owner["user_id"],),
        )
    if condition == "concurrent":
        # Hold the outbound request while another connection attempts the same decision.
        with TestClient(client.app) as duplicate, ThreadPoolExecutor(max_workers=1) as pool:
            duplicate.cookies.update(client.cookies)
            initial = pool.submit(client.post, decision_url, headers=owner_headers, json={"decision": decision})
            try:
                assert entered_google.wait(5)
                assert duplicate.post(decision_url, headers=owner_headers, json={"decision": decision}).status_code == 409
            finally:
                allow_finish.set()
            decided = initial.result(timeout=10)
    else:
        decided = client.post(decision_url, headers=owner_headers, json={"decision": decision})
    if condition == "expired":
        assert decided.status_code == 409
    else:
        assert decided.status_code == 200, decided.text
        assert decided.json()["status"] == status
    assert client.post(decision_url, headers=owner_headers, json={"decision": decision}).status_code == 409
    assert len(writes) == (1 if status == "executed" else 0)
    if writes:
        assert writes[0]["summary"] == parameters["summary"]
        assert writes[0]["extendedProperties"]["private"]["p3DraftId"] == str(draft_id)

    assert client.get("/action-tickets").json()["items"][0]["status"] == status
    chat = client.get(f"/assistant/chats/{result['conversation_id']}").json()
    assert chat["messages"][-1]["action_tickets"][0]["status"] == status
    logs = db["connection"].execute(
        """SELECT operation_key, outcome, actor_user_id FROM security_audit_events
           WHERE target_id = %s AND target_type = 'action_ticket'""",
        (draft_id,),
    ).fetchall()
    assert any(log["operation_key"] == "action_ticket.prepare" and log["actor_user_id"] == owner["user_id"] for log in logs)
    assert any(log["outcome"] == "denied" and log["actor_user_id"] == non_owner["user_id"] for log in logs)
    if status == "executed":
        assert any(log["operation_key"] == "action_ticket.execute" and log["outcome"] == "success" for log in logs)
