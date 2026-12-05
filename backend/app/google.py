"""Per-user Google Calendar and Drive integration."""

import base64
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import ssl
from typing import Annotated, Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, quote
from urllib.request import Request as URLRequest, urlopen
from uuid import UUID

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import APIRouter, Header, HTTPException, Query, Request, status
from fastapi.responses import RedirectResponse, Response
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.audit import append_retrieval_event
from app.auth import CurrentUser, require_csrf
from app.database import database_session
from app.policy import DOCUMENT_READ_ROLE, require_permission


router = APIRouter(prefix="/google", tags=["Google connections"])
logger = logging.getLogger(__name__)

REDIRECT_URI = "http://127.0.0.1:8000/google/oauth/callback"
# This scope is limited to events on calendars the user owns. It supports the
# read view and event creation after the user grants the updated consent.
CALENDAR_SCOPE = "https://www.googleapis.com/auth/calendar.events.owned"
DRIVE_SCOPE = "https://www.googleapis.com/auth/drive.readonly"
USERINFO_EMAIL_SCOPE = "https://www.googleapis.com/auth/userinfo.email"
OAUTH_SCOPES = (
    "openid",
    "email",
    CALENDAR_SCOPE,
    DRIVE_SCOPE,
)
AUTHORIZATION_ENDPOINT = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
REVOKE_ENDPOINT = "https://oauth2.googleapis.com/revoke"
USERINFO_ENDPOINT = "https://openidconnect.googleapis.com/v1/userinfo"
CALENDAR_API = "https://www.googleapis.com/calendar/v3"
DRIVE_API = "https://www.googleapis.com/drive/v3"
DOCS_MIME_TYPE = "application/vnd.google-apps.document"
MAX_EXPORTED_BYTES = 2_000_000
MAX_ASSISTANT_DOC_EXCERPT = 3_500
MAX_ASSISTANT_SELECTED_DOCS = 10
MAX_ASSISTANT_DOC_SEARCH_FILES = 5
MAX_ASSISTANT_DOC_SEARCH_EXCERPT = 900
MAX_ASSISTANT_CALENDAR_EVENTS = 50
FILE_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,256}$")
EMAIL_ADDRESS_PATTERN = re.compile(r"^[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}$", re.IGNORECASE)
GOOGLE_DOC_SEARCH_STOP_WORDS = {
    "google", "drive", "doc", "docs", "document", "documents", "find",
    "search", "show", "my", "the", "for", "in", "about", "can", "you",
    "please", "summarize", "summarise", "summerise", "summary", "this",
    "that", "what", "from", "with", "tell", "me", "give", "make",
}


class GoogleServiceError(Exception):
    """Upstream failure without carrying sensitive provider response content."""


class GoogleOAuthProviderError(GoogleServiceError):
    """Allowlisted OAuth error code without provider response details."""

    def __init__(self, reason_code: str) -> None:
        super().__init__(reason_code)
        self.reason_code = reason_code


class GoogleAuthorizationError(GoogleServiceError):
    """Google rejected an API request because its authorization is no longer valid."""


class GoogleConflictError(GoogleServiceError):
    """Google reports that an idempotent event insert already exists."""


class GoogleFileSelection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    file_id: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=256, pattern=r"^[A-Za-z0-9_-]+$"),
    ]


class GoogleCalendarEventCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    draft_id: UUID
    summary: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    start: datetime
    end: datetime
    description: Annotated[str, StringConstraints(max_length=2000)] = ""
    attendees: list[str] = Field(default_factory=list, max_length=10)


def _oauth_settings() -> tuple[str, str] | None:
    """Internal helper for the oauth settings step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    client_id = os.environ.get("GOOGLE_CLIENT_ID", "").strip()
    client_secret = os.environ.get("GOOGLE_CLIENT_SECRET", "").strip()
    if not client_id or not client_secret:
        return None
    return client_id, client_secret


# Protect integration credentials at this boundary rather than exposing plaintext tokens to callers.
def _token_cipher(user_id: UUID) -> AESGCM:
    """Internal helper for the token cipher step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    session_secret = os.environ.get("SESSION_SECRET", "")
    if len(session_secret) < 32:
        raise RuntimeError("The configured local session key is not usable.")
    key = hmac.new(
        session_secret.encode("utf-8"),
        b"P3 Google OAuth token encryption v1",
        hashlib.sha256,
    ).digest()
    return AESGCM(key)


# Protect integration credentials at this boundary rather than exposing plaintext tokens to callers.
def _encrypt_tokens(user_id: UUID, tokens: dict[str, Any]) -> bytes:
    """Internal helper for the encrypt tokens step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    nonce = secrets.token_bytes(12)
    plaintext = json.dumps(tokens, separators=(",", ":")).encode("utf-8")
    return nonce + _token_cipher(user_id).encrypt(nonce, plaintext, user_id.bytes)


# Protect integration credentials at this boundary rather than exposing plaintext tokens to callers.
def _decrypt_tokens(user_id: UUID, ciphertext: bytes) -> dict[str, Any]:
    """Internal helper for the decrypt tokens step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    try:
        nonce, encrypted = ciphertext[:12], ciphertext[12:]
        plaintext = _token_cipher(user_id).decrypt(nonce, encrypted, user_id.bytes)
        value = json.loads(plaintext.decode("utf-8"))
        if not isinstance(value, dict):
            raise ValueError("Invalid token record")
        return value
    except (InvalidTag, ValueError, TypeError, json.JSONDecodeError) as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Google authorization data is unavailable. Disconnect and reconnect your Google account.",
        ) from error


def _google_request(url: str, *, method: str = "GET", headers: dict[str, str] | None = None, body: bytes | None = None) -> bytes:
    """Internal helper for the google request step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    request = URLRequest(url, data=body, method=method, headers=headers or {})
    try:
        with urlopen(request, timeout=15) as response:
            return response.read(MAX_EXPORTED_BYTES + 1)
    except HTTPError as error:
        if error.code == 401:
            raise GoogleAuthorizationError from error
        if error.code == 409:
            raise GoogleConflictError from error
        raise GoogleServiceError from error
    except (URLError, TimeoutError, OSError) as error:
        raise GoogleServiceError from error


def _google_json(url: str, access_token: str) -> dict[str, Any]:
    """Internal helper for the google json step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    try:
        content = _google_request(
            url,
            headers={"Authorization": f"Bearer {access_token}", "Accept": "application/json"},
        )
        result = json.loads(content.decode("utf-8"))
        if not isinstance(result, dict):
            raise GoogleServiceError
        return result
    except HTTPError as error:
        raise GoogleServiceError from error
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise GoogleServiceError from error


def _form_post(url: str, fields: dict[str, str]) -> dict[str, Any]:
    """Internal helper for the form post step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    try:
        content = _google_request(
            url,
            method="POST",
            headers={"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"},
            body=urlencode(fields).encode("utf-8"),
        )
    except GoogleServiceError as error:
        provider_error = error.__cause__
        if isinstance(provider_error, HTTPError):
            try:
                body = json.loads(provider_error.read(4096).decode("utf-8"))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError):
                body = None
            reason_code = _safe_oauth_error_code(
                body.get("error") if isinstance(body, dict) else None
            )
            raise GoogleOAuthProviderError(reason_code) from None
        raise
    try:
        result = json.loads(content.decode("utf-8"))
        if not isinstance(result, dict):
            raise GoogleServiceError
        if "error" in result:
            raise GoogleOAuthProviderError(_safe_oauth_error_code(result.get("error")))
        return result
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise GoogleServiceError from error


def _safe_oauth_error_code(value: Any) -> str:
    """Return only a small, safe OAuth error vocabulary for diagnostics."""
    allowed = {
        "access_denied",
        "invalid_client",
        "invalid_grant",
        "invalid_request",
        "invalid_scope",
        "unauthorized_client",
    }
    return value if isinstance(value, str) and value in allowed else "provider_error"


def _oauth_failure_redirect(stage: str, reason: str) -> RedirectResponse:
    """Log and expose only fixed diagnostic labels, never provider response text."""
    safe_stages = {
        "callback", "state_validation", "token_exchange", "token_validation",
        "scope_validation", "userinfo", "refresh_token", "token_persistence",
    }
    safe_reasons = {
        "invalid_callback", "invalid_or_expired_state", "provider_error",
        "access_denied", "oauth_not_configured", "missing_code",
        "invalid_client", "invalid_grant", "invalid_request", "invalid_scope",
        "unauthorized_client", "token_exchange_failed", "invalid_token_response",
        "userinfo_failed", "invalid_userinfo",
        "missing_refresh_token", "token_persistence_failed", "callback_failed",
        "tls_certificate_verification_failed", "google_network_error",
        "provider_response_invalid", "calendar_scope_missing", "drive_scope_missing",
        "calendar_and_drive_scopes_missing", "identity_scope_missing",
    }
    safe_stage = stage if stage in safe_stages else "callback"
    safe_reason = reason if reason in safe_reasons else "callback_failed"
    logger.warning("Google OAuth callback failed: stage=%s reason=%s", safe_stage, safe_reason)
    return RedirectResponse(
        f"/?google=error&reason={safe_reason}#calendar",
        status_code=303,
        headers={"Cache-Control": "no-store"},
    )


def _connection(user_id: UUID) -> dict[str, Any] | None:
    """Internal helper for the connection step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    with database_session() as connection:
        # Use the server-side database here so authorization and response data follow the persisted state.
        return connection.execute(
            """SELECT user_id, google_subject, google_email, token_ciphertext
               FROM google_connections WHERE user_id = %s""",
            (user_id,),
        ).fetchone()


def google_connection_available(user_id: UUID) -> bool:
    """Return whether this P3 user has a Google connection, without exposing it."""
    return _connection(user_id) is not None


def list_selected_google_docs_for_user(user: dict[str, Any]) -> dict[str, Any]:
    """List only files selected by this P3 user under their current Google identity."""
    require_permission(user, DOCUMENT_READ_ROLE)
    user_id = user["user_id_value"]
    current = _connection(user_id)
    if not current:
        return {"items": [], "result_count": 0}
    with database_session() as connection:
        rows = connection.execute(
            """SELECT s.file_id, s.name
               FROM google_drive_selections AS s
               JOIN google_connections AS g
                 ON g.user_id = s.owner_user_id
                AND g.google_subject = s.google_subject
               WHERE s.owner_user_id = %s AND s.google_subject = %s
               ORDER BY s.created_at DESC, s.file_id
               LIMIT %s""",
            (user_id, current["google_subject"], MAX_ASSISTANT_SELECTED_DOCS),
        ).fetchall()
    items = [
        {
            "file_id": row["file_id"],
            "title": row["name"][:200],
            "source_url": f"https://docs.google.com/document/d/{quote(row['file_id'], safe='')}/edit",
        }
        for row in rows
    ]
    # Titles and IDs help the model select a previously picked file, but are not
    # treated as evidence until the separate read tool fetches its content.
    return {"items": items, "result_count": len(items)}


def search_selected_google_docs_for_user(
    user: dict[str, Any],
    query: str,
    *,
    selected_file_ids: set[str] | None = None,
) -> dict[str, Any]:
    """Retrieve relevant overlapping chunks from this user's selected Docs.

    The selected library is deliberately small, so P3 can rank fresh Drive
    content on demand without retaining a second copy of private documents.
    Title matches let requests such as "summarize the document X" retrieve the
    named file even when its title words do not appear in the body.
    """
    require_permission(user, DOCUMENT_READ_ROLE)
    terms = [
        term
        for term in dict.fromkeys(re.findall(r"[\w'-]{2,}", query.casefold()))
        if term not in GOOGLE_DOC_SEARCH_STOP_WORDS
    ]
    # A follow-up may refer to a previously cited document in another language,
    # so context-scoped retrieval can still use the bounded document excerpt.
    if not terms and selected_file_ids is None:
        return {"items": [], "result_count": 0}

    selected_docs = list_selected_google_docs_for_user(user)["items"]
    if selected_file_ids is not None:
        # Conversation context is only a hint from the browser. Restrict it to
        # documents the signed-in user still has selected right now.
        selected_docs = [
            item for item in selected_docs if item["file_id"] in selected_file_ids
        ]
    ranked_selections: list[tuple[float, dict[str, str]]] = []
    query_terms = set(terms)
    normalized_query = " ".join(re.findall(r"[\w'-]+", query.casefold()))
    for selection in selected_docs:
        normalized_title = " ".join(
            re.findall(r"[\w'-]+", selection["title"].casefold())
        )
        title_terms = set(re.findall(r"[\w'-]{2,}", selection["title"].casefold()))
        title_overlap = (
            1.0
            if normalized_title and normalized_title in normalized_query
            else len(query_terms & title_terms) / max(1, len(query_terms))
        )
        ranked_selections.append((title_overlap, selection))
    ranked_selections.sort(key=lambda item: (-item[0], item[1]["title"].casefold()))

    # If the question names a selected file, limit Google fetches to matching
    # titles. Otherwise search a bounded set of the selected library.
    named_matches = [item for item in ranked_selections if item[0] >= 0.60]
    candidates = named_matches[:3] if named_matches else ranked_selections[:MAX_ASSISTANT_DOC_SEARCH_FILES]
    matches: list[tuple[float, dict[str, str]]] = []
    for title_overlap, selection in candidates:
        try:
            document = _read_selected_google_doc(
                user["user_id_value"], selection["file_id"]
            )
        except HTTPException as error:
            if error.status_code == status.HTTP_404_NOT_FOUND:
                continue
            raise

        body = document["body"]
        if not body.strip():
            continue

        # Split on paragraph boundaries first, then use overlapping character
        # windows so facts near a boundary remain retrievable together.
        chunks: list[tuple[int, str]] = []
        cursor = 0
        while cursor < len(body):
            end = min(len(body), cursor + MAX_ASSISTANT_DOC_SEARCH_EXCERPT)
            if end < len(body):
                paragraph_end = body.rfind("\n", cursor + 500, end)
                if paragraph_end > cursor:
                    end = paragraph_end
            chunk = " ".join(body[cursor:end].split())
            if chunk:
                chunks.append((cursor, chunk))
            if end >= len(body):
                break
            cursor = max(cursor + 1, end - 140)

        scored_chunks: list[tuple[float, int, str]] = []
        for position, chunk in chunks:
            folded_chunk = chunk.casefold()
            term_hits = sum(min(3, folded_chunk.count(term)) for term in terms)
            coverage = sum(term in folded_chunk for term in terms)
            # A title match is strong evidence for a requested summary; for
            # ordinary topical questions, body matches determine relevance.
            score = coverage * 2.0 + min(term_hits, 8) + title_overlap * 4.0
            if coverage or title_overlap >= 0.60:
                scored_chunks.append((score, position, chunk))
        if not scored_chunks:
            if selected_file_ids is None:
                continue
            # The browser only supplies ids from an earlier assistant citation.
            # They are revalidated against this user's current Drive selection
            # above. When lexical matching fails (for example English question,
            # Danish document), use a small excerpt from that cited source so
            # the local model can resolve the follow-up in context.
            selected_chunks = sorted(chunks, key=lambda item: item[0])[:2]
            if not selected_chunks:
                continue
            excerpt = " â€¦ ".join(chunk for _, chunk in selected_chunks)
            excerpt = excerpt[: MAX_ASSISTANT_DOC_SEARCH_EXCERPT * 2]
            matches.append((0.0, {
                "file_id": document["file_id"],
                "title": document["title"][:200],
                "excerpt": excerpt,
                "source_url": document["source_url"],
            }))
            continue

        scored_chunks.sort(key=lambda item: (-item[0], item[1]))
        selected_chunks: list[tuple[int, str]] = []
        if title_overlap >= 0.60:
            # For an explicit title match, preserve document order for a
            # useful summary instead of returning only matching title terms.
            selected_chunks = sorted(chunks, key=lambda item: item[0])[:4]
        else:
            for _score, position, chunk in scored_chunks:
                if all(abs(position - picked_position) > MAX_ASSISTANT_DOC_SEARCH_EXCERPT for picked_position, _ in selected_chunks):
                    selected_chunks.append((position, chunk))
                if len(selected_chunks) == 3:
                    break
            selected_chunks.sort(key=lambda item: item[0])
        excerpt = " … ".join(chunk for _, chunk in selected_chunks)
        excerpt = excerpt[: MAX_ASSISTANT_DOC_SEARCH_EXCERPT * 2]
        matches.append((scored_chunks[0][0], {
            "file_id": document["file_id"],
            "title": document["title"][:200],
            "excerpt": excerpt,
            "source_url": document["source_url"],
        }))

    matches.sort(key=lambda item: (-item[0], item[1]["title"].casefold()))
    items = [item for _, item in matches[:3]]
    return {"items": items, "result_count": len(items)}


def read_selected_google_doc_for_user(
    user: dict[str, Any], file_id: str
) -> dict[str, Any]:
    """Read a bounded excerpt from a file selected by this user under this Google identity."""
    require_permission(user, DOCUMENT_READ_ROLE)
    if not FILE_ID_PATTERN.fullmatch(file_id):
        raise HTTPException(status_code=404, detail="Document not found.")
    doc = _read_selected_google_doc(user["user_id_value"], file_id)
    item = {
        "file_id": doc["file_id"],
        "title": doc["title"],
        "excerpt": doc["body"][:MAX_ASSISTANT_DOC_EXCERPT],
        "source_url": doc["source_url"],
    }
    return {"item": item, "result_count": 1}


def _save_tokens(user_id: UUID, subject: str, email: str | None, tokens: dict[str, Any]) -> None:
    """Internal helper for the save tokens step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    with database_session() as connection:
        # Use the server-side database here so authorization and response data follow the persisted state.
        connection.execute(
            """INSERT INTO google_connections (
                   user_id, google_subject, google_email, token_ciphertext, updated_at)
               VALUES (%s, %s, %s, %s, now())
               ON CONFLICT (user_id) DO UPDATE SET
                   google_subject = EXCLUDED.google_subject,
                   google_email = EXCLUDED.google_email,
                   token_ciphertext = EXCLUDED.token_ciphertext,
                   updated_at = now()""",
            (user_id, subject, email, _encrypt_tokens(user_id, tokens)),
        )


def _fresh_access_token(
    user_id: UUID,
    *,
    expected_google_subject: str | None = None,
) -> tuple[str, int]:
    """Internal helper for the fresh access token step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    row = _connection(user_id)
    if not row:
        raise HTTPException(status_code=409, detail="Connect a Google account first.")
    if expected_google_subject is not None and row["google_subject"] != expected_google_subject:
        raise HTTPException(status_code=404, detail="Document not found.")
    # Protect integration credentials at this boundary rather than exposing plaintext tokens to callers.
    tokens = _decrypt_tokens(user_id, row["token_ciphertext"])
    expires_at = float(tokens.get("expires_at", 0))
    access_token = tokens.get("access_token")
    if isinstance(access_token, str) and expires_at > datetime.now(timezone.utc).timestamp() + 90:
        return access_token, max(1, int(expires_at - datetime.now(timezone.utc).timestamp()))

    settings = _oauth_settings()
    refresh_token = tokens.get("refresh_token")
    if not settings or not isinstance(refresh_token, str):
        raise HTTPException(
            status_code=409,
            detail="Google authorization expired or was revoked. Reconnect your Google account to continue.",
        )
    client_id, client_secret = settings
    try:
        refreshed = _form_post(
            TOKEN_ENDPOINT,
            {
                "client_id": client_id,
                "client_secret": client_secret,
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
            },
        )
    except GoogleServiceError as error:
        raise HTTPException(
            status_code=409,
            detail="Google authorization expired or was revoked. Reconnect your Google account to continue.",
        ) from error
    new_access_token = refreshed.get("access_token")
    expires_in = refreshed.get("expires_in")
    if not isinstance(new_access_token, str) or not isinstance(expires_in, (int, float)):
        raise HTTPException(status_code=502, detail="Google did not return a usable access token.")
    tokens.update(refreshed)
    tokens["refresh_token"] = refreshed.get("refresh_token") or refresh_token
    tokens["expires_at"] = datetime.now(timezone.utc).timestamp() + float(expires_in)
    with database_session() as connection:
        updated = connection.execute(
            """UPDATE google_connections
               SET token_ciphertext = %s, updated_at = now()
               WHERE user_id = %s AND google_subject = %s
               RETURNING user_id""",
            (_encrypt_tokens(user_id, tokens), user_id, row["google_subject"]),
        ).fetchone()
    if not updated:
        raise HTTPException(status_code=409, detail="Google account changed. Reconnect and retry.")
    return new_access_token, int(expires_in)


def _has_granted_scope(user_id: UUID, row: dict[str, Any], scope: str) -> bool:
    """Check the stored OAuth grant without returning token data to callers."""
    try:
        tokens = _decrypt_tokens(user_id, row["token_ciphertext"])
    except HTTPException:
        return False
    granted_scopes = tokens.get("scope")
    return isinstance(granted_scopes, str) and scope in granted_scopes.split()


def _revoke_refresh_token(refresh_token: str) -> bool:
    """Revoke a Google grant without retaining provider response content."""
    request = URLRequest(
        REVOKE_ENDPOINT,
        data=urlencode({"token": refresh_token}).encode("utf-8"),
        method="POST",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    try:
        with urlopen(request, timeout=15) as response:
            return response.status == 200
    except HTTPError as error:
        if error.code == 400:
            try:
                response_body = json.loads(error.read().decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                return False
            # Google's invalid_token error means the token is already expired or revoked.
            return isinstance(response_body, dict) and response_body.get("error") == "invalid_token"
        return False
    except (URLError, TimeoutError, OSError):
        return False


def _safe_google_failure(error: Exception) -> HTTPException:
    """Internal helper for the safe google failure step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    if isinstance(error, GoogleAuthorizationError):
        return HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Google authorization expired or was revoked. Reconnect your Google account to continue.",
        )
    return HTTPException(
        status_code=status.HTTP_502_BAD_GATEWAY,
        detail="Google could not complete the request. Try again or reconnect your account.",
    )


@router.get("/status")
def google_status(user: CurrentUser) -> dict[str, Any]:
    """Handle the google status operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    row = _connection(user["user_id_value"])
    drive_scope_missing = bool(
        row and not _has_granted_scope(user["user_id_value"], row, DRIVE_SCOPE)
    )
    calendar_scope_missing = bool(
        row and not _has_granted_scope(user["user_id_value"], row, CALENDAR_SCOPE)
    )
    return {
        "oauth_configured": _oauth_settings() is not None,
        "picker_configured": False,
        "picker_disabled_reason": "Google Picker remains disabled; P3 lists Drive files through the server-side connection.",
        "connected": row is not None,
        "account_email": row["google_email"] if row else None,
        "drive_scope_missing": drive_scope_missing,
        "calendar_scope_missing": calendar_scope_missing,
    }


@router.get("/oauth/start")
def start_google_oauth(request: Request, user: CurrentUser) -> RedirectResponse:
    """Handle the start google oauth operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    settings = _oauth_settings()
    if not settings:
        raise HTTPException(status_code=503, detail="Google OAuth is not configured for this app.")
    # Generate this credential with a cryptographically secure source before returning or storing it.
    state = secrets.token_urlsafe(36)
    request.session["google_oauth_state"] = {
        "state": state,
        "user_id": str(user["user_id_value"]),
        "created_at": int(datetime.now(timezone.utc).timestamp()),
    }
    parameters = {
        "client_id": settings[0],
        "redirect_uri": REDIRECT_URI,
        "response_type": "code",
        "scope": " ".join(OAUTH_SCOPES),
        "state": state,
        "access_type": "offline",
        "prompt": "consent",
        "include_granted_scopes": "true",
    }
    response = RedirectResponse(f"{AUTHORIZATION_ENDPOINT}?{urlencode(parameters)}", status_code=303)
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@router.get("/oauth/callback")
def google_oauth_callback(
    request: Request,
    user: CurrentUser,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
) -> RedirectResponse:
    """Handle the google oauth callback operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    stored = request.session.pop("google_oauth_state", None)
    if not isinstance(stored, dict) or not isinstance(state, str):
        return _oauth_failure_redirect("state_validation", "invalid_callback")
    try:
        created_at = int(stored.get("created_at", 0))
    except (TypeError, ValueError):
        created_at = 0
    state_age = int(datetime.now(timezone.utc).timestamp()) - created_at
    valid_state = (
        isinstance(stored.get("state"), str)
        and hmac.compare_digest(stored["state"], state)
        and stored.get("user_id") == str(user["user_id_value"])
        and 0 <= state_age <= 600
    )
    settings = _oauth_settings()
    if not valid_state:
        return _oauth_failure_redirect("state_validation", "invalid_or_expired_state")
    if error:
        safe_error = _safe_oauth_error_code(error)
        if safe_error == "access_denied":
            return RedirectResponse(
                "/?google=cancelled#calendar",
                status_code=303,
                headers={"Cache-Control": "no-store"},
            )
        return _oauth_failure_redirect("callback", safe_error)
    if not settings:
        return _oauth_failure_redirect("callback", "oauth_not_configured")
    if not code:
        return _oauth_failure_redirect("callback", "missing_code")

    client_id, client_secret = settings
    stage = "token_exchange"
    try:
        token_result = _form_post(
            TOKEN_ENDPOINT,
            {
                "code": code,
                "client_id": client_id,
                "client_secret": client_secret,
                "redirect_uri": REDIRECT_URI,
                "grant_type": "authorization_code",
            },
        )
        stage = "token_validation"
        access_token = token_result.get("access_token")
        expires_in = token_result.get("expires_in")
        if not isinstance(access_token, str) or not isinstance(expires_in, (int, float)):
            return _oauth_failure_redirect(stage, "invalid_token_response")
        stage = "scope_validation"
        granted_scopes = token_result.get("scope")
        if granted_scopes is None:
            # OAuth permits omitting scope from the token response when it is
            # identical to the authorization request.
            granted_scope_set = set(OAUTH_SCOPES)
        elif isinstance(granted_scopes, str):
            granted_scope_set = set(granted_scopes.split())
        else:
            return _oauth_failure_redirect(stage, "invalid_token_response")

        # Google may return the canonical OAuth2 userinfo scope for the OIDC
        # `email` alias. Email is only a display convenience; the API scopes
        # and `openid` identity scope are the permissions required to connect.
        if USERINFO_EMAIL_SCOPE in granted_scope_set:
            granted_scope_set.add("email")
        missing_calendar_scope = CALENDAR_SCOPE not in granted_scope_set
        missing_drive_scope = DRIVE_SCOPE not in granted_scope_set
        missing_identity_scope = "openid" not in granted_scope_set
        if missing_calendar_scope or missing_drive_scope or missing_identity_scope:
            if missing_calendar_scope and missing_drive_scope:
                reason = "calendar_and_drive_scopes_missing"
            elif missing_calendar_scope:
                reason = "calendar_scope_missing"
            elif missing_drive_scope:
                reason = "drive_scope_missing"
            else:
                reason = "identity_scope_missing"
            return _oauth_failure_redirect(stage, reason)
        token_result["scope"] = " ".join(sorted(granted_scope_set))
        stage = "userinfo"
        user_info = _google_json(USERINFO_ENDPOINT, access_token)
        subject = user_info.get("sub")
        if not isinstance(subject, str) or not subject:
            return _oauth_failure_redirect(stage, "invalid_userinfo")

        stage = "refresh_token"
        old = _connection(user["user_id_value"])
        refresh_token = token_result.get("refresh_token")
        if not isinstance(refresh_token, str) and old:
            # Protect integration credentials at this boundary rather than exposing plaintext tokens to callers.
            old_tokens = _decrypt_tokens(user["user_id_value"], old["token_ciphertext"])
            refresh_token = old_tokens.get("refresh_token")
        if not isinstance(refresh_token, str):
            return _oauth_failure_redirect(stage, "missing_refresh_token")
        token_result["refresh_token"] = refresh_token
        token_result["expires_at"] = datetime.now(timezone.utc).timestamp() + float(expires_in)
        stage = "token_persistence"
        _save_tokens(user["user_id_value"], subject, user_info.get("email"), token_result)
    except GoogleOAuthProviderError as exception:
        return _oauth_failure_redirect(stage, exception.reason_code)
    except GoogleServiceError as exception:
        cause = exception.__cause__
        network_cause = cause.reason if isinstance(cause, URLError) else cause
        if isinstance(network_cause, ssl.SSLCertVerificationError):
            reason = "tls_certificate_verification_failed"
        elif isinstance(network_cause, (TimeoutError, OSError)):
            reason = "google_network_error"
        elif isinstance(cause, (UnicodeDecodeError, json.JSONDecodeError)):
            reason = "provider_response_invalid"
        else:
            reason = "userinfo_failed" if stage == "userinfo" else "token_exchange_failed"
        return _oauth_failure_redirect(stage, reason)
    except (HTTPException, RuntimeError, ValueError, TypeError):
        return _oauth_failure_redirect(stage, "callback_failed")
    except Exception:
        return _oauth_failure_redirect(stage, "token_persistence_failed" if stage == "token_persistence" else "callback_failed")

    return RedirectResponse("/?google=connected#calendar", status_code=303, headers={"Cache-Control": "no-store"})


@router.post("/disconnect")
def disconnect_google(
    request: Request,
    user: CurrentUser,
    # Enforce the request-level CSRF boundary before changing state or using privileged data.
    x_csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
) -> dict[str, bool]:
    """Handle the disconnect google operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    require_csrf(request, x_csrf_token)
    row = _connection(user["user_id_value"])
    access_revoked = False
    if row:
        try:
            tokens = _decrypt_tokens(user["user_id_value"], row["token_ciphertext"])
        except HTTPException:
            tokens = {}
        refresh_token = tokens.get("refresh_token")
        if isinstance(refresh_token, str):
            access_revoked = _revoke_refresh_token(refresh_token)
    with database_session() as connection:
        connection.execute(
            "DELETE FROM google_drive_selections WHERE owner_user_id = %s",
            (user["user_id_value"],),
        )
        connection.execute(
            "DELETE FROM google_connections WHERE user_id = %s",
            (user["user_id_value"],),
        )
    return {"disconnected": True, "google_access_revoked": access_revoked}


@router.post("/picker-token")
def google_picker_token(
    request: Request,
    user: CurrentUser,
    # Enforce the request-level CSRF boundary before changing state or using privileged data.
    x_csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
) -> dict[str, Any]:
    """Reject the legacy Picker token route without returning any OAuth token."""
    require_csrf(request, x_csrf_token)
    require_permission(user, DOCUMENT_READ_ROLE)
    raise HTTPException(
        status_code=503,
        detail="Google Picker is disabled because it requires sending an access token to the browser.",
    )


@router.get("/calendar/events")
def calendar_events(
    user: CurrentUser,
    time_min: datetime = Query(alias="timeMin"),
    time_max: datetime = Query(alias="timeMax"),
) -> dict[str, list[dict[str, Any]]]:
    """Handle the calendar events operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    return {"items": read_calendar_events_for_user(user["user_id_value"], time_min, time_max)}


def read_calendar_events_for_user(
    user_id: UUID,
    time_min: datetime,
    time_max: datetime,
    *,
    event_limit: int = 250,
) -> list[dict[str, Any]]:
    """Read bounded events for one P3 user's connected primary calendar and exact range."""
    if time_min.tzinfo is None or time_max.tzinfo is None or time_min >= time_max:
        raise HTTPException(status_code=422, detail="A valid calendar date range is required.")
    if time_max - time_min > timedelta(days=93):
        raise HTTPException(status_code=422, detail="Calendar ranges are limited to 93 days.")
    if not 1 <= event_limit <= 250:
        raise ValueError("event_limit must be between 1 and 250")
    access_token, _ = _fresh_access_token(user_id)
    parameters = {
        "timeMin": time_min.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
        "timeMax": time_max.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
        "maxResults": str(min(event_limit, 100)),
        "singleEvents": "true",
        "orderBy": "startTime",
        "showDeleted": "false",
        "fields": "items(id,summary,start,end,status),nextPageToken",
    }
    items: list[dict[str, Any]] = []
    try:
        for _ in range(3):
            result = _google_json(f"{CALENDAR_API}/calendars/primary/events?{urlencode(parameters)}", access_token)
            for item in result.get("items", []):
                if len(items) >= event_limit:
                    break
                if item.get("status") == "cancelled":
                    continue
                start = item.get("start") or {}
                end = item.get("end") or {}
                items.append(
                    {
                        "id": item.get("id"),
                        "summary": item.get("summary") or "(No title)",
                        "start": start.get("dateTime") or start.get("date"),
                        "end": end.get("dateTime") or end.get("date"),
                        "all_day": "date" in start and "dateTime" not in start,
                    }
                )
            if len(items) >= event_limit:
                break
            next_page = result.get("nextPageToken")
            if not isinstance(next_page, str):
                break
            parameters["pageToken"] = next_page
    except GoogleServiceError as error:
        raise _safe_google_failure(error) from error
    return items[:event_limit]


def _audit_calendar_event_create(
    request: Request,
    user: dict[str, Any],
    *,
    outcome: str,
    result_count: int,
    reason_code: str | None = None,
) -> None:
    correlation_id = getattr(request.state, "correlation_id", None)
    if not isinstance(correlation_id, UUID):
        correlation_id = UUID(bytes=secrets.token_bytes(16), version=4)
    with database_session() as connection:
        append_retrieval_event(
            connection,
            correlation_id=correlation_id,
            actor_user_id=user["user_id_value"],
            operation_key="google.calendar.create",
            outcome=outcome,  # type: ignore[arg-type]
            result_count=result_count,
            reason_code=reason_code,  # type: ignore[arg-type]
        )


@router.post("/calendar/events")
def create_calendar_event(
    payload: GoogleCalendarEventCreate,
    request: Request,
    user: CurrentUser,
    x_csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
) -> dict[str, Any]:
    """Create one user-confirmed event on this user's primary Google Calendar."""
    require_csrf(request, x_csrf_token)
    if (
        payload.start.tzinfo is None
        or payload.end.tzinfo is None
        or payload.start >= payload.end
        or payload.end - payload.start > timedelta(hours=12)
        or payload.start < datetime.now(timezone.utc) - timedelta(minutes=5)
    ):
        raise HTTPException(status_code=422, detail="Choose a valid future event time no longer than 12 hours.")
    attendees = [email.strip().lower() for email in payload.attendees]
    if (
        len(attendees) > 10
        or len(set(attendees)) != len(attendees)
        or any(not EMAIL_ADDRESS_PATTERN.fullmatch(email) for email in attendees)
    ):
        raise HTTPException(status_code=422, detail="Check the event guest email addresses.")

    current = _connection(user["user_id_value"])
    if not current:
        _audit_calendar_event_create(
            request, user, outcome="denied", result_count=0, reason_code="permission_denied"
        )
        raise HTTPException(status_code=409, detail="Connect Google Calendar before creating an event.")
    if not _has_granted_scope(user["user_id_value"], current, CALENDAR_SCOPE):
        _audit_calendar_event_create(
            request, user, outcome="denied", result_count=0, reason_code="permission_denied"
        )
        raise HTTPException(
            status_code=409,
            detail="Reconnect Google and grant permission to add events to your primary calendar.",
        )

    access_token, _ = _fresh_access_token(
        user["user_id_value"], expected_google_subject=current["google_subject"]
    )
    event_id = f"p3{payload.draft_id.hex}"
    event_payload = {
        "id": event_id,
        "summary": payload.summary,
        "description": payload.description,
        "start": {"dateTime": payload.start.isoformat()},
        "end": {"dateTime": payload.end.isoformat()},
        "extendedProperties": {"private": {"p3DraftId": str(payload.draft_id)}},
    }
    if attendees:
        event_payload["attendees"] = [{"email": email} for email in attendees]
    send_updates = "all" if attendees else "none"
    event_url = f"{CALENDAR_API}/calendars/primary/events?sendUpdates={send_updates}"
    try:
        try:
            content = _google_request(
                event_url,
                method="POST",
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                },
                body=json.dumps(event_payload, separators=(",", ":")).encode("utf-8"),
            )
            created = json.loads(content.decode("utf-8"))
        except GoogleConflictError:
            # The draft UUID is also the Google event ID, so retrying a
            # confirmed request cannot create a duplicate event.
            created = _google_json(
                f"{CALENDAR_API}/calendars/primary/events/{quote(event_id, safe='')}",
                access_token,
            )
            private = (created.get("extendedProperties") or {}).get("private", {})
            if private.get("p3DraftId") != str(payload.draft_id):
                _audit_calendar_event_create(
                    request, user, outcome="denied", result_count=0, reason_code="invalid_tool_call"
                )
                raise HTTPException(status_code=409, detail="This event ID is already in use.")
        if not isinstance(created, dict) or created.get("id") != event_id:
            raise GoogleServiceError
        result = {
            "created": True,
            "event": {
                "id": event_id,
                "summary": str(created.get("summary", payload.summary))[:200],
                "start": (created.get("start") or {}).get("dateTime", payload.start.isoformat()),
                "end": (created.get("end") or {}).get("dateTime", payload.end.isoformat()),
                "html_link": created.get("htmlLink"),
            },
        }
    except HTTPException:
        raise
    except (GoogleServiceError, UnicodeDecodeError, json.JSONDecodeError) as error:
        _audit_calendar_event_create(
            request, user, outcome="error", result_count=0, reason_code="tool_error"
        )
        raise _safe_google_failure(error) from error

    _audit_calendar_event_create(request, user, outcome="success", result_count=1)
    return result


@router.get("/drive/files")
def list_selected_drive_files(user: CurrentUser) -> dict[str, list[dict[str, Any]]]:
    """Handle the list selected drive files operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    require_permission(user, DOCUMENT_READ_ROLE)
    current = _connection(user["user_id_value"])
    if not current:
        return {"items": []}
    with database_session() as connection:
        # Use the server-side database here so authorization and response data follow the persisted state.
        rows = connection.execute(
            """SELECT s.file_id, s.name, s.mime_type, s.modified_time, s.created_at
               FROM google_drive_selections AS s
               JOIN google_connections AS g
                 ON g.user_id = s.owner_user_id
                AND g.google_subject = s.google_subject
               WHERE s.owner_user_id = %s AND s.google_subject = %s
               ORDER BY s.created_at DESC, s.file_id""",
            (user["user_id_value"], current["google_subject"]),
        ).fetchall()
    return {
        "items": [
            {
                "file_id": row["file_id"],
                "name": row["name"],
                "mime_type": row["mime_type"],
                "modified_time": row["modified_time"],
                "source": "Your Google Drive",
            }
            for row in rows
        ]
    }


@router.get("/drive/available-files")
def list_available_google_docs(
    user: CurrentUser,
    q: str = Query(default="", max_length=120),
    page_token: str | None = Query(default=None, max_length=2048),
) -> dict[str, Any]:
    """List Docs through this user's server-side read-only Drive grant."""
    require_permission(user, DOCUMENT_READ_ROLE)
    current = _connection(user["user_id_value"])
    if not current:
        return {"items": []}
    if not _has_granted_scope(user["user_id_value"], current, DRIVE_SCOPE):
        raise HTTPException(
            status_code=409,
            detail="Reconnect Google and grant read-only Drive access to choose documents.",
        )
    access_token, _ = _fresh_access_token(
        user["user_id_value"], expected_google_subject=current["google_subject"]
    )
    drive_query = f"mimeType = '{DOCS_MIME_TYPE}' and trashed = false"
    search = q.strip()
    if search:
        escaped_search = search.replace("\\", "\\\\").replace("'", "\\'")
        drive_query += f" and name contains '{escaped_search}'"
    parameters = {
        "q": drive_query,
        "spaces": "drive",
        "pageSize": "100",
        "orderBy": "modifiedTime desc",
        "fields": "nextPageToken,files(id,name,mimeType,modifiedTime)",
    }
    if page_token:
        parameters["pageToken"] = page_token
    try:
        result = _google_json(f"{DRIVE_API}/files?{urlencode(parameters)}", access_token)
    except GoogleServiceError as error:
        raise _safe_google_failure(error) from error
    files = result.get("files", [])
    if not isinstance(files, list):
        raise HTTPException(status_code=502, detail="Google returned an invalid file list.")
    items = []
    for file in files[:100]:
        if not isinstance(file, dict):
            continue
        file_id = file.get("id")
        name = file.get("name")
        mime_type = file.get("mimeType")
        if (
            not isinstance(file_id, str)
            or not FILE_ID_PATTERN.fullmatch(file_id)
            or not isinstance(name, str)
            or mime_type != DOCS_MIME_TYPE
        ):
            continue
        items.append(
            {
                "file_id": file_id,
                "name": name[:200],
                "modified_time": file.get("modifiedTime"),
            }
        )
    next_page_token = result.get("nextPageToken")
    return {
        "items": items,
        "next_page_token": next_page_token if isinstance(next_page_token, str) else None,
    }


@router.post("/drive/files", status_code=status.HTTP_201_CREATED)
def select_drive_file(
    payload: GoogleFileSelection,
    request: Request,
    user: CurrentUser,
    # Enforce the request-level CSRF boundary before changing state or using privileged data.
    x_csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
) -> dict[str, str]:
    """Handle the select drive file operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    require_csrf(request, x_csrf_token)
    require_permission(user, DOCUMENT_READ_ROLE)
    current = _connection(user["user_id_value"])
    if not current:
        raise HTTPException(status_code=409, detail="Connect a Google account first.")
    google_subject = current["google_subject"]
    access_token, _ = _fresh_access_token(
        user["user_id_value"], expected_google_subject=google_subject
    )
    url = f"{DRIVE_API}/files/{quote(payload.file_id, safe='')}?{urlencode({'fields': 'id,name,mimeType,modifiedTime'})}"
    try:
        metadata = _google_json(url, access_token)
    except GoogleServiceError as error:
        raise _safe_google_failure(error) from error
    if metadata.get("id") != payload.file_id or metadata.get("mimeType") != DOCS_MIME_TYPE:
        raise HTTPException(status_code=422, detail="Only Google Docs files can be opened here.")
    name = metadata.get("name")
    if not isinstance(name, str) or not name.strip():
        raise HTTPException(status_code=422, detail="Google did not return a usable document name.")
    modified_time = metadata.get("modifiedTime")
    try:
        parsed_modified_time = datetime.fromisoformat(modified_time.replace("Z", "+00:00")) if isinstance(modified_time, str) else None
    except ValueError:
        parsed_modified_time = None
    with database_session() as connection:
        inserted = connection.execute(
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
            (
                user["user_id_value"],
                payload.file_id,
                name,
                DOCS_MIME_TYPE,
                parsed_modified_time,
                user["user_id_value"],
                google_subject,
            ),
        ).fetchone()
    if not inserted:
        raise HTTPException(status_code=409, detail="Google account changed. Select the document again.")
    return {"file_id": payload.file_id, "name": name}


@router.delete("/drive/files/{file_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_drive_file(
    file_id: str,
    request: Request,
    user: CurrentUser,
    x_csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
) -> Response:
    """Remove a Google Doc from this P3 user's selected files."""
    require_csrf(request, x_csrf_token)
    require_permission(user, DOCUMENT_READ_ROLE)
    if not FILE_ID_PATTERN.fullmatch(file_id):
        raise HTTPException(status_code=404, detail="Document not found.")
    current = _connection(user["user_id_value"])
    if not current:
        raise HTTPException(status_code=404, detail="Document not found.")
    with database_session() as connection:
        deleted = connection.execute(
            """DELETE FROM google_drive_selections
               WHERE owner_user_id = %s AND file_id = %s AND google_subject = %s
               RETURNING file_id""",
            (user["user_id_value"], file_id, current["google_subject"]),
        ).fetchone()
    if not deleted:
        raise HTTPException(status_code=404, detail="Document not found.")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/drive/files/{file_id}")
def get_selected_drive_file(file_id: str, user: CurrentUser) -> dict[str, str]:
    """Handle the get selected drive file operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    require_permission(user, DOCUMENT_READ_ROLE)
    if not FILE_ID_PATTERN.fullmatch(file_id):
        raise HTTPException(status_code=404, detail="Document not found.")
    return _read_selected_google_doc(user["user_id_value"], file_id)


def _read_selected_google_doc(user_id: UUID, file_id: str) -> dict[str, str]:
    """Read only a file selected by this P3 user under their current Google identity."""
    current = _connection(user_id)
    if not current or not FILE_ID_PATTERN.fullmatch(file_id):
        raise HTTPException(status_code=404, detail="Document not found.")
    with database_session() as connection:
        selected = connection.execute(
            """SELECT s.name, s.google_subject
               FROM google_drive_selections AS s
               JOIN google_connections AS g
                 ON g.user_id = s.owner_user_id
                AND g.google_subject = s.google_subject
               WHERE s.owner_user_id = %s AND s.file_id = %s
                 AND s.google_subject = %s""",
            (user_id, file_id, current["google_subject"]),
        ).fetchone()
    if not selected:
        raise HTTPException(status_code=404, detail="Document not found.")
    access_token, _ = _fresh_access_token(
        user_id, expected_google_subject=selected["google_subject"]
    )
    url = f"{DRIVE_API}/files/{quote(file_id, safe='')}/export?{urlencode({'mimeType': 'text/plain'})}"
    try:
        content = _google_request(url, headers={"Authorization": f"Bearer {access_token}", "Accept": "text/plain"})
    except HTTPError as error:
        raise _safe_google_failure(error) from error
    except GoogleServiceError as error:
        raise _safe_google_failure(error) from error
    if len(content) > MAX_EXPORTED_BYTES:
        raise HTTPException(status_code=413, detail="This Google Doc is too large to open here.")
    try:
        body = content.decode("utf-8")
    except UnicodeDecodeError as error:
        raise HTTPException(status_code=502, detail="Google returned an unsupported document format.") from error
    return {
        "file_id": file_id,
        "title": selected["name"],
        "body": body,
        "source": "Your Google Drive",
        "source_url": f"https://docs.google.com/document/d/{quote(file_id, safe='')}/edit",
    }
