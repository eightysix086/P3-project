"""Permission- and resource-scoped support ticket endpoints."""

from typing import Annotated, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Header, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, StringConstraints

from app.audit import append_retrieval_event
from app.auth import CurrentUser, require_csrf
from app.database import database_session
from app.policy import (
    TICKET_COMMENT_ASSIGNED,
    TICKET_COMMENT_ALL,
    TICKET_COMMENT_OWN,
    TICKET_ASSIGN,
    TICKET_CREATE_OWN,
    TICKET_READ_ALL,
    TICKET_READ_ASSIGNED,
    TICKET_READ_OWN,
    has_permission,
    require_permission,
)


router = APIRouter(prefix="/tickets", tags=["tickets"])

TicketSubject = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
]
TicketDescription = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=10000)
]
CommentBody = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)
]
StatusValue = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32)
]


class TicketCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    subject: TicketSubject
    description: TicketDescription


class CommentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    body: CommentBody


class StatusChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: StatusValue


class TicketAssignment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    support_user_id: UUID | None


def _read_scope(user: dict[str, Any]) -> tuple[str, list[Any]]:
    """Internal helper for the read scope step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    if has_permission(user, TICKET_READ_ALL):
        return "TRUE", []
    user_id = user["user_id_value"]
    scopes: list[str] = []
    parameters: list[Any] = []
    if has_permission(user, TICKET_READ_ASSIGNED):
        scopes.append(
            "(t.assignee_user_id = %s OR EXISTS ("
            "SELECT 1 FROM ticket_support_user_grants AS grant_row "
            "WHERE grant_row.ticket_id = t.ticket_id "
            "AND grant_row.support_user_id = %s))"
        )
        parameters.extend((user_id, user_id))
    if has_permission(user, TICKET_READ_OWN):
        scopes.append("t.owner_user_id = %s")
        parameters.append(user_id)
    if not scopes:
        require_permission(user, TICKET_READ_OWN)
    return "(" + " OR ".join(scopes) + ")", parameters


def _ticket_select(connection: Any, ticket_id: UUID, user: dict[str, Any]) -> dict[str, Any] | None:
    """Internal helper for the ticket select step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    scope, parameters = _read_scope(user)
    # Use the server-side database here so authorization and response data follow the persisted state.
    return connection.execute(
        f"""
        SELECT t.ticket_id, t.ticket_number, t.subject, t.description,
               t.priority, t.status, t.created_at, t.updated_at,
               owner.display_name AS owner_name, t.assignee_user_id
        FROM tickets AS t
        JOIN users AS owner ON owner.user_id = t.owner_user_id
        WHERE t.ticket_id = %s AND {scope}
        """,
        [ticket_id, *parameters],
    ).fetchone()


def _ticket_comment_scope(connection: Any, ticket_id: UUID, user: dict[str, Any]) -> bool:
    """Internal helper for the ticket comment scope step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    user_id = user["user_id_value"]
    scopes: list[str] = []
    parameters: list[Any] = []
    if has_permission(user, TICKET_COMMENT_ALL):
        scopes.append("TRUE")
    if has_permission(user, TICKET_COMMENT_ASSIGNED):
        scopes.append(
            "(t.assignee_user_id = %s OR EXISTS ("
            "SELECT 1 FROM ticket_support_user_grants AS grant_row "
            "WHERE grant_row.ticket_id = t.ticket_id "
            "AND grant_row.support_user_id = %s))"
        )
        parameters.extend((user_id, user_id))
    if has_permission(user, TICKET_COMMENT_OWN):
        scopes.append("t.owner_user_id = %s")
        parameters.append(user_id)
    if not scopes:
        require_permission(user, TICKET_COMMENT_OWN)
    # Use the server-side database here so authorization and response data follow the persisted state.
    row = connection.execute(
        f"SELECT 1 FROM tickets AS t WHERE t.ticket_id = %s AND ({' OR '.join(scopes)})",
        [ticket_id, *parameters],
    ).fetchone()
    return row is not None


@router.get("/assignable-support-users")
def list_assignable_support_users(user: CurrentUser) -> dict[str, list[dict[str, Any]]]:
    """List only active Support identities for the administrator assignment control."""
    require_permission(user, TICKET_ASSIGN)
    with database_session() as connection:
        rows = connection.execute(
            """
            SELECT DISTINCT u.user_id, u.display_name
            FROM users AS u
            JOIN user_roles AS ur ON ur.user_id = u.user_id
            JOIN roles AS r ON r.role_id = ur.role_id AND r.is_active
            WHERE u.is_active AND r.role_key = 'support'
            ORDER BY u.display_name, u.user_id
            """
        ).fetchall()
    return {"items": [{"user_id": str(row["user_id"]), "display_name": row["display_name"]} for row in rows]}


@router.put("/{ticket_id}/assignment")
def assign_ticket(
    ticket_id: UUID,
    payload: TicketAssignment,
    request: Request,
    user: CurrentUser,
    x_csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
) -> dict[str, Any]:
    """Assign or unassign a ticket. Only an authorized administrator can call this route."""
    correlation_id = getattr(request.state, "correlation_id", None)
    if not isinstance(correlation_id, UUID):
        raise HTTPException(status_code=503, detail="Ticket assignment is temporarily unavailable.")
    try:
        require_permission(user, TICKET_ASSIGN)
    except HTTPException:
        _record_assignment_attempt(request, user, ticket_id, "denied", "permission_denied")
        raise
    try:
        _ensure_csrf(request, x_csrf_token)
    except HTTPException:
        _record_assignment_attempt(request, user, ticket_id, "denied", "permission_denied")
        raise
    failure: tuple[int, str] | None = None
    response: dict[str, Any] | None = None
    with database_session() as connection:
        ticket = connection.execute(
            "SELECT assignee_user_id FROM tickets WHERE ticket_id = %s FOR UPDATE",
            (ticket_id,),
        ).fetchone()
        if not ticket:
            append_retrieval_event(
                connection, correlation_id=correlation_id,
                actor_user_id=user["user_id_value"], operation_key="ticket.assign",
                outcome="denied", result_count=0, target_type="ticket",
                target_id=ticket_id, reason_code="not_found_or_out_of_scope",
            )
            failure = (404, "Ticket not found.")
        target = None
        if ticket and payload.support_user_id is not None:
            target = connection.execute(
                """
                SELECT u.user_id, u.display_name
                FROM users AS u
                WHERE u.user_id = %s AND u.is_active AND EXISTS (
                    SELECT 1 FROM user_roles AS ur
                    JOIN roles AS r ON r.role_id = ur.role_id
                    WHERE ur.user_id = u.user_id AND r.role_key = 'support' AND r.is_active
                )
                """,
                (payload.support_user_id,),
            ).fetchone()
            if not target:
                append_retrieval_event(
                    connection, correlation_id=correlation_id,
                    actor_user_id=user["user_id_value"], operation_key="ticket.assign",
                    outcome="denied", result_count=0, target_type="ticket",
                    target_id=ticket_id, reason_code="not_found_or_out_of_scope",
                )
                failure = (422, "Select an active Support account.")
        if ticket and not failure:
            previous_id = ticket["assignee_user_id"]
            new_id = target["user_id"] if target else None
        if ticket and not failure and previous_id != new_id:
            connection.execute(
                "UPDATE tickets SET assignee_user_id = %s, updated_at = now() WHERE ticket_id = %s",
                (new_id, ticket_id),
            )
            # Assignment replaces any prior explicit Support designations so a former
            # assignee does not retain access through a stale grant.
            connection.execute(
                "DELETE FROM ticket_support_user_grants WHERE ticket_id = %s", (ticket_id,)
            )
            connection.execute(
                """
                INSERT INTO ticket_assignment_audit_events (
                    event_id, ticket_id, actor_user_id,
                    previous_support_user_id, new_support_user_id
                ) VALUES (%s, %s, %s, %s, %s)
                """,
                (uuid4(), ticket_id, user["user_id_value"], previous_id, new_id),
            )
        if ticket and not failure:
            append_retrieval_event(
                connection, correlation_id=correlation_id,
                actor_user_id=user["user_id_value"], operation_key="ticket.assign",
                outcome="success", result_count=1, target_type="ticket",
                target_id=ticket_id,
            )
            response = {
                "ticket_id": str(ticket_id),
                "support_user_id": str(new_id) if new_id else None,
                "support_display_name": target["display_name"] if target else None,
            }
    if failure:
        raise HTTPException(status_code=failure[0], detail=failure[1])
    if response is None:
        raise HTTPException(status_code=503, detail="Ticket assignment is temporarily unavailable.")
    return response


def _record_assignment_attempt(
    request: Request,
    user: dict[str, Any],
    ticket_id: UUID,
    outcome: str,
    reason: str,
) -> None:
    """Record minimized precondition denials without logging request content."""
    correlation_id = getattr(request.state, "correlation_id", None)
    if not isinstance(correlation_id, UUID):
        raise HTTPException(status_code=503, detail="Ticket assignment is temporarily unavailable.")
    try:
        with database_session() as connection:
            append_retrieval_event(
                connection, correlation_id=correlation_id,
                actor_user_id=user["user_id_value"], operation_key="ticket.assign",
                outcome=outcome, result_count=0, target_type="ticket",
                target_id=ticket_id, reason_code=reason,
            )
    except Exception as error:
        raise HTTPException(
            status_code=503, detail="Ticket assignment is temporarily unavailable."
        ) from error


def _ticket_response(row: dict[str, Any]) -> dict[str, Any]:
    """Internal helper for the ticket response step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    return {**row, "allowed_status_transitions": []}


# Enforce the request-level CSRF boundary before changing state or using privileged data.
def _ensure_csrf(request: Request, x_csrf_token: str | None) -> None:
    """Internal helper for the ensure csrf step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    require_csrf(request, x_csrf_token)


@router.post("", status_code=status.HTTP_201_CREATED)
def create_ticket(
    payload: TicketCreate,
    request: Request,
    user: CurrentUser,
    # Enforce the request-level CSRF boundary before changing state or using privileged data.
    x_csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
) -> dict[str, Any]:
    """Handle the create ticket operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    require_permission(user, TICKET_CREATE_OWN)
    _ensure_csrf(request, x_csrf_token)
    ticket_id = uuid4()
    ticket_number = f"P3-{ticket_id.hex[:12].upper()}"
    with database_session() as connection:
        row = connection.execute(
            """
            INSERT INTO tickets (
                ticket_id, ticket_number, created_by_user_id, owner_user_id,
                subject, description, status
            )
            VALUES (%s, %s, %s, %s, %s, %s, 'open')
            RETURNING ticket_id, ticket_number, subject, description, priority,
                      status, created_at, updated_at
            """,
            (
                ticket_id,
                ticket_number,
                user["user_id_value"],
                user["user_id_value"],
                payload.subject,
                payload.description,
            ),
        ).fetchone()
        row["owner_name"] = user["display_name"]
    return _ticket_response(row)


@router.get("")
def list_tickets(user: CurrentUser) -> dict[str, list[dict[str, Any]]]:
    """Handle the list tickets operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    scope, parameters = _read_scope(user)
    with database_session() as connection:
        # Use the server-side database here so authorization and response data follow the persisted state.
        rows = connection.execute(
            f"""
            SELECT t.ticket_id, t.ticket_number, t.subject, t.priority, t.status,
                   t.created_at, t.updated_at, owner.display_name AS owner_name
            FROM tickets AS t
            JOIN users AS owner ON owner.user_id = t.owner_user_id
            WHERE {scope}
            ORDER BY t.created_at DESC, t.ticket_id
            """,
            parameters,
        ).fetchall()
    return {"items": [_ticket_response(row) for row in rows]}


@router.get("/{ticket_id}")
def get_ticket(ticket_id: UUID, user: CurrentUser) -> dict[str, Any]:
    """Handle the get ticket operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    with database_session() as connection:
        ticket = _ticket_select(connection, ticket_id, user)
        if not ticket:
            raise HTTPException(status_code=404, detail="Ticket not found.")
        # Use the server-side database here so authorization and response data follow the persisted state.
        comments = connection.execute(
            """
            SELECT c.comment_id, c.body, c.created_at, u.display_name AS author_name
            FROM ticket_comments AS c
            JOIN users AS u ON u.user_id = c.author_user_id
            WHERE c.ticket_id = %s
            ORDER BY c.created_at, c.comment_id
            """,
            (ticket_id,),
        ).fetchall()
    response = {**_ticket_response(ticket), "comments": comments}
    if not has_permission(user, TICKET_ASSIGN):
        response.pop("assignee_user_id", None)
    return response


@router.post("/{ticket_id}/comments", status_code=status.HTTP_201_CREATED)
def add_comment(
    ticket_id: UUID,
    payload: CommentCreate,
    request: Request,
    user: CurrentUser,
    # Enforce the request-level CSRF boundary before changing state or using privileged data.
    x_csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
) -> dict[str, Any]:
    """Handle the add comment operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    _ensure_csrf(request, x_csrf_token)
    with database_session() as connection:
        if not _ticket_comment_scope(connection, ticket_id, user):
            raise HTTPException(status_code=404, detail="Ticket not found.")
        comment = connection.execute(
            """
            INSERT INTO ticket_comments (
                comment_id, ticket_id, author_user_id, body, source_channel,
                correlation_id
            )
            VALUES (%s, %s, %s, %s, 'web', %s)
            RETURNING comment_id, body, created_at
            """,
            (
                uuid4(),
                ticket_id,
                user["user_id_value"],
                payload.body,
                uuid4(),
            ),
        ).fetchone()
        comment["author_name"] = user["display_name"]
    return comment


@router.patch("/{ticket_id}/status")
def change_status(
    ticket_id: UUID,
    _payload: StatusChange,
    request: Request,
    _user: CurrentUser,
    # Enforce the request-level CSRF boundary before changing state or using privileged data.
    x_csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
) -> None:
    """Handle the change status operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    _ensure_csrf(request, x_csrf_token)
    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail="Ticket status transitions are not configured.",
    )
