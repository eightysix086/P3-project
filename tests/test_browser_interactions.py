# These tests drive the portal in a browser and inspect what the person using it would see. Clicks or input
# go through the page, while assertions check navigation, visible text or request outcomes.

"""Run browser-level checks for the local demo's authentication and access flows.

Playwright connects to a locally started application, uses only synthetic demo
accounts, and asserts rendered ordering, approval behavior, and text-safe document
content from the user's visible interface.
"""

# Bring in annotations for allowing type descriptions to be resolved later.
from __future__ import annotations

# Bring in JSON for reading and writing JSON data.
import json
# Bring in os for reading operating-system settings.
import os
# Make socket available in this file.
import socket
# Make time available in this file.
import time
# Bring in datetime, timedelta for working with dates and times.
from datetime import datetime, timedelta
# Bring in path for handling file and folder paths.
from pathlib import Path
# Make thread available in this file.
from threading import Thread
# Make simple namespace available in this file.
from types import SimpleNamespace
# Bring in a random unique ID for working with unique IDs.
from uuid import uuid4
# Make zone info available in this file.
from zoneinfo import ZoneInfo

# Bring in pytest for running automated checks.
import pytest

# Make browser, page, expect, sync playwright available in this file.
from playwright.sync_api import Browser, Page, expect, sync_playwright


# Save database from mark from pytest as pytestmark.
pytestmark = pytest.mark.database
# Save item at position 1 in parents from resolve on a filesystem path using file (counting from zero) as root.
ROOT = Path(__file__).resolve().parents[1]


# Work with chrome executable.
def _chrome_executable() -> Path | None:
    # Save the “P3_CHROME_EXECUTABLE” setting from the environment as configured.
    configured = os.environ.get("P3_CHROME_EXECUTABLE")
    # Save a filesystem path using configured when configured, otherwise no value and a filesystem path using the “ProgramFiles” setting from the environment, using “C:\Program Files” when it is missing divided by “Google/Chrome/Application/chrome.exe” and a filesystem path using the “ProgramFiles(x86)” setting from the environment, using “C:\Program Files (x86)” when it is missing divided by “Microsoft/Edge/Application/msedge.exe” as candidates.
    candidates = [
        # Use a filesystem path using configured when configured, otherwise no value in the operation started above.
        Path(configured) if configured else None,
        # Use a filesystem path using the “ProgramFiles” setting from the environment, using “C:\Program Files” when it is missing divided by “Google/Chrome/Application/chrome.exe” in the operation started above.
        Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
        # Use “Google/Chrome/Application/chrome.exe” in the operation started above.
        / "Google/Chrome/Application/chrome.exe",
        # Use a filesystem path using the “ProgramFiles(x86)” setting from the environment, using “C:\Program Files (x86)” when it is missing divided by “Microsoft/Edge/Application/msedge.exe” in the operation started above.
        Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
        # Use “Microsoft/Edge/Application/msedge.exe” in the operation started above.
        / "Microsoft/Edge/Application/msedge.exe",
    ]
    # Return next using path for each path in candidates where path and is file on path, no value to the caller.
    return next((path for path in candidates if path and path.is_file()), None)


# Apply fixture using scope set to “module” on pytest to browser.
@pytest.fixture(scope="module")
# Work with browser.
def browser() -> Browser:
    # Save chrome executable as executable.
    executable = _chrome_executable()
    # Continue here if executable is no value.
    if executable is None:
        # Run skip using “Set P3_CHROME_EXECUTABLE or install Chrome/Edge to run browser tests…”.
        pytest.skip("Set P3_CHROME_EXECUTABLE or install Chrome/Edge to run browser tests.")
    # Open or temporarily use sync playwright as playwright for the indented steps, then clean up on exit.
    with sync_playwright() as playwright:
        # Save launch on chromium from playwright as instance.
        instance = playwright.chromium.launch(
            # Give this call executable as text for executable path.
            executable_path=str(executable),
            # Give this call yes for headless.
            headless=True,
            # Give this call “--no-sandbox” and “--disable-dev-shm-usage” for args.
            args=["--no-sandbox", "--disable-dev-shm-usage"],
        )
        # Hand over instance and resume here when it is finished.
        yield instance
        # Close instance.
        instance.close()


# Apply fixture from pytest to app URL.
@pytest.fixture
# Work with app URL.
def app_url():
    # Make uvicorn available in this file.
    import uvicorn
    # Use app from the project’s main file.
    from app.main import app

    # Save socket using af inet from socket, sock stream from socket on socket as listening socket.
    listening_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    # Run setsockopt using sol socket from socket.
    listening_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    # Connect using “127.0.0.1” and 0.
    listening_socket.bind(("127.0.0.1", 0))
    # Run listen using 128.
    listening_socket.listen(128)
    # Run setblocking using no.
    listening_socket.setblocking(False)
    # Save item at position 1 in getsockname on listening socket (counting from zero) as port.
    port = listening_socket.getsockname()[1]
    # Save server using config using app on uvicorn on uvicorn as server.
    server = uvicorn.Server(
        # Give this call “error” for log level.
        uvicorn.Config(app, log_level="error", access_log=False, lifespan="on")
    )
    # Save thread as thread.
    thread = Thread(target=server.run, kwargs={"sockets": [listening_socket]}, daemon=True)
    # Run start.
    thread.start()
    # Save monotonic on time plus 10 as deadline.
    deadline = time.monotonic() + 10
    # Keep repeating while the opposite of started from server and is alive on thread and monotonic on time is less than deadline.
    while not server.started and thread.is_alive() and time.monotonic() < deadline:
        # Run sleep using 0.05.
        time.sleep(0.05)
    # Continue here if the check for started from server fails.
    if not server.started:
        # Save yes as should exit from server.
        server.should_exit = True
        # Run join.
        thread.join(timeout=5)
        # Close listening socket.
        listening_socket.close()
        # Stop this path by raising runtime error using “FastAPI test server did not start.”.
        raise RuntimeError("FastAPI test server did not start.")
    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Hand over text combining “http://127.0.0.1:” with port and resume here when it is finished.
        yield f"http://127.0.0.1:{port}"
    # Run these cleanup steps whether the preceding operation succeeds or fails.
    finally:
        # Save yes as should exit from server.
        server.should_exit = True
        # Run join.
        thread.join(timeout=10)
        # Close listening socket.
        listening_socket.close()


# Work with sign in.
def _sign_in(page: Page, base_url: str, user: dict) -> None:
    # Run goto using base URL.
    page.goto(base_url, wait_until="domcontentloaded")
    # Run fill using “identity_subject” in user.
    page.get_by_label("Account name").fill(user["identity_subject"])
    # Run fill using “password” in user.
    page.get_by_label("Password").fill(user["password"])
    # Run click.
    page.get_by_role("button", name="Sign in").click()
    # Run wait for.
    page.get_by_role("heading", name="How can I help?").wait_for(state="visible")


# Check that browser demo login cards show group members in requested order.
def test_browser_demo_login_cards_show_group_members_in_requested_order(browser: Browser, app_url: str):
    # Save new page on browser as page.
    page = browser.new_page()
    # Run goto using app URL.
    page.goto(app_url, wait_until="domcontentloaded")
    # Save locator using “.demo-account-card” on page as cards.
    cards = page.locator(".demo-account-card")
    # Fail this check unless count on cards equals 3.
    assert cards.count() == 3
    # Save a group of 4 items and a group of 4 items and a group of 4 items as expected.
    expected = [
        # Use a group of 4 items in the operation started above.
        ("Bob", "CEO Demo", "administrator.demo", "Administrator"),
        # Use a group of 4 items in the operation started above.
        ("John", "Employee Demo", "employee.demo", "Employee"),
        # Use a group of 4 items in the operation started above.
        ("Michael", "Support Demo", "support.demo", "Support"),
    ]
    # Repeat these steps for each index and a group of 4 items in enumerate using expected.
    for index, (name, title, identity, role) in enumerate(expected):
        # Save nth using index on cards as card.
        card = cards.nth(index)
        # Fail this check unless inner text on locator using “.demo-account-name” on card equals name.
        assert card.locator(".demo-account-name").inner_text() == name
        # Fail this check unless inner text on locator using “.demo-account-subtitle” on card equals title.
        assert card.locator(".demo-account-subtitle").inner_text() == title
        # Fail this check unless inner text on locator using “.demo-account-identity” on card equals identity.
        assert card.locator(".demo-account-identity").inner_text() == identity
        # Fail this check unless inner text on locator using “.role-chip” on card equals role.
        assert card.locator(".role-chip").inner_text() == role
        # Fail this check unless inner text on locator using “.demo-account-description” on card with surrounding spaces removed.
        assert card.locator(".demo-account-description").inner_text().strip()
        # Run click.
        card.click()
        # Fail this check unless input value on locator using “#login-identity” on page equals identity.
        assert page.locator("#login-identity").input_value() == identity
    # Close page.
    page.close()


# Check that browser selecting Google doc by title adds it to p3.
def test_browser_selecting_google_doc_by_title_adds_it_to_p3(
    # Accept browser as browser.
    browser: Browser, app_url: str, make_user
):
    # Save make user using “employee” as employee.
    employee = make_user("employee")
    # Save a record with “file_id”, “name”, “mime_type”, “modified_time” as Google doc.
    google_doc = {
        # Put “synthetic-drive-doc-123” in the “file_id” field.
        "file_id": "synthetic-drive-doc-123",
        # Put “Test fra Yousef” in the “name” field.
        "name": "Test fra Yousef",
        # Put “application/vnd.google-apps.document” in the “mime_type” field.
        "mime_type": "application/vnd.google-apps.document",
        # Put “2026-12-01T10:00:00Z” in the “modified_time” field.
        "modified_time": "2026-12-01T10:00:00Z",
    }
    # Mark selected as false for the checks that follow.
    selected = False

    # Work with Google status.
    def google_status(route):
        # Run fulfill.
        route.fulfill(
            # Give this call a record with “oauth_configured”, “picker_configured”, “connected”, “account_email” and more fields for JSON.
            json={
                # Put yes in the “oauth_configured” field.
                "oauth_configured": True,
                # Put no in the “picker_configured” field.
                "picker_configured": False,
                # Put yes in the “connected” field.
                "connected": True,
                # Put “employee.demo@example.test” in the “account_email” field.
                "account_email": "employee.demo@example.test",
                # Put no in the “drive_scope_missing” field.
                "drive_scope_missing": False,
                # Put no in the “calendar_scope_missing” field.
                "calendar_scope_missing": False,
            }
        )

    # Work with available files.
    def available_files(route):
        # Run fulfill.
        route.fulfill(json={"items": [google_doc], "next_page_token": None})

    # Work with selected files.
    def selected_files(route):
        nonlocal selected
        # Continue here if method from request from route equals “POST”.
        if route.request.method == "POST":
            # Save loads using post data from request from route or “{}” on JSON as payload.
            payload = json.loads(route.request.post_data or "{}")
            # Fail this check unless payload equals a record with “file_id”.
            assert payload == {"file_id": google_doc["file_id"]}
            # Mark selected as true for the checks that follow.
            selected = True
            # Run fulfill.
            route.fulfill(
                # Give this call 201 for status.
                status=201,
                # Give this call a record with “file_id”, “name” for JSON.
                json={"file_id": google_doc["file_id"], "name": google_doc["name"]},
            )
            # Leave this routine here.
            return
        # Save a record with fields from Google doc, “source” when selected, otherwise an empty list as items.
        items = [{**google_doc, "source": "Your Google Drive"}] if selected else []
        # Run fulfill.
        route.fulfill(json={"items": items})

    # Save new context on browser as context.
    context = browser.new_context()
    # Save new page on context as page.
    page = context.new_page()
    # Navigate to using “**/google/status”.
    page.route("**/google/status", google_status)
    # Navigate to using “**/google/drive/available-files**”.
    page.route("**/google/drive/available-files**", available_files)
    # Navigate to using “**/google/drive/files”.
    page.route("**/google/drive/files", selected_files)
    # Run sign in using page.
    _sign_in(page, app_url, employee)
    # Run click.
    page.locator('[data-page-link="documents"]').click()
    # Run click.
    page.get_by_role("button", name="Choose a document from your Drive").click()
    # Save get by role using “button” on page as choice.
    choice = page.get_by_role("button", name="Add Test fra Yousef to P3")
    # Run wait for.
    choice.wait_for(state="visible")

    # Open or temporarily use expect response using a short operation that gives endswith using “/google/drive/files” on URL from response and method from request from response equals “POST” on page as selection response for the indented steps, then clean up on exit.
    with page.expect_response(
        # Accept response.
        lambda response: response.url.endswith("/google/drive/files")
        # Include this condition in the check above.
        and response.request.method == "POST"
    # Use selection response in the operation started above.
    ) as selection_response:
        # Run click.
        choice.click()

    # Fail this check unless status from value from selection response equals 201.
    assert selection_response.value.status == 201
    # Run wait for.
    page.locator("#drive-document-list").get_by_text("Test fra Yousef").wait_for()
    # Save get by role using “button” on page as already added.
    already_added = page.get_by_role(
        # Give this call “Test fra Yousef, already added to P3” for name.
        "button", name="Test fra Yousef, already added to P3"
    )
    # Run wait for.
    already_added.wait_for(state="visible")
    # Fail this check unless is disabled on already added.
    assert already_added.is_disabled()
    # Close context.
    context.close()


# Check that browser assistant keeps same page history and has enabled hover feedback.
def test_browser_assistant_keeps_same_page_history_and_has_enabled_hover_feedback(
    # Accept browser as browser.
    browser: Browser, app_url: str, make_user
):
    # Save make user using “employee” as employee.
    employee = make_user("employee")
    # Save new context on browser as context.
    context = browser.new_context()
    # Save new page on context as page.
    page = context.new_page()
    # Save iter using “First synthetic answer.” and “Second synthetic answer.” as replies.
    replies = iter(("First synthetic answer.", "Second synthetic answer."))
    # Start a list named request payloads.
    request_payloads = []
    # Save a record with “type”, “id”, “label”, “url” as source.
    source = {
        # Put “google_document” in the “type” field.
        "type": "google_document",
        # Put “synthetic-selected-doc” in the “id” field.
        "id": "synthetic-selected-doc",
        # Put “Synthetic selected document” in the “label” field.
        "label": "Synthetic selected document",
        # Put “https://docs.google.com/document/d/synthetic-selected-doc/edit” in the “url” field.
        "url": "https://docs.google.com/document/d/synthetic-selected-doc/edit",
    }

    # Navigate to.
    page.route(
        # Use “**/assistant/status” in the operation started above.
        "**/assistant/status",
        # Accept route.
        lambda route: route.fulfill(
            # Give this call a record with “available”, “provider”, “google_docs_available”, “google_calendar_available” for JSON.
            json={
                # Put yes in the “available” field.
                "available": True,
                # Put “ollama” in the “provider” field.
                "provider": "ollama",
                # Put yes in the “google_docs_available” field.
                "google_docs_available": True,
                # Put no in the “google_calendar_available” field.
                "google_calendar_available": False,
            }
        ),
    )

    # Work with answer.
    def answer(route):
        # Save loads using post data from request from route or “{}” on JSON as payload.
        payload = json.loads(route.request.post_data or "{}")
        # Append payload to request payloads.
        request_payloads.append(payload)
        # Save next using replies as answer text.
        answer_text = next(replies)
        # Run fulfill.
        route.fulfill(
            # Give this call a record with “answer”, “sources”, “result_count” for JSON.
            json={
                # Put answer text in the “answer” field.
                "answer": answer_text,
                # Put source when startswith using “First” on answer text, otherwise an empty list in the “sources” field.
                "sources": [source] if answer_text.startswith("First") else [],
                # Put 1 when startswith using “First” on answer text, otherwise 0 in the “result_count” field.
                "result_count": 1 if answer_text.startswith("First") else 0,
            }
        )

    # Navigate to using “**/assistant/ask”.
    page.route("**/assistant/ask", answer)
    # Run sign in using page.
    _sign_in(page, app_url, employee)
    # Run wait for.
    page.get_by_text("Assistant ready", exact=True).wait_for()

    # Save locator using “#assistant-prompt” on page as prompt.
    prompt = page.locator("#assistant-prompt")
    # Save locator using “#assistant-send” on page as send.
    send = page.locator("#assistant-send")
    # Run fill using “First question”.
    prompt.fill("First question")
    # Fail this check unless the opposite of is disabled on send.
    assert not send.is_disabled()
    # Run hover.
    send.hover()
    # Fail this check unless evaluate using “element => getComputedStyle(element).cursor” on send equals “pointer”.
    assert send.evaluate("element => getComputedStyle(element).cursor") == "pointer"
    # Run to have css using “background-color”.
    expect(send).to_have_css("background-color", "rgb(6, 109, 107)")

    # Run click.
    send.click()
    # Run wait for.
    page.get_by_text("First synthetic answer.").wait_for()
    # Run fill using “Second question”.
    prompt.fill("Second question")
    # Run press using “Shift+Enter”.
    prompt.press("Shift+Enter")
    # Fail this check unless input value on prompt equals the multiline text below.
    assert prompt.input_value() == "Second question\n"
    # Fail this check unless the length of request payloads equals 1.
    assert len(request_payloads) == 1
    # Run type using “with detail”.
    prompt.type("with detail")
    # Run press using “Enter”.
    prompt.press("Enter")
    # Run wait for.
    page.get_by_text("Second synthetic answer.").wait_for()

    # Save locator using “#assistant-transcript” on page as transcript.
    transcript = page.locator("#assistant-transcript")
    # Fail this check unless is visible on get by text using “First question” on transcript.
    assert transcript.get_by_text("First question", exact=True).is_visible()
    # Fail this check unless is visible on get by text using “First synthetic answer.” on transcript.
    assert transcript.get_by_text("First synthetic answer.", exact=True).is_visible()
    # Fail this check unless inner text on nth using 1 on locator using “.assistant-turn” on transcript equals a database query with named intermediate results.
    assert transcript.locator(".assistant-turn").nth(1).inner_text() == "Second question\nwith detail"
    # Fail this check unless is visible on get by text using “Second synthetic answer.” on transcript.
    assert transcript.get_by_text("Second synthetic answer.", exact=True).is_visible()
    # Fail this check unless count on locator using “.assistant-exchange” on transcript equals 2.
    assert transcript.locator(".assistant-exchange").count() == 2
    # Fail this check unless “message” in item at position 1 in request payloads (counting from zero) equals a database query with named intermediate results.
    assert request_payloads[1]["message"] == "Second question\nwith detail"
    # Fail this check unless “context_google_doc_ids” in item at position 1 in request payloads (counting from zero) equals “synthetic-selected-doc”.
    assert request_payloads[1]["context_google_doc_ids"] == ["synthetic-selected-doc"]
    # Fail this check unless “saved to this local P3 database” appears in inner text on locator using “#assistant-connection-note” on page.
    assert "saved to this local P3 database" in page.locator("#assistant-connection-note").inner_text()
    # Close context.
    context.close()


# Check that browser chat history can switch create and delete.
def test_browser_chat_history_can_switch_create_and_delete(browser: Browser, app_url: str, make_user):
    # Save make user using “employee” as employee.
    employee = make_user("employee")
    # Save new context on browser as context.
    context = browser.new_context()
    # Save new page on context as page.
    page = context.new_page()
    # Save “00000000-0000-4000-8000-000000000001” as old ID.
    old_id = "00000000-0000-4000-8000-000000000001"
    # Save “00000000-0000-4000-8000-000000000002” as new ID.
    new_id = "00000000-0000-4000-8000-000000000002"
    # Start a list named deleted.
    deleted = []
    # Start a list named ask requests.
    ask_requests = []
    # Save a record with “conversation_id”, “title”, “created_at”, “updated_at” as chats.
    chats = [{"conversation_id": old_id, "title": "Saved recipe", "created_at": "2026-12-01T10:00:00+00:00", "updated_at": "2026-12-01T10:00:00+00:00"}]

    # Work with chat API.
    def chat_api(route):
        # Save negative 1 in split using “/assistant/chats”, 1 on URL from request from route as path.
        path = route.request.url.split("/assistant/chats", 1)[-1]
        # Continue here if method from request from route equals “GET” and path equals empty text.
        if route.request.method == "GET" and path == "":
            # Run fulfill.
            route.fulfill(json={"items": chats})
        # If the previous checks failed, try this case when method from request from route equals “GET” and path equals text combining “/” with old ID.
        elif route.request.method == "GET" and path == f"/{old_id}":
            # Run fulfill.
            route.fulfill(json={"conversation": {**chats[0], "conversation_id": old_id}, "messages": [
                # Use a record with “message_id”, “role”, “content”, “sources” and more fields in the operation started above.
                {"message_id": "m1", "role": "user", "content": "Give me a recipe", "sources": [], "created_at": "2026-12-01T10:00:00+00:00"},
                # Use a record with “message_id”, “role”, “content”, “sources” and more fields in the operation started above.
                {"message_id": "m2", "role": "assistant", "content": "A synthetic recipe.", "sources": [], "created_at": "2026-12-01T10:00:01+00:00"},
            ]})
        # If the previous checks failed, try this case when method from request from route equals “GET” and path equals text combining “/” with new ID.
        elif route.request.method == "GET" and path == f"/{new_id}":
            # Run fulfill.
            route.fulfill(json={"conversation": {"conversation_id": new_id, "title": "New chat", "created_at": "2026-12-04T10:00:00+00:00", "updated_at": "2026-12-04T10:00:00+00:00"}, "messages": []})
        # If the previous checks failed, try this case when method from request from route equals “POST”.
        elif route.request.method == "POST":
            # Run insert using 0.
            chats.insert(0, {"conversation_id": new_id, "title": "New chat", "created_at": "2026-12-04T10:00:00+00:00", "updated_at": "2026-12-04T10:00:00+00:00"})
            # Run fulfill.
            route.fulfill(json=chats[0])
        # If the previous checks failed, try this case when method from request from route equals “DELETE”.
        elif route.request.method == "DELETE":
            # Append path to deleted.
            deleted.append(path)
            # Run fulfill.
            route.fulfill(status=204, body="")
        # Use this path when none of the preceding conditions matched.
        else:
            # Run fulfill.
            route.fulfill(status=404, json={"detail": "Not found"})

    # Navigate to using “**/assistant/status”.
    page.route("**/assistant/status", lambda route: route.fulfill(json={"available": True, "provider": "ollama", "google_docs_available": False, "google_calendar_available": False}))
    # Navigate to using “**/assistant/chats**”.
    page.route("**/assistant/chats**", chat_api)

    # Work with assistant answer.
    def assistant_answer(route):
        # Append loads using post data from request from route or “{}” on JSON to ask requests.
        ask_requests.append(json.loads(route.request.post_data or "{}"))
        # Run fulfill.
        route.fulfill(json={"answer": "A follow-up answer.", "sources": [], "result_count": 0, "conversation_id": new_id})

    # Navigate to using “**/assistant/ask”.
    page.route("**/assistant/ask", assistant_answer)
    # Run sign in using page.
    _sign_in(page, app_url, employee)
    # Fail this check unless evaluate using “element => Boolean(element.closest('.sidebar'))” on locator using “#assistant-chat-list” on page.
    assert page.locator("#assistant-chat-list").evaluate("element => Boolean(element.closest('.sidebar'))")
    # Run wait for.
    page.get_by_text("A synthetic recipe.", exact=True).wait_for()
    # Run click.
    page.get_by_role("button", name="New chat").click()
    # Run to have count using 0.
    expect(page.locator("#assistant-transcript .assistant-exchange")).to_have_count(0)
    # Run fill using “Another subject”.
    page.locator("#assistant-prompt").fill("Another subject")
    # Run press using “Enter”.
    page.locator("#assistant-prompt").press("Enter")
    # Run wait for.
    page.get_by_text("A follow-up answer.", exact=True).wait_for()
    # Fail this check unless “conversation_id” in item at position 0 in ask requests (counting from zero) equals new ID.
    assert ask_requests[0]["conversation_id"] == new_id
    # Fail this check unless input value on locator using “#assistant-prompt” on page equals empty text.
    assert page.locator("#assistant-prompt").input_value() == ""
    # Run click.
    page.get_by_role("button", name="Saved recipe", exact=True).click()
    # Run wait for.
    page.get_by_text("A synthetic recipe.", exact=True).wait_for()
    # Fail this check unless count on locator using “#assistant-transcript .assistant-exchange” on page equals 1.
    assert page.locator("#assistant-transcript .assistant-exchange").count() == 1
    # Run hover.
    page.get_by_role("button", name="More options for Saved recipe").hover()
    # Save get by role using “button” on page as more.
    more = page.get_by_role("button", name="More options for Saved recipe")
    # Fail this check unless is visible on more.
    assert more.is_visible()
    # Run click.
    more.click()
    # Run once using “dialog”.
    page.once("dialog", lambda dialog: dialog.accept())
    # Run click.
    page.get_by_role("menuitem", name="Delete chat").click()
    # Run to have count using 0.
    expect(page.get_by_role("button", name="Saved recipe", exact=True)).to_have_count(0)
    # Fail this check unless deleted equals text combining “/” with old ID.
    assert deleted == [f"/{old_id}"]
    # Close context.
    context.close()


# Submit as an employee and review as an administrator in fresh sessions.
def test_browser_assistant_meeting_ticket_review(browser: Browser, app_url: str, make_user):
    """Submit as an employee and review as an administrator in fresh sessions."""
    # Save make user using “employee” as employee.
    employee = make_user("employee")
    # Save make user using “administrator” as bob.
    bob = make_user("administrator")
    # Open or temporarily use new context on browser as employee context and new context on browser as bob context for the indented steps, then clean up on exit.
    with browser.new_context() as employee_context, browser.new_context() as bob_context:
        # Save new page on employee context as employee page.
        employee_page = employee_context.new_page()
        # Run sign in using employee page.
        _sign_in(employee_page, app_url, employee)
        # Run fill using “Create a meeting ticket about onboarding on Tuesday.”.
        employee_page.locator("#assistant-prompt").fill("Create a meeting ticket about onboarding on Tuesday.")
        # Run click.
        employee_page.get_by_role("button", name="Send message").click()
        # Run to have value using “onboarding on Tuesday”.
        expect(employee_page.get_by_label("Ticket subject")).to_have_value("onboarding on Tuesday")
        # Run click.
        employee_page.get_by_role("button", name="Submit ticket").click()
        # Run click.
        employee_page.get_by_role("link", name="View tickets").click()
        # Run click.
        employee_page.locator("#ticket-list").get_by_role("button", name="onboarding on Tuesday", exact=False).click()
        # Run to contain text using “Pending review”.
        expect(employee_page.locator("#ticket-meta")).to_contain_text("Pending review")
        # Run to have count using 0.
        expect(employee_page.get_by_role("button", name="Approve request")).to_have_count(0)

        # Save new page on bob context as bob page.
        bob_page = bob_context.new_page()
        # Run sign in using bob page.
        _sign_in(bob_page, app_url, bob)
        # Run click.
        bob_page.get_by_role("link", name="Tickets", exact=True).click()
        # Run click.
        bob_page.locator("#ticket-list").get_by_role("button", name="onboarding on Tuesday", exact=False).click()
        # Run click.
        bob_page.get_by_role("button", name="Approve request").click()
        # Run to contain text using “approved”.
        expect(bob_page.locator("#ticket-meta")).to_contain_text("approved")


# Exercise the real routes and browser with only Google's HTTP calls mocked.
def test_browser_admin_meeting_is_created_in_google_and_displayed_in_p3(browser, app_url, make_user, monkeypatch, db):
    """Exercise the real routes and browser with only Google's HTTP calls mocked."""
    # Make assistant, Google available in this file.
    from app import assistant, google

    # Save make user using “administrator” as bob.
    bob = make_user("administrator")
    # Run a database insert involving Google connections.
    db["connection"].execute(
        # Add a row to the google_connections table. The driver receives the values for the placeholders
        # separately from the query text.
        """INSERT INTO google_connections (user_id, google_subject, token_ciphertext)
           VALUES (%s, 'test-subject', %s)""",
        # Use “user_id” in bob and b'synthetic-token-storage' in the operation started above.
        (bob["user_id"], b"synthetic-token-storage"),
    )
    # Save zone info using “Europe/Stockholm” as zone.
    zone = ZoneInfo("Europe/Stockholm")
    # Save date on now using zone on datetime plus timedelta using days set to 40 as meeting date.
    meeting_date = datetime.now(zone).date() + timedelta(days=40)
    # Start a list named created.
    created = []
    # Run setenv using “ASSISTANT_GOOGLE_CALENDAR_ENABLED”.
    monkeypatch.setenv("ASSISTANT_GOOGLE_CALENDAR_ENABLED", "true")
    # Run setattr using assistant.
    monkeypatch.setattr(assistant, "get_provider", lambda: SimpleNamespace(provider_name="ollama"))
    # Run setattr using Google.
    monkeypatch.setattr(google, "_oauth_settings", lambda: ("test-client", "test-secret"))
    # Run setattr using Google.
    monkeypatch.setattr(google, "_connection", lambda _user_id: {"google_subject": "test-subject", "google_email": "calendar@example.test"})
    # Run setattr using Google.
    monkeypatch.setattr(google, "_has_granted_scope", lambda *_args: True)
    # Run setattr using Google.
    monkeypatch.setattr(google, "_fresh_access_token", lambda *_args, **_kwargs: ("test-token", {}))
    # Run setattr using Google.
    monkeypatch.setattr(google, "_google_json", lambda _url, _token: {"items": list(created)})

    # Create event.
    def create_event(url, *, method, headers, body):
        # Fail this check unless “/calendars/primary/events?” appears in URL.
        assert "/calendars/primary/events?" in url
        # Fail this check unless method equals “POST”.
        assert method == "POST"
        # Fail this check unless “Authorization” in headers equals “Bearer test-token”.
        assert headers["Authorization"] == "Bearer test-token"
        # Save loads using body on JSON as event.
        event = json.loads(body)
        # Fail this check unless “dateTime” in “start” in event equals isoformat on replace using hour set to 15 on combine using meeting date, time on min from datetime, zone on datetime.
        assert event["start"]["dateTime"] == datetime.combine(meeting_date, datetime.min.time(), zone).replace(hour=15).isoformat()
        # Fail this check unless “dateTime” in “end” in event equals isoformat on replace using hour set to 16 on combine using meeting date, time on min from datetime, zone on datetime.
        assert event["end"]["dateTime"] == datetime.combine(meeting_date, datetime.min.time(), zone).replace(hour=16).isoformat()
        # Save “https://calendar.google.com/calendar/event?eid=synthetic” as “htmlLink” in event.
        event["htmlLink"] = "https://calendar.google.com/calendar/event?eid=synthetic"
        # Append event to created.
        created.append(event)
        # Return encode on dumps using event on JSON to the caller.
        return json.dumps(event).encode()

    # Run setattr using Google.
    monkeypatch.setattr(google, "_google_request", create_event)
    # Open or temporarily use new context using timezone ID set to key from zone on browser as context for the indented steps, then clean up on exit.
    with browser.new_context(timezone_id=zone.key) as context:
        # Save new page on context as page.
        page = context.new_page()
        # Run sign in using page.
        _sign_in(page, app_url, bob)
        # Save text combining day from meeting date, meeting date as date text.
        date_text = f"{meeting_date.day} {meeting_date:%B %Y}"
        # Send.
        def send(message):
            # Run fill using message.
            page.locator("#assistant-prompt").fill(message)
            # Run click.
            page.get_by_role("button", name="Send message").click()

        # Send using “Can you create a meeting for me?”.
        send("Can you create a meeting for me?")
        # Run to be visible.
        expect(page.get_by_text("Tell me the date and start and end times", exact=False)).to_be_visible()
        # Send using text combining “at 15 o'clock to 16 clock” with date text.
        send(f"{date_text} at 15 o'clock to 16 clock")
        # Run to be visible.
        expect(page.get_by_text("What would you like to name this meeting?", exact=False)).to_be_visible()
        # Send using “test123”.
        send("test123")
        # Save last from get by role using “button” on page as confirm.
        confirm = page.get_by_role("button", name="Confirm and add to Google Calendar").last
        # Run to be visible.
        expect(confirm).to_be_visible()
        # Send using “yes”.
        send("yes")
        # Run to have count using 2.
        expect(page.get_by_text("Review the meeting and confirm to add it to Google Calendar.")).to_have_count(2)
        # Run to have count using 1.
        expect(page.get_by_role("button", name="Confirm and add to Google Calendar")).to_have_count(1)
        # Run to be visible.
        expect(confirm).to_be_visible()
        # Run reload.
        page.reload()
        # Run to be visible.
        expect(confirm).to_be_visible()
        # Run to be visible.
        expect(page.get_by_text("Calendar: your connected primary Google Calendar").last).to_be_visible()
        # Fail this check unless the opposite of created.
        assert not created
        # Run click.
        confirm.click()
        # Run to be visible.
        expect(page.get_by_text("Created in Google Calendar.", exact=True)).to_be_visible()
        # Run to have attribute using “href”.
        expect(page.get_by_role("link", name="Open in Google Calendar")).to_have_attribute("href", created[0]["htmlLink"])
        # Run click.
        page.get_by_role("link", name="View in Company X Calendar").click()
        # Run to contain text using “test123”.
        expect(page.locator("#calendar-event-list")).to_contain_text("test123")
        # Run click.
        page.get_by_role("link", name="Assistant", exact=True).click()
        # Send using “Create a 30-minute meeting tomorrow at 14:00 called P3 Cancellation …”.
        send("Create a 30-minute meeting tomorrow at 14:00 called P3 Cancellation Check.")
        # Save filter using has text set to “P3 Cancellation Check” on locator using “.assistant-calendar-draft” on page as card.
        card = page.locator(".assistant-calendar-draft").filter(has_text="P3 Cancellation Check")
        # Run click.
        card.get_by_role("button", name="Cancel draft").click()
        # Run to contain text using “This meeting draft was cancelled.”.
        expect(card).to_contain_text("This meeting draft was cancelled.")
        # Run reload.
        page.reload()
        # Run to contain text using “This meeting draft was cancelled.”.
        expect(card).to_contain_text("This meeting draft was cancelled.")
        # Run to have count using 0.
        expect(card.get_by_role("button", name="Confirm and add to Google Calendar")).to_have_count(0)
        # Fail this check unless the length of created equals 1.
        assert len(created) == 1



# Check that browser access request approval and execution flow.
def test_browser_access_request_approval_and_execution_flow(
    # Accept browser as browser.
    browser: Browser, app_url: str, make_user, db
):
    # Save make user using “employee” as employee.
    employee = make_user("employee")
    # Save make user using “human_approver” as approver.
    approver = make_user("human_approver")
    # Save “document_id” in one result row from the result of running “SELECT document_id FROM documents WHERE slug = 'synthetic-leadership…” as document ID.
    document_id = db["connection"].execute(
        # Read matching data from the documents table. The WHERE conditions decide which rows qualify.
        "SELECT document_id FROM documents WHERE slug = 'synthetic-leadership-brief'"
    # Use “document_id” in the operation started above.
    ).fetchone()["document_id"]

    # Save new context on browser as employee context.
    employee_context = browser.new_context()
    # Save new page on employee context as employee page.
    employee_page = employee_context.new_page()
    # Run sign in using employee page.
    _sign_in(employee_page, app_url, employee)
    # Fail this check unless is disabled on locator using “#assistant-send” on employee page.
    assert employee_page.locator("#assistant-send").is_disabled()
    # Fail this check unless “Assistant offline” appears in inner text on locator using “#assistant-connection-state” on employee page.
    assert "Assistant offline" in employee_page.locator("#assistant-connection-state").inner_text()
    # Fail this check unless is visible on locator using “[data-page-link="requests"]” on employee page.
    assert employee_page.locator('[data-page-link="requests"]').is_visible()
    # Fail this check unless is hidden on locator using “[data-page-link="approvals"]” on employee page.
    assert employee_page.locator('[data-page-link="approvals"]').is_hidden()

    # Run evaluate.
    employee_page.locator('[data-page-link="approvals"]').evaluate(
        # Use “element => element.setAttribute('href', '#approvals')” in the operation started above.
        "element => element.setAttribute('href', '#approvals')"
    )
    # Run goto using text combining “/#approvals” with app URL.
    employee_page.goto(f"{app_url}/#approvals")
    # Run wait for url using “**/#assistant”.
    employee_page.wait_for_url("**/#assistant")

    # Run click.
    employee_page.locator('[data-page-link="requests"]').click()
    # Run fill using document ID as text.
    employee_page.get_by_label("Synthetic document ID").fill(str(document_id))
    # Run fill.
    employee_page.get_by_label("Business justification").fill(
        # Use “Needed for the synthetic project review exercise.” in the operation started above.
        "Needed for the synthetic project review exercise."
    )
    # Open or temporarily use expect response using a short operation that gives endswith using “/access-requests” on URL from response and method from request from response equals “POST” on employee page as request response for the indented steps, then clean up on exit.
    with employee_page.expect_response(
        # Accept response.
        lambda response: response.url.endswith("/access-requests")
        # Include this condition in the check above.
        and response.request.method == "POST"
    # Use request response in the operation started above.
    ) as request_response:
        # Run click.
        employee_page.get_by_role("button", name="Submit request").click()
    # Save JSON on value from request response as request payload.
    request_payload = request_response.value.json()
    # Save “request_id” in request payload as request ID.
    request_id = request_payload["request_id"]
    # Fail this check unless “status” in request payload equals “pending”.
    assert request_payload["status"] == "pending"
    # Run wait for.
    employee_page.locator("#own-access-requests").get_by_text(request_id).wait_for()

    # Save new context on browser as approver context.
    approver_context = browser.new_context()
    # Save new page on approver context as approver page.
    approver_page = approver_context.new_page()
    # Run sign in using approver page.
    _sign_in(approver_page, app_url, approver)
    # Fail this check unless is visible on locator using “[data-page-link="approvals"]” on approver page.
    assert approver_page.locator('[data-page-link="approvals"]').is_visible()
    # Fail this check unless is visible on locator using “[data-page-link="audit"]” on approver page.
    assert approver_page.locator('[data-page-link="audit"]').is_visible()
    # Run click.
    approver_page.locator('[data-page-link="approvals"]').click()
    # Save filter using has text set to “Needed for the synthetic project review exercise.” on locator using “#approval-queue li” on approver page as queue item.
    queue_item = approver_page.locator("#approval-queue li").filter(
        # Give this call “Needed for the synthetic project review exercise.” for has text.
        has_text="Needed for the synthetic project review exercise."
    )
    # Run wait for.
    queue_item.wait_for(state="visible")
    # Fail this check unless “Synthetic Demo: Leadership Brief” appears in inner text on queue item.
    assert "Synthetic Demo: Leadership Brief" in queue_item.inner_text()
    # Fail this check unless “Needed for the synthetic project review exercise.” appears in inner text on queue item.
    assert "Needed for the synthetic project review exercise." in queue_item.inner_text()
    # Open or temporarily use expect response using a short operation that gives endswith using text combining “/admin/approvals/” with request ID on URL from response on approver page as decision response for the indented steps, then clean up on exit.
    with approver_page.expect_response(
        # Accept response.
        lambda response: response.url.endswith(f"/admin/approvals/{request_id}/decision")
    # Use decision response in the operation started above.
    ) as decision_response:
        # Run click.
        queue_item.get_by_role("button", name="Approve").click()
    # Fail this check unless status from value from decision response equals 200.
    assert decision_response.value.status == 200
    # Run wait for.
    approver_page.locator("#approval-queue li").wait_for(state="detached")

    # Run reload.
    employee_page.reload(wait_until="domcontentloaded")
    # Save filter using has text set to request ID on locator using “#own-access-requests li” on employee page as approved request.
    approved_request = employee_page.locator("#own-access-requests li").filter(
        # Give this call request ID for has text.
        has_text=request_id
    )
    # Save get by role using “button” on approved request as approved button.
    approved_button = approved_request.get_by_role(
        # Give this call “Execute approved access” for name.
        "button", name="Execute approved access"
    )
    # Run wait for.
    approved_button.wait_for(state="visible")
    # Open or temporarily use expect response using a short operation that gives endswith using text combining “/access-requests/” with request ID on URL from response on employee page as execute response for the indented steps, then clean up on exit.
    with employee_page.expect_response(
        # Accept response.
        lambda response: response.url.endswith(f"/access-requests/{request_id}/execute")
    # Use execute response in the operation started above.
    ) as execute_response:
        # Run click.
        approved_button.click()
    # Fail this check unless status from value from execute response equals 200.
    assert execute_response.value.status == 200
    # Run wait for.
    employee_page.locator("#own-access-requests").get_by_text("executed").wait_for()

    # Run click.
    employee_page.locator('[data-page-link="documents"]').click()
    # Run wait for.
    employee_page.locator("#document-list").get_by_text(
        # Use “Synthetic Demo: Leadership Brief” in the operation started above.
        "Synthetic Demo: Leadership Brief"
    # Give this call “visible” for state.
    ).wait_for(state="visible")
    # Run click.
    approver_page.locator('[data-page-link="audit"]').click()
    # Run fill.
    approver_page.get_by_label("Correlation ID (optional)").fill(
        # Use “x-correlation-id” in headers from value from request response in the operation started above.
        request_response.value.headers["x-correlation-id"]
    )
    # Run click.
    approver_page.get_by_role("button", name="Load events").click()
    # Run wait for.
    approver_page.locator("#audit-events").get_by_text("access.request").first.wait_for()

    # Close employee context.
    employee_context.close()
    # Close approver context.
    approver_context.close()


# Check that browser renders document content as text.
def test_browser_renders_document_content_as_text(
    # Accept browser as browser.
    browser: Browser, app_url: str, make_user, db
):
    # Save make user using “employee” as employee.
    employee = make_user("employee")
    # Save a random unique ID as document ID.
    document_id = uuid4()
    # Save text combining “browser-xss-” with hex from document ID as slug.
    slug = f"browser-xss-{document_id.hex}"
    # Save “<img src=x onerror="window.__p3Xss=1"> Browser XSS canary” as title.
    title = '<img src=x onerror="window.__p3Xss=1"> Browser XSS canary'
    # Save “<img src=x onerror="window.__p3Xss=1"> <script>window.__p3Xss=2</scr…” as body.
    body = '<img src=x onerror="window.__p3Xss=1"> <script>window.__p3Xss=2</script>'
    # Run “INSERT INTO documents (document_id, slug, title, body) VALUES (%s, %…”.
    db["connection"].execute(
        # Add a row to the documents table. The driver receives the values for the placeholders separately
        # from the query text.
        "INSERT INTO documents (document_id, slug, title, body) VALUES (%s, %s, %s, %s)",
        # Use a group of 4 items in the operation started above.
        (document_id, slug, title, body),
    )
    # Save “role_id” in one result row from the result of running “SELECT role_id FROM roles WHERE role_key = 'employee'” as employee role.
    employee_role = db["connection"].execute(
        # Read matching data from the roles table. The WHERE conditions decide which rows qualify.
        "SELECT role_id FROM roles WHERE role_key = 'employee'"
    # Use “role_id” in the operation started above.
    ).fetchone()["role_id"]
    # Run “INSERT INTO document_role_grants (document_id, role_id) VALUES (%s, …”.
    db["connection"].execute(
        # Add a row to the document_role_grants table. The driver receives the values for the placeholders
        # separately from the query text.
        "INSERT INTO document_role_grants (document_id, role_id) VALUES (%s, %s)",
        # Use document ID and employee role in the operation started above.
        (document_id, employee_role),
    )
    # Append document ID to “created_documents” in db.
    db["created_documents"].append(document_id)

    # Save new context on browser as context.
    context = browser.new_context()
    # Save new page on context as page.
    page = context.new_page()
    # Run sign in using page.
    _sign_in(page, app_url, employee)
    # Run click.
    page.locator('[data-page-link="documents"]').click()
    # Save filter using has text set to “Browser XSS canary” on locator using “#document-list li” on page as row.
    row = page.locator("#document-list li").filter(has_text="Browser XSS canary")
    # Run wait for.
    row.wait_for(state="visible")
    # Fail this check unless count on locator using “img, script, svg” on row equals 0.
    assert row.locator("img, script, svg").count() == 0
    # Open or temporarily use expect response using a short operation that gives endswith using text combining “/documents/” with document ID on URL from response on page as detail response for the indented steps, then clean up on exit.
    with page.expect_response(lambda response: response.url.endswith(f"/documents/{document_id}")) as detail_response:
        # Run click.
        row.get_by_role("button", name="Open").click()
    # Fail this check unless status from value from detail response equals 200.
    assert detail_response.value.status == 200
    # Run wait for.
    page.locator("#document-detail-body").wait_for(state="visible")
    # Run to have text using body.
    expect(page.locator("#document-detail-body")).to_have_text(body)
    # Fail this check unless inner text on locator using “#document-detail-body” on page equals body.
    assert page.locator("#document-detail-body").inner_text() == body
    # Fail this check unless count on locator using “#document-detail-body img, #document-detail-body script” on page equals 0.
    assert page.locator("#document-detail-body img, #document-detail-body script").count() == 0
    # Close context.
    context.close()
