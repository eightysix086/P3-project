# This is where FastAPI is assembled. When the browser asks for a page, this file serves HTML, JavaScript
# and CSS. When it asks for data, FastAPI uses the URL and method to find a handler in one of the imported
# modules. The request-wide middleware adds security headers and a tracking ID that other modules can use
# in audit records.

"""P3 local support application entry point."""

# Bring in os for reading operating-system settings.
import os
# Bring in path for handling file and folder paths.
from pathlib import Path
# Bring in a random unique ID for working with unique IDs.
from uuid import uuid4

# Bring in FastAPI, request, response, status for receiving web requests and sending responses.
from fastapi import FastAPI, Request, Response, status
# Bring in request validation error for receiving web requests and sending responses.
from fastapi.exceptions import RequestValidationError
# Bring in file response, JSON response for receiving web requests and sending responses.
from fastapi.responses import FileResponse, JSONResponse
# Make session middleware available in this file.
from starlette.middleware.sessions import SessionMiddleware

# Use database is ready from the project’s database file.
from app.database import database_is_ready
# Use session lifetime seconds, auth router from the project’s auth file.
from app.auth import SESSION_LIFETIME_SECONDS, router as auth_router
# Use accounts router from the project’s accounts file.
from app.accounts import router as accounts_router
# Use audit review router from the project’s audit review file.
from app.audit_review import router as audit_review_router
# Use access requests router from the project’s access requests file.
from app.access_requests import router as access_requests_router
from app.action_tickets import router as action_tickets_router
# Use assistant router from the project’s assistant file.
from app.assistant import router as assistant_router
# Use assistant chats router from the project’s assistant chats file.
from app.assistant_chats import router as assistant_chats_router
# Use documents router from the project’s documents file.
from app.documents import router as documents_router
from app.company_documents import router as company_documents_router
# Use Google router from the project’s Google file.
from app.google import router as google_router
# Use retrieval router from the project’s retrieval file.
from app.retrieval import router as retrieval_router
# Use tickets router from the project’s tickets file.
from app.tickets import router as tickets_router


# Read the secret used to sign the browser’s session cookie.
session_secret = os.environ.get("SESSION_SECRET", "")
# Continue here if the length of session secret is less than 32 or “replace_with” appears in session secret in lowercase.
if len(session_secret) < 32 or "replace_with" in session_secret.lower():
    # Stop this path by raising runtime error using “Set SESSION_SECRET to a random local value of at least 32 characters…”.
    raise RuntimeError("Set SESSION_SECRET to a random local value of at least 32 characters.")

# Save the “SESSION_COOKIE_SECURE” setting from the environment, using “false” when it is missing in lowercase as secure cookie value.
secure_cookie_value = os.environ.get("SESSION_COOKIE_SECURE", "false").lower()
# Continue here if secure cookie value is missing from “true” and “false”.
if secure_cookie_value not in {"true", "false"}:
    # Stop this path by raising runtime error using “SESSION_COOKIE_SECURE must be true or false.”.
    raise RuntimeError("SESSION_COOKIE_SECURE must be true or false.")

# Save resolve on a filesystem path using the “P3_STATIC_DIR” setting from the environment, using item at position 2 in parents from resolve on a filesystem path using file (counting from zero) as text when it is missing as static directory.
static_directory = Path(
    # Use the “P3_STATIC_DIR” setting from the environment, using item at position 2 in parents from resolve on a filesystem path using file (counting from zero) as text when it is missing in the operation started above.
    os.environ.get("P3_STATIC_DIR", str(Path(__file__).resolve().parents[2]))
).resolve()
# Continue here if the check for is file on static directory divided by “index.html” fails.
if not (static_directory / "index.html").is_file():
    # Stop this path by raising runtime error using “The P3 web interface files are not available.”.
    raise RuntimeError("The P3 web interface files are not available.")
# Repeat these steps for each asset name in “app.js” and “style.css”.
for asset_name in ("app.js", "style.css"):
    # Continue here if the check for is file on static directory divided by asset name fails.
    if not (static_directory / asset_name).is_file():
        # Stop this path by raising runtime error using “The P3 web interface assets are not available.”.
        raise RuntimeError("The P3 web interface assets are not available.")

# Create the web application and give it the details shown in its API documentation.
app = FastAPI(
    # Give this call “P3 Support API” for title.
    title="P3 Support API",
    # Give this call “Local synthetic-user authentication, role permissions, and support t…” for description.
    description="Local synthetic-user authentication, role permissions, and support tickets.",
    # Give this call “0.3.0” for version.
    version="0.3.0",
)
# Run the session handler around each incoming request so endpoints can read and update the browser’s session.
app.add_middleware(
    # Use session middleware in the operation started above.
    SessionMiddleware,
    # Use the configured secret to sign the session cookie.
    secret_key=session_secret,
    # Give the browser’s session cookie the name p3_session.
    session_cookie="p3_session",
    # Set how long the browser can keep the session cookie.
    max_age=SESSION_LIFETIME_SECONDS,
    # Limit when the browser sends the cookie with requests that start on another website.
    same_site="lax",
    # Require HTTPS for the cookie when that setting is enabled.
    https_only=secure_cookie_value == "true",
)
# Add the web endpoints from auth router.
app.include_router(auth_router)
# Add the web endpoints from tickets router.
app.include_router(tickets_router)
# Add the web endpoints from accounts router.
app.include_router(accounts_router)
# Add the web endpoints from audit review router.
app.include_router(audit_review_router)
# Add the web endpoints from access requests router.
app.include_router(access_requests_router)
app.include_router(action_tickets_router)
# Add the web endpoints from documents router.
app.include_router(documents_router)
app.include_router(company_documents_router)
# Add the web endpoints from Google router.
app.include_router(google_router)
# Add the web endpoints from retrieval router.
app.include_router(retrieval_router)
# Add the web endpoints from assistant router.
app.include_router(assistant_router)
# Add the web endpoints from assistant chats router.
app.include_router(assistant_chats_router)


# Register disable private API caching with the server using its middleware hook.
@app.middleware("http")
# Add security headers, prevent caching of private responses and attach an ID to help trace selected requests.
async def disable_private_api_caching(request: Request, call_next):
    """Handle the disable private api caching operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    # Start with an empty value for correlation ID.
    correlation_id = None
    # Continue here if startswith using a group of 9 items on path from URL from request or startswith using “/auth/” on path from URL from request.
    if request.url.path.startswith(("/retrieval/", "/assistant/", "/action-tickets", "/google/calendar/events", "/access-requests", "/admin/approvals", "/admin/audit", "/tickets", "/documents", "/company-documents", "/google/drive/company-imports", "/auth/")):
        # Make a unique ID so log entries for the same request can be linked.
        correlation_id = uuid4()
        # Give the endpoint and audit code access to the request’s tracking ID.
        request.state.correlation_id = correlation_id
    # Let the selected endpoint handle the request and wait for its response.
    response = await call_next(request)
    # Tell the browser to trust the declared file type instead of guessing it.
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    # Prevent another page from embedding this response in a frame.
    response.headers.setdefault("X-Frame-Options", "DENY")
    # Stop the browser from sending the address of this page as a referrer.
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    # Tell the browser to disable this page’s access to the camera, microphone and location.
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    # Continue here if path from URL from request equals “/” or startswith using “/assets/” on path from URL from request.
    if request.url.path == "/" or request.url.path.startswith("/assets/"):
        # Run setdefault.
        response.headers.setdefault(
            # Use “Content-Security-Policy” in the operation started above.
            "Content-Security-Policy",
            # Use “default-src 'self'; base-uri 'self'; object-src 'none'; frame-ancest…” in the operation started above.
            "default-src 'self'; base-uri 'self'; object-src 'none'; frame-ancestors 'none'; "
            "form-action 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
            "connect-src 'self'",
        )
    # Continue here if startswith using a group of 8 items on path from URL from request.
    if request.url.path.startswith(("/auth/", "/tickets", "/admin/", "/documents", "/company-documents", "/google/", "/action-tickets", "/retrieval/", "/assistant/", "/access-requests")):
        # Save “no-store” as “Cache-Control” in headers from response.
        response.headers["Cache-Control"] = "no-store"
    # Continue here if correlation ID is different from no value.
    if correlation_id is not None:
        # Save correlation ID as text as “X-Correlation-ID” in headers from response.
        response.headers["X-Correlation-ID"] = str(correlation_id)
    # Return response to the caller.
    return response


# Register validation error handler with the server using its exception handler hook.
@app.exception_handler(RequestValidationError)
# Avoid echoing invalid request values such as submitted passwords.
def validation_error_handler(
    # Accept request as request.
    _request: Request,
    # Accept exception as request validation error.
    _exception: RequestValidationError,
# Use JSON response in the operation started above.
) -> JSONResponse:
    """Avoid echoing invalid request values such as submitted passwords."""
    # Return a web response containing JSON using status code set to HTTP 422 unprocessable content from status, content set to a record with “detail” to the caller.
    return JSONResponse(
        # Give this call HTTP 422 unprocessable content from status for status code.
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        # Give this call a record with “detail” for content.
        content={"detail": "Invalid request fields."},
    )


# Connect GET / to the handler below. GET is the HTTP method the browser uses here to retrieve information
# or open a view.
@app.get("/", include_in_schema=False)
# Handle the web interface operation exposed by this module.
def web_interface() -> FileResponse:
    """Handle the web interface operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    # Return file response using static directory divided by “index.html” to the caller.
    return FileResponse(static_directory / "index.html")


# Connect GET /assets/app.js to the handler below. GET is the HTTP method the browser uses here to retrieve
# information or open a view.
@app.get("/assets/app.js", include_in_schema=False)
# Handle the javascript asset operation exposed by this module.
def javascript_asset() -> FileResponse:
    """Handle the javascript asset operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    # Return file response using static directory divided by “app.js” to the caller.
    return FileResponse(static_directory / "app.js", media_type="text/javascript")


# Connect GET /assets/style.css to the handler below. GET is the HTTP method the browser uses here to
# retrieve information or open a view.
@app.get("/assets/style.css", include_in_schema=False)
# Handle the stylesheet asset operation exposed by this module.
def stylesheet_asset() -> FileResponse:
    """Handle the stylesheet asset operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    # Return file response using static directory divided by “style.css” to the caller.
    return FileResponse(static_directory / "style.css", media_type="text/css")


# Connect GET /health/live to the handler below. GET is the HTTP method the browser uses here to retrieve
# information or open a view.
@app.get("/health/live", tags=["health"])
# Report that the API process is running.
def liveness() -> dict[str, str]:
    """Report that the API process is running."""
    # Return a record with “status” to the caller.
    return {"status": "ok"}


# Connect GET /health/ready to the handler below. GET is the HTTP method the browser uses here to retrieve
# information or open a view.
@app.get("/health/ready", tags=["health"])
# Report readiness only when the configured database is reachable.
def readiness(response: Response) -> dict[str, str]:
    """Report readiness only when the configured database is reachable."""
    # Continue here if the check for database is ready fails.
    if not database_is_ready():
        # Save HTTP 503 service unavailable from status as status code from response.
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        # Return a record with “status”, “dependency” to the caller.
        return {"status": "unavailable", "dependency": "database"}
    # Return a record with “status”, “dependency” to the caller.
    return {"status": "ok", "dependency": "database"}
