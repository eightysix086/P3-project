"""Local synthetic-user authentication and current-user dependencies."""

import secrets
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from pydantic import BaseModel, ConfigDict, StringConstraints
from pwdlib import PasswordHash

from app.database import database_session
from app.audit import append_retrieval_event
from app.policy import ALLOWED_ROLE_KEYS


router = APIRouter(prefix="/auth", tags=["authentication"])
password_hasher = PasswordHash.recommended()
_dummy_password_hash = password_hasher.hash(secrets.token_urlsafe(32))

IdentitySubject = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)
]
PasswordInput = Annotated[str, StringConstraints(min_length=1, max_length=1024)]


class LoginInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    identity_subject: IdentitySubject
    password: PasswordInput


def _user_query(connection: Any, user_id: UUID) -> dict[str, Any] | None:
    # Use the server-side database here so authorization and response data follow the persisted state.
    """Internal helper for the user query step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    row = connection.execute(
        """
        SELECT u.user_id, u.identity_subject, u.display_name, u.email, u.is_active,
               COALESCE(
                   array_agg(DISTINCT r.role_key ORDER BY r.role_key)
                       FILTER (WHERE r.role_key IS NOT NULL),
                   ARRAY[]::text[]
               ) AS roles,
               COALESCE(
                   array_agg(DISTINCT p.permission_key ORDER BY p.permission_key)
                       FILTER (WHERE p.permission_key IS NOT NULL),
                   ARRAY[]::text[]
               ) AS permissions
        FROM users AS u
        LEFT JOIN user_roles AS ur ON ur.user_id = u.user_id
        LEFT JOIN roles AS r ON r.role_id = ur.role_id AND r.is_active
        LEFT JOIN role_permissions AS rp ON rp.role_id = r.role_id
        LEFT JOIN permissions AS p ON p.permission_id = rp.permission_id
        WHERE u.user_id = %s
        GROUP BY u.user_id
        """,
        (user_id,),
    ).fetchone()
    return row


def _public_user(row: dict[str, Any]) -> dict[str, Any]:
    """Internal helper for the public user step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    return {
        "user_id": str(row["user_id"]),
        "identity_subject": row["identity_subject"],
        "display_name": row["display_name"],
        "email": row["email"],
        "roles": list(row["roles"]),
        "permissions": list(row["permissions"]),
    }


# Enforce the request-level CSRF boundary before changing state or using privileged data.
def csrf_token_for(request: Request) -> str:
    """Handle the csrf token for operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    token = request.session.get("csrf_token")
    if not isinstance(token, str) or len(token) < 32:
        token = secrets.token_urlsafe(32)
        request.session["csrf_token"] = token
    return token


# Enforce the request-level CSRF boundary before changing state or using privileged data.
def require_csrf(request: Request, supplied_token: str | None) -> None:
    """Handle the require csrf operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    expected_token = request.session.get("csrf_token")
    if (
        not isinstance(expected_token, str)
        or not isinstance(supplied_token, str)
        or not secrets.compare_digest(expected_token, supplied_token)
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF validation failed.",
        )


@router.get("/csrf")
# Enforce the request-level CSRF boundary before changing state or using privileged data.
def csrf_token(request: Request) -> dict[str, str]:
    """Create or return the CSRF token needed by same-origin form requests."""
    return {"csrf_token": csrf_token_for(request)}


@router.post("/login")
def login(
    payload: LoginInput,
    request: Request,
    # Enforce the request-level CSRF boundary before changing state or using privileged data.
    x_csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
) -> dict[str, Any]:
    """Handle the login operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    require_csrf(request, x_csrf_token)
    with database_session() as connection:
        row = connection.execute(
            """
            SELECT user_id, identity_subject, display_name, email, is_active,
                   password_hash
            FROM users
            WHERE identity_subject = %s
            """,
            (payload.identity_subject,),
        ).fetchone()

        stored_hash = row["password_hash"] if row else _dummy_password_hash
        try:
            password_matches = password_hasher.verify(payload.password, stored_hash)
        except Exception:
            password_matches = False
        if not row or not row["is_active"] or not password_matches:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid identity or password.",
            )

        user = _user_query(connection, row["user_id"])
        roles = set(user["roles"]) if user else set()
        if not roles or not roles.issubset(ALLOWED_ROLE_KEYS):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Account role is unavailable.",
            )
        correlation_id = getattr(request.state, "correlation_id", None)
        if not isinstance(correlation_id, UUID):
            raise HTTPException(status_code=503, detail="Authentication is temporarily unavailable.")
        append_retrieval_event(
            connection,
            correlation_id=correlation_id,
            actor_user_id=row["user_id"],
            operation_key="authentication.login",
            outcome="success",
            result_count=1,
            target_type="user",
            target_id=row["user_id"],
        )

    # Replace the anonymous CSRF state on login; roles are always reloaded from
    # PostgreSQL and are never stored in the signed browser cookie.
    request.session.clear()
    request.session["user_id"] = str(row["user_id"])
    token = csrf_token_for(request)
    return {"user": _public_user(user), "csrf_token": token}


def get_current_user(request: Request) -> dict[str, Any]:
    """Resolve the signed session's user ID and current roles from PostgreSQL."""
    raw_user_id = request.session.get("user_id")
    try:
        user_id = UUID(raw_user_id) if isinstance(raw_user_id, str) else None
    except ValueError:
        user_id = None
    if user_id is None:
        request.session.clear()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )

    with database_session() as connection:
        row = _user_query(connection, user_id)
    roles = set(row["roles"]) if row else set()
    if not row or not row["is_active"] or not roles:
        request.session.clear()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )
    if not roles.issubset(ALLOWED_ROLE_KEYS):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account role is unavailable.",
        )
    return {**_public_user(row), "user_id_value": row["user_id"]}


CurrentUser = Annotated[dict[str, Any], Depends(get_current_user)]


@router.get("/me")
def current_user(user: CurrentUser, request: Request) -> dict[str, Any]:
    # Enforce the request-level CSRF boundary before changing state or using privileged data.
    """Handle the current user operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    return {"user": _public_user(user), "csrf_token": csrf_token_for(request)}


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: Request,
    user: CurrentUser,
    # Enforce the request-level CSRF boundary before changing state or using privileged data.
    x_csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
) -> Response:
    """Handle the logout operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    require_csrf(request, x_csrf_token)
    correlation_id = getattr(request.state, "correlation_id", None)
    if not isinstance(correlation_id, UUID):
        raise HTTPException(status_code=503, detail="Authentication is temporarily unavailable.")
    with database_session() as connection:
        append_retrieval_event(
            connection,
            correlation_id=correlation_id,
            actor_user_id=user["user_id_value"],
            operation_key="authentication.logout",
            outcome="success",
            result_count=1,
            target_type="user",
            target_id=user["user_id_value"],
        )
    request.session.clear()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
