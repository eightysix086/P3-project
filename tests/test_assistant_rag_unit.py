"""Unit coverage for selected-Doc retrieval and calendar draft validation."""

from datetime import datetime, timedelta, timezone
from uuid import uuid4

from app import assistant, google
from app.assistant_provider import FunctionCall
from app.policy import DOCUMENT_READ_ROLE


def test_plural_meetings_question_offers_calendar_read_tool(monkeypatch):
    user = {"user_id_value": uuid4(), "permissions": [DOCUMENT_READ_ROLE]}
    monkeypatch.setenv("ASSISTANT_GOOGLE_CALENDAR_ENABLED", "true")
    monkeypatch.setattr(assistant, "google_connection_available", lambda _user_id: True)

    tools = assistant._tools_for_message("Do I have any meetings coming up?", user)

    names = {tool["name"] for tool in tools}
    assert "read_google_calendar_events" in names
    assert "draft_google_calendar_event" in names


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


def test_selected_doc_retrieval_recognizes_exact_title_without_google_keywords(monkeypatch):
    user_id = uuid4()
    user = {"user_id_value": user_id, "permissions": [DOCUMENT_READ_ROLE]}
    selected = [{"file_id": "test-file", "title": "Test fra Yousef"}]
    calls = []
    monkeypatch.setattr(google, "require_permission", lambda *_args: None)
    monkeypatch.setattr(
        google, "list_selected_google_docs_for_user", lambda _user: {"items": selected}
    )

    def read(_user_id, file_id):
        calls.append(file_id)
        return {
            "file_id": file_id,
            "title": "Test fra Yousef",
            "source_url": "https://docs.google.com/document/d/test-file/edit",
            "body": "This synthetic test document contains the project test phrase. " * 30,
        }

    monkeypatch.setattr(google, "_read_selected_google_doc", read)
    result = google.search_selected_google_docs_for_user(
        user, "What is the content of 'Test fra Yousef'?"
    )

    assert calls == ["test-file"]
    assert result["result_count"] == 1
    assert "synthetic test document" in result["items"][0]["excerpt"]


def test_followup_search_is_limited_to_revalidated_context_documents(monkeypatch):
    user = {"user_id_value": uuid4(), "permissions": [DOCUMENT_READ_ROLE]}
    selected = [
        {"file_id": "test-doc", "title": "Test fra Yousef"},
        {"file_id": "another-doc", "title": "Private unrelated document"},
    ]
    read_ids = []
    monkeypatch.setattr(google, "require_permission", lambda *_args: None)
    monkeypatch.setattr(
        google, "list_selected_google_docs_for_user", lambda _user: {"items": selected}
    )

    def read(_user_id, file_id):
        read_ids.append(file_id)
        body = (
            "Jeg elsker æbler.\nJeg hader bananer."
            if file_id == "test-doc"
            else "Unrelated private marker."
        )
        return {
            "file_id": file_id,
            "title": next(item["title"] for item in selected if item["file_id"] == file_id),
            "source_url": f"https://docs.google.com/document/d/{file_id}/edit",
            "body": body,
        }

    monkeypatch.setattr(google, "_read_selected_google_doc", read)
    result = google.search_selected_google_docs_for_user(
        user,
        "Hvad hader Yousef?",
        selected_file_ids={"test-doc", "not-currently-selected"},
    )

    assert read_ids == ["test-doc"]
    assert result["result_count"] == 1
    assert "Jeg hader bananer" in result["items"][0]["excerpt"]
    assert "Unrelated private marker" not in str(result)


def test_context_followup_falls_back_to_bounded_excerpt_for_cross_language_query(monkeypatch):
    user = {"user_id_value": uuid4(), "permissions": [DOCUMENT_READ_ROLE]}
    selected = [{"file_id": "test-doc", "title": "Test fra Yousef"}]
    read_ids = []
    monkeypatch.setattr(google, "require_permission", lambda *_args: None)
    monkeypatch.setattr(
        google, "list_selected_google_docs_for_user", lambda _user: {"items": selected}
    )

    def read(_user_id, file_id):
        read_ids.append(file_id)
        return {
            "file_id": file_id,
            "title": "Test fra Yousef",
            "source_url": "https://docs.google.com/document/d/test-doc/edit",
            "body": "Jeg elsker æbler.\nJeg hader bananer.",
        }

    monkeypatch.setattr(google, "_read_selected_google_doc", read)
    result = google.search_selected_google_docs_for_user(
        user,
        "What does Yousef hate?",
        selected_file_ids={"test-doc"},
    )

    assert read_ids == ["test-doc"]
    assert result["result_count"] == 1
    assert "Jeg hader bananer" in result["items"][0]["excerpt"]


def test_assistant_retrieves_the_prior_google_source_for_a_followup(monkeypatch):
    user = {"user_id_value": uuid4(), "permissions": [DOCUMENT_READ_ROLE]}
    retrieved = {
        "items": [{"title": "Test fra Yousef", "excerpt": "Jeg hader bananer."}],
        "result_count": 1,
    }
    source = {
        "type": "google_document",
        "id": "test-doc",
        "label": "Test fra Yousef",
        "url": "https://docs.google.com/document/d/test-doc/edit",
    }
    executed = []

    class Provider:
        model = "mock"
        provider_name = "mock"

        def create_response(self, *, instructions, input_items, tools):
            from app.assistant_provider import ProviderResponse

            assert "Jeg hader bananer." in input_items[0]["content"]
            return ProviderResponse("Yousef hader bananer.", [], [])

    monkeypatch.setenv("ASSISTANT_GOOGLE_DOCS_ENABLED", "true")
    monkeypatch.setattr(assistant, "google_connection_available", lambda _user_id: True)
    monkeypatch.setattr(
        assistant,
        "list_selected_google_docs_for_user",
        lambda _user: {"items": [{"file_id": "test-doc", "title": "Test fra Yousef"}]},
    )

    def execute(_request, _user, _call, _arguments, _target_id, *, selected_google_doc_ids=None):
        executed.append(selected_google_doc_ids)
        return retrieved, [source]

    monkeypatch.setattr(assistant, "_execute_tool", execute)
    answer, sources, count, requests, drafts = assistant.run_assistant_turn(
        object(),
        user,
        "Hvad hader Yousef?",
        Provider(),
        context_google_doc_ids=["test-doc"],
    )

    assert answer == "Yousef hader bananer."
    assert sources == [source]
    assert count == 1
    assert requests == []
    assert drafts == []
    assert executed == [{"test-doc"}]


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
    monkeypatch.setattr(
        assistant,
        "_execute_tool",
        lambda *_args, **_kwargs: (retrieved, [source]),
    )
    monkeypatch.setattr(
        assistant,
        "list_selected_google_docs_for_user",
        lambda _user: {"items": [{"file_id": "selected-file", "title": "Test fra Yousef"}]},
    )

    answer, sources, count, requests, drafts = assistant.run_assistant_turn(
        object(),
        user,
        "What is in 'Test fra Yousef'?",
        Provider(),
    )

    assert "tokens stay on the server" in answer
    assert count == 1
    assert sources == [source]
    assert requests == []
    assert drafts == []
    assert calls[0]["tools"] == []
    assert "Tokens stay on the server." in calls[0]["input"][0]["content"]


def test_calendar_question_prefetches_events_without_model_tool_call(monkeypatch):
    user = {"user_id_value": uuid4(), "permissions": [DOCUMENT_READ_ROLE]}
    event = {
        "summary": "Synthetic project meeting",
        "start": "2026-12-05T10:00:00+01:00",
        "end": "2026-12-05T10:30:00+01:00",
        "all_day": False,
    }
    source = {
        "type": "calendar",
        "id": "range-start/range-end",
        "label": "Google Calendar, range-start to range-end",
    }
    calls = []

    class Provider:
        model = "mock"
        provider_name = "mock"

        def create_response(self, *, instructions, input_items, tools):
            calls.append({"input": input_items, "tools": tools})
            from app.assistant_provider import ProviderResponse

            return ProviderResponse("You have a synthetic project meeting on December 5.", [], [])

    monkeypatch.setenv("ASSISTANT_GOOGLE_CALENDAR_ENABLED", "true")
    monkeypatch.setattr(assistant, "google_connection_available", lambda _user_id: True)
    monkeypatch.setattr(
        assistant,
        "_execute_tool",
        lambda _request, _user, call, arguments, _target_id: (
            calls.append({"call": call.name, "arguments": arguments})
            or ({"items": [event], "result_count": 1}, [source])
        ),
    )

    answer, sources, count, requests, drafts = assistant.run_assistant_turn(
        object(), user, "Do I have any meetings coming up?", Provider()
    )

    assert "synthetic project meeting" in answer
    assert calls[0]["call"] == "read_google_calendar_events"
    start = calls[0]["arguments"]["time_min"]
    end = calls[0]["arguments"]["time_max"]
    assert end - start == timedelta(days=30)
    assert "Synthetic project meeting" in calls[1]["input"][0]["content"]
    tool_names = {tool["name"] for tool in calls[1]["tools"]}
    assert "read_google_calendar_events" not in tool_names
    assert "draft_google_calendar_event" in tool_names
    assert sources == [source]
    assert count == 1
    assert requests == []
    assert drafts == []


def test_calendar_question_with_no_events_returns_bounded_empty_result(monkeypatch):
    user = {"user_id_value": uuid4(), "permissions": [DOCUMENT_READ_ROLE]}
    source = {"type": "calendar", "id": "range-start/range-end", "label": "Google Calendar"}

    class Provider:
        model = "mock"
        provider_name = "mock"

        def create_response(self, **_kwargs):
            raise AssertionError("No model call is needed when there are no events")

    monkeypatch.setenv("ASSISTANT_GOOGLE_CALENDAR_ENABLED", "true")
    monkeypatch.setattr(assistant, "google_connection_available", lambda _user_id: True)
    monkeypatch.setattr(
        assistant,
        "_execute_tool",
        lambda *_args, **_kwargs: ({"items": [], "result_count": 0}, [source]),
    )

    answer, sources, count, requests, drafts = assistant.run_assistant_turn(
        object(), user, "Do I have meetings coming up?", Provider()
    )

    assert answer.startswith("I found no events on your primary Google Calendar")
    assert sources == [source]
    assert count == 0
    assert requests == []
    assert drafts == []


def test_scheduling_request_keeps_user_confirmed_calendar_draft_tool(monkeypatch):
    user = {"user_id_value": uuid4(), "permissions": [DOCUMENT_READ_ROLE]}
    start = datetime.now().astimezone() + timedelta(days=2)
    end = start + timedelta(minutes=30)
    draft_call = FunctionCall(
        call_id="calendar-draft",
        name="draft_google_calendar_event",
        arguments=(
            '{"summary":"Synthetic review","start":"'
            + start.isoformat()
            + '","end":"'
            + end.isoformat()
            + '","description":"Project check-in","attendees":[]}'
        ),
    )
    source = {"type": "calendar", "id": "range-start/range-end", "label": "Google Calendar"}
    calls = []

    class Provider:
        model = "mock"
        provider_name = "mock"

        def create_response(self, *, instructions, input_items, tools):
            calls.append({"input": input_items, "tools": tools})
            from app.assistant_provider import ProviderResponse

            assert "Synthetic existing event" in input_items[0]["content"]
            return ProviderResponse("", [draft_call], [])

    def execute(_request, _user, call, arguments, _target_id):
        if call.name == "read_google_calendar_events":
            return (
                {
                    "items": [{"summary": "Synthetic existing event", "start": start.isoformat()}],
                    "result_count": 1,
                },
                [source],
            )
        assert call.name == "draft_google_calendar_event"
        return (
            {
                "draft": {
                    "summary": arguments["summary"],
                    "start": arguments["start"].isoformat(),
                    "end": arguments["end"].isoformat(),
                },
                "result_count": 0,
            },
            [],
        )

    monkeypatch.setenv("ASSISTANT_GOOGLE_CALENDAR_ENABLED", "true")
    monkeypatch.setattr(assistant, "google_connection_available", lambda _user_id: True)
    monkeypatch.setattr(assistant, "_execute_tool", execute)

    answer, sources, count, requests, drafts = assistant.run_assistant_turn(
        object(), user, "Schedule a synthetic review meeting", Provider()
    )

    assert "will not" in answer
    assert "draft_google_calendar_event" in {tool["name"] for tool in calls[0]["tools"]}
    assert sources == [source]
    assert count == 1
    assert requests == []
    assert drafts[0]["summary"] == "Synthetic review"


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
