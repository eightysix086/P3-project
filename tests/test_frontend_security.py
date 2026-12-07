# These cases read the JavaScript to check how the page renders returned data and build requests. A
# separate HTTP check verifies security headers sent with the page.

"""Check source-level frontend sinks keep untrusted ticket data rendered as text.

These lightweight assertions read the application JavaScript and inspect renderer
function bodies; they do not start a browser or execute DOM code.
"""

# Bring in path for handling file and folder paths.
from pathlib import Path

# Bring in test client for receiving web requests and sending responses.
from fastapi.testclient import TestClient


# Save item at position 1 in parents from resolve on a filesystem path using file (counting from zero) as root.
ROOT = Path(__file__).resolve().parents[1]


# Work with function region.
def _function_region(source: str, name: str) -> str:
    # Save index using text combining “function” with name on source as start.
    start = source.index(f"function {name}(")
    # Save find using the multiline text below, start plus 1 on source as next sync.
    next_sync = source.find("\nfunction ", start + 1)
    # Save find using the multiline text below, start plus 1 on source as next async.
    next_async = source.find("\nasync function ", start + 1)
    # Save index for each index in next sync and next async where index is at least 0 as candidates.
    candidates = [index for index in (next_sync, next_async) if index >= 0]
    # Save min using candidates when candidates, otherwise the length of source as end.
    end = min(candidates) if candidates else len(source)
    # Return the part of source from start up to end to the caller.
    return source[start:end]


# Check that ticket renderers use text sinks for untrusted values.
def test_ticket_renderers_use_text_sinks_for_untrusted_values():
    # Save read text using encoding set to “utf-8” on root divided by “app.js” as source.
    source = (ROOT / "app.js").read_text(encoding="utf-8")
    # Repeat these steps for each function name in “renderTicketList” and “renderComments” and “selectTicket”.
    for function_name in ("renderTicketList", "renderComments", "selectTicket"):
        # Save function region using source, function name as region.
        region = _function_region(source, function_name)
        # Fail this check unless “.textContent =” appears in region.
        assert ".textContent =" in region
        # Fail this check unless “innerHTML” is missing from region.
        assert "innerHTML" not in region
        # Fail this check unless “insertAdjacentHTML” is missing from region.
        assert "insertAdjacentHTML" not in region
        # Fail this check unless “document.write(” is missing from region.
        assert "document.write(" not in region
    # Fail this check unless “subject.textContent = ticket.subject” appears in function region using source, “renderTicketList”.
    assert "subject.textContent = ticket.subject" in _function_region(source, "renderTicketList")
    # Fail this check unless “body.textContent = comment.body” appears in function region using source, “renderComments”.
    assert "body.textContent = comment.body" in _function_region(source, "renderComments")
    # Fail this check unless “description.textContent = ticket.description” appears in function region using source, “selectTicket”.
    assert "description.textContent = ticket.description" in _function_region(source, "selectTicket")


# Check that document renderers use text sinks for untrusted values.
def test_document_renderers_use_text_sinks_for_untrusted_values():
    # Save read text using encoding set to “utf-8” on root divided by “app.js” as source.
    source = (ROOT / "app.js").read_text(encoding="utf-8")
    # Repeat these steps for each function name in “renderP3Documents” and “renderDriveDocuments” and “openDocumentDetail”.
    for function_name in ("renderP3Documents", "renderDriveDocuments", "openDocumentDetail"):
        # Save function region using source, function name as region.
        region = _function_region(source, function_name)
        # Fail this check unless “.textContent =” appears in region.
        assert ".textContent =" in region
        # Fail this check unless “innerHTML” is missing from region.
        assert "innerHTML" not in region
        # Fail this check unless “insertAdjacentHTML” is missing from region.
        assert "insertAdjacentHTML" not in region
        # Fail this check unless “document.write(” is missing from region.
        assert "document.write(" not in region
    # Fail this check unless “title.textContent = item.title” appears in function region using source, “renderP3Documents”.
    assert "title.textContent = item.title" in _function_region(source, "renderP3Documents")
    # Fail this check unless “excerpt.textContent = item.excerpt” appears in function region using source, “renderP3Documents”.
    assert "excerpt.textContent = item.excerpt" in _function_region(source, "renderP3Documents")
    # Fail this check unless “bodyNode.textContent = result.body” appears in function region using source, “openDocumentDetail”.
    assert "bodyNode.textContent = result.body" in _function_region(source, "openDocumentDetail")


# Check that ticket and document content is not used in executable markup.
def test_ticket_and_document_content_is_not_used_in_executable_markup():
    # Save read text using encoding set to “utf-8” on root divided by “app.js” as source.
    source = (ROOT / "app.js").read_text(encoding="utf-8")
    # Save a group of 4 items as unsafe sinks.
    unsafe_sinks = ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write(")
    # Repeat these steps for each sink in unsafe sinks.
    for sink in unsafe_sinks:
        # Fail this check unless sink is missing from source.
        assert sink not in source


# Check that assistant answer and source rendering uses safe text sinks.
def test_assistant_answer_and_source_rendering_uses_safe_text_sinks():
    # Save read text using encoding set to “utf-8” on root divided by “app.js” as source.
    source = (ROOT / "app.js").read_text(encoding="utf-8")
    # Save function region using source, “renderAssistantResult” as region.
    region = _function_region(source, "renderAssistantResult")
    # Fail this check unless “.textContent = message” appears in region.
    assert ".textContent = message" in region
    # Fail this check unless “.textContent = answer” appears in region.
    assert ".textContent = answer" in region
    # Fail this check unless “const label = `${prefix}: ${source.label} (${source.id})`” appears in region.
    assert "const label = `${prefix}: ${source.label} (${source.id})`" in region
    # Fail this check unless “item.textContent = label” appears in region.
    assert "item.textContent = label" in region
    # Fail this check unless “innerHTML” is missing from region.
    assert "innerHTML" not in region
    # Fail this check unless “insertAdjacentHTML” is missing from region.
    assert "insertAdjacentHTML" not in region
    # Fail this check unless “document.write(” is missing from region.
    assert "document.write(" not in region


# Check that assistant frontend sends the active chat ID without client history.
def test_assistant_frontend_sends_the_active_chat_id_without_client_history():
    # Save read text using encoding set to “utf-8” on root divided by “app.js” as source.
    source = (ROOT / "app.js").read_text(encoding="utf-8")
    # Save function region using source, “submitAssistantMessage” as region.
    region = _function_region(source, "submitAssistantMessage")
    # Fail this check unless “conversation_id: activeAssistantChatId” appears in region.
    assert "conversation_id: activeAssistantChatId" in region
    # Fail this check unless “time_zone: Intl.DateTimeFormat().resolvedOptions().timeZone” appears in region.
    assert "time_zone: Intl.DateTimeFormat().resolvedOptions().timeZone" in region
    # Fail this check unless “body: JSON.stringify(assistantRequestPayload)” appears in region.
    assert "body: JSON.stringify(assistantRequestPayload)" in region
    # Fail this check unless “assistantRequestPayload.context_google_doc_ids = assistantGoogleCont…” appears in region.
    assert "assistantRequestPayload.context_google_doc_ids = assistantGoogleContextDocIds" in region
    # Fail this check unless “history” is missing from region.
    assert "history" not in region
    # Fail this check unless “previous_response_id” is missing from region.
    assert "previous_response_id" not in region
    # Fail this check unless “renderAssistantResult” appears in region.
    assert "renderAssistantResult" in region


# Check that access approval and audit views use text rendering and permission gates.
def test_access_approval_and_audit_views_use_text_rendering_and_permission_gates():
    # Save read text using encoding set to “utf-8” on root divided by “app.js” as source.
    source = (ROOT / "app.js").read_text(encoding="utf-8")
    # Repeat these steps for each function name in “loadOwnAccessRequests” and “loadApprovalQueue” and “loadAuditEvents”.
    for function_name in ("loadOwnAccessRequests", "loadApprovalQueue", "loadAuditEvents"):
        # Save function region using source, function name as region.
        region = _function_region(source, function_name)
        # Fail this check unless “.textContent =” appears in region.
        assert ".textContent =" in region
        # Fail this check unless “innerHTML” is missing from region.
        assert "innerHTML" not in region
        # Fail this check unless “insertAdjacentHTML” is missing from region.
        assert "insertAdjacentHTML" not in region
    # Fail this check unless “data-permission-link” appears in read text using encoding set to “utf-8” on root divided by “index.html”.
    assert "data-permission-link" in (ROOT / "index.html").read_text(encoding="utf-8")
    # Fail this check unless “"action_approval.review"” appears in source.
    assert '"action_approval.review"' in source
    # Fail this check unless “"audit.read"” appears in source.
    assert '"audit.read"' in source


# Check that web shell sets browser security headers.
def test_web_shell_sets_browser_security_headers():
    # Use app from the project’s main file.
    from app.main import app

    # Open or temporarily use test client using app as client for the indented steps, then clean up on exit.
    with TestClient(app) as client:
        # Save a GET request from client to “/” as response.
        response = client.get("/")

    # Expect HTTP 200, which means this request succeeded and can return a response body.
    assert response.status_code == 200
    # Fail this check unless “X-Content-Type-Options” in headers from response equals “nosniff”.
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    # Fail this check unless “X-Frame-Options” in headers from response equals “DENY”.
    assert response.headers["X-Frame-Options"] == "DENY"
    # Fail this check unless “Referrer-Policy” in headers from response equals “no-referrer”.
    assert response.headers["Referrer-Policy"] == "no-referrer"
    # Save “Content-Security-Policy” in headers from response as csp.
    csp = response.headers["Content-Security-Policy"]
    # Fail this check unless “default-src 'self'” appears in csp.
    assert "default-src 'self'" in csp
    # Fail this check unless “object-src 'none'” appears in csp.
    assert "object-src 'none'" in csp
    # Fail this check unless “frame-ancestors 'none'” appears in csp.
    assert "frame-ancestors 'none'" in csp
    # Fail this check unless “script-src 'self'” appears in csp.
    assert "script-src 'self'" in csp
