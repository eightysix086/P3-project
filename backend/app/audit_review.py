# This file provides the protected view of the audit trail. The server checks permission before searching
# the records and uses the request’s filters to narrow what is shown. The browser renders the returned
# fields as text.

"""Permission-gated, minimized review of security audit events."""

# Bring in annotations for allowing type descriptions to be resolved later.
from __future__ import annotations

# Bring in annotated, any for describing what kind of values the code expects.
from typing import Annotated, Any
# Bring in uuid for working with unique IDs.
from uuid import UUID

# Bring in API router, query, request, HTTP exception, status for receiving web requests and sending responses.
from fastapi import APIRouter, Query, Request, HTTPException, status

# Use append retrieval event from the project’s audit file.
from app.audit import append_retrieval_event
# Use current user from the project’s auth file.
from app.auth import CurrentUser
# Use database session from the project’s database file.
from app.database import database_session
# Use audit read, require permission from the project’s policy file.
from app.policy import AUDIT_READ, require_permission


# Save a group of web endpoints using prefix set to “/admin/audit”, tags set to “security audit” as router.
router = APIRouter(prefix="/admin/audit", tags=["security audit"])


# Connect GET /admin/audit/events to the handler below. GET is the HTTP method the browser uses here to
# retrieve information or open a view.
@router.get("/events")
# Handle the list audit events operation exposed by this module.
def list_audit_events(
    # Receive FastAPI’s request object. It gives the handler access to the browser’s session, incoming
    # headers and the tracking data set by middleware.
    request: Request,
    # Have FastAPI run the protected-session lookup before calling this route. The account passed here
    # comes from the server’s database and session check.
    user: CurrentUser,
    # Accept limit as int and query using ge set to 1, le set to 100 in annotated.
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    # Accept offset as int and query using ge set to 0, le set to 10000 in annotated.
    offset: Annotated[int, Query(ge=0, le=10000)] = 0,
    # Accept actor user ID as uuid combined with no value.
    actor_user_id: UUID | None = None,
    # Accept correlation ID as uuid combined with no value.
    correlation_id: UUID | None = None,
# Use str and str and any in dict in list in dict in the operation started above.
) -> dict[str, list[dict[str, Any]]]:
    """Handle the list audit events operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    # Save getattr using state from request, “correlation_id”, no value as request ID.
    request_id = getattr(request.state, "correlation_id", None)
    # Continue here if the check for isinstance using request ID, uuid fails.
    if not isinstance(request_id, UUID):
        # Stop this path by raising a web error response using status code set to 503, detail set to “Audit review is temporarily unavailable.”.
        raise HTTPException(status_code=503, detail="Audit review is temporarily unavailable.")

    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Require the grant to inspect the security audit trail. The shared permission helper stops this
        # endpoint with HTTP 403 if the account lacks it.
        require_permission(user, AUDIT_READ)
    # Use this recovery path if HTTP exception occurs.
    except HTTPException as error:
        # Continue here if status code from error equals HTTP 403 forbidden from status.
        if error.status_code == status.HTTP_403_FORBIDDEN:
            # Open a transaction for the database steps indented below. Related changes are committed
            # together when the block finishes successfully, and an exception leaving the block rolls those
            # changes back.
            with database_session() as connection:
                # Write the details below to the security audit trail. The reason, outcome and count
                # explain what happened, and the request ID links this event to the action that caused it.
                append_retrieval_event(
                    # Use connection in the operation started above.
                    connection,
                    # Give this call request ID for correlation ID.
                    correlation_id=request_id,
                    # Record which authenticated account caused this event by using its database ID.
                    actor_user_id=user["user_id_value"],
                    # Give this call “audit.read” for operation key.
                    operation_key="audit.read",
                    # Mark this audit event as a refusal. Someone attempted the operation, and the server
                    # withheld it.
                    outcome="denied",
                    # Record that this operation produced no successful results. The audit count summarizes
                    # the result without storing its contents.
                    result_count=0,
                    # Give this call “permission_denied” for reason code.
                    reason_code="permission_denied",
                )
        # Pass the same error on to the caller.
        raise

    # Open a transaction for the database steps indented below. Related changes are committed together when
    # the block finishes successfully, and an exception leaving the block rolls those changes back.
    with database_session() as connection:
        # Save all result rows from the result of running a database read involving security audit events with a group of 6 items as rows.
        rows = connection.execute(
            # Read matching data from the security_audit_events table. The WHERE conditions decide which
            # rows qualify. The driver receives the values for the placeholders separately from the query
            # text.
            """SELECT event_id, correlation_id, actor_user_id, operation_key,
                      target_type, target_id, outcome, result_count, reason_code, created_at
               FROM security_audit_events
               WHERE (%s::uuid IS NULL OR actor_user_id = %s)
                 AND (%s::uuid IS NULL OR correlation_id = %s)
               ORDER BY created_at DESC, event_id DESC
               LIMIT %s OFFSET %s""",
            # Use a group of 6 items in the operation started above.
            (actor_user_id, actor_user_id, correlation_id, correlation_id, limit, offset),
        ).fetchall()
        # Write the details below to the security audit trail. The reason, outcome and count explain what
        # happened, and the request ID links this event to the action that caused it.
        append_retrieval_event(
            # Use connection in the operation started above.
            connection,
            # Give this call request ID for correlation ID.
            correlation_id=request_id,
            # Record which authenticated account caused this event by using its database ID.
            actor_user_id=user["user_id_value"],
            # Give this call “audit.read” for operation key.
            operation_key="audit.read",
            # Give this call “success” for outcome.
            outcome="success",
            # Give this call the length of rows for result count.
            result_count=len(rows),
        )
    # Return a record with “items” to the caller.
    return {
        # Put a record with “event_id”, “correlation_id”, “actor_user_id”, “operation” and more fields for each row in rows in the “items” field.
        "items": [
            # Use a record with “event_id”, “correlation_id”, “actor_user_id”, “operation” and more fields in the operation started above.
            {
                # Put “event_id” in row as text in the “event_id” field.
                "event_id": str(row["event_id"]),
                # Put “correlation_id” in row as text in the “correlation_id” field.
                "correlation_id": str(row["correlation_id"]),
                # Put “actor_user_id” in row as text when “actor_user_id” in row, otherwise no value in the “actor_user_id” field.
                "actor_user_id": str(row["actor_user_id"]) if row["actor_user_id"] else None,
                # Put “operation_key” in row in the “operation” field.
                "operation": row["operation_key"],
                # Put “target_type” in row in the “target_type” field.
                "target_type": row["target_type"],
                # Put “target_id” in row as text when “target_id” in row, otherwise no value in the “target_id” field.
                "target_id": str(row["target_id"]) if row["target_id"] else None,
                # Put “outcome” in row in the “outcome” field.
                "outcome": row["outcome"],
                # Put “result_count” in row in the “result_count” field.
                "result_count": row["result_count"],
                # Put “reason_code” in row in the “reason_code” field.
                "reason_code": row["reason_code"],
                # Put “created_at” in row in the “created_at” field.
                "created_at": row["created_at"],
            }
            # Use row in the operation started above.
            for row in rows
        ]
    }
