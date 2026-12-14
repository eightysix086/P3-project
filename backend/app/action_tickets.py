"""Owner-authorized execution of persistent assistant proposals."""

from datetime import datetime, timedelta, timezone
import logging
from typing import Annotated, Any, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Header, HTTPException, Request
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, ValidationError

from app import company_documents, documents, google, google_documents, tickets
from app.audit import append_retrieval_event
from app.auth import CurrentUser, _user_query, require_csrf
from app.database import database_session
from app.policy import (
    DOCUMENT_CREATE, DOCUMENT_READ_ROLE, GOOGLE_CALENDAR_CREATE,
    TICKET_CREATE_ASSISTANT, TICKET_CREATE_OWN, has_permission, require_permission,
)

router = APIRouter(prefix="/action-tickets", tags=["assistant action tickets"])
logger = logging.getLogger(__name__)

# Only these server-defined operations can be proposed. The presentation text
# is generated from this catalogue and never interpreted as an instruction.
Action = Literal["calendar.create", "document.create", "google.document.create", "google.document.share", "support.create"]
_GOOGLE_DOCUMENT_ACTIONS = {"google.document.create", "google.document.share"}
_PLANS = {
    "calendar.create": ("Create a Google Calendar event", "Google Calendar",
                        "Check Calendar permission and the original connection, then create the event on its primary calendar."),
    "document.create": ("Create a Company X document", "Company X library",
                        "Check document permissions, then save the exact title and text in the internal library."),
    "google.document.create": ("Create Google Doc", "My Drive root",
                               "Create the Google Doc, verify the approved text and apply the reader permission shown below, if included."),
    "google.document.share": ("Share registered Google Doc", "One Google file",
                              "Verify you own this P3-created file and grant the listed account read access in Google Drive."),
    "support.create": ("Create a support ticket", "Support tickets",
                       "Check ticket creation permission, then open a support ticket under your account."),
}
_PERMISSIONS = {
    "calendar.create": (GOOGLE_CALENDAR_CREATE,),
    "document.create": (DOCUMENT_CREATE, DOCUMENT_READ_ROLE),
    "google.document.create": (DOCUMENT_CREATE, DOCUMENT_READ_ROLE),
    "google.document.share": (DOCUMENT_CREATE, DOCUMENT_READ_ROLE),
    "support.create": (),
}
_SELECT = """
    SELECT a.*, u.display_name,
           CASE WHEN a.status = 'pending' AND a.expires_at <= clock_timestamp()
                THEN 'expired' ELSE a.status END AS visible_status
    FROM assistant_action_tickets a JOIN users u ON u.user_id = a.owner_user_id
    WHERE a.owner_user_id = %s
"""


class Decision(BaseModel):
    # The caller selects a decision only. Execution parameters are immutable
    # through the API and are always taken from the saved ticket.
    model_config = ConfigDict(extra="forbid")
    decision: Literal["approve", "decline"]


def authorize_action(operation: Action, user: dict[str, Any]) -> None:
    if operation == "support.create" and not has_permission(user, TICKET_CREATE_OWN):
        require_permission(user, TICKET_CREATE_ASSISTANT)
    for permission in _PERMISSIONS[operation]:
        require_permission(user, permission)


def _validate(operation: Action, parameters: dict[str, Any], user: dict[str, Any]) -> BaseModel:
    authorize_action(operation, user)
    if operation == "calendar.create":
        payload = google.GoogleCalendarEventCreate.model_validate(parameters)
        google._validate_calendar_event(payload)
        return payload
    if operation == "google.document.create":
        return google_documents.GoogleDocumentDraft.model_validate(parameters)
    if operation == "google.document.share":
        return google_documents.GoogleDocumentShare.model_validate(parameters)
    if operation == "document.create":
        return documents.DocumentCreate.model_validate(parameters)
    return tickets.TicketCreate.model_validate(parameters)


def _view(row: dict[str, Any], drive_access: bool = False) -> dict[str, Any]:
    title, target, plan = _PLANS[row["operation"]]
    result = row["result"]
    if row["operation"] == "google.document.create" and row["drive_file_id"]:
        result = {**(result or {}), "google_doc_id": row["drive_file_id"],
                  "google_doc_url": google_documents.google_document_url(row["drive_file_id"])}
    parameters = row["parameters"]
    if reader := parameters.get("company_reader"):
        parameters = {**parameters, "company_reader": {"email": reader["email"]}}
    return {
        "ticket_id": str(row["ticket_id"]), "status": row["visible_status"],
        "requester_name": row["display_name"], "roles": row["requester_roles"],
        "original_request": row["original_request"], "operation": title,
        "operation_key": row["operation"], "target": target,
        "calendar_identity": row["calendar_identity"], "plan": plan,
        "parameters": parameters, "created_at": row["created_at"],
        "expires_at": row["expires_at"], "decided_at": row["decided_at"],
        "finished_at": row["finished_at"], "outcome": result,
        "drive_access": drive_access if row["operation"] in _GOOGLE_DOCUMENT_ACTIONS else None,
    }


def owned_action_tickets(connection: Any, user: dict[str, Any], ids: list[UUID] | None = None) -> list[dict[str, Any]]:
    owner_id = user["user_id_value"]
    if ids is not None:
        rows = connection.execute(_SELECT + " AND a.ticket_id = ANY(%s)", (owner_id, ids))
    else:
        rows = connection.execute(_SELECT + " ORDER BY a.created_at DESC LIMIT 100", (owner_id,))
    from app.assistant_chats import _safe_message_sources

    items = []
    drive_connection = None
    checked_drive = False
    for row in rows:
        drive_access = False
        if row["operation"] in _GOOGLE_DOCUMENT_ACTIONS:
            if not checked_drive:
                drive_connection = google._connection(owner_id)
                checked_drive = True
            same_account = drive_connection and drive_connection["google_subject"] == row["google_subject"]
            drive_access = bool(same_account and google._has_granted_scope(
                owner_id, drive_connection, google.DRIVE_FILE_SCOPE,
            ))
        item = _view(row, drive_access)
        if row["operation"] in _GOOGLE_DOCUMENT_ACTIONS and not same_account:
            item["outcome"] = None
        if row["source_refs"] and not _safe_message_sources(connection, user, row["source_refs"]):
            item.update(parameters={}, outcome=None, source_unavailable=True)
        items.append(item)
    return items


def _audit(connection, request, user_id, ticket_id, operation, outcome, reason=None):
    append_retrieval_event(
        connection, correlation_id=request.state.correlation_id, actor_user_id=user_id,
        operation_key=operation, outcome=outcome, result_count=int(outcome == "success"),
        target_type="action_ticket", target_id=ticket_id, reason_code=reason,
    )


def _chat_action(connection, user_id: UUID, conversation_id: UUID, ticket_id: UUID, *, lock=False):
    # Knowing a ticket ID is not enough. Revisions must belong to this signed-in user's chat.
    return connection.execute(
        _SELECT + """ AND a.ticket_id = %s AND EXISTS (
            SELECT 1 FROM assistant_conversations AS c JOIN assistant_messages AS m USING (conversation_id)
            WHERE c.conversation_id = %s AND c.owner_user_id = a.owner_user_id AND a.ticket_id = ANY(m.action_ticket_ids)
        )""" + (" FOR UPDATE OF a" if lock else ""), (user_id, ticket_id, conversation_id),
    ).fetchone()


def chat_revision_candidates(user: dict[str, Any], conversation_id: UUID) -> list[dict[str, Any]]:
    from app.assistant_chats import _safe_message_sources

    # Look beyond the bounded model history. A proposal remains in this chat until its own deadline.
    with database_session() as connection:
        rows = connection.execute(
            _SELECT + """ AND a.operation <> 'google.document.share' AND EXISTS (
                SELECT 1 FROM assistant_conversations AS c JOIN assistant_messages AS m USING (conversation_id)
                WHERE c.conversation_id = %s AND c.owner_user_id = a.owner_user_id AND a.ticket_id = ANY(m.action_ticket_ids)
            ) ORDER BY a.created_at DESC, a.ticket_id""",
            (user["user_id_value"], conversation_id),
        ).fetchall()
        return [row for row in rows if row["visible_status"] != "superseded"
                and _safe_message_sources(connection, user, row["source_refs"])]


def action_for_revision(user: dict[str, Any], conversation_id: UUID, ticket_id: UUID):
    from app.assistant_chats import _safe_message_sources

    with database_session() as connection:
        row = _chat_action(connection, user["user_id_value"], conversation_id, ticket_id)
        if not row or not _safe_message_sources(connection, user, row["source_refs"]):
            raise HTTPException(409, "The original proposal or its sources are no longer available.")
        if row["operation"] == "calendar.create":
            proposal = connection.execute(
                """SELECT workflow_state #>> '{fields,time_zone}' AS time_zone
                   FROM assistant_messages WHERE conversation_id = %s AND %s = ANY(action_ticket_ids)
                   ORDER BY sequence_number DESC LIMIT 1""",
                (conversation_id, ticket_id),
            ).fetchone()
            row["time_zone"] = proposal["time_zone"] if proposal else None
    return row


def prepare_action_ticket(
    request: Request, user: dict[str, Any], operation: Action, parameters: dict[str, Any],
    original_request: str, *, ticket_id: UUID | None = None,
    source_refs: list[dict[str, Any]] | None = None,
    replaces: tuple[UUID, UUID] | None = None,
) -> dict[str, Any]:
    owner_id = user["user_id_value"]
    ticket_id = ticket_id or uuid4()
    deadline = datetime.now(timezone.utc) + timedelta(minutes=30)
    subject = identity = None
    drive_access = False
    if operation == "calendar.create":
        parameters = {**parameters, "draft_id": ticket_id}
    elif operation == "document.create":
        parameters = {**parameters, "document_id": ticket_id}
    elif operation == "google.document.create":
        recipient = google_documents.company_reader_for(owner_id)
        parameters = {**parameters, "company_reader": recipient}
    try:
        payload = _validate(operation, parameters, user)
    except ValidationError:
        raise HTTPException(422, "Complete the required fields before preparing this ticket.") from None
    if isinstance(payload, google.GoogleCalendarEventCreate):
        linked = google._connection(owner_id)
        if not linked or not google._has_granted_scope(owner_id, linked, google.CALENDAR_SCOPE):
            raise HTTPException(409, "Connect Google and grant Calendar access before preparing an event.")
        subject, identity = linked["google_subject"], linked.get("google_email")
        deadline = min(deadline, payload.start)
    if operation in _GOOGLE_DOCUMENT_ACTIONS:
        linked = google._connection(owner_id)
        if not linked:
            raise HTTPException(409, "Connect your Google account in Documents before preparing a Google Doc.")
        subject, identity = linked["google_subject"], linked.get("google_email")
        drive_access = google._has_granted_scope(owner_id, linked, google.DRIVE_FILE_SCOPE)
    exact = payload.model_dump(mode="json", exclude_none=operation in _GOOGLE_DOCUMENT_ACTIONS)
    with database_session() as connection:
        if replaces:
            from app.assistant_chats import _safe_message_sources

            conversation_id, previous_id = replaces
            previous = _chat_action(connection, owner_id, conversation_id, previous_id, lock=True)
            if (not previous or previous["visible_status"] != "pending" or previous["operation"] != operation
                    or previous["google_subject"] != subject or previous["source_refs"] != (source_refs or [])
                    or previous["parameters"].get("company_reader") != exact.get("company_reader")
                    or not _safe_message_sources(connection, user, previous["source_refs"])):
                raise HTTPException(409, "The earlier proposal is no longer pending or its access changed.")
            connection.execute(
                """UPDATE assistant_action_tickets SET status = 'superseded', decided_at = now(), result = %s
                   WHERE ticket_id = %s""",
                (Jsonb({"message": "Replaced by a newer proposal in this chat."}), previous_id),
            )
            _audit(connection, request, owner_id, previous_id, "action_ticket.supersede", "success")
        inserted = connection.execute(
            """INSERT INTO assistant_action_tickets
                   (ticket_id, owner_user_id, requester_roles, original_request, operation,
                    parameters, google_subject, calendar_identity, expires_at, source_refs)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT (ticket_id) DO NOTHING RETURNING ticket_id""",
            (ticket_id, owner_id, user["roles"], original_request, operation, Jsonb(exact),
             subject, identity, deadline, Jsonb(source_refs or [])),
        ).fetchone()
        saved = connection.execute(_SELECT + " AND a.ticket_id = %s", (owner_id, ticket_id)).fetchone()
        if not saved or saved["parameters"] != exact or saved["google_subject"] != subject:
            raise HTTPException(409, "This ticket belongs to a different proposal. Start a new chat.")
        if inserted:
            _audit(connection, request, owner_id, ticket_id, "action_ticket.prepare", "success")
        view = _view(saved, drive_access)
        if replaces:
            view["supersedes"] = str(previous_id)
        return view


@router.get("")
def list_action_tickets(user: CurrentUser) -> dict[str, Any]:
    with database_session() as connection:
        return {"items": owned_action_tickets(connection, user)}


@router.post("/company-google/{document_id}/share", status_code=201)
def prepare_company_google_share(
    document_id: UUID, request: Request, user: CurrentUser,
    x_csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
) -> dict[str, Any]:
    require_csrf(request, x_csrf_token)
    with database_session() as connection:
        document = company_documents.registered_google_document(connection, user, document_id, owner_only=True)
    if not document:
        raise HTTPException(404, "No registered Google Doc for this owner.")
    owner_id = user["user_id_value"]
    reader = google_documents.company_reader_for(owner_id)
    if not reader:
        raise HTTPException(409, "The designated company administrator needs a connected Google account.")
    _require_drive_binding(owner_id, document["google_subject"])
    return prepare_action_ticket(request, user, "google.document.share", {
        "document_id": document_id, "title": document["title"], "company_reader": reader,
    }, "Prepare a company administrator reader share for this registered Google Doc.")


@router.post("/{ticket_id}/decision")
def decide_action_ticket(
    ticket_id: UUID, body: Decision, request: Request, user: CurrentUser,
    x_csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
) -> dict[str, Any]:
    require_csrf(request, x_csrf_token)
    user_id = user["user_id_value"]
    approve = body.decision == "approve"
    operation = "action_ticket.approve" if approve else "action_ticket.decline"
    with database_session() as connection:
        if approve:
            pending = connection.execute(
                """SELECT operation, google_subject FROM assistant_action_tickets
                   WHERE ticket_id = %s AND owner_user_id = %s AND status = 'pending'
                     AND expires_at > clock_timestamp()""", (ticket_id, user_id),
            ).fetchone()
            if pending and pending["operation"] in _GOOGLE_DOCUMENT_ACTIONS:
                _require_drive_binding(user_id, pending["google_subject"])
        # A concurrent click, an expired proposal or a different account
        # cannot reserve this action. Commit the reservation before any write.
        claimed = connection.execute(
            """UPDATE assistant_action_tickets SET status = %s, decided_at = now()
               WHERE ticket_id = %s AND owner_user_id = %s AND status = 'pending'
                 AND expires_at > clock_timestamp()
               RETURNING operation, parameters, google_subject, source_refs""",
            ("approved" if approve else "declined", ticket_id, user_id),
        ).fetchone()
        _audit(connection, request, user_id, ticket_id, operation,
               "success" if claimed else "denied", None if claimed else "not_found_or_out_of_scope")
        if claimed and not approve:
            return owned_action_tickets(connection, user, [ticket_id])[0]
    if not claimed:
        raise HTTPException(409, "This ticket is unavailable, expired, or already decided.")

    try:
        outcome = _execute(request, user_id, ticket_id, claimed, x_csrf_token)
        status = "executed"
    except Exception as error:
        # A timeout can mean the remote service received the write. Never
        # return this ticket to pending or retry the operation automatically.
        logger.warning("action_ticket_execution_failed id=%s error_type=%s", ticket_id, type(error).__name__)
        outcome = {"message": error.public_message if isinstance(error, google_documents.GoogleDocumentExecutionError)
                   else "Execution could not be confirmed. Check the target before submitting another ticket."}
        status = "failed"
    with database_session() as connection:
        if status == "executed" and claimed["operation"] == "google.document.create":
            google_documents.register_verified_document(connection, user_id, claimed["google_subject"], outcome)
        connection.execute(
            """UPDATE assistant_action_tickets SET status = %s, finished_at = now(), result = %s
               WHERE ticket_id = %s AND owner_user_id = %s AND status = 'approved'""",
            (status, Jsonb(outcome), ticket_id, user_id),
        )
        _audit(connection, request, user_id, ticket_id, "action_ticket.execute",
               "success" if status == "executed" else "error", None if status == "executed" else "tool_error")
        return owned_action_tickets(connection, user, [ticket_id])[0]


def _execute(request: Request, user_id: UUID, ticket_id: UUID, claimed: dict[str, Any], csrf: str | None) -> dict[str, Any]:
    with database_session() as connection:
        current = _user_query(connection, user_id)
    if not current or not current["is_active"]:
        raise HTTPException(403, "The requesting account is unavailable.")
    current["user_id_value"] = user_id
    payload = _validate(claimed["operation"], claimed["parameters"], current)
    if claimed["source_refs"]:
        from app.assistant_chats import _safe_message_sources

        with database_session() as connection:
            if not _safe_message_sources(connection, current, claimed["source_refs"]):
                raise HTTPException(403, "The original sources are no longer available.")
    if isinstance(payload, google.GoogleCalendarEventCreate):
        if google._calendar_write_subject(current) != claimed["google_subject"]:
            raise HTTPException(409, "The original Google connection has changed.")
        token, _ = google._fresh_access_token(user_id, expected_google_subject=claimed["google_subject"])
        return google.insert_calendar_event(payload, token)
    if isinstance(payload, google_documents.GoogleDocumentDraft):
        _require_drive_binding(user_id, claimed["google_subject"])
        if payload.company_reader:
            google_documents.require_current_company_reader(user_id, payload.company_reader)
        result = google_documents.create_google_document(
            user_id, claimed["google_subject"], ticket_id, payload,
            lambda file_id: _checkpoint_drive_file(user_id, ticket_id, file_id),
        )
        if payload.company_reader:
            try:
                google_documents.share_company_google_document(
                    user_id, claimed["google_subject"], ticket_id, result["google_doc_id"], payload.company_reader,
                )
            except (google_documents.GoogleDocumentExecutionError, google.GoogleServiceError, HTTPException):
                # The verified file stays registered even if the second Google operation fails.
                result.update(company_access="unconfirmed", message="The Google Doc was created and verified. "
                              "Google did not confirm administrator access. Prepare a share from Documents.")
            else:
                result.update(company_access="reader_granted", message="Google confirmed the document, exact text, "
                              "and administrator reader permission.")
        return result
    if isinstance(payload, google_documents.GoogleDocumentShare):
        _require_drive_binding(user_id, claimed["google_subject"])
        # Serialize sharing actions on the creation record so concurrent approvals cannot change the
        # same Google permission before the first approval's read-back completes.
        with database_session() as connection:
            connection.execute("SELECT 1 FROM assistant_action_tickets WHERE ticket_id = %s FOR UPDATE", (payload.document_id,))
            doc = company_documents.registered_google_document(connection, current, payload.document_id, owner_only=True)
            if not doc or doc["google_subject"] != claimed["google_subject"] or doc["title"] != payload.title:
                raise google_documents.GoogleDocumentExecutionError("The original registered document or account changed.")
            google_documents.share_company_google_document(
                user_id, doc["google_subject"], payload.document_id, doc["drive_file_id"], payload.company_reader,
            )
        return {"google_doc_id": doc["drive_file_id"], "message": "Google confirmed the company administrator's reader access."}
    if isinstance(payload, documents.DocumentCreate):
        return documents.create_document(payload, request, current, csrf)
    result = tickets.create_owned_support_record(payload, request, current)
    return {"ticket_id": str(result["ticket_id"]), "ticket_number": result["ticket_number"]}



def _require_drive_binding(user_id: UUID, subject: str) -> None:
    linked = google._connection(user_id)
    if not linked or linked["google_subject"] != subject:
        raise HTTPException(409, "Reconnect the same Google account that this ticket was prepared for.")
    if not google._has_granted_scope(user_id, linked, google.DRIVE_FILE_SCOPE):
        raise HTTPException(409, "Grant Google Doc creation access before approving this ticket.")


def _checkpoint_drive_file(user_id: UUID, ticket_id: UUID, file_id: str) -> None:
    with database_session() as connection:
        saved = connection.execute(
            """UPDATE assistant_action_tickets SET drive_file_id = %s
               WHERE owner_user_id = %s AND ticket_id = %s AND status = 'approved'
                 AND drive_file_id IS NULL RETURNING ticket_id""",
            (file_id, user_id, ticket_id),
        ).fetchone()
        if not saved:
            raise RuntimeError("The Drive reference could not be attached to the claimed action.")
