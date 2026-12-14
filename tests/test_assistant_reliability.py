"""Exercise natural requests through the same chat and approval endpoints as Safari."""

from datetime import datetime, timedelta
import json
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

from app import assistant, google
from app.assistant_calendar_language import calendar_command, calendar_fields, calendar_parameters
from app.assistant_company_documents import document_intent
from app.assistant_provider import ProviderResponse
from tests.helpers import login


@pytest.mark.parametrize("message,expected_day", [
    ("create a meeting on the 15 th December from 14.00 to 15.00 and name it Ali", 15),
    ("Book an appointment December 15 from 2 pm to 3 pm", 15),
    ("Schedule a meeting on 15th December at 14:00 to 15:00", 15),
    ("Put a meeting in my calendar tomorrow afternoon at 2 for one hour", 13),
    ("  SHEDULE  an appointment on 15 December from 14:00 to 15:00  ", 15),
    ("Create an event on December 15 at 2 p.m. for an hour", 15),
    ("Put a meeting in my calendar on the 16 th of December between 14.00 and 15.00 and call it Project Review.", 16),
    ("Create a meeting called Project Review from 14:00 to 15:00 on 2026-12-16.", 16),
])
def test_calendar_language_accepts_varied_durations_and_local_dates(message, expected_day):
    now = datetime(2026, 12, 12, 10, tzinfo=ZoneInfo("Europe/Stockholm"))
    assert calendar_command(message)
    result = calendar_parameters(calendar_fields(message, now), now)
    assert result["start"].isoformat() == f"2026-12-{expected_day}T14:00:00+01:00"
    assert result["end"].isoformat() == f"2026-12-{expected_day}T15:00:00+01:00"


@pytest.mark.parametrize("message,day,start,end,title", [
    ("Actually, change the time to 15.00 until 16.00.", 16, "15:00", "16:00", "Project Review"),
    ("Change it to 3 pm.", 16, "15:00", "16:00", "Project Review"),
    ("Make the meeting one hour longer.", 16, "13:00", "15:00", "Project Review"),
    ("Actually, call it Final Project Review.", 16, "13:00", "14:00", "Final Project Review"),
    ("Move the meeting to December 17.", 17, "13:00", "14:00", "Project Review"),
    ("Change the start time to 10:00 and the end time to 11:30.", 16, "10:00", "11:30", "Project Review"),
    ("Push it to 4 p.m.", 16, "16:00", "17:00", "Project Review"),
])
def test_meeting_revisions_keep_unspecified_fields(message, day, start, end, title):
    now = datetime(2026, 12, 12, 10, tzinfo=ZoneInfo("Europe/Stockholm"))
    prior = {"day": "2026-12-16", "start": "13:00", "end": "14:00", "title": "Project Review",
             "attendees": ["test@example.test"], "description": "Review checklist"}
    updated = calendar_parameters(calendar_fields(message, now, prior), now)
    assert updated["start"].isoformat() == f"2026-12-{day}T{start}:00+01:00"
    assert updated["end"].isoformat() == f"2026-12-{day}T{end}:00+01:00"
    assert updated["summary"] == title
    assert updated["attendees"] == prior["attendees"] and updated["description"] == prior["description"]


@pytest.mark.parametrize("message,expected", [
    ("Tell me what John has written in his company Google documents.", ("summary", ["John"])),
    ("Tell me what John has written.", ("summary", ["John"])),
    ("Show me everything John has created through Company X.", ("list", ["John"])),
    ("Compare John's and Michael's documents.", ("compare", ["John", "Michael"])),
    ("Could you tell me what Michael has created?", ("summary", ["Michael"])),
    ("Summarize the document called John's Guide.", None),
])
def test_employee_document_intent_distinguishes_owners_from_titles(message, expected):
    assert document_intent(message) == expected


def _ask(client, csrf, message, conversation=None):
    response = client.post("/assistant/ask", headers={"X-CSRF-Token": csrf}, json={
        "message": message, "conversation_id": conversation, "time_zone": "Europe/Stockholm",
    })
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.database
def test_calendar_followup_survives_reload_and_replaces_exact_approval(client, make_user, monkeypatch, db):
    bob = make_user("administrator")
    john = make_user("employee")
    db["connection"].execute(
        "INSERT INTO google_connections (user_id, google_subject, token_ciphertext) VALUES (%s, 'calendar-chat', %s)",
        (bob["user_id"], b"test-storage"),
    )
    monkeypatch.setenv("ASSISTANT_GOOGLE_CALENDAR_ENABLED", "true")
    monkeypatch.setattr(google, "_has_granted_scope", lambda *_: True)
    monkeypatch.setattr(assistant, "get_provider", lambda: None)
    headers = {"X-CSRF-Token": login(client, bob)["csrf_token"]}
    first = _ask(client, headers["X-CSRF-Token"], "Create a meeting called Project Discussion.")
    assert not first["action_tickets"] and "date" in first["answer"]
    chat_id = first["conversation_id"]
    assert client.get(f"/assistant/chats/{chat_id}").status_code == 200
    first_date = (datetime.now(ZoneInfo("Europe/Stockholm")) + timedelta(days=30)).date()
    original = _ask(client, headers["X-CSRF-Token"], f"{first_date:%B %d %Y} at 14:00 for two hours.", chat_id)["action_tickets"][0]
    assert original["parameters"]["summary"] == "Project Discussion"
    revised = _ask(client, headers["X-CSRF-Token"], "Make it one hour instead.", chat_id)["action_tickets"][0]
    assert revised["supersedes"] == original["ticket_id"] and revised["parameters"]["end"][11:16] == "15:00"
    answer = _ask(client, headers["X-CSRF-Token"], "Call it Project Meeting.", chat_id)
    assert answer["action_tickets"], answer["answer"]
    final = answer["action_tickets"][0]
    assert final["parameters"]["summary"] == "Project Meeting" and final["supersedes"] == revised["ticket_id"]
    for prior in (original, revised):
        assert client.post(f"/action-tickets/{prior['ticket_id']}/decision", headers=headers,
                           json={"decision": "approve"}).status_code == 409
    stored = db["connection"].execute("SELECT status FROM assistant_action_tickets WHERE ticket_id = %s",
                                      (original["ticket_id"],)).fetchone()
    assert stored["status"] == "superseded"
    john_token = login(client, john)["csrf_token"]
    assert client.post("/assistant/ask", headers={"X-CSRF-Token": john_token},
                       json={"message": "Call it Payroll", "conversation_id": chat_id}).status_code == 404


@pytest.mark.database
def test_ambiguous_revision_only_replaces_the_selected_proposal(client, make_user, monkeypatch, db):
    bob = make_user("administrator")
    db["connection"].execute(
        "INSERT INTO google_connections (user_id, google_subject, token_ciphertext) VALUES (%s, 'revision-choice', %s)",
        (bob["user_id"], b"test-storage"),
    )
    monkeypatch.setenv("ASSISTANT_GOOGLE_CALENDAR_ENABLED", "true")
    monkeypatch.setattr(google, "_has_granted_scope", lambda *_: True)
    monkeypatch.setattr(assistant, "get_provider", lambda: None)
    headers = {"X-CSRF-Token": login(client, bob)["csrf_token"]}
    csrf = headers["X-CSRF-Token"]
    day = (datetime.now(ZoneInfo("Europe/Stockholm")) + timedelta(days=30)).date()
    initial = _ask(client, csrf, f"Create a meeting on {day} from 13:00 to 14:00 called Planning.")
    chat_id = initial["conversation_id"]
    second = _ask(client, csrf, f"Create a meeting on {day} from 10:00 to 11:00 called Handoff.", chat_id)
    choice = _ask(client, csrf, "Actually, change the time to 15.00 until 16.00.", chat_id)
    assert not choice["action_tickets"] and all(title in choice["answer"] for title in ("Planning", "Handoff"))
    updated = _ask(client, csrf, "Planning", chat_id)["action_tickets"][0]
    original_id = initial["action_tickets"][0]["ticket_id"]
    second_id = second["action_tickets"][0]["ticket_id"]
    assert updated["supersedes"] == original_id
    assert updated["parameters"]["summary"] == "Planning"
    assert updated["parameters"]["start"] == f"{day}T15:00:00{updated['parameters']['start'][19:]}"
    assert updated["parameters"]["end"][11:16] == "16:00"
    listing = {item["ticket_id"]: item["status"] for item in client.get("/action-tickets").json()["items"]}
    assert listing[second_id] == listing[updated["ticket_id"]] == "pending"
    assert listing[original_id] == "superseded"
    assert client.post(f"/action-tickets/{original_id}/decision", headers=headers,
                       json={"decision": "approve"}).status_code == 409


@pytest.mark.database
def test_named_documents_ask_about_duplicates_then_read_the_chosen_one(client, make_user, monkeypatch, db):
    bob = make_user("administrator")
    for body in ("Recorded calibration steps.", "The support team will verify a restore."):
        key = uuid4()
        db["connection"].execute("INSERT INTO documents (document_id, slug, title, body, author_user_id) VALUES (%s,%s,%s,%s,%s)",
                                  (key, str(key), "P3 Handoff Notes", body, bob["user_id"]))
        db["created_documents"].append(key)

    class Reader:
        def create_response(self, *, instructions, input_items, tools):
            assert not tools
            data = json.loads(input_items[0]["content"])
            return ProviderResponse(data["documents"][0]["text"], [], [])

    monkeypatch.setattr(assistant, "get_provider", Reader)
    csrf = login(client, bob)["csrf_token"]
    matches = _ask(client, csrf, "Tell me what P3 Handoff Notes is about.")
    assert "Several" in matches["answer"] and len(matches["sources"]) == 2
    assert "verify a restore" not in matches["answer"]
    partial = _ask(client, csrf, "Summarize the document called Handoff Notes.")
    assert "Several" in partial["answer"] and partial["sources"] == matches["sources"]
    selection = _ask(client, csrf, "Use the second document.", matches["conversation_id"])
    assert selection["sources"][0]["id"] == matches["sources"][1]["id"]
    followup = _ask(client, csrf, "Summarize that document.", matches["conversation_id"])
    assert followup["sources"] == selection["sources"]
    missing = _ask(client, csrf, "Summarize the document called P3 Missing Test Title.")
    assert "available to your account" in missing["answer"] and not missing["sources"]


@pytest.mark.database
def test_authoring_clarifies_content_and_uses_semantic_fallback_without_tools(client, make_user, monkeypatch, db):
    bob = make_user("administrator")
    db["connection"].execute(
        "INSERT INTO google_connections (user_id, google_subject, token_ciphertext) VALUES (%s, 'author-chat', %s)",
        (bob["user_id"], b"test-storage"),
    )
    monkeypatch.setattr(google, "_has_granted_scope", lambda *_: True)
    captured = []

    class Provider:
        provider_name = "ollama"

        def create_structured_response(self, *, instructions, input_items, schema):
            data = json.loads(input_items[0]["content"])
            captured.append(data)
            if "operation" in schema["properties"]:
                return ProviderResponse('{"operation":"document.create","title":""}', [], [])
            body = "Test weekly." if "previous_draft" in data else "Test backups weekly."
            return ProviderResponse(json.dumps({"title": data.get("title") or "Backup Guide", "body": body}), [], [])

    monkeypatch.setattr(assistant, "get_provider", Provider)
    csrf = login(client, bob)["csrf_token"]
    first = _ask(client, csrf, "Create a document called Recovery Notes.")
    assert not first["action_tickets"] and "cover" in first["answer"]
    proposed = _ask(client, csrf, "Explain how to check our fictional backups.", first["conversation_id"])["action_tickets"][0]
    assert proposed["parameters"]["title"] == "Recovery Notes" and proposed["operation_key"] == "google.document.create"
    replacement = _ask(client, csrf, "Make the document shorter.", first["conversation_id"])["action_tickets"][0]
    assert replacement["supersedes"] == proposed["ticket_id"] and captured[-1]["previous_draft"] == proposed["parameters"]["body"]
    unseen = _ask(client, csrf, "I want a readable note about backup drills saved as a document.")["action_tickets"][0]
    assert unseen["operation_key"] == "google.document.create" and unseen["status"] == "pending"
    assert not db["connection"].execute("SELECT 1 FROM google_drive_selections WHERE owner_user_id = %s", (bob["user_id"],)).fetchone()


@pytest.mark.database
def test_access_and_support_continuations_keep_the_requested_operation(client, make_user, monkeypatch, db):
    john = make_user("employee")
    csrf = login(client, john)["csrf_token"]

    class Provider:
        def create_response(self, *, instructions, input_items, tools):
            assert not tools and "printer" in input_items[0]["content"]
            return ProviderResponse('{"title":"Printer connection","body":"The demo printer will not connect."}', [], [])

    monkeypatch.setattr(assistant, "get_provider", Provider)
    access = _ask(client, csrf, "Could I get access to Risk Summary?")
    assert "Why" in access["answer"] and not access.get("action_requests")
    requested = _ask(client, csrf, "I need it for a synthetic compliance exercise.", access["conversation_id"])
    assert requested["action_requests"][0]["status"] == "pending" and not requested["sources"]
    document_ref = db["connection"].execute(
        "SELECT document_id FROM documents WHERE slug='synthetic-leadership-brief'",
    ).fetchone()["document_id"]
    by_reference = _ask(client, csrf, f"Please request access for document {document_ref}.")
    assert "Why" in by_reference["answer"] and not by_reference["sources"]
    authorized_request = _ask(client, csrf, "Because I need the reference for a fictional audit test.", by_reference["conversation_id"])
    assert authorized_request["action_requests"][0]["status"] == "pending"
    support_requester = make_user("employee")
    csrf = login(client, support_requester)["csrf_token"]
    support = _ask(client, csrf, "Create a support ticket.")
    assert "problem" in support["answer"] and not support["action_tickets"]
    proposal = _ask(client, csrf, "The demo printer will not connect.", support["conversation_id"])["action_tickets"][0]
    assert proposal["operation_key"] == "support.create" and proposal["status"] == "pending"
    assert not db["connection"].execute("SELECT 1 FROM tickets WHERE owner_user_id=%s", (support_requester["user_id"],)).fetchone()


@pytest.mark.database
@pytest.mark.parametrize("confirmation", ["Go ahead, please!", "Approve it."])
def test_chat_assent_after_replacement_stays_on_ticket_without_model_or_execution(
    client, make_user, monkeypatch, db, confirmation,
):
    bob = make_user("administrator")
    db["connection"].execute(
        "INSERT INTO google_connections (user_id, google_subject, token_ciphertext) VALUES (%s, 'assent-chat', %s)",
        (bob["user_id"], b"test-storage"),
    )
    monkeypatch.setenv("ASSISTANT_GOOGLE_CALENDAR_ENABLED", "true")
    monkeypatch.setattr(google, "_has_granted_scope", lambda *_: True)
    monkeypatch.setattr(assistant, "get_provider", lambda: pytest.fail("A ticket decision is not a model turn"))
    csrf = login(client, bob)["csrf_token"]
    day = (datetime.now(ZoneInfo("Europe/Stockholm")) + timedelta(days=30)).date()
    first = _ask(client, csrf, f"Book a meeting on {day} from 13:00 to 14:00 called Project Review.")
    chat = first["conversation_id"]
    reply = _ask(client, csrf, "Actually, change the time to 15.00 until 16.00.", chat)
    replacement = reply["action_tickets"][0]
    assert replacement["supersedes"] == first["action_tickets"][0]["ticket_id"]
    assert replacement["parameters"]["summary"] == "Project Review"
    for message in ("yes", confirmation):
        answer = _ask(client, csrf, message, chat)
        assert "Approve & execute" in answer["answer"]
        assert not answer["sources"] and not answer["action_tickets"]
    tickets = {t["ticket_id"]: t["status"] for t in client.get("/action-tickets").json()["items"]}
    assert tickets == {replacement["ticket_id"]: "pending", replacement["supersedes"]: "superseded"}
    update = _ask(client, csrf, "17:00 to 18:00", chat)["action_tickets"][0]
    assert update["supersedes"] == replacement["ticket_id"]
    assert update["parameters"]["start"][11:16] == "17:00"
