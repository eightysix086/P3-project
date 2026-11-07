"""Role-scoped synthetic document library endpoints."""

from typing import Any
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, status
from fastapi.responses import Response

from app.auth import CurrentUser
from app.database import database_session
from app.policy import DOCUMENT_READ_ROLE, require_permission


router = APIRouter(prefix="/documents", tags=["documents"])


_ACCESS_CLAUSE = """
(
EXISTS (
    SELECT 1
    FROM document_role_grants AS drg
    JOIN user_roles AS ur ON ur.role_id = drg.role_id
    JOIN roles AS r ON r.role_id = ur.role_id AND r.is_active
    WHERE drg.document_id = d.document_id AND ur.user_id = %s
)
OR EXISTS (
    SELECT 1 FROM document_user_grants AS dug
    WHERE dug.document_id = d.document_id
      AND dug.user_id = %s
      AND dug.expires_at > now()
)
)
"""


def _visible_document(connection: Any, document_id: UUID, user_id: UUID) -> dict[str, Any] | None:
    # Use the server-side database here so authorization and response data follow the persisted state.
    """Internal helper for the visible document step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    return connection.execute(
        f"""
        SELECT d.document_id, d.title, d.body, d.created_at
        FROM documents AS d
        WHERE d.document_id = %s AND {_ACCESS_CLAUSE}
        """,
        (document_id, user_id, user_id),
    ).fetchone()


@router.get("")
def list_documents(
    user: CurrentUser,
    q: str | None = Query(default=None, max_length=120),
) -> dict[str, list[dict[str, Any]]]:
    """Handle the list documents operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    require_permission(user, DOCUMENT_READ_ROLE)
    conditions = [_ACCESS_CLAUSE]
    parameters: list[Any] = [user["user_id_value"], user["user_id_value"]]
    if q and q.strip():
        escaped = q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        conditions.append("(d.title ILIKE %s ESCAPE E'\\\\' OR d.body ILIKE %s ESCAPE E'\\\\')")
        parameters.extend((f"%{escaped}%", f"%{escaped}%"))
    with database_session() as connection:
        # Use the server-side database here so authorization and response data follow the persisted state.
        rows = connection.execute(
            f"""
            SELECT d.document_id, d.title, d.created_at,
                   left(d.body, 240) AS excerpt
            FROM documents AS d
            WHERE {' AND '.join(conditions)}
            ORDER BY d.title, d.document_id
            """,
            parameters,
        ).fetchall()
    return {
        "items": [
            {
                "document_id": str(row["document_id"]),
                "title": row["title"],
                "created_at": row["created_at"],
                "excerpt": row["excerpt"],
                "source": "P3 library",
            }
            for row in rows
        ]
    }


@router.get("/{document_id}")
def get_document(document_id: UUID, user: CurrentUser) -> dict[str, Any]:
    """Handle the get document operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    require_permission(user, DOCUMENT_READ_ROLE)
    with database_session() as connection:
        row = _visible_document(connection, document_id, user["user_id_value"])
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    return {
        "document_id": str(row["document_id"]),
        "title": row["title"],
        "body": row["body"],
        "created_at": row["created_at"],
        "source": "P3 library",
    }


@router.get("/{document_id}/download")
def download_document(document_id: UUID, user: CurrentUser) -> Response:
    """Handle the download document operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    require_permission(user, DOCUMENT_READ_ROLE)
    with database_session() as connection:
        row = _visible_document(connection, document_id, user["user_id_value"])
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    filename = quote(f"{row['title']}.md", safe="")
    return Response(
        content=f"# {row['title']}\n\n{row['body']}\n",
        media_type="text/markdown; charset=utf-8",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{filename}",
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
