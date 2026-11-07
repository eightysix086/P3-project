"""Run browser-level checks for the local demo's authentication and access flows.

Playwright connects to a locally started application, uses only synthetic demo
accounts, and asserts rendered ordering, approval behavior, and text-safe document
content from the user's visible interface.
"""

from __future__ import annotations

import os
import socket
import time
from pathlib import Path
from threading import Thread
from uuid import uuid4

import pytest

from playwright.sync_api import Browser, Page, sync_playwright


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
    employee_page.evaluate("window.location.hash = '#approvals'")
    employee_page.wait_for_function("window.location.hash === '#assistant'")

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
    page.wait_for_function(
        "expected => document.querySelector('#document-detail-body').textContent === expected",
        arg=body,
    )
    assert page.locator("#document-detail-body").inner_text() == body
    assert page.locator("#document-detail-body img, #document-detail-body script").count() == 0
    assert page.evaluate("window.__p3Xss") is None
    context.close()
