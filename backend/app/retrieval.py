# Retrieval is the step that searches for source material before an answer is written. Both the HTTP
# endpoints and the assistant use these helpers so they see the same allowed tickets and documents. The
# audit code records details such as which operation ran, its outcome and how many results it returned.

"""Authenticated, bounded retrieval for the future assistant; no model calls."""

# Bring in annotations for allowing type descriptions to be resolved later.
from __future__ import annotations

# Bring in logging for recording what the server does.
import logging
# Bring in annotated, any, callable, type var for describing what kind of values the code expects.
from typing import Annotated, Any, Callable, TypeVar
# Bring in uuid for working with unique IDs.
from uuid import UUID

# Bring in API router, header, HTTP exception, request, status for receiving web requests and sending responses.
from fastapi import APIRouter, Header, HTTPException, Request, status
# Bring in base model, config dict, string constraints for checking the shape of incoming data.
from pydantic import BaseModel, ConfigDict, StringConstraints

# Use the listed helpers from the project’s audit file.
from app.audit import AuditOperation, AuditOutcome, AuditReason, AuditTargetType, append_retrieval_event
# Use current user, require CSRF from the project’s auth file.
from app.auth import CurrentUser, require_csrf
# Use database session from the project’s database file.
from app.database import database_session
# Use access clause, visible document from the project’s documents file.
from app.documents import _ACCESS_CLAUSE, _visible_document
# Use document read role, require permission from the project’s policy file.
from app.policy import DOCUMENT_READ_ROLE, require_permission
# Use read scope, ticket select from the project’s tickets file.
from app.tickets import _read_scope, _ticket_select


# Save get logger using name on logging as logger.
logger = logging.getLogger(__name__)
# Save a group of web endpoints using prefix set to “/retrieval”, tags set to “authorized retrieval” as router.
router = APIRouter(prefix="/retrieval", tags=["authorized retrieval"])

# Save 5 as max results.
MAX_RESULTS = 5
# Save 120 as max query length.
MAX_QUERY_LENGTH = 120
# Save 240 as document excerpt length.
DOCUMENT_EXCERPT_LENGTH = 240
# Save 500 as ticket excerpt length.
TICKET_EXCERPT_LENGTH = 500

# Save str and string constraints in annotated as search text.
SearchText = Annotated[
    # Give this call yes for strip whitespace.
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_QUERY_LENGTH)
]
# Save type var using “T” as t.
T = TypeVar("T")


# Describe the fields FastAPI checks or returns for search request.
class SearchRequest(BaseModel):
    # Reject fields outside this model’s declared inputs. That makes mistakes visible and prevents the API
    # from silently accepting fields the caller should have no control over.
    model_config = ConfigDict(extra="forbid")

    # Expect query to be search text.
    query: SearchText


# Find the unique ID used to group audit entries for this request.
def _correlation_id(request: Request) -> UUID:
    """Read the middleware correlation ID used by retrieval audit events."""
    # Save getattr using state from request, “correlation_id”, no value as value.
    value = getattr(request.state, "correlation_id", None)
    # Continue here if the check for isinstance using value, uuid fails.
    if not isinstance(value, UUID):
        # Stop this path by raising a web error response using status code set to 503, detail set to “Retrieval is temporarily unavailable.”.
        raise HTTPException(status_code=503, detail="Retrieval is temporarily unavailable.")
    # Return value to the caller.
    return value


# Prepare the search text so wildcard characters typed by the user are matched literally.
def _escaped_like_query(query: str) -> str:
    """Escape PostgreSQL LIKE wildcards before making a literal substring search."""
    # Save replace using “_”, “\_” on replace using “%”, “\%” on replace using “\”, “\\” on query with surrounding spaces removed as escaped.
    escaped = query.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    # Return text combining “%” with escaped to the caller.
    return f"%{escaped}%"


# Internal helper for the write event step.
def _write_event(
    # Reuse the open database connection from the caller. This allows the query here to participate in the
    # caller’s transaction.
    connection: Any,
    # Receive FastAPI’s request object. It gives the handler access to the browser’s session, incoming
    # headers and the tracking data set by middleware.
    request: Request,
    # Receive the account record supplied by the caller. Helpers use it to identify the person requesting
    # the action and check their permissions.
    user: dict[str, Any],
    *,
    # Accept operation as audit operation.
    operation: AuditOperation,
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
# Use no value in the operation started above.
) -> None:
    """Internal helper for the write event step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    # Try the indented steps so the error handling below can respond if something fails.
    try:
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
            # Give this call result count for result count.
            result_count=result_count,
            # Give this call target type for target type.
            target_type=target_type,
            # Record the ID of the resource or action this attempt concerned when one is known.
            target_id=target_id,
            # Give this call reason code for reason code.
            reason_code=reason_code,
        )
    # Use this recovery path if exception occurs.
    except Exception as error:
        # Stop this path by raising a web error response using status code set to HTTP 503 service unavailable from status, detail set to “Retrieval is temporarily unavailable.”.
        raise HTTPException(
            # Return HTTP 503 to indicate that this action cannot be performed while the required service
            # is unavailable.
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            # Give this call “Retrieval is temporarily unavailable.” for detail.
            detail="Retrieval is temporarily unavailable.",
        # Use error in the operation started above.
        ) from error


# Internal helper for the record error best effort step.
def _record_error_best_effort(
    # Receive FastAPI’s request object. It gives the handler access to the browser’s session, incoming
    # headers and the tracking data set by middleware.
    request: Request,
    # Receive the account record supplied by the caller. Helpers use it to identify the person requesting
    # the action and check their permissions.
    user: dict[str, Any],
    *,
    # Accept operation as audit operation.
    operation: AuditOperation,
    # Accept target type as str combined with no value.
    target_type: str | None,
    # Accept target ID as uuid combined with no value.
    target_id: UUID | None,
# Use no value in the operation started above.
) -> None:
    """Internal helper for the record error best effort step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Open a transaction for the database steps indented below. Related changes are committed together
        # when the block finishes successfully, and an exception leaving the block rolls those changes
        # back.
        with database_session() as connection:
            # Run write event.
            _write_event(
                # Use connection in the operation started above.
                connection,
                # Use request in the operation started above.
                request,
                # Use user in the operation started above.
                user,
                # Give this call operation for operation.
                operation=operation,
                # Give this call “error” for outcome.
                outcome="error",
                # Record that this operation produced no successful results. The audit count summarizes the
                # result without storing its contents.
                result_count=0,
                # Give this call target type for target type.
                target_type=target_type,
                # Record the ID of the resource or action this attempt concerned when one is known.
                target_id=target_id,
                # Give this call “retrieval_error” for reason code.
                reason_code="retrieval_error",
            )
    # Use this recovery path if exception occurs.
    except Exception:
        # Write a warning entry to the log about “retrieval_audit_unavailable correlation_id=%s operation=%s actor_id=…”.
        logger.warning(
            # Use “retrieval_audit_unavailable correlation_id=%s operation=%s actor_id=…” in the operation started above.
            "retrieval_audit_unavailable correlation_id=%s operation=%s actor_id=%s",
            # Use getattr using state from request, “correlation_id”, no value in the operation started above.
            getattr(request.state, "correlation_id", None),
            # Use operation in the operation started above.
            operation,
            # Use “user_id_value” from user if present in the operation started above.
            user.get("user_id_value"),
        )


# Run a permission-aware lookup and record its outcome for audit review.
def _audited_retrieval(
    # Receive FastAPI’s request object. It gives the handler access to the browser’s session, incoming
    # headers and the tracking data set by middleware.
    request: Request,
    # Receive the account record supplied by the caller. Helpers use it to identify the person requesting
    # the action and check their permissions.
    user: dict[str, Any],
    *,
    # Accept operation as audit operation.
    operation: AuditOperation,
    # Accept target type as str.
    target_type: str,
    # Accept target ID as uuid combined with no value.
    target_id: UUID | None,
    # Accept retrieve as any and t combined with no value in callable.
    retrieve: Callable[[Any], T | None],
# Use t in the operation started above.
) -> T:
    """Run an authorized retrieval and persist its result or denial.

    Keep content separate from the minimized audit event. The callback
    supplied by the caller applies the resource's permission and scope rules.
    """
    # Start with an empty value for denial.
    denial: HTTPException | None = None
    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Open a transaction for the database steps indented below. Related changes are committed together
        # when the block finishes successfully, and an exception leaving the block rolls those changes
        # back.
        with database_session() as connection:
            # Try the indented steps so the error handling below can respond if something fails.
            try:
                # Save retrieve using connection as result.
                result = retrieve(connection)
            # Use this recovery path if HTTP exception occurs.
            except HTTPException as error:
                # Continue here if status code from error differs from HTTP 403 forbidden from status.
                if error.status_code != status.HTTP_403_FORBIDDEN:
                    # Pass the same error on to the caller.
                    raise
                # Run write event.
                _write_event(
                    # Use connection in the operation started above.
                    connection,
                    # Use request in the operation started above.
                    request,
                    # Use user in the operation started above.
                    user,
                    # Give this call operation for operation.
                    operation=operation,
                    # Mark this audit event as a refusal. Someone attempted the operation, and the server
                    # withheld it.
                    outcome="denied",
                    # Record that this operation produced no successful results. The audit count summarizes
                    # the result without storing its contents.
                    result_count=0,
                    # Give this call target type for target type.
                    target_type=target_type,
                    # Record the ID of the resource or action this attempt concerned when one is known.
                    target_id=target_id,
                    # Give this call “permission_denied” for reason code.
                    reason_code="permission_denied",
                )
                # Save error as denial.
                denial = error
            # Use this path when none of the preceding conditions matched.
            else:
                # Continue here if result is no value.
                if result is None:
                    # Run write event.
                    _write_event(
                        # Use connection in the operation started above.
                        connection,
                        # Use request in the operation started above.
                        request,
                        # Use user in the operation started above.
                        user,
                        # Give this call operation for operation.
                        operation=operation,
                        # Mark this audit event as a refusal. Someone attempted the operation, and the
                        # server withheld it.
                        outcome="denied",
                        # Record that this operation produced no successful results. The audit count
                        # summarizes the result without storing its contents.
                        result_count=0,
                        # Give this call target type for target type.
                        target_type=target_type,
                        # Record the ID of the resource or action this attempt concerned when one is known.
                        target_id=target_id,
                        # Use one audit reason for a missing target and a target outside the caller’s
                        # allowed scope.
                        reason_code="not_found_or_out_of_scope",
                    )
                    # Save a web error response using status code set to 404, detail set to “Resource not found.” as denial.
                    denial = HTTPException(status_code=404, detail="Resource not found.")
                # Use this path when none of the preceding conditions matched.
                else:
                    # Save the length of result when isinstance using result, list, otherwise 1 as result count.
                    result_count = len(result) if isinstance(result, list) else 1
                    # Run write event.
                    _write_event(
                        # Use connection in the operation started above.
                        connection,
                        # Use request in the operation started above.
                        request,
                        # Use user in the operation started above.
                        user,
                        # Give this call operation for operation.
                        operation=operation,
                        # Give this call “success” for outcome.
                        outcome="success",
                        # Give this call result count for result count.
                        result_count=result_count,
                        # Give this call target type for target type.
                        target_type=target_type,
                        # Record the ID of the resource or action this attempt concerned when one is known.
                        target_id=target_id,
                    )
        # Continue here if denial.
        if denial:
            # Stop this path by raising denial.
            raise denial
        # Return result to the caller.
        return result  # type: ignore[return-value]
    # Use this recovery path if HTTP exception occurs.
    except HTTPException as error:
        # Continue here if status code from error equals HTTP 503 service unavailable from status.
        if error.status_code == status.HTTP_503_SERVICE_UNAVAILABLE:
            # Record error best effort.
            _record_error_best_effort(
                # Use request in the operation started above.
                request,
                # Use user in the operation started above.
                user,
                # Give this call operation for operation.
                operation=operation,
                # Give this call target type for target type.
                target_type=target_type,
                # Record the ID of the resource or action this attempt concerned when one is known.
                target_id=target_id,
            )
        # Pass the same error on to the caller.
        raise


# Find visible tickets by number, subject, or literal description text.
def _ticket_search(
    # Accept connection as any.
    connection: Any, user: dict[str, Any], query: str | None, *, named_reference: bool = False
# Use str and any in dict in list in the operation started above.
) -> list[dict[str, Any]]:
    """Find visible tickets by number, subject, or literal description text."""
    # Save read scope using user as scope and scope parameters.
    scope, scope_parameters = _read_scope(user)
    # Continue here if named reference.
    if named_reference:
        # Save “regexp_replace(split_part(lower(t.subject), '. ', 1), '^regarding +'…” as subject.
        subject = "regexp_replace(split_part(lower(t.subject), '. ', 1), '^regarding +', '')"
        # Save text combining “( position(lower(t.ticket_number) in lower(%s)) > 0 OR (length(” with subject, subject as match.
        match = f"""(
            position(lower(t.ticket_number) in lower(%s)) > 0
            OR (length({subject}) >= 8 AND position({subject} in lower(%s)) > 0)
        )"""
        # Save query and query as match parameters.
        match_parameters = (query, query)
    # If the previous checks failed, try this case when query is no value.
    elif query is None:
        # Save “t.status IN ('open', 'in_progress', 'waiting')” as match.
        match = "t.status IN ('open', 'in_progress', 'waiting')"
        # Save an empty group as match parameters.
        match_parameters = ()
    # Use this path when none of the preceding conditions matched.
    else:
        # Save escaped like query using query as pattern.
        pattern = _escaped_like_query(query)
        # Save the multiline text below as match.
        match = """(t.ticket_number ILIKE %s ESCAPE E'\\\\'
                 OR t.subject ILIKE %s ESCAPE E'\\\\'
                 OR t.description ILIKE %s ESCAPE E'\\\\')"""
        # Save pattern and pattern and pattern as match parameters.
        match_parameters = (pattern, pattern, pattern)
    # Return all result rows from the result of running text combining “SELECT t.ticket_id, t.ticket_number, t.subject, t.status, t.created_…” with scope, match with a group of 4 items to the caller.
    return connection.execute(
        # Read matching data from the tickets table. The WHERE conditions decide which rows qualify. The
        # driver receives the values for the placeholders separately from the query text.
        f"""
        SELECT t.ticket_id, t.ticket_number, t.subject, t.status, t.created_at,
               t.request_kind, t.review_state,
               left(t.description, %s) AS excerpt
        FROM tickets AS t
        WHERE {scope} AND {match}
        ORDER BY t.created_at DESC, t.ticket_id
        LIMIT %s
        """,
        # Use a group of 4 items in the operation started above.
        (TICKET_EXCERPT_LENGTH, *scope_parameters, *match_parameters, 3 if named_reference else MAX_RESULTS),
    ).fetchall()


# Internal helper for the require csrf audited step.
def _require_csrf_audited(
    # Receive FastAPI’s request object. It gives the handler access to the browser’s session, incoming
    # headers and the tracking data set by middleware.
    request: Request,
    # Receive the account record supplied by the caller. Helpers use it to identify the person requesting
    # the action and check their permissions.
    user: dict[str, Any],
    # Accept token as str combined with no value.
    token: str | None,
    *,
    # Accept operation as audit operation.
    operation: AuditOperation,
    # Accept target type as audit target type.
    target_type: AuditTargetType,
# Use no value in the operation started above.
) -> None:
    """Internal helper for the require csrf audited step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Require csrf using request.
        require_csrf(request, token)
    # Use this recovery path if HTTP exception occurs.
    except HTTPException as error:
        # Continue here if status code from error equals HTTP 403 forbidden from status.
        if error.status_code == status.HTTP_403_FORBIDDEN:
            # Open a transaction for the database steps indented below. Related changes are committed
            # together when the block finishes successfully, and an exception leaving the block rolls those
            # changes back.
            with database_session() as connection:
                # Run write event.
                _write_event(
                    # Use connection in the operation started above.
                    connection,
                    # Use request in the operation started above.
                    request,
                    # Use user in the operation started above.
                    user,
                    # Give this call operation for operation.
                    operation=operation,
                    # Mark this audit event as a refusal. Someone attempted the operation, and the server
                    # withheld it.
                    outcome="denied",
                    # Record that this operation produced no successful results. The audit count summarizes
                    # the result without storing its contents.
                    result_count=0,
                    # Give this call target type for target type.
                    target_type=target_type,
                    # Give this call “permission_denied” for reason code.
                    reason_code="permission_denied",
                )
        # Pass the same error on to the caller.
        raise


# Return bounded excerpts after applying the library's document grants.
def _document_search(
    # Accept connection as any.
    connection: Any, user: dict[str, Any], query: str, *,
    # Accept published title as bool.
    published_title: bool = False, named_titles: bool = False, topic: bool = False,
# Use str and any in dict in list in the operation started above.
) -> list[dict[str, Any]]:
    """Return bounded excerpts after applying the library's document grants.

    Standard searches treat the query as literal text. The assistant can also
    recognize a published document whose full title appears inside a prompt.
    """
    # Require the grant to open internal documents under a permitted role. The shared permission helper
    # stops this endpoint with HTTP 403 if the account lacks it.
    require_permission(user, DOCUMENT_READ_ROLE)
    # Continue here if named titles.
    if named_titles:
        # Save the multiline text below as match.
        match = """length(d.title) >= 8 AND (
            position(lower(d.title) in lower(%s)) > 0
            OR (lower(d.title) LIKE 'synthetic demo: %%'
                AND position(lower(substr(d.title, 17)) in lower(%s)) > 0)
        )"""
        # Save query and query as match parameters.
        match_parameters = (query, query)
    # If the previous checks failed, try this case when published title.
    elif published_title:
        # Save “d.drive_import_owner_id IS NOT NULL AND position(lower(d.title) in l…” as match.
        match = "d.drive_import_owner_id IS NOT NULL AND position(lower(d.title) in lower(%s)) > 0"
        # Save query as match parameters.
        match_parameters = (query,)
    # If the previous checks failed, try this case when topic.
    elif topic:
        # Save “to_tsvector('english', d.title || ' ' || d.body) @@ plainto_tsquery(…” as match.
        match = "to_tsvector('english', d.title || ' ' || d.body) @@ plainto_tsquery('english', %s)"
        # Save query as match parameters.
        match_parameters = (query,)
    # Use this path when none of the preceding conditions matched.
    else:
        # Save escaped like query using query as pattern.
        pattern = _escaped_like_query(query)
        # Save “(d.title ILIKE %s ESCAPE E'\\' OR d.body ILIKE %s ESCAPE E'\\')” as match.
        match = "(d.title ILIKE %s ESCAPE E'\\\\' OR d.body ILIKE %s ESCAPE E'\\\\')"
        # Save pattern and pattern as match parameters.
        match_parameters = (pattern, pattern)
    # Take the signed-in user’s database ID from the checked account object. The database uses this value
    # to identify the person doing the action.
    user_id = user["user_id_value"]
    # Return all result rows from the result of running text combining “SELECT d.document_id, d.title, d.created_at, left(d.body, %s) AS exc…” with access clause, match with a group of 7 items to the caller.
    return connection.execute(
        # Read matching data from the documents table. The WHERE conditions decide which rows qualify. The
        # driver receives the values for the placeholders separately from the query text.
        f"""
        SELECT d.document_id, d.title, d.created_at,
               left(d.body, %s) AS excerpt
        FROM documents AS d
        WHERE {_ACCESS_CLAUSE}
          AND {match}
        ORDER BY d.title, d.document_id
        LIMIT %s
        """,
        # Use a group of 7 items in the operation started above.
        (1500 if named_titles else DOCUMENT_EXCERPT_LENGTH,
         # Use user ID in the operation started above.
         user_id, user_id, user_id, user_id, *match_parameters, 3 if named_titles or topic else MAX_RESULTS),
    ).fetchall()


# Require library permission and reuse the exact web document lookup.
def _document_read(connection: Any, document_id: UUID, user: dict[str, Any]) -> dict[str, Any] | None:
    """Require library permission and reuse the exact web document lookup."""
    # Require the grant to open internal documents under a permitted role. The shared permission helper
    # stops this endpoint with HTTP 403 if the account lacks it.
    require_permission(user, DOCUMENT_READ_ROLE)
    # Return visible document using connection, document ID, “user_id_value” in user to the caller.
    return _visible_document(connection, document_id, user["user_id_value"])


# Handle the search tickets for user operation exposed by this module.
def search_tickets_for_user(
    # Accept request as request.
    request: Request, user: dict[str, Any], query: str | None, *, named_reference: bool = False
# Use str and any in dict in the operation started above.
) -> dict[str, Any]:
    """Handle the search tickets for user operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    # Save audited retrieval using request, user as rows.
    rows = _audited_retrieval(
        # Use request in the operation started above.
        request,
        # Use user in the operation started above.
        user,
        # Give this call “ticket.search” for operation.
        operation="ticket.search",
        # Give this call “ticket” for target type.
        target_type="ticket",
        # Give this call no value for target ID.
        target_id=None,
        # Give this call a short operation that gives ticket search using connection, user, query for retrieve.
        retrieve=lambda connection: _ticket_search(connection, user, query, named_reference=named_reference),
    )
    # Save a record with “ticket_id”, “ticket_number”, “subject”, “status” and more fields for each row in rows as items.
    items = [
        # Use a record with “ticket_id”, “ticket_number”, “subject”, “status” and more fields in the operation started above.
        {
            # Put “ticket_id” in row as text in the “ticket_id” field.
            "ticket_id": str(row["ticket_id"]),
            # Put “ticket_number” in row in the “ticket_number” field.
            "ticket_number": row["ticket_number"],
            # Put “subject” in row in the “subject” field.
            "subject": row["subject"],
            # Put “status” in row in the “status” field.
            "status": row["status"],
            # Put “request_kind” in row in the “request_kind” field.
            "request_kind": row["request_kind"],
            # Put “review_state” in row in the “review_state” field.
            "review_state": row["review_state"],
            # Put “created_at” in row in the “created_at” field.
            "created_at": row["created_at"],
            # Put “excerpt” in row in the “excerpt” field.
            "excerpt": row["excerpt"],
        }
        # Use row in the operation started above.
        for row in rows
    ]
    # Return a record with “items”, “result_count” to the caller.
    return {"items": items, "result_count": len(items)}


# Return one authorized ticket with its support status and review decision.
def get_ticket_for_user(request: Request, user: dict[str, Any], ticket_id: UUID) -> dict[str, Any]:
    """Return one authorized ticket with its support status and review decision."""
    # Save audited retrieval using request, user as row.
    row = _audited_retrieval(
        # Use request in the operation started above.
        request,
        # Use user in the operation started above.
        user,
        # Give this call “ticket.read” for operation.
        operation="ticket.read",
        # Give this call “ticket” for target type.
        target_type="ticket",
        # Give this call ticket ID for target ID.
        target_id=ticket_id,
        # Give this call a short operation that gives ticket select using connection, ticket ID, user for retrieve.
        retrieve=lambda connection: _ticket_select(connection, ticket_id, user),
    )
    # Return a record with “item”, “result_count” to the caller.
    return {
        # Put a record with “ticket_id”, “ticket_number”, “subject”, “status” and more fields in the “item” field.
        "item": {
            # Put “ticket_id” in row as text in the “ticket_id” field.
            "ticket_id": str(row["ticket_id"]),
            # Put “ticket_number” in row in the “ticket_number” field.
            "ticket_number": row["ticket_number"],
            # Put “subject” in row in the “subject” field.
            "subject": row["subject"],
            # Put “status” in row in the “status” field.
            "status": row["status"],
            # Put “request_kind” in row in the “request_kind” field.
            "request_kind": row["request_kind"],
            # Put “review_state” in row in the “review_state” field.
            "review_state": row["review_state"],
            # Put “created_at” in row in the “created_at” field.
            "created_at": row["created_at"],
            # Put the part of “description” in row from the beginning up to ticket excerpt length in the “excerpt” field.
            "excerpt": row["description"][:TICKET_EXCERPT_LENGTH],
        },
        # Put 1 in the “result_count” field.
        "result_count": 1,
    }


# Return audited excerpts from documents visible to the authenticated user.
def search_documents_for_user(
    # Accept request as request.
    request: Request, user: dict[str, Any], query: str, *,
    # Accept published title as bool.
    published_title: bool = False, named_titles: bool = False, topic: bool = False,
# Use str and any in dict in the operation started above.
) -> dict[str, Any]:
    """Return audited excerpts from documents visible to the authenticated user.

    The assistant can ask for published title matching when a prompt includes
    a full title. Ordinary API searches keep literal substring matching.
    """
    # Save audited retrieval using request, user as rows.
    rows = _audited_retrieval(
        # Use request in the operation started above.
        request,
        # Use user in the operation started above.
        user,
        # Give this call “document.search” for operation.
        operation="document.search",
        # Give this call “document” for target type.
        target_type="document",
        # Give this call no value for target ID.
        target_id=None,
        # Give this call a short operation that gives document search using connection, user, query for retrieve.
        retrieve=lambda connection: _document_search(
            # Give this call published title for published title.
            connection, user, query, published_title=published_title, named_titles=named_titles, topic=topic,
        ),
    )
    # Save a record with “document_id”, “title”, “created_at”, “excerpt” for each row in rows as items.
    items = [
        # Use a record with “document_id”, “title”, “created_at”, “excerpt” in the operation started above.
        {
            # Put “document_id” in row as text in the “document_id” field.
            "document_id": str(row["document_id"]),
            # Put “title” in row in the “title” field.
            "title": row["title"],
            # Put “created_at” in row in the “created_at” field.
            "created_at": row["created_at"],
            # Put “excerpt” in row in the “excerpt” field.
            "excerpt": row["excerpt"],
        }
        # Use row in the operation started above.
        for row in rows
    ]
    # Return a record with “items”, “result_count” to the caller.
    return {"items": items, "result_count": len(items)}


# Retrieve a bounded document excerpt with an audit event and citation ID.
def get_document_for_user(
    # Accept request as request.
    request: Request, user: dict[str, Any], document_id: UUID
# Use str and any in dict in the operation started above.
) -> dict[str, Any]:
    """Retrieve a bounded document excerpt with an audit event and citation ID."""
    # Save audited retrieval using request, user as row.
    row = _audited_retrieval(
        # Use request in the operation started above.
        request,
        # Use user in the operation started above.
        user,
        # Give this call “document.read” for operation.
        operation="document.read",
        # Give this call “document” for target type.
        target_type="document",
        # Give this call document ID for target ID.
        target_id=document_id,
        # Give this call a short operation that gives document read using connection, document ID, user for retrieve.
        retrieve=lambda connection: _document_read(connection, document_id, user),
    )
    # Return a record with “item”, “result_count” to the caller.
    return {
        # Put a record with “document_id”, “title”, “created_at”, “excerpt” in the “item” field.
        "item": {
            # Put “document_id” in row as text in the “document_id” field.
            "document_id": str(row["document_id"]),
            # Put “title” in row in the “title” field.
            "title": row["title"],
            # Put “created_at” in row in the “created_at” field.
            "created_at": row["created_at"],
            # Put the part of “body” in row from the beginning up to document excerpt length in the “excerpt” field.
            "excerpt": row["body"][:DOCUMENT_EXCERPT_LENGTH],
        },
        # Put 1 in the “result_count” field.
        "result_count": 1,
    }


# Connect POST /retrieval/tickets/search to the handler below. POST is the HTTP method the client uses here
# to submit information or request an action.
@router.post("/tickets/search")
# Handle the search tickets operation exposed by this module.
def search_tickets(
    # Receive the data sent by the form or browser code. FastAPI checks this body against SearchRequest
    # before the handler uses its fields.
    payload: SearchRequest,
    # Receive FastAPI’s request object. It gives the handler access to the browser’s session, incoming
    # headers and the tracking data set by middleware.
    request: Request,
    # Have FastAPI run the protected-session lookup before calling this route. The account passed here
    # comes from the server’s database and session check.
    user: CurrentUser,
    # Tell FastAPI to read this input from the X-CSRF-Token request header. None represents a missing
    # header, which the request-token check can reject.
    x_csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
# Use str and any in dict in the operation started above.
) -> dict[str, Any]:
    """Handle the search tickets operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    # Require csrf audited.
    _require_csrf_audited(
        # Give this call “ticket.search” for operation.
        request, user, x_csrf_token, operation="ticket.search", target_type="ticket"
    )
    # Return search tickets for user using request, user, query from payload to the caller.
    return search_tickets_for_user(request, user, payload.query)


# Connect GET /retrieval/tickets/{ticket_id} to the handler below. GET is the HTTP method the browser uses
# here to retrieve information or open a view. A name in braces is a value taken from that part of the URL
# and passed to the function.
@router.get("/tickets/{ticket_id}")
# Handle the read ticket operation exposed by this module.
def read_ticket(ticket_id: UUID, request: Request, user: CurrentUser) -> dict[str, Any]:
    """Handle the read ticket operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    # Return get ticket for user using request, user, ticket ID to the caller.
    return get_ticket_for_user(request, user, ticket_id)


# Connect POST /retrieval/documents/search to the handler below. POST is the HTTP method the client uses
# here to submit information or request an action.
@router.post("/documents/search")
# Handle the search documents operation exposed by this module.
def search_documents(
    # Receive the data sent by the form or browser code. FastAPI checks this body against SearchRequest
    # before the handler uses its fields.
    payload: SearchRequest,
    # Receive FastAPI’s request object. It gives the handler access to the browser’s session, incoming
    # headers and the tracking data set by middleware.
    request: Request,
    # Have FastAPI run the protected-session lookup before calling this route. The account passed here
    # comes from the server’s database and session check.
    user: CurrentUser,
    # Tell FastAPI to read this input from the X-CSRF-Token request header. None represents a missing
    # header, which the request-token check can reject.
    x_csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
# Use str and any in dict in the operation started above.
) -> dict[str, Any]:
    """Handle the search documents operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    # Require csrf audited.
    _require_csrf_audited(
        # Give this call “document.search” for operation.
        request, user, x_csrf_token, operation="document.search", target_type="document"
    )
    # Return search documents for user using request, user, query from payload to the caller.
    return search_documents_for_user(request, user, payload.query)


# Connect GET /retrieval/documents/{document_id} to the handler below. GET is the HTTP method the browser
# uses here to retrieve information or open a view. A name in braces is a value taken from that part of the
# URL and passed to the function.
@router.get("/documents/{document_id}")
# Handle the read document operation exposed by this module.
def read_document(document_id: UUID, request: Request, user: CurrentUser) -> dict[str, Any]:
    """Handle the read document operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    # Return get document for user using request, user, document ID to the caller.
    return get_document_for_user(request, user, document_id)
