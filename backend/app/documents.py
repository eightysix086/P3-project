# The internal document list, detail page, download and assistant all rely on visibility checks. Depending
# on the document, access can come from its author or import owner, an active role grant, or an unexpired
# personal grant for an eligible document. Supplying the document’s ID still requires one of the applicable
# grants.

"""Role-scoped synthetic document library endpoints."""

# Bring in annotated, any for describing what kind of values the code expects.
from typing import Annotated, Any
# Bring in quote for working with web addresses or requests.
from urllib.parse import quote
# Bring in uuid for working with unique IDs.
from uuid import UUID

# Bring in these tools for receiving web requests and sending responses.
from fastapi import APIRouter, Header, HTTPException, Query, Request, status
# Bring in response for receiving web requests and sending responses.
from fastapi.responses import Response
# Bring in base model, config dict, string constraints, field validator for checking the shape of incoming data.
from pydantic import BaseModel, ConfigDict, StringConstraints, field_validator

# Use append retrieval event from the project’s audit file.
from app.audit import append_retrieval_event
# Use current user, require CSRF from the project’s auth file.
from app.auth import CurrentUser, require_csrf
# Use database session from the project’s database file.
from app.database import database_session
# Use document create, document read role, require permission from the project’s policy file.
from app.policy import DOCUMENT_CREATE, DOCUMENT_READ_ROLE, require_permission


# Save a group of web endpoints using prefix set to “/documents”, tags set to “documents” as router.
router = APIRouter(prefix="/documents", tags=["documents"])


# These conditions give active administrators access to the Company X library. Other accounts need
# an active role grant, an unexpired personal grant, or ownership. All placeholders use the caller's ID.
_ACCESS_CLAUSE = """
(
EXISTS (
    SELECT 1
    FROM user_roles AS ur
    JOIN roles AS r ON r.role_id = ur.role_id AND r.is_active
    WHERE ur.user_id = %s AND (r.role_key = 'administrator' OR EXISTS (
        SELECT 1 FROM document_role_grants AS drg
        WHERE drg.document_id = d.document_id AND drg.role_id = r.role_id
    ))
)
OR EXISTS (
    SELECT 1 FROM document_user_grants AS dug
    WHERE dug.document_id = d.document_id
      AND dug.user_id = %s
      AND dug.expires_at > now()
      AND d.drive_import_owner_id IS NULL
)
OR d.drive_import_owner_id = %s
OR d.author_user_id = %s
)
"""


# Query by document ID and apply the shared visibility rules in the same SQL statement. The target ID
# identifies the row, while the access rules decide whether this particular account can receive it.
def _visible_document(connection: Any, document_id: UUID, user_id: UUID) -> dict[str, Any] | None:
    """Fetch one document only if the requester can read it.

    The web view, download route, and assistant all share this predicate.
    A UUID by itself gives the caller no document access.
    """
    # Return one result row from the result of running text combining “SELECT d.document_id, d.title, d.body, d.created_at, d.drive_import_…” with access clause with a group of 5 items to the caller.
    return connection.execute(
        # Read matching data from the documents table. The WHERE conditions decide which rows qualify. The
        # driver receives the values for the placeholders separately from the query text.
        f"""
        SELECT d.document_id, d.title, d.body, d.created_at, d.drive_import_owner_id, d.author_user_id
        FROM documents AS d
        WHERE d.document_id = %s AND {_ACCESS_CLAUSE}
        """,
        # Use a group of 5 items in the operation started above.
        (document_id, user_id, user_id, user_id, user_id),
    ).fetchone()


# Describe the fields FastAPI checks or returns for document create.
class DocumentCreate(BaseModel):
    # Reject fields outside this model’s declared inputs. That makes mistakes visible and prevents the API
    # from silently accepting fields the caller should have no control over.
    model_config = ConfigDict(extra="forbid")

    # Expect document ID to be uuid.
    document_id: UUID
    # Expect title to be str and string constraints in annotated.
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    # Expect body to be str and string constraints in annotated.
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=10000)]

    # Apply field validator using “title”, “body” to reject null bytes.
    @field_validator("title", "body")
    # Apply classmethod to reject null bytes.
    @classmethod
    # Reject null bytes.
    def reject_null_bytes(cls, value: str) -> str:
        # Continue here if “\x00” appears in value.
        if "\x00" in value:
            # Stop this path by raising value error using “Text cannot contain null bytes.”.
            raise ValueError("Text cannot contain null bytes.")
        # Return value to the caller.
        return value


# Connect POST /documents to the handler below. POST is the HTTP method the client uses here to submit
# information or request an action.
@router.post("", status_code=201)
# Save a confirmed internal draft. If the browser repeats an identical save for the same draft ID and
# author, return the existing result. A conflicting save for that ID requires a fresh draft. On a new
# insert, save the administrator grant and audit event in the same transaction.
def create_document(
    # Receive the data sent by the form or browser code. FastAPI checks this body against DocumentCreate
    # before the handler uses its fields.
    payload: DocumentCreate,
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
    """Save a human-confirmed internal document and its administrator grant."""
    # Compare the form’s X-CSRF-Token header with the token in this browser session. Stop before changing
    # data if the header is missing or does not match.
    require_csrf(request, x_csrf_token)
    # Require the grant to create an internal document. The shared permission helper stops this endpoint
    # with HTTP 403 if the account lacks it.
    require_permission(user, DOCUMENT_CREATE)
    # Require the grant to open internal documents under a permitted role. The shared permission helper
    # stops this endpoint with HTTP 403 if the account lacks it.
    require_permission(user, DOCUMENT_READ_ROLE)
    # Take the signed-in user’s database ID from the checked account object. The database uses this value
    # to identify the person doing the action.
    user_id = user["user_id_value"]
    # Read the tracking ID attached by the request middleware. Related audit entries can use this ID to
    # show which work came from the same HTTP request.
    correlation_id = getattr(request.state, "correlation_id", None)
    # Check that request tracking is present before proceeding. This action needs a valid tracking ID to
    # associate its audit events with the original request.
    if not isinstance(correlation_id, UUID):
        # Stop this path by raising a web error response using status code set to 503, detail set to “Document creation is temporarily unavailable.”.
        raise HTTPException(status_code=503, detail="Document creation is temporarily unavailable.")
    # Open a transaction for the database steps indented below. Related changes are committed together when
    # the block finishes successfully, and an exception leaving the block rolls those changes back.
    with database_session() as connection:
        # Save one result row from the result of running a database insert involving documents with a group of 5 items as inserted.
        inserted = connection.execute(
            # Add a row to the documents table. Leave the existing row alone if the new row would conflict
            # with it. Return fields from the affected row so the caller can tell whether a change
            # happened. The driver receives the values for the placeholders separately from the query text.
            """INSERT INTO documents (document_id, slug, title, body, author_user_id)
               VALUES (%s, %s, %s, %s, %s)
               ON CONFLICT DO NOTHING RETURNING document_id""",
            # Use a group of 5 items in the operation started above.
            (payload.document_id, f"authored-{payload.document_id.hex}", payload.title, payload.body, user_id),
        ).fetchone()
        # The database did not insert a new row because it hit an existing ID or another conflict. Check
        # whether this was an identical retry before deciding how to respond.
        if inserted is None:
            # Save one result row from the result of running a database read involving documents with a group of 4 items as same.
            same = connection.execute(
                # Ask the documents table whether a matching row exists. The query only needs the number
                # one to signal a match. The WHERE conditions decide which rows qualify. The driver
                # receives the values for the placeholders separately from the query text.
                """SELECT 1 FROM documents WHERE document_id = %s AND author_user_id = %s
                     AND title = %s AND body = %s""",
                # Use a group of 4 items in the operation started above.
                (payload.document_id, user_id, payload.title, payload.body),
            ).fetchone()
            # The existing record did not match this author and content. Ask for a new draft rather than
            # replacing an already saved document.
            if same is None:
                # Stop this path by raising a web error response using status code set to 409, detail set to “Start a new document draft to save these changes.”.
                raise HTTPException(status_code=409, detail="Start a new document draft to save these changes.")
        # Use this path when none of the preceding conditions matched.
        else:
            # Run a database insert involving document role grants, roles.
            connection.execute(
                # Add a row to the document_role_grants table. The WHERE conditions decide which rows
                # qualify. The driver receives the values for the placeholders separately from the query
                # text.
                """INSERT INTO document_role_grants (document_id, role_id)
                   SELECT %s, role_id FROM roles WHERE role_key = 'administrator'""",
                # Use document ID from payload in the operation started above.
                (payload.document_id,),
            )
            # Write the details below to the security audit trail. The reason, outcome and count explain
            # what happened, and the request ID links this event to the action that caused it.
            append_retrieval_event(
                # Give this call correlation ID for correlation ID.
                connection, correlation_id=correlation_id, actor_user_id=user_id,
                # Give this call “document.create” for operation key.
                operation_key="document.create", outcome="success", result_count=1,
                # Give this call “document” for target type.
                target_type="document", target_id=payload.document_id,
            )
    # Return a record with “document_id”, “title” to the caller.
    return {"document_id": str(payload.document_id), "title": payload.title}


# Connect GET /documents to the handler below. GET is the HTTP method the browser uses here to retrieve
# information or open a view.
@router.get("")
# Build the list from documents this user can see. The query checks access before returning titles and
# other listing information, so a hidden document does not appear in the visible list.
def list_documents(
    # Have FastAPI run the protected-session lookup before calling this route. The account passed here
    # comes from the server’s database and session check.
    user: CurrentUser,
    # Accept q as str combined with no value.
    q: str | None = Query(default=None, max_length=120),
# Use str and str and any in dict in list in dict in the operation started above.
) -> dict[str, list[dict[str, Any]]]:
    """Find Company X library documents the current user can read.

    Apply the same visibility predicate to title and body search. The list
    contains only a short excerpt, while opening a document fetches its body.
    """
    # Require the grant to open internal documents under a permitted role. The shared permission helper
    # stops this endpoint with HTTP 403 if the account lacks it.
    require_permission(user, DOCUMENT_READ_ROLE)
    # Save access clause as conditions.
    conditions = [_ACCESS_CLAUSE]
    # Save “user_id_value” in user times 4 as parameters.
    parameters: list[Any] = [user["user_id_value"]] * 5
    # Continue here if q and q with surrounding spaces removed.
    if q and q.strip():
        # Save replace using “_”, “\_” on replace using “%”, “\%” on replace using “\”, “\\” on q with surrounding spaces removed as escaped.
        escaped = q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        # Append “(d.title ILIKE %s ESCAPE E'\\' OR d.body ILIKE %s ESCAPE E'\\')” to conditions.
        conditions.append("(d.title ILIKE %s ESCAPE E'\\\\' OR d.body ILIKE %s ESCAPE E'\\\\')")
        # Extend text combining “%” with escaped and text combining “%” with escaped to parameters.
        parameters.extend((f"%{escaped}%", f"%{escaped}%"))
    # Open a transaction for the database steps indented below. Related changes are committed together when
    # the block finishes successfully, and an exception leaving the block rolls those changes back.
    with database_session() as connection:
        # Save all result rows from the result of running text combining “SELECT d.document_id, d.title, d.created_at, d.drive_import_owner_id…” with join using conditions on “AND” with parameters as rows.
        rows = connection.execute(
            # Read matching data from the documents table. The WHERE conditions decide which rows qualify.
            f"""
            SELECT d.document_id, d.title, d.created_at, d.drive_import_owner_id, d.author_user_id,
                   owner.identity_subject AS owner_identity, owner.display_name AS owner_name,
                   left(d.body, 240) AS excerpt,
                   (SELECT max(dug.expires_at) FROM document_user_grants dug
                    WHERE dug.document_id = d.document_id AND dug.user_id = %s
                      AND dug.expires_at > now() AND d.drive_import_owner_id IS NULL) AS access_granted_until
            FROM documents AS d
            LEFT JOIN users AS owner ON owner.user_id = coalesce(d.author_user_id, d.drive_import_owner_id)
            WHERE {' AND '.join(conditions)}
            ORDER BY d.title, d.document_id
            """,
            # Use parameters in the operation started above.
            parameters,
        ).fetchall()
    # Return a record with “items” to the caller.
    return {
        # Put a record with “document_id”, “title”, “created_at”, “excerpt” and more fields for each row in rows in the “items” field.
        "items": [
            # Use a record with “document_id”, “title”, “created_at”, “excerpt” and more fields in the operation started above.
            {
                # Put “document_id” in row as text in the “document_id” field.
                "document_id": str(row["document_id"]),
                # Put “title” in row in the “title” field.
                "title": row["title"],
                # Put “created_at” in row in the “created_at” field.
                "created_at": row["created_at"],
                # Put “excerpt” in row in the “excerpt” field.
                "excerpt": row["excerpt"],
                # Put “Company Drive import” when “drive_import_owner_id” in row, otherwise “P3 library” in the “source” field.
                "source": "Company Drive import" if row["drive_import_owner_id"] else "P3 library",
                # Put “author_user_id” in row as text when “author_user_id” in row, otherwise no value in the “owner_user_id” field.
                "access_granted_until": row["access_granted_until"],
                "owner_user_id": str(owner_id) if (owner_id := row["drive_import_owner_id"] or row["author_user_id"]) else None,
                "owner_identity": row["owner_identity"],
                "owner_name": row["owner_name"],
                # Put “drive_import_owner_id” in row equals “user_id_value” in user in the “can_withdraw_import” field.
                "can_withdraw_import": row["drive_import_owner_id"] == user["user_id_value"],
            }
            # Use row in the operation started above.
            for row in rows
        ]
    }


# Connect GET /documents/{document_id} to the handler below. GET is the HTTP method the browser uses here
# to retrieve information or open a view. A name in braces is a value taken from that part of the URL and
# passed to the function.
@router.get("/{document_id}")
# Return the full body of one document after a scoped lookup.
def get_document(document_id: UUID, user: CurrentUser) -> dict[str, Any]:
    """Return the full body of one document after a scoped lookup.

    The returned source label distinguishes a local Drive snapshot from a
    seeded library document. The original Google connection is never used.
    """
    # Require the grant to open internal documents under a permitted role. The shared permission helper
    # stops this endpoint with HTTP 403 if the account lacks it.
    require_permission(user, DOCUMENT_READ_ROLE)
    # Open a transaction for the database steps indented below. Related changes are committed together when
    # the block finishes successfully, and an exception leaving the block rolls those changes back.
    with database_session() as connection:
        # Save visible document using connection, document ID, “user_id_value” in user as row.
        row = _visible_document(connection, document_id, user["user_id_value"])
    # Continue here if the check for row fails.
    if not row:
        # Stop this path by raising a web error response using status code set to HTTP 404 not found from status, detail set to “Document not found.”.
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    # Return a record with “document_id”, “title”, “body”, “owner_user_id” and more fields to the caller.
    return {
        # Put “document_id” in row as text in the “document_id” field.
        "document_id": str(row["document_id"]),
        # Put “title” in row in the “title” field.
        "title": row["title"],
        # Put “body” in row in the “body” field.
        "body": row["body"],
        # Put “author_user_id” in row as text when “author_user_id” in row, otherwise no value in the “owner_user_id” field.
        "owner_user_id": str(row["author_user_id"]) if row["author_user_id"] else None,
        # Put “created_at” in row in the “created_at” field.
        "created_at": row["created_at"],
        # Put “Company Drive import” when “drive_import_owner_id” in row, otherwise “P3 library” in the “source” field.
        "source": "Company Drive import" if row["drive_import_owner_id"] else "P3 library",
    }


# Connect GET /documents/{document_id}/download to the handler below. GET is the HTTP method the browser
# uses here to retrieve information or open a view. A name in braces is a value taken from that part of the
# URL and passed to the function.
@router.get("/{document_id}/download")
# Use the same visibility check as the document view, then send the stored text as a downloadable response.
# Finding a download address still requires a valid session and access to the document.
def download_document(document_id: UUID, user: CurrentUser) -> Response:
    """Export an authorized document as a local Markdown attachment.

    Use the same visibility rule as the browser view, encode the filename,
    and prevent caches from retaining the download.
    """
    # Require the grant to open internal documents under a permitted role. The shared permission helper
    # stops this endpoint with HTTP 403 if the account lacks it.
    require_permission(user, DOCUMENT_READ_ROLE)
    # Open a transaction for the database steps indented below. Related changes are committed together when
    # the block finishes successfully, and an exception leaving the block rolls those changes back.
    with database_session() as connection:
        # Save visible document using connection, document ID, “user_id_value” in user as row.
        row = _visible_document(connection, document_id, user["user_id_value"])
    # Continue here if the check for row fails.
    if not row:
        # Stop this path by raising a web error response using status code set to HTTP 404 not found from status, detail set to “Document not found.”.
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    # Save quote using text combining “.md” with “title” in row as filename.
    filename = quote(f"{row['title']}.md", safe="")
    # Return response to the caller.
    return Response(
        # Give this call text combining “#” with “title” in row, “body” in row for content.
        content=f"# {row['title']}\n\n{row['body']}\n",
        # Give this call “text/markdown; charset=utf-8” for media type.
        media_type="text/markdown; charset=utf-8",
        # Give this call a record with “Content-Disposition”, “Cache-Control”, “X-Content-Type-Options” for headers.
        headers={
            # Put text combining “attachment; filename*=UTF-8''” with filename in the “Content-Disposition” field.
            "Content-Disposition": f"attachment; filename*=UTF-8''{filename}",
            # Put “no-store” in the “Cache-Control” field.
            "Cache-Control": "no-store",
            # Put “nosniff” in the “X-Content-Type-Options” field.
            "X-Content-Type-Options": "nosniff",
        },
    )


# Connect DELETE /documents/{document_id}/drive-import to the handler below. DELETE is the HTTP method the
# client uses here to request removal of a record. A name in braces is a value taken from that part of the
# URL and passed to the function.
@router.delete("/{document_id}/drive-import", status_code=204)
# Remove a published snapshot without modifying its Google source.
def withdraw_drive_import(
    # Receive an internal document’s UUID so the database knows which record to look up. The lookup also
    # checks visibility.
    document_id: UUID,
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
    """Remove a published snapshot without modifying its Google source.

    The publisher can withdraw even after disconnecting Google. Database
    cascade removes the snapshot's role grant in the same transaction.
    """
    # Compare the form’s X-CSRF-Token header with the token in this browser session. Stop before changing
    # data if the header is missing or does not match.
    require_csrf(request, x_csrf_token)
    # Require the grant to open internal documents under a permitted role. The shared permission helper
    # stops this endpoint with HTTP 403 if the account lacks it.
    require_permission(user, DOCUMENT_READ_ROLE)
    # Open a transaction for the database steps indented below. Related changes are committed together when
    # the block finishes successfully, and an exception leaving the block rolls those changes back.
    with database_session() as connection:
        # Save one result row from the result of running a database deletion involving documents with document ID and “user_id_value” in user as deleted.
        deleted = connection.execute(
            # Remove the matching records from the documents table. Return fields from the affected row so
            # the caller can tell whether a change happened. The WHERE conditions decide which rows
            # qualify. The driver receives the values for the placeholders separately from the query text.
            """DELETE FROM documents WHERE document_id = %s
               AND drive_import_owner_id = %s RETURNING document_id""",
            # Use document ID and “user_id_value” in user in the operation started above.
            (document_id, user["user_id_value"]),
        ).fetchone()
        # Continue here if deleted is no value.
        if deleted is None:
            # Stop this path by raising a web error response using status code set to 404, detail set to “Published document not found.”.
            raise HTTPException(status_code=404, detail="Published document not found.")
        # Write the details below to the security audit trail. The reason, outcome and count explain what
        # happened, and the request ID links this event to the action that caused it.
        append_retrieval_event(
            # Give this call correlation ID from state from request for correlation ID.
            connection, correlation_id=request.state.correlation_id,
            # Give this call “user_id_value” in user for actor user ID.
            actor_user_id=user["user_id_value"], operation_key="document.withdraw",
            # Give this call “success” for outcome.
            outcome="success", result_count=1, target_type="document", target_id=document_id,
        )
    # Return response using status code set to 204 to the caller.
    return Response(status_code=204)
