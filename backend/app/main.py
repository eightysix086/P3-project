"""P3 local support application entry point."""

import os
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from starlette.middleware.sessions import SessionMiddleware

from app.database import database_is_ready
from app.auth import router as auth_router
from app.accounts import router as accounts_router
from app.audit_review import router as audit_review_router
from app.access_requests import router as access_requests_router
from app.assistant import router as assistant_router
from app.assistant_chats import router as assistant_chats_router
from app.documents import router as documents_router
from app.google import router as google_router
from app.retrieval import router as retrieval_router
from app.tickets import router as tickets_router


session_secret = os.environ.get("SESSION_SECRET", "")
if len(session_secret) < 32 or "replace_with" in session_secret.lower():
    raise RuntimeError("Set SESSION_SECRET to a random local value of at least 32 characters.")

secure_cookie_value = os.environ.get("SESSION_COOKIE_SECURE", "false").lower()
if secure_cookie_value not in {"true", "false"}:
    raise RuntimeError("SESSION_COOKIE_SECURE must be true or false.")

static_directory = Path(
    os.environ.get("P3_STATIC_DIR", str(Path(__file__).resolve().parents[2]))
).resolve()
if not (static_directory / "index.html").is_file():
    raise RuntimeError("The P3 web interface files are not available.")
for asset_name in ("app.js", "style.css"):
    if not (static_directory / asset_name).is_file():
        raise RuntimeError("The P3 web interface assets are not available.")

app = FastAPI(
    title="P3 Support API",
    description="Local synthetic-user authentication, role permissions, and support tickets.",
    version="0.3.0",
)
app.add_middleware(
    SessionMiddleware,
    secret_key=session_secret,
    session_cookie="p3_session",
    max_age=8 * 60 * 60,
    same_site="lax",
    https_only=secure_cookie_value == "true",
)
app.include_router(auth_router)
app.include_router(tickets_router)
app.include_router(accounts_router)
app.include_router(audit_review_router)
app.include_router(access_requests_router)
app.include_router(documents_router)
app.include_router(google_router)
app.include_router(retrieval_router)
app.include_router(assistant_router)
app.include_router(assistant_chats_router)


@app.middleware("http")
async def disable_private_api_caching(request: Request, call_next):
    """Handle the disable private api caching operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    correlation_id = None
    if request.url.path.startswith(("/retrieval/", "/assistant/", "/google/calendar/events", "/access-requests", "/admin/approvals", "/admin/audit", "/tickets/")) or request.url.path.startswith("/auth/"):
        correlation_id = uuid4()
        request.state.correlation_id = correlation_id
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    if request.url.path == "/" or request.url.path.startswith("/assets/"):
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; base-uri 'self'; object-src 'none'; frame-ancestors 'none'; "
            "form-action 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
            "connect-src 'self'",
        )
    if request.url.path.startswith(("/auth/", "/tickets", "/admin/", "/documents", "/google/", "/retrieval/", "/assistant/", "/access-requests")):
        response.headers["Cache-Control"] = "no-store"
    if correlation_id is not None:
        response.headers["X-Correlation-ID"] = str(correlation_id)
    return response


@app.exception_handler(RequestValidationError)
def validation_error_handler(
    _request: Request,
    _exception: RequestValidationError,
) -> JSONResponse:
    """Avoid echoing invalid request values such as submitted passwords."""
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content={"detail": "Invalid request fields."},
    )


@app.get("/", include_in_schema=False)
def web_interface() -> FileResponse:
    """Handle the web interface operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    return FileResponse(static_directory / "index.html")


@app.get("/assets/app.js", include_in_schema=False)
def javascript_asset() -> FileResponse:
    """Handle the javascript asset operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    return FileResponse(static_directory / "app.js", media_type="text/javascript")


@app.get("/assets/style.css", include_in_schema=False)
def stylesheet_asset() -> FileResponse:
    """Handle the stylesheet asset operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    return FileResponse(static_directory / "style.css", media_type="text/css")


@app.get("/health/live", tags=["health"])
def liveness() -> dict[str, str]:
    """Report that the API process is running."""
    return {"status": "ok"}


@app.get("/health/ready", tags=["health"])
def readiness(response: Response) -> dict[str, str]:
    """Report readiness only when the configured database is reachable."""
    if not database_is_ready():
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "unavailable", "dependency": "database"}
    return {"status": "ok", "dependency": "database"}
