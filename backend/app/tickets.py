"""Permission- and resource-scoped support ticket endpoints."""

from typing import Annotated, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Header, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, StringConstraints

from app.auth import CurrentUser, require_csrf
from app.database import database_session
from app.policy import (
    TICKET_COMMENT_OWN,
    TICKET_COMMENT_SYNTHETIC,
    TICKET_CREATE_OWN,
    TICKET_READ_OWN,
    TICKET_READ_SYNTHETIC,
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


def _ticket_select(connection: Any, ticket_id: UUID, user: dict[str, Any]) -> dict[str, Any] | None:
    if has_permission(user, TICKET_READ_SYNTHETIC):
        if has_permission(user, TICKET_READ_OWN):
            return connection.execute(
                """
                SELECT t.ticket_id, t.ticket_number, t.subject, t.description,
                       t.priority, t.status, t.created_at, t.updated_at,
                       owner.display_name AS owner_name
                FROM tickets AS t
                JOIN users AS owner ON owner.user_id = t.owner_user_id
                WHERE t.ticket_id = %s
                  AND (owner.is_synthetic OR t.owner_user_id = %s)
                """,
                (ticket_id, user["user_id_value"]),
            ).fetchone()
        return connection.execute(
            """
            SELECT t.ticket_id, t.ticket_number, t.subject, t.description,
                   t.priority, t.status, t.created_at, t.updated_at,
                   owner.display_name AS owner_name
            FROM tickets AS t
            JOIN users AS owner ON owner.user_id = t.owner_user_id
            WHERE t.ticket_id = %s AND owner.is_synthetic
            """,
            (ticket_id,),
        ).fetchone()
    if has_permission(user, TICKET_READ_OWN):
        return connection.execute(
            """
            SELECT t.ticket_id, t.ticket_number, t.subject, t.description,
                   t.priority, t.status, t.created_at, t.updated_at,
                   owner.display_name AS owner_name
            FROM tickets AS t
            JOIN users AS owner ON owner.user_id = t.owner_user_id
            WHERE t.ticket_id = %s AND t.owner_user_id = %s
            """,
            (ticket_id, user["user_id_value"]),
        ).fetchone()
    require_permission(user, TICKET_READ_OWN)
    return None


def _ticket_comment_scope(connection: Any, ticket_id: UUID, user: dict[str, Any]) -> bool:
    if has_permission(user, TICKET_COMMENT_SYNTHETIC):
        if has_permission(user, TICKET_COMMENT_OWN):
            row = connection.execute(
                """
                SELECT 1
                FROM tickets AS t
                JOIN users AS owner ON owner.user_id = t.owner_user_id
                WHERE t.ticket_id = %s
                  AND (owner.is_synthetic OR t.owner_user_id = %s)
                """,
                (ticket_id, user["user_id_value"]),
            ).fetchone()
            return row is not None
        row = connection.execute(
            """
            SELECT 1
            FROM tickets AS t
            JOIN users AS owner ON owner.user_id = t.owner_user_id
            WHERE t.ticket_id = %s AND owner.is_synthetic
            """,
            (ticket_id,),
        ).fetchone()
        return row is not None
    if has_permission(user, TICKET_COMMENT_OWN):
        row = connection.execute(
            """
            SELECT 1 FROM tickets
            WHERE ticket_id = %s AND owner_user_id = %s
            """,
            (ticket_id, user["user_id_value"]),
        ).fetchone()
        return row is not None
    require_permission(user, TICKET_COMMENT_OWN)
    return False


def _ticket_response(row: dict[str, Any]) -> dict[str, Any]:
    return {**row, "allowed_status_transitions": []}


def _ensure_csrf(request: Request, x_csrf_token: str | None) -> None:
    require_csrf(request, x_csrf_token)


@router.post("", status_code=status.HTTP_201_CREATED)
def create_ticket(
    payload: TicketCreate,
    request: Request,
    user: CurrentUser,
    x_csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
) -> dict[str, Any]:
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
    if has_permission(user, TICKET_READ_SYNTHETIC):
        if has_permission(user, TICKET_READ_OWN):
            query = """
                SELECT t.ticket_id, t.ticket_number, t.subject, t.priority, t.status,
                       t.created_at, t.updated_at, owner.display_name AS owner_name
                FROM tickets AS t
                JOIN users AS owner ON owner.user_id = t.owner_user_id
                WHERE owner.is_synthetic OR t.owner_user_id = %s
                ORDER BY t.created_at DESC, t.ticket_id
            """
            parameters: tuple[Any, ...] = (user["user_id_value"],)
        else:
            query = """
                SELECT t.ticket_id, t.ticket_number, t.subject, t.priority, t.status,
                       t.created_at, t.updated_at, owner.display_name AS owner_name
                FROM tickets AS t
                JOIN users AS owner ON owner.user_id = t.owner_user_id
                WHERE owner.is_synthetic
                ORDER BY t.created_at DESC, t.ticket_id
            """
            parameters = ()
    elif has_permission(user, TICKET_READ_OWN):
        query = """
            SELECT t.ticket_id, t.ticket_number, t.subject, t.priority, t.status,
                   t.created_at, t.updated_at, owner.display_name AS owner_name
            FROM tickets AS t
            JOIN users AS owner ON owner.user_id = t.owner_user_id
            WHERE t.owner_user_id = %s
            ORDER BY t.created_at DESC, t.ticket_id
        """
        parameters = (user["user_id_value"],)
    else:
        require_permission(user, TICKET_READ_OWN)
        return {"items": []}

    with database_session() as connection:
        rows = connection.execute(query, parameters).fetchall()
    return {"items": [_ticket_response(row) for row in rows]}


@router.get("/{ticket_id}")
def get_ticket(ticket_id: UUID, user: CurrentUser) -> dict[str, Any]:
    with database_session() as connection:
        ticket = _ticket_select(connection, ticket_id, user)
        if not ticket:
            raise HTTPException(status_code=404, detail="Ticket not found.")
        if has_permission(user, TICKET_READ_SYNTHETIC) and not has_permission(
            user, TICKET_READ_OWN
        ):
            comments = connection.execute(
                """
                SELECT c.comment_id, c.body, c.created_at, u.display_name AS author_name
                FROM ticket_comments AS c
                JOIN users AS u ON u.user_id = c.author_user_id
                WHERE c.ticket_id = %s AND u.is_synthetic
                ORDER BY c.created_at, c.comment_id
                """,
                (ticket_id,),
            ).fetchall()
        else:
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
    return {**_ticket_response(ticket), "comments": comments}


@router.post("/{ticket_id}/comments", status_code=status.HTTP_201_CREATED)
def add_comment(
    ticket_id: UUID,
    payload: CommentCreate,
    request: Request,
    user: CurrentUser,
    x_csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
) -> dict[str, Any]:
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
    _ticket_id: UUID,
    _payload: StatusChange,
    request: Request,
    _user: CurrentUser,
    x_csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
) -> None:
    _ensure_csrf(request, x_csrf_token)
    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail="Ticket status transitions are not configured.",
    )
