# There are two accounts to keep track of here. The local P3 account owns the connection, and the linked
# Google account decides what Calendar and Drive data the server can reach. The server obtains Google’s
# permission, keeps its credentials encrypted and checks the account and purpose again when a feature uses
# them.

"""Per-user Google Calendar and Drive integration."""

# Make base64 available in this file.
import base64
# Bring in datetime, timedelta, timezone for working with dates and times.
from datetime import datetime, timedelta, timezone
# Make sequence matcher available in this file.
from difflib import SequenceMatcher
# Bring in hashlib for making fingerprints from data.
import hashlib
# Bring in hmac for creating or comparing signed values.
import hmac
# Bring in JSON for reading and writing JSON data.
import json
# Bring in logging for recording what the server does.
import logging
# Bring in os for reading operating-system settings.
import os
# Bring in re for matching patterns in text.
import re
# Bring in secrets for creating unpredictable values.
import secrets
# Make ssl available in this file.
import ssl
# Bring in annotated, any for describing what kind of values the code expects.
from typing import Annotated, Any
# Bring in HTTP error, URL error for working with web addresses or requests.
from urllib.error import HTTPError, URLError
# Bring in urlencode, quote for working with web addresses or requests.
from urllib.parse import urlencode, quote
# Bring in URL request, urlopen for working with web addresses or requests.
from urllib.request import Request as URLRequest, urlopen
# Bring in uuid, a random unique ID for working with unique IDs.
from uuid import UUID, uuid4

# Make invalid tag available in this file.
from cryptography.exceptions import InvalidTag
# Make aesgcm available in this file.
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
# Bring in these tools for receiving web requests and sending responses.
from fastapi import APIRouter, Header, HTTPException, Query, Request, status
# Bring in redirect response, response for receiving web requests and sending responses.
from fastapi.responses import RedirectResponse, Response
# Bring in jsonb for communicating with PostgreSQL.
from psycopg.types.json import Jsonb
# Bring in base model, config dict, field, string constraints for checking the shape of incoming data.
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

# Use append retrieval event from the project’s audit file.
from app.audit import append_retrieval_event
# Use current user, require CSRF from the project’s auth file.
from app.auth import CurrentUser, require_csrf
# Use database session from the project’s database file.
from app.database import database_session
# Use document read role, Google calendar create, require permission from the project’s policy file.
from app.policy import DOCUMENT_READ_ROLE, GOOGLE_CALENDAR_CREATE, require_permission


# Save a group of web endpoints using prefix set to “/google”, tags set to “Google connections” as router.
router = APIRouter(prefix="/google", tags=["Google connections"])
# Save get logger using name on logging as logger.
logger = logging.getLogger(__name__)

# Save “http://127.0.0.1:8000/google/oauth/callback” as redirect uri.
REDIRECT_URI = "http://127.0.0.1:8000/google/oauth/callback"
# Save “https://www.googleapis.com/auth/calendar.events.owned” as calendar scope.
CALENDAR_SCOPE = "https://www.googleapis.com/auth/calendar.events.owned"
# Save “https://www.googleapis.com/auth/drive.readonly” as drive scope.
DRIVE_SCOPE = "https://www.googleapis.com/auth/drive.readonly"
# Save “https://www.googleapis.com/auth/userinfo.email” as userinfo email scope.
USERINFO_EMAIL_SCOPE = "https://www.googleapis.com/auth/userinfo.email"
# Save a group of 4 items as OAuth scopes.
OAUTH_SCOPES = (
    # Use “openid” in the operation started above.
    "openid",
    # Use “email” in the operation started above.
    "email",
    # Use calendar scope in the operation started above.
    CALENDAR_SCOPE,
    # Use drive scope in the operation started above.
    DRIVE_SCOPE,
)
# Save “https://accounts.google.com/o/oauth2/v2/auth” as authorization endpoint.
AUTHORIZATION_ENDPOINT = "https://accounts.google.com/o/oauth2/v2/auth"
# Save “https://oauth2.googleapis.com/token” as token endpoint.
TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
# Save “https://oauth2.googleapis.com/revoke” as revoke endpoint.
REVOKE_ENDPOINT = "https://oauth2.googleapis.com/revoke"
# Save “https://openidconnect.googleapis.com/v1/userinfo” as userinfo endpoint.
USERINFO_ENDPOINT = "https://openidconnect.googleapis.com/v1/userinfo"
# Save “https://www.googleapis.com/calendar/v3” as calendar API.
CALENDAR_API = "https://www.googleapis.com/calendar/v3"
# Save “https://www.googleapis.com/drive/v3” as drive API.
DRIVE_API = "https://www.googleapis.com/drive/v3"
# Save “application/vnd.google-apps.document” as docs mime type.
DOCS_MIME_TYPE = "application/vnd.google-apps.document"
# Save 2000000 as max exported bytes.
MAX_EXPORTED_BYTES = 2_000_000
# Save 3500 as max assistant doc excerpt.
MAX_ASSISTANT_DOC_EXCERPT = 3_500
# Save 10 as max assistant selected docs.
MAX_ASSISTANT_SELECTED_DOCS = 10
# Save 5 as max assistant doc search files.
MAX_ASSISTANT_DOC_SEARCH_FILES = 5
# Save 900 as max assistant doc search excerpt.
MAX_ASSISTANT_DOC_SEARCH_EXCERPT = 900
# Save 50 as max assistant calendar events.
MAX_ASSISTANT_CALENDAR_EVENTS = 50
# Save compile using “^[A-Za-z0-9_-]{1,256}$” on re as file ID pattern.
FILE_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,256}$")
# Save compile using “^[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}$”, ignorecase from re on re as email address pattern.
EMAIL_ADDRESS_PATTERN = re.compile(r"^[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}$", re.IGNORECASE)
# Save a set of 30 items as Google doc search stop words.
GOOGLE_DOC_SEARCH_STOP_WORDS = {
    # Use “google” in the operation started above.
    "google", "drive", "doc", "docs", "document", "documents", "find",
    # Use “search” in the operation started above.
    "search", "show", "my", "the", "for", "in", "about", "can", "you",
    # Use “please” in the operation started above.
    "please", "summarize", "summarise", "summerise", "summary", "this",
    # Use “that” in the operation started above.
    "that", "what", "from", "with", "tell", "me", "give", "make",
}


# Define the fields and behavior for Google service error.
class GoogleServiceError(Exception):
    """Upstream failure without carrying sensitive provider response content."""


# Define the fields and behavior for Google o auth provider error.
class GoogleOAuthProviderError(GoogleServiceError):
    """Allowlisted OAuth error code without provider response details."""

    # Work with init.
    def __init__(self, reason_code: str) -> None:
        # Run init using reason code.
        super().__init__(reason_code)
        # Save reason code as reason code from self.
        self.reason_code = reason_code


# Define the fields and behavior for Google authorization error.
class GoogleAuthorizationError(GoogleServiceError):
    """Google rejected an API request because its authorization is no longer valid."""


# Define the fields and behavior for Google conflict error.
class GoogleConflictError(GoogleServiceError):
    """Google reports that an idempotent event insert already exists."""


# Describe the fields FastAPI checks or returns for Google file selection.
class GoogleFileSelection(BaseModel):
    # Reject fields outside this model’s declared inputs. That makes mistakes visible and prevents the API
    # from silently accepting fields the caller should have no control over.
    model_config = ConfigDict(extra="forbid")

    # Expect file ID to be str and string constraints in annotated.
    file_id: Annotated[
        # Use str and string constraints in the operation started above.
        str,
        # Give this call yes for strip whitespace.
        StringConstraints(strip_whitespace=True, min_length=1, max_length=256, pattern=r"^[A-Za-z0-9_-]+$"),
    ]


# Describe the fields FastAPI checks or returns for calendar draft reference.
class CalendarDraftReference(BaseModel):
    # Reject fields outside this model’s declared inputs. That makes mistakes visible and prevents the API
    # from silently accepting fields the caller should have no control over.
    model_config = ConfigDict(extra="forbid")

    # Expect draft ID to be uuid.
    draft_id: UUID


# Define the fields and behavior for Google calendar event create.
class GoogleCalendarEventCreate(CalendarDraftReference):
    # Expect summary to be str and string constraints in annotated.
    summary: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    # Expect start to be datetime.
    start: datetime
    # Expect end to be datetime.
    end: datetime
    # Save empty text as description.
    description: Annotated[str, StringConstraints(max_length=2000)] = ""
    # Save a field with its default or validation rules using default factory set to list, max length set to 10 as attendees.
    attendees: list[str] = Field(default_factory=list, max_length=10)


# Load the local OAuth web client settings when both values are present.
def _oauth_settings() -> tuple[str, str] | None:
    """Load the local OAuth web client settings when both values are present.

    These values are used only on the backend, including during code exchange
    and token refresh. A missing setting disables the integration.
    """
    # Save the “GOOGLE_CLIENT_ID” setting from the environment, using empty text when it is missing with surrounding spaces removed as client ID.
    client_id = os.environ.get("GOOGLE_CLIENT_ID", "").strip()
    # Save the “GOOGLE_CLIENT_SECRET” setting from the environment, using empty text when it is missing with surrounding spaces removed as client secret.
    client_secret = os.environ.get("GOOGLE_CLIENT_SECRET", "").strip()
    # Continue here if the opposite of client ID or the opposite of client secret.
    if not client_id or not client_secret:
        # Return no value to the caller.
        return None
    # Return client ID and client secret to the caller.
    return client_id, client_secret


# Prepare an authenticated encryption tool for the credential fields associated with this P3 account. When
# the database stores a Google token, it stores the encrypted bytes. Decrypting through this helper also
# checks that the stored bytes have not been altered.
def _token_cipher(user_id: UUID) -> AESGCM:
    """Internal helper for the token cipher step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    # Save the “SESSION_SECRET” setting from the environment, using empty text when it is missing as session secret.
    session_secret = os.environ.get("SESSION_SECRET", "")
    # Continue here if the length of session secret is less than 32.
    if len(session_secret) < 32:
        # Stop this path by raising runtime error using “The configured local session key is not usable.”.
        raise RuntimeError("The configured local session key is not usable.")
    # Save digest on new using encode using “utf-8” on session secret, b'P3 Google OAuth token encryption v1', sha256 from hashlib on hmac as key.
    key = hmac.new(
        # Use encode using “utf-8” on session secret in the operation started above.
        session_secret.encode("utf-8"),
        # Use b'P3 Google OAuth token encryption v1' in the operation started above.
        b"P3 Google OAuth token encryption v1",
        # Use sha256 from hashlib in the operation started above.
        hashlib.sha256,
    ).digest()
    # Return aesgcm using key to the caller.
    return AESGCM(key)


# Internal helper for the encrypt tokens step.
def _encrypt_tokens(user_id: UUID, tokens: dict[str, Any]) -> bytes:
    """Internal helper for the encrypt tokens step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    # Save token bytes using 12 on secrets as nonce.
    nonce = secrets.token_bytes(12)
    # Save encode using “utf-8” on dumps using tokens on JSON as plaintext.
    plaintext = json.dumps(tokens, separators=(",", ":")).encode("utf-8")
    # Return nonce plus encrypt using nonce, plaintext, bytes from user ID on token cipher using user ID to the caller.
    return nonce + _token_cipher(user_id).encrypt(nonce, plaintext, user_id.bytes)


# Internal helper for the decrypt tokens step.
def _decrypt_tokens(user_id: UUID, ciphertext: bytes) -> dict[str, Any]:
    """Internal helper for the decrypt tokens step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Save the part of ciphertext from the beginning up to 12 and the part of ciphertext from 12 up to the end as nonce and encrypted.
        nonce, encrypted = ciphertext[:12], ciphertext[12:]
        # Save decrypt using nonce, encrypted, bytes from user ID on token cipher using user ID as plaintext.
        plaintext = _token_cipher(user_id).decrypt(nonce, encrypted, user_id.bytes)
        # Save loads using decode using “utf-8” on plaintext on JSON as value.
        value = json.loads(plaintext.decode("utf-8"))
        # Continue here if the check for isinstance using value, dict fails.
        if not isinstance(value, dict):
            # Stop this path by raising value error using “Invalid token record”.
            raise ValueError("Invalid token record")
        # Return value to the caller.
        return value
    # Use this recovery path if a group of 4 items occurs.
    except (InvalidTag, ValueError, TypeError, json.JSONDecodeError) as error:
        # Stop this path by raising a web error response using status code set to HTTP 409 conflict from status, detail set to “Google authorization data is unavailable. Disconnect and reconnect y…”.
        raise HTTPException(
            # Give this call HTTP 409 conflict from status for status code.
            status_code=status.HTTP_409_CONFLICT,
            # Give this call “Google authorization data is unavailable. Disconnect and reconnect y…” for detail.
            detail="Google authorization data is unavailable. Disconnect and reconnect your Google account.",
        # Use error in the operation started above.
        ) from error


# Internal helper for the google request step.
def _google_request(url: str, *, method: str = "GET", headers: dict[str, str] | None = None, body: bytes | None = None) -> bytes:
    """Internal helper for the google request step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    # Save URL request using URL as request.
    request = URLRequest(url, data=body, method=method, headers=headers or {})
    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Open or temporarily use urlopen using request as response for the indented steps, then clean up on exit.
        with urlopen(request, timeout=15) as response:
            # Return read using max exported bytes plus 1 on response to the caller.
            return response.read(MAX_EXPORTED_BYTES + 1)
    # Use this recovery path if HTTP error occurs.
    except HTTPError as error:
        # Continue here if code from error equals 401.
        if error.code == 401:
            # Stop this path by raising Google authorization error.
            raise GoogleAuthorizationError from error
        # Continue here if code from error equals 409.
        if error.code == 409:
            # Stop this path by raising Google conflict error.
            raise GoogleConflictError from error
        # Stop this path by raising Google service error.
        raise GoogleServiceError from error
    # Use this recovery path if URL error and timeout error and os error occurs.
    except (URLError, TimeoutError, OSError) as error:
        # Stop this path by raising Google service error.
        raise GoogleServiceError from error


# Internal helper for the google json step.
def _google_json(url: str, access_token: str) -> dict[str, Any]:
    """Internal helper for the google json step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Save Google request using URL as content.
        content = _google_request(
            # Use URL in the operation started above.
            url,
            # Give this call a record with “Authorization”, “Accept” for headers.
            headers={"Authorization": f"Bearer {access_token}", "Accept": "application/json"},
        )
        # Save loads using decode using “utf-8” on content on JSON as result.
        result = json.loads(content.decode("utf-8"))
        # Continue here if the check for isinstance using result, dict fails.
        if not isinstance(result, dict):
            # Stop this path by raising Google service error.
            raise GoogleServiceError
        # Return result to the caller.
        return result
    # Use this recovery path if HTTP error occurs.
    except HTTPError as error:
        # Stop this path by raising Google service error.
        raise GoogleServiceError from error
    # Use this recovery path if unicode decode error and JSON decode error from JSON occurs.
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        # Stop this path by raising Google service error.
        raise GoogleServiceError from error


# Internal helper for the form post step.
def _form_post(url: str, fields: dict[str, str]) -> dict[str, Any]:
    """Internal helper for the form post step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Save Google request using URL as content.
        content = _google_request(
            # Use URL in the operation started above.
            url,
            # Give this call “POST” for method.
            method="POST",
            # Give this call a record with “Content-Type”, “Accept” for headers.
            headers={"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"},
            # Give this call encode using “utf-8” on urlencode using fields for body.
            body=urlencode(fields).encode("utf-8"),
        )
    # Use this recovery path if Google service error occurs.
    except GoogleServiceError as error:
        # Save cause from error as provider error.
        provider_error = error.__cause__
        # Continue here if isinstance using provider error, HTTP error.
        if isinstance(provider_error, HTTPError):
            # Try the indented steps so the error handling below can respond if something fails.
            try:
                # Save loads using decode using “utf-8” on read using 4096 on provider error on JSON as body.
                body = json.loads(provider_error.read(4096).decode("utf-8"))
            # Use this recovery path if os error and unicode decode error and JSON decode error from JSON occurs.
            except (OSError, UnicodeDecodeError, json.JSONDecodeError):
                # Start with an empty value for body.
                body = None
            # Save safe OAuth error code using “error” from body if present when isinstance using body, dict, otherwise no value as reason code.
            reason_code = _safe_oauth_error_code(
                # Use “error” from body if present when isinstance using body, dict, otherwise no value in the operation started above.
                body.get("error") if isinstance(body, dict) else None
            )
            # Stop this path by raising Google o auth provider error using reason code.
            raise GoogleOAuthProviderError(reason_code) from None
        # Pass the same error on to the caller.
        raise
    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Save loads using decode using “utf-8” on content on JSON as result.
        result = json.loads(content.decode("utf-8"))
        # Continue here if the check for isinstance using result, dict fails.
        if not isinstance(result, dict):
            # Stop this path by raising Google service error.
            raise GoogleServiceError
        # Continue here if “error” appears in result.
        if "error" in result:
            # Stop this path by raising Google o auth provider error using safe OAuth error code using “error” from result if present.
            raise GoogleOAuthProviderError(_safe_oauth_error_code(result.get("error")))
        # Return result to the caller.
        return result
    # Use this recovery path if unicode decode error and JSON decode error from JSON occurs.
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        # Stop this path by raising Google service error.
        raise GoogleServiceError from error


# Return only a small, safe OAuth error vocabulary for diagnostics.
def _safe_oauth_error_code(value: Any) -> str:
    """Return only a small, safe OAuth error vocabulary for diagnostics."""
    # Save a set of 6 items as allowed.
    allowed = {
        # Use “access_denied” in the operation started above.
        "access_denied",
        # Use “invalid_client” in the operation started above.
        "invalid_client",
        # Use “invalid_grant” in the operation started above.
        "invalid_grant",
        # Use “invalid_request” in the operation started above.
        "invalid_request",
        # Use “invalid_scope” in the operation started above.
        "invalid_scope",
        # Use “unauthorized_client” in the operation started above.
        "unauthorized_client",
    }
    # Return value when isinstance using value, str and value appears in allowed, otherwise “provider_error” to the caller.
    return value if isinstance(value, str) and value in allowed else "provider_error"


# Log and expose only fixed diagnostic labels, never provider response text.
def _oauth_failure_redirect(stage: str, reason: str) -> RedirectResponse:
    """Log and expose only fixed diagnostic labels, never provider response text."""
    # Save a set of 8 items as safe stages.
    safe_stages = {
        # Use “callback” in the operation started above.
        "callback", "state_validation", "token_exchange", "token_validation",
        # Use “scope_validation” in the operation started above.
        "scope_validation", "userinfo", "refresh_token", "token_persistence",
    }
    # Save a set of 27 items as safe reasons.
    safe_reasons = {
        # Use “invalid_callback” in the operation started above.
        "invalid_callback", "invalid_or_expired_state", "provider_error",
        # Use “access_denied” in the operation started above.
        "access_denied", "oauth_not_configured", "missing_code",
        # Use “invalid_client” in the operation started above.
        "invalid_client", "invalid_grant", "invalid_request", "invalid_scope",
        # Use “unauthorized_client” in the operation started above.
        "unauthorized_client", "token_exchange_failed", "invalid_token_response",
        # Use “userinfo_failed” in the operation started above.
        "userinfo_failed", "invalid_userinfo",
        # Use “missing_refresh_token” in the operation started above.
        "missing_refresh_token", "token_persistence_failed", "callback_failed",
        # Use “identity_mismatch” in the operation started above.
        "identity_mismatch", "connection_changed",
        # Use “tls_certificate_verification_failed” in the operation started above.
        "tls_certificate_verification_failed", "google_network_error",
        # Use “provider_response_invalid” in the operation started above.
        "provider_response_invalid", "calendar_scope_missing", "drive_scope_missing",
        # Use “calendar_and_drive_scopes_missing” in the operation started above.
        "calendar_and_drive_scopes_missing", "identity_scope_missing",
    }
    # Save stage when stage appears in safe stages, otherwise “callback” as safe stage.
    safe_stage = stage if stage in safe_stages else "callback"
    # Save reason when reason appears in safe reasons, otherwise “callback_failed” as safe reason.
    safe_reason = reason if reason in safe_reasons else "callback_failed"
    # Write a warning entry to the log about “Google OAuth callback failed: stage=%s reason=%s”.
    logger.warning("Google OAuth callback failed: stage=%s reason=%s", safe_stage, safe_reason)
    # Return redirect response using text combining “/?google=error&reason=” with safe reason to the caller.
    return RedirectResponse(
        # Use text combining “/?google=error&reason=” with safe reason in the operation started above.
        f"/?google=error&reason={safe_reason}#calendar",
        # Give this call 303 for status code.
        status_code=303,
        # Give this call a record with “Cache-Control” for headers.
        headers={"Cache-Control": "no-store"},
    )


# Find the stored Google connection for one Company X identity.
def _connection(user_id: UUID) -> dict[str, Any] | None:
    """Find the stored Google connection for one Company X identity.

    The row contains the Google subject and encrypted tokens. Callers must
    use the authenticated owner and keep the returned metadata on the server.
    """
    # Open a transaction for the database steps indented below. Related changes are committed together when
    # the block finishes successfully, and an exception leaving the block rolls those changes back.
    with database_session() as connection:
        # Return one result row from the result of running a database read involving Google connections with user ID to the caller.
        return connection.execute(
            # Read matching data from the google_connections table. The WHERE conditions decide which rows
            # qualify. The driver receives the values for the placeholders separately from the query text.
            """SELECT user_id, google_subject, google_email, token_ciphertext
               FROM google_connections WHERE user_id = %s""",
            # Use user ID in the operation started above.
            (user_id,),
        ).fetchone()


# Identify the connected Google subject without storing it in chat history.
def google_connection_binding(user_id: UUID) -> str | None:
    """Identify the connected Google subject without storing it in chat history."""
    # Save connection using user ID as row.
    row = _connection(user_id)
    # Continue here if row is no value.
    if row is None:
        # Return no value to the caller.
        return None
    # Save encode on text combining “P3 Google chat binding v1\x00” with user ID, “google_subject” in row as data.
    data = f"P3 Google chat binding v1\x00{user_id}\x00{row['google_subject']}".encode()
    # Return hex on digest using encode on “SESSION_SECRET” in environ from os, data, “sha256” on hmac to the caller.
    return hmac.digest(os.environ["SESSION_SECRET"].encode(), data, "sha256").hex()


# Return whether this P3 user has a Google connection, without exposing it.
def google_connection_available(user_id: UUID) -> bool:
    """Return whether this P3 user has a Google connection, without exposing it."""
    # Return connection using user ID is different from no value to the caller.
    return _connection(user_id) is not None


# List only files selected by this P3 user under their current Google identity.
def list_selected_google_docs_for_user(user: dict[str, Any]) -> dict[str, Any]:
    """List only files selected by this P3 user under their current Google identity."""
    # Require the grant to open internal documents under a permitted role. The shared permission helper
    # stops this endpoint with HTTP 403 if the account lacks it.
    require_permission(user, DOCUMENT_READ_ROLE)
    # Take the signed-in user’s database ID from the checked account object. The database uses this value
    # to identify the person doing the action.
    user_id = user["user_id_value"]
    # Save connection using user ID as current.
    current = _connection(user_id)
    # Continue here if the check for current fails.
    if not current:
        # Return a record with “items”, “result_count” to the caller.
        return {"items": [], "result_count": 0}
    # Open a transaction for the database steps indented below. Related changes are committed together when
    # the block finishes successfully, and an exception leaving the block rolls those changes back.
    with database_session() as connection:
        # Save all result rows from the result of running a database read involving Google drive selections, Google connections with user ID and “google_subject” in current and max assistant selected docs as rows.
        rows = connection.execute(
            # Read matching data from the google_drive_selections table. The WHERE conditions decide which
            # rows qualify. The driver receives the values for the placeholders separately from the query
            # text.
            """SELECT s.file_id, s.name
               FROM google_drive_selections AS s
               JOIN google_connections AS g
                 ON g.user_id = s.owner_user_id
                AND g.google_subject = s.google_subject
               WHERE s.owner_user_id = %s AND s.google_subject = %s
               ORDER BY s.created_at DESC, s.file_id
               LIMIT %s""",
            # Use user ID and “google_subject” in current and max assistant selected docs in the operation started above.
            (user_id, current["google_subject"], MAX_ASSISTANT_SELECTED_DOCS),
        ).fetchall()
    # Save a record with “file_id”, “title”, “source_url” for each row in rows as items.
    items = [
        # Use a record with “file_id”, “title”, “source_url” in the operation started above.
        {
            # Put “file_id” in row in the “file_id” field.
            "file_id": row["file_id"],
            # Put the part of “name” in row from the beginning up to 200 in the “title” field.
            "title": row["name"][:200],
            # Put text combining “https://docs.google.com/document/d/” with quote using “file_id” in row in the “source_url” field.
            "source_url": f"https://docs.google.com/document/d/{quote(row['file_id'], safe='')}/edit",
        }
        # Use row in the operation started above.
        for row in rows
    ]
    # Return a record with “items”, “result_count” to the caller.
    return {"items": items, "result_count": len(items)}


# Resolve exact titles or a single clear typo in an explicitly quoted title.
def matching_selected_drive_titles(message: str, selected_docs: list[dict[str, Any]]) -> set[str]:
    """Resolve exact titles or a single clear typo in an explicitly quoted title."""
    # Standardize.
    def normalize(text: str) -> str:
        # Return join using findall using “\w+”, text prepared for case-insensitive comparison on re on “” to the caller.
        return " ".join(re.findall(r"\w+", text.casefold()))

    # Save text combining normalize using message as normalized.
    normalized = f" {normalize(message)} "
    # Save “file_id” in item and normalize using “title” in item for each item in selected docs where isinstance using “title” from item if present, str as titles.
    titles = [(item["file_id"], normalize(item["title"])) for item in selected_docs
              # Include this condition in the check above.
              if isinstance(item.get("title"), str)]
    # Save file ID for each file ID and title in titles where the length of title is at least 4 and text combining title appears in normalized as exact.
    exact = {file_id for file_id, title in titles if len(title) >= 4 and f" {title} " in normalized}
    # Continue here if exact.
    if exact:
        # Return exact to the caller.
        return exact

    # Save search using “(?:document|doc|file)\s+["'“‘]([^"'”’]+)["'”’]”, message, i from re on re as named.
    named = re.search(r"""(?:document|doc|file)\s+["'“‘]([^"'”’]+)["'”’]""", message, re.I)
    # Continue here if the check for named fails.
    if not named:
        # Return set to the caller.
        return set()
    # Save normalize using item at position 1 in named (counting from zero) as target.
    target = normalize(named[1])
    # Continue here if the length of target is less than 8.
    if len(target) < 8:
        # Return set to the caller.
        return set()
    # Save ratio on sequence matcher using no value, target, title and file ID for each file ID and title in titles where the length of title is at least 8 in sorted order as ranked.
    ranked = sorted(
        # Use ratio on sequence matcher using no value, target, title and file ID for each file ID and title in titles where the length of title is at least 8 in the operation started above.
        ((SequenceMatcher(None, target, title).ratio(), file_id)
         # Use file ID and title in the operation started above.
         for file_id, title in titles if len(title) >= 8),
        # Give this call yes for reverse.
        reverse=True,
    )
    # Continue here if ranked and item at position 0 in item at position 0 in ranked (counting from zero) (counting from zero) is at least 0.85 and the length of ranked equals 1 or item at position 0 in item at position 0 in ranked (counting from zero) (counting from zero) minus item at position 0 in item at position 1 in ranked (counting from zero) (counting from zero) is at least 0.08.
    if ranked and ranked[0][0] >= 0.85 and (len(ranked) == 1 or ranked[0][0] - ranked[1][0] >= 0.08):
        # Return item at position 1 in item at position 0 in ranked (counting from zero) (counting from zero) to the caller.
        return {ranked[0][1]}
    # Return set to the caller.
    return set()


# Retrieve relevant overlapping chunks from this user's selected Docs.
def search_selected_google_docs_for_user(
    # Receive the account record supplied by the caller. Helpers use it to identify the person requesting
    # the action and check their permissions.
    user: dict[str, Any],
    # Accept query as str.
    query: str,
    *,
    # Accept selected file IDs as str in set combined with no value.
    selected_file_ids: set[str] | None = None,
# Use str and any in dict in the operation started above.
) -> dict[str, Any]:
    """Retrieve relevant overlapping chunks from this user's selected Docs.

    The selected library is deliberately small, so P3 can rank fresh Drive
    content on demand without retaining a second copy of private documents.
    Title matches let requests such as "summarize the document X" retrieve the
    named file even when its title words do not appear in the body.
    """
    # Require the grant to open internal documents under a permitted role. The shared permission helper
    # stops this endpoint with HTTP 403 if the account lacks it.
    require_permission(user, DOCUMENT_READ_ROLE)
    # Save term for each term in fromkeys using findall using “[\w'-]{2,}”, query prepared for case-insensitive comparison on re on dict where term is missing from Google doc search stop words as terms.
    terms = [
        # Use term in the operation started above.
        term
        # Use term in the operation started above.
        for term in dict.fromkeys(re.findall(r"[\w'-]{2,}", query.casefold()))
        # Include this condition in the check above.
        if term not in GOOGLE_DOC_SEARCH_STOP_WORDS
    ]
    # Continue here if the opposite of terms and selected file IDs is no value.
    if not terms and selected_file_ids is None:
        # Return a record with “items”, “result_count” to the caller.
        return {"items": [], "result_count": 0}

    # Save “items” in list selected Google docs for user using user as selected docs.
    selected_docs = list_selected_google_docs_for_user(user)["items"]
    # Continue here if selected file IDs is different from no value.
    if selected_file_ids is not None:
        # Save item for each item in selected docs where “file_id” in item appears in selected file IDs as selected docs.
        selected_docs = [
            # Use item in the operation started above.
            item for item in selected_docs if item["file_id"] in selected_file_ids
        ]
    # Start a list named ranked selections.
    ranked_selections: list[tuple[float, dict[str, str]]] = []
    # Save the unique items in terms as query terms.
    query_terms = set(terms)
    # Save matching selected drive titles using query, selected docs as title matches.
    title_matches = matching_selected_drive_titles(query, selected_docs)
    # Repeat these steps for each selection in selected docs.
    for selection in selected_docs:
        # Save the unique items in findall using “[\w'-]{2,}”, “title” in selection prepared for case-insensitive comparison on re as title terms.
        title_terms = set(re.findall(r"[\w'-]{2,}", selection["title"].casefold()))
        # Save 1.0 when “file_id” in selection appears in title matches, otherwise the length of query terms combined with title terms divided by max using 1, the length of query terms as title overlap.
        title_overlap = (
            # Use 1.0 when “file_id” in selection appears in title matches, otherwise the length of query terms combined with title terms divided by max using 1, the length of query terms in the operation started above.
            1.0
            # Include this condition in the check above.
            if selection["file_id"] in title_matches
            # Use the length of query terms combined with title terms divided by max using 1, the length of query terms in the operation started above.
            else len(query_terms & title_terms) / max(1, len(query_terms))
        )
        # Append title overlap and selection to ranked selections.
        ranked_selections.append((title_overlap, selection))
    # Run sort.
    ranked_selections.sort(key=lambda item: (-item[0], item[1]["title"].casefold()))

    # Save item for each item in ranked selections where “file_id” in item at position 1 in item (counting from zero) appears in title matches as named matches.
    named_matches = [item for item in ranked_selections if item[1]["file_id"] in title_matches]
    # Save the part of named matches from the beginning up to 3 when named matches, otherwise the part of ranked selections from the beginning up to max assistant doc search files as candidates.
    candidates = named_matches[:3] if named_matches else ranked_selections[:MAX_ASSISTANT_DOC_SEARCH_FILES]
    # Start a list named matches.
    matches: list[tuple[float, dict[str, str]]] = []
    # Repeat these steps for each title overlap and selection in candidates.
    for title_overlap, selection in candidates:
        # Try the indented steps so the error handling below can respond if something fails.
        try:
            # Save read selected Google doc using “user_id_value” in user, “file_id” in selection as document.
            document = _read_selected_google_doc(
                # Use “user_id_value” in user in the operation started above.
                user["user_id_value"], selection["file_id"]
            )
        # Use this recovery path if HTTP exception occurs.
        except HTTPException as error:
            # Continue here if status code from error equals HTTP 404 not found from status.
            if error.status_code == status.HTTP_404_NOT_FOUND:
                # Skip the rest of these steps and go to the next item.
                continue
            # Pass the same error on to the caller.
            raise

        # Save “body” in document as body.
        body = document["body"]
        # Continue here if the check for body with surrounding spaces removed fails.
        if not body.strip():
            # Skip the rest of these steps and go to the next item.
            continue

        # Start a list named chunks.
        chunks: list[tuple[int, str]] = []
        # Save 0 as cursor.
        cursor = 0
        # Keep repeating while cursor is less than the length of body.
        while cursor < len(body):
            # Save min using the length of body, cursor plus max assistant doc search excerpt as end.
            end = min(len(body), cursor + MAX_ASSISTANT_DOC_SEARCH_EXCERPT)
            # Continue here if end is less than the length of body.
            if end < len(body):
                # Save rfind using the multiline text below, cursor plus 500, end on body as paragraph end.
                paragraph_end = body.rfind("\n", cursor + 500, end)
                # Continue here if paragraph end is greater than cursor.
                if paragraph_end > cursor:
                    # Save paragraph end as end.
                    end = paragraph_end
            # Save join using split on the part of body from cursor up to end on “” as chunk.
            chunk = " ".join(body[cursor:end].split())
            # Continue here if chunk.
            if chunk:
                # Append cursor and chunk to chunks.
                chunks.append((cursor, chunk))
            # Continue here if end is at least the length of body.
            if end >= len(body):
                # Stop going through the remaining items in this loop.
                break
            # Save max using cursor plus 1, end minus 140 as cursor.
            cursor = max(cursor + 1, end - 140)

        # Start a list named scored chunks.
        scored_chunks: list[tuple[float, int, str]] = []
        # Repeat these steps for each position and chunk in chunks.
        for position, chunk in chunks:
            # Save chunk prepared for case-insensitive comparison as folded chunk.
            folded_chunk = chunk.casefold()
            # Save sum using min using 3, count using term on folded chunk for each term in terms as term hits.
            term_hits = sum(min(3, folded_chunk.count(term)) for term in terms)
            # Save sum using term appears in folded chunk for each term in terms as coverage.
            coverage = sum(term in folded_chunk for term in terms)
            # Save coverage times 2.0 plus min using term hits, 8 plus title overlap times 4.0 as score.
            score = coverage * 2.0 + min(term_hits, 8) + title_overlap * 4.0
            # Continue here if coverage or title overlap is at least 0.6.
            if coverage or title_overlap >= 0.60:
                # Append score and position and chunk to scored chunks.
                scored_chunks.append((score, position, chunk))
        # Continue here if the check for scored chunks fails.
        if not scored_chunks:
            # Continue here if selected file IDs is no value.
            if selected_file_ids is None:
                # Skip the rest of these steps and go to the next item.
                continue
            # Save the part of chunks in sorted order from the beginning up to 2 as selected chunks.
            selected_chunks = sorted(chunks, key=lambda item: item[0])[:2]
            # Continue here if the check for selected chunks fails.
            if not selected_chunks:
                # Skip the rest of these steps and go to the next item.
                continue
            # Save join using chunk for each the unused value and chunk in selected chunks on “â€¦” as excerpt.
            excerpt = " â€¦ ".join(chunk for _, chunk in selected_chunks)
            # Save the part of excerpt from the beginning up to max assistant doc search excerpt times 2 as excerpt.
            excerpt = excerpt[: MAX_ASSISTANT_DOC_SEARCH_EXCERPT * 2]
            # Append 0.0 and a record with “file_id”, “title”, “excerpt”, “source_url” to matches.
            matches.append((0.0, {
                # Put “file_id” in document in the “file_id” field.
                "file_id": document["file_id"],
                # Put the part of “title” in document from the beginning up to 200 in the “title” field.
                "title": document["title"][:200],
                # Put excerpt in the “excerpt” field.
                "excerpt": excerpt,
                # Put “source_url” in document in the “source_url” field.
                "source_url": document["source_url"],
            }))
            # Skip the rest of these steps and go to the next item.
            continue

        # Run sort.
        scored_chunks.sort(key=lambda item: (-item[0], item[1]))
        # Start a list named selected chunks.
        selected_chunks: list[tuple[int, str]] = []
        # Continue here if title overlap is at least 0.6.
        if title_overlap >= 0.60:
            # Save the part of chunks in sorted order from the beginning up to 4 as selected chunks.
            selected_chunks = sorted(chunks, key=lambda item: item[0])[:4]
        # Use this path when none of the preceding conditions matched.
        else:
            # Repeat these steps for each score and position and chunk in scored chunks.
            for _score, position, chunk in scored_chunks:
                # Continue here if whether every item meets the check in abs using position minus picked position is greater than max assistant doc search excerpt for each picked position and the unused value in selected chunks.
                if all(abs(position - picked_position) > MAX_ASSISTANT_DOC_SEARCH_EXCERPT for picked_position, _ in selected_chunks):
                    # Append position and chunk to selected chunks.
                    selected_chunks.append((position, chunk))
                # Continue here if the length of selected chunks equals 3.
                if len(selected_chunks) == 3:
                    # Stop going through the remaining items in this loop.
                    break
            # Run sort.
            selected_chunks.sort(key=lambda item: item[0])
        # Save join using chunk for each the unused value and chunk in selected chunks on “…” as excerpt.
        excerpt = " … ".join(chunk for _, chunk in selected_chunks)
        # Save the part of excerpt from the beginning up to max assistant doc search excerpt times 2 as excerpt.
        excerpt = excerpt[: MAX_ASSISTANT_DOC_SEARCH_EXCERPT * 2]
        # Append item at position 0 in item at position 0 in scored chunks (counting from zero) (counting from zero) and a record with “file_id”, “title”, “excerpt”, “source_url” to matches.
        matches.append((scored_chunks[0][0], {
            # Put “file_id” in document in the “file_id” field.
            "file_id": document["file_id"],
            # Put the part of “title” in document from the beginning up to 200 in the “title” field.
            "title": document["title"][:200],
            # Put excerpt in the “excerpt” field.
            "excerpt": excerpt,
            # Put “source_url” in document in the “source_url” field.
            "source_url": document["source_url"],
        }))

    # Run sort.
    matches.sort(key=lambda item: (-item[0], item[1]["title"].casefold()))
    # Save item for each the unused value and item in the part of matches from the beginning up to 3 as items.
    items = [item for _, item in matches[:3]]
    # Return a record with “items”, “result_count” to the caller.
    return {"items": items, "result_count": len(items)}


# Read a bounded excerpt from a file selected by this user under this Google identity.
def read_selected_google_doc_for_user(
    # Accept user as str and any in dict.
    user: dict[str, Any], file_id: str
# Use str and any in dict in the operation started above.
) -> dict[str, Any]:
    """Read a bounded excerpt from a file selected by this user under this Google identity."""
    # Require the grant to open internal documents under a permitted role. The shared permission helper
    # stops this endpoint with HTTP 403 if the account lacks it.
    require_permission(user, DOCUMENT_READ_ROLE)
    # Continue here if the check for fullmatch using file ID on file ID pattern fails.
    if not FILE_ID_PATTERN.fullmatch(file_id):
        # Stop this path by raising a web error response using status code set to 404, detail set to “Document not found.”.
        raise HTTPException(status_code=404, detail="Document not found.")
    # Save read selected Google doc using “user_id_value” in user, file ID as doc.
    doc = _read_selected_google_doc(user["user_id_value"], file_id)
    # Save a record with “file_id”, “title”, “excerpt”, “source_url” as item.
    item = {
        # Put “file_id” in doc in the “file_id” field.
        "file_id": doc["file_id"],
        # Put “title” in doc in the “title” field.
        "title": doc["title"],
        # Put the part of “body” in doc from the beginning up to max assistant doc excerpt in the “excerpt” field.
        "excerpt": doc["body"][:MAX_ASSISTANT_DOC_EXCERPT],
        # Put “source_url” in doc in the “source_url” field.
        "source_url": doc["source_url"],
    }
    # Return a record with “item”, “result_count” to the caller.
    return {"item": item, "result_count": 1}


# Work with credential text.
def _credential_text(value: Any) -> bool:
    # Return isinstance using value, str and whether value counts as true and the opposite of whether any item meets the check in isspace on char for each char in value to the caller.
    return isinstance(value, str) and bool(value) and not any(char.isspace() for char in value)


# Work with token lifetime.
def _token_lifetime(value: Any) -> bool:
    # Return type using value appears in int and float and 0 is less than value is at most 2 combined with 31 to the caller.
    return type(value) in (int, float) and 0 < value <= 2**31


# Accept rotated credentials only after verifying the refreshed access token.
def _refresh_google_grant(
    # Accept refresh token as str.
    refresh_token: str, expected_subject: str, settings: tuple[str, str],
# Use str and any in dict in the operation started above.
) -> dict[str, Any]:
    """Accept rotated credentials only after verifying the refreshed access token."""
    # Save settings as client ID and client secret.
    client_id, client_secret = settings
    # Save form post using token endpoint, a record with “client_id”, “client_secret”, “refresh_token”, “grant_type” as refreshed.
    refreshed = _form_post(
        # Use token endpoint in the operation started above.
        TOKEN_ENDPOINT,
        # Use a record with “client_id”, “client_secret”, “refresh_token”, “grant_type” in the operation started above.
        {"client_id": client_id, "client_secret": client_secret,
         # Put refresh token in the “refresh_token” field.
         "refresh_token": refresh_token, "grant_type": "refresh_token"},
    )
    # Save “access_token” from refreshed if present as access token.
    access_token = refreshed.get("access_token")
    # Continue here if the opposite of credential text using access token or the opposite of token lifetime using “expires_in” from refreshed if present.
    if not _credential_text(access_token) or not _token_lifetime(refreshed.get("expires_in")):
        # Stop this path by raising Google o auth provider error using “invalid_token_response”.
        raise GoogleOAuthProviderError("invalid_token_response")
    # Continue here if “refresh_token” appears in refreshed and the opposite of credential text using “refresh_token” in refreshed.
    if "refresh_token" in refreshed and not _credential_text(refreshed["refresh_token"]):
        # Stop this path by raising Google o auth provider error using “invalid_token_response”.
        raise GoogleOAuthProviderError("invalid_token_response")
    # Continue here if “scope” appears in refreshed and the opposite of isinstance using “scope” in refreshed, str.
    if "scope" in refreshed and not isinstance(refreshed["scope"], str):
        # Stop this path by raising Google o auth provider error using “invalid_token_response”.
        raise GoogleOAuthProviderError("invalid_token_response")
    # Continue here if “sub” from Google JSON using userinfo endpoint, access token if present differs from expected subject.
    if _google_json(USERINFO_ENDPOINT, access_token).get("sub") != expected_subject:
        # Stop this path by raising Google o auth provider error using “identity_mismatch”.
        raise GoogleOAuthProviderError("identity_mismatch")
    # Save “refresh_token” from refreshed, using refresh token when it is missing as “refresh_token” in refreshed.
    refreshed["refresh_token"] = refreshed.get("refresh_token", refresh_token)
    # Return refreshed to the caller.
    return refreshed


# Replace verified tokens.
def _replace_verified_tokens(
    # Accept user ID as uuid.
    user_id: UUID, subject: str, previous_ciphertext: bytes, tokens: dict[str, Any],
    # Accept verified email as str combined with no value.
    *, verified_email: str | None = None, update_email: bool = False,
# Use no value in the operation started above.
) -> None:
    # Open a transaction for the database steps indented below. Related changes are committed together when
    # the block finishes successfully, and an exception leaving the block rolls those changes back.
    with database_session() as connection:
        # Save one result row from the result of running a database update involving Google connections with a group of 6 items as updated.
        updated = connection.execute(
            # Change the matching records in the google_connections table. Return fields from the affected
            # row so the caller can tell whether a change happened. The WHERE conditions decide which rows
            # qualify. The driver receives the values for the placeholders separately from the query text.
            """UPDATE google_connections
               SET token_ciphertext = %s, updated_at = now(),
                   google_email = CASE WHEN %s THEN %s ELSE google_email END
               WHERE user_id = %s AND google_subject = %s AND token_ciphertext = %s
               RETURNING user_id""",
            # Use a group of 6 items in the operation started above.
            (_encrypt_tokens(user_id, tokens), update_email, verified_email,
             # Use user ID in the operation started above.
             user_id, subject, previous_ciphertext),
        ).fetchone()
    # Continue here if updated is no value.
    if updated is None:
        # Stop this path by raising Google o auth provider error using “connection_changed”.
        raise GoogleOAuthProviderError("connection_changed")


# Internal helper for the save tokens step.
def _save_tokens(user_id: UUID, subject: str, email: str | None, tokens: dict[str, Any]) -> None:
    """Internal helper for the save tokens step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    # Open a transaction for the database steps indented below. Related changes are committed together when
    # the block finishes successfully, and an exception leaving the block rolls those changes back.
    with database_session() as connection:
        # Run a database insert involving Google connections.
        connection.execute(
            # Add a row to the google_connections table. Apply the stated update if the insert hits an
            # existing key. The driver receives the values for the placeholders separately from the query
            # text.
            """INSERT INTO google_connections (
                   user_id, google_subject, google_email, token_ciphertext, updated_at)
               VALUES (%s, %s, %s, %s, now())
               ON CONFLICT (user_id) DO UPDATE SET
                   google_subject = EXCLUDED.google_subject,
                   google_email = EXCLUDED.google_email,
                   token_ciphertext = EXCLUDED.token_ciphertext,
                   updated_at = now()""",
            # Use a group of 4 items in the operation started above.
            (user_id, subject, email, _encrypt_tokens(user_id, tokens)),
        )


# Calendar and Drive requests need a short-lived access token. Reuse an unexpired token when its saved
# details match the expected connection. Otherwise use the refresh grant to obtain verified credentials for
# the linked account before continuing.
def _fresh_access_token(
    # Accept user ID as uuid.
    user_id: UUID,
    *,
    # Accept expected Google subject as str combined with no value.
    expected_google_subject: str | None = None,
# Use str and int in tuple in the operation started above.
) -> tuple[str, int]:
    """Internal helper for the fresh access token step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    # Save connection using user ID as row.
    row = _connection(user_id)
    # Continue here if the check for row fails.
    if not row:
        # Stop this path by raising a web error response using status code set to 409, detail set to “Connect a Google account first.”.
        raise HTTPException(status_code=409, detail="Connect a Google account first.")
    # Continue here if expected Google subject is different from no value and “google_subject” in row differs from expected Google subject.
    if expected_google_subject is not None and row["google_subject"] != expected_google_subject:
        # Stop this path by raising a web error response using status code set to 404, detail set to “Document not found.”.
        raise HTTPException(status_code=404, detail="Document not found.")
    # Save decrypt tokens using user ID, “token_ciphertext” in row as tokens.
    tokens = _decrypt_tokens(user_id, row["token_ciphertext"])
    # Save “google_subject” in row as subject.
    subject = row["google_subject"]
    # Save “expires_at” from tokens if present as expires at.
    expires_at = tokens.get("expires_at")
    # Save “access_token” from tokens if present as access token.
    access_token = tokens.get("access_token")
    # Save timestamp on now using utc from timezone on datetime as timestamp.
    timestamp = datetime.now(timezone.utc).timestamp()
    # Continue here if “verified_google_subject” from tokens if present equals subject and credential text using access token and type using expires at appears in int and float and timestamp plus 90 is less than expires at is at most timestamp plus 2 combined with 31.
    if (
        # Use “verified_google_subject” from tokens if present equals subject and credential text using access token and type using expires at appears in int and float and timestamp plus 90 is less than expires at is at most timestamp plus 2 combined with 31 in the operation started above.
        tokens.get("verified_google_subject") == subject
        # Include this condition in the check above.
        and _credential_text(access_token)
        # Include this condition in the check above.
        and type(expires_at) in (int, float)
        # Include this condition in the check above.
        and timestamp + 90 < expires_at <= timestamp + 2**31
    ):
        # Return access token and expires at minus timestamp as a whole number to the caller.
        return access_token, int(expires_at - timestamp)

    # Save OAuth settings as settings.
    settings = _oauth_settings()
    # Save “refresh_token” from tokens if present as refresh token.
    refresh_token = tokens.get("refresh_token")
    # Continue here if the opposite of settings or the opposite of credential text using refresh token.
    if not settings or not _credential_text(refresh_token):
        # Stop this path by raising a web error response using status code set to 409, detail set to “Google authorization expired or was revoked. Reconnect your Google a…”.
        raise HTTPException(
            # Give this call 409 for status code.
            status_code=409,
            # Give this call “Google authorization expired or was revoked. Reconnect your Google a…” for detail.
            detail="Google authorization expired or was revoked. Reconnect your Google account to continue.",
        )
    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Save refresh Google grant using refresh token, subject, settings as refreshed.
        refreshed = _refresh_google_grant(refresh_token, subject, settings)
        # Update refreshed to tokens.
        tokens.update(refreshed)
        # Save subject as “verified_google_subject” in tokens.
        tokens["verified_google_subject"] = subject
        # Save timestamp on now using utc from timezone on datetime plus “expires_in” in refreshed as a number as “expires_at” in tokens.
        tokens["expires_at"] = datetime.now(timezone.utc).timestamp() + float(refreshed["expires_in"])
        # Replace verified tokens using user ID.
        _replace_verified_tokens(user_id, subject, row["token_ciphertext"], tokens)
    # Use this recovery path if Google service error occurs.
    except GoogleServiceError:
        # Stop this path by raising a web error response using status code set to 409, detail set to “Google authorization is unavailable. Reconnect your Google account t…”.
        raise HTTPException(
            # Give this call 409 for status code.
            status_code=409,
            # Give this call “Google authorization is unavailable. Reconnect your Google account t…” for detail.
            detail="Google authorization is unavailable. Reconnect your Google account to continue.",
        # Use no value in the operation started above.
        ) from None
    # Return “access_token” in refreshed and “expires_in” in refreshed as a whole number to the caller.
    return refreshed["access_token"], int(refreshed["expires_in"])


# Check the stored OAuth grant without returning token data to callers.
def _has_granted_scope(user_id: UUID, row: dict[str, Any], scope: str) -> bool:
    """Check the stored OAuth grant without returning token data to callers."""
    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Save decrypt tokens using user ID, “token_ciphertext” in row as tokens.
        tokens = _decrypt_tokens(user_id, row["token_ciphertext"])
    # An earlier check already decided what HTTP response to send. Keep that status and message when
    # passing the error upward.
    except HTTPException:
        # Return no to the caller.
        return False
    # Save “scope” from tokens if present as granted scopes.
    granted_scopes = tokens.get("scope")
    # Return isinstance using granted scopes, str and scope appears in split on granted scopes to the caller.
    return isinstance(granted_scopes, str) and scope in granted_scopes.split()


# Revoke a Google grant without retaining provider response content.
def _revoke_refresh_token(refresh_token: str) -> bool:
    """Revoke a Google grant without retaining provider response content."""
    # Save URL request using revoke endpoint as request.
    request = URLRequest(
        # Use revoke endpoint in the operation started above.
        REVOKE_ENDPOINT,
        # Give this call encode using “utf-8” on urlencode using a record with “token” for data.
        data=urlencode({"token": refresh_token}).encode("utf-8"),
        # Give this call “POST” for method.
        method="POST",
        # Give this call a record with “Content-Type” for headers.
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Open or temporarily use urlopen using request as response for the indented steps, then clean up on exit.
        with urlopen(request, timeout=15) as response:
            # Return status from response equals 200 to the caller.
            return response.status == 200
    # Use this recovery path if HTTP error occurs.
    except HTTPError as error:
        # Continue here if code from error equals 400.
        if error.code == 400:
            # Try the indented steps so the error handling below can respond if something fails.
            try:
                # Save loads using decode using “utf-8” on read on error on JSON as response body.
                response_body = json.loads(error.read().decode("utf-8"))
            # Use this recovery path if unicode decode error and JSON decode error from JSON occurs.
            except (UnicodeDecodeError, json.JSONDecodeError):
                # Return no to the caller.
                return False
            # Return isinstance using response body, dict and “error” from response body if present equals “invalid_token” to the caller.
            return isinstance(response_body, dict) and response_body.get("error") == "invalid_token"
        # Return no to the caller.
        return False
    # Use this recovery path if URL error and timeout error and os error occurs.
    except (URLError, TimeoutError, OSError):
        # Return no to the caller.
        return False


# Internal helper for the safe google failure step.
def _safe_google_failure(error: Exception) -> HTTPException:
    """Internal helper for the safe google failure step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    # Continue here if isinstance using error, Google authorization error.
    if isinstance(error, GoogleAuthorizationError):
        # Return a web error response using status code set to HTTP 409 conflict from status, detail set to “Google authorization expired or was revoked. Reconnect your Google a…” to the caller.
        return HTTPException(
            # Give this call HTTP 409 conflict from status for status code.
            status_code=status.HTTP_409_CONFLICT,
            # Give this call “Google authorization expired or was revoked. Reconnect your Google a…” for detail.
            detail="Google authorization expired or was revoked. Reconnect your Google account to continue.",
        )
    # Return a web error response using status code set to HTTP 502 bad gateway from status, detail set to “Google could not complete the request. Try again or reconnect your a…” to the caller.
    return HTTPException(
        # Give this call HTTP 502 bad gateway from status for status code.
        status_code=status.HTTP_502_BAD_GATEWAY,
        # Give this call “Google could not complete the request. Try again or reconnect your a…” for detail.
        detail="Google could not complete the request. Try again or reconnect your account.",
    )


# Connect GET /google/status to the handler below. GET is the HTTP method the browser uses here to retrieve
# information or open a view.
@router.get("/status")
# Handle the google status operation exposed by this module.
def google_status(user: CurrentUser) -> dict[str, Any]:
    """Handle the google status operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    # Save connection using “user_id_value” in user as row.
    row = _connection(user["user_id_value"])
    # Save whether row and the opposite of has granted scope using “user_id_value” in user, row, drive scope counts as true as drive scope missing.
    drive_scope_missing = bool(
        # Use row and the opposite of has granted scope using “user_id_value” in user, row, drive scope in the operation started above.
        row and not _has_granted_scope(user["user_id_value"], row, DRIVE_SCOPE)
    )
    # Save whether row and the opposite of has granted scope using “user_id_value” in user, row, calendar scope counts as true as calendar scope missing.
    calendar_scope_missing = bool(
        # Use row and the opposite of has granted scope using “user_id_value” in user, row, calendar scope in the operation started above.
        row and not _has_granted_scope(user["user_id_value"], row, CALENDAR_SCOPE)
    )
    # Return a record with “oauth_configured”, “picker_configured”, “picker_disabled_reason”, “connected” and more fields to the caller.
    return {
        # Put OAuth settings is different from no value in the “oauth_configured” field.
        "oauth_configured": _oauth_settings() is not None,
        # Put no in the “picker_configured” field.
        "picker_configured": False,
        # Put “Google Picker remains disabled; P3 lists Drive files through the ser…” in the “picker_disabled_reason” field.
        "picker_disabled_reason": "Google Picker remains disabled; P3 lists Drive files through the server-side connection.",
        # Put row is different from no value in the “connected” field.
        "connected": row is not None,
        # Put “google_email” in row when row, otherwise no value in the “account_email” field.
        "account_email": row["google_email"] if row else None,
        # Put drive scope missing in the “drive_scope_missing” field.
        "drive_scope_missing": drive_scope_missing,
        # Put calendar scope missing in the “calendar_scope_missing” field.
        "calendar_scope_missing": calendar_scope_missing,
    }


# Connect GET /google/oauth/start to the handler below. GET is the HTTP method the browser uses here to
# retrieve information or open a view.
@router.get("/oauth/start")
# OAuth is the process in which Google asks a user to grant the app specific access. Generate a short-lived
# challenge, save it with the current P3 account in the session, and send the browser to Google’s consent
# page. Google returns that challenge along with its response.
def start_google_oauth(request: Request, user: CurrentUser) -> RedirectResponse:
    """Handle the start google oauth operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    # Save OAuth settings as settings.
    settings = _oauth_settings()
    # Continue here if the check for settings fails.
    if not settings:
        # Stop this path by raising a web error response using status code set to 503, detail set to “Google OAuth is not configured for this app.”.
        raise HTTPException(status_code=503, detail="Google OAuth is not configured for this app.")
    # Generate an unpredictable challenge for this connection attempt. The callback has to return the same
    # value so the app can tie Google’s response to the attempt this browser started.
    state = secrets.token_urlsafe(36)
    # Save a record with “state”, “user_id”, “created_at” as “google_oauth_state” in session from request.
    request.session["google_oauth_state"] = {
        # Put state in the “state” field.
        "state": state,
        # Put “user_id_value” in user as text in the “user_id” field.
        "user_id": str(user["user_id_value"]),
        # Put timestamp on now using utc from timezone on datetime as a whole number in the “created_at” field.
        "created_at": int(datetime.now(timezone.utc).timestamp()),
    }
    # Save a record with “client_id”, “redirect_uri”, “response_type”, “scope” and more fields as parameters.
    parameters = {
        # Put item at position 0 in settings (counting from zero) in the “client_id” field.
        "client_id": settings[0],
        # Put redirect uri in the “redirect_uri” field.
        "redirect_uri": REDIRECT_URI,
        # Put “code” in the “response_type” field.
        "response_type": "code",
        # Put join using OAuth scopes on “” in the “scope” field.
        "scope": " ".join(OAUTH_SCOPES),
        # Put state in the “state” field.
        "state": state,
        # Put “offline” in the “access_type” field.
        "access_type": "offline",
        # Put “consent” in the “prompt” field.
        "prompt": "consent",
        # Put “true” in the “include_granted_scopes” field.
        "include_granted_scopes": "true",
    }
    # Save redirect response using text combining “?” with authorization endpoint, urlencode using parameters as response.
    response = RedirectResponse(f"{AUTHORIZATION_ENDPOINT}?{urlencode(parameters)}", status_code=303)
    # Save “no-store” as “Cache-Control” in headers from response.
    response.headers["Cache-Control"] = "no-store"
    # Save “no-referrer” as “Referrer-Policy” in headers from response.
    response.headers["Referrer-Policy"] = "no-referrer"
    # Return response to the caller.
    return response


# Connect GET /google/oauth/callback to the handler below. GET is the HTTP method the browser uses here to
# retrieve information or open a view.
@router.get("/oauth/callback")
# Continue when Google redirects the browser back. Match the challenge, time and local account before
# sending the authorization code to Google’s token endpoint. Check the permissions Google granted and the
# account it identified. Save verified credentials only after those checks.
def google_oauth_callback(
    # Receive FastAPI’s request object. It gives the handler access to the browser’s session, incoming
    # headers and the tracking data set by middleware.
    request: Request,
    # Have FastAPI run the protected-session lookup before calling this route. The account passed here
    # comes from the server’s database and session check.
    user: CurrentUser,
    # Accept code as str combined with no value.
    code: str | None = None,
    # Accept state as str combined with no value.
    state: str | None = None,
    # Accept error as str combined with no value.
    error: str | None = None,
# Use redirect response in the operation started above.
) -> RedirectResponse:
    """Handle the google oauth callback operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    # Read and remove the saved challenge from the session. Removing it immediately stops this callback
    # from reusing the same stored challenge later.
    stored = request.session.pop("google_oauth_state", None)
    # Continue here if the opposite of isinstance using stored, dict or the opposite of isinstance using state, str.
    if not isinstance(stored, dict) or not isinstance(state, str):
        # Return OAuth failure redirect using “state_validation”, “invalid_callback” to the caller.
        return _oauth_failure_redirect("state_validation", "invalid_callback")
    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Save “created_at” from stored, using 0 when it is missing as a whole number as created at.
        created_at = int(stored.get("created_at", 0))
    # Use this recovery path if type error and value error occurs.
    except (TypeError, ValueError):
        # Save 0 as created at.
        created_at = 0
    # Save timestamp on now using utc from timezone on datetime as a whole number minus created at as state age.
    state_age = int(datetime.now(timezone.utc).timestamp()) - created_at
    # Save isinstance using “state” from stored if present, str and compare digest using “state” in stored, state on hmac and “user_id” from stored if present equals “user_id_value” in user as text and 0 is at most state age is at most 600 as valid state.
    valid_state = (
        # Use isinstance using “state” from stored if present, str and compare digest using “state” in stored, state on hmac and “user_id” from stored if present equals “user_id_value” in user as text and 0 is at most state age is at most 600 in the operation started above.
        isinstance(stored.get("state"), str)
        # Include this condition in the check above.
        and hmac.compare_digest(stored["state"], state)
        # Require the current local account to match the account that started Google authorization.
        and stored.get("user_id") == str(user["user_id_value"])
        # Accept the challenge only when it was created within the last ten minutes. A negative age also
        # fails the check.
        and 0 <= state_age <= 600
    )
    # Save OAuth settings as settings.
    settings = _oauth_settings()
    # Continue here if the check for valid state fails.
    if not valid_state:
        # Return OAuth failure redirect using “state_validation”, “invalid_or_expired_state” to the caller.
        return _oauth_failure_redirect("state_validation", "invalid_or_expired_state")
    # Continue here if error.
    if error:
        # Save safe OAuth error code using error as safe error.
        safe_error = _safe_oauth_error_code(error)
        # Continue here if safe error equals “access_denied”.
        if safe_error == "access_denied":
            # Return redirect response using “/?google=cancelled#calendar” to the caller.
            return RedirectResponse(
                # Use “/?google=cancelled#calendar” in the operation started above.
                "/?google=cancelled#calendar",
                # Give this call 303 for status code.
                status_code=303,
                # Give this call a record with “Cache-Control” for headers.
                headers={"Cache-Control": "no-store"},
            )
        # Return OAuth failure redirect using “callback”, safe error to the caller.
        return _oauth_failure_redirect("callback", safe_error)
    # Continue here if the check for settings fails.
    if not settings:
        # Return OAuth failure redirect using “callback”, “oauth_not_configured” to the caller.
        return _oauth_failure_redirect("callback", "oauth_not_configured")
    # Continue here if the check for code fails.
    if not code:
        # Return OAuth failure redirect using “callback”, “missing_code” to the caller.
        return _oauth_failure_redirect("callback", "missing_code")

    # Save settings as client ID and client secret.
    client_id, client_secret = settings
    # Save “token_exchange” as stage.
    stage = "token_exchange"
    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Save form post using token endpoint, a record with “code”, “client_id”, “client_secret”, “redirect_uri” and more fields as token result.
        token_result = _form_post(
            # Use token endpoint in the operation started above.
            TOKEN_ENDPOINT,
            # Use a record with “code”, “client_id”, “client_secret”, “redirect_uri” and more fields in the operation started above.
            {
                # Put code in the “code” field.
                "code": code,
                # Put client ID in the “client_id” field.
                "client_id": client_id,
                # Put client secret in the “client_secret” field.
                "client_secret": client_secret,
                # Put redirect uri in the “redirect_uri” field.
                "redirect_uri": REDIRECT_URI,
                # Put “authorization_code” in the “grant_type” field.
                "grant_type": "authorization_code",
            },
        )
        # Save “token_validation” as stage.
        stage = "token_validation"
        # Read Google’s short-lived credential for calling its APIs. The callback verifies it before using
        # it.
        access_token = token_result.get("access_token")
        # Save “expires_in” from token result if present as expires in.
        expires_in = token_result.get("expires_in")
        # Continue here if the opposite of credential text using access token or the opposite of token lifetime using expires in.
        if not _credential_text(access_token) or not _token_lifetime(expires_in):
            # Return OAuth failure redirect using stage, “invalid_token_response” to the caller.
            return _oauth_failure_redirect(stage, "invalid_token_response")
        # Save “scope_validation” as stage.
        stage = "scope_validation"
        # Read the permissions Google reports granting. A scope names particular access, such as reading
        # Drive files or using the primary Calendar.
        granted_scopes = token_result.get("scope")
        # Continue here if granted scopes is no value.
        if granted_scopes is None:
            # Save the unique items in OAuth scopes as granted scope set.
            granted_scope_set = set(OAUTH_SCOPES)
        # If the previous checks failed, try this case when isinstance using granted scopes, str.
        elif isinstance(granted_scopes, str):
            # Save the unique items in split on granted scopes as granted scope set.
            granted_scope_set = set(granted_scopes.split())
        # Use this path when none of the preceding conditions matched.
        else:
            # Return OAuth failure redirect using stage, “invalid_token_response” to the caller.
            return _oauth_failure_redirect(stage, "invalid_token_response")

        # Continue here if userinfo email scope appears in granted scope set.
        if USERINFO_EMAIL_SCOPE in granted_scope_set:
            # Add “email” to granted scope set.
            granted_scope_set.add("email")
        # Save calendar scope is missing from granted scope set as missing calendar scope.
        missing_calendar_scope = CALENDAR_SCOPE not in granted_scope_set
        # Save drive scope is missing from granted scope set as missing drive scope.
        missing_drive_scope = DRIVE_SCOPE not in granted_scope_set
        # Save “openid” is missing from granted scope set as missing identity scope.
        missing_identity_scope = "openid" not in granted_scope_set
        # Continue here if missing calendar scope or missing drive scope or missing identity scope.
        if missing_calendar_scope or missing_drive_scope or missing_identity_scope:
            # Continue here if missing calendar scope and missing drive scope.
            if missing_calendar_scope and missing_drive_scope:
                # Save “calendar_and_drive_scopes_missing” as reason.
                reason = "calendar_and_drive_scopes_missing"
            # If the previous checks failed, try this case when missing calendar scope.
            elif missing_calendar_scope:
                # Save “calendar_scope_missing” as reason.
                reason = "calendar_scope_missing"
            # If the previous checks failed, try this case when missing drive scope.
            elif missing_drive_scope:
                # Save “drive_scope_missing” as reason.
                reason = "drive_scope_missing"
            # Use this path when none of the preceding conditions matched.
            else:
                # Save “identity_scope_missing” as reason.
                reason = "identity_scope_missing"
            # Return OAuth failure redirect using stage, reason to the caller.
            return _oauth_failure_redirect(stage, reason)
        # Save join using granted scope set in sorted order on “” as “scope” in token result.
        token_result["scope"] = " ".join(sorted(granted_scope_set))
        # Save “userinfo” as stage.
        stage = "userinfo"
        # Ask Google which account owns this credential. Use the provider’s stable account identifier when
        # binding it to a P3 user.
        user_info = _google_json(USERINFO_ENDPOINT, access_token)
        # Save “sub” from user info if present as subject.
        subject = user_info.get("sub")
        # Continue here if the opposite of credential text using subject or the length of subject is greater than 255.
        if not _credential_text(subject) or len(subject) > 255:
            # Return OAuth failure redirect using stage, “invalid_userinfo” to the caller.
            return _oauth_failure_redirect(stage, "invalid_userinfo")
        # Save “email” from user info if present as email.
        email = user_info.get("email")
        # Continue here if the opposite of isinstance using email, str or the length of email is greater than 254.
        if not isinstance(email, str) or len(email) > 254:
            # Start with an empty value for email.
            email = None

        # Save “refresh_token” as stage.
        stage = "refresh_token"
        # Take the signed-in user’s database ID from the checked account object. The database uses this
        # value to identify the person doing the action.
        user_id = user["user_id_value"]
        # Start with an empty value for retained from.
        retained_from = None
        # Save “refresh_token” from token result if present as refresh token.
        refresh_token = token_result.get("refresh_token")
        # Continue here if refresh token is no value.
        if refresh_token is None:
            # Save connection using user ID as old.
            old = _connection(user_id)
            # Continue here if the opposite of old or “google_subject” in old differs from subject.
            if not old or old["google_subject"] != subject:
                # Return OAuth failure redirect using stage, “missing_refresh_token” to the caller.
                return _oauth_failure_redirect(stage, "missing_refresh_token")
            # Remember which encrypted credential record was read. The later conditional update can detect
            # if another request changed that record during reconnect.
            retained_from = old["token_ciphertext"]
            # Save decrypt tokens using user ID, retained from as old tokens.
            old_tokens = _decrypt_tokens(user_id, retained_from)
            # Save “refresh_token” from old tokens if present as refresh token.
            refresh_token = old_tokens.get("refresh_token")
            # Continue here if the check for credential text using refresh token fails.
            if not _credential_text(refresh_token):
                # Return OAuth failure redirect using stage, “missing_refresh_token” to the caller.
                return _oauth_failure_redirect(stage, "missing_refresh_token")
            # Save refresh Google grant using refresh token, subject, settings as verified.
            verified = _refresh_google_grant(refresh_token, subject, settings)
            # Save “refresh_token” in verified as refresh token.
            refresh_token = verified["refresh_token"]
        # If the previous checks failed, try this case when the check for credential text using refresh token fails.
        elif not _credential_text(refresh_token):
            # Return OAuth failure redirect using stage, “invalid_token_response” to the caller.
            return _oauth_failure_redirect(stage, "invalid_token_response")
        # Save refresh token as “refresh_token” in token result.
        token_result["refresh_token"] = refresh_token
        # Save subject as “verified_google_subject” in token result.
        token_result["verified_google_subject"] = subject
        # Save timestamp on now using utc from timezone on datetime plus expires in as a number as “expires_at” in token result.
        token_result["expires_at"] = datetime.now(timezone.utc).timestamp() + float(expires_in)
        # Save “token_persistence” as stage.
        stage = "token_persistence"
        # Continue here if retained from is no value.
        if retained_from is None:
            # Save tokens using user ID.
            _save_tokens(user_id, subject, email, token_result)
        # Use this path when none of the preceding conditions matched.
        else:
            # Replace verified tokens.
            _replace_verified_tokens(
                # Use user ID in the operation started above.
                user_id, subject, retained_from, token_result,
                # Give this call email for verified email.
                verified_email=email, update_email=True,
            )
    # Use this recovery path if Google o auth provider error occurs.
    except GoogleOAuthProviderError as exception:
        # Return OAuth failure redirect using stage, reason code from exception to the caller.
        return _oauth_failure_redirect(stage, exception.reason_code)
    # Use this recovery path if Google service error occurs.
    except GoogleServiceError as exception:
        # Save cause from exception as cause.
        cause = exception.__cause__
        # Save reason from cause when isinstance using cause, URL error, otherwise cause as network cause.
        network_cause = cause.reason if isinstance(cause, URLError) else cause
        # Continue here if isinstance using network cause, ssl cert verification error from ssl.
        if isinstance(network_cause, ssl.SSLCertVerificationError):
            # Save “tls_certificate_verification_failed” as reason.
            reason = "tls_certificate_verification_failed"
        # If the previous checks failed, try this case when isinstance using network cause, timeout error and os error.
        elif isinstance(network_cause, (TimeoutError, OSError)):
            # Save “google_network_error” as reason.
            reason = "google_network_error"
        # If the previous checks failed, try this case when isinstance using cause, unicode decode error and JSON decode error from JSON.
        elif isinstance(cause, (UnicodeDecodeError, json.JSONDecodeError)):
            # Save “provider_response_invalid” as reason.
            reason = "provider_response_invalid"
        # Use this path when none of the preceding conditions matched.
        else:
            # Save “userinfo_failed” when stage equals “userinfo”, otherwise “token_exchange_failed” as reason.
            reason = "userinfo_failed" if stage == "userinfo" else "token_exchange_failed"
        # Return OAuth failure redirect using stage, reason to the caller.
        return _oauth_failure_redirect(stage, reason)
    # Use this recovery path if a group of 4 items occurs.
    except (HTTPException, RuntimeError, ValueError, TypeError):
        # Return OAuth failure redirect using stage, “callback_failed” to the caller.
        return _oauth_failure_redirect(stage, "callback_failed")
    # Use this recovery path if exception occurs.
    except Exception:
        # Return OAuth failure redirect using stage, “token_persistence_failed” when stage equals “token_persistence”, otherwise “callback_failed” to the caller.
        return _oauth_failure_redirect(stage, "token_persistence_failed" if stage == "token_persistence" else "callback_failed")

    # Return redirect response using “/?google=connected#calendar” to the caller.
    return RedirectResponse("/?google=connected#calendar", status_code=303, headers={"Cache-Control": "no-store"})


# Connect POST /google/disconnect to the handler below. POST is the HTTP method the client uses here to
# submit information or request an action.
@router.post("/disconnect")
# Handle the disconnect google operation exposed by this module.
def disconnect_google(
    # Receive FastAPI’s request object. It gives the handler access to the browser’s session, incoming
    # headers and the tracking data set by middleware.
    request: Request,
    # Have FastAPI run the protected-session lookup before calling this route. The account passed here
    # comes from the server’s database and session check.
    user: CurrentUser,
    # Tell FastAPI to read this input from the X-CSRF-Token request header. None represents a missing
    # header, which the request-token check can reject.
    x_csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
# Use str and bool in dict in the operation started above.
) -> dict[str, bool]:
    """Handle the disconnect google operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    # Compare the form’s X-CSRF-Token header with the token in this browser session. Stop before changing
    # data if the header is missing or does not match.
    require_csrf(request, x_csrf_token)
    # Save connection using “user_id_value” in user as row.
    row = _connection(user["user_id_value"])
    # Mark access revoked as false for the checks that follow.
    access_revoked = False
    # Continue here if row.
    if row:
        # Try the indented steps so the error handling below can respond if something fails.
        try:
            # Save decrypt tokens using “user_id_value” in user, “token_ciphertext” in row as tokens.
            tokens = _decrypt_tokens(user["user_id_value"], row["token_ciphertext"])
        # An earlier check already decided what HTTP response to send. Keep that status and message when
        # passing the error upward.
        except HTTPException:
            # Start a lookup table named tokens.
            tokens = {}
        # Save “refresh_token” from tokens if present as refresh token.
        refresh_token = tokens.get("refresh_token")
        # Continue here if “verified_google_subject” from tokens if present equals “google_subject” in row and credential text using refresh token.
        if tokens.get("verified_google_subject") == row["google_subject"] and _credential_text(refresh_token):
            # Save revoke refresh token using refresh token as access revoked.
            access_revoked = _revoke_refresh_token(refresh_token)
    # Open a transaction for the database steps indented below. Related changes are committed together when
    # the block finishes successfully, and an exception leaving the block rolls those changes back.
    with database_session() as connection:
        # Run “DELETE FROM google_drive_selections WHERE owner_user_id = %s”.
        connection.execute(
            # Remove the matching records from the google_drive_selections table. The WHERE conditions
            # decide which rows qualify. The driver receives the values for the placeholders separately
            # from the query text.
            "DELETE FROM google_drive_selections WHERE owner_user_id = %s",
            # Use “user_id_value” in user in the operation started above.
            (user["user_id_value"],),
        )
        # Run “DELETE FROM google_connections WHERE user_id = %s”.
        connection.execute(
            # Remove the matching records from the google_connections table. The WHERE conditions decide
            # which rows qualify. The driver receives the values for the placeholders separately from the
            # query text.
            "DELETE FROM google_connections WHERE user_id = %s",
            # Use “user_id_value” in user in the operation started above.
            (user["user_id_value"],),
        )
    # Return a record with “disconnected”, “google_access_revoked” to the caller.
    return {"disconnected": True, "google_access_revoked": access_revoked}


# Connect POST /google/picker-token to the handler below. POST is the HTTP method the client uses here to
# submit information or request an action.
@router.post("/picker-token")
# Reject the legacy Picker token route without returning any OAuth token.
def google_picker_token(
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
    """Reject the legacy Picker token route without returning any OAuth token."""
    # Compare the form’s X-CSRF-Token header with the token in this browser session. Stop before changing
    # data if the header is missing or does not match.
    require_csrf(request, x_csrf_token)
    # Require the grant to open internal documents under a permitted role. The shared permission helper
    # stops this endpoint with HTTP 403 if the account lacks it.
    require_permission(user, DOCUMENT_READ_ROLE)
    # Stop this path by raising a web error response using status code set to 503, detail set to “Google Picker is disabled because it requires sending an access toke…”.
    raise HTTPException(
        # Give this call 503 for status code.
        status_code=503,
        # Give this call “Google Picker is disabled because it requires sending an access toke…” for detail.
        detail="Google Picker is disabled because it requires sending an access token to the browser.",
    )


# Connect GET /google/calendar/events to the handler below. GET is the HTTP method the browser uses here to
# retrieve information or open a view.
@router.get("/calendar/events")
# Handle the calendar events operation exposed by this module.
def calendar_events(
    # Have FastAPI run the protected-session lookup before calling this route. The account passed here
    # comes from the server’s database and session check.
    user: CurrentUser,
    # Accept time min as datetime.
    time_min: datetime = Query(alias="timeMin"),
    # Accept time max as datetime.
    time_max: datetime = Query(alias="timeMax"),
# Use str and str and any in dict in list in dict in the operation started above.
) -> dict[str, list[dict[str, Any]]]:
    """Handle the calendar events operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    # Return a record with “items” to the caller.
    return {"items": read_calendar_events_for_user(user["user_id_value"], time_min, time_max)}


# Read bounded events for one P3 user's connected primary calendar and exact range.
def read_calendar_events_for_user(
    # Accept user ID as uuid.
    user_id: UUID,
    # Accept time min as datetime.
    time_min: datetime,
    # Accept time max as datetime.
    time_max: datetime,
    *,
    # Accept event limit as int.
    event_limit: int = 250,
# Use str and any in dict in list in the operation started above.
) -> list[dict[str, Any]]:
    """Read bounded events for one P3 user's connected primary calendar and exact range."""
    # Continue here if tzinfo from time min is no value or tzinfo from time max is no value or time min is at least time max.
    if time_min.tzinfo is None or time_max.tzinfo is None or time_min >= time_max:
        # Stop this path by raising a web error response using status code set to 422, detail set to “A valid calendar date range is required.”.
        raise HTTPException(status_code=422, detail="A valid calendar date range is required.")
    # Continue here if time max minus time min is greater than timedelta using days set to 93.
    if time_max - time_min > timedelta(days=93):
        # Stop this path by raising a web error response using status code set to 422, detail set to “Calendar ranges are limited to 93 days.”.
        raise HTTPException(status_code=422, detail="Calendar ranges are limited to 93 days.")
    # Continue here if the check for 1 is at most event limit is at most 250 fails.
    if not 1 <= event_limit <= 250:
        # Stop this path by raising value error using “event_limit must be between 1 and 250”.
        raise ValueError("event_limit must be between 1 and 250")
    # Save fresh access token using user ID as access token and the unused value.
    access_token, _ = _fresh_access_token(user_id)
    # Save a record with “timeMin”, “timeMax”, “maxResults”, “singleEvents” and more fields as parameters.
    parameters = {
        # Put replace using “+00:00”, “Z” on isoformat on astimezone using utc from timezone on time min in the “timeMin” field.
        "timeMin": time_min.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
        # Put replace using “+00:00”, “Z” on isoformat on astimezone using utc from timezone on time max in the “timeMax” field.
        "timeMax": time_max.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
        # Put min using event limit, 100 as text in the “maxResults” field.
        "maxResults": str(min(event_limit, 100)),
        # Put “true” in the “singleEvents” field.
        "singleEvents": "true",
        # Put “startTime” in the “orderBy” field.
        "orderBy": "startTime",
        # Put “false” in the “showDeleted” field.
        "showDeleted": "false",
        # Put “items(id,summary,start,end,status),nextPageToken” in the “fields” field.
        "fields": "items(id,summary,start,end,status),nextPageToken",
    }
    # Start a list named items.
    items: list[dict[str, Any]] = []
    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Repeat these steps for each the unused value in range using 3.
        for _ in range(3):
            # Save Google JSON using text combining “/calendars/primary/events?” with calendar API, urlencode using parameters, access token as result.
            result = _google_json(f"{CALENDAR_API}/calendars/primary/events?{urlencode(parameters)}", access_token)
            # Repeat these steps for each item in “items” from result, using an empty list when it is missing.
            for item in result.get("items", []):
                # Continue here if the length of items is at least event limit.
                if len(items) >= event_limit:
                    # Stop going through the remaining items in this loop.
                    break
                # Continue here if “status” from item if present equals “cancelled”.
                if item.get("status") == "cancelled":
                    # Skip the rest of these steps and go to the next item.
                    continue
                # Save “start” from item if present or an empty lookup table as start.
                start = item.get("start") or {}
                # Save “end” from item if present or an empty lookup table as end.
                end = item.get("end") or {}
                # Append a record with “id”, “summary”, “start”, “end” and more fields to items.
                items.append(
                    # Use a record with “id”, “summary”, “start”, “end” and more fields in the operation started above.
                    {
                        # Put “id” from item if present in the “id” field.
                        "id": item.get("id"),
                        # Put “summary” from item if present or “(No title)” in the “summary” field.
                        "summary": item.get("summary") or "(No title)",
                        # Put “dateTime” from start if present or “date” from start if present in the “start” field.
                        "start": start.get("dateTime") or start.get("date"),
                        # Put “dateTime” from end if present or “date” from end if present in the “end” field.
                        "end": end.get("dateTime") or end.get("date"),
                        # Put “date” appears in start and “dateTime” is missing from start in the “all_day” field.
                        "all_day": "date" in start and "dateTime" not in start,
                    }
                )
            # Continue here if the length of items is at least event limit.
            if len(items) >= event_limit:
                # Stop going through the remaining items in this loop.
                break
            # Save “nextPageToken” from result if present as next page.
            next_page = result.get("nextPageToken")
            # Continue here if the check for isinstance using next page, str fails.
            if not isinstance(next_page, str):
                # Stop going through the remaining items in this loop.
                break
            # Save next page as “pageToken” in parameters.
            parameters["pageToken"] = next_page
    # Use this recovery path if Google service error occurs.
    except GoogleServiceError as error:
        # Stop this path by raising safe Google failure using error.
        raise _safe_google_failure(error) from error
    # Return the part of items from the beginning up to event limit to the caller.
    return items[:event_limit]


# Work with audit calendar event create.
def _audit_calendar_event_create(
    # Receive FastAPI’s request object. It gives the handler access to the browser’s session, incoming
    # headers and the tracking data set by middleware.
    request: Request,
    # Receive the account record supplied by the caller. Helpers use it to identify the person requesting
    # the action and check their permissions.
    user: dict[str, Any],
    *,
    # Accept outcome as str.
    outcome: str,
    # Accept result count as int.
    result_count: int,
    # Accept reason code as str combined with no value.
    reason_code: str | None = None,
    # Accept completed draft ID as uuid combined with no value.
    completed_draft_id: UUID | None = None,
# Use no value in the operation started above.
) -> None:
    # Read the tracking ID attached by the request middleware. Related audit entries can use this ID to
    # show which work came from the same HTTP request.
    correlation_id = getattr(request.state, "correlation_id", None)
    # Check that request tracking is present before proceeding. This action needs a valid tracking ID to
    # associate its audit events with the original request.
    if not isinstance(correlation_id, UUID):
        # Save a standard unique ID using bytes set to token bytes using 16 on secrets, version set to 4 as correlation ID.
        correlation_id = UUID(bytes=secrets.token_bytes(16), version=4)
    # Open a transaction for the database steps indented below. Related changes are committed together when
    # the block finishes successfully, and an exception leaving the block rolls those changes back.
    with database_session() as connection:
        # Continue here if completed draft ID is different from no value.
        if completed_draft_id is not None:
            # Run a database update involving calendar event approvals.
            connection.execute(
                # Change the matching records in the calendar_event_approvals table. The WHERE conditions
                # decide which rows qualify. The driver receives the values for the placeholders separately
                # from the query text.
                """UPDATE calendar_event_approvals SET completed_at = now()
                   WHERE draft_id = %s AND owner_user_id = %s AND consumed_at IS NOT NULL""",
                # Use completed draft ID and “user_id_value” in user in the operation started above.
                (completed_draft_id, user["user_id_value"]),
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
            # Give this call “google.calendar.create” for operation key.
            operation_key="google.calendar.create",
            # Give this call outcome for outcome.
            outcome=outcome,  # type: ignore[arg-type]
            # Give this call result count for result count.
            result_count=result_count,
            # Give this call reason code for reason code.
            reason_code=reason_code,  # type: ignore[arg-type]
        )


# Validate calendar event.
def _validate_calendar_event(payload: GoogleCalendarEventCreate) -> None:
    # Continue here if tzinfo from start from payload is no value or tzinfo from end from payload is no value or start from payload is at least end from payload or end from payload minus start from payload is greater than timedelta using hours set to 12 or start from payload is less than now using utc from timezone on datetime minus timedelta using minutes set to 5.
    if (
        # Use tzinfo from start from payload is no value or tzinfo from end from payload is no value or start from payload is at least end from payload or end from payload minus start from payload is greater than timedelta using hours set to 12 or start from payload is less than now using utc from timezone on datetime minus timedelta using minutes set to 5 in the operation started above.
        payload.start.tzinfo is None
        # Include this condition in the check above.
        or payload.end.tzinfo is None
        # Include this condition in the check above.
        or payload.start >= payload.end
        # Give this call 12 for hours.
        or payload.end - payload.start > timedelta(hours=12)
        # Give this call 5 for minutes.
        or payload.start < datetime.now(timezone.utc) - timedelta(minutes=5)
    ):
        # Stop this path by raising a web error response using status code set to 422, detail set to “Choose a valid future event time no longer than 12 hours.”.
        raise HTTPException(status_code=422, detail="Choose a valid future event time no longer than 12 hours.")
    # Save email with surrounding spaces removed in lowercase for each email in attendees from payload as attendees.
    attendees = [email.strip().lower() for email in payload.attendees]
    # Continue here if the length of the unique items in attendees differs from the length of attendees or whether any item meets the check in the opposite of fullmatch using email on email address pattern for each email in attendees.
    if (
        # Use the length of the unique items in attendees differs from the length of attendees or whether any item meets the check in the opposite of fullmatch using email on email address pattern for each email in attendees in the operation started above.
        len(set(attendees)) != len(attendees)
        # Include this condition in the check above.
        or any(not EMAIL_ADDRESS_PATTERN.fullmatch(email) for email in attendees)
    ):
        # Stop this path by raising a web error response using status code set to 422, detail set to “Check the event guest email addresses.”.
        raise HTTPException(status_code=422, detail="Check the event guest email addresses.")


# Persist exactly the event parameters sent to the user for review.
def store_calendar_event_drafts(user: dict[str, Any], drafts: list[dict[str, Any]]) -> None:
    """Persist exactly the event parameters sent to the user for review."""
    # Require the grant to add confirmed events to the linked Google Calendar. The shared permission helper
    # stops this endpoint with HTTP 403 if the account lacks it.
    require_permission(user, GOOGLE_CALENDAR_CREATE)
    # Take the signed-in user’s database ID from the checked account object. The database uses this value
    # to identify the person doing the action.
    user_id = user["user_id_value"]
    # Save connection using user ID as current.
    current = _connection(user_id)
    # Continue here if the check for current fails.
    if not current:
        # Stop this path by raising a web error response using status code set to 409, detail set to “Connect Google Calendar before drafting an event.”.
        raise HTTPException(status_code=409, detail="Connect Google Calendar before drafting an event.")
    # Save model fields from Google calendar event create as fields.
    fields = GoogleCalendarEventCreate.model_fields
    # Open a transaction for the database steps indented below. Related changes are committed together when
    # the block finishes successfully, and an exception leaving the block rolls those changes back.
    with database_session() as connection:
        # Repeat these steps for each draft in drafts.
        for draft in drafts:
            # Save model validate using key paired with key in draft for each key in fields on Google calendar event create as payload.
            payload = GoogleCalendarEventCreate.model_validate({key: draft[key] for key in fields})
            # Validate calendar event using payload.
            _validate_calendar_event(payload)
            # Save one result row from the result of running a database insert involving calendar event approvals with a group of 4 items as stored.
            stored = connection.execute(
                # Add a row to the calendar_event_approvals table. Apply the stated update if the insert
                # hits an existing key. Return fields from the affected row so the caller can tell whether
                # a change happened. The driver receives the values for the placeholders separately from
                # the query text.
                """INSERT INTO calendar_event_approvals
                       (draft_id, owner_user_id, google_subject, operation, parameters, expires_at)
                   VALUES (%s, %s, %s, 'google.calendar.create', %s, now() + interval '10 minutes')
                   ON CONFLICT (draft_id) DO NOTHING RETURNING draft_id""",
                # Use a group of 4 items in the operation started above.
                (payload.draft_id, user_id, current["google_subject"],
                 # Give this call “json” for mode.
                 Jsonb(payload.model_dump(mode="json"))),
            ).fetchone()
            # Continue here if stored is no value.
            if stored is None:
                # Save one result row from the result of running a database read involving calendar event approvals with a group of 4 items as same.
                same = connection.execute(
                    # Ask the calendar_event_approvals table whether a matching row exists. The query only
                    # needs the number one to signal a match. The WHERE conditions decide which rows
                    # qualify. The driver receives the values for the placeholders separately from the
                    # query text.
                    """SELECT 1 FROM calendar_event_approvals
                       WHERE draft_id = %s AND owner_user_id = %s AND google_subject = %s
                         AND parameters = %s AND expires_at > clock_timestamp()
                         AND consumed_at IS NULL AND cancelled_at IS NULL""",
                    # Use a group of 4 items in the operation started above.
                    (payload.draft_id, user_id, current["google_subject"],
                     # Give this call “json” for mode.
                     Jsonb(payload.model_dump(mode="json"))),
                ).fetchone()
                # Continue here if same is no value.
                if same is None:
                    # Stop this path by raising a web error response using status code set to 409, detail set to “This Calendar draft is no longer available. Start a new chat to draf…”.
                    raise HTTPException(status_code=409, detail="This Calendar draft is no longer available. Start a new chat to draft another event.")


# Work with calendar write subject.
def _calendar_write_subject(user: dict[str, Any]) -> str:
    # Require the grant to add confirmed events to the linked Google Calendar. The shared permission helper
    # stops this endpoint with HTTP 403 if the account lacks it.
    require_permission(user, GOOGLE_CALENDAR_CREATE)
    # Take the signed-in user’s database ID from the checked account object. The database uses this value
    # to identify the person doing the action.
    user_id = user["user_id_value"]
    # Save connection using user ID as current.
    current = _connection(user_id)
    # Continue here if the opposite of current or the opposite of has granted scope using user ID, current, calendar scope.
    if not current or not _has_granted_scope(user_id, current, CALENDAR_SCOPE):
        # Stop this path by raising a web error response using status code set to 409, detail set to “Connect Google and grant permission to add Calendar events.”.
        raise HTTPException(status_code=409, detail="Connect Google and grant permission to add Calendar events.")
    # Return “google_subject” in current to the caller.
    return current["google_subject"]


# Connect POST /google/calendar/events/{draft_id}/approve to the handler below. POST is the HTTP method the
# client uses here to submit information or request an action. A name in braces is a value taken from that
# part of the URL and passed to the function.
@router.post("/calendar/events/{draft_id}/approve")
# Mark an existing draft as approved for the same P3 user and connected Google account. The database
# accepts the change only for an unexpired draft that has not been used or cancelled. At this stage the
# approval is saved in P3.
def approve_calendar_event(
    # Identify the proposed Calendar event by its draft ID. The database checks that the draft belongs to
    # this user and Google connection.
    draft_id: UUID,
    # Receive FastAPI’s request object. It gives the handler access to the browser’s session, incoming
    # headers and the tracking data set by middleware.
    request: Request,
    # Have FastAPI run the protected-session lookup before calling this route. The account passed here
    # comes from the server’s database and session check.
    user: CurrentUser,
    # Tell FastAPI to read this input from the X-CSRF-Token request header. None represents a missing
    # header, which the request-token check can reject.
    x_csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
# Use str and str in dict in the operation started above.
) -> dict[str, str]:
    # Compare the form’s X-CSRF-Token header with the token in this browser session. Stop before changing
    # data if the header is missing or does not match.
    require_csrf(request, x_csrf_token)
    # Save calendar write subject using user as subject.
    subject = _calendar_write_subject(user)
    # Open a transaction for the database steps indented below. Related changes are committed together when
    # the block finishes successfully, and an exception leaving the block rolls those changes back.
    with database_session() as connection:
        # Save one result row from the result of running a database update involving calendar event approvals with draft ID and “user_id_value” in user and subject as approved.
        approved = connection.execute(
            # Change the matching records in the calendar_event_approvals table. Return fields from the
            # affected row so the caller can tell whether a change happened. The WHERE conditions decide
            # which rows qualify. The driver receives the values for the placeholders separately from the
            # query text.
            """UPDATE calendar_event_approvals SET approved_at = COALESCE(approved_at, now())
               WHERE draft_id = %s AND owner_user_id = %s AND google_subject = %s
                 AND operation = 'google.calendar.create'
                 AND expires_at > clock_timestamp() AND consumed_at IS NULL AND cancelled_at IS NULL
               RETURNING draft_id""",
            # Use draft ID and “user_id_value” in user and subject in the operation started above.
            (draft_id, user["user_id_value"], subject),
        ).fetchone()
        # Continue here if approved is different from no value.
        if approved is not None:
            # Write the details below to the security audit trail. The reason, outcome and count explain
            # what happened, and the request ID links this event to the action that caused it.
            append_retrieval_event(
                # Give this call correlation ID from state from request for correlation ID.
                connection, correlation_id=request.state.correlation_id,
                # Give this call “user_id_value” in user for actor user ID.
                actor_user_id=user["user_id_value"], operation_key="google.calendar.approve",
                # Give this call “success” for outcome.
                outcome="success", result_count=1,
            )
    # The database did not find an eligible draft to approve. Tell the caller it cannot confirm this draft,
    # which may have expired or already been used.
    if approved is None:
        # Stop this path by raising a web error response using status code set to 409, detail set to “This Calendar draft is unavailable or expired.”.
        raise HTTPException(status_code=409, detail="This Calendar draft is unavailable or expired.")
    # Return a record with “draft_id” to the caller.
    return {"draft_id": str(draft_id)}


# Connect POST /google/calendar/events/{draft_id}/cancel to the handler below. POST is the HTTP method the
# client uses here to submit information or request an action. A name in braces is a value taken from that
# part of the URL and passed to the function.
@router.post("/calendar/events/{draft_id}/cancel", status_code=204)
# Cancel an unconsumed proposal using the same account binding as approval.
def cancel_calendar_event_draft(
    # Identify the proposed Calendar event by its draft ID. The database checks that the draft belongs to
    # this user and Google connection.
    draft_id: UUID,
    # Receive FastAPI’s request object. It gives the handler access to the browser’s session, incoming
    # headers and the tracking data set by middleware.
    request: Request,
    # Have FastAPI run the protected-session lookup before calling this route. The account passed here
    # comes from the server’s database and session check.
    user: CurrentUser,
    # Tell FastAPI to read this input from the X-CSRF-Token request header. None represents a missing
    # header, which the request-token check can reject.
    x_csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
# Use no value in the operation started above.
) -> None:
    """Cancel an unconsumed proposal using the same account binding as approval."""
    # Compare the form’s X-CSRF-Token header with the token in this browser session. Stop before changing
    # data if the header is missing or does not match.
    require_csrf(request, x_csrf_token)
    # Save calendar write subject using user as subject.
    subject = _calendar_write_subject(user)
    # Open a transaction for the database steps indented below. Related changes are committed together when
    # the block finishes successfully, and an exception leaving the block rolls those changes back.
    with database_session() as connection:
        # Save one result row from the result of running a database update involving calendar event approvals with draft ID and “user_id_value” in user and subject as cancelled.
        cancelled = connection.execute(
            # Change the matching records in the calendar_event_approvals table. Return fields from the
            # affected row so the caller can tell whether a change happened. The WHERE conditions decide
            # which rows qualify. The driver receives the values for the placeholders separately from the
            # query text.
            """UPDATE calendar_event_approvals SET cancelled_at = COALESCE(cancelled_at, now())
               WHERE draft_id = %s AND owner_user_id = %s AND google_subject = %s
                 AND operation = 'google.calendar.create'
                 AND expires_at > clock_timestamp() AND consumed_at IS NULL
               RETURNING draft_id""",
            # Use draft ID and “user_id_value” in user and subject in the operation started above.
            (draft_id, user["user_id_value"], subject),
        ).fetchone()
    # Continue here if cancelled is no value.
    if cancelled is None:
        # Stop this path by raising a web error response using status code set to 409, detail set to “This Calendar draft cannot be cancelled.”.
        raise HTTPException(status_code=409, detail="This Calendar draft cannot be cancelled.")


# Connect POST /google/calendar/events to the handler below. POST is the HTTP method the client uses here
# to submit information or request an action.
@router.post("/calendar/events")
# Use the draft ID to read the exact event details the user approved. Recheck that the approval matches the
# same account, is current and is unused. Claim it with a database update before calling Google so
# competing requests cannot both use it. If Google reports an existing event with the same ID, verify that
# it came from this draft.
def create_calendar_event(
    # Accept reference as calendar draft reference.
    reference: CalendarDraftReference,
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
    """Claim the approval once before sending the stored event to Google."""
    # Compare the form’s X-CSRF-Token header with the token in this browser session. Stop before changing
    # data if the header is missing or does not match.
    require_csrf(request, x_csrf_token)
    # Save calendar write subject using user as subject.
    subject = _calendar_write_subject(user)
    # Take the signed-in user’s database ID from the checked account object. The database uses this value
    # to identify the person doing the action.
    user_id = user["user_id_value"]
    # Identify the approval with three values. The draft must belong to this P3 account and the same
    # connected Google account.
    approval_identity = (reference.draft_id, user_id, subject)
    # Open a transaction for the database steps indented below. Related changes are committed together when
    # the block finishes successfully, and an exception leaving the block rolls those changes back.
    with database_session() as connection:
        # Save one result row from the result of running a database read involving calendar event approvals with approval identity as approval.
        approval = connection.execute(
            # Read matching data from the calendar_event_approvals table. The WHERE conditions decide which
            # rows qualify. The driver receives the values for the placeholders separately from the query
            # text.
            """SELECT parameters FROM calendar_event_approvals
               WHERE draft_id = %s AND owner_user_id = %s AND google_subject = %s
                 AND operation = 'google.calendar.create' AND approved_at IS NOT NULL
                 AND expires_at > clock_timestamp() AND consumed_at IS NULL AND cancelled_at IS NULL""",
            # Use approval identity in the operation started above.
            approval_identity,
        ).fetchone()
    # Continue here if approval is no value.
    if approval is None:
        # Stop this path by raising a web error response using status code set to 409, detail set to “A valid unused Calendar approval is required.”.
        raise HTTPException(status_code=409, detail="A valid unused Calendar approval is required.")
    # Read the proposed event from the approved database record and check that its fields still fit the
    # expected event model.
    payload = GoogleCalendarEventCreate.model_validate(approval["parameters"])
    # Validate calendar event using payload.
    _validate_calendar_event(payload)
    # Save fresh access token using user ID as access token and the unused value.
    access_token, _ = _fresh_access_token(user_id, expected_google_subject=subject)
    # Open a transaction for the database steps indented below. Related changes are committed together when
    # the block finishes successfully, and an exception leaving the block rolls those changes back.
    with database_session() as connection:
        # Save one result row from the result of running a database update involving calendar event approvals, users, user roles, roles, role permissions, permissions with all items from approval identity and jsonb using “parameters” in approval and Google calendar create as claimed.
        claimed = connection.execute(
            # Change the matching records in the calendar_event_approvals table. Return fields from the
            # affected row so the caller can tell whether a change happened. The WHERE conditions decide
            # which rows qualify. The driver receives the values for the placeholders separately from the
            # query text.
            """UPDATE calendar_event_approvals SET consumed_at = now()
               WHERE draft_id = %s AND owner_user_id = %s AND google_subject = %s
                 AND operation = 'google.calendar.create' AND approved_at IS NOT NULL
                 AND expires_at > clock_timestamp() AND consumed_at IS NULL AND cancelled_at IS NULL AND parameters = %s
                 AND EXISTS (
                     SELECT 1 FROM users AS u JOIN user_roles AS ur USING (user_id)
                     JOIN roles AS r USING (role_id)
                     JOIN role_permissions AS rp USING (role_id)
                     JOIN permissions AS p USING (permission_id)
                     WHERE u.user_id = calendar_event_approvals.owner_user_id
                       AND u.is_active AND r.is_active AND p.permission_key = %s
                 )
               RETURNING draft_id""",
            # Use all items from approval identity and jsonb using “parameters” in approval and Google calendar create in the operation started above.
            (*approval_identity, Jsonb(approval["parameters"]), GOOGLE_CALENDAR_CREATE),
        ).fetchone()
    # The guarded update did not reserve this approval. At this point the request must stop before any
    # create call goes to Google.
    if claimed is None:
        # Stop this path by raising a web error response using status code set to 409, detail set to “This Calendar approval expired or was already used.”.
        raise HTTPException(status_code=409, detail="This Calendar approval expired or was already used.")
    # Save email with surrounding spaces removed in lowercase for each email in attendees from payload as attendees.
    attendees = [email.strip().lower() for email in payload.attendees]
    # Derive a stable Google event ID from the draft ID. If Google reports an ID conflict, the code can
    # look for the specific event tied to this draft.
    event_id = f"p3{payload.draft_id.hex}"
    # Save a record with “id”, “summary”, “description”, “start” and more fields as event payload.
    event_payload = {
        # Put event ID in the “id” field.
        "id": event_id,
        # Put summary from payload in the “summary” field.
        "summary": payload.summary,
        # Put description from payload in the “description” field.
        "description": payload.description,
        # Put a record with “dateTime” in the “start” field.
        "start": {"dateTime": payload.start.isoformat()},
        # Put a record with “dateTime” in the “end” field.
        "end": {"dateTime": payload.end.isoformat()},
        # Put a record with “private” in the “extendedProperties” field.
        "extendedProperties": {"private": {"p3DraftId": str(payload.draft_id)}},
    }
    # Continue here if attendees.
    if attendees:
        # Save a record with “email” for each email in attendees as “attendees” in event payload.
        event_payload["attendees"] = [{"email": email} for email in attendees]
    # Ask Google to send notifications when the event includes attendees. An event with no attendees needs
    # no invitation updates.
    send_updates = "all" if attendees else "none"
    # Save text combining “/calendars/primary/events?sendUpdates=” with calendar API, send updates as event URL.
    event_url = f"{CALENDAR_API}/calendars/primary/events?sendUpdates={send_updates}"
    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Try the indented steps so the error handling below can respond if something fails.
        try:
            # Save Google request using event URL as content.
            content = _google_request(
                # Use event URL in the operation started above.
                event_url,
                # Give this call “POST” for method.
                method="POST",
                # Give this call a record with “Authorization”, “Content-Type”, “Accept” for headers.
                headers={
                    # Put text combining “Bearer” with access token in the “Authorization” field.
                    "Authorization": f"Bearer {access_token}",
                    # Put “application/json” in the “Content-Type” field.
                    "Content-Type": "application/json",
                    # Put “application/json” in the “Accept” field.
                    "Accept": "application/json",
                },
                # Give this call encode using “utf-8” on dumps using event payload on JSON for body.
                body=json.dumps(event_payload, separators=(",", ":")).encode("utf-8"),
            )
            # Save loads using decode using “utf-8” on content on JSON as created.
            created = json.loads(content.decode("utf-8"))
        # Use this recovery path if Google conflict error occurs.
        except GoogleConflictError:
            # Save Google JSON using text combining “/calendars/primary/events/” with calendar API, quote using event ID, access token as created.
            created = _google_json(
                # Give this call empty text for safe.
                f"{CALENDAR_API}/calendars/primary/events/{quote(event_id, safe='')}",
                # Use access token in the operation started above.
                access_token,
            )
            # Save “private” from “extendedProperties” from created if present or an empty lookup table, using an empty lookup table when it is missing as private.
            private = (created.get("extendedProperties") or {}).get("private", {})
            # In the conflict path, verify that the existing Google event carries this draft’s ID before
            # treating it as the result.
            if private.get("p3DraftId") != str(payload.draft_id):
                # Run audit calendar event create.
                _audit_calendar_event_create(
                    # Give this call “denied” for outcome.
                    request, user, outcome="denied", result_count=0, reason_code="invalid_tool_call"
                )
                # Stop this path by raising a web error response using status code set to 409, detail set to “This event ID is already in use.”.
                raise HTTPException(status_code=409, detail="This event ID is already in use.")
        # Continue here if the opposite of isinstance using created, dict or “id” from created if present differs from event ID.
        if not isinstance(created, dict) or created.get("id") != event_id:
            # Stop this path by raising Google service error.
            raise GoogleServiceError
        # Save a record with “created”, “event” as result.
        result = {
            # Put yes in the “created” field.
            "created": True,
            # Put a record with “id”, “summary”, “start”, “end” and more fields in the “event” field.
            "event": {
                # Put event ID in the “id” field.
                "id": event_id,
                # Put the part of “summary” from created, using summary from payload when it is missing as text from the beginning up to 200 in the “summary” field.
                "summary": str(created.get("summary", payload.summary))[:200],
                # Put “dateTime” from “start” from created if present or an empty lookup table, using isoformat on start from payload when it is missing in the “start” field.
                "start": (created.get("start") or {}).get("dateTime", payload.start.isoformat()),
                # Put “dateTime” from “end” from created if present or an empty lookup table, using isoformat on end from payload when it is missing in the “end” field.
                "end": (created.get("end") or {}).get("dateTime", payload.end.isoformat()),
                # Put “htmlLink” from created if present in the “html_link” field.
                "html_link": created.get("htmlLink"),
            },
        }
    # An earlier check already decided what HTTP response to send. Keep that status and message when
    # passing the error upward.
    except HTTPException:
        # Pass the same error on to the caller.
        raise
    # Use this recovery path if Google service error and unicode decode error and JSON decode error from JSON occurs.
    except (GoogleServiceError, UnicodeDecodeError, json.JSONDecodeError) as error:
        # Run audit calendar event create.
        _audit_calendar_event_create(
            # Give this call “error” for outcome.
            request, user, outcome="error", result_count=0, reason_code="tool_error"
        )
        # Stop this path by raising safe Google failure using error.
        raise _safe_google_failure(error) from error

    # Run audit calendar event create.
    _audit_calendar_event_create(
        # Give this call “success” for outcome.
        request, user, outcome="success", result_count=1, completed_draft_id=payload.draft_id
    )
    # Return result to the caller.
    return result


# Connect GET /google/drive/files to the handler below. GET is the HTTP method the browser uses here to
# retrieve information or open a view.
@router.get("/drive/files")
# Return the Drive files this account previously selected for P3. A saved selection is tied to both the P3
# user and the linked Google account, so it only applies to that connection.
def list_selected_drive_files(user: CurrentUser) -> dict[str, list[dict[str, Any]]]:
    """List the signed-in user's current private Drive selections.

    Match both the Company X owner and connected Google subject so a later
    account switch cannot expose selections made under the old identity.
    """
    # Require the grant to open internal documents under a permitted role. The shared permission helper
    # stops this endpoint with HTTP 403 if the account lacks it.
    require_permission(user, DOCUMENT_READ_ROLE)
    # Save connection using “user_id_value” in user as current.
    current = _connection(user["user_id_value"])
    # Continue here if the check for current fails.
    if not current:
        # Return a record with “items” to the caller.
        return {"items": []}
    # Open a transaction for the database steps indented below. Related changes are committed together when
    # the block finishes successfully, and an exception leaving the block rolls those changes back.
    with database_session() as connection:
        # Save all result rows from the result of running a database read involving Google drive selections, Google connections with “user_id_value” in user and “google_subject” in current as rows.
        rows = connection.execute(
            # Read matching data from the google_drive_selections table. The WHERE conditions decide which
            # rows qualify. The driver receives the values for the placeholders separately from the query
            # text.
            """SELECT s.file_id, s.name, s.mime_type, s.modified_time, s.created_at
               FROM google_drive_selections AS s
               JOIN google_connections AS g
                 ON g.user_id = s.owner_user_id
                AND g.google_subject = s.google_subject
               WHERE s.owner_user_id = %s AND s.google_subject = %s
               ORDER BY s.created_at DESC, s.file_id""",
            # Use “user_id_value” in user and “google_subject” in current in the operation started above.
            (user["user_id_value"], current["google_subject"]),
        ).fetchall()
    # Return a record with “items” to the caller.
    return {
        # Put a record with “file_id”, “name”, “mime_type”, “modified_time” and more fields for each row in rows in the “items” field.
        "items": [
            # Use a record with “file_id”, “name”, “mime_type”, “modified_time” and more fields in the operation started above.
            {
                # Put “file_id” in row in the “file_id” field.
                "file_id": row["file_id"],
                # Put “name” in row in the “name” field.
                "name": row["name"],
                # Put “mime_type” in row in the “mime_type” field.
                "mime_type": row["mime_type"],
                # Put “modified_time” in row in the “modified_time” field.
                "modified_time": row["modified_time"],
                # Put “Your Google Drive” in the “source” field.
                "source": "Your Google Drive",
            }
            # Use row in the operation started above.
            for row in rows
        ]
    }


# Connect GET /google/drive/available-files to the handler below. GET is the HTTP method the browser uses
# here to retrieve information or open a view.
@router.get("/drive/available-files")
# List Google Docs from the current user's connected Drive.
def list_available_google_docs(
    # Have FastAPI run the protected-session lookup before calling this route. The account passed here
    # comes from the server’s database and session check.
    user: CurrentUser,
    # Accept q as str.
    q: str = Query(default="", max_length=120),
    # Accept page token as str combined with no value.
    page_token: str | None = Query(default=None, max_length=2048),
# Use str and any in dict in the operation started above.
) -> dict[str, Any]:
    """List Google Docs from the current user's connected Drive.

    Return only file metadata and a pagination token for the picker. The
    client submits a file ID separately to add it to the private selection.
    """
    # Require the grant to open internal documents under a permitted role. The shared permission helper
    # stops this endpoint with HTTP 403 if the account lacks it.
    require_permission(user, DOCUMENT_READ_ROLE)
    # Save connection using “user_id_value” in user as current.
    current = _connection(user["user_id_value"])
    # Continue here if the check for current fails.
    if not current:
        # Return a record with “items” to the caller.
        return {"items": []}
    # Continue here if the check for has granted scope using “user_id_value” in user, current, drive scope fails.
    if not _has_granted_scope(user["user_id_value"], current, DRIVE_SCOPE):
        # Stop this path by raising a web error response using status code set to 409, detail set to “Reconnect Google and grant read-only Drive access to choose document…”.
        raise HTTPException(
            # Give this call 409 for status code.
            status_code=409,
            # Give this call “Reconnect Google and grant read-only Drive access to choose document…” for detail.
            detail="Reconnect Google and grant read-only Drive access to choose documents.",
        )
    # Save fresh access token using “user_id_value” in user as access token and the unused value.
    access_token, _ = _fresh_access_token(
        # Give this call “google_subject” in current for expected Google subject.
        user["user_id_value"], expected_google_subject=current["google_subject"]
    )
    # Save text combining “mimeType = '” with docs mime type as drive query.
    drive_query = f"mimeType = '{DOCS_MIME_TYPE}' and trashed = false"
    # Save q with surrounding spaces removed as search.
    search = q.strip()
    # Continue here if search.
    if search:
        # Save replace using “'”, “\'” on replace using “\”, “\\” on search as escaped search.
        escaped_search = search.replace("\\", "\\\\").replace("'", "\\'")
        # Update drive query using its current value plus text combining “and name contains '” with escaped search.
        drive_query += f" and name contains '{escaped_search}'"
    # Save a record with “q”, “spaces”, “pageSize”, “orderBy” and more fields as parameters.
    parameters = {
        # Put drive query in the “q” field.
        "q": drive_query,
        # Put “drive” in the “spaces” field.
        "spaces": "drive",
        # Put “100” in the “pageSize” field.
        "pageSize": "100",
        # Put “modifiedTime desc” in the “orderBy” field.
        "orderBy": "modifiedTime desc",
        # Put “nextPageToken,files(id,name,mimeType,modifiedTime)” in the “fields” field.
        "fields": "nextPageToken,files(id,name,mimeType,modifiedTime)",
    }
    # Continue here if page token.
    if page_token:
        # Save page token as “pageToken” in parameters.
        parameters["pageToken"] = page_token
    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Save Google JSON using text combining “/files?” with drive API, urlencode using parameters, access token as result.
        result = _google_json(f"{DRIVE_API}/files?{urlencode(parameters)}", access_token)
    # Use this recovery path if Google service error occurs.
    except GoogleServiceError as error:
        # Stop this path by raising safe Google failure using error.
        raise _safe_google_failure(error) from error
    # Save “files” from result, using an empty list when it is missing as files.
    files = result.get("files", [])
    # Continue here if the check for isinstance using files, list fails.
    if not isinstance(files, list):
        # Stop this path by raising a web error response using status code set to 502, detail set to “Google returned an invalid file list.”.
        raise HTTPException(status_code=502, detail="Google returned an invalid file list.")
    # Start a list named items.
    items = []
    # Repeat these steps for each file in the part of files from the beginning up to 100.
    for file in files[:100]:
        # Continue here if the check for isinstance using file, dict fails.
        if not isinstance(file, dict):
            # Skip the rest of these steps and go to the next item.
            continue
        # Save “id” from file if present as file ID.
        file_id = file.get("id")
        # Save “name” from file if present as name.
        name = file.get("name")
        # Save “mimeType” from file if present as mime type.
        mime_type = file.get("mimeType")
        # Continue here if the opposite of isinstance using file ID, str or the opposite of fullmatch using file ID on file ID pattern or the opposite of isinstance using name, str or mime type differs from docs mime type.
        if (
            # Use the opposite of isinstance using file ID, str or the opposite of fullmatch using file ID on file ID pattern or the opposite of isinstance using name, str or mime type differs from docs mime type in the operation started above.
            not isinstance(file_id, str)
            # Include this condition in the check above.
            or not FILE_ID_PATTERN.fullmatch(file_id)
            # Include this condition in the check above.
            or not isinstance(name, str)
            # Include this condition in the check above.
            or mime_type != DOCS_MIME_TYPE
        ):
            # Skip the rest of these steps and go to the next item.
            continue
        # Append a record with “file_id”, “name”, “modified_time” to items.
        items.append(
            # Use a record with “file_id”, “name”, “modified_time” in the operation started above.
            {
                # Put file ID in the “file_id” field.
                "file_id": file_id,
                # Put the part of name from the beginning up to 200 in the “name” field.
                "name": name[:200],
                # Put “modifiedTime” from file if present in the “modified_time” field.
                "modified_time": file.get("modifiedTime"),
            }
        )
    # Save “nextPageToken” from result if present as next page token.
    next_page_token = result.get("nextPageToken")
    # Return a record with “items”, “next_page_token” to the caller.
    return {
        # Put items in the “items” field.
        "items": items,
        # Put next page token when isinstance using next page token, str, otherwise no value in the “next_page_token” field.
        "next_page_token": next_page_token if isinstance(next_page_token, str) else None,
    }


# Connect POST /google/drive/files to the handler below. POST is the HTTP method the client uses here to
# submit information or request an action.
@router.post("/drive/files", status_code=status.HTTP_201_CREATED)
# Check that the file is eligible for this connection, then store the user’s selection. Selecting it makes
# it eligible for connected features to look up, subject to their own checks.
def select_drive_file(
    # Receive the data sent by the form or browser code. FastAPI checks this body against
    # GoogleFileSelection before the handler uses its fields.
    payload: GoogleFileSelection,
    # Receive FastAPI’s request object. It gives the handler access to the browser’s session, incoming
    # headers and the tracking data set by middleware.
    request: Request,
    # Have FastAPI run the protected-session lookup before calling this route. The account passed here
    # comes from the server’s database and session check.
    user: CurrentUser,
    # Tell FastAPI to read this input from the X-CSRF-Token request header. None represents a missing
    # header, which the request-token check can reject.
    x_csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
# Use str and str in dict in the operation started above.
) -> dict[str, str]:
    """Save a private selection after validating its metadata with Google.

    Check the selected ID and MIME type, then bind the file to the Google
    subject that authorized the lookup. The selection supplies no CEO grant.
    """
    # Compare the form’s X-CSRF-Token header with the token in this browser session. Stop before changing
    # data if the header is missing or does not match.
    require_csrf(request, x_csrf_token)
    # Require the grant to open internal documents under a permitted role. The shared permission helper
    # stops this endpoint with HTTP 403 if the account lacks it.
    require_permission(user, DOCUMENT_READ_ROLE)
    # Save connection using “user_id_value” in user as current.
    current = _connection(user["user_id_value"])
    # Continue here if the check for current fails.
    if not current:
        # Stop this path by raising a web error response using status code set to 409, detail set to “Connect a Google account first.”.
        raise HTTPException(status_code=409, detail="Connect a Google account first.")
    # Save “google_subject” in current as Google subject.
    google_subject = current["google_subject"]
    # Save fresh access token using “user_id_value” in user as access token and the unused value.
    access_token, _ = _fresh_access_token(
        # Give this call Google subject for expected Google subject.
        user["user_id_value"], expected_google_subject=google_subject
    )
    # Save text combining “/files/” with drive API, quote using file ID from payload, urlencode using a record with “fields” as URL.
    url = f"{DRIVE_API}/files/{quote(payload.file_id, safe='')}?{urlencode({'fields': 'id,name,mimeType,modifiedTime'})}"
    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Save Google JSON using URL, access token as metadata.
        metadata = _google_json(url, access_token)
    # Use this recovery path if Google service error occurs.
    except GoogleServiceError as error:
        # Stop this path by raising safe Google failure using error.
        raise _safe_google_failure(error) from error
    # Continue here if “id” from metadata if present differs from file ID from payload or “mimeType” from metadata if present differs from docs mime type.
    if metadata.get("id") != payload.file_id or metadata.get("mimeType") != DOCS_MIME_TYPE:
        # Stop this path by raising a web error response using status code set to 422, detail set to “Only Google Docs files can be opened here.”.
        raise HTTPException(status_code=422, detail="Only Google Docs files can be opened here.")
    # Save “name” from metadata if present as name.
    name = metadata.get("name")
    # Continue here if the opposite of isinstance using name, str or the opposite of name with surrounding spaces removed.
    if not isinstance(name, str) or not name.strip():
        # Stop this path by raising a web error response using status code set to 422, detail set to “Google did not return a usable document name.”.
        raise HTTPException(status_code=422, detail="Google did not return a usable document name.")
    # Save “modifiedTime” from metadata if present as modified time.
    modified_time = metadata.get("modifiedTime")
    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Save fromisoformat using replace using “Z”, “+00:00” on modified time on datetime when isinstance using modified time, str, otherwise no value as parsed modified time.
        parsed_modified_time = datetime.fromisoformat(modified_time.replace("Z", "+00:00")) if isinstance(modified_time, str) else None
    # Use this recovery path if value error occurs.
    except ValueError:
        # Start with an empty value for parsed modified time.
        parsed_modified_time = None
    # Open a transaction for the database steps indented below. Related changes are committed together when
    # the block finishes successfully, and an exception leaving the block rolls those changes back.
    with database_session() as connection:
        # Save one result row from the result of running a database insert involving Google drive selections, Google connections with a group of 7 items as inserted.
        inserted = connection.execute(
            # Add a row to the google_drive_selections table. Apply the stated update if the insert hits an
            # existing key. Return fields from the affected row so the caller can tell whether a change
            # happened. The WHERE conditions decide which rows qualify. The driver receives the values for
            # the placeholders separately from the query text.
            """INSERT INTO google_drive_selections (
                   owner_user_id, file_id, name, mime_type, modified_time, google_subject)
               SELECT %s, %s, %s, %s, %s, g.google_subject
               FROM google_connections AS g
               WHERE g.user_id = %s AND g.google_subject = %s
               ON CONFLICT (owner_user_id, file_id) DO UPDATE SET
                   name = EXCLUDED.name, mime_type = EXCLUDED.mime_type,
                   modified_time = EXCLUDED.modified_time,
                   google_subject = EXCLUDED.google_subject
               RETURNING file_id""",
            # Use a group of 7 items in the operation started above.
            (
                # Use “user_id_value” in user in the operation started above.
                user["user_id_value"],
                # Use file ID from payload in the operation started above.
                payload.file_id,
                # Use name in the operation started above.
                name,
                # Use docs mime type in the operation started above.
                DOCS_MIME_TYPE,
                # Use parsed modified time in the operation started above.
                parsed_modified_time,
                # Use “user_id_value” in user in the operation started above.
                user["user_id_value"],
                # Use Google subject in the operation started above.
                google_subject,
            ),
        ).fetchone()
    # Continue here if the check for inserted fails.
    if not inserted:
        # Stop this path by raising a web error response using status code set to 409, detail set to “Google account changed. Select the document again.”.
        raise HTTPException(status_code=409, detail="Google account changed. Select the document again.")
    # Return a record with “file_id”, “name” to the caller.
    return {"file_id": payload.file_id, "name": name}


# Connect DELETE /google/drive/files/{file_id} to the handler below. DELETE is the HTTP method the client
# uses here to request removal of a record. A name in braces is a value taken from that part of the URL and
# passed to the function.
@router.delete("/drive/files/{file_id}", status_code=status.HTTP_204_NO_CONTENT)
# Remove a Google Doc from this P3 user's selected files.
def remove_drive_file(
    # Accept file ID as str.
    file_id: str,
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
    """Remove a Google Doc from this P3 user's selected files."""
    # Compare the form’s X-CSRF-Token header with the token in this browser session. Stop before changing
    # data if the header is missing or does not match.
    require_csrf(request, x_csrf_token)
    # Require the grant to open internal documents under a permitted role. The shared permission helper
    # stops this endpoint with HTTP 403 if the account lacks it.
    require_permission(user, DOCUMENT_READ_ROLE)
    # Continue here if the check for fullmatch using file ID on file ID pattern fails.
    if not FILE_ID_PATTERN.fullmatch(file_id):
        # Stop this path by raising a web error response using status code set to 404, detail set to “Document not found.”.
        raise HTTPException(status_code=404, detail="Document not found.")
    # Save connection using “user_id_value” in user as current.
    current = _connection(user["user_id_value"])
    # Continue here if the check for current fails.
    if not current:
        # Stop this path by raising a web error response using status code set to 404, detail set to “Document not found.”.
        raise HTTPException(status_code=404, detail="Document not found.")
    # Open a transaction for the database steps indented below. Related changes are committed together when
    # the block finishes successfully, and an exception leaving the block rolls those changes back.
    with database_session() as connection:
        # Save one result row from the result of running a database deletion involving Google drive selections with “user_id_value” in user and file ID and “google_subject” in current as deleted.
        deleted = connection.execute(
            # Remove the matching records from the google_drive_selections table. Return fields from the
            # affected row so the caller can tell whether a change happened. The WHERE conditions decide
            # which rows qualify. The driver receives the values for the placeholders separately from the
            # query text.
            """DELETE FROM google_drive_selections
               WHERE owner_user_id = %s AND file_id = %s AND google_subject = %s
               RETURNING file_id""",
            # Use “user_id_value” in user and file ID and “google_subject” in current in the operation started above.
            (user["user_id_value"], file_id, current["google_subject"]),
        ).fetchone()
    # Continue here if the check for deleted fails.
    if not deleted:
        # Stop this path by raising a web error response using status code set to 404, detail set to “Document not found.”.
        raise HTTPException(status_code=404, detail="Document not found.")
    # Return response using status code set to HTTP 204 no content from status to the caller.
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# Connect GET /google/drive/files/{file_id} to the handler below. GET is the HTTP method the browser uses
# here to retrieve information or open a view. A name in braces is a value taken from that part of the URL
# and passed to the function.
@router.get("/drive/files/{file_id}")
# Open a private selection using the signed-in user's connection.
def get_selected_drive_file(file_id: str, user: CurrentUser) -> dict[str, str]:
    """Open a private selection using the signed-in user's connection.

    Validate the file identifier before looking it up. Company library imports
    are served by the documents endpoints instead.
    """
    # Require the grant to open internal documents under a permitted role. The shared permission helper
    # stops this endpoint with HTTP 403 if the account lacks it.
    require_permission(user, DOCUMENT_READ_ROLE)
    # Continue here if the check for fullmatch using file ID on file ID pattern fails.
    if not FILE_ID_PATTERN.fullmatch(file_id):
        # Stop this path by raising a web error response using status code set to 404, detail set to “Document not found.”.
        raise HTTPException(status_code=404, detail="Document not found.")
    # Return read selected Google doc using “user_id_value” in user, file ID to the caller.
    return _read_selected_google_doc(user["user_id_value"], file_id)


# Connect POST /google/drive/company-imports to the handler below. POST is the HTTP method the client uses
# here to submit information or request an action.
@router.post("/drive/company-imports", status_code=201)
# Copy permitted Google Doc text into the internal library through an explicit publish action. This creates
# a separate P3 document that follows the library’s access rules instead of giving readers access to the
# original Google account.
def publish_company_drive_import(
    # Receive the data sent by the form or browser code. FastAPI checks this body against
    # GoogleFileSelection before the handler uses its fields.
    payload: GoogleFileSelection,
    # Receive FastAPI’s request object. It gives the handler access to the browser’s session, incoming
    # headers and the tracking data set by middleware.
    request: Request,
    # Have FastAPI run the protected-session lookup before calling this route. The account passed here
    # comes from the server’s database and session check.
    user: CurrentUser,
    # Tell FastAPI to read this input from the X-CSRF-Token request header. None represents a missing
    # header, which the request-token check can reject.
    x_csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
# Use str and str in dict in the operation started above.
) -> dict[str, str]:
    """Publish a bounded copy to the Company X library with the owner's consent.

    Only the publishing user's selected Google Doc can be exported. The
    snapshot and administrator grant are committed together, so Bob can read
    the copy with his P3 permissions, including when the publisher is offline.
    """
    # Compare the form’s X-CSRF-Token header with the token in this browser session. Stop before changing
    # data if the header is missing or does not match.
    require_csrf(request, x_csrf_token)
    # Require the grant to open internal documents under a permitted role. The shared permission helper
    # stops this endpoint with HTTP 403 if the account lacks it.
    require_permission(user, DOCUMENT_READ_ROLE)
    # Save “user_id_value” in user as owner ID.
    owner_id = user["user_id_value"]
    # Save connection using owner ID as current.
    current = _connection(owner_id)
    # Continue here if the check for current fails.
    if not current:
        # Stop this path by raising a web error response using status code set to 409, detail set to “Connect a Google account first.”.
        raise HTTPException(status_code=409, detail="Connect a Google account first.")
    # Save “google_subject” in current as Google subject.
    google_subject = current["google_subject"]
    # Save read selected Google doc using owner ID, file ID from payload as selected file.
    selected_file = _read_selected_google_doc(
        # Give this call Google subject for expected Google subject.
        owner_id, payload.file_id, expected_google_subject=google_subject
    )
    # Save the part of replace using “\x00”, empty text on “title” in selected file with surrounding spaces removed from the beginning up to 200 as title.
    title = selected_file["title"].replace("\x00", "").strip()[:200]
    # Save replace using “\x00”, empty text on “body” in selected file as body.
    body = selected_file["body"].replace("\x00", "")
    # Continue here if the opposite of title or the opposite of body with surrounding spaces removed.
    if not title or not body.strip():
        # Stop this path by raising a web error response using status code set to 422, detail set to “Choose a Google Doc with a title and text.”.
        raise HTTPException(status_code=422, detail="Choose a Google Doc with a title and text.")

    # Save dumps using owner ID as text and Google subject and file ID from payload on JSON as key data.
    key_data = json.dumps([str(owner_id), google_subject, payload.file_id])
    # Save hexdigest on sha256 using encode using “utf-8” on key data on hashlib as import key.
    import_key = hashlib.sha256(key_data.encode("utf-8")).hexdigest()
    # Open a transaction for the database steps indented below. Related changes are committed together when
    # the block finishes successfully, and an exception leaving the block rolls those changes back.
    with database_session() as connection:
        # Save one result row from the result of running a database read involving Google drive selections, Google connections with owner ID and file ID from payload and Google subject as selected.
        selected = connection.execute(
            # Ask the google_drive_selections table whether a matching row exists. The query only needs the
            # number one to signal a match. Hold a shared lock on the matching rows while the rest of the
            # transaction uses them. The driver receives the values for the placeholders separately from
            # the query text.
            """SELECT 1 FROM google_drive_selections AS s
               JOIN google_connections AS g ON g.user_id = s.owner_user_id
                                           AND g.google_subject = s.google_subject
               WHERE s.owner_user_id = %s AND s.file_id = %s AND s.google_subject = %s
               FOR SHARE OF s, g""",
            # Use owner ID and file ID from payload and Google subject in the operation started above.
            (owner_id, payload.file_id, google_subject),
        ).fetchone()
        # Continue here if selected is no value.
        if selected is None:
            # Stop this path by raising a web error response using status code set to 409, detail set to “The Drive selection changed. Select the document again.”.
            raise HTTPException(status_code=409, detail="The Drive selection changed. Select the document again.")
        # Save one result row from the result of running a database insert involving documents with a group of 6 items as stored.
        stored = connection.execute(
            # Add a row to the documents table. Apply the stated update if the insert hits an existing key.
            # Return fields from the affected row so the caller can tell whether a change happened. The
            # driver receives the values for the placeholders separately from the query text.
            """INSERT INTO documents (document_id, slug, title, body, drive_import_owner_id, drive_import_key)
               VALUES (%s, %s, %s, %s, %s, %s)
               ON CONFLICT (drive_import_key) DO UPDATE SET title = EXCLUDED.title, body = EXCLUDED.body
               RETURNING document_id""",
            # Use a group of 6 items in the operation started above.
            (uuid4(), f"drive-{import_key}", title, body, owner_id, import_key),
        ).fetchone()
        # Save “document_id” in stored as document ID.
        document_id = stored["document_id"]
        # Run a database insert involving document role grants, roles.
        connection.execute(
            # Add a row to the document_role_grants table. Leave the existing row alone if the new row
            # would conflict with it. The WHERE conditions decide which rows qualify. The driver receives
            # the values for the placeholders separately from the query text.
            """INSERT INTO document_role_grants (document_id, role_id)
               SELECT %s, role_id FROM roles WHERE role_key = 'administrator'
               ON CONFLICT DO NOTHING""",
            # Use document ID in the operation started above.
            (document_id,),
        )
        # Write the details below to the security audit trail. The reason, outcome and count explain what
        # happened, and the request ID links this event to the action that caused it.
        append_retrieval_event(
            # Give this call correlation ID from state from request for correlation ID.
            connection, correlation_id=request.state.correlation_id,
            # Give this call owner ID for actor user ID.
            actor_user_id=owner_id, operation_key="document.publish", outcome="success",
            # Give this call 1 for result count.
            result_count=1, target_type="document", target_id=document_id,
        )
    # Return a record with “document_id”, “title” to the caller.
    return {"document_id": str(document_id), "title": title}


# Export a selected Google Doc as bounded UTF-8 text.
def _read_selected_google_doc(
    # Accept user ID as uuid.
    user_id: UUID, file_id: str, *, expected_google_subject: str | None = None
# Use str and str in dict in the operation started above.
) -> dict[str, str]:
    """Export a selected Google Doc as bounded UTF-8 text.

    Match the owner, current Google subject, and selected file in PostgreSQL.
    Obtain a token for that same subject, export plain text from Drive, and
    return only the selected title and content to the caller.
    """
    # Save connection using user ID as current.
    current = _connection(user_id)
    # Continue here if the opposite of current or the opposite of fullmatch using file ID on file ID pattern or expected Google subject is different from no value and “google_subject” in current differs from expected Google subject.
    if (
        # Use the opposite of current or the opposite of fullmatch using file ID on file ID pattern or expected Google subject is different from no value and “google_subject” in current differs from expected Google subject in the operation started above.
        not current or not FILE_ID_PATTERN.fullmatch(file_id)
        # Include this condition in the check above.
        or (expected_google_subject is not None and current["google_subject"] != expected_google_subject)
    ):
        # Stop this path by raising a web error response using status code set to 404, detail set to “Document not found.”.
        raise HTTPException(status_code=404, detail="Document not found.")
    # Open a transaction for the database steps indented below. Related changes are committed together when
    # the block finishes successfully, and an exception leaving the block rolls those changes back.
    with database_session() as connection:
        # Save one result row from the result of running a database read involving Google drive selections, Google connections with user ID and file ID and “google_subject” in current as selected.
        selected = connection.execute(
            # Read matching data from the google_drive_selections table. The WHERE conditions decide which
            # rows qualify. The driver receives the values for the placeholders separately from the query
            # text.
            """SELECT s.name, s.google_subject
               FROM google_drive_selections AS s
               JOIN google_connections AS g
                 ON g.user_id = s.owner_user_id
                AND g.google_subject = s.google_subject
               WHERE s.owner_user_id = %s AND s.file_id = %s
                 AND s.google_subject = %s""",
            # Use user ID and file ID and “google_subject” in current in the operation started above.
            (user_id, file_id, current["google_subject"]),
        ).fetchone()
    # Continue here if the check for selected fails.
    if not selected:
        # Stop this path by raising a web error response using status code set to 404, detail set to “Document not found.”.
        raise HTTPException(status_code=404, detail="Document not found.")
    # Save fresh access token using user ID as access token and the unused value.
    access_token, _ = _fresh_access_token(
        # Give this call “google_subject” in selected for expected Google subject.
        user_id, expected_google_subject=selected["google_subject"]
    )
    # Save text combining “/files/” with drive API, quote using file ID, urlencode using a record with “mimeType” as URL.
    url = f"{DRIVE_API}/files/{quote(file_id, safe='')}/export?{urlencode({'mimeType': 'text/plain'})}"
    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Save Google request using URL as content.
        content = _google_request(url, headers={"Authorization": f"Bearer {access_token}", "Accept": "text/plain"})
    # Use this recovery path if HTTP error occurs.
    except HTTPError as error:
        # Stop this path by raising safe Google failure using error.
        raise _safe_google_failure(error) from error
    # Use this recovery path if Google service error occurs.
    except GoogleServiceError as error:
        # Stop this path by raising safe Google failure using error.
        raise _safe_google_failure(error) from error
    # Continue here if the length of content is greater than max exported bytes.
    if len(content) > MAX_EXPORTED_BYTES:
        # Stop this path by raising a web error response using status code set to 413, detail set to “This Google Doc is too large to open here.”.
        raise HTTPException(status_code=413, detail="This Google Doc is too large to open here.")
    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Save decode using “utf-8” on content as body.
        body = content.decode("utf-8")
    # Use this recovery path if unicode decode error occurs.
    except UnicodeDecodeError as error:
        # Stop this path by raising a web error response using status code set to 502, detail set to “Google returned an unsupported document format.”.
        raise HTTPException(status_code=502, detail="Google returned an unsupported document format.") from error
    # Return a record with “file_id”, “title”, “body”, “source” and more fields to the caller.
    return {
        # Put file ID in the “file_id” field.
        "file_id": file_id,
        # Put “name” in selected in the “title” field.
        "title": selected["name"],
        # Put body in the “body” field.
        "body": body,
        # Put “Your Google Drive” in the “source” field.
        "source": "Your Google Drive",
        # Put text combining “https://docs.google.com/document/d/” with quote using file ID in the “source_url” field.
        "source_url": f"https://docs.google.com/document/d/{quote(file_id, safe='')}/edit",
    }
