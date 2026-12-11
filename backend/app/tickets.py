# A ticket belongs to the account that created it. Support access can follow an assignment or a specific
# designation, while an administrator can have broader access. This file turns those rules into database
# filters, checks separate grants for changes, and distinguishes ordinary tickets from ticket requests that
# wait for an administrator’s review.

"""Permission- and resource-scoped support ticket endpoints."""

# Bring in annotated, any, literal for describing what kind of values the code expects.
from typing import Annotated, Any, Literal
# Bring in uuid, a random unique ID for working with unique IDs.
from uuid import UUID, uuid4

# Bring in API router, header, HTTP exception, request, status for receiving web requests and sending responses.
from fastapi import APIRouter, Header, HTTPException, Request, status
# Bring in base model, config dict, string constraints for checking the shape of incoming data.
from pydantic import BaseModel, ConfigDict, StringConstraints

# Use append retrieval event from the project’s audit file.
from app.audit import append_retrieval_event
# Use current user, require CSRF from the project’s auth file.
from app.auth import CurrentUser, require_csrf
# Use database session from the project’s database file.
from app.database import database_session
# Use the listed helpers from the project’s policy file.
from app.policy import (
    # Bring in ticket comment assigned.
    TICKET_COMMENT_ASSIGNED,
    # Bring in ticket comment all.
    TICKET_COMMENT_ALL,
    # Bring in ticket comment own.
    TICKET_COMMENT_OWN,
    # Bring in ticket assign.
    TICKET_ASSIGN,
    # Bring in ticket create own.
    TICKET_CREATE_OWN,
    # Bring in ticket read all.
    TICKET_READ_ALL,
    # Bring in ticket read assigned.
    TICKET_READ_ASSIGNED,
    # Bring in ticket read own.
    TICKET_READ_OWN,
    # Bring in ticket review.
    TICKET_REVIEW,
    # Bring in has permission.
    has_permission,
    # Bring in require permission.
    require_permission,
)


# Save a group of web endpoints using prefix set to “/tickets”, tags set to “tickets” as router.
router = APIRouter(prefix="/tickets", tags=["tickets"])

# Save str and string constraints in annotated as ticket subject.
TicketSubject = Annotated[
    # Give this call yes for strip whitespace.
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
]
# Save str and string constraints in annotated as ticket description.
TicketDescription = Annotated[
    # Give this call yes for strip whitespace.
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=10000)
]
# Save str and string constraints in annotated as comment body.
CommentBody = Annotated[
    # Give this call yes for strip whitespace.
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)
]
# Save str and string constraints in annotated as status value.
StatusValue = Annotated[
    # Give this call yes for strip whitespace.
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32)
]


# Describe the fields FastAPI checks or returns for ticket create.
class TicketCreate(BaseModel):
    # Reject fields outside this model’s declared inputs. That makes mistakes visible and prevents the API
    # from silently accepting fields the caller should have no control over.
    model_config = ConfigDict(extra="forbid")

    # Expect subject to be ticket subject.
    subject: TicketSubject
    # Expect description to be ticket description.
    description: TicketDescription


# Define the fields and behavior for ticket request create.
class TicketRequestCreate(TicketCreate):
    """Fields shown to the requester before they confirm an assistant draft."""

    # Expect request ID to be uuid.
    request_id: UUID
    # Expect kind to be “support” and “meeting” in literal.
    kind: Literal["support", "meeting"]


# Describe the fields FastAPI checks or returns for ticket review.
class TicketReview(BaseModel):
    """The reviewer chooses one of two final outcomes."""

    # Reject fields outside this model’s declared inputs. That makes mistakes visible and prevents the API
    # from silently accepting fields the caller should have no control over.
    model_config = ConfigDict(extra="forbid")
    # Expect decision to be “approved” and “rejected” in literal.
    decision: Literal["approved", "rejected"]


# Describe the fields FastAPI checks or returns for comment create.
class CommentCreate(BaseModel):
    # Reject fields outside this model’s declared inputs. That makes mistakes visible and prevents the API
    # from silently accepting fields the caller should have no control over.
    model_config = ConfigDict(extra="forbid")

    # Expect body to be comment body.
    body: CommentBody


# Describe the fields FastAPI checks or returns for status change.
class StatusChange(BaseModel):
    # Reject fields outside this model’s declared inputs. That makes mistakes visible and prevents the API
    # from silently accepting fields the caller should have no control over.
    model_config = ConfigDict(extra="forbid")

    # Expect status to be status value.
    status: StatusValue


# Describe the fields FastAPI checks or returns for ticket assignment.
class TicketAssignment(BaseModel):
    # Reject fields outside this model’s declared inputs. That makes mistakes visible and prevents the API
    # from silently accepting fields the caller should have no control over.
    model_config = ConfigDict(extra="forbid")

    # Expect support user ID to be uuid combined with no value.
    support_user_id: UUID | None


# Build the visibility condition used inside a SQL query. Administrator access uses a condition that always
# matches. Support access checks assignment or designation, and employee access checks ownership. For an
# account with multiple grants, a ticket may match any applicable condition. The database receives the
# account IDs separately from the SQL syntax.
def _read_scope(user: dict[str, Any]) -> tuple[str, list[Any]]:
    """Build the SQL visibility predicate for a ticket list or detail query.

    Administrator access covers every ticket. Employee access follows ownership
    and Support access follows assignment or designation. Combine grants when
    an account has multiple roles. User IDs stay separate from the SQL text.
    """
    # Check whether the account can read all tickets. This broad grant can skip the ownership and
    # assignment filters used for narrower grants.
    if has_permission(user, TICKET_READ_ALL):
        # Use TRUE as the database visibility rule for this account. The rule contains no placeholders, so
        # there are no visibility parameters to pass with it.
        return "TRUE", []
    # Take the signed-in user’s database ID from the checked account object. The database uses this value
    # to identify the person doing the action.
    user_id = user["user_id_value"]
    # Collect each way this account is allowed to see the ticket. Later the rules are joined with OR so one
    # match is enough.
    scopes: list[str] = []
    # Collect the values for the SQL placeholders in order. PostgreSQL receives them as data when the query
    # runs.
    parameters: list[Any] = []
    # Continue here if has permission using user, ticket read assigned.
    if has_permission(user, TICKET_READ_ASSIGNED):
        # Append “(t.assignee_user_id = %s OR EXISTS (SELECT 1 FROM ticket_support_use…” to scopes.
        scopes.append(
            # Use “(t.assignee_user_id = %s OR EXISTS (SELECT 1 FROM ticket_support_use…” in the operation started above.
            "(t.assignee_user_id = %s OR EXISTS ("
            "SELECT 1 FROM ticket_support_user_grants AS grant_row "
            "WHERE grant_row.ticket_id = t.ticket_id "
            "AND grant_row.support_user_id = %s))"
        )
        # Use the same signed-in account ID in both support checks, one for direct assignment and one for a
        # saved designation.
        parameters.extend((user_id, user_id))
    # Continue here if has permission using user, ticket read own.
    if has_permission(user, TICKET_READ_OWN):
        # Add a rule that matches a ticket only when its saved owner is the signed-in user. The placeholder
        # will receive that user’s ID.
        scopes.append("t.owner_user_id = %s")
        # Append user ID to parameters.
        parameters.append(user_id)
    # Continue here if the check for scopes fails.
    if not scopes:
        # Require permission using user.
        require_permission(user, TICKET_READ_OWN)
    # Combine the applicable visibility rules so any one of them can match, and return the separate account
    # IDs used by the placeholders.
    return "(" + " OR ".join(scopes) + ")", parameters


# Fetch the requested ticket and the owner’s display name in one query. Both the ticket ID and the
# visibility rule have to match. The caller receives the same empty result if no ticket is visible for that
# ID, whether there is no such ticket or it belongs outside the user’s scope.
def _ticket_select(connection: Any, ticket_id: UUID, user: dict[str, Any]) -> dict[str, Any] | None:
    """Fetch one ticket and its review metadata for an authorized reader.

    The ticket ID and the role-scoped predicate are part of the same query.
    A missing row and a row outside the caller's scope both return None.
    """
    # Save read scope using user as scope and parameters.
    scope, parameters = _read_scope(user)
    # Return one result row from the result of running text combining “SELECT t.ticket_id, t.ticket_number, t.subject, t.description, t.pri…” with scope with ticket ID and all items from parameters to the caller.
    return connection.execute(
        # Read matching data from the tickets table. The WHERE conditions decide which rows qualify. The
        # driver receives the values for the placeholders separately from the query text.
        f"""
        SELECT t.ticket_id, t.ticket_number, t.subject, t.description,
               t.priority, t.status, t.created_at, t.updated_at,
               owner.display_name AS owner_name, t.assignee_user_id,
               t.request_kind, t.review_state, t.reviewed_at
        FROM tickets AS t
        JOIN users AS owner ON owner.user_id = t.owner_user_id
        WHERE t.ticket_id = %s AND {scope}
        """,
        # Use ticket ID and all items from parameters in the operation started above.
        [ticket_id, *parameters],
    ).fetchone()


# Answer a separate question from whether the ticket can be read. Build a rule using only the account’s
# comment permissions, then ask PostgreSQL whether the target ticket matches one of them.
def _ticket_comment_scope(connection: Any, ticket_id: UUID, user: dict[str, Any]) -> bool:
    """Check whether the current account may comment on this specific ticket.

    Comment permissions are independent of read permissions. Evaluate the
    administrator, assigned Support, and owner grants against the target row.
    """
    # Take the signed-in user’s database ID from the checked account object. The database uses this value
    # to identify the person doing the action.
    user_id = user["user_id_value"]
    # Collect each way this account is allowed to see the ticket. Later the rules are joined with OR so one
    # match is enough.
    scopes: list[str] = []
    # Collect the values for the SQL placeholders in order. PostgreSQL receives them as data when the query
    # runs.
    parameters: list[Any] = []
    # Continue here if has permission using user, ticket comment all.
    if has_permission(user, TICKET_COMMENT_ALL):
        # Append “TRUE” to scopes.
        scopes.append("TRUE")
    # Continue here if has permission using user, ticket comment assigned.
    if has_permission(user, TICKET_COMMENT_ASSIGNED):
        # Append “(t.assignee_user_id = %s OR EXISTS (SELECT 1 FROM ticket_support_use…” to scopes.
        scopes.append(
            # Use “(t.assignee_user_id = %s OR EXISTS (SELECT 1 FROM ticket_support_use…” in the operation started above.
            "(t.assignee_user_id = %s OR EXISTS ("
            "SELECT 1 FROM ticket_support_user_grants AS grant_row "
            "WHERE grant_row.ticket_id = t.ticket_id "
            "AND grant_row.support_user_id = %s))"
        )
        # Use the same signed-in account ID in both support checks, one for direct assignment and one for a
        # saved designation.
        parameters.extend((user_id, user_id))
    # Continue here if has permission using user, ticket comment own.
    if has_permission(user, TICKET_COMMENT_OWN):
        # Add a rule that matches a ticket only when its saved owner is the signed-in user. The placeholder
        # will receive that user’s ID.
        scopes.append("t.owner_user_id = %s")
        # Append user ID to parameters.
        parameters.append(user_id)
    # Continue here if the check for scopes fails.
    if not scopes:
        # Require permission using user.
        require_permission(user, TICKET_COMMENT_OWN)
    # Save one result row from the result of running text combining “SELECT 1 FROM tickets AS t WHERE t.ticket_id = %s AND (” with join using scopes on “OR” with ticket ID and all items from parameters as row.
    row = connection.execute(
        # Use text combining “SELECT 1 FROM tickets AS t WHERE t.ticket_id = %s AND (” with join using scopes on “OR” in the operation started above.
        f"SELECT 1 FROM tickets AS t WHERE t.ticket_id = %s AND ({' OR '.join(scopes)})",
        # Use ticket ID and all items from parameters in the operation started above.
        [ticket_id, *parameters],
    ).fetchone()
    # Return row is different from no value to the caller.
    return row is not None


# Connect GET /tickets/assignable-support-users to the handler below. GET is the HTTP method the browser
# uses here to retrieve information or open a view.
@router.get("/assignable-support-users")
# List only active Support identities for the administrator assignment control.
def list_assignable_support_users(user: CurrentUser) -> dict[str, list[dict[str, Any]]]:
    """List only active Support identities for the administrator assignment control."""
    # Require the grant to assign tickets to support accounts. The shared permission helper stops this
    # endpoint with HTTP 403 if the account lacks it.
    require_permission(user, TICKET_ASSIGN)
    # Open a transaction for the database steps indented below. Related changes are committed together when
    # the block finishes successfully, and an exception leaving the block rolls those changes back.
    with database_session() as connection:
        # Save all result rows from the result of running a database read involving users, user roles, roles as rows.
        rows = connection.execute(
            # Read matching data from the users table. The WHERE conditions decide which rows qualify.
            """
            SELECT DISTINCT u.user_id, u.display_name
            FROM users AS u
            JOIN user_roles AS ur ON ur.user_id = u.user_id
            JOIN roles AS r ON r.role_id = ur.role_id AND r.is_active
            WHERE u.is_active AND r.role_key = 'support'
            ORDER BY u.display_name, u.user_id
            """
        ).fetchall()
    # Return a record with “items” to the caller.
    return {"items": [{"user_id": str(row["user_id"]), "display_name": row["display_name"]} for row in rows]}


# Connect PUT /tickets/{ticket_id}/assignment to the handler below. PUT is the HTTP method the client uses
# here to send the desired state of a record. A name in braces is a value taken from that part of the URL
# and passed to the function.
@router.put("/{ticket_id}/assignment")
# Use the administrator assignment flow to change which support account is responsible for a ticket. The
# server checks authority, the chosen destination account and the target before returning the updated
# assignment.
def assign_ticket(
    # Receive a ticket ID as a validated UUID. A later database lookup must still check whether the account
    # can act on that ticket.
    ticket_id: UUID,
    # Receive the data sent by the form or browser code. FastAPI checks this body against TicketAssignment
    # before the handler uses its fields.
    payload: TicketAssignment,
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
    """Assign or unassign a ticket. Only an authorized administrator can call this route."""
    # Read the tracking ID attached by the request middleware. Related audit entries can use this ID to
    # show which work came from the same HTTP request.
    correlation_id = getattr(request.state, "correlation_id", None)
    # Check that request tracking is present before proceeding. This action needs a valid tracking ID to
    # associate its audit events with the original request.
    if not isinstance(correlation_id, UUID):
        # Stop this path by raising a web error response using status code set to 503, detail set to “Ticket assignment is temporarily unavailable.”.
        raise HTTPException(status_code=503, detail="Ticket assignment is temporarily unavailable.")
    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Require the grant to assign tickets to support accounts. The shared permission helper stops this
        # endpoint with HTTP 403 if the account lacks it.
        require_permission(user, TICKET_ASSIGN)
    # An earlier check already decided what HTTP response to send. Keep that status and message when
    # passing the error upward.
    except HTTPException:
        # Record assignment attempt using request.
        _record_assignment_attempt(request, user, ticket_id, "denied", "permission_denied")
        # Pass the same error on to the caller.
        raise
    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Make sure there is csrf using request.
        _ensure_csrf(request, x_csrf_token)
    # An earlier check already decided what HTTP response to send. Keep that status and message when
    # passing the error upward.
    except HTTPException:
        # Record assignment attempt using request.
        _record_assignment_attempt(request, user, ticket_id, "denied", "permission_denied")
        # Pass the same error on to the caller.
        raise
    # Start with an empty value for failure.
    failure: tuple[int, str] | None = None
    # Start with an empty value for response.
    response: dict[str, Any] | None = None
    # Open a transaction for the database steps indented below. Related changes are committed together when
    # the block finishes successfully, and an exception leaving the block rolls those changes back.
    with database_session() as connection:
        # Save one result row from the result of running “SELECT assignee_user_id FROM tickets WHERE ticket_id = %s FOR UPDATE” with ticket ID as ticket.
        ticket = connection.execute(
            # Read matching data from the tickets table. Lock the selected rows until the transaction
            # finishes so another transaction cannot modify them mid-check. The driver receives the values
            # for the placeholders separately from the query text.
            "SELECT assignee_user_id FROM tickets WHERE ticket_id = %s FOR UPDATE",
            # Use ticket ID in the operation started above.
            (ticket_id,),
        ).fetchone()
        # Continue here if the check for ticket fails.
        if not ticket:
            # Write the details below to the security audit trail. The reason, outcome and count explain
            # what happened, and the request ID links this event to the action that caused it.
            append_retrieval_event(
                # Give this call correlation ID for correlation ID.
                connection, correlation_id=correlation_id,
                # Give this call “user_id_value” in user for actor user ID.
                actor_user_id=user["user_id_value"], operation_key="ticket.assign",
                # Give this call “denied” for outcome.
                outcome="denied", result_count=0, target_type="ticket",
                # Give this call ticket ID for target ID.
                target_id=ticket_id, reason_code="not_found_or_out_of_scope",
            )
            # Save 404 and “Ticket not found.” as failure.
            failure = (404, "Ticket not found.")
        # Start with an empty value for target.
        target = None
        # Continue here if ticket and support user ID from payload is different from no value.
        if ticket and payload.support_user_id is not None:
            # Save one result row from the result of running a database read involving users, user roles, roles with support user ID from payload as target.
            target = connection.execute(
                # Read matching data from the users table. The WHERE conditions decide which rows qualify.
                # The driver receives the values for the placeholders separately from the query text.
                """
                SELECT u.user_id, u.display_name
                FROM users AS u
                WHERE u.user_id = %s AND u.is_active AND EXISTS (
                    SELECT 1 FROM user_roles AS ur
                    JOIN roles AS r ON r.role_id = ur.role_id
                    WHERE ur.user_id = u.user_id AND r.role_key = 'support' AND r.is_active
                )
                """,
                # Use support user ID from payload in the operation started above.
                (payload.support_user_id,),
            ).fetchone()
            # Continue here if the check for target fails.
            if not target:
                # Write the details below to the security audit trail. The reason, outcome and count
                # explain what happened, and the request ID links this event to the action that caused it.
                append_retrieval_event(
                    # Give this call correlation ID for correlation ID.
                    connection, correlation_id=correlation_id,
                    # Give this call “user_id_value” in user for actor user ID.
                    actor_user_id=user["user_id_value"], operation_key="ticket.assign",
                    # Give this call “denied” for outcome.
                    outcome="denied", result_count=0, target_type="ticket",
                    # Give this call ticket ID for target ID.
                    target_id=ticket_id, reason_code="not_found_or_out_of_scope",
                )
                # Save 422 and “Select an active Support account.” as failure.
                failure = (422, "Select an active Support account.")
        # Continue here if ticket and the opposite of failure.
        if ticket and not failure:
            # Save “assignee_user_id” in ticket as previous ID.
            previous_id = ticket["assignee_user_id"]
            # Save “user_id” in target when target, otherwise no value as new ID.
            new_id = target["user_id"] if target else None
        # Continue here if ticket and the opposite of failure and previous ID differs from new ID.
        if ticket and not failure and previous_id != new_id:
            # Run “UPDATE tickets SET assignee_user_id = %s, updated_at = now() WHERE t…”.
            connection.execute(
                # Change the matching records in the tickets table. The WHERE conditions decide which rows
                # qualify. The driver receives the values for the placeholders separately from the query
                # text.
                "UPDATE tickets SET assignee_user_id = %s, updated_at = now() WHERE ticket_id = %s",
                # Use new ID and ticket ID in the operation started above.
                (new_id, ticket_id),
            )
            # Run “DELETE FROM ticket_support_user_grants WHERE ticket_id = %s”.
            connection.execute(
                # Use “DELETE FROM ticket_support_user_grants WHERE ticket_id = %s” in the operation started above.
                "DELETE FROM ticket_support_user_grants WHERE ticket_id = %s", (ticket_id,)
            )
            # Run a database insert involving ticket assignment audit events.
            connection.execute(
                # Add a row to the ticket_assignment_audit_events table. The driver receives the values for
                # the placeholders separately from the query text.
                """
                INSERT INTO ticket_assignment_audit_events (
                    event_id, ticket_id, actor_user_id,
                    previous_support_user_id, new_support_user_id
                ) VALUES (%s, %s, %s, %s, %s)
                """,
                # Use a group of 5 items in the operation started above.
                (uuid4(), ticket_id, user["user_id_value"], previous_id, new_id),
            )
        # Continue here if ticket and the opposite of failure.
        if ticket and not failure:
            # Write the details below to the security audit trail. The reason, outcome and count explain
            # what happened, and the request ID links this event to the action that caused it.
            append_retrieval_event(
                # Give this call correlation ID for correlation ID.
                connection, correlation_id=correlation_id,
                # Give this call “user_id_value” in user for actor user ID.
                actor_user_id=user["user_id_value"], operation_key="ticket.assign",
                # Give this call “success” for outcome.
                outcome="success", result_count=1, target_type="ticket",
                # Give this call ticket ID for target ID.
                target_id=ticket_id,
            )
            # Save a record with “ticket_id”, “support_user_id”, “support_display_name” as response.
            response = {
                # Put ticket ID as text in the “ticket_id” field.
                "ticket_id": str(ticket_id),
                # Put new ID as text when new ID, otherwise no value in the “support_user_id” field.
                "support_user_id": str(new_id) if new_id else None,
                # Put “display_name” in target when target, otherwise no value in the “support_display_name” field.
                "support_display_name": target["display_name"] if target else None,
            }
    # Continue here if failure.
    if failure:
        # Stop this path by raising a web error response using status code set to item at position 0 in failure (counting from zero), detail set to item at position 1 in failure (counting from zero).
        raise HTTPException(status_code=failure[0], detail=failure[1])
    # Continue here if response is no value.
    if response is None:
        # Stop this path by raising a web error response using status code set to 503, detail set to “Ticket assignment is temporarily unavailable.”.
        raise HTTPException(status_code=503, detail="Ticket assignment is temporarily unavailable.")
    # Return response to the caller.
    return response


# Record minimized precondition denials without logging request content.
def _record_assignment_attempt(
    # Receive FastAPI’s request object. It gives the handler access to the browser’s session, incoming
    # headers and the tracking data set by middleware.
    request: Request,
    # Receive the account record supplied by the caller. Helpers use it to identify the person requesting
    # the action and check their permissions.
    user: dict[str, Any],
    # Receive a ticket ID as a validated UUID. A later database lookup must still check whether the account
    # can act on that ticket.
    ticket_id: UUID,
    # Accept outcome as str.
    outcome: str,
    # Accept reason as str.
    reason: str,
# Use no value in the operation started above.
) -> None:
    """Record minimized precondition denials without logging request content."""
    # Read the tracking ID attached by the request middleware. Related audit entries can use this ID to
    # show which work came from the same HTTP request.
    correlation_id = getattr(request.state, "correlation_id", None)
    # Check that request tracking is present before proceeding. This action needs a valid tracking ID to
    # associate its audit events with the original request.
    if not isinstance(correlation_id, UUID):
        # Stop this path by raising a web error response using status code set to 503, detail set to “Ticket assignment is temporarily unavailable.”.
        raise HTTPException(status_code=503, detail="Ticket assignment is temporarily unavailable.")
    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Open a transaction for the database steps indented below. Related changes are committed together
        # when the block finishes successfully, and an exception leaving the block rolls those changes
        # back.
        with database_session() as connection:
            # Write the details below to the security audit trail. The reason, outcome and count explain
            # what happened, and the request ID links this event to the action that caused it.
            append_retrieval_event(
                # Give this call correlation ID for correlation ID.
                connection, correlation_id=correlation_id,
                # Give this call “user_id_value” in user for actor user ID.
                actor_user_id=user["user_id_value"], operation_key="ticket.assign",
                # Give this call outcome for outcome.
                outcome=outcome, result_count=0, target_type="ticket",
                # Give this call ticket ID for target ID.
                target_id=ticket_id, reason_code=reason,
            )
    # Use this recovery path if exception occurs.
    except Exception as error:
        # Stop this path by raising a web error response using status code set to 503, detail set to “Ticket assignment is temporarily unavailable.”.
        raise HTTPException(
            # Give this call 503 for status code.
            status_code=503, detail="Ticket assignment is temporarily unavailable."
        # Use error in the operation started above.
        ) from error


# Shape an ordinary ticket or review request for the browser.
def _ticket_response(row: dict[str, Any]) -> dict[str, Any]:
    """Shape an ordinary ticket or review request for the browser.

    The separate review endpoint handles approve and reject. The older
    support-status endpoint still advertises an empty transition list.
    """
    # Return a record with fields from row, “allowed_status_transitions” to the caller.
    return {**row, "allowed_status_transitions": []}


# Check the session's anti-forgery token before a ticket write.
def _ensure_csrf(request: Request, x_csrf_token: str | None) -> None:
    """Check the session's anti-forgery token before a ticket write."""
    # Compare the form’s X-CSRF-Token header with the token in this browser session. Stop before changing
    # data if the header is missing or does not match.
    require_csrf(request, x_csrf_token)


# Connect POST /tickets to the handler below. POST is the HTTP method the client uses here to submit
# information or request an action.
@router.post("", status_code=status.HTTP_201_CREATED)
# Save a ticket owned by the account that submitted the form. The server takes the owner ID from the
# checked session and validates the incoming fields before the database creates the row.
def create_ticket(
    # Receive the data sent by the form or browser code. FastAPI checks this body against TicketCreate
    # before the handler uses its fields.
    payload: TicketCreate,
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
    """Create an ordinary support ticket for the current employee.

    Ticket ownership comes from the authenticated session. The server assigns
    a UUID and display number, then returns the persisted row for the UI.
    """
    # Require the grant to open tickets under the signed-in account. The shared permission helper stops
    # this endpoint with HTTP 403 if the account lacks it.
    require_permission(user, TICKET_CREATE_OWN)
    # Make sure there is csrf using request.
    _ensure_csrf(request, x_csrf_token)
    return create_owned_support_record(payload, request, user)


def create_owned_support_record(payload: TicketCreate, request: Request, user: dict[str, Any]) -> dict[str, Any]:
    # The HTTP route and approved assistant executor authorize their own entry
    # points before arriving here. In both paths the checked account owns the row.
    # Save a random unique ID as ticket ID.
    ticket_id = uuid4()
    # Save text combining “P3-” with the part of hex from ticket ID from the beginning up to 12 in uppercase as ticket number.
    ticket_number = f"P3-{ticket_id.hex[:12].upper()}"
    # Open a transaction for the database steps indented below. Related changes are committed together when
    # the block finishes successfully, and an exception leaving the block rolls those changes back.
    with database_session() as connection:
        # Save one result row from the result of running a database insert involving tickets with a group of 6 items as row.
        row = connection.execute(
            # Add a row to the tickets table. Return fields from the affected row so the caller can tell
            # whether a change happened. The driver receives the values for the placeholders separately
            # from the query text.
            """
            INSERT INTO tickets (
                ticket_id, ticket_number, created_by_user_id, owner_user_id,
                subject, description, status
            )
            VALUES (%s, %s, %s, %s, %s, %s, 'open')
            RETURNING ticket_id, ticket_number, subject, description, priority,
                      status, created_at, updated_at
            """,
            # Use a group of 6 items in the operation started above.
            (
                # Use ticket ID in the operation started above.
                ticket_id,
                # Use ticket number in the operation started above.
                ticket_number,
                # Use “user_id_value” in user in the operation started above.
                user["user_id_value"],
                # Use “user_id_value” in user in the operation started above.
                user["user_id_value"],
                # Use subject from payload in the operation started above.
                payload.subject,
                # Use description from payload in the operation started above.
                payload.description,
            ),
        ).fetchone()
        # Save “display_name” in user as “owner_name” in row.
        row["owner_name"] = user["display_name"]
        # Write the details below to the security audit trail. The reason, outcome and count explain what
        # happened, and the request ID links this event to the action that caused it.
        append_retrieval_event(
            # Give this call correlation ID from state from request for correlation ID.
            connection, correlation_id=request.state.correlation_id,
            # Give this call “user_id_value” in user for actor user ID.
            actor_user_id=user["user_id_value"], operation_key="ticket.create",
            # Give this call “success” for outcome.
            outcome="success", result_count=1, target_type="ticket", target_id=ticket_id,
        )
    # Return ticket response using row to the caller.
    return _ticket_response(row)


# Connect POST /tickets/requests to the handler below. POST is the HTTP method the client uses here to
# submit information or request an action.
@router.post("/requests", status_code=status.HTTP_201_CREATED)
# Turn a confirmed assistant ticket draft into a request that an administrator can review. The pending
# state distinguishes a submitted request from a ticket that has already been accepted.
def submit_ticket_request(
    # Receive the data sent by the form or browser code. FastAPI checks this body against
    # TicketRequestCreate before the handler uses its fields.
    payload: TicketRequestCreate,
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
    """Turn a confirmed draft into a ticket owned by the signed-in requester.

    The draft UUID acts as a retry key. Concurrent confirmations create a
    single ticket, and a reused key cannot alter a ticket or reveal its owner.
    """
    # Make sure there is csrf using request.
    _ensure_csrf(request, x_csrf_token)
    # Require the grant to open tickets under the signed-in account. The shared permission helper stops
    # this endpoint with HTTP 403 if the account lacks it.
    require_permission(user, TICKET_CREATE_OWN)
    # Save “user_id_value” in user as requester ID.
    requester_id = user["user_id_value"]
    # Save text combining “P3-” with the part of hex from request ID from payload from the beginning up to 12 in uppercase as ticket number.
    ticket_number = f"P3-{payload.request_id.hex[:12].upper()}"
    # Open a transaction for the database steps indented below. Related changes are committed together when
    # the block finishes successfully, and an exception leaving the block rolls those changes back.
    with database_session() as connection:
        # Save one result row from the result of running a database insert involving tickets with a group of 7 items as inserted.
        inserted = connection.execute(
            # Add a row to the tickets table. Leave the existing row alone if the new row would conflict
            # with it. Return fields from the affected row so the caller can tell whether a change
            # happened. The driver receives the values for the placeholders separately from the query text.
            """INSERT INTO tickets (ticket_id, ticket_number, created_by_user_id,
                                    owner_user_id, subject, description, status,
                                    request_kind, review_state)
               VALUES (%s, %s, %s, %s, %s, %s, 'open', %s, 'pending')
               ON CONFLICT DO NOTHING RETURNING ticket_id""",
            # Use a group of 7 items in the operation started above.
            (payload.request_id, ticket_number, requester_id, requester_id,
             # Use subject from payload in the operation started above.
             payload.subject, payload.description, payload.kind),
        ).fetchone()
        # Save one result row from the result of running a database read involving tickets with a group of 6 items as row.
        row = connection.execute(
            # Read matching data from the tickets table. The WHERE conditions decide which rows qualify.
            # The driver receives the values for the placeholders separately from the query text.
            """SELECT ticket_id, ticket_number, subject, description, status,
                      priority, created_at, updated_at, request_kind, review_state, reviewed_at
               FROM tickets
               WHERE ticket_id = %s AND owner_user_id = %s AND created_by_user_id = %s
                 AND subject = %s AND description = %s AND request_kind = %s""",
            # Use a group of 6 items in the operation started above.
            (payload.request_id, requester_id, requester_id,
             # Use subject from payload in the operation started above.
             payload.subject, payload.description, payload.kind),
        ).fetchone()
        # Continue here if row is no value.
        if row is None:
            # Stop this path by raising a web error response using status code set to 409, detail set to “This draft could not be submitted. Start a new draft.”.
            raise HTTPException(status_code=409, detail="This draft could not be submitted. Start a new draft.")
        # Continue here if inserted.
        if inserted:
            # Write the details below to the security audit trail. The reason, outcome and count explain
            # what happened, and the request ID links this event to the action that caused it.
            append_retrieval_event(
                # Give this call correlation ID from state from request for correlation ID.
                connection, correlation_id=request.state.correlation_id,
                # Give this call requester ID for actor user ID.
                actor_user_id=requester_id, operation_key="ticket.create", outcome="success",
                # Give this call 1 for result count.
                result_count=1, target_type="ticket", target_id=payload.request_id,
            )
    # Return ticket response using a record with fields from row, “owner_name” to the caller.
    return _ticket_response({**row, "owner_name": user["display_name"]})


# Connect POST /tickets/{ticket_id}/review to the handler below. POST is the HTTP method the client uses
# here to submit information or request an action. A name in braces is a value taken from that part of the
# URL and passed to the function.
@router.post("/{ticket_id}/review")
# Use the review permission to approve or reject a pending ticket request. The server records the new
# review state so the same pending request cannot simply be reviewed over and over.
def review_ticket_request(
    # Receive a ticket ID as a validated UUID. A later database lookup must still check whether the account
    # can act on that ticket.
    ticket_id: UUID,
    # Receive the data sent by the form or browser code. FastAPI checks this body against TicketReview
    # before the handler uses its fields.
    payload: TicketReview,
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
    """Record a human decision without changing assignment or booking a meeting.

    Only the review permission allows this action. The requester cannot
    approve their own ticket, and a row lock serializes competing decisions.
    """
    # Make sure there is csrf using request.
    _ensure_csrf(request, x_csrf_token)
    # Require the grant to approve or reject submitted ticket requests. The shared permission helper stops
    # this endpoint with HTTP 403 if the account lacks it.
    require_permission(user, TICKET_REVIEW)
    # Save “user_id_value” in user as reviewer ID.
    reviewer_id = user["user_id_value"]
    # Open a transaction for the database steps indented below. Related changes are committed together when
    # the block finishes successfully, and an exception leaving the block rolls those changes back.
    with database_session() as connection:
        # Save one result row from the result of running a database read involving tickets with ticket ID as row.
        row = connection.execute(
            # Read matching data from the tickets table. Lock the selected rows until the transaction
            # finishes so another transaction cannot modify them mid-check. The driver receives the values
            # for the placeholders separately from the query text.
            """SELECT owner_user_id, review_state, reviewed_by, reviewed_at
               FROM tickets WHERE ticket_id = %s AND request_kind IS NOT NULL FOR UPDATE""",
            # Use ticket ID in the operation started above.
            (ticket_id,),
        ).fetchone()
        # Continue here if row is no value.
        if row is None:
            # Stop this path by raising a web error response using status code set to 404, detail set to “Request ticket not found.”.
            raise HTTPException(status_code=404, detail="Request ticket not found.")
        # Continue here if “owner_user_id” in row equals reviewer ID.
        if row["owner_user_id"] == reviewer_id:
            # Stop this path by raising a web error response using status code set to 403, detail set to “Another reviewer must decide this request.”.
            raise HTTPException(status_code=403, detail="Another reviewer must decide this request.")
        # Continue here if “review_state” in row equals decision from payload and “reviewed_by” in row equals reviewer ID.
        if row["review_state"] == payload.decision and row["reviewed_by"] == reviewer_id:
            # Return a record with “review_state”, “reviewed_at” to the caller.
            return {"review_state": row["review_state"], "reviewed_at": row["reviewed_at"]}
        # Continue here if “review_state” in row differs from “pending”.
        if row["review_state"] != "pending":
            # Stop this path by raising a web error response using status code set to 409, detail set to “This request already has a decision.”.
            raise HTTPException(status_code=409, detail="This request already has a decision.")
        # Save one result row from the result of running a database update involving tickets with decision from payload and reviewer ID and ticket ID as reviewed.
        reviewed = connection.execute(
            # Change the matching records in the tickets table. Return fields from the affected row so the
            # caller can tell whether a change happened. The WHERE conditions decide which rows qualify.
            # The driver receives the values for the placeholders separately from the query text.
            """UPDATE tickets SET review_state = %s, reviewed_by = %s, reviewed_at = now()
               WHERE ticket_id = %s RETURNING review_state, reviewed_at""",
            # Use decision from payload and reviewer ID and ticket ID in the operation started above.
            (payload.decision, reviewer_id, ticket_id),
        ).fetchone()
        # Write the details below to the security audit trail. The reason, outcome and count explain what
        # happened, and the request ID links this event to the action that caused it.
        append_retrieval_event(
            # Give this call correlation ID from state from request for correlation ID.
            connection, correlation_id=request.state.correlation_id,
            # Give this call reviewer ID for actor user ID.
            actor_user_id=reviewer_id, operation_key="ticket.review", outcome="success",
            # Give this call 1 for result count.
            result_count=1, target_type="ticket", target_id=ticket_id,
        )
        # Return reviewed to the caller.
        return reviewed


# Connect GET /tickets to the handler below. GET is the HTTP method the browser uses here to retrieve
# information or open a view.
@router.get("")
# List the tickets in the current account's visibility scope.
def list_tickets(user: CurrentUser) -> dict[str, list[dict[str, Any]]]:
    """List the tickets in the current account's visibility scope.

    Return the owner's display name and review state so the UI can label
    pending requests without fetching every ticket's description.
    """
    # Save read scope using user as scope and parameters.
    scope, parameters = _read_scope(user)
    # Open a transaction for the database steps indented below. Related changes are committed together when
    # the block finishes successfully, and an exception leaving the block rolls those changes back.
    with database_session() as connection:
        # Save all result rows from the result of running text combining “SELECT t.ticket_id, t.ticket_number, t.subject, t.priority, t.status…” with scope with parameters as rows.
        rows = connection.execute(
            # Read matching data from the tickets table. The WHERE conditions decide which rows qualify.
            f"""
            SELECT t.ticket_id, t.ticket_number, t.subject, t.priority, t.status,
                   t.created_at, t.updated_at, owner.display_name AS owner_name,
                   t.request_kind, t.review_state
            FROM tickets AS t
            JOIN users AS owner ON owner.user_id = t.owner_user_id
            WHERE {scope}
            ORDER BY t.created_at DESC, t.ticket_id
            """,
            # Use parameters in the operation started above.
            parameters,
        ).fetchall()
    # Return a record with “items” to the caller.
    return {"items": [_ticket_response(row) for row in rows]}


# Connect GET /tickets/{ticket_id} to the handler below. GET is the HTTP method the browser uses here to
# retrieve information or open a view. A name in braces is a value taken from that part of the URL and
# passed to the function.
@router.get("/{ticket_id}")
# Open one authorized ticket and list its comments chronologically.
def get_ticket(ticket_id: UUID, user: CurrentUser) -> dict[str, Any]:
    """Open one authorized ticket and list its comments chronologically.

    Reuse the same visibility predicate as the ticket list. Assignment
    metadata is present only for callers with the assignment permission.
    """
    # Open a transaction for the database steps indented below. Related changes are committed together when
    # the block finishes successfully, and an exception leaving the block rolls those changes back.
    with database_session() as connection:
        # Save ticket select using connection, ticket ID, user as ticket.
        ticket = _ticket_select(connection, ticket_id, user)
        # Continue here if the check for ticket fails.
        if not ticket:
            # Stop this path by raising a web error response using status code set to 404, detail set to “Ticket not found.”.
            raise HTTPException(status_code=404, detail="Ticket not found.")
        # Save all result rows from the result of running a database read involving ticket comments, users with ticket ID as comments.
        comments = connection.execute(
            # Read matching data from the ticket_comments table. The WHERE conditions decide which rows
            # qualify. The driver receives the values for the placeholders separately from the query text.
            """
            SELECT c.comment_id, c.body, c.created_at, u.display_name AS author_name
            FROM ticket_comments AS c
            JOIN users AS u ON u.user_id = c.author_user_id
            WHERE c.ticket_id = %s
            ORDER BY c.created_at, c.comment_id
            """,
            # Use ticket ID in the operation started above.
            (ticket_id,),
        ).fetchall()
    # Save a record with fields from ticket response using ticket, “comments” as response.
    response = {**_ticket_response(ticket), "comments": comments}
    # Continue here if the check for has permission using user, ticket assign fails.
    if not has_permission(user, TICKET_ASSIGN):
        # Run pop using “assignee_user_id”.
        response.pop("assignee_user_id", None)
    # Return response to the caller.
    return response


# Connect POST /tickets/{ticket_id}/comments to the handler below. POST is the HTTP method the client uses
# here to submit information or request an action. A name in braces is a value taken from that part of the
# URL and passed to the function.
@router.post("/{ticket_id}/comments", status_code=status.HTTP_201_CREATED)
# Check the current account’s right to comment on this ticket, then save the comment with the author taken
# from the session. The text is displayed by the browser as text when the ticket is opened.
def add_comment(
    # Receive a ticket ID as a validated UUID. A later database lookup must still check whether the account
    # can act on that ticket.
    ticket_id: UUID,
    # Receive the data sent by the form or browser code. FastAPI checks this body against CommentCreate
    # before the handler uses its fields.
    payload: CommentCreate,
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
    """Add a web comment if this account can comment on the target ticket.

    Check the session token and the ticket's comment scope first. Store the
    authenticated author and return the saved comment for the details view.
    """
    # Make sure there is csrf using request.
    _ensure_csrf(request, x_csrf_token)
    # Open a transaction for the database steps indented below. Related changes are committed together when
    # the block finishes successfully, and an exception leaving the block rolls those changes back.
    with database_session() as connection:
        # Continue here if the check for ticket comment scope using connection, ticket ID, user fails.
        if not _ticket_comment_scope(connection, ticket_id, user):
            # Stop this path by raising a web error response using status code set to 404, detail set to “Ticket not found.”.
            raise HTTPException(status_code=404, detail="Ticket not found.")
        # Save one result row from the result of running a database insert involving ticket comments with a group of 5 items as comment.
        comment = connection.execute(
            # Add a row to the ticket_comments table. Return fields from the affected row so the caller can
            # tell whether a change happened. The driver receives the values for the placeholders
            # separately from the query text.
            """
            INSERT INTO ticket_comments (
                comment_id, ticket_id, author_user_id, body, source_channel,
                correlation_id
            )
            VALUES (%s, %s, %s, %s, 'web', %s)
            RETURNING comment_id, body, created_at
            """,
            # Use a group of 5 items in the operation started above.
            (
                # Use a random unique ID in the operation started above.
                uuid4(),
                # Use ticket ID in the operation started above.
                ticket_id,
                # Use “user_id_value” in user in the operation started above.
                user["user_id_value"],
                # Use body from payload in the operation started above.
                payload.body,
                # Use correlation ID from state from request in the operation started above.
                request.state.correlation_id,
            ),
        ).fetchone()
        # Save “display_name” in user as “author_name” in comment.
        comment["author_name"] = user["display_name"]
        # Write the details below to the security audit trail. The reason, outcome and count explain what
        # happened, and the request ID links this event to the action that caused it.
        append_retrieval_event(
            # Give this call correlation ID from state from request for correlation ID.
            connection, correlation_id=request.state.correlation_id,
            # Give this call “user_id_value” in user for actor user ID.
            actor_user_id=user["user_id_value"], operation_key="ticket.comment",
            # Give this call “success” for outcome.
            outcome="success", result_count=1, target_type="ticket", target_id=ticket_id,
        )
    # Return comment to the caller.
    return comment


# Connect PATCH /tickets/{ticket_id}/status to the handler below. PATCH is the HTTP method the client uses
# here to update part of an existing record. A name in braces is a value taken from that part of the URL
# and passed to the function.
@router.patch("/{ticket_id}/status")
# Keep the original ticket lifecycle write disabled.
def change_status(
    # Receive a ticket ID as a validated UUID. A later database lookup must still check whether the account
    # can act on that ticket.
    ticket_id: UUID,
    # Accept payload as status change.
    _payload: StatusChange,
    # Receive FastAPI’s request object. It gives the handler access to the browser’s session, incoming
    # headers and the tracking data set by middleware.
    request: Request,
    # Accept user as current user.
    _user: CurrentUser,
    # Tell FastAPI to read this input from the X-CSRF-Token request header. None represents a missing
    # header, which the request-token check can reject.
    x_csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
# Use no value in the operation started above.
) -> None:
    """Keep the original ticket lifecycle write disabled.

    Assistant requests use the separate review endpoint, where the reviewer,
    decision, and timestamp are recorded under explicit review permission.
    """
    # Make sure there is csrf using request.
    _ensure_csrf(request, x_csrf_token)
    # Stop this path by raising a web error response using status code set to HTTP 409 conflict from status, detail set to “Ticket status transitions are not configured.”.
    raise HTTPException(
        # Give this call HTTP 409 conflict from status for status code.
        status_code=status.HTTP_409_CONFLICT,
        # Give this call “Ticket status transitions are not configured.” for detail.
        detail="Ticket status transitions are not configured.",
    )
