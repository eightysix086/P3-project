# These endpoints manage synthetic demo accounts and roles. An account’s role links control the permissions
# that the sign-in code loads for it. Changing a role or marking an account inactive affects access because
# the backend checks account state again on protected requests.

"""Administrator-only management of synthetic demo accounts."""

# Bring in secrets for creating unpredictable values.
import secrets
# Bring in annotated, any, literal for describing what kind of values the code expects.
from typing import Annotated, Any, Literal
# Bring in uuid, a random unique ID for working with unique IDs.
from uuid import UUID, uuid4

# Bring in API router, header, HTTP exception, request, status for receiving web requests and sending responses.
from fastapi import APIRouter, Header, HTTPException, Request, status
# Bring in jsonb for communicating with PostgreSQL.
from psycopg.types.json import Jsonb
# Bring in base model, config dict, string constraints for checking the shape of incoming data.
from pydantic import BaseModel, ConfigDict, StringConstraints

# Use current user, password hasher, require CSRF from the project’s auth file.
from app.auth import CurrentUser, password_hasher, require_csrf
# Use database session from the project’s database file.
from app.database import database_session
# Use the listed helpers from the project’s policy file.
from app.policy import (
    # Bring in allowed role keys.
    ALLOWED_ROLE_KEYS,
    # Bring in demo accounts assign role.
    DEMO_ACCOUNTS_ASSIGN_ROLE,
    # Bring in demo accounts create.
    DEMO_ACCOUNTS_CREATE,
    # Bring in demo accounts read.
    DEMO_ACCOUNTS_READ,
    # Bring in demo accounts set active.
    DEMO_ACCOUNTS_SET_ACTIVE,
    # Bring in require permission.
    require_permission,
)


# Save a group of web endpoints using prefix set to “/admin/accounts”, tags set to “synthetic account management” as router.
router = APIRouter(prefix="/admin/accounts", tags=["synthetic account management"])

# Save a group of 4 items in literal as role key.
RoleKey = Literal["employee", "support", "administrator", "human_approver"]
# Save str and string constraints in annotated as demo identity.
DemoIdentity = Annotated[
    # Use str and string constraints in the operation started above.
    str,
    # Use string constraints in the operation started above.
    StringConstraints(
        # Give this call yes for strip whitespace.
        strip_whitespace=True,
        # Give this call 6 for min length.
        min_length=6,
        # Give this call 53 for max length.
        max_length=53,
        # Give this call “^[a-z0-9][a-z0-9._-]{0,47}\.demo$” for pattern.
        pattern=r"^[a-z0-9][a-z0-9._-]{0,47}\.demo$",
    ),
]
# Describe the fields FastAPI checks or returns for demo account create.
class DemoAccountCreate(BaseModel):
    # Reject fields outside this model’s declared inputs. That makes mistakes visible and prevents the API
    # from silently accepting fields the caller should have no control over.
    model_config = ConfigDict(extra="forbid")

    # Expect identity subject to be demo identity.
    identity_subject: DemoIdentity
    # Expect role to be role key.
    role: RoleKey


# Describe the fields FastAPI checks or returns for role assignment.
class RoleAssignment(BaseModel):
    # Reject fields outside this model’s declared inputs. That makes mistakes visible and prevents the API
    # from silently accepting fields the caller should have no control over.
    model_config = ConfigDict(extra="forbid")

    # Expect role to be role key.
    role: RoleKey


# Describe the fields FastAPI checks or returns for active state.
class ActiveState(BaseModel):
    # Reject fields outside this model’s declared inputs. That makes mistakes visible and prevents the API
    # from silently accepting fields the caller should have no control over.
    model_config = ConfigDict(extra="forbid")

    # Expect is active to be bool.
    is_active: bool


# Internal helper for the account query step.
def _account_query(connection: Any, user_id: UUID) -> dict[str, Any] | None:
    """Internal helper for the account query step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    # Return one result row from the result of running a database read involving users, user roles, roles with user ID to the caller.
    return connection.execute(
        # Read matching data from the users table. The WHERE conditions decide which rows qualify. The
        # driver receives the values for the placeholders separately from the query text.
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
        # Use user ID in the operation started above.
        (user_id,),
    ).fetchone()


# Internal helper for the account response step.
def _account_response(row: dict[str, Any]) -> dict[str, Any]:
    """Internal helper for the account response step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    # Return a record with “user_id”, “identity_subject”, “display_name”, “roles” and more fields to the caller.
    return {
        # Put “user_id” in row as text in the “user_id” field.
        "user_id": str(row["user_id"]),
        # Put “identity_subject” in row in the “identity_subject” field.
        "identity_subject": row["identity_subject"],
        # Put “display_name” in row in the “display_name” field.
        "display_name": row["display_name"],
        # Put a list made from “roles” in row in the “roles” field.
        "roles": list(row["roles"]),
        # Put “is_active” in row in the “is_active” field.
        "is_active": row["is_active"],
    }


# Internal helper for the role id step.
def _role_id(connection: Any, role_key: str) -> UUID:
    """Internal helper for the role id step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    # Continue here if role key is missing from allowed role keys.
    if role_key not in ALLOWED_ROLE_KEYS:
        # Stop this path by raising a web error response using status code set to 422, detail set to “Invalid role.”.
        raise HTTPException(status_code=422, detail="Invalid role.")
    # Save one result row from the result of running “SELECT role_id FROM roles WHERE role_key = %s AND is_active” with role key as row.
    row = connection.execute(
        # Read matching data from the roles table. The WHERE conditions decide which rows qualify. The
        # driver receives the values for the placeholders separately from the query text.
        "SELECT role_id FROM roles WHERE role_key = %s AND is_active",
        # Use role key in the operation started above.
        (role_key,),
    ).fetchone()
    # Continue here if the check for row fails.
    if not row:
        # Stop this path by raising a web error response using status code set to 409, detail set to “The requested role is unavailable.”.
        raise HTTPException(status_code=409, detail="The requested role is unavailable.")
    # Return “role_id” in row to the caller.
    return row["role_id"]


# Internal helper for the audit step.
def _audit(
    # Reuse the open database connection from the caller. This allows the query here to participate in the
    # caller’s transaction.
    connection: Any,
    *,
    # Accept actor ID as uuid.
    actor_id: UUID,
    # Accept target ID as uuid.
    target_id: UUID,
    # Accept action as str.
    action: str,
    # Accept details as str and any in dict.
    details: dict[str, Any],
# Use no value in the operation started above.
) -> None:
    """Internal helper for the audit step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    # Run a database insert involving demo account audit events.
    connection.execute(
        # Add a row to the demo_account_audit_events table. The driver receives the values for the
        # placeholders separately from the query text.
        """
        INSERT INTO demo_account_audit_events (
            event_id, actor_user_id, target_user_id, action_key, event_details
        ) VALUES (%s, %s, %s, %s, %s)
        """,
        # Use a group of 5 items in the operation started above.
        (uuid4(), actor_id, target_id, action, Jsonb(details)),
    )


# Connect GET /admin/accounts to the handler below. GET is the HTTP method the browser uses here to
# retrieve information or open a view.
@router.get("")
# Handle the list demo accounts operation exposed by this module.
def list_demo_accounts(user: CurrentUser) -> dict[str, list[dict[str, Any]]]:
    """Handle the list demo accounts operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    # Require permission using user.
    require_permission(user, DEMO_ACCOUNTS_READ)
    # Open a transaction for the database steps indented below. Related changes are committed together when
    # the block finishes successfully, and an exception leaving the block rolls those changes back.
    with database_session() as connection:
        # Save all result rows from the result of running a database read involving users, user roles, roles as rows.
        rows = connection.execute(
            # Read matching data from the users table. The WHERE conditions decide which rows qualify.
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
    # Return a record with “items” to the caller.
    return {"items": [_account_response(row) for row in rows]}


# Connect POST /admin/accounts to the handler below. POST is the HTTP method the client uses here to submit
# information or request an action.
@router.post("", status_code=status.HTTP_201_CREATED)
# Handle the create demo account operation exposed by this module.
def create_demo_account(
    # Receive the data sent by the form or browser code. FastAPI checks this body against DemoAccountCreate
    # before the handler uses its fields.
    payload: DemoAccountCreate,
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
    """Handle the create demo account operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    # Require permission using user.
    require_permission(user, DEMO_ACCOUNTS_CREATE)
    # Compare the form’s X-CSRF-Token header with the token in this browser session. Stop before changing
    # data if the header is missing or does not match.
    require_csrf(request, x_csrf_token)
    # Save a random unique ID as new user ID.
    new_user_id = uuid4()
    # Save token urlsafe using 24 on secrets as generated password.
    generated_password = secrets.token_urlsafe(24)
    # Save text combining “Synthetic Demo” with identity subject from payload as display name.
    display_name = f"Synthetic Demo {payload.identity_subject}"
    # Save text combining “@example.test” with identity subject from payload as email.
    email = f"{payload.identity_subject}@example.test"

    # Open a transaction for the database steps indented below. Related changes are committed together when
    # the block finishes successfully, and an exception leaving the block rolls those changes back.
    with database_session() as connection:
        # Save role ID using connection, role from payload as role ID.
        role_id = _role_id(connection, payload.role)
        # Save one result row from the result of running a database insert involving users with a group of 5 items as row.
        row = connection.execute(
            # Add a row to the users table. Apply the stated update if the insert hits an existing key.
            # Return fields from the affected row so the caller can tell whether a change happened. The
            # driver receives the values for the placeholders separately from the query text.
            """
            INSERT INTO users (
                user_id, identity_subject, display_name, email, password_hash,
                is_active, is_synthetic
            ) VALUES (%s, %s, %s, %s, %s, TRUE, TRUE)
            ON CONFLICT (identity_subject) DO NOTHING
            RETURNING user_id, identity_subject, display_name, is_active
            """,
            # Use a group of 5 items in the operation started above.
            (
                # Use new user ID in the operation started above.
                new_user_id,
                # Use identity subject from payload in the operation started above.
                payload.identity_subject,
                # Use display name in the operation started above.
                display_name,
                # Use email in the operation started above.
                email,
                # Use hash using generated password on password hasher in the operation started above.
                password_hasher.hash(generated_password),
            ),
        ).fetchone()
        # Continue here if the check for row fails.
        if not row:
            # Stop this path by raising a web error response using status code set to HTTP 409 conflict from status, detail set to “An account with that name already exists.”.
            raise HTTPException(
                # Give this call HTTP 409 conflict from status for status code.
                status_code=status.HTTP_409_CONFLICT,
                # Give this call “An account with that name already exists.” for detail.
                detail="An account with that name already exists.",
            )
        # Run a database insert involving user roles.
        connection.execute(
            # Add a row to the user_roles table. The driver receives the values for the placeholders
            # separately from the query text.
            """
            INSERT INTO user_roles (user_id, role_id, assigned_by_user_id)
            VALUES (%s, %s, %s)
            """,
            # Use new user ID and role ID and “user_id_value” in user in the operation started above.
            (new_user_id, role_id, user["user_id_value"]),
        )
        # Save account query using connection, new user ID as account.
        account = _account_query(connection, new_user_id)
        # Run audit.
        _audit(
            # Use connection in the operation started above.
            connection,
            # Give this call “user_id_value” in user for actor ID.
            actor_id=user["user_id_value"],
            # Give this call new user ID for target ID.
            target_id=new_user_id,
            # Give this call “demo_account.created” for action.
            action="demo_account.created",
            # Give this call a record with “roles” for details.
            details={"roles": [payload.role]},
        )

    # Return a record with “account”, “temporary_password”, “password_note” to the caller.
    return {
        # Put account response using account in the “account” field.
        "account": _account_response(account),
        # Put generated password in the “temporary_password” field.
        "temporary_password": generated_password,
        # Put “This password is shown once. Store it locally; it cannot be recovere…” in the “password_note” field.
        "password_note": "This password is shown once. Store it locally; it cannot be recovered later.",
    }


# Connect PUT /admin/accounts/{user_id}/role to the handler below. PUT is the HTTP method the client uses
# here to send the desired state of a record. A name in braces is a value taken from that part of the URL
# and passed to the function.
@router.put("/{user_id}/role")
# Handle the assign role operation exposed by this module.
def assign_role(
    # Accept user ID as uuid.
    user_id: UUID,
    # Receive the data sent by the form or browser code. FastAPI checks this body against RoleAssignment
    # before the handler uses its fields.
    payload: RoleAssignment,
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
    """Handle the assign role operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    # Require permission using user.
    require_permission(user, DEMO_ACCOUNTS_ASSIGN_ROLE)
    # Compare the form’s X-CSRF-Token header with the token in this browser session. Stop before changing
    # data if the header is missing or does not match.
    require_csrf(request, x_csrf_token)
    # Continue here if user ID equals “user_id_value” in user.
    if user_id == user["user_id_value"]:
        # Stop this path by raising a web error response using status code set to HTTP 403 forbidden from status, detail set to “Administrators cannot change their own role.”.
        raise HTTPException(
            # Return HTTP 403 to indicate that a security or permission rule blocked the requested action.
            status_code=status.HTTP_403_FORBIDDEN,
            # Give this call “Administrators cannot change their own role.” for detail.
            detail="Administrators cannot change their own role.",
        )

    # Open a transaction for the database steps indented below. Related changes are committed together when
    # the block finishes successfully, and an exception leaving the block rolls those changes back.
    with database_session() as connection:
        # Save one result row from the result of running a database read involving users with user ID as target.
        target = connection.execute(
            # Read matching data from the users table. Lock the selected rows until the transaction
            # finishes so another transaction cannot modify them mid-check. The driver receives the values
            # for the placeholders separately from the query text.
            """
            SELECT user_id
            FROM users
            WHERE user_id = %s AND is_synthetic
            FOR UPDATE
            """,
            # Use user ID in the operation started above.
            (user_id,),
        ).fetchone()
        # Continue here if the check for target fails.
        if not target:
            # Stop this path by raising a web error response using status code set to 404, detail set to “Synthetic account not found.”.
            raise HTTPException(status_code=404, detail="Synthetic account not found.")
        # Save role ID using connection, role from payload as next role ID.
        next_role_id = _role_id(connection, payload.role)
        # Save all result rows from the result of running a database read involving user roles, roles with user ID as old role rows.
        old_role_rows = connection.execute(
            # Read matching data from the user_roles table. The WHERE conditions decide which rows qualify.
            # The driver receives the values for the placeholders separately from the query text.
            """
            SELECT r.role_key
            FROM user_roles AS ur
            JOIN roles AS r ON r.role_id = ur.role_id
            WHERE ur.user_id = %s AND r.is_active
            ORDER BY r.role_key
            """,
            # Use user ID in the operation started above.
            (user_id,),
        ).fetchall()
        # Save “role_key” in row for each row in old role rows as old roles.
        old_roles = [row["role_key"] for row in old_role_rows]
        # Continue here if old roles differs from role from payload.
        if old_roles != [payload.role]:
            # Run “DELETE FROM user_roles WHERE user_id = %s”.
            connection.execute("DELETE FROM user_roles WHERE user_id = %s", (user_id,))
            # Run a database insert involving user roles.
            connection.execute(
                # Add a row to the user_roles table. The driver receives the values for the placeholders
                # separately from the query text.
                """
                INSERT INTO user_roles (user_id, role_id, assigned_by_user_id)
                VALUES (%s, %s, %s)
                """,
                # Use user ID and next role ID and “user_id_value” in user in the operation started above.
                (user_id, next_role_id, user["user_id_value"]),
            )
            # Run audit.
            _audit(
                # Use connection in the operation started above.
                connection,
                # Give this call “user_id_value” in user for actor ID.
                actor_id=user["user_id_value"],
                # Give this call user ID for target ID.
                target_id=user_id,
                # Give this call “demo_account.roles_changed” for action.
                action="demo_account.roles_changed",
                # Give this call a record with “previous_roles”, “new_roles” for details.
                details={"previous_roles": old_roles, "new_roles": [payload.role]},
            )
        # Save account query using connection, user ID as account.
        account = _account_query(connection, user_id)
    # Return a record with “account” to the caller.
    return {"account": _account_response(account)}


# Connect PATCH /admin/accounts/{user_id}/active to the handler below. PATCH is the HTTP method the client
# uses here to update part of an existing record. A name in braces is a value taken from that part of the
# URL and passed to the function.
@router.patch("/{user_id}/active")
# Handle the set demo account active operation exposed by this module.
def set_demo_account_active(
    # Accept user ID as uuid.
    user_id: UUID,
    # Receive the data sent by the form or browser code. FastAPI checks this body against ActiveState
    # before the handler uses its fields.
    payload: ActiveState,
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
    """Handle the set demo account active operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    # Require permission using user.
    require_permission(user, DEMO_ACCOUNTS_SET_ACTIVE)
    # Compare the form’s X-CSRF-Token header with the token in this browser session. Stop before changing
    # data if the header is missing or does not match.
    require_csrf(request, x_csrf_token)
    # Continue here if user ID equals “user_id_value” in user.
    if user_id == user["user_id_value"]:
        # Stop this path by raising a web error response using status code set to HTTP 403 forbidden from status, detail set to “Administrators cannot change their own active status.”.
        raise HTTPException(
            # Return HTTP 403 to indicate that a security or permission rule blocked the requested action.
            status_code=status.HTTP_403_FORBIDDEN,
            # Give this call “Administrators cannot change their own active status.” for detail.
            detail="Administrators cannot change their own active status.",
        )

    # Open a transaction for the database steps indented below. Related changes are committed together when
    # the block finishes successfully, and an exception leaving the block rolls those changes back.
    with database_session() as connection:
        # Save one result row from the result of running a database read involving users with user ID as target.
        target = connection.execute(
            # Read matching data from the users table. Lock the selected rows until the transaction
            # finishes so another transaction cannot modify them mid-check. The driver receives the values
            # for the placeholders separately from the query text.
            """
            SELECT user_id, is_active
            FROM users
            WHERE user_id = %s AND is_synthetic
            FOR UPDATE
            """,
            # Use user ID in the operation started above.
            (user_id,),
        ).fetchone()
        # Continue here if the check for target fails.
        if not target:
            # Stop this path by raising a web error response using status code set to 404, detail set to “Synthetic account not found.”.
            raise HTTPException(status_code=404, detail="Synthetic account not found.")
        # Continue here if “is_active” in target differs from is active from payload.
        if target["is_active"] != payload.is_active:
            # Run “UPDATE users SET is_active = %s, updated_at = now() WHERE user_id = …”.
            connection.execute(
                # Change the matching records in the users table. The WHERE conditions decide which rows
                # qualify. The driver receives the values for the placeholders separately from the query
                # text.
                "UPDATE users SET is_active = %s, updated_at = now() WHERE user_id = %s",
                # Use is active from payload and user ID in the operation started above.
                (payload.is_active, user_id),
            )
            # Continue here if the check for is active from payload fails.
            if not payload.is_active:
                # Run “DELETE FROM auth_sessions WHERE user_id = %s”.
                connection.execute("DELETE FROM auth_sessions WHERE user_id = %s", (user_id,))
            # Save “demo_account.activated” when is active from payload, otherwise “demo_account.deactivated” as action.
            action = (
                # Use “demo_account.activated” when is active from payload, otherwise “demo_account.deactivated” in the operation started above.
                "demo_account.activated"
                # Include this condition in the check above.
                if payload.is_active
                # Use “demo_account.deactivated” in the operation started above.
                else "demo_account.deactivated"
            )
            # Run audit.
            _audit(
                # Use connection in the operation started above.
                connection,
                # Give this call “user_id_value” in user for actor ID.
                actor_id=user["user_id_value"],
                # Give this call user ID for target ID.
                target_id=user_id,
                # Give this call action for action.
                action=action,
                # Give this call a record with “is_active” for details.
                details={"is_active": payload.is_active},
            )
        # Save account query using connection, user ID as account.
        account = _account_query(connection, user_id)
    # Return a record with “account” to the caller.
    return {"account": _account_response(account)}
