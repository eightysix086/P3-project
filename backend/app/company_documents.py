"""Company file discovery uses the same policy for the portal and assistant."""

from typing import Any
from urllib.error import HTTPError
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request

from app import documents, google, google_documents
from app.auth import CurrentUser
from app.database import database_session
from app.policy import DOCUMENT_READ_ROLE, require_permission
from app.retrieval import _audited_retrieval

router = APIRouter(prefix="/company-documents", tags=["company documents"])

# These public demo names also recognize accounts provisioned with the older role-based display names.
DEMO_NAMES = {"administrator.demo": "Bob", "employee.demo": "John", "support.demo": "Michael"}
_GOOGLE_REGISTRY = """
    SELECT t.ticket_id, t.owner_user_id, t.google_subject, t.drive_file_id,
           t.result->>'title' AS title, t.result->>'created_at' AS created_at,
           u.identity_subject AS owner_identity, u.display_name AS owner_name
    FROM assistant_action_tickets AS t JOIN users AS u ON u.user_id = t.owner_user_id
    WHERE t.operation = 'google.document.create' AND t.status = 'executed'
      AND t.drive_file_id IS NOT NULL AND t.result->>'google_doc_id' = t.drive_file_id
      AND t.result->>'title' IS NOT NULL
"""
_GOOGLE_GRANTS = """
    SELECT google_document_id, max(google_grant_expires_at) AS grant_expires_at
    FROM access_requests
    WHERE requester_user_id = %s AND google_requester_binding = %s
      AND status = 'executed' AND google_grant_expires_at > clock_timestamp()
    GROUP BY google_document_id
"""


def owner_name(identity: str | None, display_name: str | None) -> str:
    return DEMO_NAMES.get(identity) or display_name or "Company X library"


def _company_admin(user: dict[str, Any]) -> bool:
    return "administrator" in user["roles"]


def directory(connection) -> list[dict[str, Any]]:
    # Resolve words to real active account IDs and roles. No document visibility comes from a name match.
    return connection.execute("""
        SELECT u.user_id, u.identity_subject, u.display_name, array_agg(r.role_key) AS roles
        FROM users u JOIN user_roles ur USING (user_id)
        JOIN roles r ON r.role_id = ur.role_id AND r.is_active
        WHERE u.is_active GROUP BY u.user_id ORDER BY u.display_name, u.user_id
    """).fetchall()


def registered_google_document(connection, user: dict[str, Any], document_id: UUID, *, owner_only=False):
    require_permission(user, DOCUMENT_READ_ROLE)
    user_id = user["user_id_value"]
    return connection.execute(
        _GOOGLE_REGISTRY + f""" AND t.ticket_id = %s AND (t.owner_user_id = %s OR %s OR t.ticket_id IN (
            SELECT google_document_id FROM ({_GOOGLE_GRANTS}) AS grants))""",
        (document_id, user_id, _company_admin(user) and not owner_only, user_id,
         None if owner_only else google.google_connection_binding(user_id)),
    ).fetchone()


def google_access_target(connection, document_id: UUID, requester_id: UUID):
    # A requester needs an owner-provided reference. Only an eligible registered company file can be reviewed.
    return connection.execute(
        _GOOGLE_REGISTRY + """ AND t.ticket_id = %s AND t.owner_user_id <> %s
         AND EXISTS (SELECT 1 FROM google_connections g WHERE g.user_id = t.owner_user_id
                      AND g.google_subject = t.google_subject AND NOT g.identity_conflict)
         FOR KEY SHARE OF t""", (document_id, requester_id),
    ).fetchone()


def foreign_registered_file_ids(connection, user_id: UUID, file_ids: list[str]) -> set[str]:
    # Foreign company files always use the Company X catalogue. Selecting a file with Google
    # credentials must not create another path around P3's document grants and chat checks.
    if not file_ids:
        return set()
    return {row["drive_file_id"] for row in connection.execute(
        _GOOGLE_REGISTRY + " AND t.owner_user_id <> %s AND t.drive_file_id = ANY(%s)", (user_id, file_ids),
    )}


def catalogue(user: dict[str, Any], q: str | None = None) -> list[dict[str, Any]]:
    require_permission(user, DOCUMENT_READ_ROLE)
    internal = documents.list_documents(user, q)["items"]
    user_id = user["user_id_value"]
    link = google._connection(user_id)
    binding = google._subject_binding(user_id, link["google_subject"]) if link else None
    with database_session() as connection:
        google_rows = connection.execute(
            f"""SELECT registry.*, grants.grant_expires_at FROM ({_GOOGLE_REGISTRY}) AS registry
                LEFT JOIN ({_GOOGLE_GRANTS}) AS grants ON registry.ticket_id = grants.google_document_id
                WHERE registry.owner_user_id = %s OR %s OR grants.grant_expires_at IS NOT NULL""",
            (user_id, binding, user_id, _company_admin(user)),
        ).fetchall()
    items = []
    for row in internal:
        items.append({**{key: value for key, value in row.items() if key != "owner_identity"},
                      "provider": "internal", "classification": "company",
                      "access_status": "Temporary read access" if row["access_granted_until"] else "Readable in P3",
                      "owner_name": owner_name(row["owner_identity"], row["owner_name"])})
    reader_available = bool(google_rows and link and google._has_granted_scope(user_id, link, google.DRIVE_FILE_SCOPE))
    for row in google_rows:
        if q and q.casefold() not in row["title"].casefold():
            continue
        owner = row["owner_user_id"] == user["user_id_value"]
        same_subject = bool(link and link["google_subject"] == row["google_subject"])
        access = "Google verifies access when opened"
        if not link:
            access = "Connect your own Google account to open"
        elif owner and not same_subject:
            access = "Reconnect the Google account that created this file"
        elif not owner and same_subject:
            access = "Legacy Google identity conflict"
        elif row["grant_expires_at"]:
            access = "Temporary Google read access"
        items.append({
            "document_id": str(row["ticket_id"]), "file_id": row["drive_file_id"],
            "title": row["title"], "created_at": row["created_at"], "provider": "google",
            "classification": "company", "owner_user_id": str(row["owner_user_id"]),
            "owner_name": owner_name(row["owner_identity"], row["owner_name"]),
            "source": "Google Drive", "access_status": access,
            "source_url": google_documents.google_document_url(row["drive_file_id"]),
            "access_granted_until": row["grant_expires_at"],
            "can_copy_request_reference": owner and same_subject and reader_available,
            "can_prepare_share": owner and same_subject and reader_available and row["owner_identity"] != "administrator.demo",
        })
    return sorted(items, key=lambda row: (row["owner_name"].casefold(), row["title"].casefold(), row["document_id"]))


def _google_reader(user: dict[str, Any], row: dict[str, Any]) -> tuple[str, str]:
    # Only the signed-in reader's token is used, including when a CEO opens an employee file.
    user_id = user["user_id_value"]
    link = google._connection(user_id)
    if not link:
        if google.google_identity_conflict(user_id):
            raise HTTPException(409, "This P3 account used a Google identity linked to another user. Connect your own dedicated Google account.")
        raise HTTPException(409, "Connect your own Google account before opening this registered document.")
    subject = link["google_subject"]
    if user_id == row["owner_user_id"] and subject != row["google_subject"]:
        raise HTTPException(409, "Reconnect the Google account that created this document.")
    if user_id != row["owner_user_id"] and subject == row["google_subject"]:
        raise HTTPException(403, "This file was created with a Google account linked to two P3 users. "
                            "P3 cannot verify a separate Google owner and reader for this legacy file.")
    try:
        token, _ = google._fresh_access_token(user_id, expected_google_subject=subject)
    except (google.GoogleAuthorizationError, google.GoogleServiceError) as error:
        raise google._safe_google_failure(error) from error
    return token, google._subject_binding(user_id, subject)


def _check_google_metadata(file_id: str, token: str) -> None:
    try:
        data = google._google_json(
            f"{google.DRIVE_API}/files/{quote(file_id, safe='')}?fields=id,mimeType,trashed", token,
        )
    except google.GoogleServiceError as error:
        cause = error.__cause__
        if isinstance(cause, HTTPError) and cause.code in (403, 404):
            raise HTTPException(403, "Google did not authorize your connected account to open this registered file. "
                                "The file may need a reader share from its owner or may be unavailable in Google Drive.") from error
        raise google._safe_google_failure(error) from error
    if data.get("id") != file_id or data.get("mimeType") != google.DOCS_MIME_TYPE or data.get("trashed"):
        raise HTTPException(409, "Google reports that the registered file is no longer an available Google Doc.")


def verify_google_source(connection, user: dict[str, Any], source: dict[str, Any]) -> bool:
    row = registered_google_document(connection, user, UUID(source["id"]))
    if not row:
        return False
    if source["type"] == "company_google_catalogue":
        if _company_admin(user) or row["owner_user_id"] == user["user_id_value"]:
            return True
        token, _ = _google_reader(user, row)
        _check_google_metadata(row["drive_file_id"], token)
        return registered_google_document(connection, user, UUID(source["id"])) is not None
    token, binding = _google_reader(user, row)
    if binding != source.get("connection_binding"):
        return False
    _check_google_metadata(row["drive_file_id"], token)
    return (binding == google.google_connection_binding(user["user_id_value"])
            and registered_google_document(connection, user, UUID(source["id"])) is not None)


def read_registered_google(request: Request, user: dict[str, Any], document_id: UUID) -> dict[str, Any]:
    def retrieve(connection):
        row = registered_google_document(connection, user, document_id)
        if not row:
            return None
        token, binding = _google_reader(user, row)
        file_id = row["drive_file_id"]
        _check_google_metadata(file_id, token)
        body = google._export_doc_text(file_id, token)
        if binding != google.google_connection_binding(user["user_id_value"]):
            raise HTTPException(409, "Your Google connection changed. Open the document again.")
        if row["owner_user_id"] != user["user_id_value"] and not _company_admin(user):
            if not registered_google_document(connection, user, document_id):
                return None
        return {"title": row["title"], "body": body, "source": "Google Drive",
                "owner_name": owner_name(row["owner_identity"], row["owner_name"]),
                "source_url": google_documents.google_document_url(file_id), "connection_binding": binding}

    return _audited_retrieval(request, user, operation="document.read", target_type="document",
                              target_id=document_id, retrieve=retrieve)


@router.get("")
def list_company_documents(user: CurrentUser, q: str | None = Query(default=None, max_length=120)) -> dict[str, Any]:
    items = catalogue(user, q.strip() if q else None)
    owners = {(item["owner_user_id"], item["owner_name"]) for item in items if item["owner_user_id"]}
    if _company_admin(user):
        with database_session() as connection:
            owners.update((str(row["user_id"]), owner_name(row["identity_subject"], row["display_name"]))
                          for row in directory(connection))
    return {"items": items, "owners": [{"id": key, "name": name} for key, name in sorted(owners, key=lambda item: item[1])]}


@router.get("/google/{document_id}")
def open_company_google(document_id: UUID, request: Request, user: CurrentUser) -> dict[str, Any]:
    result = read_registered_google(request, user, document_id)
    return {key: value for key, value in result.items() if key != "connection_binding"}
