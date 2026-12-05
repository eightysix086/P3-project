"""Owner-scoped persistence and API for assistant conversations."""

from __future__ import annotations

import logging
from typing import Annotated, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Header, HTTPException, Query, Request, status
from psycopg.types.json import Jsonb

from app.audit import append_retrieval_event
from app.auth import CurrentUser, require_csrf
from app.database import database_session


logger = logging.getLogger(__name__)
router = APIRouter(prefix="/assistant/chats", tags=["assistant chats"])
MAX_CHAT_LIST = 50
MAX_HISTORY_MESSAGES = 8
MAX_HISTORY_CHARACTERS = 6000
REVOKED_SOURCE_TEXT = "This reply used information that is no longer available to your account."


def _correlation_id(request: Request) -> UUID:
    value = getattr(request.state, "correlation_id", None)
    if not isinstance(value, UUID):
        raise HTTPException(status_code=503, detail="Assistant chat is temporarily unavailable.")
    return value


def _audit(connection: Any, request: Request, user: dict[str, Any], operation: str,
           *, outcome: str = "success", count: int = 0, conversation_id: UUID | None = None,
           reason: str | None = None) -> None:
    append_retrieval_event(
        connection,
        correlation_id=_correlation_id(request),
        actor_user_id=user["user_id_value"],
        operation_key=operation,
        outcome=outcome,
        result_count=count,
        target_type="assistant_chat" if conversation_id else None,
        target_id=conversation_id,
        reason_code=reason,
    )


def _owned_conversation(connection: Any, conversation_id: UUID, owner_id: UUID) -> dict[str, Any] | None:
    return connection.execute(
        """SELECT conversation_id, owner_user_id, title, created_at, updated_at
           FROM assistant_conversations
           WHERE conversation_id = %s AND owner_user_id = %s""",
        (conversation_id, owner_id),
    ).fetchone()


def _safe_message_sources(connection: Any, user: dict[str, Any], sources: list[dict[str, Any]]) -> bool:
    """Recheck access before exposing a historic answer that cited protected data."""
    if not sources:
        return True
    from app.documents import _visible_document
    from app.google import list_selected_google_docs_for_user
    from app.tickets import _ticket_select

    try:
        for source in sources:
            kind, raw_id = source.get("type"), source.get("id")
            if kind in {"ticket", "document"}:
                try:
                    resource_id = UUID(str(raw_id))
                except (TypeError, ValueError):
                    return False
                if kind == "ticket":
                    if _ticket_select(connection, resource_id, user) is None:
                        return False
                elif _visible_document(connection, resource_id, user["user_id_value"]) is None:
                    return False
            elif kind == "google_document":
                allowed = list_selected_google_docs_for_user(user).get("items", [])
                if not any(item.get("file_id") == raw_id for item in allowed):
                    return False
            elif kind == "calendar":
                from app.google import google_connection_available
                if not google_connection_available(user["user_id_value"]):
                    return False
            else:
                return False
    except Exception:
        logger.info("assistant_chat_source_recheck_failed actor_id=%s", user.get("user_id_value"))
        return False
    return True


def _serialize_messages(connection: Any, user: dict[str, Any], conversation_id: UUID) -> list[dict[str, Any]]:
    rows = connection.execute(
        """SELECT message_id, role, content, sources, created_at
           FROM assistant_messages WHERE conversation_id = %s
           ORDER BY sequence_number""",
        (conversation_id,),
    ).fetchall()
    messages = []
    for row in rows:
        sources = row["sources"] if isinstance(row["sources"], list) else []
        authorized = row["role"] != "assistant" or _safe_message_sources(connection, user, sources)
        messages.append({
            "message_id": str(row["message_id"]),
            "role": row["role"],
            "content": row["content"] if authorized else REVOKED_SOURCE_TEXT,
            "sources": sources if authorized else [],
            "created_at": row["created_at"].isoformat(),
        })
    return messages


def create_conversation(request: Request, user: dict[str, Any]) -> dict[str, Any]:
    conversation_id = uuid4()
    with database_session() as connection:
        row = connection.execute(
            """INSERT INTO assistant_conversations (conversation_id, owner_user_id)
               VALUES (%s, %s)
               RETURNING conversation_id, title, created_at, updated_at""",
            (conversation_id, user["user_id_value"]),
        ).fetchone()
        _audit(connection, request, user, "assistant.chat.create", conversation_id=conversation_id)
    return {**row, "conversation_id": str(row["conversation_id"]),
            "created_at": row["created_at"].isoformat(), "updated_at": row["updated_at"].isoformat()}


def load_conversation_context(request: Request, user: dict[str, Any], conversation_id: UUID | None) -> tuple[UUID, list[dict[str, str]]]:
    """Resolve/create a user-owned conversation and provide bounded, sanitized context."""
    if conversation_id is None:
        conversation = create_conversation(request, user)
        conversation_id = UUID(conversation["conversation_id"])
    denied = False
    with database_session() as connection:
        conversation = _owned_conversation(connection, conversation_id, user["user_id_value"])
        if conversation is None:
            _audit(connection, request, user, "assistant.chat.read", outcome="denied",
                   conversation_id=conversation_id, reason="not_found_or_out_of_scope")
            denied = True
            rows = []
        else:
            rows = connection.execute(
                """SELECT role, content, sources FROM assistant_messages
                   WHERE conversation_id = %s ORDER BY sequence_number DESC LIMIT %s""",
                (conversation_id, MAX_HISTORY_MESSAGES),
            ).fetchall()
        context: list[dict[str, str]] = []
        characters = 0
        for row in reversed(rows):
            sources = row["sources"] if isinstance(row["sources"], list) else []
            content = row["content"]
            if row["role"] == "assistant" and not _safe_message_sources(connection, user, sources):
                content = REVOKED_SOURCE_TEXT
            remaining = MAX_HISTORY_CHARACTERS - characters
            if remaining <= 0:
                break
            content = content[:remaining]
            context.append({"role": row["role"], "content": content})
            characters += len(content)
        if not denied:
            _audit(connection, request, user, "assistant.chat.read", count=len(context), conversation_id=conversation_id)
    if denied:
        raise HTTPException(status_code=404, detail="Chat not found.")
    return conversation_id, context


def persist_assistant_turn(request: Request, user: dict[str, Any], conversation_id: UUID,
                           prompt: str, answer: str, sources: list[dict[str, str]]) -> None:
    """Persist only visible user/assistant text and bounded source references."""
    if not answer or len(answer) > 6000:
        raise HTTPException(status_code=503, detail="Assistant chat is temporarily unavailable.")
    with database_session() as connection:
        conversation = connection.execute(
            """SELECT conversation_id FROM assistant_conversations
               WHERE conversation_id = %s AND owner_user_id = %s FOR UPDATE""",
            (conversation_id, user["user_id_value"]),
        ).fetchone()
        if conversation is None:
            raise HTTPException(status_code=404, detail="Chat not found.")
        next_sequence = connection.execute(
            "SELECT coalesce(max(sequence_number), 0) + 1 AS next FROM assistant_messages WHERE conversation_id = %s",
            (conversation_id,),
        ).fetchone()["next"]
        connection.execute(
            """INSERT INTO assistant_messages (message_id, conversation_id, sequence_number, role, content)
               VALUES (%s, %s, %s, 'user', %s)""",
            (uuid4(), conversation_id, next_sequence, prompt),
        )
        connection.execute(
            """INSERT INTO assistant_messages (message_id, conversation_id, sequence_number, role, content, sources)
               VALUES (%s, %s, %s, 'assistant', %s, %s)""",
            (uuid4(), conversation_id, next_sequence + 1, answer, Jsonb(sources[:10])),
        )
        title = " ".join(prompt.split())[:120] or "New chat"
        connection.execute(
            """UPDATE assistant_conversations SET title = CASE WHEN title = 'New chat' THEN %s ELSE title END,
               updated_at = now() WHERE conversation_id = %s AND owner_user_id = %s""",
            (title, conversation_id, user["user_id_value"]),
        )


@router.get("")
def list_chats(request: Request, user: CurrentUser,
               limit: Annotated[int, Query(ge=1, le=MAX_CHAT_LIST)] = MAX_CHAT_LIST) -> dict[str, Any]:
    with database_session() as connection:
        rows = connection.execute(
            """SELECT conversation_id, title, created_at, updated_at
               FROM assistant_conversations WHERE owner_user_id = %s
               ORDER BY updated_at DESC, conversation_id DESC LIMIT %s""",
            (user["user_id_value"], limit),
        ).fetchall()
        _audit(connection, request, user, "assistant.chat.list", count=len(rows))
    return {"items": [{**row, "conversation_id": str(row["conversation_id"]),
                        "created_at": row["created_at"].isoformat(), "updated_at": row["updated_at"].isoformat()}
                       for row in rows]}


@router.post("")
def create_chat(request: Request, user: CurrentUser,
                x_csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None) -> dict[str, Any]:
    require_csrf(request, x_csrf_token)
    return create_conversation(request, user)


@router.get("/{conversation_id}")
def get_chat(conversation_id: UUID, request: Request, user: CurrentUser) -> dict[str, Any]:
    denied = False
    with database_session() as connection:
        conversation = _owned_conversation(connection, conversation_id, user["user_id_value"])
        if conversation is None:
            _audit(connection, request, user, "assistant.chat.read", outcome="denied",
                   conversation_id=conversation_id, reason="not_found_or_out_of_scope")
            denied = True
            messages = []
        else:
            messages = _serialize_messages(connection, user, conversation_id)
            _audit(connection, request, user, "assistant.chat.read", count=len(messages), conversation_id=conversation_id)
    if denied:
        raise HTTPException(status_code=404, detail="Chat not found.")
    return {"conversation": {**conversation, "conversation_id": str(conversation_id),
                              "created_at": conversation["created_at"].isoformat(),
                              "updated_at": conversation["updated_at"].isoformat()},
            "messages": messages}


@router.delete("/{conversation_id}", status_code=204)
def delete_chat(conversation_id: UUID, request: Request, user: CurrentUser,
                x_csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None) -> None:
    require_csrf(request, x_csrf_token)
    with database_session() as connection:
        deleted = connection.execute(
            "DELETE FROM assistant_conversations WHERE conversation_id = %s AND owner_user_id = %s RETURNING conversation_id",
            (conversation_id, user["user_id_value"]),
        ).fetchone()
        _audit(connection, request, user, "assistant.chat.delete",
               outcome="success" if deleted else "denied", count=1 if deleted else 0,
               conversation_id=conversation_id, reason=None if deleted else "not_found_or_out_of_scope")
    if not deleted:
        raise HTTPException(status_code=404, detail="Chat not found.")
