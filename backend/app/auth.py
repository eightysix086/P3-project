# Signing in has two parts. The browser presents a signed session cookie that names the session, and
# PostgreSQL holds the corresponding session record. Each protected request looks up that record and
# reloads the account’s roles and permissions, so a change to the database can take effect without waiting
# for the browser to sign in again.

"""Local synthetic-user authentication and current-user dependencies."""

# Bring in hmac for creating or comparing signed values.
import hmac
# Bring in os for reading operating-system settings.
import os
# Bring in secrets for creating unpredictable values.
import secrets
# Bring in annotated, any for describing what kind of values the code expects.
from typing import Annotated, Any
# Bring in uuid, a random unique ID for working with unique IDs.
from uuid import UUID, uuid4

# Bring in these tools for receiving web requests and sending responses.
from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
# Bring in base model, config dict, string constraints for checking the shape of incoming data.
from pydantic import BaseModel, ConfigDict, StringConstraints
# Make password hash available in this file.
from pwdlib import PasswordHash

# Use database session from the project’s database file.
from app.database import database_session
# Use append retrieval event from the project’s audit file.
from app.audit import append_retrieval_event
# Use allowed role keys from the project’s policy file.
from app.policy import ALLOWED_ROLE_KEYS


# Save a group of web endpoints using prefix set to “/auth”, tags set to “authentication” as router.
router = APIRouter(prefix="/auth", tags=["authentication"])
# Set an eight-hour lifetime. The two multiplications convert hours to minutes and then seconds, which is
# the unit the cookie and session code use.
SESSION_LIFETIME_SECONDS = 8 * 60 * 60
# Use the password library’s recommended hashing settings. Login compares the entered password with the
# stored hash instead of reading a plaintext password from the database.
password_hasher = PasswordHash.recommended()
# Build a stand-in password hash at startup. When a sign-in name has no matching account, the server can
# still do a hash check, making that case more similar to entering the wrong password for an existing
# account.
_dummy_password_hash = password_hasher.hash(secrets.token_urlsafe(32))

# Save str and string constraints in annotated as identity subject.
IdentitySubject = Annotated[
    # Give this call yes for strip whitespace.
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)
]
# Save str and string constraints using min length set to 1, max length set to 1024 in annotated as password input.
PasswordInput = Annotated[str, StringConstraints(min_length=1, max_length=1024)]


# Describe the fields FastAPI checks or returns for login input.
class LoginInput(BaseModel):
    # Reject fields outside this model’s declared inputs. That makes mistakes visible and prevents the API
    # from silently accepting fields the caller should have no control over.
    model_config = ConfigDict(extra="forbid")

    # Expect identity subject to be identity subject.
    identity_subject: IdentitySubject
    # Expect password to be password input.
    password: PasswordInput


# Assemble the signed-in user from several related tables. The database starts with the user row, follows
# the links to active roles, then follows each role to its permissions. It groups those matches back into
# one row with two lists, so the rest of the server can use them for checks.
def _user_query(connection: Any, user_id: UUID) -> dict[str, Any] | None:
    """Internal helper for the user query step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    # Save one result row from the result of running a database read involving users, user roles, roles, role permissions, permissions with user ID as row.
    row = connection.execute(
        # Read matching data from the users table. The WHERE conditions decide which rows qualify. The
        # driver receives the values for the placeholders separately from the query text.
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
        # Use user ID in the operation started above.
        (user_id,),
    ).fetchone()
    # Return row to the caller.
    return row


# Choose the account fields the browser is allowed to see. This outgoing object has the account name and
# grants needed for navigation, and the ID is converted to text so it can be sent in JSON.
def _public_user(row: dict[str, Any]) -> dict[str, Any]:
    """Internal helper for the public user step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    # Return a record with “user_id”, “identity_subject”, “display_name”, “email” and more fields to the caller.
    return {
        # Put “user_id” in row as text in the “user_id” field.
        "user_id": str(row["user_id"]),
        # Put “identity_subject” in row in the “identity_subject” field.
        "identity_subject": row["identity_subject"],
        # Put “display_name” in row in the “display_name” field.
        "display_name": row["display_name"],
        # Put “email” in row in the “email” field.
        "email": row["email"],
        # Put a list made from “roles” in row in the “roles” field.
        "roles": list(row["roles"]),
        # Put a list made from “permissions” in row in the “permissions” field.
        "permissions": list(row["permissions"]),
    }


# CSRF means cross-site request forgery. A browser can attach cookies on certain requests automatically, so
# the app also asks its own JavaScript to send a separate random token. This helper returns that token and
# stores it in the current session so the server can check it later.
def csrf_token_for(request: Request) -> str:
    """Handle the csrf token for operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    # Look for a request token already stored for this browser session. Reusing the token lets later form
    # requests match it.
    token = request.session.get("csrf_token")
    # Continue here if the opposite of isinstance using token, str or the length of token is less than 32.
    if not isinstance(token, str) or len(token) < 32:
        # Generate unpredictable text the browser can safely send in an HTTP header. This token is specific
        # to the session.
        token = secrets.token_urlsafe(32)
        # Save token as “csrf_token” in session from request.
        request.session["csrf_token"] = token
    # Return token to the caller.
    return token


# The request supplies a token in a header and the session carries the token the server expects. Require
# both to be strings and compare them using a function designed to avoid revealing how much of the token
# matched. A rejected comparison stops the action with HTTP 403.
def require_csrf(request: Request, supplied_token: str | None) -> None:
    """Handle the require csrf operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    # Save “csrf_token” from session from request if present as expected token.
    expected_token = request.session.get("csrf_token")
    # Continue here if the opposite of isinstance using expected token, str or the opposite of isinstance using supplied token, str or the opposite of compare digest using expected token, supplied token on secrets.
    if (
        # Use the opposite of isinstance using expected token, str or the opposite of isinstance using supplied token, str or the opposite of compare digest using expected token, supplied token on secrets in the operation started above.
        not isinstance(expected_token, str)
        # Include this condition in the check above.
        or not isinstance(supplied_token, str)
        # Reject a nonmatching token using a comparison designed to limit what its timing reveals about the
        # expected value.
        or not secrets.compare_digest(expected_token, supplied_token)
    ):
        # Stop this path by raising a web error response using status code set to HTTP 403 forbidden from status, detail set to “CSRF validation failed.”.
        raise HTTPException(
            # Return HTTP 403 to indicate that a security or permission rule blocked the requested action.
            status_code=status.HTTP_403_FORBIDDEN,
            # Give this call “CSRF validation failed.” for detail.
            detail="CSRF validation failed.",
        )


# Connect GET /auth/csrf to the handler below. GET is the HTTP method the browser uses here to retrieve
# information or open a view.
@router.get("/csrf")
# Create or return the CSRF token needed by same-origin form requests.
def csrf_token(request: Request) -> dict[str, str]:
    """Create or return the CSRF token needed by same-origin form requests."""
    # Return a record with “csrf_token” to the caller.
    return {"csrf_token": csrf_token_for(request)}


# Count attempts for the combination of source address and sign-in name. PostgreSQL updates the counter in
# one statement, so separate requests share it. The limit applies before the password hash is checked,
# which restricts the number of costly password guesses the server handles.
def _allow_password_check(request: Request, identity: str, correlation_id: UUID) -> bool:
    """Reserve a bounded number of password checks per source and sign-in name."""
    # Save host from client from request when client from request, otherwise empty text as source.
    source = request.client.host if request.client else ""
    # Save digest using encode on “SESSION_SECRET” in environ from os, encode on text combining “login rate limit\x00” with source, identity, “sha256” on hmac as client key.
    client_key = hmac.digest(
        # Use encode on “SESSION_SECRET” in environ from os in the operation started above.
        os.environ["SESSION_SECRET"].encode(),
        # Use encode on text combining “login rate limit\x00” with source, identity in the operation started above.
        f"login rate limit\x00{source}\x00{identity}".encode(),
        # Use “sha256” in the operation started above.
        "sha256",
    )
    # Open a transaction for the database steps indented below. Related changes are committed together when
    # the block finishes successfully, and an exception leaving the block rolls those changes back.
    with database_session() as connection:
        # Run “DELETE FROM login_rate_limit_windows WHERE window_started_at < now()…”.
        connection.execute(
            # Remove the matching records from the login_rate_limit_windows table. The WHERE conditions
            # decide which rows qualify.
            "DELETE FROM login_rate_limit_windows WHERE window_started_at < now() - interval '10 minutes'"
        )
        # Save one result row from the result of running a database insert involving login rate limit windows with client key as row.
        row = connection.execute(
            # Add a row to the login_rate_limit_windows table. Apply the stated update if the insert hits
            # an existing key. Return fields from the affected row so the caller can tell whether a change
            # happened. The driver receives the values for the placeholders separately from the query text.
            """INSERT INTO login_rate_limit_windows (client_key, window_started_at, request_count)
               VALUES (%s, date_bin(interval '5 minutes', statement_timestamp(), 'epoch'::timestamptz), 1)
               ON CONFLICT (client_key) DO UPDATE SET
                 request_count = CASE
                     WHEN login_rate_limit_windows.window_started_at = EXCLUDED.window_started_at
                     THEN LEAST(login_rate_limit_windows.request_count + 1, 9)
                     ELSE 1
                 END,
                 window_started_at = EXCLUDED.window_started_at
               RETURNING request_count""",
            # Use client key in the operation started above.
            (client_key,),
        ).fetchone()
        # Allow the first eight checks in this window. A higher count means login returns the rate-limit
        # error before trying the password.
        allowed = row["request_count"] <= 8
        # Continue here if the check for allowed fails.
        if not allowed:
            # Write the details below to the security audit trail. The reason, outcome and count explain
            # what happened, and the request ID links this event to the action that caused it.
            append_retrieval_event(
                # Give this call correlation ID for correlation ID.
                connection, correlation_id=correlation_id, actor_user_id=None,
                # Give this call “authentication.login” for operation key.
                operation_key="authentication.login", outcome="denied", result_count=0,
                # Give this call “rate_limited” for reason code.
                reason_code="rate_limited",
            )
    # Return allowed to the caller.
    return allowed


# Connect POST /auth/login to the handler below. POST is the HTTP method the client uses here to submit
# information or request an action.
@router.post("/login")
# The browser hands over a sign-in name, password and request token. The server checks the request token
# and attempt limit, verifies the password, then checks that the account is active and has a supported
# role. Success creates a fresh session in PostgreSQL and sends the browser a new token. Failure raises an
# error after its audit record has been written.
def login(
    # Receive the checked form values. FastAPI uses LoginInput to validate the sign-in name and password
    # before entering this function.
    payload: LoginInput,
    # Receive FastAPI’s request object. It gives the handler access to the browser’s session, incoming
    # headers and the tracking data set by middleware.
    request: Request,
    # Tell FastAPI to read this input from the X-CSRF-Token request header. None represents a missing
    # header, which the request-token check can reject.
    x_csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
# Use str and any in dict in the operation started above.
) -> dict[str, Any]:
    """Handle the login operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    # Compare the form’s X-CSRF-Token header with the token in this browser session. Stop before changing
    # data if the header is missing or does not match.
    require_csrf(request, x_csrf_token)
    # Read the tracking ID attached by the request middleware. Related audit entries can use this ID to
    # show which work came from the same HTTP request.
    correlation_id = getattr(request.state, "correlation_id", None)
    # Check that request tracking is present before proceeding. This action needs a valid tracking ID to
    # associate its audit events with the original request.
    if not isinstance(correlation_id, UUID):
        # Stop this path by raising a web error response using status code set to 503, detail set to “Authentication is temporarily unavailable.”.
        raise HTTPException(status_code=503, detail="Authentication is temporarily unavailable.")
    # Continue here if the check for allow password check using request, identity subject from payload, correlation ID fails.
    if not _allow_password_check(request, payload.identity_subject, correlation_id):
        # Stop this path by raising a web error response.
        raise HTTPException(
            # Give this call 429 for status code.
            status_code=429, detail="Too many sign-in attempts. Try again later.",
            # Tell the browser or API client to wait 300 seconds before retrying after this rate-limit
            # response.
            headers={"Retry-After": "300"},
        )
    # Generate a fresh random ID to use if this login succeeds. A separate ID distinguishes the new
    # session from any session already held by this browser.
    session_id = uuid4()
    # Read any existing session ID so a successful login can remove that old session from the database.
    previous_session = _session_id(request)
    # Start with an empty value for denial.
    denial = None
    # Open a transaction for the database steps indented below. Related changes are committed together when
    # the block finishes successfully, and an exception leaving the block rolls those changes back.
    with database_session() as connection:
        # Save one result row from the result of running a database read involving users with identity subject from payload as row.
        row = connection.execute(
            # Read matching data from the users table. Hold a shared lock on the matching rows while the
            # rest of the transaction uses them. The driver receives the values for the placeholders
            # separately from the query text.
            """SELECT user_id, is_active, password_hash
               FROM users WHERE identity_subject = %s FOR SHARE""",
            # Use identity subject from payload in the operation started above.
            (payload.identity_subject,),
        ).fetchone()
        # Use the account’s stored hash if the sign-in name exists. Otherwise use the stand-in hash so this
        # attempt still takes the password-check path.
        stored_hash = row["password_hash"] if row else _dummy_password_hash
        # Try the indented steps so the error handling below can respond if something fails.
        try:
            # Ask the password library whether the submitted password matches the selected hash. The
            # library produces a true or false result.
            password_matches = password_hasher.verify(payload.password, stored_hash)
        # Use this recovery path if exception occurs.
        except Exception:
            # Treat a verification error like a password mismatch so login cannot succeed if the password
            # library cannot verify the input.
            password_matches = False
        # Reject the attempt if there is no account, it is disabled, or the password check failed. The same
        # browser-facing error covers all three cases.
        if not row or not row["is_active"] or not password_matches:
            # Prepare a single HTTP 401 message for an unknown account, an inactive account or an incorrect
            # password. The code finishes recording the attempt before sending the error.
            denial = HTTPException(status_code=401, detail="Invalid identity or password.")
        # Use this path when none of the preceding conditions matched.
        else:
            # Use the verified row’s ID to load its current account fields, roles and permissions for the
            # session.
            user = _user_query(connection, row["user_id"])
            # Convert the current role list into a set for membership checks. If no account came back,
            # start with an empty set so it cannot pass a required role check.
            roles = set(user["roles"]) if user else set()
            # Allow sign-in only when there is at least one active role and every returned role is
            # recognized by this app.
            if not roles or not roles.issubset(ALLOWED_ROLE_KEYS):
                # Save a web error response using status code set to 403, detail set to “Account role is unavailable.” as denial.
                denial = HTTPException(status_code=403, detail="Account role is unavailable.")

        # Continue here if denial.
        if denial:
            # Write the details below to the security audit trail. The reason, outcome and count explain
            # what happened, and the request ID links this event to the action that caused it.
            append_retrieval_event(
                # Give this call correlation ID for correlation ID.
                connection, correlation_id=correlation_id, actor_user_id=None,
                # Give this call “authentication.login” for operation key.
                operation_key="authentication.login", outcome="denied", result_count=0,
                # Give this call “permission_denied” for reason code.
                reason_code="permission_denied",
            )
        # Use this path when none of the preceding conditions matched.
        else:
            # Write the details below to the security audit trail. The reason, outcome and count explain
            # what happened, and the request ID links this event to the action that caused it.
            append_retrieval_event(
                # Give this call correlation ID for correlation ID.
                connection, correlation_id=correlation_id, actor_user_id=row["user_id"],
                # Give this call “authentication.login” for operation key.
                operation_key="authentication.login", outcome="success", result_count=1,
                # Give this call “user” for target type.
                target_type="user", target_id=row["user_id"],
            )
            # Run “DELETE FROM auth_sessions WHERE expires_at <= now() OR session_id = …”.
            connection.execute(
                # Remove the matching records from the auth_sessions table. The WHERE conditions decide
                # which rows qualify. The driver receives the values for the placeholders separately from
                # the query text.
                "DELETE FROM auth_sessions WHERE expires_at <= now() OR session_id = %s",
                # Use previous session in the operation started above.
                (previous_session,),
            )
            # Run a database insert involving auth sessions.
            connection.execute(
                # Add a row to the auth_sessions table. The driver receives the values for the placeholders
                # separately from the query text.
                """INSERT INTO auth_sessions (session_id, user_id, expires_at)
                   VALUES (%s, %s, now() + %s * interval '1 second')""",
                # Use session ID and “user_id” in row and session lifetime seconds in the operation started above.
                (session_id, row["user_id"], SESSION_LIFETIME_SECONDS),
            )
    # Continue here if denial.
    if denial:
        # Stop this path by raising denial.
        raise denial

    # Remove all values from the browser’s session data. On logout this clears the session ID. On
    # successful sign-in it clears old session data before assigning the new ID.
    request.session.clear()
    # Put a text copy of the new session ID in the signed cookie data. The matching database row holds the
    # account ID and expiry.
    request.session["session_id"] = str(session_id)
    # Get the token the browser should send in its request headers after this step.
    token = csrf_token_for(request)
    # Send the account details needed by the browser and the new request token. The browser uses that token
    # for later changes.
    return {"user": _public_user(user), "csrf_token": token}


# A UUID is the format used for session IDs. Read the value from the cookie-backed session and parse it. A
# missing or malformed value is treated as an absent session before any lookup.
def _session_id(request: Request) -> UUID | None:
    # Save “session_id” from session from request if present as raw ID.
    raw_id = request.session.get("session_id")
    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Return a standard unique ID using raw ID when isinstance using raw ID, str, otherwise no value to the caller.
        return UUID(raw_id) if isinstance(raw_id, str) else None
    # Use this recovery path if value error occurs.
    except ValueError:
        # Return no value to the caller.
        return None


# Translate the browser’s session ID into a currently authorized account. The database session must exist
# and be unexpired, and its user must still be active and have a recognized role. Route handlers that
# declare CurrentUser receive this checked account before their own code runs.
def get_current_user(request: Request) -> dict[str, Any]:
    """Resolve the live server-side session and load current account permissions."""
    # Read the browser’s session ID. The backend still needs to look this ID up in PostgreSQL before
    # trusting that it represents an active session.
    session_id = _session_id(request)
    # Start with an empty value for row.
    row = None
    # Continue here if session ID is different from no value.
    if session_id is not None:
        # Open a transaction for the database steps indented below. Related changes are committed together
        # when the block finishes successfully, and an exception leaving the block rolls those changes
        # back.
        with database_session() as connection:
            # Save one result row from the result of running a database read involving auth sessions with session ID as session.
            session = connection.execute(
                # Read matching data from the auth_sessions table. The WHERE conditions decide which rows
                # qualify. The driver receives the values for the placeholders separately from the query
                # text.
                """SELECT user_id FROM auth_sessions
                   WHERE session_id = %s AND expires_at > now()""",
                # Use session ID in the operation started above.
                (session_id,),
            ).fetchone()
            # Continue here if session.
            if session:
                # Use the account ID stored in the valid database session to reload its current role and
                # permissions.
                row = _user_query(connection, session["user_id"])
    # Save the unique items in “roles” in row when row, otherwise set as roles.
    roles = set(row["roles"]) if row else set()
    # Require a live, enabled account with at least one role. If any part is missing, erase the browser’s
    # stale session data and ask the user to sign in again.
    if not row or not row["is_active"] or not roles:
        # Remove all values from the browser’s session data. On logout this clears the session ID. On
        # successful sign-in it clears old session data before assigning the new ID.
        request.session.clear()
        # Stop this path by raising a web error response using status code set to HTTP 401 unauthorized from status, detail set to “Authentication required.”.
        raise HTTPException(
            # Give this call HTTP 401 unauthorized from status for status code.
            status_code=status.HTTP_401_UNAUTHORIZED,
            # Give this call “Authentication required.” for detail.
            detail="Authentication required.",
        )
    # Continue here if the check for issubset using allowed role keys on roles fails.
    if not roles.issubset(ALLOWED_ROLE_KEYS):
        # Stop this path by raising a web error response using status code set to HTTP 403 forbidden from status, detail set to “Account role is unavailable.”.
        raise HTTPException(
            # Return HTTP 403 to indicate that a security or permission rule blocked the requested action.
            status_code=status.HTTP_403_FORBIDDEN,
            # Give this call “Account role is unavailable.” for detail.
            detail="Account role is unavailable.",
        )
    # Return the account data trusted by the route handlers. The extra ID preserves the database’s UUID
    # value for internal database calls.
    return {**_public_user(row), "user_id_value": row["user_id"]}


# Define a reusable FastAPI dependency. Any endpoint with a CurrentUser parameter runs the session and role
# checks automatically before its handler receives an account.
CurrentUser = Annotated[dict[str, Any], Depends(get_current_user)]


# Connect GET /auth/me to the handler below. GET is the HTTP method the browser uses here to retrieve
# information or open a view.
@router.get("/me")
# The browser calls this when the page loads and wants to restore a sign-in. FastAPI has already checked
# the session through CurrentUser, so the response can include account details and the token for later form
# submissions.
def current_user(user: CurrentUser, request: Request) -> dict[str, Any]:
    """Handle the current user operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    # Return a record with “user”, “csrf_token” to the caller.
    return {"user": _public_user(user), "csrf_token": csrf_token_for(request)}


# Connect POST /auth/logout to the handler below. POST is the HTTP method the client uses here to submit
# information or request an action.
@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
# End the database session as well as clearing the browser’s session. Deleting the server-side row
# invalidates the session even if a copy of the old cookie is presented later.
def logout(
    # Receive FastAPI’s request object. It gives the handler access to the browser’s session, incoming
    # headers and the tracking data set by middleware.
    request: Request,
    # Have FastAPI run the protected-session lookup before calling this route. The account passed here
    # comes from the server’s database and session check.
    user: CurrentUser,
    # Tell FastAPI to read this input from the X-CSRF-Token request header. None represents a missing
    # header, which the request-token check can reject.
    x_csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
# Use response in the operation started above.
) -> Response:
    """Handle the logout operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    # Compare the form’s X-CSRF-Token header with the token in this browser session. Stop before changing
    # data if the header is missing or does not match.
    require_csrf(request, x_csrf_token)
    # Read the tracking ID attached by the request middleware. Related audit entries can use this ID to
    # show which work came from the same HTTP request.
    correlation_id = getattr(request.state, "correlation_id", None)
    # Check that request tracking is present before proceeding. This action needs a valid tracking ID to
    # associate its audit events with the original request.
    if not isinstance(correlation_id, UUID):
        # Stop this path by raising a web error response using status code set to 503, detail set to “Authentication is temporarily unavailable.”.
        raise HTTPException(status_code=503, detail="Authentication is temporarily unavailable.")
    # Open a transaction for the database steps indented below. Related changes are committed together when
    # the block finishes successfully, and an exception leaving the block rolls those changes back.
    with database_session() as connection:
        # Run “DELETE FROM auth_sessions WHERE session_id = %s AND user_id = %s”.
        connection.execute(
            # Remove the matching records from the auth_sessions table. The WHERE conditions decide which
            # rows qualify. The driver receives the values for the placeholders separately from the query
            # text.
            "DELETE FROM auth_sessions WHERE session_id = %s AND user_id = %s",
            # Use session ID using request and “user_id_value” in user in the operation started above.
            (_session_id(request), user["user_id_value"]),
        )
        # Write the details below to the security audit trail. The reason, outcome and count explain what
        # happened, and the request ID links this event to the action that caused it.
        append_retrieval_event(
            # Use connection in the operation started above.
            connection,
            # Give this call correlation ID for correlation ID.
            correlation_id=correlation_id,
            # Record which authenticated account caused this event by using its database ID.
            actor_user_id=user["user_id_value"],
            # Give this call “authentication.logout” for operation key.
            operation_key="authentication.logout",
            # Give this call “success” for outcome.
            outcome="success",
            # Give this call 1 for result count.
            result_count=1,
            # Give this call “user” for target type.
            target_type="user",
            # Give this call “user_id_value” in user for target ID.
            target_id=user["user_id_value"],
        )
    # Remove all values from the browser’s session data. On logout this clears the session ID. On
    # successful sign-in it clears old session data before assigning the new ID.
    request.session.clear()
    # Reply with HTTP 204, meaning the logout succeeded and there is no response body to read.
    return Response(status_code=status.HTTP_204_NO_CONTENT)
