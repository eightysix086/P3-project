"""Private Google Docs creation through an already claimed action ticket."""

from collections.abc import Callable
from datetime import datetime, timezone
import json
import re
from secrets import token_urlsafe
from typing import Annotated, Any, Literal
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, StringConstraints, field_validator

from app import google
from app.database import database_session

DOCS_API = "https://docs.googleapis.com/v1/documents"
# These characters cannot be reliably represented by a Docs insertText request.
_UNSUPPORTED_TEXT = re.compile(r"[\x00-\x08\x0b-\x1f\ud800-\udfff\ue000-\uf8ff]")
_FIELDS = "id,name,mimeType,createdTime,ownedByMe,parents,trashed,appProperties"
_PERMISSION_FIELDS = "id,type,role,emailAddress,deleted,expirationTime"


class CompanyReader(BaseModel):
    # The server binds the recipient to the designated company administrator's verified Google identity.
    model_config = ConfigDict(extra="forbid", frozen=True)
    email: Annotated[str, StringConstraints(min_length=3, max_length=254)]
    binding: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


class GoogleDocumentDraft(BaseModel):
    # The backend chooses the destination and reader. The approved ticket saves both choices.
    model_config = ConfigDict(extra="forbid")
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    body: Annotated[str, StringConstraints(min_length=1, max_length=10000)]
    destination: Literal["my_drive_root"] = "my_drive_root"
    company_reader: CompanyReader | None = None

    @field_validator("body")
    @classmethod
    def validate_body(cls, body: str) -> str:
        if not body.strip() or _UNSUPPORTED_TEXT.search(body):
            raise ValueError("Google Docs requires nonempty text without unsupported characters.")
        return body


class GoogleDocumentShare(BaseModel):
    model_config = ConfigDict(extra="forbid")
    document_id: UUID
    title: Annotated[str, StringConstraints(min_length=1, max_length=200)]
    company_reader: CompanyReader


class GoogleDocumentExecutionError(Exception):
    """Safe status for an operation that cannot be reported as completed."""

    def __init__(self, message: str):
        super().__init__(message)
        self.public_message = message


def google_document_url(file_id: str) -> str:
    return f"https://docs.google.com/document/d/{quote(file_id, safe='')}/edit"


def company_reader_for(owner_id: UUID) -> CompanyReader | None:
    # The existing dedicated CEO account is the sharing recipient. Other administrator accounts
    # still need their own Google permissions before reading a registered file.
    with database_session() as connection:
        admin = connection.execute("""
            SELECT g.user_id, g.google_subject, g.google_email FROM google_connections g
            JOIN users u USING (user_id)
            JOIN user_roles ur USING (user_id) JOIN roles r USING (role_id)
            WHERE u.identity_subject = 'administrator.demo' AND u.is_active AND r.is_active AND NOT g.identity_conflict
              AND r.role_key = 'administrator'
        """).fetchone()
    if not admin or admin["user_id"] == owner_id or not admin["google_email"]:
        return None
    return CompanyReader(email=admin["google_email"],
                         binding=google._subject_binding(admin["user_id"], admin["google_subject"]))


def require_current_company_reader(owner_id: UUID, recipient: CompanyReader) -> None:
    if company_reader_for(owner_id) != recipient:
        raise GoogleDocumentExecutionError("The approved company reader's Google connection changed. Prepare a new ticket.")


def _existing_reader(file_url: str, token: str, email: str) -> bool:
    return any(_is_reader(entry, email) for entry in _file_permissions(file_url, token))


def _is_reader(permission: dict[str, Any], email: str) -> bool:
    if (permission.get("type") != "user" or permission.get("deleted")
            or permission.get("emailAddress", "").casefold() != email.casefold()
            or permission.get("role") not in {"reader", "commenter", "writer", "owner"}):
        return False
    expiry = permission.get("expirationTime")
    return not expiry or datetime.fromisoformat(expiry) > datetime.now(timezone.utc)


_TEMPORARY_GRANT_ERRORS = {
    "google_expiration_unavailable": "Google Drive does not support expiring permissions for this document's owner. No access was granted.",
    "google_connection_changed": "The owner or requester must reconnect their approved Google account. No access was granted.",
    "google_existing_access": "Google already gives the requester access independently. The existing permission was left in place.",
    "google_grant_unconfirmed": "Google did not confirm an expiring reader permission. P3 access was withheld.",
}


class TemporaryGoogleGrantError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(_TEMPORARY_GRANT_ERRORS[code])
        self.code = code
        self.public_message = _TEMPORARY_GRANT_ERRORS[code]


def temporary_grant_message(code: str | None) -> str | None:
    return _TEMPORARY_GRANT_ERRORS.get(code)


def _file_permissions(file_url: str, token: str) -> list[dict[str, Any]]:
    params = urlencode({"fields": f"nextPageToken,permissions({_PERMISSION_FIELDS})", "pageSize": 100})
    page = google._google_json(f"{file_url}/permissions?{params}", token)
    if page.get("nextPageToken") or not isinstance(page.get("permissions"), list):
        raise google.GoogleServiceError
    return [entry for entry in page["permissions"] if not entry.get("deleted")]


def _provider_cannot_expire(error: google.GoogleServiceError) -> bool:
    cause = error.__cause__
    if not isinstance(cause, HTTPError) or cause.code not in {400, 403}:
        return False
    try:
        detail = json.loads(cause.read()).get("error", {})
        return any(row.get("reason") == "cannotSetExpiration" for row in detail.get("errors", []))
    except (ValueError, AttributeError, OSError):
        return False


def grant_temporary_google_reader(
    document: dict, requester_id: UUID, requester_binding: str, expiry: datetime,
) -> str:
    """Use the file owner's narrow grant to add one provider-expiring reader permission."""
    owner_id = document["owner_user_id"]
    requester = google._connection(requester_id)
    owner = google._connection(owner_id)
    if (not requester or not requester["google_email"] or not owner or requester_id == owner_id
            or owner["google_subject"] != document["google_subject"]
            or owner["google_subject"] == requester["google_subject"]
            or google._subject_binding(requester_id, requester["google_subject"]) != requester_binding):
        raise TemporaryGoogleGrantError("google_connection_changed")

    try:
        owner_token, _ = google._fresh_access_token(owner_id, expected_google_subject=owner["google_subject"],
                                                   required_scope=google.DRIVE_FILE_SCOPE)
        reader_token, _ = google._fresh_access_token(requester_id, expected_google_subject=requester["google_subject"])
    except (google.GoogleAuthorizationError, google.GoogleServiceError) as error:
        raise TemporaryGoogleGrantError("google_connection_changed") from error

    file_id = document["drive_file_id"]
    file_url = f"{google.DRIVE_API}/files/{quote(file_id, safe='')}"
    email = requester["google_email"]
    try:
        metadata = google._google_json(f"{file_url}?{urlencode({'fields': _FIELDS})}", owner_token)
        if not _matches(metadata, str(document["ticket_id"])) or metadata["id"] != file_id:
            raise google.GoogleServiceError
        about = google._google_json(f"{google.DRIVE_API}/about?fields=user(permissionId,emailAddress)", reader_token)
        reader = about.get("user", {})
        permission_id = reader.get("permissionId")
        if not permission_id or reader.get("emailAddress", "").casefold() != email.casefold():
            raise TemporaryGoogleGrantError("google_connection_changed")

        existing = _file_permissions(file_url, owner_token)
        if any(entry.get("id") == permission_id or entry.get("emailAddress", "").casefold() == email.casefold()
               for entry in existing):
            raise TemporaryGoogleGrantError("google_existing_access")
        # A separate inherited or group permission would outlive the new individual permission.
        try:
            google._google_json(f"{file_url}?fields=id", reader_token)
        except google.GoogleServiceError as error:
            if not isinstance(error.__cause__, HTTPError) or error.__cause__.code not in {403, 404}:
                raise
        else:
            raise TemporaryGoogleGrantError("google_existing_access")
        if google.google_connection_binding(requester_id) != requester_binding or expiry <= datetime.now(timezone.utc):
            raise TemporaryGoogleGrantError("google_connection_changed")

        params = urlencode({"sendNotificationEmail": "false", "fields": _PERMISSION_FIELDS})
        created = None
        try:
            created = _write_json(f"{file_url}/permissions?{params}", owner_token,
                                  {"type": "user", "role": "reader", "emailAddress": email,
                                   "expirationTime": expiry.isoformat()})
        except google.GoogleServiceError as error:
            if _provider_cannot_expire(error):
                raise TemporaryGoogleGrantError("google_expiration_unavailable") from error
            # Reconcile a possible successful write without issuing another create request.

        current = next((entry for entry in _file_permissions(file_url, owner_token)
                        if entry.get("id") == permission_id and entry.get("type") == "user"
                        and entry.get("role") == "reader"
                        and entry.get("emailAddress", "").casefold() == email.casefold()), None)
        expiration = current.get("expirationTime") if current else None
        if (expiration and datetime.fromisoformat(expiration) == expiry
                and google.google_connection_binding(requester_id) == requester_binding):
            return permission_id
        # Remove a mismatched permission only when Google confirmed this operation created it.
        if current and created and created.get("id") == permission_id and current == created:
            google._google_request(f"{file_url}/permissions/{quote(permission_id, safe='')}", method="DELETE",
                                   headers={"Authorization": f"Bearer {owner_token}"})
    except (google.GoogleServiceError, ValueError, TypeError, AttributeError) as error:
        raise TemporaryGoogleGrantError("google_grant_unconfirmed") from error
    raise TemporaryGoogleGrantError("google_grant_unconfirmed")


def share_company_google_document(
    owner_id: UUID, owner_subject: str, marker: UUID, file_id: str, recipient: CompanyReader,
) -> None:
    # A share is a write made by the consenting owner. A CEO read uses a different token in the
    # catalogue. The owner and private P3 creation tag are checked before the permission is touched.
    require_current_company_reader(owner_id, recipient)
    token, _ = google._fresh_access_token(owner_id, expected_google_subject=owner_subject,
                                         required_scope=google.DRIVE_FILE_SCOPE)
    file_url = f"{google.DRIVE_API}/files/{quote(file_id, safe='')}"
    try:
        file = google._google_json(f"{file_url}?{urlencode({'fields': _FIELDS})}", token)
        if not _matches(file, str(marker)) or file["id"] != file_id:
            raise google.GoogleServiceError
        if _existing_reader(file_url, token, recipient.email):
            return
        require_current_company_reader(owner_id, recipient)
        params = urlencode({"sendNotificationEmail": "false", "fields": _PERMISSION_FIELDS})
        try:
            granted = _write_json(f"{file_url}/permissions?{params}", token,
                                  {"type": "user", "role": "reader", "emailAddress": recipient.email})
            if _is_reader(granted, recipient.email):
                return
        except google.GoogleServiceError:
            # A timeout can follow a successful write. Re-read permissions once without issuing another write.
            pass
        if _existing_reader(file_url, token, recipient.email):
            return
    except (google.GoogleServiceError, ValueError, TypeError, AttributeError) as error:
        raise GoogleDocumentExecutionError("Google did not confirm the requested company reader permission.") from error
    raise GoogleDocumentExecutionError("Google did not confirm the requested company reader permission.")


def _write_json(url: str, token: str, payload: dict[str, Any]) -> dict[str, Any]:
    raw = google._google_request(
        url, method="POST",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json", "Accept": "application/json"},
        body=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
    )
    try:
        result = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise google.GoogleServiceError from error
    if not isinstance(result, dict):
        raise google.GoogleServiceError
    return result


def _matches(metadata: dict[str, Any], marker: str) -> bool:
    file_id = metadata.get("id")
    properties = metadata.get("appProperties")
    return (
        isinstance(file_id, str)
        and bool(google.FILE_ID_PATTERN.fullmatch(file_id))
        and metadata.get("mimeType") == google.DOCS_MIME_TYPE
        and metadata.get("ownedByMe") is True
        and metadata.get("trashed") is not True
        and isinstance(properties, dict) and properties.get("p3ActionTicket") == marker
    )


def _read_back_after_uncertain_create(token: str, marker: str) -> dict[str, Any]:
    # Workspace files do not support preassigned IDs. Reconcile once by the
    # app-private ticket tag and never issue a second create POST.
    params = urlencode({
        "q": f"trashed = false and 'me' in owners and appProperties has {{ key='p3ActionTicket' and value='{marker}' }}",
        "fields": f"nextPageToken,files({_FIELDS})", "pageSize": 2,
    })
    found = google._google_json(f"{google.DRIVE_API}/files?{params}", token)
    files = found.get("files", [])
    if not found.get("nextPageToken") and len(files) == 1 and _matches(files[0], marker):
        return files[0]
    raise google.GoogleServiceError


def _body_text(document: dict[str, Any]) -> str:
    # Newly created documents have only paragraphs and text runs. The Docs
    # API reserves one final newline, which is not part of the submitted text.
    body = document.get("body", {}).get("content", [])
    return "".join(
        element.get("textRun", {}).get("content", "")
        for block in body for element in block.get("paragraph", {}).get("elements", [])
    ).removesuffix("\n")


def _check_docs_service(token: str) -> None:
    # A read for a fresh random ID should report that the document does not
    # exist. A disabled API or authorization failure is detected before Drive
    # can create a blank file. No account data is fetched for this probe.
    try:
        google._google_json(f"{DOCS_API}/{token_urlsafe(33)}?fields=documentId", token)
    except google.GoogleServiceError as error:
        cause = error.__cause__
        if isinstance(cause, HTTPError) and cause.code == 404:
            return
        raise GoogleDocumentExecutionError(
            "Google Docs API is unavailable. Check that it is enabled in the OAuth project and that creation "
            "access is granted. No document was created by this ticket."
        ) from error
    raise GoogleDocumentExecutionError("The Docs API readiness check returned an unexpected result. No creation was attempted.")


def create_google_document(
    user_id: UUID, subject: str, ticket_id: UUID, draft: GoogleDocumentDraft,
    checkpoint: Callable[[str], None],
) -> dict[str, Any]:
    token, _ = google._fresh_access_token(
        user_id, expected_google_subject=subject, required_scope=google.DRIVE_FILE_SCOPE,
    )
    _check_docs_service(token)
    # Resolve the current subject's root and send that exact folder ID. This is
    # also used to verify ownership and destination after the remote operation.
    marker = str(ticket_id)
    fields = urlencode({"fields": _FIELDS})
    drive = f"{google.DRIVE_API}/files"
    try:
        root_id = google._google_json(f"{drive}/root?fields=id", token).get("id")
    except google.GoogleServiceError as error:
        raise GoogleDocumentExecutionError("Google Drive did not confirm the My Drive destination. No creation was attempted.") from error
    if not isinstance(root_id, str) or not google.FILE_ID_PATTERN.fullmatch(root_id):
        raise GoogleDocumentExecutionError("Google Drive did not confirm the My Drive destination. No creation was attempted.")

    try:
        metadata = _write_json(f"{drive}?{fields}", token, {
            "name": draft.title, "mimeType": google.DOCS_MIME_TYPE, "parents": [root_id],
            "appProperties": {"p3ActionTicket": marker},
        })
        if not _matches(metadata, marker):
            raise google.GoogleServiceError
    except google.GoogleServiceError as error:
        try:
            metadata = _read_back_after_uncertain_create(token, marker)
        except google.GoogleServiceError:
            raise GoogleDocumentExecutionError(
                "Google did not confirm creation. Check My Drive for the approved title before making another ticket."
            ) from error

    file_id = metadata["id"]
    checkpoint(file_id)
    document_url = f"{DOCS_API}/{quote(file_id, safe='')}"
    try:
        empty = google._google_json(document_url, token)
        if empty.get("documentId") != file_id or _body_text(empty) != "":
            raise google.GoogleServiceError
        revision = empty.get("revisionId")
        if not isinstance(revision, str) or not revision:
            raise google.GoogleServiceError
        try:
            _write_json(f"{document_url}:batchUpdate", token, {
                "writeControl": {"requiredRevisionId": revision},
                "requests": [{"insertText": {"location": {"index": 1}, "text": draft.body}}],
            })
        except google.GoogleServiceError:
            # One verification read can resolve a timeout. Never reinsert text.
            pass
        saved = google._google_json(document_url, token)
        final = google._google_json(f"{drive}/{quote(file_id, safe='')}?{fields}", token)
        if (saved.get("documentId") != file_id or saved.get("title") != draft.title
                or _body_text(saved) != draft.body or not _matches(final, marker)
                or final["id"] != file_id or final.get("name") != draft.title
                or final.get("parents") != [root_id]):
            raise google.GoogleServiceError
        created = datetime.fromisoformat(final["createdTime"])
        if not created.tzinfo:
            raise ValueError("Missing Drive timestamp offset")
        return {"google_doc_id": file_id, "google_doc_url": google_document_url(file_id),
                "title": draft.title, "created_at": created.isoformat()}
    except (google.GoogleServiceError, KeyError, TypeError, ValueError, AttributeError) as error:
        raise GoogleDocumentExecutionError(
            "A Google Doc exists, but its destination or exact content could not be verified. "
            "Open the saved reference to reconcile it. This ticket will not run again."
        ) from error


def register_verified_document(connection, user_id: UUID, subject: str, result: dict[str, Any]) -> None:
    # Save the verified reference under the approving account only. The existing
    # retrieval path always asks Drive for current content using that identity.
    selected = connection.execute(
        """INSERT INTO google_drive_selections
               (owner_user_id, file_id, google_subject, name, mime_type, provider_created_at)
           VALUES (%s, %s, %s, %s, %s, %s)
           ON CONFLICT (owner_user_id, file_id) DO UPDATE
             SET name = EXCLUDED.name, provider_created_at = EXCLUDED.provider_created_at
             WHERE google_drive_selections.google_subject = EXCLUDED.google_subject
           RETURNING file_id""",
        (user_id, result["google_doc_id"], subject, result["title"], google.DOCS_MIME_TYPE,
         result["created_at"]),
    ).fetchone()
    if not selected:
        raise HTTPException(409, "The verified reference belongs to a different Google connection.")
