"""Administrator-only management of synthetic demo accounts."""

import secrets
from typing import Annotated, Any, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Header, HTTPException, Request, status
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, StringConstraints

from app.auth import CurrentUser, password_hasher, require_csrf
from app.database import database_session
from app.policy import (
    ALLOWED_ROLE_KEYS,
    DEMO_ACCOUNTS_ASSIGN_ROLE,
    DEMO_ACCOUNTS_CREATE,
    DEMO_ACCOUNTS_READ,
    DEMO_ACCOUNTS_SET_ACTIVE,
    require_permission,
)


router = APIRouter(prefix="/admin/accounts", tags=["synthetic account management"])

RoleKey = Literal["employee", "support", "administrator", "human_approver"]
DemoIdentity = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=6,
        max_length=53,
        pattern=r"^[a-z0-9][a-z0-9._-]{0,47}\.demo$",
    ),
]
class DemoAccountCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    identity_subject: DemoIdentity
    role: RoleKey


class RoleAssignment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: RoleKey


class ActiveState(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_active: bool


def _account_query(connection: Any, user_id: UUID) -> dict[str, Any] | None:
    # Use the server-side database here so authorization and response data follow the persisted state.
    """Internal helper for the account query step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    return connection.execute(
        """
        SELECT u.user_id, u.identity_subject, u.display_name, u.is_active,
               COALESCE(
                   array_agg(DISTINCT r.role_key ORDER BY r.role_key)
                       FILTER (WHERE r.role_key IS NOT NULL),
                   ARRAY[]::text[]
               ) AS roles
        FROM users AS u
        LEFT JOIN user_roles AS ur ON ur.user_id = u.user_id
        LEFT JOIN roles AS r ON r.role_id = ur.role_id AND r.is_active
        WHERE u.user_id = %s AND u.is_synthetic
        GROUP BY u.user_id
        """,
        (user_id,),
    ).fetchone()


def _account_response(row: dict[str, Any]) -> dict[str, Any]:
    """Internal helper for the account response step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    return {
        "user_id": str(row["user_id"]),
        "identity_subject": row["identity_subject"],
        "display_name": row["display_name"],
        "roles": list(row["roles"]),
        "is_active": row["is_active"],
    }


def _role_id(connection: Any, role_key: str) -> UUID:
    """Internal helper for the role id step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    if role_key not in ALLOWED_ROLE_KEYS:
        raise HTTPException(status_code=422, detail="Invalid role.")
    # Use the server-side database here so authorization and response data follow the persisted state.
    row = connection.execute(
        "SELECT role_id FROM roles WHERE role_key = %s AND is_active",
        (role_key,),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=409, detail="The requested role is unavailable.")
    return row["role_id"]


def _audit(
    connection: Any,
    *,
    actor_id: UUID,
    target_id: UUID,
    action: str,
    details: dict[str, Any],
) -> None:
    # Use the server-side database here so authorization and response data follow the persisted state.
    """Internal helper for the audit step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    connection.execute(
        """
        INSERT INTO demo_account_audit_events (
            event_id, actor_user_id, target_user_id, action_key, event_details
        ) VALUES (%s, %s, %s, %s, %s)
        """,
        (uuid4(), actor_id, target_id, action, Jsonb(details)),
    )


@router.get("")
def list_demo_accounts(user: CurrentUser) -> dict[str, list[dict[str, Any]]]:
    """Handle the list demo accounts operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    require_permission(user, DEMO_ACCOUNTS_READ)
    with database_session() as connection:
        # Use the server-side database here so authorization and response data follow the persisted state.
        rows = connection.execute(
            """
            SELECT u.user_id, u.identity_subject, u.display_name, u.is_active,
                   COALESCE(
                       array_agg(DISTINCT r.role_key ORDER BY r.role_key)
                           FILTER (WHERE r.role_key IS NOT NULL),
                       ARRAY[]::text[]
                   ) AS roles
            FROM users AS u
            LEFT JOIN user_roles AS ur ON ur.user_id = u.user_id
            LEFT JOIN roles AS r ON r.role_id = ur.role_id AND r.is_active
            WHERE u.is_synthetic
            GROUP BY u.user_id
            ORDER BY u.identity_subject
            """
        ).fetchall()
    return {"items": [_account_response(row) for row in rows]}


@router.post("", status_code=status.HTTP_201_CREATED)
def create_demo_account(
    payload: DemoAccountCreate,
    request: Request,
    user: CurrentUser,
    # Enforce the request-level CSRF boundary before changing state or using privileged data.
    x_csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
) -> dict[str, Any]:
    """Handle the create demo account operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    require_permission(user, DEMO_ACCOUNTS_CREATE)
    require_csrf(request, x_csrf_token)
    new_user_id = uuid4()
    generated_password = secrets.token_urlsafe(24)
    display_name = f"Synthetic Demo {payload.identity_subject}"
    email = f"{payload.identity_subject}@example.test"

    with database_session() as connection:
        role_id = _role_id(connection, payload.role)
        row = connection.execute(
            """
            INSERT INTO users (
                user_id, identity_subject, display_name, email, password_hash,
                is_active, is_synthetic
            ) VALUES (%s, %s, %s, %s, %s, TRUE, TRUE)
            ON CONFLICT (identity_subject) DO NOTHING
            RETURNING user_id, identity_subject, display_name, is_active
            """,
            (
                new_user_id,
                payload.identity_subject,
                display_name,
                email,
                password_hasher.hash(generated_password),
            ),
        ).fetchone()
        if not row:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with that name already exists.",
            )
        connection.execute(
            """
            INSERT INTO user_roles (user_id, role_id, assigned_by_user_id)
            VALUES (%s, %s, %s)
            """,
            (new_user_id, role_id, user["user_id_value"]),
        )
        account = _account_query(connection, new_user_id)
        _audit(
            connection,
            actor_id=user["user_id_value"],
            target_id=new_user_id,
            action="demo_account.created",
            details={"roles": [payload.role]},
        )

    return {
        "account": _account_response(account),
        "temporary_password": generated_password,
        "password_note": "This password is shown once. Store it locally; it cannot be recovered later.",
    }


@router.put("/{user_id}/role")
def assign_role(
    user_id: UUID,
    payload: RoleAssignment,
    request: Request,
    user: CurrentUser,
    # Enforce the request-level CSRF boundary before changing state or using privileged data.
    x_csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
) -> dict[str, Any]:
    """Handle the assign role operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    require_permission(user, DEMO_ACCOUNTS_ASSIGN_ROLE)
    require_csrf(request, x_csrf_token)
    if user_id == user["user_id_value"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrators cannot change their own role.",
        )

    with database_session() as connection:
        target = connection.execute(
            """
            SELECT user_id
            FROM users
            WHERE user_id = %s AND is_synthetic
            FOR UPDATE
            """,
            (user_id,),
        ).fetchone()
        if not target:
            raise HTTPException(status_code=404, detail="Synthetic account not found.")
        next_role_id = _role_id(connection, payload.role)
        old_role_rows = connection.execute(
            """
            SELECT r.role_key
            FROM user_roles AS ur
            JOIN roles AS r ON r.role_id = ur.role_id
            WHERE ur.user_id = %s AND r.is_active
            ORDER BY r.role_key
            """,
            (user_id,),
        ).fetchall()
        old_roles = [row["role_key"] for row in old_role_rows]
        if old_roles != [payload.role]:
            connection.execute("DELETE FROM user_roles WHERE user_id = %s", (user_id,))
            connection.execute(
                """
                INSERT INTO user_roles (user_id, role_id, assigned_by_user_id)
                VALUES (%s, %s, %s)
                """,
                (user_id, next_role_id, user["user_id_value"]),
            )
            _audit(
                connection,
                actor_id=user["user_id_value"],
                target_id=user_id,
                action="demo_account.roles_changed",
                details={"previous_roles": old_roles, "new_roles": [payload.role]},
            )
        account = _account_query(connection, user_id)
    return {"account": _account_response(account)}


@router.patch("/{user_id}/active")
def set_demo_account_active(
    user_id: UUID,
    payload: ActiveState,
    request: Request,
    user: CurrentUser,
    # Enforce the request-level CSRF boundary before changing state or using privileged data.
    x_csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
) -> dict[str, Any]:
    """Handle the set demo account active operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    require_permission(user, DEMO_ACCOUNTS_SET_ACTIVE)
    require_csrf(request, x_csrf_token)
    if user_id == user["user_id_value"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrators cannot change their own active status.",
        )

    with database_session() as connection:
        target = connection.execute(
            """
            SELECT user_id, is_active
            FROM users
            WHERE user_id = %s AND is_synthetic
            FOR UPDATE
            """,
            (user_id,),
        ).fetchone()
        if not target:
            raise HTTPException(status_code=404, detail="Synthetic account not found.")
        if target["is_active"] != payload.is_active:
            connection.execute(
                "UPDATE users SET is_active = %s, updated_at = now() WHERE user_id = %s",
                (payload.is_active, user_id),
            )
            action = (
                "demo_account.activated"
                if payload.is_active
                else "demo_account.deactivated"
            )
            _audit(
                connection,
                actor_id=user["user_id_value"],
                target_id=user_id,
                action=action,
                details={"is_active": payload.is_active},
            )
        account = _account_query(connection, user_id)
    return {"account": _account_response(account)}
