"""P3's minimal HTTP entry point."""

from fastapi import FastAPI, Response, status

from app.database import database_is_ready

app = FastAPI(
    title="P3 Foundation API",
    description="Minimal local API and PostgreSQL connectivity foundation.",
    version="0.1.0",
)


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
