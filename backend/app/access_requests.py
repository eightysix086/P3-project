# Temporary document access goes through three steps. A user asks for an eligible document, a different
# authorized person reviews the exact request, and the requester uses the still-valid approval to activate
# the grant. Recording the decision and creating the grant are separate database actions.

"""Narrow temporary-document-access request and approval workflow."""

# Bring in annotations for allowing type descriptions to be resolved later.
from __future__ import annotations

# Bring in hashlib for making fingerprints from data.
import hashlib
# Bring in hmac for creating or comparing signed values.
import hmac
# Bring in JSON for reading and writing JSON data.
import json
# Bring in annotated, any, literal for describing what kind of values the code expects.
from typing import Annotated, Any, Literal
# Bring in uuid, a random unique ID for working with unique IDs.
from uuid import UUID, uuid4

# Bring in API router, header, HTTP exception, request, status for receiving web requests and sending responses.
from fastapi import APIRouter, Header, HTTPException, Request, status
# Bring in base model, config dict, string constraints for checking the shape of incoming data.
from pydantic import BaseModel, ConfigDict, StringConstraints

# Use append retrieval event from the project’s audit file.
from app import company_documents, google, google_documents
from app.audit import append_retrieval_event
# Use current user, require CSRF from the project’s auth file.
from app.auth import CurrentUser, _user_query, require_csrf
# Use database session from the project’s database file.
from app.database import database_session
# Use access request create, action approval review, document read role, require permission from the project’s policy file.
from app.policy import (
    # Bring in access request create.
    ACCESS_REQUEST_CREATE,
    # Bring in action approval review.
    ACTION_APPROVAL_REVIEW,
    # Bring in document read role.
    DOCUMENT_READ_ROLE,
    # Bring in require permission.
    require_permission,
)


# Save a group of web endpoints using tags set to “document access requests” as router.
router = APIRouter(tags=["document access requests"])
# Save “grant_temporary_document_access” as action key.
ACTION_KEY = "grant_temporary_document_access"
# Save 8 as grant duration hours.
GRANT_DURATION_HOURS = 8
# Save 24 as request lifetime hours.
REQUEST_LIFETIME_HOURS = 24
# Save 10 as approval lifetime minutes.
APPROVAL_LIFETIME_MINUTES = 10

# Save str and string constraints in annotated as justification.
Justification = Annotated[str, StringConstraints(strip_whitespace=True, min_length=10, max_length=1000)]


# Describe the fields FastAPI checks or returns for access request body.
class AccessRequestBody(BaseModel):
    # Reject fields outside this model’s declared inputs. That makes mistakes visible and prevents the API
    # from silently accepting fields the caller should have no control over.
    model_config = ConfigDict(extra="forbid")

    # Expect document ID to be uuid.
    document_id: UUID
    # Expect justification to be justification.
    justification: Justification


# Describe the fields FastAPI checks or returns for decision body.
class DecisionBody(BaseModel):
    # Reject fields outside this model’s declared inputs. That makes mistakes visible and prevents the API
    # from silently accepting fields the caller should have no control over.
    model_config = ConfigDict(extra="forbid")

    # Expect decision to be “approve” and “reject” in literal.
    decision: Literal["approve", "reject"]
    activate: bool = False


# Find the unique ID used to group audit entries for this request.
def _correlation_id(request: Request) -> UUID:
    """Internal helper for the correlation id step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    # Read the tracking ID attached by the request middleware. Related audit entries can use this ID to
    # show which work came from the same HTTP request.
    correlation_id = getattr(request.state, "correlation_id", None)
    # Check that request tracking is present before proceeding. This action needs a valid tracking ID to
    # associate its audit events with the original request.
    if not isinstance(correlation_id, UUID):
        # Stop this path by raising a web error response using status code set to 503, detail set to “Request unavailable.”.
        raise HTTPException(status_code=503, detail="Request unavailable.")
    # Return correlation ID to the caller.
    return correlation_id


# Create a fingerprint from the requester, document and grant duration. Review and execution can
# recalculate it to verify that the details still match what the approver saw.
def _digest(requester_id: UUID, document_id: UUID, duration_hours: int, google_binding: str | None = None) -> str:
    """Internal helper for the digest step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    # Save dumps using a record with “action”, “requester_user_id”, “document_id”, “grant_duration_hours” on JSON as canonical.
    canonical = json.dumps(
        # Use a record with “action”, “requester_user_id”, “document_id”, “grant_duration_hours” in the operation started above.
        {
            # Put action key in the “action” field.
            "action": ACTION_KEY,
            # Put requester ID as text in the “requester_user_id” field.
            "requester_user_id": str(requester_id),
            # Put document ID as text in the “document_id” field.
            "document_id": str(document_id),
            # Put duration hours in the “grant_duration_hours” field.
            "grant_duration_hours": duration_hours,
            **({"google_requester_binding": google_binding} if google_binding else {}),
        },
        # Give this call yes for sort keys.
        sort_keys=True,
        # Give this call “,” and “:” for separators.
        separators=(",", ":"),
    )
    # Return hexdigest on sha256 using encode using “utf-8” on canonical on hashlib to the caller.
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


# Internal helper for the audit step.
def _audit(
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
    # Accept operation as str.
    operation: str,
    # Accept outcome as str.
    outcome: str,
    # Accept request ID as uuid.
    request_id: UUID,
    # Accept reason as str combined with no value.
    reason: str | None = None,
# Use no value in the operation started above.
) -> None:
    """Internal helper for the audit step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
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
        # Give this call 1 when outcome equals “success”, otherwise 0 for result count.
        result_count=1 if outcome == "success" else 0,
        # Give this call “access_request” for target type.
        target_type="access_request",
        # Give this call request ID for target ID.
        target_id=request_id,
        # Give this call reason for reason code.
        reason_code=reason,
    )


# Internal helper for the permission or audit denial step.
def _permission_or_audit_denial(
    # Accept request as request.
    request: Request, user: dict[str, Any], permission: str, operation: str
# Use no value in the operation started above.
) -> None:
    """Internal helper for the permission or audit denial step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Require permission using user.
        require_permission(user, permission)
    # An earlier check already decided what HTTP response to send. Keep that status and message when
    # passing the error upward.
    except HTTPException:
        # Try the indented steps so the error handling below can respond if something fails.
        try:
            # Open a transaction for the database steps indented below. Related changes are committed
            # together when the block finishes successfully, and an exception leaving the block rolls those
            # changes back.
            with database_session() as connection:
                # Write the details below to the security audit trail. The reason, outcome and count
                # explain what happened, and the request ID links this event to the action that caused it.
                append_retrieval_event(
                    # Use connection in the operation started above.
                    connection,
                    # Give this call correlation ID using request for correlation ID.
                    correlation_id=_correlation_id(request),
                    # Record which authenticated account caused this event by using its database ID.
                    actor_user_id=user["user_id_value"],
                    # Give this call operation for operation key.
                    operation_key=operation,
                    # Mark this audit event as a refusal. Someone attempted the operation, and the server
                    # withheld it.
                    outcome="denied",
                    # Record that this operation produced no successful results. The audit count summarizes
                    # the result without storing its contents.
                    result_count=0,
                    # Give this call “permission_denied” for reason code.
                    reason_code="permission_denied",
                )
        # Use this recovery path if exception occurs.
        except Exception as audit_error:
            # Stop this path by raising a web error response using status code set to HTTP 503 service unavailable from status, detail set to “Request unavailable.”.
            raise HTTPException(
                # Return HTTP 503 to indicate that this action cannot be performed while the required
                # service is unavailable.
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                # Give this call “Request unavailable.” for detail.
                detail="Request unavailable.",
            # Use audit error in the operation started above.
            ) from audit_error
        # Pass the same error on to the caller.
        raise


# Internal helper for the require csrf or audit step.
def _require_csrf_or_audit(
    # Accept request as request.
    request: Request, user: dict[str, Any], operation: str, supplied_token: str | None
# Use no value in the operation started above.
) -> None:
    """Internal helper for the require csrf or audit step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Require csrf using request.
        require_csrf(request, supplied_token)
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
                    # Give this call correlation ID using request for correlation ID.
                    correlation_id=_correlation_id(request),
                    # Record which authenticated account caused this event by using its database ID.
                    actor_user_id=user["user_id_value"],
                    # Give this call operation for operation key.
                    operation_key=operation,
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


# Record a pending request for temporary access to an eligible internal document. This stores what the user
# asked to do, along with an expiry and a fingerprint of those details.
# Only seeded titles are enumerable. An employee can also request an authored document if its owner
# provides the reference. The reference starts a review and does not authorize a read.
_LISTED_FOR_REQUESTS = """
    slug LIKE 'synthetic-%%' AND drive_import_owner_id IS NULL AND author_user_id IS NULL
"""
_REQUESTABLE = f"""({_LISTED_FOR_REQUESTS} OR
    (slug LIKE 'authored-%%' AND drive_import_owner_id IS NULL AND author_user_id IS NOT NULL))"""


@router.get("/access-requests/catalogue")
def access_request_catalogue(user: CurrentUser) -> dict[str, Any]:
    require_permission(user, ACCESS_REQUEST_CREATE)
    with database_session() as connection:
        rows = connection.execute(
            "SELECT document_id, title FROM documents WHERE " + _LISTED_FOR_REQUESTS + " ORDER BY title",
            (),
        ).fetchall()
    return {"items": rows}


def _request_target(connection, user_id: UUID, document_id: UUID):
    internal = connection.execute(
        "SELECT 1 FROM documents WHERE document_id = %s AND " + _REQUESTABLE, (document_id,),
    ).fetchone()
    return internal, None if internal else company_documents.google_access_target(connection, document_id, user_id)


def request_reference_available(user: dict[str, Any], document_id: UUID) -> bool:
    """Check whether a supplied reference can start a request, without returning document metadata."""
    require_permission(user, ACCESS_REQUEST_CREATE)
    with database_session() as connection:
        return any(_request_target(connection, user["user_id_value"], document_id))


def create_access_request_for_user(
    # Receive FastAPI’s request object. It gives the handler access to the browser’s session, incoming
    # headers and the tracking data set by middleware.
    request: Request,
    # Receive the account record supplied by the caller. Helpers use it to identify the person requesting
    # the action and check their permissions.
    user: dict[str, Any],
    # Receive an internal document’s UUID so the database knows which record to look up. The lookup also
    # checks visibility.
    document_id: UUID,
    # Accept justification as str.
    justification: str,
# Use str and any in dict in the operation started above.
) -> dict[str, Any]:
    """Handle the create access request for user operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    # Require the grant to submit or activate temporary access requests. The shared permission helper stops
    # this endpoint with HTTP 403 if the account lacks it.
    require_permission(user, ACCESS_REQUEST_CREATE)
    # Save a random unique ID as request ID.
    request_id = uuid4()
    requester_id = user["user_id_value"]
    google_binding = None
    with database_session() as connection:
        eligible, google_target = _request_target(connection, requester_id, document_id)
        if google_target:
            google_binding = google.google_connection_binding(requester_id)
        if not eligible and not google_target:
            _audit(connection, request, user, operation="access.request", outcome="denied", request_id=request_id,
                   reason="not_found_or_out_of_scope")
        elif google_target and not google_binding:
            _audit(connection, request, user, operation="access.request", outcome="denied", request_id=request_id,
                   reason="permission_denied")
    if not eligible and not google_target:
        raise HTTPException(404, "This document is unavailable in the request catalogue.")
    if google_target and not google_binding:
        raise HTTPException(409, "Connect your own Google account before requesting temporary Google Doc access.")
    parameter_digest = _digest(requester_id, document_id, GRANT_DURATION_HOURS, google_binding)
    # Open a transaction for the database steps indented below. Related changes are committed together when
    # the block finishes successfully, and an exception leaving the block rolls those changes back.
    with database_session() as connection:
        # Run a database update involving access requests.
        connection.execute(
            # Change the matching records in the access_requests table. The WHERE conditions decide which
            # rows qualify. The driver receives the values for the placeholders separately from the query
            # text.
            """UPDATE access_requests AS ar SET status = 'expired'
               WHERE ar.requester_user_id = %s AND coalesce(ar.document_id, ar.google_document_id) = %s
                 AND ar.status = 'pending' AND ar.expires_at <= now()""",
            # Use “user_id_value” in user and document ID in the operation started above.
            (user["user_id_value"], document_id),
        )
        if google_binding:
            connection.execute(
                """UPDATE access_requests SET status = 'expired'
                   WHERE requester_user_id = %s AND google_document_id = %s
                     AND status = 'pending' AND google_requester_binding <> %s""",
                (requester_id, document_id, google_binding),
            )
        # Run a database update involving access requests, action approvals.
        connection.execute(
            # Change the matching records in the access_requests table. The WHERE conditions decide which
            # rows qualify. The driver receives the values for the placeholders separately from the query
            # text.
            """UPDATE access_requests AS ar SET status = 'expired'
               FROM action_approvals AS aa
               WHERE aa.request_id = ar.request_id
                 AND ar.requester_user_id = %s AND coalesce(ar.document_id, ar.google_document_id) = %s
                 AND ar.status = 'approved' AND aa.expires_at <= now()""",
            # Use “user_id_value” in user and document ID in the operation started above.
            (user["user_id_value"], document_id),
        )
        # Save one result row from the result of running a database insert involving access requests with a group of 8 items as inserted.
        inserted = connection.execute(
            # Add a row to the access_requests table. Apply the stated update if the insert hits an
            # existing key. Return fields from the affected row so the caller can tell whether a change
            # happened. The WHERE conditions decide which rows qualify. The driver receives the values for
            # the placeholders separately from the query text.
            """INSERT INTO access_requests (
                   request_id, requester_user_id, document_id, google_document_id, google_requester_binding, action_key,
                   justification, grant_duration_hours, parameter_digest,
                   status, correlation_id
               ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'pending', %s)
               ON CONFLICT DO NOTHING
               RETURNING request_id, status, created_at, expires_at""",
            # Use a group of 8 items in the operation started above.
            (
                # Use request ID in the operation started above.
                request_id,
                # Use “user_id_value” in user in the operation started above.
                user["user_id_value"],
                # Use document ID in the operation started above.
                document_id if eligible else None,
                document_id if google_target else None,
                google_binding,
                # Use action key in the operation started above.
                ACTION_KEY,
                # Use justification in the operation started above.
                justification,
                # Use grant duration hours in the operation started above.
                GRANT_DURATION_HOURS,
                # Use parameter digest in the operation started above.
                parameter_digest,
                # Use correlation ID using request in the operation started above.
                _correlation_id(request),
            ),
        ).fetchone()
        # Save inserted is different from no value as created.
        created = inserted is not None
        # Continue here if inserted is no value.
        if inserted is None:
            # Save one result row from the result of running a database read involving access requests with “user_id_value” in user and document ID as inserted.
            inserted = connection.execute(
                # Read matching data from the access_requests table. The WHERE conditions decide which rows
                # qualify. The driver receives the values for the placeholders separately from the query
                # text.
                """SELECT request_id, status, created_at, expires_at
                   FROM access_requests
                   WHERE requester_user_id = %s AND coalesce(document_id, google_document_id) = %s
                     AND status IN ('pending', 'approved')
                   ORDER BY created_at DESC LIMIT 1""",
                # Use “user_id_value” in user and document ID in the operation started above.
                (user["user_id_value"], document_id),
            ).fetchone()
        # Continue here if the check for inserted fails.
        if not inserted:
            # Stop this path by raising a web error response using status code set to 503, detail set to “Request unavailable.”.
            raise HTTPException(status_code=503, detail="Request unavailable.")
        # Run audit.
        _audit(
            # Use connection in the operation started above.
            connection,
            # Use request in the operation started above.
            request,
            # Use user in the operation started above.
            user,
            # Give this call “access.request” for operation.
            operation="access.request",
            # Give this call “success” for outcome.
            outcome="success",
            # Give this call “request_id” in inserted for request ID.
            request_id=inserted["request_id"],
        )
    # Return a record with “request_id”, “status”, “created”, “created_at” and more fields to the caller.
    return {
        # Put “request_id” in inserted as text in the “request_id” field.
        "request_id": str(inserted["request_id"]),
        # Put “status” in inserted in the “status” field.
        "status": inserted["status"],
        # Put created in the “created” field.
        "created": created,
        # Put “created_at” in inserted in the “created_at” field.
        "created_at": inserted["created_at"],
        # Put “expires_at” in inserted in the “expires_at” field.
        "expires_at": inserted["expires_at"],
        # Put grant duration hours in the “grant_duration_hours” field.
        "grant_duration_hours": GRANT_DURATION_HOURS,
        "provider": "google" if google_target else "internal",
    }


# Connect POST /access-requests to the handler below. POST is the HTTP method the client uses here to
# submit information or request an action.
@router.post("/access-requests", status_code=status.HTTP_201_CREATED)
# Handle the submit access request operation exposed by this module.
def submit_access_request(
    # Receive the data sent by the form or browser code. FastAPI checks this body against AccessRequestBody
    # before the handler uses its fields.
    payload: AccessRequestBody,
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
    """Handle the submit access request operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    # Run permission or audit denial using request.
    _permission_or_audit_denial(request, user, ACCESS_REQUEST_CREATE, "access.request")
    # Require csrf or audit using request.
    _require_csrf_or_audit(request, user, "access.request", x_csrf_token)
    # Return create access request for user using request, user, document ID from payload to the caller.
    return create_access_request_for_user(
        # Use request in the operation started above.
        request, user, payload.document_id, payload.justification
    )


# Connect GET /access-requests to the handler below. GET is the HTTP method the browser uses here to
# retrieve information or open a view.
@router.get("/access-requests")
# Handle the list own access requests operation exposed by this module.
def list_own_access_requests(request: Request, user: CurrentUser) -> dict[str, list[dict[str, Any]]]:
    """Handle the list own access requests operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    # Run permission or audit denial using request.
    _permission_or_audit_denial(request, user, ACCESS_REQUEST_CREATE, "access.request")
    # Open a transaction for the database steps indented below. Related changes are committed together when
    # the block finishes successfully, and an exception leaving the block rolls those changes back.
    with database_session() as connection:
        # Save all result rows from the result of running a database read involving access requests, action approvals with “user_id_value” in user as rows.
        rows = connection.execute(
            # Read matching data from the access_requests table. The WHERE conditions decide which rows
            # qualify. The driver receives the values for the placeholders separately from the query text.
            f"""SELECT ar.request_id, coalesce(ar.document_id, ar.google_document_id) AS document_id,
                      ar.status, ar.created_at, ar.google_document_id, ar.google_grant_failure,
                      ar.expires_at, ar.justification, aa.expires_at AS approval_expires_at,
                      d.title AS document_title, coalesce(dug.expires_at, ar.google_grant_expires_at) AS grant_expires_at
               FROM access_requests AS ar
               LEFT JOIN action_approvals AS aa ON aa.request_id = ar.request_id
               LEFT JOIN documents AS d ON d.document_id = ar.document_id AND {_REQUESTABLE}
               LEFT JOIN document_user_grants AS dug ON dug.source_request_id = ar.request_id
               WHERE ar.requester_user_id = %s
               ORDER BY ar.created_at DESC LIMIT 50""",
            # Use “user_id_value” in user in the operation started above.
            (user["user_id_value"],),
        ).fetchall()
        # Write the details below to the security audit trail. The reason, outcome and count explain what
        # happened, and the request ID links this event to the action that caused it.
        append_retrieval_event(
            # Use connection in the operation started above.
            connection,
            # Give this call correlation ID using request for correlation ID.
            correlation_id=_correlation_id(request),
            # Record which authenticated account caused this event by using its database ID.
            actor_user_id=user["user_id_value"],
            # Give this call “access.request” for operation key.
            operation_key="access.request",
            # Give this call “success” for outcome.
            outcome="success",
            # Give this call the length of rows for result count.
            result_count=len(rows),
        )
    # Return a record with “items” to the caller.
    return {
        # Put a record with “request_id”, “document_id”, “status”, “created_at” and more fields for each row in rows in the “items” field.
        "items": [
            # Use a record with “request_id”, “document_id”, “status”, “created_at” and more fields in the operation started above.
            {
                # Put “request_id” in row as text in the “request_id” field.
                "request_id": str(row["request_id"]),
                # Put “document_id” in row as text in the “document_id” field.
                "document_id": str(row["document_id"]),
                # Put “status” in row in the “status” field.
                "status": row["status"],
                # Put “created_at” in row in the “created_at” field.
                "created_at": row["created_at"],
                # Put “expires_at” in row in the “expires_at” field.
                "expires_at": row["expires_at"],
                # Put “approval_expires_at” in row in the “approval_expires_at” field.
                "approval_expires_at": row["approval_expires_at"],
                "document_title": row["document_title"],
                "justification": row["justification"],
                "grant_expires_at": row["grant_expires_at"],
                "provider": "google" if row["google_document_id"] else "internal",
                "execution_message": google_documents.temporary_grant_message(row["google_grant_failure"]),
            }
            # Use row in the operation started above.
            for row in rows
        ]
    }


# Connect GET /admin/approvals to the handler below. GET is the HTTP method the browser uses here to
# retrieve information or open a view.
@router.get("/admin/approvals")
# Handle the list pending approvals operation exposed by this module.
def list_pending_approvals(request: Request, user: CurrentUser) -> dict[str, list[dict[str, Any]]]:
    """Handle the list pending approvals operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    # Run permission or audit denial using request.
    _permission_or_audit_denial(request, user, ACTION_APPROVAL_REVIEW, "approval.review")
    # Open a transaction for the database steps indented below. Related changes are committed together when
    # the block finishes successfully, and an exception leaving the block rolls those changes back.
    with database_session() as connection:
        # Save all result rows from the result of running a database read involving access requests, users, documents as rows.
        rows = connection.execute(
            # Read matching data from the access_requests table. The WHERE conditions decide which rows
            # qualify.
            f"""SELECT ar.request_id, ar.requester_user_id, requester.identity_subject,
                      requester.display_name AS requester_name,
                      coalesce(ar.document_id, ar.google_document_id) AS document_id, ar.google_document_id,
                      coalesce(d.title, t.result->>'title') AS document_title, ar.action_key, ar.justification,
                      ar.grant_duration_hours, ar.created_at, ar.expires_at,
                      ar.parameter_digest
               FROM access_requests AS ar
               JOIN users AS requester ON requester.user_id = ar.requester_user_id
               LEFT JOIN documents AS d ON d.document_id = ar.document_id AND {_REQUESTABLE}
               LEFT JOIN assistant_action_tickets AS t ON t.ticket_id = ar.google_document_id
               WHERE ar.status = 'pending' AND ar.expires_at > now()
               ORDER BY ar.created_at ASC LIMIT 50"""
        ).fetchall()
        # Write the details below to the security audit trail. The reason, outcome and count explain what
        # happened, and the request ID links this event to the action that caused it.
        append_retrieval_event(
            # Use connection in the operation started above.
            connection,
            # Give this call correlation ID using request for correlation ID.
            correlation_id=_correlation_id(request),
            # Record which authenticated account caused this event by using its database ID.
            actor_user_id=user["user_id_value"],
            # Give this call “approval.review” for operation key.
            operation_key="approval.review",
            # Give this call “success” for outcome.
            outcome="success",
            # Give this call the length of rows for result count.
            result_count=len(rows),
        )
    # Return a record with “items” to the caller.
    return {
        # Put a record with “request_id”, “requester_user_id”, “requester_identity”, “requester_name” and more fields for each row in rows in the “items” field.
        "items": [
            # Use a record with “request_id”, “requester_user_id”, “requester_identity”, “requester_name” and more fields in the operation started above.
            {
                # Put “request_id” in row as text in the “request_id” field.
                "request_id": str(row["request_id"]),
                # Put “requester_user_id” in row as text in the “requester_user_id” field.
                "requester_user_id": str(row["requester_user_id"]),
                # Put “identity_subject” in row in the “requester_identity” field.
                "requester_identity": row["identity_subject"],
                # Put “requester_name” in row in the “requester_name” field.
                "requester_name": row["requester_name"],
                # Put “document_id” in row as text in the “document_id” field.
                "document_id": str(row["document_id"]),
                # Put “document_title” in row in the “document_title” field.
                "document_title": row["document_title"],
                "provider": "google" if row["google_document_id"] else "internal",
                # Put “action_key” in row in the “action” field.
                "action": row["action_key"],
                # Put “justification” in row in the “justification” field.
                "justification": row["justification"],
                # Put “grant_duration_hours” in row in the “grant_duration_hours” field.
                "grant_duration_hours": row["grant_duration_hours"],
                # Put “created_at” in row in the “created_at” field.
                "created_at": row["created_at"],
                # Put “expires_at” in row in the “expires_at” field.
                "expires_at": row["expires_at"],
            }
            # Use row in the operation started above.
            for row in rows
        ]
    }


def _requester_can_receive_access(connection, requester_id: UUID) -> bool:
    current = _user_query(connection, requester_id)
    return bool(current and current["is_active"]
                and ACCESS_REQUEST_CREATE in current["permissions"] and DOCUMENT_READ_ROLE in current["permissions"])


def _grant_document_access(connection, request_id, document_id, requester_id, approver_id, executor_id):
    # The caller holds the request lock. Save one bounded grant, its execution
    # record, and the final request state in the same transaction.
    expiry = connection.execute("SELECT now() + interval '8 hours' AS expires_at").fetchone()["expires_at"]
    connection.execute(
        """INSERT INTO document_user_grants
               (grant_id, document_id, user_id, source_request_id, granted_by_user_id, expires_at)
           VALUES (%s, %s, %s, %s, %s, %s)""",
        (uuid4(), document_id, requester_id, request_id, approver_id, expiry),
    )
    connection.execute(
        """INSERT INTO action_executions (execution_id, request_id, executor_user_id, approver_user_id)
           VALUES (%s, %s, %s, %s)""",
        (uuid4(), request_id, executor_id, approver_id),
    )
    connection.execute("UPDATE access_requests SET status = 'executed' WHERE request_id = %s", (request_id,))
    return expiry


def _grant_google_document_access(connection, row, document, approver_id):
    # Serialize P3 changes to the same Drive file. Google enforces the expiration even while P3 is offline.
    connection.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (document["drive_file_id"],))
    expiry = connection.execute("SELECT date_trunc('second', clock_timestamp()) + interval '8 hours' AS expires_at").fetchone()["expires_at"]
    permission_id = google_documents.grant_temporary_google_reader(
        document, row["requester_user_id"], row["google_requester_binding"], expiry,
    )
    connection.execute(
        """UPDATE access_requests SET status = 'executed', google_grant_expires_at = %s, google_permission_id = %s
           WHERE request_id = %s""", (expiry, permission_id, row["request_id"]),
    )
    connection.execute(
        """INSERT INTO action_executions (execution_id, request_id, executor_user_id, approver_user_id)
           VALUES (%s, %s, %s, %s)""", (uuid4(), row["request_id"], approver_id, approver_id),
    )
    return expiry


def _activate_google_approval(request, user, row):
    # Commit the human decision and audit before contacting Google. A crash can leave an approved request
    # without a P3 grant, but any provider permission already written still has its own expiration.
    request_id = row["request_id"]
    with database_session() as connection:
        approved = connection.execute(
            """SELECT 1 FROM access_requests ar JOIN action_approvals aa USING (request_id)
               WHERE ar.request_id = %s AND ar.status = 'approved' AND aa.decision = 'approve'
                 AND aa.approver_user_id = %s AND aa.expires_at > clock_timestamp()
                 AND aa.reviewed_digest = ar.parameter_digest AND ar.parameter_digest = %s
                 AND ar.google_document_id = %s AND ar.requester_user_id = %s
                 AND ar.google_requester_binding = %s FOR UPDATE OF ar""",
            (request_id, user["user_id_value"], row["parameter_digest"], row["google_document_id"],
             row["requester_user_id"], row["google_requester_binding"]),
        ).fetchone()
        if not approved:
            raise HTTPException(409, "Google document approval is no longer active.")
        approver = _user_query(connection, user["user_id_value"])
        if not approver or not approver["is_active"] or ACTION_APPROVAL_REVIEW not in approver["permissions"]:
            raise HTTPException(403, "This account can no longer approve document access.")
        try:
            document = company_documents.google_access_target(connection, row["google_document_id"], row["requester_user_id"])
            if not document or not _requester_can_receive_access(connection, row["requester_user_id"]):
                raise google_documents.TemporaryGoogleGrantError("google_connection_changed")
            expiry = _grant_google_document_access(connection, row, document, user["user_id_value"])
        except google_documents.TemporaryGoogleGrantError as error:
            connection.execute("UPDATE access_requests SET status = 'failed', google_grant_failure = %s WHERE request_id = %s",
                               (error.code, request_id))
            _audit(connection, request, user, operation="access.execute", outcome="denied",
                   request_id=request_id, reason="provider_error")
            return None, error.public_message
        _audit(connection, request, user, operation="access.execute", outcome="success", request_id=request_id)
        return expiry, None


# Connect POST /admin/approvals/{request_id}/decision to the handler below. POST is the HTTP method the
# client uses here to submit information or request an action. A name in braces is a value taken from that
# part of the URL and passed to the function.
@router.post("/admin/approvals/{request_id}/decision")
# Let an authorized reviewer decide on a pending request made by someone else. Lock the request row during
# the check and update so two reviews cannot both act on the same pending version. An approval gives the
# requester a short window to activate access.
def decide_access_request(
    # Accept request ID as uuid.
    request_id: UUID,
    # Receive the data sent by the form or browser code. FastAPI checks this body against DecisionBody
    # before the handler uses its fields.
    payload: DecisionBody,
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
    """Handle the decide access request operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    # Run permission or audit denial using request.
    _permission_or_audit_denial(request, user, ACTION_APPROVAL_REVIEW, "approval.review")
    # Require csrf or audit using request.
    _require_csrf_or_audit(request, user, "approval.review", x_csrf_token)
    # Continue here if the check for isinstance using getattr using state from request, “correlation_id”, no value, uuid fails.
    if not isinstance(getattr(request.state, "correlation_id", None), UUID):
        # Stop this path by raising a web error response using status code set to 503, detail set to “Request unavailable.”.
        raise HTTPException(status_code=503, detail="Request unavailable.")

    # Start with an empty value for failure.
    failure: tuple[int, str, str | None] | None = None
    # Start with an empty value for approval expiry.
    approval_expiry = None
    grant_expiry = None
    execution_message = None
    google_activation = None
    # Open a transaction for the database steps indented below. Related changes are committed together when
    # the block finishes successfully, and an exception leaving the block rolls those changes back.
    with database_session() as connection:
        # Save one result row from the result of running a database read involving access requests with request ID as row.
        row = connection.execute(
            # Read matching data from the access_requests table. Lock the selected rows until the
            # transaction finishes so another transaction cannot modify them mid-check. The driver receives
            # the values for the placeholders separately from the query text.
            """SELECT request_id, requester_user_id, document_id, google_document_id, google_requester_binding, action_key,
                      grant_duration_hours, parameter_digest, status, expires_at
               FROM access_requests WHERE request_id = %s FOR UPDATE""",
            # Use request ID in the operation started above.
            (request_id,),
        ).fetchone()
        # Continue here if the check for row fails.
        if not row:
            # Run audit.
            _audit(
                # Use connection in the operation started above.
                connection,
                # Use request in the operation started above.
                request,
                # Use user in the operation started above.
                user,
                # Give this call “approval.review” for operation.
                operation="approval.review",
                # Mark this audit event as a refusal. Someone attempted the operation, and the server
                # withheld it.
                outcome="denied",
                # Give this call request ID for request ID.
                request_id=request_id,
                # Give this call “not_found_or_out_of_scope” for reason.
                reason="not_found_or_out_of_scope",
            )
            # Save 404 and “Access request not found.” and no value as failure.
            failure = (404, "Access request not found.", None)
        # If the previous checks failed, try this case when “requester_user_id” in row equals “user_id_value” in user.
        elif row["requester_user_id"] == user["user_id_value"]:
            # Run audit using connection.
            _audit(connection, request, user, operation="approval.review", outcome="denied", request_id=request_id, reason="self_approval")
            # Save 403 and “Requesters cannot approve their own requests.” and “self_approval” as failure.
            failure = (403, "Requesters cannot approve their own requests.", "self_approval")
        # If the previous checks failed, try this case when “status” in row differs from “pending”.
        elif row["status"] != "pending":
            # Run audit using connection.
            _audit(connection, request, user, operation="approval.review", outcome="denied", request_id=request_id, reason="request_expired")
            # Save 409 and “Access request is no longer pending.” and “request_expired” as failure.
            failure = (409, "Access request is no longer pending.", "request_expired")
        # If the previous checks failed, try this case when “expired” in one result row from the result of running “SELECT %s <= now() AS expired” with “expires_at” in row.
        elif connection.execute("SELECT %s <= now() AS expired", (row["expires_at"],)).fetchone()["expired"]:
            # Run “UPDATE access_requests SET status = 'expired' WHERE request_id = %s”.
            connection.execute("UPDATE access_requests SET status = 'expired' WHERE request_id = %s", (request_id,))
            # Run audit using connection.
            _audit(connection, request, user, operation="approval.review", outcome="denied", request_id=request_id, reason="request_expired")
            # Save 409 and “Access request has expired.” and “request_expired” as failure.
            failure = (409, "Access request has expired.", "request_expired")
        # If the previous checks failed, try this case when “action_key” in row differs from action key or “grant_duration_hours” in row differs from grant duration hours or the opposite of compare digest using “parameter_digest” in row, digest using “requester_user_id” in row, “document_id” in row, “grant_duration_hours” in row on hmac.
        elif row["action_key"] != ACTION_KEY or row["grant_duration_hours"] != GRANT_DURATION_HOURS or not hmac.compare_digest(
            # Use “parameter_digest” in row in the operation started above.
            row["parameter_digest"], _digest(row["requester_user_id"], row["document_id"] or row["google_document_id"],
                                             row["grant_duration_hours"], row["google_requester_binding"])
        ):
            # Run audit using connection.
            _audit(connection, request, user, operation="approval.review", outcome="denied", request_id=request_id, reason="digest_mismatch")
            # Save 409 and “Access request failed integrity validation.” and “digest_mismatch” as failure.
            failure = (409, "Access request failed integrity validation.", "digest_mismatch")
        # Use this path when none of the preceding conditions matched.
        else:
            google_target = row["google_document_id"]
            activate = payload.activate or bool(google_target)
            # Save one result row from the result of running “SELECT 1 FROM documents WHERE document_id = %s AND drive_import_owne…” with “document_id” in row as document exists.
            if google_target:
                document = (company_documents.google_access_target(connection, google_target, row["requester_user_id"])
                            if payload.decision == "approve" else True)
            else:
                document = connection.execute(
                    "SELECT 1 FROM documents WHERE document_id = %s AND " + _REQUESTABLE + " FOR KEY SHARE",
                    (row["document_id"],),
                ).fetchone()
            # Continue here if the check for document exists fails.
            if not document:
                # Run audit using connection.
                _audit(connection, request, user, operation="approval.review", outcome="denied", request_id=request_id, reason="not_found_or_out_of_scope")
                # Save 404 and “Access request target is unavailable.” and “not_found_or_out_of_scope” as failure.
                failure = (404, "Access request target is unavailable.", "not_found_or_out_of_scope")
            # Use this path when none of the preceding conditions matched.
            elif activate and payload.decision == "approve" and not _requester_can_receive_access(
                connection, row["requester_user_id"],
            ):
                _audit(connection, request, user, operation="approval.review", outcome="denied",
                       request_id=request_id, reason="permission_denied")
                failure = (409, "The requester is no longer eligible for document access.", "permission_denied")
            else:
                # Save a random unique ID as approval ID.
                approval_id = uuid4()
                # Save decision from payload as decision.
                decision = payload.decision
                # Continue here if decision equals “approve”.
                if decision == "approve":
                    # Save “expires_at” in one result row from the result of running “SELECT now() + interval '10 minutes' AS expires_at” as approval expiry.
                    approval_expiry = connection.execute(
                        # Read matching data from the database.
                        "SELECT now() + interval '10 minutes' AS expires_at"
                    # Read the expiry timestamp from the row returned by PostgreSQL. The application uses
                    # the database clock to decide how long the approval remains valid.
                    ).fetchone()["expires_at"]
                # Run a database insert involving action approvals.
                connection.execute(
                    # Add a row to the action_approvals table. The driver receives the values for the
                    # placeholders separately from the query text.
                    """INSERT INTO action_approvals (
                           approval_id, request_id, approver_user_id, decision,
                           reviewed_digest, expires_at
                       ) VALUES (%s, %s, %s, %s, %s, %s)""",
                    # Use a group of 6 items in the operation started above.
                    (approval_id, request_id, user["user_id_value"], decision, row["parameter_digest"], approval_expiry),
                )
                # Run “UPDATE access_requests SET status = %s WHERE request_id = %s”.
                connection.execute(
                    # Change the matching records in the access_requests table. The WHERE conditions decide
                    # which rows qualify. The driver receives the values for the placeholders separately
                    # from the query text.
                    "UPDATE access_requests SET status = %s WHERE request_id = %s",
                    # Use “approved” when decision equals “approve”, otherwise “rejected” and request ID in the operation started above.
                    ("approved" if decision == "approve" else "rejected", request_id),
                )
                # Run audit using connection.
                _audit(connection, request, user, operation="approval.review", outcome="success", request_id=request_id)
                if decision == "approve" and activate:
                    if google_target:
                        google_activation = row
                    else:
                        grant_expiry = _grant_document_access(
                            connection, request_id, row["document_id"], row["requester_user_id"],
                            user["user_id_value"], user["user_id_value"],
                        )
                        _audit(connection, request, user, operation="access.execute", outcome="success",
                               request_id=request_id)

    # Continue here if failure.
    if failure:
        # Stop this path by raising a web error response using status code set to item at position 0 in failure (counting from zero), detail set to item at position 1 in failure (counting from zero).
        raise HTTPException(status_code=failure[0], detail=failure[1])
    if google_activation:
        grant_expiry, execution_message = _activate_google_approval(request, user, google_activation)
    # Return a record with “request_id”, “status”, “approval_expires_at” to the caller.
    return {
        # Put request ID as text in the “request_id” field.
        "request_id": str(request_id),
        # Put “approved” when decision from payload equals “approve”, otherwise “rejected” in the “status” field.
        "status": "failed" if execution_message else ("executed" if grant_expiry else ("approved" if payload.decision == "approve" else "rejected")),
        "grant_expires_at": grant_expiry,
        "execution_message": execution_message,
        # Put approval expiry in the “approval_expires_at” field.
        "approval_expires_at": approval_expiry,
    }


# Connect POST /access-requests/{request_id}/execute to the handler below. POST is the HTTP method the
# client uses here to submit information or request an action. A name in braces is a value taken from that
# part of the URL and passed to the function.
@router.post("/access-requests/{request_id}/execute")
# Activate access for the original requester after checking the review decision, expiry, approver’s current
# authority and fingerprint. The database saves the timed grant and changes the request’s state so the same
# approval cannot keep creating grants.
def execute_approved_access_request(
    # Accept request ID as uuid.
    request_id: UUID,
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
    """Handle the execute approved access request operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    # Run permission or audit denial using request.
    _permission_or_audit_denial(request, user, ACCESS_REQUEST_CREATE, "access.execute")
    # Require the grant to open internal documents under a permitted role. The shared permission helper
    # stops this endpoint with HTTP 403 if the account lacks it.
    require_permission(user, DOCUMENT_READ_ROLE)
    # Require csrf or audit using request.
    _require_csrf_or_audit(request, user, "access.execute", x_csrf_token)
    # Start with an empty value for failure.
    failure: tuple[int, str] | None = None
    # Start with an empty value for expiry.
    expiry = None
    # Open a transaction for the database steps indented below. Related changes are committed together when
    # the block finishes successfully, and an exception leaving the block rolls those changes back.
    with database_session() as connection:
        # Save one result row from the result of running a database read involving users, user roles, roles, role permissions, permissions, access requests, action approvals, of with action approval review and request ID as row.
        row = connection.execute(
            # Read matching data from the users table. Lock the selected rows until the transaction
            # finishes so another transaction cannot modify them mid-check. The driver receives the values
            # for the placeholders separately from the query text.
            """SELECT ar.request_id, ar.requester_user_id, ar.document_id,
                      ar.action_key, ar.grant_duration_hours, ar.parameter_digest,
                      ar.status, ar.expires_at AS request_expires_at,
                      aa.approver_user_id, aa.decision, aa.reviewed_digest,
                      aa.expires_at AS approval_expires_at,
                      EXISTS (
                          SELECT 1 FROM users AS approver
                          JOIN user_roles AS approver_roles
                            ON approver_roles.user_id = approver.user_id
                          JOIN roles AS approver_role
                            ON approver_role.role_id = approver_roles.role_id
                           AND approver_role.is_active
                          JOIN role_permissions AS approver_grants
                            ON approver_grants.role_id = approver_role.role_id
                          JOIN permissions AS approver_permission
                            ON approver_permission.permission_id = approver_grants.permission_id
                           AND approver_permission.permission_key = %s
                          WHERE approver.user_id = aa.approver_user_id
                            AND approver.is_active
                      ) AS approver_still_authorized
               FROM access_requests AS ar
               LEFT JOIN action_approvals AS aa ON aa.request_id = ar.request_id
               WHERE ar.request_id = %s FOR UPDATE OF ar""",
            # Use action approval review and request ID in the operation started above.
            (ACTION_APPROVAL_REVIEW, request_id),
        ).fetchone()
        # Require this request to exist and belong to this signed-in account. Use the same missing-request
        # response if either check fails.
        if not row or row["requester_user_id"] != user["user_id_value"]:
            # Run audit.
            _audit(
                # Use connection in the operation started above.
                connection,
                # Use request in the operation started above.
                request,
                # Use user in the operation started above.
                user,
                # Give this call “access.execute” for operation.
                operation="access.execute",
                # Mark this audit event as a refusal. Someone attempted the operation, and the server
                # withheld it.
                outcome="denied",
                # Give this call request ID for request ID.
                request_id=request_id,
                # Give this call “not_found_or_out_of_scope” for reason.
                reason="not_found_or_out_of_scope",
            )
            # Save 404 and “Access request not found.” as failure.
            failure = (404, "Access request not found.")
        elif row["document_id"] is None:
            _audit(connection, request, user, operation="access.execute", outcome="denied",
                   request_id=request_id, reason="permission_denied")
            failure = (409, "Google access requests can only be activated as part of administrator approval.")
        # If the previous checks failed, try this case when “status” in row differs from “approved” or “decision” in row differs from “approve”.
        elif row["status"] != "approved" or row["decision"] != "approve":
            # Save 409 and “Access request is not approved for execution.” as failure.
            failure = (409, "Access request is not approved for execution.")
            # Run audit using connection.
            _audit(connection, request, user, operation="access.execute", outcome="denied", request_id=request_id, reason="permission_denied")
        # If the previous checks failed, try this case when “approver_user_id” in row equals “user_id_value” in user.
        elif row["approver_user_id"] == user["user_id_value"]:
            # Save 403 and “The approver cannot execute a request on their own behalf.” as failure.
            failure = (403, "The approver cannot execute a request on their own behalf.")
            # Run audit using connection.
            _audit(connection, request, user, operation="access.execute", outcome="denied", request_id=request_id, reason="self_approval")
        # Recheck the reviewer’s authority at the time the requester activates access. An old approval is
        # refused if the reviewer has since lost permission.
        elif not row["approver_still_authorized"]:
            # Run “UPDATE access_requests SET status = 'expired' WHERE request_id = %s”.
            connection.execute("UPDATE access_requests SET status = 'expired' WHERE request_id = %s", (request_id,))
            # Save 409 and “Approval authority changed; submit a new request.” as failure.
            failure = (409, "Approval authority changed; submit a new request.")
            # Run audit using connection.
            _audit(connection, request, user, operation="access.execute", outcome="denied", request_id=request_id, reason="permission_denied")
        # If the previous checks failed, try this case when “expired” in one result row from the result of running “SELECT %s <= now() AS expired” with “request_expires_at” in row.
        elif connection.execute("SELECT %s <= now() AS expired", (row["request_expires_at"],)).fetchone()["expired"]:
            # Run “UPDATE access_requests SET status = 'expired' WHERE request_id = %s”.
            connection.execute("UPDATE access_requests SET status = 'expired' WHERE request_id = %s", (request_id,))
            # Save 409 and “Access request has expired; submit a new request.” as failure.
            failure = (409, "Access request has expired; submit a new request.")
            # Run audit using connection.
            _audit(connection, request, user, operation="access.execute", outcome="denied", request_id=request_id, reason="request_expired")
        # If the previous checks failed, try this case when “expired” in one result row from the result of running “SELECT %s <= now() AS expired” with “approval_expires_at” in row.
        elif connection.execute("SELECT %s <= now() AS expired", (row["approval_expires_at"],)).fetchone()["expired"]:
            # Run “UPDATE access_requests SET status = 'expired' WHERE request_id = %s”.
            connection.execute("UPDATE access_requests SET status = 'expired' WHERE request_id = %s", (request_id,))
            # Save 409 and “Approval has expired; submit a new request.” as failure.
            failure = (409, "Approval has expired; submit a new request.")
            # Run audit using connection.
            _audit(connection, request, user, operation="access.execute", outcome="denied", request_id=request_id, reason="approval_expired")
        # If the previous checks failed, try this case when “action_key” in row differs from action key or “grant_duration_hours” in row differs from grant duration hours or the opposite of compare digest using “parameter_digest” in row, “reviewed_digest” in row on hmac or the opposite of compare digest using “parameter_digest” in row, digest using “requester_user_id” in row, “document_id” in row, “grant_duration_hours” in row on hmac.
        elif row["action_key"] != ACTION_KEY or row["grant_duration_hours"] != GRANT_DURATION_HOURS or not hmac.compare_digest(
            # Use “parameter_digest” in row in the operation started above.
            row["parameter_digest"], row["reviewed_digest"]
        # Use the opposite of compare digest using “parameter_digest” in row, digest using “requester_user_id” in row, “document_id” in row, “grant_duration_hours” in row on hmac in the operation started above.
        ) or not hmac.compare_digest(
            # Use “parameter_digest” in row in the operation started above.
            row["parameter_digest"], _digest(row["requester_user_id"], row["document_id"], row["grant_duration_hours"])
        ):
            # Save 409 and “Approved action failed integrity validation.” as failure.
            failure = (409, "Approved action failed integrity validation.")
            # Run audit using connection.
            _audit(connection, request, user, operation="access.execute", outcome="denied", request_id=request_id, reason="digest_mismatch")
        # Use this path when none of the preceding conditions matched.
        else:
            # Save one result row from the result of running a database read involving document role grants, user roles, roles, documents with “user_id_value” in user and “document_id” in row as doc.
            doc = connection.execute(
                # Read matching data from the document_role_grants table. The WHERE conditions decide which
                # rows qualify. The driver receives the values for the placeholders separately from the
                # query text.
                """SELECT d.document_id,
                      EXISTS (
                        SELECT 1 FROM document_role_grants AS drg
                        JOIN user_roles AS ur ON ur.role_id = drg.role_id
                        JOIN roles AS r ON r.role_id = ur.role_id AND r.is_active
                        WHERE drg.document_id = d.document_id AND ur.user_id = %s
                      ) AS already_authorized
                   FROM documents AS d WHERE d.document_id = %s
                     AND d.drive_import_owner_id IS NULL AND d.author_user_id IS NULL FOR KEY SHARE""",
                # Use “user_id_value” in user and “document_id” in row in the operation started above.
                (user["user_id_value"], row["document_id"]),
            ).fetchone()
            # Continue here if the check for doc fails.
            if not doc:
                # Save 404 and “Access request target is unavailable.” as failure.
                failure = (404, "Access request target is unavailable.")
                # Run audit using connection.
                _audit(connection, request, user, operation="access.execute", outcome="denied", request_id=request_id, reason="not_found_or_out_of_scope")
            # If the previous checks failed, try this case when “already_authorized” in doc.
            elif doc["already_authorized"]:
                # Save 409 and “You already have access to this document.” as failure.
                failure = (409, "You already have access to this document.")
                # Run audit using connection.
                _audit(connection, request, user, operation="access.execute", outcome="denied", request_id=request_id, reason="permission_denied")
            # Use this path when none of the preceding conditions matched.
            else:
                # Save “expires_at” in one result row from the result of running “SELECT now() + interval '8 hours' AS expires_at” as expiry.
                expiry = _grant_document_access(
                    connection, request_id, row["document_id"], user["user_id_value"],
                    row["approver_user_id"], user["user_id_value"],
                )
                _audit(connection, request, user, operation="access.execute", outcome="success", request_id=request_id)
    # Continue here if failure.
    if failure:
        # Stop this path by raising a web error response using status code set to item at position 0 in failure (counting from zero), detail set to item at position 1 in failure (counting from zero).
        raise HTTPException(status_code=failure[0], detail=failure[1])
    # Return a record with “request_id”, “status”, “document_id”, “access_expires_at” to the caller.
    return {
        # Put request ID as text in the “request_id” field.
        "request_id": str(request_id),
        # Put “executed” in the “status” field.
        "status": "executed",
        # Put “document_id” in row as text in the “document_id” field.
        "document_id": str(row["document_id"]),
        # Put expiry in the “access_expires_at” field.
        "access_expires_at": expiry,
    }
