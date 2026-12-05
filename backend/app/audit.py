"""Minimal append-only security audit writes for authorized retrieval."""

from __future__ import annotations

from typing import Literal
from uuid import UUID, uuid4

from psycopg import Connection


AuditOperation = Literal[
    "ticket.search",
    "ticket.read",
    "ticket.assign",
    "document.search",
    "document.read",
    "assistant.request",
    "assistant.tool.search_tickets",
    "assistant.tool.get_ticket",
    "assistant.tool.search_documents",
    "assistant.tool.get_document",
    "assistant.tool.request_access",
    "assistant.tool.unknown",
    "assistant.tool.list_google_docs",
    "assistant.tool.search_google_docs",
    "assistant.tool.get_google_doc",
    "assistant.tool.read_calendar",
    "assistant.tool.draft_calendar_event",
    "assistant.chat.create",
    "assistant.chat.list",
    "assistant.chat.read",
    "assistant.chat.delete",
    "google.calendar.create",
    "access.request",
    "approval.review",
    "access.execute",
    "audit.read",
    "authentication.login",
    "authentication.logout",
]
AuditOutcome = Literal["success", "denied", "error"]
AuditTargetType = Literal["ticket", "document", "access_request", "user", "assistant_chat"] | None
AuditReason = Literal[
    "permission_denied",
    "not_found_or_out_of_scope",
    "retrieval_error",
    "assistant_disabled",
    "provider_error",
    "invalid_tool_call",
    "tool_limit",
    "tool_error",
    "empty_response",
    "request_expired",
    "approval_expired",
    "digest_mismatch",
    "self_approval",
    "rate_limited",
] | None


def append_retrieval_event(
    connection: Connection,
    *,
    correlation_id: UUID,
    actor_user_id: UUID,
    operation_key: AuditOperation,
    outcome: AuditOutcome,
    result_count: int,
    target_type: AuditTargetType = None,
    target_id: UUID | None = None,
    reason_code: AuditReason = None,
) -> UUID:
    """Insert one minimized event. There are intentionally no update/delete helpers."""
    event_id = uuid4()
    # Use the server-side database here so authorization and response data follow the persisted state.
    connection.execute(
        """
        INSERT INTO security_audit_events (
            event_id, correlation_id, actor_user_id, operation_key,
            target_type, target_id, outcome, result_count, reason_code
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            event_id,
            correlation_id,
            actor_user_id,
            operation_key,
            target_type,
            target_id,
            outcome,
            result_count,
            reason_code,
        ),
    )
    return event_id
