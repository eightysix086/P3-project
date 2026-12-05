"""Check source-level frontend sinks keep untrusted ticket data rendered as text.

These lightweight assertions read the application JavaScript and inspect renderer
function bodies; they do not start a browser or execute DOM code.
"""

from pathlib import Path

from fastapi.testclient import TestClient


ROOT = Path(__file__).resolve().parents[1]


def _function_region(source: str, name: str) -> str:
    start = source.index(f"function {name}(")
    next_sync = source.find("\nfunction ", start + 1)
    next_async = source.find("\nasync function ", start + 1)
    candidates = [index for index in (next_sync, next_async) if index >= 0]
    end = min(candidates) if candidates else len(source)
    return source[start:end]


def test_ticket_renderers_use_text_sinks_for_untrusted_values():
    source = (ROOT / "app.js").read_text(encoding="utf-8")
    for function_name in ("renderTicketList", "renderComments", "selectTicket"):
        region = _function_region(source, function_name)
        assert ".textContent =" in region
        assert "innerHTML" not in region
        assert "insertAdjacentHTML" not in region
        assert "document.write(" not in region
    assert "subject.textContent = ticket.subject" in _function_region(source, "renderTicketList")
    assert "body.textContent = comment.body" in _function_region(source, "renderComments")
    assert "description.textContent = ticket.description" in _function_region(source, "selectTicket")


def test_document_renderers_use_text_sinks_for_untrusted_values():
    source = (ROOT / "app.js").read_text(encoding="utf-8")
    for function_name in ("renderP3Documents", "renderDriveDocuments", "openDocumentDetail"):
        region = _function_region(source, function_name)
        assert ".textContent =" in region
        assert "innerHTML" not in region
        assert "insertAdjacentHTML" not in region
        assert "document.write(" not in region
    assert "title.textContent = item.title" in _function_region(source, "renderP3Documents")
    assert "excerpt.textContent = item.excerpt" in _function_region(source, "renderP3Documents")
    assert "bodyNode.textContent = result.body" in _function_region(source, "openDocumentDetail")


def test_ticket_and_document_content_is_not_used_in_executable_markup():
    source = (ROOT / "app.js").read_text(encoding="utf-8")
    unsafe_sinks = ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write(")
    for sink in unsafe_sinks:
        assert sink not in source


def test_assistant_answer_and_source_rendering_uses_safe_text_sinks():
    source = (ROOT / "app.js").read_text(encoding="utf-8")
    region = _function_region(source, "renderAssistantResult")
    assert ".textContent = message" in region
    assert ".textContent = answer" in region
    assert "const label = `${prefix}: ${source.label} (${source.id})`" in region
    assert "item.textContent = label" in region
    assert "innerHTML" not in region
    assert "insertAdjacentHTML" not in region
    assert "document.write(" not in region


def test_assistant_frontend_sends_the_active_chat_id_without_client_history():
    source = (ROOT / "app.js").read_text(encoding="utf-8")
    region = _function_region(source, "submitAssistantMessage")
    assert "const assistantRequestPayload = { message, conversation_id: activeAssistantChatId }" in region
    assert "body: JSON.stringify(assistantRequestPayload)" in region
    assert "assistantRequestPayload.context_google_doc_ids = assistantGoogleContextDocIds" in region
    assert "history" not in region
    assert "previous_response_id" not in region
    assert "renderAssistantResult" in region


def test_access_approval_and_audit_views_use_text_rendering_and_permission_gates():
    source = (ROOT / "app.js").read_text(encoding="utf-8")
    for function_name in ("loadOwnAccessRequests", "loadApprovalQueue", "loadAuditEvents"):
        region = _function_region(source, function_name)
        assert ".textContent =" in region
        assert "innerHTML" not in region
        assert "insertAdjacentHTML" not in region
    assert "data-permission-link" in (ROOT / "index.html").read_text(encoding="utf-8")
    assert '"action_approval.review"' in source
    assert '"audit.read"' in source


def test_web_shell_sets_browser_security_headers():
    from app.main import app

    with TestClient(app) as client:
        response = client.get("/")

    assert response.status_code == 200
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "no-referrer"
    csp = response.headers["Content-Security-Policy"]
    assert "default-src 'self'" in csp
    assert "object-src 'none'" in csp
    assert "frame-ancestors 'none'" in csp
    assert "script-src 'self'" in csp
