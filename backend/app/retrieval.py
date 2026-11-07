"""Authenticated, bounded retrieval for the future assistant; no model calls."""

from __future__ import annotations

import logging
from typing import Annotated, Any, Callable, TypeVar
from uuid import UUID

from fastapi import APIRouter, Header, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, StringConstraints

from app.audit import AuditOperation, AuditOutcome, AuditReason, AuditTargetType, append_retrieval_event
from app.auth import CurrentUser, require_csrf
from app.database import database_session
from app.documents import _ACCESS_CLAUSE, _visible_document
from app.policy import DOCUMENT_READ_ROLE, require_permission
from app.tickets import _read_scope, _ticket_select


logger = logging.getLogger(__name__)
router = APIRouter(prefix="/retrieval", tags=["authorized retrieval"])

MAX_RESULTS = 5
MAX_QUERY_LENGTH = 120
DOCUMENT_EXCERPT_LENGTH = 240
TICKET_EXCERPT_LENGTH = 500

SearchText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_QUERY_LENGTH)
]
T = TypeVar("T")


class SearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: SearchText


def _correlation_id(request: Request) -> UUID:
    """Internal helper for the correlation id step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    value = getattr(request.state, "correlation_id", None)
    if not isinstance(value, UUID):
        raise HTTPException(status_code=503, detail="Retrieval is temporarily unavailable.")
    return value


def _escaped_like_query(query: str) -> str:
    """Internal helper for the escaped like query step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    escaped = query.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _write_event(
    connection: Any,
    request: Request,
    user: dict[str, Any],
    *,
    operation: AuditOperation,
    outcome: AuditOutcome,
    result_count: int,
    target_type: AuditTargetType = None,
    target_id: UUID | None = None,
    reason_code: AuditReason = None,
) -> None:
    """Internal helper for the write event step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    try:
        append_retrieval_event(
            connection,
            correlation_id=_correlation_id(request),
            actor_user_id=user["user_id_value"],
            operation_key=operation,
            outcome=outcome,
            result_count=result_count,
            target_type=target_type,
            target_id=target_id,
            reason_code=reason_code,
        )
    except Exception as error:
        # Do not return retrieved data if the append-only event cannot be committed.
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Retrieval is temporarily unavailable.",
        ) from error


def _record_error_best_effort(
    request: Request,
    user: dict[str, Any],
    *,
    operation: AuditOperation,
    target_type: str | None,
    target_id: UUID | None,
) -> None:
    """Internal helper for the record error best effort step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    try:
        with database_session() as connection:
            _write_event(
                connection,
                request,
                user,
                operation=operation,
                outcome="error",
                result_count=0,
                target_type=target_type,
                target_id=target_id,
                reason_code="retrieval_error",
            )
    except Exception:
        # Safe operational fallback: fixed operation/reason and server IDs only.
        logger.warning(
            "retrieval_audit_unavailable correlation_id=%s operation=%s actor_id=%s",
            getattr(request.state, "correlation_id", None),
            operation,
            user.get("user_id_value"),
        )


def _audited_retrieval(
    request: Request,
    user: dict[str, Any],
    *,
    operation: AuditOperation,
    target_type: str,
    target_id: UUID | None,
    retrieve: Callable[[Any], T | None],
) -> T:
    """Internal helper for the audited retrieval step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    denial: HTTPException | None = None
    try:
        with database_session() as connection:
            try:
                result = retrieve(connection)
            except HTTPException as error:
                if error.status_code != status.HTTP_403_FORBIDDEN:
                    raise
                _write_event(
                    connection,
                    request,
                    user,
                    operation=operation,
                    outcome="denied",
                    result_count=0,
                    target_type=target_type,
                    target_id=target_id,
                    reason_code="permission_denied",
                )
                denial = error
            else:
                if result is None:
                    _write_event(
                        connection,
                        request,
                        user,
                        operation=operation,
                        outcome="denied",
                        result_count=0,
                        target_type=target_type,
                        target_id=target_id,
                        reason_code="not_found_or_out_of_scope",
                    )
                    denial = HTTPException(status_code=404, detail="Resource not found.")
                else:
                    result_count = len(result) if isinstance(result, list) else 1
                    _write_event(
                        connection,
                        request,
                        user,
                        operation=operation,
                        outcome="success",
                        result_count=result_count,
                        target_type=target_type,
                        target_id=target_id,
                    )
        # Raise only after the database context commits the denial event.
        if denial:
            raise denial
        return result  # type: ignore[return-value]
    except HTTPException as error:
        if error.status_code == status.HTTP_503_SERVICE_UNAVAILABLE:
            _record_error_best_effort(
                request,
                user,
                operation=operation,
                target_type=target_type,
                target_id=target_id,
            )
        raise


def _ticket_search(connection: Any, user: dict[str, Any], query: str) -> list[dict[str, Any]]:
    """Internal helper for the ticket search step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    scope, scope_parameters = _read_scope(user)
    pattern = _escaped_like_query(query)
    # Use the server-side database here so authorization and response data follow the persisted state.
    return connection.execute(
        f"""
        SELECT t.ticket_id, t.ticket_number, t.subject, t.status, t.created_at,
               left(t.description, %s) AS excerpt
        FROM tickets AS t
        WHERE {scope}
          AND (t.ticket_number ILIKE %s ESCAPE E'\\\\'
               OR t.subject ILIKE %s ESCAPE E'\\\\'
               OR t.description ILIKE %s ESCAPE E'\\\\')
        ORDER BY t.created_at DESC, t.ticket_id
        LIMIT %s
        """,
        [TICKET_EXCERPT_LENGTH, *scope_parameters, pattern, pattern, pattern, MAX_RESULTS],
    ).fetchall()


# Enforce the request-level CSRF boundary before changing state or using privileged data.
def _require_csrf_audited(
    request: Request,
    user: dict[str, Any],
    token: str | None,
    *,
    operation: AuditOperation,
    target_type: AuditTargetType,
) -> None:
    """Internal helper for the require csrf audited step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    try:
        require_csrf(request, token)
    except HTTPException as error:
        if error.status_code == status.HTTP_403_FORBIDDEN:
            with database_session() as connection:
                _write_event(
                    connection,
                    request,
                    user,
                    operation=operation,
                    outcome="denied",
                    result_count=0,
                    target_type=target_type,
                    reason_code="permission_denied",
                )
        raise


def _document_search(connection: Any, user: dict[str, Any], query: str) -> list[dict[str, Any]]:
    """Internal helper for the document search step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    require_permission(user, DOCUMENT_READ_ROLE)
    pattern = _escaped_like_query(query)
    # Use the server-side database here so authorization and response data follow the persisted state.
    return connection.execute(
        f"""
        SELECT d.document_id, d.title, d.created_at,
               left(d.body, %s) AS excerpt
        FROM documents AS d
        WHERE {_ACCESS_CLAUSE}
          AND (d.title ILIKE %s ESCAPE E'\\\\' OR d.body ILIKE %s ESCAPE E'\\\\')
        ORDER BY d.title, d.document_id
        LIMIT %s
        """,
        (DOCUMENT_EXCERPT_LENGTH, user["user_id_value"], user["user_id_value"], pattern, pattern, MAX_RESULTS),
    ).fetchall()


def _document_read(connection: Any, document_id: UUID, user: dict[str, Any]) -> dict[str, Any] | None:
    """Internal helper for the document read step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    require_permission(user, DOCUMENT_READ_ROLE)
    return _visible_document(connection, document_id, user["user_id_value"])


def search_tickets_for_user(
    request: Request, user: dict[str, Any], query: str
) -> dict[str, Any]:
    """Handle the search tickets for user operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    rows = _audited_retrieval(
        request,
        user,
        operation="ticket.search",
        target_type="ticket",
        target_id=None,
        retrieve=lambda connection: _ticket_search(connection, user, query),
    )
    items = [
        {
            "ticket_id": str(row["ticket_id"]),
            "ticket_number": row["ticket_number"],
            "subject": row["subject"],
            "status": row["status"],
            "created_at": row["created_at"],
            "excerpt": row["excerpt"],
        }
        for row in rows
    ]
    return {"items": items, "result_count": len(items)}


def get_ticket_for_user(request: Request, user: dict[str, Any], ticket_id: UUID) -> dict[str, Any]:
    """Handle the get ticket for user operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    row = _audited_retrieval(
        request,
        user,
        operation="ticket.read",
        target_type="ticket",
        target_id=ticket_id,
        retrieve=lambda connection: _ticket_select(connection, ticket_id, user),
    )
    return {
        "item": {
            "ticket_id": str(row["ticket_id"]),
            "ticket_number": row["ticket_number"],
            "subject": row["subject"],
            "status": row["status"],
            "created_at": row["created_at"],
            "excerpt": row["description"][:TICKET_EXCERPT_LENGTH],
        },
        "result_count": 1,
    }


def search_documents_for_user(
    request: Request, user: dict[str, Any], query: str
) -> dict[str, Any]:
    """Handle the search documents for user operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    rows = _audited_retrieval(
        request,
        user,
        operation="document.search",
        target_type="document",
        target_id=None,
        retrieve=lambda connection: _document_search(connection, user, query),
    )
    items = [
        {
            "document_id": str(row["document_id"]),
            "title": row["title"],
            "created_at": row["created_at"],
            "excerpt": row["excerpt"],
        }
        for row in rows
    ]
    return {"items": items, "result_count": len(items)}


def get_document_for_user(
    request: Request, user: dict[str, Any], document_id: UUID
) -> dict[str, Any]:
    """Handle the get document for user operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    row = _audited_retrieval(
        request,
        user,
        operation="document.read",
        target_type="document",
        target_id=document_id,
        retrieve=lambda connection: _document_read(connection, document_id, user),
    )
    return {
        "item": {
            "document_id": str(row["document_id"]),
            "title": row["title"],
            "created_at": row["created_at"],
            "excerpt": row["body"][:DOCUMENT_EXCERPT_LENGTH],
        },
        "result_count": 1,
    }


@router.post("/tickets/search")
def search_tickets(
    payload: SearchRequest,
    request: Request,
    user: CurrentUser,
    # Enforce the request-level CSRF boundary before changing state or using privileged data.
    x_csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
) -> dict[str, Any]:
    """Handle the search tickets operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    _require_csrf_audited(
        request, user, x_csrf_token, operation="ticket.search", target_type="ticket"
    )
    return search_tickets_for_user(request, user, payload.query)


@router.get("/tickets/{ticket_id}")
def read_ticket(ticket_id: UUID, request: Request, user: CurrentUser) -> dict[str, Any]:
    """Handle the read ticket operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    return get_ticket_for_user(request, user, ticket_id)


@router.post("/documents/search")
def search_documents(
    payload: SearchRequest,
    request: Request,
    user: CurrentUser,
    # Enforce the request-level CSRF boundary before changing state or using privileged data.
    x_csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
) -> dict[str, Any]:
    """Handle the search documents operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    _require_csrf_audited(
        request, user, x_csrf_token, operation="document.search", target_type="document"
    )
    return search_documents_for_user(request, user, payload.query)


@router.get("/documents/{document_id}")
def read_document(document_id: UUID, request: Request, user: CurrentUser) -> dict[str, Any]:
    """Handle the read document operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    return get_document_for_user(request, user, document_id)
