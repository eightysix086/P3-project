"""Run browser-level checks for the local demo's authentication and access flows.

Playwright connects to a locally started application, uses only synthetic demo
accounts, and asserts rendered ordering, approval behavior, and text-safe document
content from the user's visible interface.
"""

from __future__ import annotations

import json
import os
import socket
import time
from pathlib import Path
from threading import Thread
from uuid import uuid4

import pytest

from playwright.sync_api import Browser, Page, expect, sync_playwright


pytestmark = pytest.mark.database
ROOT = Path(__file__).resolve().parents[1]


def _chrome_executable() -> Path | None:
    configured = os.environ.get("P3_CHROME_EXECUTABLE")
    candidates = [
        Path(configured) if configured else None,
        Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
        / "Google/Chrome/Application/chrome.exe",
        Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
        / "Microsoft/Edge/Application/msedge.exe",
    ]
    return next((path for path in candidates if path and path.is_file()), None)


@pytest.fixture(scope="module")
def browser() -> Browser:
    executable = _chrome_executable()
    if executable is None:
        pytest.skip("Set P3_CHROME_EXECUTABLE or install Chrome/Edge to run browser tests.")
    with sync_playwright() as playwright:
        instance = playwright.chromium.launch(
            executable_path=str(executable),
            headless=True,
            args=["--no-sandbox", "--disable-dev-shm-usage"],
        )
        yield instance
        instance.close()


@pytest.fixture
def app_url():
    import uvicorn
    from app.main import app

    listening_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listening_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    listening_socket.bind(("127.0.0.1", 0))
    listening_socket.listen(128)
    listening_socket.setblocking(False)
    port = listening_socket.getsockname()[1]
    server = uvicorn.Server(
        uvicorn.Config(app, log_level="error", access_log=False, lifespan="on")
    )
    thread = Thread(target=server.run, kwargs={"sockets": [listening_socket]}, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started and thread.is_alive() and time.monotonic() < deadline:
        time.sleep(0.05)
    if not server.started:
        server.should_exit = True
        thread.join(timeout=5)
        listening_socket.close()
        raise RuntimeError("FastAPI test server did not start.")
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        listening_socket.close()


def _sign_in(page: Page, base_url: str, user: dict) -> None:
    page.goto(base_url, wait_until="domcontentloaded")
    page.get_by_label("Account name").fill(user["identity_subject"])
    page.get_by_label("Password").fill(user["password"])
    page.get_by_role("button", name="Sign in").click()
    page.get_by_role("heading", name="How can I help?").wait_for(state="visible")


def test_browser_demo_login_cards_show_group_members_in_requested_order(browser: Browser, app_url: str):
    page = browser.new_page()
    page.goto(app_url, wait_until="domcontentloaded")
    cards = page.locator(".demo-account-card")
    assert cards.count() == 3
    expected = [
        ("Bob", "CEO Demo", "administrator.demo", "Administrator"),
        ("John", "Employee Demo", "employee.demo", "Employee"),
        ("Michael", "Support Demo", "support.demo", "Support"),
    ]
    for index, (name, title, identity, role) in enumerate(expected):
        card = cards.nth(index)
        assert card.locator(".demo-account-name").inner_text() == name
        assert card.locator(".demo-account-subtitle").inner_text() == title
        assert card.locator(".demo-account-identity").inner_text() == identity
        assert card.locator(".role-chip").inner_text() == role
        assert card.locator(".demo-account-description").inner_text().strip()
        card.click()
        assert page.locator("#login-identity").input_value() == identity
    page.close()


def test_browser_selecting_google_doc_by_title_adds_it_to_p3(
    browser: Browser, app_url: str, make_user
):
    employee = make_user("employee")
    google_doc = {
        "file_id": "synthetic-drive-doc-123",
        "name": "Test fra Yousef",
        "mime_type": "application/vnd.google-apps.document",
        "modified_time": "2026-12-01T10:00:00Z",
    }
    selected = False

    def google_status(route):
        route.fulfill(
            json={
                "oauth_configured": True,
                "picker_configured": False,
                "connected": True,
                "account_email": "employee.demo@example.test",
                "drive_scope_missing": False,
                "calendar_scope_missing": False,
            }
        )

    def available_files(route):
        route.fulfill(json={"items": [google_doc], "next_page_token": None})

    def selected_files(route):
        nonlocal selected
        if route.request.method == "POST":
            payload = json.loads(route.request.post_data or "{}")
            assert payload == {"file_id": google_doc["file_id"]}
            selected = True
            route.fulfill(
                status=201,
                json={"file_id": google_doc["file_id"], "name": google_doc["name"]},
            )
            return
        items = [{**google_doc, "source": "Your Google Drive"}] if selected else []
        route.fulfill(json={"items": items})

    context = browser.new_context()
    page = context.new_page()
    page.route("**/google/status", google_status)
    page.route("**/google/drive/available-files**", available_files)
    page.route("**/google/drive/files", selected_files)
    _sign_in(page, app_url, employee)
    page.locator('[data-page-link="documents"]').click()
    page.get_by_role("button", name="Choose a document from your Drive").click()
    choice = page.get_by_role("button", name="Add Test fra Yousef to P3")
    choice.wait_for(state="visible")

    with page.expect_response(
        lambda response: response.url.endswith("/google/drive/files")
        and response.request.method == "POST"
    ) as selection_response:
        choice.click()

    assert selection_response.value.status == 201
    page.locator("#drive-document-list").get_by_text("Test fra Yousef").wait_for()
    already_added = page.get_by_role(
        "button", name="Test fra Yousef, already added to P3"
    )
    already_added.wait_for(state="visible")
    assert already_added.is_disabled()
    context.close()


def test_browser_assistant_keeps_same_page_history_and_has_enabled_hover_feedback(
    browser: Browser, app_url: str, make_user
):
    employee = make_user("employee")
    context = browser.new_context()
    page = context.new_page()
    replies = iter(("First synthetic answer.", "Second synthetic answer."))
    request_payloads = []
    source = {
        "type": "google_document",
        "id": "synthetic-selected-doc",
        "label": "Synthetic selected document",
        "url": "https://docs.google.com/document/d/synthetic-selected-doc/edit",
    }

    page.route(
        "**/assistant/status",
        lambda route: route.fulfill(
            json={
                "available": True,
                "provider": "ollama",
                "google_docs_available": True,
                "google_calendar_available": False,
            }
        ),
    )

    def answer(route):
        payload = json.loads(route.request.post_data or "{}")
        request_payloads.append(payload)
        answer_text = next(replies)
        route.fulfill(
            json={
                "answer": answer_text,
                "sources": [source] if answer_text.startswith("First") else [],
                "result_count": 1 if answer_text.startswith("First") else 0,
            }
        )

    page.route("**/assistant/ask", answer)
    _sign_in(page, app_url, employee)
    page.get_by_text("Assistant ready", exact=True).wait_for()

    prompt = page.locator("#assistant-prompt")
    send = page.locator("#assistant-send")
    prompt.fill("First question")
    assert not send.is_disabled()
    send.hover()
    assert send.evaluate("element => getComputedStyle(element).cursor") == "pointer"
    expect(send).to_have_css("background-color", "rgb(6, 109, 107)")

    send.click()
    page.get_by_text("First synthetic answer.").wait_for()
    prompt.fill("Second question")
    prompt.press("Shift+Enter")
    assert prompt.input_value() == "Second question\n"
    assert len(request_payloads) == 1
    prompt.type("with detail")
    prompt.press("Enter")
    page.get_by_text("Second synthetic answer.").wait_for()

    transcript = page.locator("#assistant-transcript")
    assert transcript.get_by_text("First question", exact=True).is_visible()
    assert transcript.get_by_text("First synthetic answer.", exact=True).is_visible()
    assert transcript.locator(".assistant-turn").nth(1).inner_text() == "Second question\nwith detail"
    assert transcript.get_by_text("Second synthetic answer.", exact=True).is_visible()
    assert transcript.locator(".assistant-exchange").count() == 2
    assert request_payloads[1]["message"] == "Second question\nwith detail"
    assert request_payloads[1]["context_google_doc_ids"] == ["synthetic-selected-doc"]
    assert "saved to this local P3 database" in page.locator("#assistant-connection-note").inner_text()
    context.close()


def test_browser_chat_history_can_switch_create_and_delete(browser: Browser, app_url: str, make_user):
    employee = make_user("employee")
    context = browser.new_context()
    page = context.new_page()
    old_id = "00000000-0000-4000-8000-000000000001"
    new_id = "00000000-0000-4000-8000-000000000002"
    deleted = []
    ask_requests = []
    chats = [{"conversation_id": old_id, "title": "Saved recipe", "created_at": "2026-12-01T10:00:00+00:00", "updated_at": "2026-12-01T10:00:00+00:00"}]

    def chat_api(route):
        path = route.request.url.split("/assistant/chats", 1)[-1]
        if route.request.method == "GET" and path == "":
            route.fulfill(json={"items": chats})
        elif route.request.method == "GET" and path == f"/{old_id}":
            route.fulfill(json={"conversation": {**chats[0], "conversation_id": old_id}, "messages": [
                {"message_id": "m1", "role": "user", "content": "Give me a recipe", "sources": [], "created_at": "2026-12-01T10:00:00+00:00"},
                {"message_id": "m2", "role": "assistant", "content": "A synthetic recipe.", "sources": [], "created_at": "2026-12-01T10:00:01+00:00"},
            ]})
        elif route.request.method == "GET" and path == f"/{new_id}":
            route.fulfill(json={"conversation": {"conversation_id": new_id, "title": "New chat", "created_at": "2026-12-04T10:00:00+00:00", "updated_at": "2026-12-04T10:00:00+00:00"}, "messages": []})
        elif route.request.method == "POST":
            chats.insert(0, {"conversation_id": new_id, "title": "New chat", "created_at": "2026-12-04T10:00:00+00:00", "updated_at": "2026-12-04T10:00:00+00:00"})
            route.fulfill(json=chats[0])
        elif route.request.method == "DELETE":
            deleted.append(path)
            route.fulfill(status=204, body="")
        else:
            route.fulfill(status=404, json={"detail": "Not found"})

    page.route("**/assistant/status", lambda route: route.fulfill(json={"available": True, "provider": "ollama", "google_docs_available": False, "google_calendar_available": False}))
    page.route("**/assistant/chats**", chat_api)

    def assistant_answer(route):
        ask_requests.append(json.loads(route.request.post_data or "{}"))
        route.fulfill(json={"answer": "A follow-up answer.", "sources": [], "result_count": 0, "conversation_id": new_id})

    page.route("**/assistant/ask", assistant_answer)
    _sign_in(page, app_url, employee)
    assert page.locator("#assistant-chat-list").evaluate("element => Boolean(element.closest('.sidebar'))")
    page.get_by_text("A synthetic recipe.", exact=True).wait_for()
    page.get_by_role("button", name="New chat").click()
    expect(page.locator("#assistant-transcript .assistant-exchange")).to_have_count(0)
    page.locator("#assistant-prompt").fill("Another subject")
    page.locator("#assistant-prompt").press("Enter")
    page.get_by_text("A follow-up answer.", exact=True).wait_for()
    assert ask_requests[0]["conversation_id"] == new_id
    assert page.locator("#assistant-prompt").input_value() == ""
    page.get_by_role("button", name="Saved recipe", exact=True).click()
    page.get_by_text("A synthetic recipe.", exact=True).wait_for()
    assert page.locator("#assistant-transcript .assistant-exchange").count() == 1
    page.get_by_role("button", name="More options for Saved recipe").hover()
    more = page.get_by_role("button", name="More options for Saved recipe")
    assert more.is_visible()
    more.click()
    page.once("dialog", lambda dialog: dialog.accept())
    page.get_by_role("menuitem", name="Delete chat").click()
    expect(page.get_by_role("button", name="Saved recipe", exact=True)).to_have_count(0)
    assert deleted == [f"/{old_id}"]
    context.close()


def test_browser_access_request_approval_and_execution_flow(
    browser: Browser, app_url: str, make_user, db
):
    employee = make_user("employee")
    approver = make_user("human_approver")
    document_id = db["connection"].execute(
        "SELECT document_id FROM documents WHERE slug = 'synthetic-leadership-brief'"
    ).fetchone()["document_id"]

    employee_context = browser.new_context()
    employee_page = employee_context.new_page()
    _sign_in(employee_page, app_url, employee)
    assert employee_page.locator("#assistant-send").is_disabled()
    assert "Assistant offline" in employee_page.locator("#assistant-connection-state").inner_text()
    assert employee_page.locator('[data-page-link="requests"]').is_visible()
    assert employee_page.locator('[data-page-link="approvals"]').is_hidden()

    employee_page.locator('[data-page-link="approvals"]').evaluate(
        "element => element.setAttribute('href', '#approvals')"
    )
    employee_page.goto(f"{app_url}/#approvals")
    employee_page.wait_for_url("**/#assistant")

    employee_page.locator('[data-page-link="requests"]').click()
    employee_page.get_by_label("Synthetic document ID").fill(str(document_id))
    employee_page.get_by_label("Business justification").fill(
        "Needed for the synthetic project review exercise."
    )
    with employee_page.expect_response(
        lambda response: response.url.endswith("/access-requests")
        and response.request.method == "POST"
    ) as request_response:
        employee_page.get_by_role("button", name="Submit request").click()
    request_payload = request_response.value.json()
    request_id = request_payload["request_id"]
    assert request_payload["status"] == "pending"
    employee_page.locator("#own-access-requests").get_by_text(request_id).wait_for()

    approver_context = browser.new_context()
    approver_page = approver_context.new_page()
    _sign_in(approver_page, app_url, approver)
    assert approver_page.locator('[data-page-link="approvals"]').is_visible()
    assert approver_page.locator('[data-page-link="audit"]').is_visible()
    approver_page.locator('[data-page-link="approvals"]').click()
    queue_item = approver_page.locator("#approval-queue li").filter(
        has_text="Needed for the synthetic project review exercise."
    )
    queue_item.wait_for(state="visible")
    assert "Synthetic Demo: Leadership Brief" in queue_item.inner_text()
    assert "Needed for the synthetic project review exercise." in queue_item.inner_text()
    with approver_page.expect_response(
        lambda response: response.url.endswith(f"/admin/approvals/{request_id}/decision")
    ) as decision_response:
        queue_item.get_by_role("button", name="Approve").click()
    assert decision_response.value.status == 200
    approver_page.locator("#approval-queue li").wait_for(state="detached")

    employee_page.reload(wait_until="domcontentloaded")
    approved_request = employee_page.locator("#own-access-requests li").filter(
        has_text=request_id
    )
    approved_button = approved_request.get_by_role(
        "button", name="Execute approved access"
    )
    approved_button.wait_for(state="visible")
    with employee_page.expect_response(
        lambda response: response.url.endswith(f"/access-requests/{request_id}/execute")
    ) as execute_response:
        approved_button.click()
    assert execute_response.value.status == 200
    employee_page.locator("#own-access-requests").get_by_text("executed").wait_for()

    employee_page.locator('[data-page-link="documents"]').click()
    employee_page.locator("#document-list").get_by_text(
        "Synthetic Demo: Leadership Brief"
    ).wait_for(state="visible")
    approver_page.locator('[data-page-link="audit"]').click()
    approver_page.get_by_label("Correlation ID (optional)").fill(
        request_response.value.headers["x-correlation-id"]
    )
    approver_page.get_by_role("button", name="Load events").click()
    approver_page.locator("#audit-events").get_by_text("access.request").first.wait_for()

    employee_context.close()
    approver_context.close()


def test_browser_renders_document_content_as_text(
    browser: Browser, app_url: str, make_user, db
):
    employee = make_user("employee")
    document_id = uuid4()
    slug = f"browser-xss-{document_id.hex}"
    title = '<img src=x onerror="window.__p3Xss=1"> Browser XSS canary'
    body = '<img src=x onerror="window.__p3Xss=1"> <script>window.__p3Xss=2</script>'
    db["connection"].execute(
        "INSERT INTO documents (document_id, slug, title, body) VALUES (%s, %s, %s, %s)",
        (document_id, slug, title, body),
    )
    employee_role = db["connection"].execute(
        "SELECT role_id FROM roles WHERE role_key = 'employee'"
    ).fetchone()["role_id"]
    db["connection"].execute(
        "INSERT INTO document_role_grants (document_id, role_id) VALUES (%s, %s)",
        (document_id, employee_role),
    )
    db["created_documents"].append(document_id)

    context = browser.new_context()
    page = context.new_page()
    _sign_in(page, app_url, employee)
    page.locator('[data-page-link="documents"]').click()
    row = page.locator("#document-list li").filter(has_text="Browser XSS canary")
    row.wait_for(state="visible")
    assert row.locator("img, script, svg").count() == 0
    with page.expect_response(lambda response: response.url.endswith(f"/documents/{document_id}")) as detail_response:
        row.get_by_role("button", name="Open").click()
    assert detail_response.value.status == 200
    page.locator("#document-detail-body").wait_for(state="visible")
    expect(page.locator("#document-detail-body")).to_have_text(body)
    assert page.locator("#document-detail-body").inner_text() == body
    assert page.locator("#document-detail-body img, #document-detail-body script").count() == 0
    context.close()
