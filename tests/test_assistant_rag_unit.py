# These cases isolate pieces of retrieval-augmented generation. A substitute tool or provider returns
# predictable data so the test can verify how the assistant selects evidence and constructs a result.

"""Unit coverage for selected-Doc retrieval and calendar draft validation."""

# Bring in datetime, timedelta, timezone for working with dates and times.
from datetime import datetime, timedelta, timezone
# Bring in a random unique ID for working with unique IDs.
from uuid import uuid4
# Make zone info available in this file.
from zoneinfo import ZoneInfo

# Make assistant, Google available in this file.
from app import assistant, google
# Use function call from the project’s assistant provider file.
from app.assistant_provider import FunctionCall
# Use document read role from the project’s policy file.
from app.policy import DOCUMENT_READ_ROLE


# Check that ordinary meeting request uses named date and local time.
def test_ordinary_meeting_request_uses_named_date_and_local_time():
    # Save “can you create a meeting for me on 7 December at 15 - 16” as message.
    message = "can you create a meeting for me on 7 December at 15 - 16"
    # Fail this check unless ticket draft using message on assistant is no value.
    assert assistant._ticket_draft(message) is None
    # Save match using message on schedule request from assistant as scheduling.
    scheduling = assistant._SCHEDULE_REQUEST.match(message)
    # Save search using message, end on scheduling on event window from assistant as window.
    window = assistant._EVENT_WINDOW.search(message, scheduling.end())
    # Save event window using window, a date and time using 2026, 12, 6 on assistant as start and end.
    start, end = assistant._event_window(window, datetime(2026, 12, 6, tzinfo=ZoneInfo("Europe/Stockholm")))
    # Fail this check unless isoformat on start equals “2026-12-07T15:00:00+01:00”.
    assert start.isoformat() == "2026-12-07T15:00:00+01:00"
    # Fail this check unless isoformat on end equals “2026-12-07T16:00:00+01:00”.
    assert end.isoformat() == "2026-12-07T16:00:00+01:00"


# Check that legacy meeting chat recovers the date and title after drive replies.
def test_legacy_meeting_chat_recovers_the_date_and_title_after_drive_replies():
    # Save a list of 6 items as history.
    history = [
        # Use a record with “role”, “content” in the operation started above.
        {"role": "user", "content": "7th December at 15 o'clock to 16 clock"},
        # Use a record with “role”, “content” in the operation started above.
        {"role": "assistant", "content": "Could you also tell me what you'd like to name this meeting?"},
        # Use a record with “role”, “content” in the operation started above.
        {"role": "user", "content": "test123"},
        # Use a record with “role”, “content” in the operation started above.
        {"role": "assistant", "content": "I cannot create a calendar event from the retrieved documents."},
        # Use a record with “role”, “content” in the operation started above.
        {"role": "user", "content": "open it and make the meeting for me"},
        # Use a record with “role”, “content” in the operation started above.
        {"role": "assistant", "content": "Would you like me to create a draft?"},
    ]
    # Save calendar follow up using history, “yes” on assistant as window and title.
    window, title = assistant._calendar_follow_up(history, "yes")
    # Save event window using window, a date and time using 2026, 12, 6 on assistant as start and end.
    start, end = assistant._event_window(window, datetime(2026, 12, 6, tzinfo=ZoneInfo("Europe/Stockholm")))
    # Fail this check unless title equals “test123”.
    assert title == "test123"
    # Fail this check unless isoformat on start equals “2026-12-07T15:00:00+01:00”.
    assert start.isoformat() == "2026-12-07T15:00:00+01:00"
    # Fail this check unless isoformat on end equals “2026-12-07T16:00:00+01:00”.
    assert end.isoformat() == "2026-12-07T16:00:00+01:00"
    # Fail this check unless calendar follow up using history, “Summarize my Google Doc” on assistant is no value.
    assert assistant._calendar_follow_up(history, "Summarize my Google Doc") is None


# Check that plural meetings question offers calendar read tool.
def test_plural_meetings_question_offers_calendar_read_tool(monkeypatch):
    # Save a record with “user_id_value”, “permissions” as user.
    user = {"user_id_value": uuid4(), "permissions": [DOCUMENT_READ_ROLE]}
    # Run setenv using “ASSISTANT_GOOGLE_CALENDAR_ENABLED”.
    monkeypatch.setenv("ASSISTANT_GOOGLE_CALENDAR_ENABLED", "true")
    # Run setattr using assistant.
    monkeypatch.setattr(assistant, "google_connection_available", lambda _user_id: True)

    # Save tools for message using “Do I have any meetings coming up?”, user on assistant as tools.
    tools = assistant._tools_for_message("Do I have any meetings coming up?", user)

    # Save “name” in tool for each tool in tools as names.
    names = {tool["name"] for tool in tools}
    # Fail this check unless “read_google_calendar_events” appears in names.
    assert "read_google_calendar_events" in names
    # Fail this check unless “draft_google_calendar_event” appears in names.
    assert "draft_google_calendar_event" in names


# Check that selected doc retrieval resolves an explicit title.
def test_selected_doc_retrieval_resolves_an_explicit_title(monkeypatch):
    # Save a random unique ID as user ID.
    user_id = uuid4()
    # Save a record with “user_id_value”, “permissions” as user.
    user = {"user_id_value": user_id, "permissions": [DOCUMENT_READ_ROLE]}
    # Save a record with “file_id”, “title” and a record with “file_id”, “title” as selected.
    selected = [
        # Use a record with “file_id”, “title” in the operation started above.
        {"file_id": "leadership-file", "title": "Leadership Brief"},
        # Use a record with “file_id”, “title” in the operation started above.
        {"file_id": "connection-check-file", "title": "P3 Google Docs Connection Check"},
    ]
    # Start a list named calls.
    calls = []
    # Run setattr using Google.
    monkeypatch.setattr(google, "require_permission", lambda *_args: None)
    # Run setattr using Google.
    monkeypatch.setattr(google, "list_selected_google_docs_for_user", lambda _user: {"items": selected})

    # Read.
    def read(_user_id, file_id):
        # Append file ID to calls.
        calls.append(file_id)
        # Return a record with “file_id”, “title”, “source_url”, “body” to the caller.
        return {
            # Put file ID in the “file_id” field.
            "file_id": file_id,
            # Put “P3 Google Docs Connection Check” in the “title” field.
            "title": "P3 Google Docs Connection Check",
            # Put “https://docs.google.com/document/d/connection-check-file/edit” in the “source_url” field.
            "source_url": "https://docs.google.com/document/d/connection-check-file/edit",
            # Put “The Google Docs connection is server-side. Selected documents are re…” times 80 in the “body” field.
            "body": "The Google Docs connection is server-side. Selected documents are read only. " * 80,
        }

    # Run setattr using Google.
    monkeypatch.setattr(google, "_read_selected_google_doc", read)
    # Save search selected Google docs for user using user, “Can you summarise the document P3 Google Docs Connection Check?” on Google as result.
    result = google.search_selected_google_docs_for_user(
        # Use user in the operation started above.
        user, "Can you summarise the document P3 Google Docs Connection Check?"
    )

    # Fail this check unless calls equals “connection-check-file”.
    assert calls == ["connection-check-file"]
    # Fail this check unless “result_count” in result equals 1.
    assert result["result_count"] == 1
    # Fail this check unless “title” in item at position 0 in “items” in result (counting from zero) equals “P3 Google Docs Connection Check”.
    assert result["items"][0]["title"] == "P3 Google Docs Connection Check"
    # Fail this check unless “server-side” appears in “excerpt” in item at position 0 in “items” in result (counting from zero).
    assert "server-side" in result["items"][0]["excerpt"]
    # Fail this check unless the length of “excerpt” in item at position 0 in “items” in result (counting from zero) is at most max assistant doc search excerpt from Google times 2.
    assert len(result["items"][0]["excerpt"]) <= google.MAX_ASSISTANT_DOC_SEARCH_EXCERPT * 2


# Check that selected doc retrieval recognizes exact title without Google keywords.
def test_selected_doc_retrieval_recognizes_exact_title_without_google_keywords(monkeypatch):
    # Save a random unique ID as user ID.
    user_id = uuid4()
    # Save a record with “user_id_value”, “permissions” as user.
    user = {"user_id_value": user_id, "permissions": [DOCUMENT_READ_ROLE]}
    # Save a record with “file_id”, “title” as selected.
    selected = [{"file_id": "test-file", "title": "Test fra Yousef"}]
    # Start a list named calls.
    calls = []
    # Run setattr using Google.
    monkeypatch.setattr(google, "require_permission", lambda *_args: None)
    # Run setattr.
    monkeypatch.setattr(
        # Accept user.
        google, "list_selected_google_docs_for_user", lambda _user: {"items": selected}
    )

    # Read.
    def read(_user_id, file_id):
        # Append file ID to calls.
        calls.append(file_id)
        # Return a record with “file_id”, “title”, “source_url”, “body” to the caller.
        return {
            # Put file ID in the “file_id” field.
            "file_id": file_id,
            # Put “Test fra Yousef” in the “title” field.
            "title": "Test fra Yousef",
            # Put “https://docs.google.com/document/d/test-file/edit” in the “source_url” field.
            "source_url": "https://docs.google.com/document/d/test-file/edit",
            # Put “This synthetic test document contains the project test phrase.” times 30 in the “body” field.
            "body": "This synthetic test document contains the project test phrase. " * 30,
        }

    # Run setattr using Google.
    monkeypatch.setattr(google, "_read_selected_google_doc", read)
    # Save search selected Google docs for user using user, “What is the content of 'Test fra Yousef'?” on Google as result.
    result = google.search_selected_google_docs_for_user(
        # Use user in the operation started above.
        user, "What is the content of 'Test fra Yousef'?"
    )

    # Fail this check unless calls equals “test-file”.
    assert calls == ["test-file"]
    # Fail this check unless “result_count” in result equals 1.
    assert result["result_count"] == 1
    # Fail this check unless “synthetic test document” appears in “excerpt” in item at position 0 in “items” in result (counting from zero).
    assert "synthetic test document" in result["items"][0]["excerpt"]


# Check that followup search is limited to revalidated context documents.
def test_followup_search_is_limited_to_revalidated_context_documents(monkeypatch):
    # Save a record with “user_id_value”, “permissions” as user.
    user = {"user_id_value": uuid4(), "permissions": [DOCUMENT_READ_ROLE]}
    # Save a record with “file_id”, “title” and a record with “file_id”, “title” as selected.
    selected = [
        # Use a record with “file_id”, “title” in the operation started above.
        {"file_id": "test-doc", "title": "Test fra Yousef"},
        # Use a record with “file_id”, “title” in the operation started above.
        {"file_id": "another-doc", "title": "Private unrelated document"},
    ]
    # Start a list named read IDs.
    read_ids = []
    # Run setattr using Google.
    monkeypatch.setattr(google, "require_permission", lambda *_args: None)
    # Run setattr.
    monkeypatch.setattr(
        # Accept user.
        google, "list_selected_google_docs_for_user", lambda _user: {"items": selected}
    )

    # Read.
    def read(_user_id, file_id):
        # Append file ID to read IDs.
        read_ids.append(file_id)
        # Save the multiline text below when file ID equals “test-doc”, otherwise “Unrelated private marker.” as body.
        body = (
            # Use the multiline text below when file ID equals “test-doc”, otherwise “Unrelated private marker.” in the operation started above.
            "Jeg elsker æbler.\nJeg hader bananer."
            # Include this condition in the check above.
            if file_id == "test-doc"
            # Use “Unrelated private marker.” in the operation started above.
            else "Unrelated private marker."
        )
        # Return a record with “file_id”, “title”, “source_url”, “body” to the caller.
        return {
            # Put file ID in the “file_id” field.
            "file_id": file_id,
            # Put next using “title” in item for each item in selected where “file_id” in item equals file ID in the “title” field.
            "title": next(item["title"] for item in selected if item["file_id"] == file_id),
            # Put text combining “https://docs.google.com/document/d/” with file ID in the “source_url” field.
            "source_url": f"https://docs.google.com/document/d/{file_id}/edit",
            # Put body in the “body” field.
            "body": body,
        }

    # Run setattr using Google.
    monkeypatch.setattr(google, "_read_selected_google_doc", read)
    # Save search selected Google docs for user using user, “Hvad hader Yousef?” on Google as result.
    result = google.search_selected_google_docs_for_user(
        # Use user in the operation started above.
        user,
        # Use “Hvad hader Yousef?” in the operation started above.
        "Hvad hader Yousef?",
        # Give this call “test-doc” and “not-currently-selected” for selected file IDs.
        selected_file_ids={"test-doc", "not-currently-selected"},
    )

    # Fail this check unless read IDs equals “test-doc”.
    assert read_ids == ["test-doc"]
    # Fail this check unless “result_count” in result equals 1.
    assert result["result_count"] == 1
    # Fail this check unless “Jeg hader bananer” appears in “excerpt” in item at position 0 in “items” in result (counting from zero).
    assert "Jeg hader bananer" in result["items"][0]["excerpt"]
    # Fail this check unless “Unrelated private marker” is missing from result as text.
    assert "Unrelated private marker" not in str(result)


# Check that context followup falls back to bounded excerpt for cross language query.
def test_context_followup_falls_back_to_bounded_excerpt_for_cross_language_query(monkeypatch):
    # Save a record with “user_id_value”, “permissions” as user.
    user = {"user_id_value": uuid4(), "permissions": [DOCUMENT_READ_ROLE]}
    # Save a record with “file_id”, “title” as selected.
    selected = [{"file_id": "test-doc", "title": "Test fra Yousef"}]
    # Start a list named read IDs.
    read_ids = []
    # Run setattr using Google.
    monkeypatch.setattr(google, "require_permission", lambda *_args: None)
    # Run setattr.
    monkeypatch.setattr(
        # Accept user.
        google, "list_selected_google_docs_for_user", lambda _user: {"items": selected}
    )

    # Read.
    def read(_user_id, file_id):
        # Append file ID to read IDs.
        read_ids.append(file_id)
        # Return a record with “file_id”, “title”, “source_url”, “body” to the caller.
        return {
            # Put file ID in the “file_id” field.
            "file_id": file_id,
            # Put “Test fra Yousef” in the “title” field.
            "title": "Test fra Yousef",
            # Put “https://docs.google.com/document/d/test-doc/edit” in the “source_url” field.
            "source_url": "https://docs.google.com/document/d/test-doc/edit",
            # Put the multiline text below in the “body” field.
            "body": "Jeg elsker æbler.\nJeg hader bananer.",
        }

    # Run setattr using Google.
    monkeypatch.setattr(google, "_read_selected_google_doc", read)
    # Save search selected Google docs for user using user, “What does Yousef hate?” on Google as result.
    result = google.search_selected_google_docs_for_user(
        # Use user in the operation started above.
        user,
        # Use “What does Yousef hate?” in the operation started above.
        "What does Yousef hate?",
        # Give this call “test-doc” for selected file IDs.
        selected_file_ids={"test-doc"},
    )

    # Fail this check unless read IDs equals “test-doc”.
    assert read_ids == ["test-doc"]
    # Fail this check unless “result_count” in result equals 1.
    assert result["result_count"] == 1
    # Fail this check unless “Jeg hader bananer” appears in “excerpt” in item at position 0 in “items” in result (counting from zero).
    assert "Jeg hader bananer" in result["items"][0]["excerpt"]


# Check that assistant retrieves the prior Google source for a followup.
def test_assistant_retrieves_the_prior_google_source_for_a_followup(monkeypatch):
    # Save a record with “user_id_value”, “permissions” as user.
    user = {"user_id_value": uuid4(), "permissions": [DOCUMENT_READ_ROLE]}
    # Save a record with “items”, “result_count” as retrieved.
    retrieved = {
        # Put a record with “title”, “excerpt” in the “items” field.
        "items": [{"title": "Test fra Yousef", "excerpt": "Jeg hader bananer."}],
        # Put 1 in the “result_count” field.
        "result_count": 1,
    }
    # Save a record with “type”, “id”, “label”, “url” as source.
    source = {
        # Put “google_document” in the “type” field.
        "type": "google_document",
        # Put “test-doc” in the “id” field.
        "id": "test-doc",
        # Put “Test fra Yousef” in the “label” field.
        "label": "Test fra Yousef",
        # Put “https://docs.google.com/document/d/test-doc/edit” in the “url” field.
        "url": "https://docs.google.com/document/d/test-doc/edit",
    }
    # Start a list named executed.
    executed = []

    # Define the fields and behavior for provider.
    class Provider:
        # Save “mock” as model.
        model = "mock"
        # Save “mock” as provider name.
        provider_name = "mock"

        # Create response.
        def create_response(self, *, instructions, input_items, tools):
            # Use provider response from the project’s assistant provider file.
            from app.assistant_provider import ProviderResponse

            # Fail this check unless “Jeg hader bananer.” appears in “content” in item at position 0 in input items (counting from zero).
            assert "Jeg hader bananer." in input_items[0]["content"]
            # Return provider response using “Yousef hader bananer.”, an empty list, an empty list to the caller.
            return ProviderResponse("Yousef hader bananer.", [], [])

    # Run setenv using “ASSISTANT_GOOGLE_DOCS_ENABLED”.
    monkeypatch.setenv("ASSISTANT_GOOGLE_DOCS_ENABLED", "true")
    # Run setattr using assistant.
    monkeypatch.setattr(assistant, "google_connection_available", lambda _user_id: True)
    # Run setattr.
    monkeypatch.setattr(
        # Use assistant in the operation started above.
        assistant,
        # Use “list_selected_google_docs_for_user” in the operation started above.
        "list_selected_google_docs_for_user",
        # Accept user.
        lambda _user: {"items": [{"file_id": "test-doc", "title": "Test fra Yousef"}]},
    )

    # Work with execute.
    def execute(_request, _user, _call, _arguments, _target_id, *, selected_google_doc_ids=None):
        # Append selected Google doc IDs to executed.
        executed.append(selected_google_doc_ids)
        # Return retrieved and source to the caller.
        return retrieved, [source]

    # Run setattr using assistant.
    monkeypatch.setattr(assistant, "_execute_tool", execute)
    # Save run assistant turn using object, user, “Hvad hader Yousef?” on assistant as a group of 5 items.
    answer, sources, count, requests, drafts = assistant.run_assistant_turn(
        # Use object in the operation started above.
        object(),
        # Use user in the operation started above.
        user,
        # Use “Hvad hader Yousef?” in the operation started above.
        "Hvad hader Yousef?",
        # Use provider in the operation started above.
        Provider(),
        # Give this call “test-doc” for context Google doc IDs.
        context_google_doc_ids=["test-doc"],
    )

    # Fail this check unless answer equals “Yousef hader bananer.”.
    assert answer == "Yousef hader bananer."
    # Fail this check unless sources equals source.
    assert sources == [source]
    # Fail this check unless count equals 1.
    assert count == 1
    # Fail this check unless requests equals an empty list.
    assert requests == []
    # Fail this check unless drafts equals an empty list.
    assert drafts == []
    # Fail this check unless executed equals “test-doc”.
    assert executed == [{"test-doc"}]


# Check that Google doc question is retrieved before local synthesis.
def test_google_doc_question_is_retrieved_before_local_synthesis(monkeypatch):
    # Save a record with “user_id_value”, “permissions” as user.
    user = {"user_id_value": uuid4(), "permissions": [DOCUMENT_READ_ROLE]}
    # Save a record with “items”, “result_count” as retrieved.
    retrieved = {
        # Put a record with “title”, “excerpt” in the “items” field.
        "items": [{"title": "Connection Check", "excerpt": "Tokens stay on the server."}],
        # Put 1 in the “result_count” field.
        "result_count": 1,
    }
    # Save a record with “type”, “id”, “label”, “url” as source.
    source = {
        # Put “google_document” in the “type” field.
        "type": "google_document",
        # Put “selected-file” in the “id” field.
        "id": "selected-file",
        # Put “Connection Check” in the “label” field.
        "label": "Connection Check",
        # Put “https://docs.google.com/document/d/selected-file/edit” in the “url” field.
        "url": "https://docs.google.com/document/d/selected-file/edit",
    }
    # Start a list named calls.
    calls = []

    # Define the fields and behavior for provider.
    class Provider:
        # Save “mock” as model.
        model = "mock"
        # Save “mock” as provider name.
        provider_name = "mock"

        # Create response.
        def create_response(self, *, instructions, input_items, tools):
            # Append a record with “instructions”, “input”, “tools” to calls.
            calls.append({"instructions": instructions, "input": input_items, "tools": tools})
            # Use provider response from the project’s assistant provider file.
            from app.assistant_provider import ProviderResponse

            # Return provider response using “The document says tokens stay on the server.”, an empty list, an empty list to the caller.
            return ProviderResponse("The document says tokens stay on the server.", [], [])

    # Run setenv using “ASSISTANT_GOOGLE_DOCS_ENABLED”.
    monkeypatch.setenv("ASSISTANT_GOOGLE_DOCS_ENABLED", "true")
    # Run setattr using assistant.
    monkeypatch.setattr(assistant, "google_connection_available", lambda _user_id: True)
    # Run setattr.
    monkeypatch.setattr(
        # Use assistant in the operation started above.
        assistant,
        # Use “_execute_tool” in the operation started above.
        "_execute_tool",
        # Accept args.
        lambda *_args, **_kwargs: (retrieved, [source]),
    )
    # Run setattr.
    monkeypatch.setattr(
        # Use assistant in the operation started above.
        assistant,
        # Use “list_selected_google_docs_for_user” in the operation started above.
        "list_selected_google_docs_for_user",
        # Accept user.
        lambda _user: {"items": [{"file_id": "selected-file", "title": "Test fra Yousef"}]},
    )

    # Save run assistant turn using object, user, “What is in 'Test fra Yousef'?” on assistant as a group of 5 items.
    answer, sources, count, requests, drafts = assistant.run_assistant_turn(
        # Use object in the operation started above.
        object(),
        # Use user in the operation started above.
        user,
        # Use “What is in 'Test fra Yousef'?” in the operation started above.
        "What is in 'Test fra Yousef'?",
        # Use provider in the operation started above.
        Provider(),
    )

    # Fail this check unless “tokens stay on the server” appears in answer.
    assert "tokens stay on the server" in answer
    # Fail this check unless count equals 1.
    assert count == 1
    # Fail this check unless sources equals source.
    assert sources == [source]
    # Fail this check unless requests equals an empty list.
    assert requests == []
    # Fail this check unless drafts equals an empty list.
    assert drafts == []
    # Fail this check unless “tools” in item at position 0 in calls (counting from zero) equals an empty list.
    assert calls[0]["tools"] == []
    # Fail this check unless “Tokens stay on the server.” appears in “content” in item at position 0 in “input” in item at position 0 in calls (counting from zero) (counting from zero).
    assert "Tokens stay on the server." in calls[0]["input"][0]["content"]


# Check that calendar question prefetches events without model tool call.
def test_calendar_question_prefetches_events_without_model_tool_call(monkeypatch):
    # Save a record with “user_id_value”, “permissions” as user.
    user = {"user_id_value": uuid4(), "permissions": [DOCUMENT_READ_ROLE]}
    # Save a record with “summary”, “start”, “end”, “all_day” as event.
    event = {
        # Put “Synthetic project meeting” in the “summary” field.
        "summary": "Synthetic project meeting",
        # Put “2026-12-05T10:00:00+01:00” in the “start” field.
        "start": "2026-12-05T10:00:00+01:00",
        # Put “2026-12-05T10:30:00+01:00” in the “end” field.
        "end": "2026-12-05T10:30:00+01:00",
        # Put no in the “all_day” field.
        "all_day": False,
    }
    # Save a record with “type”, “id”, “label” as source.
    source = {
        # Put “calendar” in the “type” field.
        "type": "calendar",
        # Put “range-start/range-end” in the “id” field.
        "id": "range-start/range-end",
        # Put “Google Calendar, range-start to range-end” in the “label” field.
        "label": "Google Calendar, range-start to range-end",
    }
    # Start a list named calls.
    calls = []

    # Define the fields and behavior for provider.
    class Provider:
        # Save “mock” as model.
        model = "mock"
        # Save “mock” as provider name.
        provider_name = "mock"

        # Create response.
        def create_response(self, *, instructions, input_items, tools):
            # Append a record with “input”, “tools” to calls.
            calls.append({"input": input_items, "tools": tools})
            # Use provider response from the project’s assistant provider file.
            from app.assistant_provider import ProviderResponse

            # Return provider response using “You have a synthetic project meeting on December 5.”, an empty list, an empty list to the caller.
            return ProviderResponse("You have a synthetic project meeting on December 5.", [], [])

    # Run setenv using “ASSISTANT_GOOGLE_CALENDAR_ENABLED”.
    monkeypatch.setenv("ASSISTANT_GOOGLE_CALENDAR_ENABLED", "true")
    # Run setattr using assistant.
    monkeypatch.setattr(assistant, "google_connection_available", lambda _user_id: True)
    # Run setattr.
    monkeypatch.setattr(
        # Use assistant in the operation started above.
        assistant,
        # Use “_execute_tool” in the operation started above.
        "_execute_tool",
        # Accept request.
        lambda _request, _user, call, arguments, _target_id: (
            # Use append a record with “call”, “arguments” to calls or a record with “items”, “result_count” and source in the operation started above.
            calls.append({"call": call.name, "arguments": arguments})
            # Include this condition in the check above.
            or ({"items": [event], "result_count": 1}, [source])
        ),
    )

    # Save run assistant turn using object, user, “Do I have any meetings coming up?” on assistant as a group of 5 items.
    answer, sources, count, requests, drafts = assistant.run_assistant_turn(
        # Use object in the operation started above.
        object(), user, "Do I have any meetings coming up?", Provider()
    )

    # Fail this check unless “synthetic project meeting” appears in answer.
    assert "synthetic project meeting" in answer
    # Fail this check unless “call” in item at position 0 in calls (counting from zero) equals “read_google_calendar_events”.
    assert calls[0]["call"] == "read_google_calendar_events"
    # Save “time_min” in “arguments” in item at position 0 in calls (counting from zero) as start.
    start = calls[0]["arguments"]["time_min"]
    # Save “time_max” in “arguments” in item at position 0 in calls (counting from zero) as end.
    end = calls[0]["arguments"]["time_max"]
    # Fail this check unless end minus start equals timedelta using days set to 30.
    assert end - start == timedelta(days=30)
    # Fail this check unless “Synthetic project meeting” appears in “content” in item at position 0 in “input” in item at position 1 in calls (counting from zero) (counting from zero).
    assert "Synthetic project meeting" in calls[1]["input"][0]["content"]
    # Save “name” in tool for each tool in “tools” in item at position 1 in calls (counting from zero) as tool names.
    tool_names = {tool["name"] for tool in calls[1]["tools"]}
    # Fail this check unless “read_google_calendar_events” is missing from tool names.
    assert "read_google_calendar_events" not in tool_names
    # Fail this check unless “draft_google_calendar_event” appears in tool names.
    assert "draft_google_calendar_event" in tool_names
    # Fail this check unless sources equals source.
    assert sources == [source]
    # Fail this check unless count equals 1.
    assert count == 1
    # Fail this check unless requests equals an empty list.
    assert requests == []
    # Fail this check unless drafts equals an empty list.
    assert drafts == []


# Check that calendar question with no events returns bounded empty result.
def test_calendar_question_with_no_events_returns_bounded_empty_result(monkeypatch):
    # Save a record with “user_id_value”, “permissions” as user.
    user = {"user_id_value": uuid4(), "permissions": [DOCUMENT_READ_ROLE]}
    # Save a record with “type”, “id”, “label” as source.
    source = {"type": "calendar", "id": "range-start/range-end", "label": "Google Calendar"}

    # Define the fields and behavior for provider.
    class Provider:
        # Save “mock” as model.
        model = "mock"
        # Save “mock” as provider name.
        provider_name = "mock"

        # Create response.
        def create_response(self, **_kwargs):
            # Stop this path by raising assertion error using “No model call is needed when there are no events”.
            raise AssertionError("No model call is needed when there are no events")

    # Run setenv using “ASSISTANT_GOOGLE_CALENDAR_ENABLED”.
    monkeypatch.setenv("ASSISTANT_GOOGLE_CALENDAR_ENABLED", "true")
    # Run setattr using assistant.
    monkeypatch.setattr(assistant, "google_connection_available", lambda _user_id: True)
    # Run setattr.
    monkeypatch.setattr(
        # Use assistant in the operation started above.
        assistant,
        # Use “_execute_tool” in the operation started above.
        "_execute_tool",
        # Accept args.
        lambda *_args, **_kwargs: ({"items": [], "result_count": 0}, [source]),
    )

    # Save run assistant turn using object, user, “Do I have meetings coming up?” on assistant as a group of 5 items.
    answer, sources, count, requests, drafts = assistant.run_assistant_turn(
        # Use object in the operation started above.
        object(), user, "Do I have meetings coming up?", Provider()
    )

    # Fail this check unless startswith using “I found no events on your primary Google Calendar” on answer.
    assert answer.startswith("I found no events on your primary Google Calendar")
    # Fail this check unless sources equals source.
    assert sources == [source]
    # Fail this check unless count equals 0.
    assert count == 0
    # Fail this check unless requests equals an empty list.
    assert requests == []
    # Fail this check unless drafts equals an empty list.
    assert drafts == []


# Check that scheduling request keeps user confirmed calendar draft tool.
def test_scheduling_request_keeps_user_confirmed_calendar_draft_tool(monkeypatch):
    # Save a record with “user_id_value”, “permissions” as user.
    user = {"user_id_value": uuid4(), "permissions": [DOCUMENT_READ_ROLE]}
    # Save astimezone on now on datetime plus timedelta using days set to 2 as start.
    start = datetime.now().astimezone() + timedelta(days=2)
    # Save start plus timedelta using minutes set to 30 as end.
    end = start + timedelta(minutes=30)
    # Save function call as draft call.
    draft_call = FunctionCall(
        # Give this call “calendar-draft” for call ID.
        call_id="calendar-draft",
        # Give this call “draft_google_calendar_event” for name.
        name="draft_google_calendar_event",
        arguments=(
            # Use “{"summary":"Synthetic review","start":"” plus isoformat on start plus “","end":"” plus isoformat on end plus “","description":"Project check-in","attendees":[]}” in the operation started above.
            '{"summary":"Synthetic review","start":"'
            # Use isoformat on start in the operation started above.
            + start.isoformat()
            # Use “","end":"” in the operation started above.
            + '","end":"'
            # Use isoformat on end in the operation started above.
            + end.isoformat()
            # Use “","description":"Project check-in","attendees":[]}” in the operation started above.
            + '","description":"Project check-in","attendees":[]}'
        ),
    )
    # Save a record with “type”, “id”, “label” as source.
    source = {"type": "calendar", "id": "range-start/range-end", "label": "Google Calendar"}
    # Start a list named calls.
    calls = []

    # Define the fields and behavior for provider.
    class Provider:
        # Save “mock” as model.
        model = "mock"
        # Save “mock” as provider name.
        provider_name = "mock"

        # Create response.
        def create_response(self, *, instructions, input_items, tools):
            # Append a record with “input”, “tools” to calls.
            calls.append({"input": input_items, "tools": tools})
            # Use provider response from the project’s assistant provider file.
            from app.assistant_provider import ProviderResponse

            # Fail this check unless “Synthetic existing event” appears in “content” in item at position 0 in input items (counting from zero).
            assert "Synthetic existing event" in input_items[0]["content"]
            # Return provider response using empty text, draft call, an empty list to the caller.
            return ProviderResponse("", [draft_call], [])

    # Work with execute.
    def execute(_request, _user, call, arguments, _target_id):
        # Continue here if name from call equals “read_google_calendar_events”.
        if call.name == "read_google_calendar_events":
            # Return a record with “items”, “result_count” and source to the caller.
            return (
                # Use a record with “items”, “result_count” in the operation started above.
                {
                    # Put a record with “summary”, “start” in the “items” field.
                    "items": [{"summary": "Synthetic existing event", "start": start.isoformat()}],
                    # Put 1 in the “result_count” field.
                    "result_count": 1,
                },
                # Use source in the operation started above.
                [source],
            )
        # Fail this check unless name from call equals “draft_google_calendar_event”.
        assert call.name == "draft_google_calendar_event"
        # Return a record with “draft”, “result_count” and an empty list to the caller.
        return (
            # Use a record with “draft”, “result_count” in the operation started above.
            {
                # Put a record with “summary”, “start”, “end” in the “draft” field.
                "draft": {
                    # Put “summary” in arguments in the “summary” field.
                    "summary": arguments["summary"],
                    # Put isoformat on “start” in arguments in the “start” field.
                    "start": arguments["start"].isoformat(),
                    # Put isoformat on “end” in arguments in the “end” field.
                    "end": arguments["end"].isoformat(),
                },
                # Put 0 in the “result_count” field.
                "result_count": 0,
            },
            # Use an empty list in the operation started above.
            [],
        )

    # Run setenv using “ASSISTANT_GOOGLE_CALENDAR_ENABLED”.
    monkeypatch.setenv("ASSISTANT_GOOGLE_CALENDAR_ENABLED", "true")
    # Run setattr using assistant.
    monkeypatch.setattr(assistant, "google_connection_available", lambda _user_id: True)
    # Run setattr using assistant.
    monkeypatch.setattr(assistant, "_execute_tool", execute)

    # Save run assistant turn using object, user, “Schedule a synthetic review meeting tomorrow from 14:30 to 15:00” on assistant as a group of 5 items.
    answer, sources, count, requests, drafts = assistant.run_assistant_turn(
        # Use object in the operation started above.
        object(), user, "Schedule a synthetic review meeting tomorrow from 14:30 to 15:00", Provider()
    )

    # Fail this check unless “will not” appears in answer.
    assert "will not" in answer
    # Fail this check unless “draft_google_calendar_event” appears in “name” in tool for each tool in “tools” in item at position 0 in calls (counting from zero).
    assert "draft_google_calendar_event" in {tool["name"] for tool in calls[0]["tools"]}
    # Fail this check unless sources equals source.
    assert sources == [source]
    # Fail this check unless count equals 1.
    assert count == 1
    # Fail this check unless requests equals an empty list.
    assert requests == []
    # Fail this check unless “summary” in item at position 0 in drafts (counting from zero) equals “Synthetic review”.
    assert drafts[0]["summary"] == "Synthetic review"


# Check that calendar draft validation requires timezone and only allows explicit emails.
def test_calendar_draft_validation_requires_timezone_and_only_allows_explicit_emails():
    # Save now using utc from timezone on datetime plus timedelta using hours set to 1 as start.
    start = datetime.now(timezone.utc) + timedelta(hours=1)
    # Save start plus timedelta using minutes set to 30 as end.
    end = start + timedelta(minutes=30)
    # Save function call as call.
    call = FunctionCall(
        # Give this call “draft-1” for call ID.
        call_id="draft-1",
        # Give this call “draft_google_calendar_event” for name.
        name="draft_google_calendar_event",
        arguments=(
            # Use “{"summary":"Project review","start":"” plus isoformat on start plus “","end":"” plus isoformat on end plus “","description":"Review delivery","attendees":["ceo@example.com"]}” in the operation started above.
            '{"summary":"Project review","start":"'
            # Use isoformat on start in the operation started above.
            + start.isoformat()
            # Use “","end":"” in the operation started above.
            + '","end":"'
            # Use isoformat on end in the operation started above.
            + end.isoformat()
            # Use “","description":"Review delivery","attendees":["ceo@example.com"]}” in the operation started above.
            + '","description":"Review delivery","attendees":["ceo@example.com"]}'
        ),
    )

    # Save parse arguments using call on assistant as arguments and target ID.
    arguments, target_id = assistant._parse_arguments(call)
    # Fail this check unless target ID is no value.
    assert target_id is None
    # Fail this check unless “summary” in arguments equals “Project review”.
    assert arguments["summary"] == "Project review"
    # Fail this check unless “attendees” in arguments equals “ceo@example.com”.
    assert arguments["attendees"] == ["ceo@example.com"]

    # Save function call as malformed.
    malformed = FunctionCall(
        # Give this call “draft-2” for call ID.
        call_id="draft-2",
        # Give this call “draft_google_calendar_event” for name.
        name="draft_google_calendar_event",
        # Give this call replace using isoformat on start, isoformat on replace using tzinfo set to no value on start on replace using “"start":"”, “"start":"” on arguments from call for arguments.
        arguments=call.arguments.replace('"start":"', '"start":"').replace(
            # Give this call no value for tzinfo.
            start.isoformat(), start.replace(tzinfo=None).isoformat()
        ),
    )
    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Interpret arguments using malformed.
        assistant._parse_arguments(malformed)
    # Use this recovery path if value error occurs.
    except ValueError:
        # Leave this block empty because there is no action to take here.
        pass
    # Use this path when none of the preceding conditions matched.
    else:
        # Stop this path by raising assertion error using “A calendar draft without a timezone must be rejected”.
        raise AssertionError("A calendar draft without a timezone must be rejected")


# Check that relative calendar reads resolve in the user timezone.
def test_relative_calendar_reads_resolve_in_the_user_timezone():
    # Save zone info using “Europe/Stockholm” as zone.
    zone = ZoneInfo("Europe/Stockholm")
    # Save a date and time using 2026, 12, 6 as now.
    now = datetime(2026, 12, 6, 23, 45, tzinfo=zone)
    # Save a date and time using 2026, 12, 7 as midnight.
    midnight = datetime(2026, 12, 7, tzinfo=zone)
    # Fail this check unless relative calendar range using “What appointments do I have tomorrow?”, now on assistant equals midnight and midnight plus timedelta using days set to 1.
    assert assistant._relative_calendar_range("What appointments do I have tomorrow?", now) == (
        # Give this call 1 for days.
        midnight, midnight + timedelta(days=1),
    )
    # Fail this check unless relative calendar range using “Any meetings next week?”, now on assistant equals midnight and midnight plus timedelta using days set to 7.
    assert assistant._relative_calendar_range("Any meetings next week?", now) == (
        # Give this call 7 for days.
        midnight, midnight + timedelta(days=7),
    )


# Check that quoted drive title typo resolves only the matching private selection.
def test_quoted_drive_title_typo_resolves_only_the_matching_private_selection(monkeypatch):
    # Save a record with “file_id”, “title” and a record with “file_id”, “title” as docs.
    docs = [
        # Use a record with “file_id”, “title” in the operation started above.
        {"file_id": "test-doc", "title": "test fra owe"},
        # Use a record with “file_id”, “title” in the operation started above.
        {"file_id": "other-doc", "title": "Other project report"},
    ]
    # Save a record with “permissions”, “user_id_value” as user.
    user = {"permissions": [DOCUMENT_READ_ROLE], "user_id_value": uuid4()}
    # Save “what does the document 'test fraud owe' say?” as prompt.
    prompt = "what does the document 'test fraud owe' say?"
    # Run setattr using Google.
    monkeypatch.setattr(google, "list_selected_google_docs_for_user", lambda _user: {"items": docs})
    # Run setattr using assistant.
    monkeypatch.setattr(assistant, "list_selected_google_docs_for_user", lambda _user: {"items": docs})
    # Start a list named reads.
    reads = []

    # Read.
    def read(_user_id, file_id):
        # Append file ID to reads.
        reads.append(file_id)
        # Return a record with “body”, “file_id”, “title”, “source_url” to the caller.
        return {"body": "The assessment starts Monday.", "file_id": file_id,
                # Put “test fra owe” in the “title” field.
                "title": "test fra owe", "source_url": "https://docs.google.com/document/d/test-doc/edit"}

    # Run setattr using Google.
    monkeypatch.setattr(google, "_read_selected_google_doc", read)
    # Fail this check unless mentions selected Google doc using prompt, user on assistant.
    assert assistant._mentions_selected_google_doc(prompt, user)
    # Fail this check unless “result_count” in search selected Google docs for user using user, prompt on Google equals 1.
    assert google.search_selected_google_docs_for_user(user, prompt)["result_count"] == 1
    # Fail this check unless reads equals “test-doc”.
    assert reads == ["test-doc"]
    # Fail this check unless matching selected drive titles using prompt, all items from docs and a record with “file_id”, “title” on Google equals set.
    assert google.matching_selected_drive_titles(
        # Use prompt in the operation started above.
        prompt, [*docs, {"file_id": "ambiguous", "title": "test frad owe"}]
    # Use set in the operation started above.
    ) == set()
