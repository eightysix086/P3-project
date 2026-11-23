"""Unit coverage for selected-Doc retrieval and calendar draft validation."""

from datetime import datetime, timedelta, timezone
from uuid import uuid4

from app import assistant, google
from app.assistant_provider import FunctionCall
from app.policy import DOCUMENT_READ_ROLE


def test_selected_doc_retrieval_resolves_an_explicit_title(monkeypatch):
    user_id = uuid4()
    user = {"user_id_value": user_id, "permissions": [DOCUMENT_READ_ROLE]}
    selected = [
        {"file_id": "leadership-file", "title": "Leadership Brief"},
        {"file_id": "connection-check-file", "title": "P3 Google Docs Connection Check"},
    ]
    calls = []
    monkeypatch.setattr(google, "require_permission", lambda *_args: None)
    monkeypatch.setattr(google, "list_selected_google_docs_for_user", lambda _user: {"items": selected})

    def read(_user_id, file_id):
        calls.append(file_id)
        return {
            "file_id": file_id,
            "title": "P3 Google Docs Connection Check",
            "source_url": "https://docs.google.com/document/d/connection-check-file/edit",
            "body": "The Google Docs connection is server-side. Selected documents are read only. " * 80,
        }

    monkeypatch.setattr(google, "_read_selected_google_doc", read)
    result = google.search_selected_google_docs_for_user(
        user, "Can you summarise the document P3 Google Docs Connection Check?"
    )

    assert calls == ["connection-check-file"]
    assert result["result_count"] == 1
    assert result["items"][0]["title"] == "P3 Google Docs Connection Check"
    assert "server-side" in result["items"][0]["excerpt"]
    assert len(result["items"][0]["excerpt"]) <= google.MAX_ASSISTANT_DOC_SEARCH_EXCERPT * 2


def test_google_doc_question_is_retrieved_before_local_synthesis(monkeypatch):
    user = {"user_id_value": uuid4(), "permissions": [DOCUMENT_READ_ROLE]}
    retrieved = {
        "items": [{"title": "Connection Check", "excerpt": "Tokens stay on the server."}],
        "result_count": 1,
    }
    source = {
        "type": "google_document",
        "id": "selected-file",
        "label": "Connection Check",
        "url": "https://docs.google.com/document/d/selected-file/edit",
    }
    calls = []

    class Provider:
        model = "mock"
        provider_name = "mock"

        def create_response(self, *, instructions, input_items, tools):
            calls.append({"instructions": instructions, "input": input_items, "tools": tools})
            from app.assistant_provider import ProviderResponse

            return ProviderResponse("The document says tokens stay on the server.", [], [])

    monkeypatch.setenv("ASSISTANT_GOOGLE_DOCS_ENABLED", "true")
    monkeypatch.setattr(assistant, "google_connection_available", lambda _user_id: True)
    monkeypatch.setattr(assistant, "_execute_tool", lambda *_args: (retrieved, [source]))

    answer, sources, count, requests, drafts = assistant.run_assistant_turn(
        object(),
        user,
        "Can you summarize the Google Docs Connection Check document?",
        Provider(),
    )

    assert "tokens stay on the server" in answer
    assert count == 1
    assert sources == [source]
    assert requests == []
    assert drafts == []
    assert calls[0]["tools"] == []
    assert "Tokens stay on the server." in calls[0]["input"][0]["content"]


def test_calendar_draft_validation_requires_timezone_and_only_allows_explicit_emails():
    start = datetime.now(timezone.utc) + timedelta(hours=1)
    end = start + timedelta(minutes=30)
    call = FunctionCall(
        call_id="draft-1",
        name="draft_google_calendar_event",
        arguments=(
            '{"summary":"Project review","start":"'
            + start.isoformat()
            + '","end":"'
            + end.isoformat()
            + '","description":"Review delivery","attendees":["ceo@example.com"]}'
        ),
    )

    arguments, target_id = assistant._parse_arguments(call)
    assert target_id is None
    assert arguments["summary"] == "Project review"
    assert arguments["attendees"] == ["ceo@example.com"]

    malformed = FunctionCall(
        call_id="draft-2",
        name="draft_google_calendar_event",
        arguments=call.arguments.replace('"start":"', '"start":"').replace(
            start.isoformat(), start.replace(tzinfo=None).isoformat()
        ),
    )
    try:
        assistant._parse_arguments(malformed)
    except ValueError:
        pass
    else:
        raise AssertionError("A calendar draft without a timezone must be rejected")
