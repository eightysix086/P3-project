"""Permission-gated, minimized review of security audit events."""

from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Query, Request, HTTPException, status

from app.audit import append_retrieval_event
from app.auth import CurrentUser
from app.database import database_session
from app.policy import AUDIT_READ, require_permission


router = APIRouter(prefix="/admin/audit", tags=["security audit"])


@router.get("/events")
def list_audit_events(
    request: Request,
    user: CurrentUser,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0, le=10000)] = 0,
    actor_user_id: UUID | None = None,
    correlation_id: UUID | None = None,
) -> dict[str, list[dict[str, Any]]]:
    """Handle the list audit events operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    request_id = getattr(request.state, "correlation_id", None)
    if not isinstance(request_id, UUID):
        raise HTTPException(status_code=503, detail="Audit review is temporarily unavailable.")

    try:
        require_permission(user, AUDIT_READ)
    except HTTPException as error:
        if error.status_code == status.HTTP_403_FORBIDDEN:
            with database_session() as connection:
                append_retrieval_event(
                    connection,
                    correlation_id=request_id,
                    actor_user_id=user["user_id_value"],
                    operation_key="audit.read",
                    outcome="denied",
                    result_count=0,
                    reason_code="permission_denied",
                )
        raise

    with database_session() as connection:
        # Use the server-side database here so authorization and response data follow the persisted state.
        rows = connection.execute(
            """SELECT event_id, correlation_id, actor_user_id, operation_key,
                      target_type, target_id, outcome, result_count, reason_code, created_at
               FROM security_audit_events
               WHERE (%s::uuid IS NULL OR actor_user_id = %s)
                 AND (%s::uuid IS NULL OR correlation_id = %s)
               ORDER BY created_at DESC, event_id DESC
               LIMIT %s OFFSET %s""",
            (actor_user_id, actor_user_id, correlation_id, correlation_id, limit, offset),
        ).fetchall()
        append_retrieval_event(
            connection,
            correlation_id=request_id,
            actor_user_id=user["user_id_value"],
            operation_key="audit.read",
            outcome="success",
            result_count=len(rows),
        )
    return {
        "items": [
            {
                "event_id": str(row["event_id"]),
                "correlation_id": str(row["correlation_id"]),
                "actor_user_id": str(row["actor_user_id"]),
                "operation": row["operation_key"],
                "target_type": row["target_type"],
                "target_id": str(row["target_id"]) if row["target_id"] else None,
                "outcome": row["outcome"],
                "result_count": row["result_count"],
                "reason_code": row["reason_code"],
                "created_at": row["created_at"],
            }
            for row in rows
        ]
    }
