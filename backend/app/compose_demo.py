"""Start or stop the reproducible, machine-local Docker demo stack.

This command deliberately targets only the Compose PostgreSQL 18 service on
127.0.0.1:55432 and the P3 HTTP service on 127.0.0.1:8000. It never uses the
native PostgreSQL port 5433, the p3_test database, or a remote database.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time

import psycopg
from psycopg.rows import dict_row


ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
ENV_FILE = ROOT / ".env.compose"
COMPOSE_FILE = ROOT / "compose.yaml"
DATABASE_PORT = 55432
APP_PORT = 8000
DATABASE_ENV_KEYS = {
    "POSTGRES_DB",
    "POSTGRES_USER",
    "POSTGRES_PASSWORD",
    "DATABASE_HOST",
    "DATABASE_PORT",
}
REQUIRED_ENV_KEYS = DATABASE_ENV_KEYS | {
    "COMPOSE_DATABASE_PORT",
    "COMPOSE_POSTGRES_ADMIN_PASSWORD",
    "SESSION_SECRET",
}


def _new_local_env() -> str:
    """Return a new local-only config with unrelated, high-entropy secrets."""
    return "\n".join(
        (
            "POSTGRES_DB=p3_dev",
            "POSTGRES_USER=p3_dev",
            f"POSTGRES_PASSWORD={secrets.token_urlsafe(36)}",
            "DATABASE_HOST=127.0.0.1",
            f"DATABASE_PORT={DATABASE_PORT}",
            f"COMPOSE_DATABASE_PORT={DATABASE_PORT}",
            f"COMPOSE_POSTGRES_ADMIN_PASSWORD={secrets.token_urlsafe(36)}",
            f"SESSION_SECRET={secrets.token_urlsafe(48)}",
            "ASSISTANT_LIVE_ENABLED=false",
            "ASSISTANT_PROVIDER=ollama",
            "OLLAMA_BASE_URL=http://127.0.0.1:11434/v1",
            "OLLAMA_MODEL=qwen3.5:9b",
            "OLLAMA_TIMEOUT_SECONDS=120",
            "OPENAI_API_KEY=",
            "OPENAI_MODEL=gpt-6.1-sol",
            "OPENAI_TIMEOUT_SECONDS=20",
            "GOOGLE_CLIENT_ID=",
            "GOOGLE_CLIENT_SECRET=",
            "ASSISTANT_GOOGLE_DOCS_ENABLED=false",
            "ASSISTANT_GOOGLE_CALENDAR_ENABLED=false",
            "",
        )
    )


def _load_env() -> dict[str, str]:
    """Read a simple key=value env file without printing its values."""
    try:
        lines = ENV_FILE.read_text(encoding="utf-8").splitlines()
    except OSError as error:
        raise RuntimeError("Could not read the private Compose config file.") from error

    values: dict[str, str] = {}
    for line_number, raw_line in enumerate(lines, start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        key, separator, value = line.partition("=")
        if not separator or not key or key.strip() != key:
            raise RuntimeError(f"Invalid setting syntax in .env.compose line {line_number}.")
        if key in values:
            raise RuntimeError(f"Duplicate setting {key} in .env.compose.")
        if "\x00" in value:
            raise RuntimeError(f"Invalid value in .env.compose line {line_number}.")
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        values[key] = value

    missing = REQUIRED_ENV_KEYS - values.keys()
    if missing:
        raise RuntimeError(
            "The private Compose config is incomplete. Remove placeholders and "
            "configure .env.compose using .env.compose.example."
        )
    if values["POSTGRES_DB"] != "p3_dev" or values["POSTGRES_USER"] != "p3_dev":
        raise RuntimeError("The Compose demo is restricted to its own p3_dev database and role.")
    if values["DATABASE_HOST"] not in {"127.0.0.1", "localhost", "::1"}:
        raise RuntimeError("The Compose demo database must use a loopback host.")
    try:
        database_port = int(values["DATABASE_PORT"])
        published_port = int(values["COMPOSE_DATABASE_PORT"])
    except ValueError as error:
        raise RuntimeError("The Compose database port must be an integer.") from error
    if database_port != DATABASE_PORT or published_port != DATABASE_PORT:
        raise RuntimeError("The isolated Compose database must use loopback port 55432.")
    for key in ("POSTGRES_PASSWORD", "COMPOSE_POSTGRES_ADMIN_PASSWORD", "SESSION_SECRET"):
        value = values[key]
        if not value or "generate-" in value.lower() or "replace_with" in value.lower():
            raise RuntimeError("A required private Compose setting is still a placeholder.")
    if values["POSTGRES_PASSWORD"] == values["COMPOSE_POSTGRES_ADMIN_PASSWORD"]:
        raise RuntimeError("The Compose admin password must differ from the app password.")
    if len(values["SESSION_SECRET"]) < 32:
        raise RuntimeError("The Compose session secret must contain at least 32 characters.")
    if values.get("ASSISTANT_LIVE_ENABLED", "false").strip().lower() not in {"true", "false"}:
        raise RuntimeError("ASSISTANT_LIVE_ENABLED must be true or false.")
    return values


def _ensure_local_env() -> dict[str, str]:
    """Create a fresh private config once; never replace an existing config."""
    if ENV_FILE.is_symlink():
        raise RuntimeError("The private .env.compose config must not be a symbolic link.")
    if not ENV_FILE.exists():
        try:
            descriptor = os.open(
                ENV_FILE,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                0o600,
            )
        except FileExistsError:
            pass
        except OSError as error:
            raise RuntimeError("Could not create the ignored .env.compose config.") from error
        else:
            with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
                stream.write(_new_local_env())
                stream.flush()
                os.fsync(stream.fileno())
            print("Created ignored .env.compose with unique local passwords and session key.")
    return _load_env()


def _compose(
    values: dict[str, str],
    *arguments: str,
    check: bool = True,
    capture_output: bool = False,
) -> subprocess.CompletedProcess:
    """Run Docker Compose without displaying the interpolated configuration."""
    command = [
        "docker",
        "compose",
        "--env-file",
        str(ENV_FILE),
        "-f",
        str(COMPOSE_FILE),
        *arguments,
    ]
    try:
        return subprocess.run(
            command,
            cwd=ROOT,
            env={**os.environ, **values},
            check=check,
            capture_output=capture_output,
            text=capture_output,
        )
    except FileNotFoundError as error:
        raise RuntimeError(
            "Docker Compose was not found. Install and start Docker Desktop, then retry."
        ) from error
    except subprocess.CalledProcessError as error:
        raise RuntimeError(
            f"Docker Compose failed during '{' '.join(arguments[:2])}'. "
            "The local database volume was preserved. Check Docker Desktop and retry."
        ) from error


def _check_host_ports() -> None:
    """Refuse to collide with native PostgreSQL or an already-running API."""
    for port, service in ((DATABASE_PORT, "the isolated Compose database"), (APP_PORT, "the P3 web app")):
        with socket.socket() as listener:
            listener.settimeout(0.5)
            if listener.connect_ex(("127.0.0.1", port)) == 0:
                raise RuntimeError(
                    f"Port {port} is already in use; stop that local service before starting {service}."
                )


def _verify_database_identity(values: dict[str, str]) -> None:
    """Wait for the app role, then verify the exact non-privileged target."""
    deadline = time.monotonic() + 90
    last_error: Exception | None = None
    while time.monotonic() < deadline:
        try:
            with psycopg.connect(
                host="127.0.0.1",
                port=DATABASE_PORT,
                dbname="p3_dev",
                user="p3_dev",
                password=values["POSTGRES_PASSWORD"],
                connect_timeout=3,
                row_factory=dict_row,
            ) as connection:
                row = connection.execute(
                    """SELECT current_database() AS database_name,
                              current_user AS role_name,
                              r.rolsuper, r.rolcreatedb, r.rolcreaterole,
                              r.rolreplication, r.rolbypassrls
                       FROM pg_roles AS r WHERE r.rolname = current_user"""
                ).fetchone()
                if (
                    not row
                    or row["database_name"] != "p3_dev"
                    or row["role_name"] != "p3_dev"
                    or row["rolsuper"]
                    or row["rolcreatedb"]
                    or row["rolcreaterole"]
                    or row["rolreplication"]
                    or row["rolbypassrls"]
                ):
                    raise RuntimeError(
                        "The Compose database identity is unexpected; no migration was run."
                    )
                return
        except psycopg.Error as error:
            last_error = error
            time.sleep(2)
    raise RuntimeError(
        "The isolated Compose database did not become available with its app role. "
        "The database volume was left untouched. If its private config was lost, "
        "restore that config rather than deleting the volume."
    ) from last_error


def _run_host_database_step(values: dict[str, str], *arguments: str) -> None:
    """Run a migration or seed using only the dedicated Compose loopback port."""
    child_env = {
        **os.environ,
        **values,
        "DATABASE_HOST": "127.0.0.1",
        "DATABASE_PORT": str(DATABASE_PORT),
        "POSTGRES_DB": "p3_dev",
        "POSTGRES_USER": "p3_dev",
    }
    command = [sys.executable, *arguments]
    try:
        subprocess.run(command, cwd=BACKEND, env=child_env, check=True)
    except subprocess.CalledProcessError as error:
        raise RuntimeError(
            "The Compose database preparation step failed. Its existing data was preserved."
        ) from error


def start() -> None:
    """Start the isolated database, migrate/seed it, then run FastAPI locally."""
    values = _ensure_local_env()
    _compose(values, "version", check=True, capture_output=True)
    _check_host_ports()
    _compose(values, "config", "--quiet")
    _compose(values, "up", "--detach", "--wait", "db")
    _verify_database_identity(values)
    print("Applying pending migrations to the isolated Compose p3_dev database...")
    _run_host_database_step(values, "-m", "alembic", "upgrade", "head")
    print("Checking Bob, John, and Michael synthetic demo accounts...")
    _run_host_database_step(
        values,
        "-m",
        "app.seed_demo_accounts",
        "--target",
        "p3_dev",
        "--compose",
    )
    os.environ.update(values)
    os.environ.update(
        {
            "DATABASE_HOST": "127.0.0.1",
            "DATABASE_PORT": str(DATABASE_PORT),
            "POSTGRES_DB": "p3_dev",
            "POSTGRES_USER": "p3_dev",
            "SESSION_COOKIE_SECURE": "false",
            "PYTHONPATH": str(BACKEND)
            + (os.pathsep + os.environ["PYTHONPATH"] if os.environ.get("PYTHONPATH") else ""),
        }
    )
    from app.vscode_runner import _configure_system_ca_bundle

    _configure_system_ca_bundle()
    print("Starting FastAPI at http://127.0.0.1:8000/; press Stop in VS Code to finish.")
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host="127.0.0.1",
        port=APP_PORT,
        log_level="info",
        access_log=False,
    )


def stop() -> None:
    """Stop the Compose database without deleting its local data volume."""
    values = _load_env()
    with socket.socket() as listener:
        listener.settimeout(0.5)
        if listener.connect_ex(("127.0.0.1", APP_PORT)) == 0:
            raise RuntimeError("Stop the P3 FastAPI debug session before stopping its database.")
    _compose(values, "stop", "db")
    print("Compose PostgreSQL stopped. Its local database volume was retained.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("start", "stop"))
    args = parser.parse_args(argv)
    try:
        if args.action == "start":
            start()
        else:
            stop()
    except (OSError, RuntimeError, psycopg.Error) as error:
        print(f"P3 local Compose workflow stopped safely: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
