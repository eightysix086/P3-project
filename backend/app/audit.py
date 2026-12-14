# An audit event describes a security-relevant action, who attempted it, what it affected and how it ended.
# Several modules use this shared writer. A request tracking ID lets a reviewer connect related events,
# such as a browser request and the lookups performed for it.

"""Minimal append-only security audit writes for authorized retrieval."""

# Bring in annotations for allowing type descriptions to be resolved later.
from __future__ import annotations

# Bring in literal for describing what kind of values the code expects.
from typing import Literal
# Bring in uuid, a random unique ID for working with unique IDs.
from uuid import UUID, uuid4

# Bring in connection for communicating with PostgreSQL.
from psycopg import Connection


# Save a group of 35 items in literal as audit operation.
AuditOperation = Literal[
    # Use a group of 35 items in the operation started above.
    "ticket.search",
    # Use “ticket.read” in the operation started above.
    "ticket.read",
    # Use “ticket.assign” in the operation started above.
    "ticket.assign",
    # Use “ticket.create” in the operation started above.
    "ticket.create",
    # Use “ticket.comment” in the operation started above.
    "ticket.comment",
    # Use “ticket.review” in the operation started above.
    "ticket.review",
    # Use “document.search” in the operation started above.
    "document.search",
    # Use “document.read” in the operation started above.
    "document.read",
    # Use “document.create” in the operation started above.
    "document.create",
    # Use “document.publish” in the operation started above.
    "document.publish",
    # Use “document.withdraw” in the operation started above.
    "document.withdraw",
    # Use “assistant.request” in the operation started above.
    "assistant.request",
    # Use “assistant.tool.search_tickets” in the operation started above.
    "assistant.tool.search_tickets",
    # Use “assistant.tool.get_ticket” in the operation started above.
    "assistant.tool.get_ticket",
    # Use “assistant.tool.search_documents” in the operation started above.
    "assistant.tool.search_documents",
    # Use “assistant.tool.get_document” in the operation started above.
    "assistant.tool.get_document",
    # Use “assistant.tool.request_access” in the operation started above.
    "assistant.tool.request_access",
    # Use “assistant.tool.unknown” in the operation started above.
    "assistant.tool.unknown",
    # Use “assistant.tool.list_google_docs” in the operation started above.
    "assistant.tool.list_google_docs",
    # Use “assistant.tool.search_google_docs” in the operation started above.
    "assistant.tool.search_google_docs",
    # Use “assistant.tool.get_google_doc” in the operation started above.
    "assistant.tool.get_google_doc",
    # Use “assistant.tool.read_calendar” in the operation started above.
    "assistant.tool.read_calendar",
    # Use “assistant.tool.draft_calendar_event” in the operation started above.
    "assistant.tool.draft_calendar_event",
    # Use “assistant.chat.create” in the operation started above.
    "assistant.chat.create",
    # Use “assistant.chat.list” in the operation started above.
    "assistant.chat.list",
    # Use “assistant.chat.read” in the operation started above.
    "assistant.chat.read",
    # Use “assistant.chat.delete” in the operation started above.
    "assistant.chat.delete",
    # Use “google.calendar.create” in the operation started above.
    "google.calendar.create",
    # Use “google.calendar.approve” in the operation started above.
    "google.calendar.approve",
    "action_ticket.prepare",
    "action_ticket.approve",
    "action_ticket.decline",
    "action_ticket.execute",
    "action_ticket.supersede",
    "google.calendar.request",
    "google.calendar.review",
    # Use “access.request” in the operation started above.
    "access.request",
    # Use “approval.review” in the operation started above.
    "approval.review",
    # Use “access.execute” in the operation started above.
    "access.execute",
    # Use “audit.read” in the operation started above.
    "audit.read",
    # Use “authentication.login” in the operation started above.
    "authentication.login",
    # Use “authentication.logout” in the operation started above.
    "authentication.logout",
]
# Save “success” and “denied” and “error” in literal as audit outcome.
AuditOutcome = Literal["success", "denied", "error"]
# Save a group of 5 items in literal combined with no value as audit target type.
AuditTargetType = Literal["ticket", "document", "access_request", "user", "assistant_chat", "calendar_request", "action_ticket"] | None
# Save a group of 14 items in literal combined with no value as audit reason.
AuditReason = Literal[
    # Use a group of 14 items in the operation started above.
    "permission_denied",
    # Use “not_found_or_out_of_scope” in the operation started above.
    "not_found_or_out_of_scope",
    # Use “retrieval_error” in the operation started above.
    "retrieval_error",
    # Use “assistant_disabled” in the operation started above.
    "assistant_disabled",
    # Use “provider_error” in the operation started above.
    "provider_error",
    # Use “invalid_tool_call” in the operation started above.
    "invalid_tool_call",
    # Use “tool_limit” in the operation started above.
    "tool_limit",
    # Use “tool_error” in the operation started above.
    "tool_error",
    # Use “empty_response” in the operation started above.
    "empty_response",
    # Use “request_expired” in the operation started above.
    "request_expired",
    # Use “approval_expired” in the operation started above.
    "approval_expired",
    # Use “digest_mismatch” in the operation started above.
    "digest_mismatch",
    # Use “self_approval” in the operation started above.
    "self_approval",
    # Use “rate_limited” in the operation started above.
    "rate_limited",
# Use no value in the operation started above.
] | None


# Insert one minimized event.
def append_retrieval_event(
    # Accept connection as connection.
    connection: Connection,
    *,
    # Accept correlation ID as uuid.
    correlation_id: UUID,
    # Accept actor user ID as uuid combined with no value.
    actor_user_id: UUID | None,
    # Accept operation key as audit operation.
    operation_key: AuditOperation,
    # Accept outcome as audit outcome.
    outcome: AuditOutcome,
    # Accept result count as int.
    result_count: int,
    # Accept target type as audit target type.
    target_type: AuditTargetType = None,
    # Accept target ID as uuid combined with no value.
    target_id: UUID | None = None,
    # Accept reason code as audit reason.
    reason_code: AuditReason = None,
# Use uuid in the operation started above.
) -> UUID:
    """Insert one minimized event. There are intentionally no update/delete helpers."""
    # Save a random unique ID as event ID.
    event_id = uuid4()
    # Run a database insert involving security audit events.
    connection.execute(
        # Add a row to the security_audit_events table. The driver receives the values for the placeholders
        # separately from the query text.
        """
        INSERT INTO security_audit_events (
            event_id, correlation_id, actor_user_id, operation_key,
            target_type, target_id, outcome, result_count, reason_code
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        # Use a group of 9 items in the operation started above.
        (
            # Use event ID in the operation started above.
            event_id,
            # Use correlation ID in the operation started above.
            correlation_id,
            # Use actor user ID in the operation started above.
            actor_user_id,
            # Use operation key in the operation started above.
            operation_key,
            # Use target type in the operation started above.
            target_type,
            # Use target ID in the operation started above.
            target_id,
            # Use outcome in the operation started above.
            outcome,
            # Use result count in the operation started above.
            result_count,
            # Use reason code in the operation started above.
            reason_code,
        ),
    )
    # Return event ID to the caller.
    return event_id
