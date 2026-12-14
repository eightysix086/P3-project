# This file stores conversations and their messages in PostgreSQL. A conversation belongs to one account.
# When that account reopens a chat, the server checks whether previously cited sources are still available
# because authorization to see a source can change after the answer was saved.

"""Owner-scoped persistence and API for assistant conversations."""

# Bring in annotations for allowing type descriptions to be resolved later.
from __future__ import annotations

# Bring in logging for recording what the server does.
import logging
# Bring in annotated, any for describing what kind of values the code expects.
from typing import Annotated, Any
# Bring in uuid, a random unique ID for working with unique IDs.
from uuid import UUID, uuid4

# Bring in these tools for receiving web requests and sending responses.
from fastapi import APIRouter, Header, HTTPException, Query, Request, status
# Bring in jsonb for communicating with PostgreSQL.
from psycopg.types.json import Jsonb

# Use append retrieval event from the project’s audit file.
from app.audit import append_retrieval_event
# Use current user, require CSRF from the project’s auth file.
from app.auth import CurrentUser, require_csrf
# Use database session from the project’s database file.
from app.database import database_session


# Save get logger using name on logging as logger.
logger = logging.getLogger(__name__)
# Save a group of web endpoints using prefix set to “/assistant/chats”, tags set to “assistant chats” as router.
router = APIRouter(prefix="/assistant/chats", tags=["assistant chats"])
# Save 50 as max chat list.
MAX_CHAT_LIST = 50
# Save 8 as max history messages.
MAX_HISTORY_MESSAGES = 8
# Save 6000 as max history characters.
MAX_HISTORY_CHARACTERS = 6000
# Save “This reply used information that is no longer available to your acco…” as revoked source text.
REVOKED_SOURCE_TEXT = "This reply used information that is no longer available to your account."


# Find the unique ID used to group audit entries for this request.
def _correlation_id(request: Request) -> UUID:
    # Save getattr using state from request, “correlation_id”, no value as value.
    value = getattr(request.state, "correlation_id", None)
    # Continue here if the check for isinstance using value, uuid fails.
    if not isinstance(value, UUID):
        # Stop this path by raising a web error response using status code set to 503, detail set to “Assistant chat is temporarily unavailable.”.
        raise HTTPException(status_code=503, detail="Assistant chat is temporarily unavailable.")
    # Return value to the caller.
    return value


# Work with audit.
def _audit(connection: Any, request: Request, user: dict[str, Any], operation: str,
           # Accept outcome as str.
           *, outcome: str = "success", count: int = 0, conversation_id: UUID | None = None,
           # Accept reason as str combined with no value.
           reason: str | None = None) -> None:
    # Write the details below to the security audit trail. The reason, outcome and count explain what
    # happened, and the request ID links this event to the action that caused it.
    append_retrieval_event(
        # Use connection in the operation started above.
        connection,
        # Give this call correlation ID using request for correlation ID.
        correlation_id=_correlation_id(request),
        # Record which authenticated account caused this event by using its database ID.
        actor_user_id=user["user_id_value"],
        # Give this call operation for operation key.
        operation_key=operation,
        # Give this call outcome for outcome.
        outcome=outcome,
        # Give this call count for result count.
        result_count=count,
        # Give this call “assistant_chat” when conversation ID, otherwise no value for target type.
        target_type="assistant_chat" if conversation_id else None,
        # Give this call conversation ID for target ID.
        target_id=conversation_id,
        # Give this call reason for reason code.
        reason_code=reason,
    )


# Look up the conversation using both its ID and the signed-in owner’s ID. Using both conditions together
# prevents a different signed-in account from loading the chat by entering its ID.
def _owned_conversation(connection: Any, conversation_id: UUID, owner_id: UUID) -> dict[str, Any] | None:
    # Return one result row from the result of running a database read involving assistant conversations with conversation ID and owner ID to the caller.
    return connection.execute(
        # Read matching data from the assistant_conversations table. The WHERE conditions decide which rows
        # qualify. The driver receives the values for the placeholders separately from the query text.
        """SELECT conversation_id, owner_user_id, title, created_at, updated_at
           FROM assistant_conversations
           WHERE conversation_id = %s AND owner_user_id = %s""",
        # Use conversation ID and owner ID in the operation started above.
        (conversation_id, owner_id),
    ).fetchone()


# Recheck each source cited by an old reply. For internal sources, use today’s ticket or document
# permissions. For Google sources, check the current connection and, for Docs, that the file is still
# selected. Any failed recheck causes the caller to withhold the stored answer and its sources.
def _safe_message_sources(connection: Any, user: dict[str, Any], sources: list[dict[str, Any]]) -> bool:
    """Recheck access before exposing a historic answer that cited protected data."""
    # There is no cited record to recheck for this answer, so the source check can finish successfully.
    if not sources:
        # Return yes to the caller.
        return True
    # Use visible document from the project’s documents file.
    from app.documents import _visible_document
    # Use Google connection binding, list selected Google docs for user from the project’s Google file.
    from app.google import google_connection_binding, list_selected_google_docs_for_user
    # Use document read role, has permission from the project’s policy file.
    from app.policy import DOCUMENT_READ_ROLE, has_permission
    # Use ticket select from the project’s tickets file.
    from app.tickets import _ticket_select

    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Repeat these steps for each source in sources.
        for source in sources:
            # Save “type” from source if present and “id” from source if present as kind and raw ID.
            kind, raw_id = source.get("type"), source.get("id")
            # Continue here if kind appears in “ticket” and “document”.
            if kind in {"ticket", "document"}:
                # Try the indented steps so the error handling below can respond if something fails.
                try:
                    # Save a standard unique ID using raw ID as text as resource ID.
                    resource_id = UUID(str(raw_id))
                # Use this recovery path if type error and value error occurs.
                except (TypeError, ValueError):
                    # Return no to the caller.
                    return False
                # Continue here if kind equals “ticket”.
                if kind == "ticket":
                    # Continue here if ticket select using connection, resource ID, user is no value.
                    if _ticket_select(connection, resource_id, user) is None:
                        # Return no to the caller.
                        return False
                # If the previous checks failed, try this case when the opposite of has permission using user, document read role or visible document using connection, resource ID, “user_id_value” in user is no value.
                elif (
                    # Use the opposite of has permission using user, document read role or visible document using connection, resource ID, “user_id_value” in user is no value in the operation started above.
                    not has_permission(user, DOCUMENT_READ_ROLE)
                    # Include this condition in the check above.
                    or _visible_document(connection, resource_id, user["user_id_value"]) is None
                ):
                    # Return no to the caller.
                    return False
            # If the previous checks failed, try this case when kind appears in “google_document” and “calendar”.
            elif kind in {"google_document", "calendar"}:
                # Save “connection_binding” from source if present as binding.
                binding = source.get("connection_binding")
                # Continue here if the opposite of binding or binding differs from Google connection binding using “user_id_value” in user.
                if not binding or binding != google_connection_binding(user["user_id_value"]):
                    # Return no to the caller.
                    return False
                # Continue here if kind equals “google_document”.
                if kind == "google_document":
                    # Save “items” from list selected Google docs for user using user, using an empty list when it is missing as allowed.
                    allowed = list_selected_google_docs_for_user(user).get("items", [])
                    # Continue here if the check for whether any item meets the check in “file_id” from item if present equals raw ID for each item in allowed fails.
                    if not any(item.get("file_id") == raw_id for item in allowed):
                        # Return no to the caller.
                        return False
            elif kind in {"company_google_catalogue", "company_google_document"}:
                from app.company_documents import verify_google_source

                if not verify_google_source(connection, user, source):
                    return False
            # Use this path when none of the preceding conditions matched.
            else:
                # Return no to the caller.
                return False
    # Use this recovery path if exception occurs.
    except Exception:
        # Write a info entry to the log about “assistant_chat_source_recheck_failed actor_id=%s”.
        logger.info("assistant_chat_source_recheck_failed actor_id=%s", user.get("user_id_value"))
        # Return no to the caller.
        return False
    # Return yes to the caller.
    return True


# Read saved messages in the order they were written. Check whether each answer can still be displayed and
# attach the current status of any allowed Calendar drafts. This is how an old chat can show that a draft
# was created, cancelled or expired.
def _serialize_messages(connection: Any, user: dict[str, Any], conversation_id: UUID) -> list[dict[str, Any]]:
    # Save all result rows from the result of running a database read involving assistant messages with conversation ID as rows.
    rows = connection.execute(
        # Read matching data from the assistant_messages table. The WHERE conditions decide which rows
        # qualify. The driver receives the values for the placeholders separately from the query text.
        """SELECT message_id, role, content, sources, created_at, calendar_draft_ids, action_ticket_ids
           FROM assistant_messages WHERE conversation_id = %s
           ORDER BY sequence_number""",
        # Use conversation ID in the operation started above.
        (conversation_id,),
    ).fetchall()
    # Use Google calendar create, has permission from the project’s policy file.
    from app.action_tickets import owned_action_tickets
    from app.policy import GOOGLE_CALENDAR_CREATE, has_permission

    # Save draft for each row in rows as draft IDs.
    draft_ids = {draft for row in rows for draft in row["calendar_draft_ids"]}
    # Start a lookup table named drafts.
    drafts = {}
    # Continue here if draft IDs and has permission using user, Google calendar create.
    if draft_ids and has_permission(user, GOOGLE_CALENDAR_CREATE):
        # Repeat these steps for each draft in the result of running a database read involving calendar event approvals, Google connections with “user_id_value” in user and a list made from draft IDs.
        for draft in connection.execute(
            # Read matching data from the calendar_event_approvals table. The WHERE conditions decide which
            # rows qualify. The driver receives the values for the placeholders separately from the query
            # text.
            """SELECT a.draft_id, a.parameters, CASE
                   WHEN a.completed_at IS NOT NULL THEN 'created'
                   WHEN a.consumed_at IS NOT NULL THEN 'submitted'
                   WHEN a.cancelled_at IS NOT NULL THEN 'cancelled'
                   WHEN a.expires_at <= now() THEN 'expired'
                   ELSE 'pending' END AS state
               FROM calendar_event_approvals a
               JOIN google_connections g ON g.user_id = a.owner_user_id AND g.google_subject = a.google_subject
               WHERE a.owner_user_id = %s AND a.draft_id = ANY(%s)""",
            # Use “user_id_value” in user and a list made from draft IDs in the operation started above.
            (user["user_id_value"], list(draft_ids)),
        ):
            # Save a record with fields from “parameters” in draft, “state”, “conflict_check_available” as “draft_id” in draft in drafts.
            drafts[draft["draft_id"]] = {
                # Include all the fields from “parameters” in draft.
                **draft["parameters"], "state": draft["state"], "conflict_check_available": False,
            }
    action_ids = list({ticket for row in rows for ticket in row["action_ticket_ids"]})
    actions = {ticket["ticket_id"]: ticket for ticket in
               owned_action_tickets(connection, user, action_ids)} if action_ids else {}

    # Start a list named messages.
    messages = []
    # Repeat these steps for each row in rows.
    for row in rows:
        # Save “sources” in row when isinstance using “sources” in row, list, otherwise an empty list as sources.
        sources = row["sources"] if isinstance(row["sources"], list) else []
        # Keep the user’s own message visible. For a saved assistant reply, ask the source checker whether
        # all cited material is still visible to this account.
        authorized = row["role"] != "assistant" or _safe_message_sources(connection, user, sources)
        # Append a record with “calendar_event_drafts”, “message_id”, “role”, “content” and more fields to messages.
        messages.append({
            # Put draft ID in drafts for each draft ID in “calendar_draft_ids” in row where draft ID appears in drafts when authorized, otherwise an empty list in the “calendar_event_drafts” field.
            "action_tickets": [
                actions[str(ticket_id)] for ticket_id in row["action_ticket_ids"] if str(ticket_id) in actions
            ] if authorized else [],
            "calendar_event_drafts": [
                # Use draft ID in drafts in the operation started above.
                drafts[draft_id] for draft_id in row["calendar_draft_ids"] if draft_id in drafts
            # Use authorized in the operation started above.
            ] if authorized else [],
            # Put “message_id” in row as text in the “message_id” field.
            "message_id": str(row["message_id"]),
            # Put “role” in row in the “role” field.
            "role": row["role"],
            # Send the original content only after the access check passes. If a cited resource is no
            # longer visible, return the replacement message for that reply.
            "content": row["content"] if authorized else REVOKED_SOURCE_TEXT,
            # Put key paired with value for each key and value in items on source where key differs from “connection_binding” for each source in sources when authorized, otherwise an empty list in the “sources” field.
            "sources": [
                # Use key paired with value for each key and value in items on source where key differs from “connection_binding” in the operation started above.
                {key: value for key, value in source.items() if key != "connection_binding"}
                # Use source in the operation started above.
                for source in sources
            # Use authorized in the operation started above.
            ] if authorized else [],
            # Put isoformat on “created_at” in row in the “created_at” field.
            "created_at": row["created_at"].isoformat(),
        })
    # Return messages to the caller.
    return messages


# Create conversation.
def create_conversation(request: Request, user: dict[str, Any]) -> dict[str, Any]:
    # Save a random unique ID as conversation ID.
    conversation_id = uuid4()
    # Open a transaction for the database steps indented below. Related changes are committed together when
    # the block finishes successfully, and an exception leaving the block rolls those changes back.
    with database_session() as connection:
        # Save one result row from the result of running a database insert involving assistant conversations with conversation ID and “user_id_value” in user as row.
        row = connection.execute(
            # Add a row to the assistant_conversations table. Return fields from the affected row so the
            # caller can tell whether a change happened. The driver receives the values for the
            # placeholders separately from the query text.
            """INSERT INTO assistant_conversations (conversation_id, owner_user_id)
               VALUES (%s, %s)
               RETURNING conversation_id, title, created_at, updated_at""",
            # Use conversation ID and “user_id_value” in user in the operation started above.
            (conversation_id, user["user_id_value"]),
        ).fetchone()
        # Run audit using connection.
        _audit(connection, request, user, "assistant.chat.create", conversation_id=conversation_id)
    # Return a record with fields from row, “conversation_id”, “created_at”, “updated_at” to the caller.
    return {**row, "conversation_id": str(row["conversation_id"]),
            # Put isoformat on “created_at” in row in the “created_at” field.
            "created_at": row["created_at"].isoformat(), "updated_at": row["updated_at"].isoformat()}


# Prepare the history that goes into the next assistant turn. Resolve the conversation for the signed-in
# owner and build the permitted context from its stored messages.
def load_conversation_context(request: Request, user: dict[str, Any], conversation_id: UUID | None) -> tuple[UUID, list[dict[str, Any]]]:
    """Resolve/create a user-owned conversation and provide bounded, sanitized context."""
    # Continue here if conversation ID is no value.
    if conversation_id is None:
        # Save create conversation using request, user as conversation.
        conversation = create_conversation(request, user)
        # Save a standard unique ID using “conversation_id” in conversation as conversation ID.
        conversation_id = UUID(conversation["conversation_id"])
    # Mark denied as false for the checks that follow.
    denied = False
    # Open a transaction for the database steps indented below. Related changes are committed together when
    # the block finishes successfully, and an exception leaving the block rolls those changes back.
    with database_session() as connection:
        # Save owned conversation using connection, conversation ID, “user_id_value” in user as conversation.
        conversation = _owned_conversation(connection, conversation_id, user["user_id_value"])
        # Continue here if conversation is no value.
        if conversation is None:
            # Run audit using connection.
            _audit(connection, request, user, "assistant.chat.read", outcome="denied",
                   # Give this call conversation ID for conversation ID.
                   conversation_id=conversation_id, reason="not_found_or_out_of_scope")
            # Mark denied as true for the checks that follow.
            denied = True
            # Start a list named rows.
            rows = []
        # Use this path when none of the preceding conditions matched.
        else:
            # Save all result rows from the result of running a database read involving assistant messages with conversation ID and max history messages as rows.
            rows = connection.execute(
                # Read matching data from the assistant_messages table. The WHERE conditions decide which
                # rows qualify. The driver receives the values for the placeholders separately from the
                # query text.
                """SELECT role, content, sources, workflow_state, action_ticket_ids FROM assistant_messages
                   WHERE conversation_id = %s ORDER BY sequence_number DESC LIMIT %s""",
                # Use conversation ID and max history messages in the operation started above.
                (conversation_id, MAX_HISTORY_MESSAGES),
            ).fetchall()
        # Start a list named context.
        context: list[dict[str, Any]] = []
        # Save 0 as characters.
        characters = 0
        # Spend the history budget on the newest turns first, then restore conversation order.
        for row in rows:
            # Save “sources” in row when isinstance using “sources” in row, list, otherwise an empty list as sources.
            sources = row["sources"] if isinstance(row["sources"], list) else []
            # Save “content” in row as content.
            content = row["content"]
            # Continue here if “role” in row equals “assistant” and the opposite of safe message sources using connection, user, sources.
            allowed = row["role"] != "assistant" or _safe_message_sources(connection, user, sources)
            if not allowed:
                # Save revoked source text as content.
                content = REVOKED_SOURCE_TEXT
                # Start a list named sources.
                sources = []
            # Save max history characters minus characters as remaining.
            remaining = MAX_HISTORY_CHARACTERS - characters
            # Continue here if remaining is at most 0.
            if remaining <= 0:
                # Stop going through the remaining items in this loop.
                break
            # Save the part of content from the beginning up to remaining as content.
            content = content[:remaining]
            # Append a record with “role”, “content”, “sources” to context.
            context.append({"role": row["role"], "content": content, "sources": sources,
                            "workflow": row["workflow_state"] if allowed else {},
                            "action_ticket_ids": row["action_ticket_ids"] if allowed else []})
            # Update characters using its current value plus the length of content.
            characters += len(content)
        context.reverse()
        # Continue here if the check for denied fails.
        if not denied:
            # Run audit using connection.
            _audit(connection, request, user, "assistant.chat.read", count=len(context), conversation_id=conversation_id)
    # Continue here if denied.
    if denied:
        # Stop this path by raising a web error response using status code set to 404, detail set to “Chat not found.”.
        raise HTTPException(status_code=404, detail="Chat not found.")
    # Return conversation ID and context to the caller.
    return conversation_id, context


# Save the user’s message and the assistant’s reply with the same conversation ID. Keeping their sources
# and draft references with the reply lets the server recheck access when the chat is reopened.
def persist_assistant_turn(request: Request, user: dict[str, Any], conversation_id: UUID,
                           # Accept prompt as str.
                           prompt: str, answer: str, sources: list[dict[str, str]],
                           # Accept calendar draft IDs as uuid in list combined with no value.
                           *, calendar_draft_ids: list[UUID] | None = None,
                           action_ticket_ids: list[UUID] | None = None,
                           workflow_state: dict[str, Any] | None = None) -> None:
    """Persist each exchange with its bounded source and Calendar draft references."""
    # Continue here if the opposite of answer or the length of answer is greater than 6000.
    if not answer or len(answer) > 6000:
        # Stop this path by raising a web error response using status code set to 503, detail set to “Assistant chat is temporarily unavailable.”.
        raise HTTPException(status_code=503, detail="Assistant chat is temporarily unavailable.")
    # Open a transaction for the database steps indented below. Related changes are committed together when
    # the block finishes successfully, and an exception leaving the block rolls those changes back.
    with database_session() as connection:
        # Save one result row from the result of running a database read involving assistant conversations with conversation ID and “user_id_value” in user as conversation.
        conversation = connection.execute(
            # Read matching data from the assistant_conversations table. Lock the selected rows until the
            # transaction finishes so another transaction cannot modify them mid-check. The driver receives
            # the values for the placeholders separately from the query text.
            """SELECT conversation_id FROM assistant_conversations
               WHERE conversation_id = %s AND owner_user_id = %s FOR UPDATE""",
            # Use conversation ID and “user_id_value” in user in the operation started above.
            (conversation_id, user["user_id_value"]),
        ).fetchone()
        # Continue here if conversation is no value.
        if conversation is None:
            # Stop this path by raising a web error response using status code set to 404, detail set to “Chat not found.”.
            raise HTTPException(status_code=404, detail="Chat not found.")
        # Save “next” in one result row from the result of running “SELECT coalesce(max(sequence_number), 0) + 1 AS next FROM assistant_…” with conversation ID as next sequence.
        next_sequence = connection.execute(
            # Read matching data from the assistant_messages table. The WHERE conditions decide which rows
            # qualify. The driver receives the values for the placeholders separately from the query text.
            "SELECT coalesce(max(sequence_number), 0) + 1 AS next FROM assistant_messages WHERE conversation_id = %s",
            # Use conversation ID in the operation started above.
            (conversation_id,),
        # Use “next” in the operation started above.
        ).fetchone()["next"]
        # Run a database insert involving assistant messages.
        connection.execute(
            # Add a row to the assistant_messages table. The driver receives the values for the
            # placeholders separately from the query text.
            """INSERT INTO assistant_messages (message_id, conversation_id, sequence_number, role, content)
               VALUES (%s, %s, %s, 'user', %s)""",
            # Use a group of 4 items in the operation started above.
            (uuid4(), conversation_id, next_sequence, prompt),
        )
        # Run a database insert involving assistant messages.
        connection.execute(
            # Add a row to the assistant_messages table. The driver receives the values for the
            # placeholders separately from the query text.
            """INSERT INTO assistant_messages
                   (message_id, conversation_id, sequence_number, role, content, sources, calendar_draft_ids, action_ticket_ids, workflow_state)
               VALUES (%s, %s, %s, 'assistant', %s, %s, %s, %s, %s)""",
            (uuid4(), conversation_id, next_sequence + 1, answer, Jsonb(sources), calendar_draft_ids or [],
             action_ticket_ids or [], Jsonb(workflow_state or {})),
        )
        # Save the part of join using split on prompt on “” from the beginning up to 120 or “New chat” as title.
        title = " ".join(prompt.split())[:120] or "New chat"
        # Run a database update involving assistant conversations.
        connection.execute(
            # Change the matching records in the assistant_conversations table. The WHERE conditions decide
            # which rows qualify. The driver receives the values for the placeholders separately from the
            # query text.
            """UPDATE assistant_conversations SET title = CASE WHEN title = 'New chat' THEN %s ELSE title END,
               updated_at = now() WHERE conversation_id = %s AND owner_user_id = %s""",
            # Use title and conversation ID and “user_id_value” in user in the operation started above.
            (title, conversation_id, user["user_id_value"]),
        )


# Connect GET /assistant/chats to the handler below. GET is the HTTP method the browser uses here to
# retrieve information or open a view.
@router.get("")
# List chats.
def list_chats(request: Request, user: CurrentUser,
               # Accept limit as int and query using ge set to 1, le set to max chat list in annotated.
               limit: Annotated[int, Query(ge=1, le=MAX_CHAT_LIST)] = MAX_CHAT_LIST) -> dict[str, Any]:
    # Open a transaction for the database steps indented below. Related changes are committed together when
    # the block finishes successfully, and an exception leaving the block rolls those changes back.
    with database_session() as connection:
        # Save all result rows from the result of running a database read involving assistant conversations with “user_id_value” in user and limit as rows.
        rows = connection.execute(
            # Read matching data from the assistant_conversations table. The WHERE conditions decide which
            # rows qualify. The driver receives the values for the placeholders separately from the query
            # text.
            """SELECT conversation_id, title, created_at, updated_at
               FROM assistant_conversations WHERE owner_user_id = %s
               ORDER BY updated_at DESC, conversation_id DESC LIMIT %s""",
            # Use “user_id_value” in user and limit in the operation started above.
            (user["user_id_value"], limit),
        ).fetchall()
        # Run audit using connection.
        _audit(connection, request, user, "assistant.chat.list", count=len(rows))
    # Return a record with “items” to the caller.
    return {"items": [{**row, "conversation_id": str(row["conversation_id"]),
                        # Put isoformat on “created_at” in row in the “created_at” field.
                        "created_at": row["created_at"].isoformat(), "updated_at": row["updated_at"].isoformat()}
                       # Use row in the operation started above.
                       for row in rows]}


# Connect POST /assistant/chats to the handler below. POST is the HTTP method the client uses here to
# submit information or request an action.
@router.post("")
# Create chat.
def create_chat(request: Request, user: CurrentUser,
                # Accept x CSRF token as str combined with no value and header using alias set to “X-CSRF-Token” in annotated.
                x_csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None) -> dict[str, Any]:
    # Compare the form’s X-CSRF-Token header with the token in this browser session. Stop before changing
    # data if the header is missing or does not match.
    require_csrf(request, x_csrf_token)
    # Return create conversation using request, user to the caller.
    return create_conversation(request, user)


# Connect GET /assistant/chats/{conversation_id} to the handler below. GET is the HTTP method the browser
# uses here to retrieve information or open a view. A name in braces is a value taken from that part of the
# URL and passed to the function.
@router.get("/{conversation_id}")
# Read chat.
def get_chat(conversation_id: UUID, request: Request, user: CurrentUser) -> dict[str, Any]:
    # Mark denied as false for the checks that follow.
    denied = False
    # Open a transaction for the database steps indented below. Related changes are committed together when
    # the block finishes successfully, and an exception leaving the block rolls those changes back.
    with database_session() as connection:
        # Save owned conversation using connection, conversation ID, “user_id_value” in user as conversation.
        conversation = _owned_conversation(connection, conversation_id, user["user_id_value"])
        # Continue here if conversation is no value.
        if conversation is None:
            # Run audit using connection.
            _audit(connection, request, user, "assistant.chat.read", outcome="denied",
                   # Give this call conversation ID for conversation ID.
                   conversation_id=conversation_id, reason="not_found_or_out_of_scope")
            # Mark denied as true for the checks that follow.
            denied = True
            # Start a list named messages.
            messages = []
        # Use this path when none of the preceding conditions matched.
        else:
            # Save serialize messages using connection, user, conversation ID as messages.
            messages = _serialize_messages(connection, user, conversation_id)
            # Run audit using connection.
            _audit(connection, request, user, "assistant.chat.read", count=len(messages), conversation_id=conversation_id)
    # Continue here if denied.
    if denied:
        # Stop this path by raising a web error response using status code set to 404, detail set to “Chat not found.”.
        raise HTTPException(status_code=404, detail="Chat not found.")
    # Return a record with “conversation”, “messages” to the caller.
    return {"conversation": {**conversation, "conversation_id": str(conversation_id),
                              # Put isoformat on “created_at” in conversation in the “created_at” field.
                              "created_at": conversation["created_at"].isoformat(),
                              # Put isoformat on “updated_at” in conversation in the “updated_at” field.
                              "updated_at": conversation["updated_at"].isoformat()},
            # Put messages in the “messages” field.
            "messages": messages}


# Connect DELETE /assistant/chats/{conversation_id} to the handler below. DELETE is the HTTP method the
# client uses here to request removal of a record. A name in braces is a value taken from that part of the
# URL and passed to the function.
@router.delete("/{conversation_id}", status_code=204)
# Delete chat.
def delete_chat(conversation_id: UUID, request: Request, user: CurrentUser,
                # Accept x CSRF token as str combined with no value and header using alias set to “X-CSRF-Token” in annotated.
                x_csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None) -> None:
    # Compare the form’s X-CSRF-Token header with the token in this browser session. Stop before changing
    # data if the header is missing or does not match.
    require_csrf(request, x_csrf_token)
    # Open a transaction for the database steps indented below. Related changes are committed together when
    # the block finishes successfully, and an exception leaving the block rolls those changes back.
    with database_session() as connection:
        # Save one result row from the result of running “DELETE FROM assistant_conversations WHERE conversation_id = %s AND o…” with conversation ID and “user_id_value” in user as deleted.
        deleted = connection.execute(
            # Remove the matching records from the assistant_conversations table. Return fields from the
            # affected row so the caller can tell whether a change happened. The WHERE conditions decide
            # which rows qualify. The driver receives the values for the placeholders separately from the
            # query text.
            "DELETE FROM assistant_conversations WHERE conversation_id = %s AND owner_user_id = %s RETURNING conversation_id",
            # Use conversation ID and “user_id_value” in user in the operation started above.
            (conversation_id, user["user_id_value"]),
        ).fetchone()
        # Run audit using connection.
        _audit(connection, request, user, "assistant.chat.delete",
               # Give this call “success” when deleted, otherwise “denied” for outcome.
               outcome="success" if deleted else "denied", count=1 if deleted else 0,
               # Give this call conversation ID for conversation ID.
               conversation_id=conversation_id, reason=None if deleted else "not_found_or_out_of_scope")
    # Continue here if the check for deleted fails.
    if not deleted:
        # Stop this path by raising a web error response using status code set to 404, detail set to “Chat not found.”.
        raise HTTPException(status_code=404, detail="Chat not found.")
