"""Per-user, read-only Google Calendar and Drive integration."""

import base64
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import os
import re
import secrets
from typing import Annotated, Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, quote
from urllib.request import Request as URLRequest, urlopen
from uuid import UUID

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import APIRouter, Header, HTTPException, Query, Request, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, ConfigDict, StringConstraints

from app.auth import CurrentUser, require_csrf
from app.database import database_session
from app.policy import DOCUMENT_READ_ROLE, require_permission


router = APIRouter(prefix="/google", tags=["Google connections"])

REDIRECT_URI = "http://127.0.0.1:8000/google/oauth/callback"
CALENDAR_SCOPE = "https://www.googleapis.com/auth/calendar.events.owned.readonly"
DRIVE_SCOPE = "https://www.googleapis.com/auth/drive.file"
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
FILE_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,256}$")


class GoogleServiceError(Exception):
    """Upstream failure without carrying sensitive provider response content."""


class GoogleAuthorizationError(GoogleServiceError):
    """Google rejected an API request because its authorization is no longer valid."""


class GoogleFileSelection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    file_id: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=256, pattern=r"^[A-Za-z0-9_-]+$"),
    ]


def _oauth_settings() -> tuple[str, str] | None:
    """Internal helper for the oauth settings step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    client_id = os.environ.get("GOOGLE_CLIENT_ID", "").strip()
    client_secret = os.environ.get("GOOGLE_CLIENT_SECRET", "").strip()
    if not client_id or not client_secret:
        return None
    return client_id, client_secret


def _picker_settings() -> tuple[str, str] | None:
    """Internal helper for the picker settings step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    api_key = os.environ.get("GOOGLE_PICKER_API_KEY", "").strip()
    project_number = os.environ.get("GOOGLE_PROJECT_NUMBER", "").strip()
    if not api_key or not project_number:
        return None
    return api_key, project_number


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
        result = json.loads(content.decode("utf-8"))
        if not isinstance(result, dict) or "error" in result:
            raise GoogleServiceError
        return result
    except (HTTPError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise GoogleServiceError from error


def _connection(user_id: UUID) -> dict[str, Any] | None:
    """Internal helper for the connection step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    with database_session() as connection:
        # Use the server-side database here so authorization and response data follow the persisted state.
        return connection.execute(
            """SELECT user_id, google_subject, google_email, token_ciphertext
               FROM google_connections WHERE user_id = %s""",
            (user_id,),
        ).fetchone()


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


def _fresh_access_token(user_id: UUID) -> tuple[str, int]:
    """Internal helper for the fresh access token step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    row = _connection(user_id)
    if not row:
        raise HTTPException(status_code=409, detail="Connect a Google account first.")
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
    _save_tokens(user_id, row["google_subject"], row["google_email"], tokens)
    return new_access_token, int(expires_in)


def _fresh_picker_access_token(user_id: UUID) -> tuple[str, int]:
    """Mint a short-lived drive.file-only access token for Picker in browser memory."""
    row = _connection(user_id)
    if not row:
        raise HTTPException(status_code=409, detail="Connect a Google account first.")
    # Protect integration credentials at this boundary rather than exposing plaintext tokens to callers.
    tokens = _decrypt_tokens(user_id, row["token_ciphertext"])
    refresh_token = tokens.get("refresh_token")
    settings = _oauth_settings()
    if not settings or not isinstance(refresh_token, str):
        raise HTTPException(
            status_code=409,
            detail="Google authorization expired or was revoked. Reconnect your Google account to continue.",
        )
    client_id, client_secret = settings
    try:
        result = _form_post(
            TOKEN_ENDPOINT,
            {
                "client_id": client_id,
                "client_secret": client_secret,
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
                "scope": DRIVE_SCOPE,
            },
        )
    except GoogleServiceError as error:
        raise HTTPException(
            status_code=409,
            detail="Google authorization expired or was revoked. Reconnect your Google account to continue.",
        ) from error
    access_token = result.get("access_token")
    expires_in = result.get("expires_in")
    granted_scopes = result.get("scope")
    if (
        not isinstance(access_token, str)
        or not isinstance(expires_in, (int, float))
        or not isinstance(granted_scopes, str)
        or set(granted_scopes.split()) != {DRIVE_SCOPE}
    ):
        raise HTTPException(status_code=502, detail="Google did not return a limited Picker access token.")
    return access_token, int(expires_in)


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
    picker = _picker_settings()
    payload: dict[str, Any] = {
        "oauth_configured": _oauth_settings() is not None,
        "picker_configured": picker is not None,
        "connected": row is not None,
        "account_email": row["google_email"] if row else None,
    }
    if picker:
        payload["picker_api_key"] = picker[0]
        payload["project_number"] = picker[1]
    return payload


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
    safe_redirect = "/?google=error#calendar"
    if not isinstance(stored, dict) or not isinstance(state, str):
        return RedirectResponse(safe_redirect, status_code=303, headers={"Cache-Control": "no-store"})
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
        return RedirectResponse(safe_redirect, status_code=303, headers={"Cache-Control": "no-store"})
    if error:
        redirect = "/?google=cancelled#calendar" if error == "access_denied" else safe_redirect
        return RedirectResponse(redirect, status_code=303, headers={"Cache-Control": "no-store"})
    if not code or not settings:
        return RedirectResponse(safe_redirect, status_code=303, headers={"Cache-Control": "no-store"})

    client_id, client_secret = settings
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
        access_token = token_result.get("access_token")
        expires_in = token_result.get("expires_in")
        if not isinstance(access_token, str) or not isinstance(expires_in, (int, float)):
            raise GoogleServiceError
        granted_scopes = token_result.get("scope")
        if not isinstance(granted_scopes, str) or not set(OAUTH_SCOPES).issubset(granted_scopes.split()):
            raise GoogleServiceError
        user_info = _google_json(USERINFO_ENDPOINT, access_token)
        subject = user_info.get("sub")
        if not isinstance(subject, str) or not subject:
            raise GoogleServiceError

        old = _connection(user["user_id_value"])
        refresh_token = token_result.get("refresh_token")
        if not isinstance(refresh_token, str) and old:
            # Protect integration credentials at this boundary rather than exposing plaintext tokens to callers.
            old_tokens = _decrypt_tokens(user["user_id_value"], old["token_ciphertext"])
            refresh_token = old_tokens.get("refresh_token")
        if not isinstance(refresh_token, str):
            raise GoogleServiceError
        token_result["refresh_token"] = refresh_token
        token_result["expires_at"] = datetime.now(timezone.utc).timestamp() + float(expires_in)
        _save_tokens(user["user_id_value"], subject, user_info.get("email"), token_result)
    except (GoogleServiceError, HTTPException, RuntimeError, ValueError, TypeError) as exception:
        return RedirectResponse(safe_redirect, status_code=303, headers={"Cache-Control": "no-store"})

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
    """Handle the google picker token operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    require_csrf(request, x_csrf_token)
    require_permission(user, DOCUMENT_READ_ROLE)
    if not _picker_settings():
        raise HTTPException(status_code=503, detail="Google Drive Picker is not configured for this app.")
    access_token, expires_in = _fresh_picker_access_token(user["user_id_value"])
    return {"access_token": access_token, "expires_in": expires_in}


@router.get("/calendar/events")
def calendar_events(
    user: CurrentUser,
    time_min: datetime = Query(alias="timeMin"),
    time_max: datetime = Query(alias="timeMax"),
) -> dict[str, list[dict[str, Any]]]:
    """Handle the calendar events operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    if time_min.tzinfo is None or time_max.tzinfo is None or time_min >= time_max:
        raise HTTPException(status_code=422, detail="A valid calendar date range is required.")
    if time_max - time_min > timedelta(days=93):
        raise HTTPException(status_code=422, detail="Calendar ranges are limited to 93 days.")
    access_token, _ = _fresh_access_token(user["user_id_value"])
    parameters = {
        "timeMin": time_min.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
        "timeMax": time_max.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
        "maxResults": "100",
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
            next_page = result.get("nextPageToken")
            if not isinstance(next_page, str) or len(items) >= 250:
                break
            parameters["pageToken"] = next_page
    except GoogleServiceError as error:
        raise _safe_google_failure(error) from error
    return {"items": items[:250]}


@router.get("/drive/files")
def list_selected_drive_files(user: CurrentUser) -> dict[str, list[dict[str, Any]]]:
    """Handle the list selected drive files operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    require_permission(user, DOCUMENT_READ_ROLE)
    with database_session() as connection:
        # Use the server-side database here so authorization and response data follow the persisted state.
        rows = connection.execute(
            """SELECT file_id, name, mime_type, modified_time, created_at
               FROM google_drive_selections WHERE owner_user_id = %s
               ORDER BY created_at DESC, file_id""",
            (user["user_id_value"],),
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
    access_token, _ = _fresh_access_token(user["user_id_value"])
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
        connection.execute(
            """INSERT INTO google_drive_selections (owner_user_id, file_id, name, mime_type, modified_time)
               VALUES (%s, %s, %s, %s, %s)
               ON CONFLICT (owner_user_id, file_id) DO UPDATE SET
                   name = EXCLUDED.name, mime_type = EXCLUDED.mime_type,
                   modified_time = EXCLUDED.modified_time""",
            (user["user_id_value"], payload.file_id, name, DOCS_MIME_TYPE, parsed_modified_time),
        )
    return {"file_id": payload.file_id, "name": name}


@router.get("/drive/files/{file_id}")
def get_selected_drive_file(file_id: str, user: CurrentUser) -> dict[str, str]:
    """Handle the get selected drive file operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    require_permission(user, DOCUMENT_READ_ROLE)
    if not FILE_ID_PATTERN.fullmatch(file_id):
        raise HTTPException(status_code=404, detail="Document not found.")
    with database_session() as connection:
        # Use the server-side database here so authorization and response data follow the persisted state.
        selected = connection.execute(
            """SELECT name FROM google_drive_selections
               WHERE owner_user_id = %s AND file_id = %s""",
            (user["user_id_value"], file_id),
        ).fetchone()
    if not selected:
        raise HTTPException(status_code=404, detail="Document not found.")
    access_token, _ = _fresh_access_token(user["user_id_value"])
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
    return {"file_id": file_id, "title": selected["name"], "body": body, "source": "Your Google Drive"}
