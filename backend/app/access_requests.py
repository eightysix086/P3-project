"""Narrow temporary-document-access request and approval workflow."""

from __future__ import annotations

import hashlib
import hmac
import json
from typing import Annotated, Any, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Header, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, StringConstraints

from app.audit import append_retrieval_event
from app.auth import CurrentUser, require_csrf
from app.database import database_session
from app.policy import (
    ACCESS_REQUEST_CREATE,
    ACTION_APPROVAL_REVIEW,
    DOCUMENT_READ_ROLE,
    require_permission,
)


router = APIRouter(tags=["document access requests"])
ACTION_KEY = "grant_temporary_document_access"
GRANT_DURATION_HOURS = 8
REQUEST_LIFETIME_HOURS = 24
APPROVAL_LIFETIME_MINUTES = 10

Justification = Annotated[str, StringConstraints(strip_whitespace=True, min_length=10, max_length=1000)]


class AccessRequestBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: UUID
    justification: Justification


class DecisionBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["approve", "reject"]


def _correlation_id(request: Request) -> UUID:
    """Internal helper for the correlation id step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    correlation_id = getattr(request.state, "correlation_id", None)
    if not isinstance(correlation_id, UUID):
        raise HTTPException(status_code=503, detail="Request unavailable.")
    return correlation_id


def _digest(requester_id: UUID, document_id: UUID, duration_hours: int) -> str:
    """Internal helper for the digest step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    canonical = json.dumps(
        {
            "action": ACTION_KEY,
            "requester_user_id": str(requester_id),
            "document_id": str(document_id),
            "grant_duration_hours": duration_hours,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _audit(
    connection: Any,
    request: Request,
    user: dict[str, Any],
    *,
    operation: str,
    outcome: str,
    request_id: UUID,
    reason: str | None = None,
) -> None:
    """Internal helper for the audit step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    append_retrieval_event(
        connection,
        correlation_id=_correlation_id(request),
        actor_user_id=user["user_id_value"],
        operation_key=operation,
        outcome=outcome,
        result_count=1 if outcome == "success" else 0,
        target_type="access_request",
        target_id=request_id,
        reason_code=reason,
    )


def _permission_or_audit_denial(
    request: Request, user: dict[str, Any], permission: str, operation: str
) -> None:
    """Internal helper for the permission or audit denial step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    try:
        require_permission(user, permission)
    except HTTPException:
        try:
            with database_session() as connection:
                append_retrieval_event(
                    connection,
                    correlation_id=_correlation_id(request),
                    actor_user_id=user["user_id_value"],
                    operation_key=operation,
                    outcome="denied",
                    result_count=0,
                    reason_code="permission_denied",
                )
        except Exception as audit_error:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Request unavailable.",
            ) from audit_error
        raise


# Enforce the request-level CSRF boundary before changing state or using privileged data.
def _require_csrf_or_audit(
    request: Request, user: dict[str, Any], operation: str, supplied_token: str | None
) -> None:
    """Internal helper for the require csrf or audit step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    try:
        require_csrf(request, supplied_token)
    except HTTPException as error:
        if error.status_code == status.HTTP_403_FORBIDDEN:
            with database_session() as connection:
                append_retrieval_event(
                    connection,
                    correlation_id=_correlation_id(request),
                    actor_user_id=user["user_id_value"],
                    operation_key=operation,
                    outcome="denied",
                    result_count=0,
                    reason_code="permission_denied",
                )
        raise


def create_access_request_for_user(
    request: Request,
    user: dict[str, Any],
    document_id: UUID,
    justification: str,
) -> dict[str, Any]:
    """Handle the create access request for user operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    require_permission(user, ACCESS_REQUEST_CREATE)
    request_id = uuid4()
    parameter_digest = _digest(user["user_id_value"], document_id, GRANT_DURATION_HOURS)
    with database_session() as connection:
        # Use the server-side database here so authorization and response data follow the persisted state.
        connection.execute(
            """UPDATE access_requests AS ar SET status = 'expired'
               WHERE ar.requester_user_id = %s AND ar.document_id = %s
                 AND ar.status = 'pending' AND ar.expires_at <= now()""",
            (user["user_id_value"], document_id),
        )
        connection.execute(
            """UPDATE access_requests AS ar SET status = 'expired'
               FROM action_approvals AS aa
               WHERE aa.request_id = ar.request_id
                 AND ar.requester_user_id = %s AND ar.document_id = %s
                 AND ar.status = 'approved' AND aa.expires_at <= now()""",
            (user["user_id_value"], document_id),
        )
        inserted = connection.execute(
            """INSERT INTO access_requests (
                   request_id, requester_user_id, document_id, action_key,
                   justification, grant_duration_hours, parameter_digest,
                   status, correlation_id
               ) VALUES (%s, %s, %s, %s, %s, %s, %s, 'pending', %s)
               ON CONFLICT (requester_user_id, document_id)
                   WHERE status IN ('pending', 'approved')
               DO NOTHING
               RETURNING request_id, status, created_at, expires_at""",
            (
                request_id,
                user["user_id_value"],
                document_id,
                ACTION_KEY,
                justification,
                GRANT_DURATION_HOURS,
                parameter_digest,
                _correlation_id(request),
            ),
        ).fetchone()
        created = inserted is not None
        if inserted is None:
            inserted = connection.execute(
                """SELECT request_id, status, created_at, expires_at
                   FROM access_requests
                   WHERE requester_user_id = %s AND document_id = %s
                     AND status IN ('pending', 'approved')
                   ORDER BY created_at DESC LIMIT 1""",
                (user["user_id_value"], document_id),
            ).fetchone()
        if not inserted:
            raise HTTPException(status_code=503, detail="Request unavailable.")
        _audit(
            connection,
            request,
            user,
            operation="access.request",
            outcome="success",
            request_id=inserted["request_id"],
        )
    return {
        "request_id": str(inserted["request_id"]),
        "status": inserted["status"],
        "created": created,
        "created_at": inserted["created_at"],
        "expires_at": inserted["expires_at"],
        "grant_duration_hours": GRANT_DURATION_HOURS,
    }


@router.post("/access-requests", status_code=status.HTTP_201_CREATED)
def submit_access_request(
    payload: AccessRequestBody,
    request: Request,
    user: CurrentUser,
    # Enforce the request-level CSRF boundary before changing state or using privileged data.
    x_csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
) -> dict[str, Any]:
    """Handle the submit access request operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    _permission_or_audit_denial(request, user, ACCESS_REQUEST_CREATE, "access.request")
    _require_csrf_or_audit(request, user, "access.request", x_csrf_token)
    return create_access_request_for_user(
        request, user, payload.document_id, payload.justification
    )


@router.get("/access-requests")
def list_own_access_requests(request: Request, user: CurrentUser) -> dict[str, list[dict[str, Any]]]:
    """Handle the list own access requests operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    _permission_or_audit_denial(request, user, ACCESS_REQUEST_CREATE, "access.request")
    with database_session() as connection:
        # Use the server-side database here so authorization and response data follow the persisted state.
        rows = connection.execute(
            """SELECT ar.request_id, ar.document_id, ar.status, ar.created_at,
                      ar.expires_at, aa.expires_at AS approval_expires_at
               FROM access_requests AS ar
               LEFT JOIN action_approvals AS aa ON aa.request_id = ar.request_id
               WHERE ar.requester_user_id = %s
               ORDER BY ar.created_at DESC LIMIT 50""",
            (user["user_id_value"],),
        ).fetchall()
        append_retrieval_event(
            connection,
            correlation_id=_correlation_id(request),
            actor_user_id=user["user_id_value"],
            operation_key="access.request",
            outcome="success",
            result_count=len(rows),
        )
    return {
        "items": [
            {
                "request_id": str(row["request_id"]),
                "document_id": str(row["document_id"]),
                "status": row["status"],
                "created_at": row["created_at"],
                "expires_at": row["expires_at"],
                "approval_expires_at": row["approval_expires_at"],
            }
            for row in rows
        ]
    }


@router.get("/admin/approvals")
def list_pending_approvals(request: Request, user: CurrentUser) -> dict[str, list[dict[str, Any]]]:
    """Handle the list pending approvals operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    _permission_or_audit_denial(request, user, ACTION_APPROVAL_REVIEW, "approval.review")
    with database_session() as connection:
        # Use the server-side database here so authorization and response data follow the persisted state.
        rows = connection.execute(
            """SELECT ar.request_id, ar.requester_user_id, requester.identity_subject,
                      requester.display_name AS requester_name, ar.document_id,
                      d.title AS document_title, ar.action_key, ar.justification,
                      ar.grant_duration_hours, ar.created_at, ar.expires_at,
                      ar.parameter_digest
               FROM access_requests AS ar
               JOIN users AS requester ON requester.user_id = ar.requester_user_id
               LEFT JOIN documents AS d ON d.document_id = ar.document_id
               WHERE ar.status = 'pending' AND ar.expires_at > now()
               ORDER BY ar.created_at ASC LIMIT 50"""
        ).fetchall()
        append_retrieval_event(
            connection,
            correlation_id=_correlation_id(request),
            actor_user_id=user["user_id_value"],
            operation_key="approval.review",
            outcome="success",
            result_count=len(rows),
        )
    return {
        "items": [
            {
                "request_id": str(row["request_id"]),
                "requester_user_id": str(row["requester_user_id"]),
                "requester_identity": row["identity_subject"],
                "requester_name": row["requester_name"],
                "document_id": str(row["document_id"]),
                "document_title": row["document_title"],
                "action": row["action_key"],
                "justification": row["justification"],
                "grant_duration_hours": row["grant_duration_hours"],
                "created_at": row["created_at"],
                "expires_at": row["expires_at"],
            }
            for row in rows
        ]
    }


@router.post("/admin/approvals/{request_id}/decision")
def decide_access_request(
    request_id: UUID,
    payload: DecisionBody,
    request: Request,
    user: CurrentUser,
    # Enforce the request-level CSRF boundary before changing state or using privileged data.
    x_csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
) -> dict[str, Any]:
    """Handle the decide access request operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    _permission_or_audit_denial(request, user, ACTION_APPROVAL_REVIEW, "approval.review")
    _require_csrf_or_audit(request, user, "approval.review", x_csrf_token)
    if not isinstance(getattr(request.state, "correlation_id", None), UUID):
        raise HTTPException(status_code=503, detail="Request unavailable.")

    failure: tuple[int, str, str | None] | None = None
    approval_expiry = None
    with database_session() as connection:
        row = connection.execute(
            """SELECT request_id, requester_user_id, document_id, action_key,
                      grant_duration_hours, parameter_digest, status, expires_at
               FROM access_requests WHERE request_id = %s FOR UPDATE""",
            (request_id,),
        ).fetchone()
        if not row:
            _audit(
                connection,
                request,
                user,
                operation="approval.review",
                outcome="denied",
                request_id=request_id,
                reason="not_found_or_out_of_scope",
            )
            failure = (404, "Access request not found.", None)
        elif row["requester_user_id"] == user["user_id_value"]:
            _audit(connection, request, user, operation="approval.review", outcome="denied", request_id=request_id, reason="self_approval")
            failure = (403, "Requesters cannot approve their own requests.", "self_approval")
        elif row["status"] != "pending":
            _audit(connection, request, user, operation="approval.review", outcome="denied", request_id=request_id, reason="request_expired")
            failure = (409, "Access request is no longer pending.", "request_expired")
        elif connection.execute("SELECT %s <= now() AS expired", (row["expires_at"],)).fetchone()["expired"]:
            connection.execute("UPDATE access_requests SET status = 'expired' WHERE request_id = %s", (request_id,))
            _audit(connection, request, user, operation="approval.review", outcome="denied", request_id=request_id, reason="request_expired")
            failure = (409, "Access request has expired.", "request_expired")
        elif row["action_key"] != ACTION_KEY or row["grant_duration_hours"] != GRANT_DURATION_HOURS or not hmac.compare_digest(
            row["parameter_digest"], _digest(row["requester_user_id"], row["document_id"], row["grant_duration_hours"])
        ):
            _audit(connection, request, user, operation="approval.review", outcome="denied", request_id=request_id, reason="digest_mismatch")
            failure = (409, "Access request failed integrity validation.", "digest_mismatch")
        else:
            document_exists = connection.execute(
                "SELECT 1 FROM documents WHERE document_id = %s",
                (row["document_id"],),
            ).fetchone()
            if not document_exists:
                _audit(connection, request, user, operation="approval.review", outcome="denied", request_id=request_id, reason="not_found_or_out_of_scope")
                failure = (404, "Access request target is unavailable.", "not_found_or_out_of_scope")
            else:
                approval_id = uuid4()
                decision = payload.decision
                if decision == "approve":
                    approval_expiry = connection.execute(
                        "SELECT now() + interval '10 minutes' AS expires_at"
                    ).fetchone()["expires_at"]
                connection.execute(
                    """INSERT INTO action_approvals (
                           approval_id, request_id, approver_user_id, decision,
                           reviewed_digest, expires_at
                       ) VALUES (%s, %s, %s, %s, %s, %s)""",
                    (approval_id, request_id, user["user_id_value"], decision, row["parameter_digest"], approval_expiry),
                )
                connection.execute(
                    "UPDATE access_requests SET status = %s WHERE request_id = %s",
                    ("approved" if decision == "approve" else "rejected", request_id),
                )
                _audit(connection, request, user, operation="approval.review", outcome="success", request_id=request_id)
    if failure:
        raise HTTPException(status_code=failure[0], detail=failure[1])
    return {
        "request_id": str(request_id),
        "status": "approved" if payload.decision == "approve" else "rejected",
        "approval_expires_at": approval_expiry,
    }


@router.post("/access-requests/{request_id}/execute")
def execute_approved_access_request(
    request_id: UUID,
    request: Request,
    user: CurrentUser,
    # Enforce the request-level CSRF boundary before changing state or using privileged data.
    x_csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
) -> dict[str, Any]:
    """Handle the execute approved access request operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    _permission_or_audit_denial(request, user, ACCESS_REQUEST_CREATE, "access.execute")
    require_permission(user, DOCUMENT_READ_ROLE)
    _require_csrf_or_audit(request, user, "access.execute", x_csrf_token)
    failure: tuple[int, str] | None = None
    expiry = None
    with database_session() as connection:
        row = connection.execute(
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
            (ACTION_APPROVAL_REVIEW, request_id),
        ).fetchone()
        if not row or row["requester_user_id"] != user["user_id_value"]:
            _audit(
                connection,
                request,
                user,
                operation="access.execute",
                outcome="denied",
                request_id=request_id,
                reason="not_found_or_out_of_scope",
            )
            failure = (404, "Access request not found.")
        elif row["status"] != "approved" or row["decision"] != "approve":
            failure = (409, "Access request is not approved for execution.")
            _audit(connection, request, user, operation="access.execute", outcome="denied", request_id=request_id, reason="permission_denied")
        elif row["approver_user_id"] == user["user_id_value"]:
            failure = (403, "The approver cannot execute a request on their own behalf.")
            _audit(connection, request, user, operation="access.execute", outcome="denied", request_id=request_id, reason="self_approval")
        elif not row["approver_still_authorized"]:
            connection.execute("UPDATE access_requests SET status = 'expired' WHERE request_id = %s", (request_id,))
            failure = (409, "Approval authority changed; submit a new request.")
            _audit(connection, request, user, operation="access.execute", outcome="denied", request_id=request_id, reason="permission_denied")
        elif connection.execute("SELECT %s <= now() AS expired", (row["request_expires_at"],)).fetchone()["expired"]:
            connection.execute("UPDATE access_requests SET status = 'expired' WHERE request_id = %s", (request_id,))
            failure = (409, "Access request has expired; submit a new request.")
            _audit(connection, request, user, operation="access.execute", outcome="denied", request_id=request_id, reason="request_expired")
        elif connection.execute("SELECT %s <= now() AS expired", (row["approval_expires_at"],)).fetchone()["expired"]:
            connection.execute("UPDATE access_requests SET status = 'expired' WHERE request_id = %s", (request_id,))
            failure = (409, "Approval has expired; submit a new request.")
            _audit(connection, request, user, operation="access.execute", outcome="denied", request_id=request_id, reason="approval_expired")
        elif row["action_key"] != ACTION_KEY or row["grant_duration_hours"] != GRANT_DURATION_HOURS or not hmac.compare_digest(
            row["parameter_digest"], row["reviewed_digest"]
        ) or not hmac.compare_digest(
            row["parameter_digest"], _digest(row["requester_user_id"], row["document_id"], row["grant_duration_hours"])
        ):
            failure = (409, "Approved action failed integrity validation.")
            _audit(connection, request, user, operation="access.execute", outcome="denied", request_id=request_id, reason="digest_mismatch")
        else:
            doc = connection.execute(
                """SELECT d.document_id,
                      EXISTS (
                        SELECT 1 FROM document_role_grants AS drg
                        JOIN user_roles AS ur ON ur.role_id = drg.role_id
                        JOIN roles AS r ON r.role_id = ur.role_id AND r.is_active
                        WHERE drg.document_id = d.document_id AND ur.user_id = %s
                      ) AS already_authorized
                   FROM documents AS d WHERE d.document_id = %s FOR KEY SHARE""",
                (user["user_id_value"], row["document_id"]),
            ).fetchone()
            if not doc:
                failure = (404, "Access request target is unavailable.")
                _audit(connection, request, user, operation="access.execute", outcome="denied", request_id=request_id, reason="not_found_or_out_of_scope")
            elif doc["already_authorized"]:
                failure = (409, "You already have access to this document.")
                _audit(connection, request, user, operation="access.execute", outcome="denied", request_id=request_id, reason="permission_denied")
            else:
                expiry = connection.execute(
                    "SELECT now() + interval '8 hours' AS expires_at"
                ).fetchone()["expires_at"]
                connection.execute(
                    """INSERT INTO document_user_grants (
                           grant_id, document_id, user_id, source_request_id,
                           granted_by_user_id, expires_at
                       ) VALUES (%s, %s, %s, %s, %s, %s)""",
                    (uuid4(), row["document_id"], user["user_id_value"], request_id, row["approver_user_id"], expiry),
                )
                connection.execute(
                    """INSERT INTO action_executions (
                           execution_id, request_id, executor_user_id, approver_user_id
                       ) VALUES (%s, %s, %s, %s)""",
                    (uuid4(), request_id, user["user_id_value"], row["approver_user_id"]),
                )
                connection.execute("UPDATE access_requests SET status = 'executed' WHERE request_id = %s", (request_id,))
                _audit(connection, request, user, operation="access.execute", outcome="success", request_id=request_id)
    if failure:
        raise HTTPException(status_code=failure[0], detail=failure[1])
    return {
        "request_id": str(request_id),
        "status": "executed",
        "document_id": str(row["document_id"]),
        "access_expires_at": expiry,
    }
