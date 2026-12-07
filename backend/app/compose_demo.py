# This command coordinates the local Docker demo. It prepares the configuration, waits for PostgreSQL, and
# runs the steps needed to make the application ready to use. It automates setup that would otherwise have
# to be done with several commands.

"""Start or stop the reproducible, machine-local Docker demo stack.

This command deliberately targets only the Compose PostgreSQL 18 service on
127.0.0.1:55432 and the P3 HTTP service on 127.0.0.1:8000. It never uses the
native PostgreSQL port 5433, the p3_test database, or a remote database.
"""

# Bring in annotations for allowing type descriptions to be resolved later.
from __future__ import annotations

# Bring in argparse for reading command-line options.
import argparse
# Bring in os for reading operating-system settings.
import os
# Bring in path for handling file and folder paths.
from pathlib import Path
# Bring in secrets for creating unpredictable values.
import secrets
# Make socket available in this file.
import socket
# Bring in subprocess for running other programs.
import subprocess
# Make sys available in this file.
import sys
# Make time available in this file.
import time

# Bring in psycopg for communicating with PostgreSQL.
import psycopg
# Bring in dict row for communicating with PostgreSQL.
from psycopg.rows import dict_row


# Save item at position 2 in parents from resolve on a filesystem path using file (counting from zero) as root.
ROOT = Path(__file__).resolve().parents[2]
# Save root divided by “backend” as backend.
BACKEND = ROOT / "backend"
# Save root divided by “.env.compose” as env file.
ENV_FILE = ROOT / ".env.compose"
# Save root divided by “compose.yaml” as compose file.
COMPOSE_FILE = ROOT / "compose.yaml"
# Save 55432 as database port.
DATABASE_PORT = 55432
# Save 8000 as app port.
APP_PORT = 8000
# Save a set of 5 items as database env keys.
DATABASE_ENV_KEYS = {
    # Use “POSTGRES_DB” in the operation started above.
    "POSTGRES_DB",
    # Use “POSTGRES_USER” in the operation started above.
    "POSTGRES_USER",
    # Use “POSTGRES_PASSWORD” in the operation started above.
    "POSTGRES_PASSWORD",
    # Use “DATABASE_HOST” in the operation started above.
    "DATABASE_HOST",
    # Use “DATABASE_PORT” in the operation started above.
    "DATABASE_PORT",
}
# Save database env keys combined with “COMPOSE_DATABASE_PORT” and “COMPOSE_POSTGRES_ADMIN_PASSWORD” and “SESSION_SECRET” as required env keys.
REQUIRED_ENV_KEYS = DATABASE_ENV_KEYS | {
    # Use “COMPOSE_DATABASE_PORT” in the operation started above.
    "COMPOSE_DATABASE_PORT",
    # Use “COMPOSE_POSTGRES_ADMIN_PASSWORD” in the operation started above.
    "COMPOSE_POSTGRES_ADMIN_PASSWORD",
    # Use “SESSION_SECRET” in the operation started above.
    "SESSION_SECRET",
}


# Return a new local-only config with unrelated, high-entropy secrets.
def _new_local_env() -> str:
    """Return a new local-only config with unrelated, high-entropy secrets."""
    # Return join using a group of 21 items on the multiline text below to the caller.
    return "\n".join(
        # Use a group of 21 items in the operation started above.
        (
            # Use “POSTGRES_DB=p3_dev” in the operation started above.
            "POSTGRES_DB=p3_dev",
            # Use “POSTGRES_USER=p3_dev” in the operation started above.
            "POSTGRES_USER=p3_dev",
            # Use text combining “POSTGRES_PASSWORD=” with token urlsafe using 36 on secrets in the operation started above.
            f"POSTGRES_PASSWORD={secrets.token_urlsafe(36)}",
            # Use “DATABASE_HOST=127.0.0.1” in the operation started above.
            "DATABASE_HOST=127.0.0.1",
            # Use text combining “DATABASE_PORT=” with database port in the operation started above.
            f"DATABASE_PORT={DATABASE_PORT}",
            # Use text combining “COMPOSE_DATABASE_PORT=” with database port in the operation started above.
            f"COMPOSE_DATABASE_PORT={DATABASE_PORT}",
            # Use text combining “COMPOSE_POSTGRES_ADMIN_PASSWORD=” with token urlsafe using 36 on secrets in the operation started above.
            f"COMPOSE_POSTGRES_ADMIN_PASSWORD={secrets.token_urlsafe(36)}",
            # Use text combining “SESSION_SECRET=” with token urlsafe using 48 on secrets in the operation started above.
            f"SESSION_SECRET={secrets.token_urlsafe(48)}",
            # Use “ASSISTANT_LIVE_ENABLED=false” in the operation started above.
            "ASSISTANT_LIVE_ENABLED=false",
            # Use “ASSISTANT_PROVIDER=ollama” in the operation started above.
            "ASSISTANT_PROVIDER=ollama",
            # Use “OLLAMA_BASE_URL=http://127.0.0.1:11434/v1” in the operation started above.
            "OLLAMA_BASE_URL=http://127.0.0.1:11434/v1",
            # Use “OLLAMA_MODEL=qwen3.5:9b” in the operation started above.
            "OLLAMA_MODEL=qwen3.5:9b",
            # Use “OLLAMA_TIMEOUT_SECONDS=120” in the operation started above.
            "OLLAMA_TIMEOUT_SECONDS=120",
            # Use “OPENAI_API_KEY=” in the operation started above.
            "OPENAI_API_KEY=",
            # Use “OPENAI_MODEL=gpt-6.1-sol” in the operation started above.
            "OPENAI_MODEL=gpt-6.1-sol",
            # Use “OPENAI_TIMEOUT_SECONDS=20” in the operation started above.
            "OPENAI_TIMEOUT_SECONDS=20",
            # Use “GOOGLE_CLIENT_ID=” in the operation started above.
            "GOOGLE_CLIENT_ID=",
            # Use “GOOGLE_CLIENT_SECRET=” in the operation started above.
            "GOOGLE_CLIENT_SECRET=",
            # Use “ASSISTANT_GOOGLE_DOCS_ENABLED=false” in the operation started above.
            "ASSISTANT_GOOGLE_DOCS_ENABLED=false",
            # Use “ASSISTANT_GOOGLE_CALENDAR_ENABLED=false” in the operation started above.
            "ASSISTANT_GOOGLE_CALENDAR_ENABLED=false",
            # Use empty text in the operation started above.
            "",
        )
    )


# Read a simple key=value env file without printing its values.
def _load_env() -> dict[str, str]:
    """Read a simple key=value env file without printing its values."""
    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Save the individual lines of read text using encoding set to “utf-8” on env file as lines.
        lines = ENV_FILE.read_text(encoding="utf-8").splitlines()
    # Use this recovery path if os error occurs.
    except OSError as error:
        # Stop this path by raising runtime error using “Could not read the private Compose config file.”.
        raise RuntimeError("Could not read the private Compose config file.") from error

    # Start a lookup table named values.
    values: dict[str, str] = {}
    # Repeat these steps for each line number and raw line in enumerate using lines.
    for line_number, raw_line in enumerate(lines, start=1):
        # Save raw line with surrounding spaces removed as line.
        line = raw_line.strip()
        # Continue here if the opposite of line or startswith using “#” on line.
        if not line or line.startswith("#"):
            # Skip the rest of these steps and go to the next item.
            continue
        # Save partition using “=” on line as key and separator and value.
        key, separator, value = line.partition("=")
        # Continue here if the opposite of separator or the opposite of key or key with surrounding spaces removed differs from key.
        if not separator or not key or key.strip() != key:
            # Stop this path by raising runtime error using text combining “Invalid setting syntax in .env.compose line” with line number.
            raise RuntimeError(f"Invalid setting syntax in .env.compose line {line_number}.")
        # Continue here if key appears in values.
        if key in values:
            # Stop this path by raising runtime error using text combining “Duplicate setting” with key.
            raise RuntimeError(f"Duplicate setting {key} in .env.compose.")
        # Continue here if “\x00” appears in value.
        if "\x00" in value:
            # Stop this path by raising runtime error using text combining “Invalid value in .env.compose line” with line number.
            raise RuntimeError(f"Invalid value in .env.compose line {line_number}.")
        # Continue here if the length of value is at least 2 and item at position 0 in value (counting from zero) equals negative 1 in value and item at position 0 in value (counting from zero) appears in “'” and “"”.
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            # Save the part of value from 1 up to negative 1 as value.
            value = value[1:-1]
        # Save value as key in values.
        values[key] = value

    # Save required env keys minus keys on values as missing.
    missing = REQUIRED_ENV_KEYS - values.keys()
    # Continue here if missing.
    if missing:
        # Stop this path by raising runtime error using “The private Compose config is incomplete. Remove placeholders and co…”.
        raise RuntimeError(
            # Use “The private Compose config is incomplete. Remove placeholders and co…” in the operation started above.
            "The private Compose config is incomplete. Remove placeholders and "
            "configure .env.compose using .env.compose.example."
        )
    # Continue here if “POSTGRES_DB” in values differs from “p3_dev” or “POSTGRES_USER” in values differs from “p3_dev”.
    if values["POSTGRES_DB"] != "p3_dev" or values["POSTGRES_USER"] != "p3_dev":
        # Stop this path by raising runtime error using “The Compose demo is restricted to its own p3_dev database and role.”.
        raise RuntimeError("The Compose demo is restricted to its own p3_dev database and role.")
    # Continue here if “DATABASE_HOST” in values is missing from “127.0.0.1” and “localhost” and “::1”.
    if values["DATABASE_HOST"] not in {"127.0.0.1", "localhost", "::1"}:
        # Stop this path by raising runtime error using “The Compose demo database must use a loopback host.”.
        raise RuntimeError("The Compose demo database must use a loopback host.")
    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Save “DATABASE_PORT” in values as a whole number as database port.
        database_port = int(values["DATABASE_PORT"])
        # Save “COMPOSE_DATABASE_PORT” in values as a whole number as published port.
        published_port = int(values["COMPOSE_DATABASE_PORT"])
    # Use this recovery path if value error occurs.
    except ValueError as error:
        # Stop this path by raising runtime error using “The Compose database port must be an integer.”.
        raise RuntimeError("The Compose database port must be an integer.") from error
    # Continue here if database port differs from database port or published port differs from database port.
    if database_port != DATABASE_PORT or published_port != DATABASE_PORT:
        # Stop this path by raising runtime error using “The isolated Compose database must use loopback port 55432.”.
        raise RuntimeError("The isolated Compose database must use loopback port 55432.")
    # Repeat these steps for each key in “POSTGRES_PASSWORD” and “COMPOSE_POSTGRES_ADMIN_PASSWORD” and “SESSION_SECRET”.
    for key in ("POSTGRES_PASSWORD", "COMPOSE_POSTGRES_ADMIN_PASSWORD", "SESSION_SECRET"):
        # Save key in values as value.
        value = values[key]
        # Continue here if the opposite of value or “generate-” appears in value in lowercase or “replace_with” appears in value in lowercase.
        if not value or "generate-" in value.lower() or "replace_with" in value.lower():
            # Stop this path by raising runtime error using “A required private Compose setting is still a placeholder.”.
            raise RuntimeError("A required private Compose setting is still a placeholder.")
    # Continue here if “POSTGRES_PASSWORD” in values equals “COMPOSE_POSTGRES_ADMIN_PASSWORD” in values.
    if values["POSTGRES_PASSWORD"] == values["COMPOSE_POSTGRES_ADMIN_PASSWORD"]:
        # Stop this path by raising runtime error using “The Compose admin password must differ from the app password.”.
        raise RuntimeError("The Compose admin password must differ from the app password.")
    # Continue here if the length of “SESSION_SECRET” in values is less than 32.
    if len(values["SESSION_SECRET"]) < 32:
        # Stop this path by raising runtime error using “The Compose session secret must contain at least 32 characters.”.
        raise RuntimeError("The Compose session secret must contain at least 32 characters.")
    # Continue here if “ASSISTANT_LIVE_ENABLED” from values, using “false” when it is missing with surrounding spaces removed in lowercase is missing from “true” and “false”.
    if values.get("ASSISTANT_LIVE_ENABLED", "false").strip().lower() not in {"true", "false"}:
        # Stop this path by raising runtime error using “ASSISTANT_LIVE_ENABLED must be true or false.”.
        raise RuntimeError("ASSISTANT_LIVE_ENABLED must be true or false.")
    # Return values to the caller.
    return values


# Create a fresh private config once; never replace an existing config.
def _ensure_local_env() -> dict[str, str]:
    """Create a fresh private config once; never replace an existing config."""
    # Continue here if is symlink on env file.
    if ENV_FILE.is_symlink():
        # Stop this path by raising runtime error using “The private .env.compose config must not be a symbolic link.”.
        raise RuntimeError("The private .env.compose config must not be a symbolic link.")
    # Continue here if the check for exists on env file fails.
    if not ENV_FILE.exists():
        # Try the indented steps so the error handling below can respond if something fails.
        try:
            # Save open using env file, o wronly from os combined with o creat from os combined with o excl from os, 384 on os as descriptor.
            descriptor = os.open(
                # Use env file in the operation started above.
                ENV_FILE,
                # Use o wronly from os combined with o creat from os combined with o excl from os in the operation started above.
                os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                # Use 384 in the operation started above.
                0o600,
            )
        # Use this recovery path if file exists error occurs.
        except FileExistsError:
            # Leave this block empty because there is no action to take here.
            pass
        # Use this recovery path if os error occurs.
        except OSError as error:
            # Stop this path by raising runtime error using “Could not create the ignored .env.compose config.”.
            raise RuntimeError("Could not create the ignored .env.compose config.") from error
        # Use this path when none of the preceding conditions matched.
        else:
            # Open or temporarily use fdopen using descriptor, “w” on os as stream for the indented steps, then clean up on exit.
            with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
                # Run write using new local env.
                stream.write(_new_local_env())
                # Run flush.
                stream.flush()
                # Run fsync using fileno on stream.
                os.fsync(stream.fileno())
            # Run print using “Created ignored .env.compose with unique local passwords and session…”.
            print("Created ignored .env.compose with unique local passwords and session key.")
    # Return load env to the caller.
    return _load_env()


# Run Docker Compose without displaying the interpolated configuration.
def _compose(
    # Accept values as str and str in dict.
    values: dict[str, str],
    # Accept arguments as str.
    *arguments: str,
    # Accept check as bool.
    check: bool = True,
    # Accept capture output as bool.
    capture_output: bool = False,
# Use completed process from subprocess in the operation started above.
) -> subprocess.CompletedProcess:
    """Run Docker Compose without displaying the interpolated configuration."""
    # Save a list of 7 items as command.
    command = [
        # Use “docker” in the operation started above.
        "docker",
        # Use “compose” in the operation started above.
        "compose",
        # Use “--env-file” in the operation started above.
        "--env-file",
        # Use env file as text in the operation started above.
        str(ENV_FILE),
        # Use “-f” in the operation started above.
        "-f",
        # Use compose file as text in the operation started above.
        str(COMPOSE_FILE),
        # Use all items from arguments in the operation started above.
        *arguments,
    ]
    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Return run using command on subprocess to the caller.
        return subprocess.run(
            # Use command in the operation started above.
            command,
            # Give this call root for cwd.
            cwd=ROOT,
            # Give this call a record with fields from environ from os, fields from values for env.
            env={**os.environ, **values},
            # Give this call check for check.
            check=check,
            # Give this call capture output for capture output.
            capture_output=capture_output,
            # Give this call capture output for text.
            text=capture_output,
        )
    # Use this recovery path if file not found error occurs.
    except FileNotFoundError as error:
        # Stop this path by raising runtime error using “Docker Compose was not found. Install and start Docker Desktop, then…”.
        raise RuntimeError(
            # Use “Docker Compose was not found. Install and start Docker Desktop, then…” in the operation started above.
            "Docker Compose was not found. Install and start Docker Desktop, then retry."
        # Use error in the operation started above.
        ) from error
    # Use this recovery path if called process error from subprocess occurs.
    except subprocess.CalledProcessError as error:
        # Stop this path by raising runtime error using text combining “Docker Compose failed during '” with join using the part of arguments from the beginning up to 2 on “”.
        raise RuntimeError(
            # Use text combining “Docker Compose failed during '” with join using the part of arguments from the beginning up to 2 on “” in the operation started above.
            f"Docker Compose failed during '{' '.join(arguments[:2])}'. "
            "The local database volume was preserved. Check Docker Desktop and retry."
        # Use error in the operation started above.
        ) from error


# Refuse to collide with native PostgreSQL or an already-running API.
def _check_host_ports() -> None:
    """Refuse to collide with native PostgreSQL or an already-running API."""
    # Repeat these steps for each port and service in database port and “the isolated Compose database” and app port and “the P3 web app”.
    for port, service in ((DATABASE_PORT, "the isolated Compose database"), (APP_PORT, "the P3 web app")):
        # Open or temporarily use socket on socket as listener for the indented steps, then clean up on exit.
        with socket.socket() as listener:
            # Run settimeout using 0.5.
            listener.settimeout(0.5)
            # Continue here if connect ex using “127.0.0.1” and port on listener equals 0.
            if listener.connect_ex(("127.0.0.1", port)) == 0:
                # Stop this path by raising runtime error using text combining “Port” with port, service.
                raise RuntimeError(
                    # Use text combining “Port” with port, service in the operation started above.
                    f"Port {port} is already in use; stop that local service before starting {service}."
                )


# Wait for the app role, then verify the exact non-privileged target.
def _verify_database_identity(values: dict[str, str]) -> None:
    """Wait for the app role, then verify the exact non-privileged target."""
    # Save monotonic on time plus 90 as deadline.
    deadline = time.monotonic() + 90
    # Start with an empty value for last error.
    last_error: Exception | None = None
    # Keep repeating while monotonic on time is less than deadline.
    while time.monotonic() < deadline:
        # Try the indented steps so the error handling below can respond if something fails.
        try:
            # Open or temporarily use connect on psycopg as connection for the indented steps, then clean up on exit.
            with psycopg.connect(
                # Give this call “127.0.0.1” for host.
                host="127.0.0.1",
                # Give this call database port for port.
                port=DATABASE_PORT,
                # Give this call “p3_dev” for dbname.
                dbname="p3_dev",
                # Give this call “p3_dev” for user.
                user="p3_dev",
                # Give this call “POSTGRES_PASSWORD” in values for password.
                password=values["POSTGRES_PASSWORD"],
                # Give this call 3 for connect timeout.
                connect_timeout=3,
                # Give this call dict row for row factory.
                row_factory=dict_row,
            # Use connection in the operation started above.
            ) as connection:
                # Save one result row from the result of running a database read involving pg roles as row.
                row = connection.execute(
                    # Read matching data from the pg_roles table. The WHERE conditions decide which rows
                    # qualify.
                    """SELECT current_database() AS database_name,
                              current_user AS role_name,
                              r.rolsuper, r.rolcreatedb, r.rolcreaterole,
                              r.rolreplication, r.rolbypassrls
                       FROM pg_roles AS r WHERE r.rolname = current_user"""
                ).fetchone()
                # Continue here if the opposite of row or “database_name” in row differs from “p3_dev” or “role_name” in row differs from “p3_dev” or “rolsuper” in row or “rolcreatedb” in row or “rolcreaterole” in row or “rolreplication” in row or “rolbypassrls” in row.
                if (
                    # Use the opposite of row or “database_name” in row differs from “p3_dev” or “role_name” in row differs from “p3_dev” or “rolsuper” in row or “rolcreatedb” in row or “rolcreaterole” in row or “rolreplication” in row or “rolbypassrls” in row in the operation started above.
                    not row
                    # Include this condition in the check above.
                    or row["database_name"] != "p3_dev"
                    # Include this condition in the check above.
                    or row["role_name"] != "p3_dev"
                    # Include this condition in the check above.
                    or row["rolsuper"]
                    # Include this condition in the check above.
                    or row["rolcreatedb"]
                    # Include this condition in the check above.
                    or row["rolcreaterole"]
                    # Include this condition in the check above.
                    or row["rolreplication"]
                    # Include this condition in the check above.
                    or row["rolbypassrls"]
                ):
                    # Stop this path by raising runtime error using “The Compose database identity is unexpected; no migration was run.”.
                    raise RuntimeError(
                        # Use “The Compose database identity is unexpected; no migration was run.” in the operation started above.
                        "The Compose database identity is unexpected; no migration was run."
                    )
                # Leave this routine here.
                return
        # Use this recovery path if error from psycopg occurs.
        except psycopg.Error as error:
            # Save error as last error.
            last_error = error
            # Run sleep using 2.
            time.sleep(2)
    # Stop this path by raising runtime error using “The isolated Compose database did not become available with its app …”.
    raise RuntimeError(
        # Use “The isolated Compose database did not become available with its app …” in the operation started above.
        "The isolated Compose database did not become available with its app role. "
        "The database volume was left untouched. If its private config was lost, "
        "restore that config rather than deleting the volume."
    # Use last error in the operation started above.
    ) from last_error


# Run a migration or seed using only the dedicated Compose loopback port.
def _run_host_database_step(values: dict[str, str], *arguments: str) -> None:
    """Run a migration or seed using only the dedicated Compose loopback port."""
    # Save a record with fields from environ from os, fields from values, “DATABASE_HOST”, “DATABASE_PORT” and more fields as child env.
    child_env = {
        # Include all the fields from environ from os.
        **os.environ,
        # Include all the fields from values.
        **values,
        # Put “127.0.0.1” in the “DATABASE_HOST” field.
        "DATABASE_HOST": "127.0.0.1",
        # Put database port as text in the “DATABASE_PORT” field.
        "DATABASE_PORT": str(DATABASE_PORT),
        # Put “p3_dev” in the “POSTGRES_DB” field.
        "POSTGRES_DB": "p3_dev",
        # Put “p3_dev” in the “POSTGRES_USER” field.
        "POSTGRES_USER": "p3_dev",
    }
    # Save executable from sys and all items from arguments as command.
    command = [sys.executable, *arguments]
    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Run using command.
        subprocess.run(command, cwd=BACKEND, env=child_env, check=True)
    # Use this recovery path if called process error from subprocess occurs.
    except subprocess.CalledProcessError as error:
        # Stop this path by raising runtime error using “The Compose database preparation step failed. Its existing data was …”.
        raise RuntimeError(
            # Use “The Compose database preparation step failed. Its existing data was …” in the operation started above.
            "The Compose database preparation step failed. Its existing data was preserved."
        # Use error in the operation started above.
        ) from error


# Start the isolated database, migrate/seed it, then run FastAPI locally.
def start() -> None:
    """Start the isolated database, migrate/seed it, then run FastAPI locally."""
    # Save ensure local env as values.
    values = _ensure_local_env()
    # Run compose using values.
    _compose(values, "version", check=True, capture_output=True)
    # Check host ports.
    _check_host_ports()
    # Run compose using values.
    _compose(values, "config", "--quiet")
    # Run compose using values.
    _compose(values, "up", "--detach", "--wait", "db")
    # Verify database identity using values.
    _verify_database_identity(values)
    # Run print using “Applying pending migrations to the isolated Compose p3_dev database.…”.
    print("Applying pending migrations to the isolated Compose p3_dev database...")
    # Run host database step using values.
    _run_host_database_step(values, "-m", "alembic", "upgrade", "head")
    # Run print using “Checking Bob, John, and Michael synthetic demo accounts...”.
    print("Checking Bob, John, and Michael synthetic demo accounts...")
    # Run host database step.
    _run_host_database_step(
        # Use values in the operation started above.
        values,
        # Use “-m” in the operation started above.
        "-m",
        # Use “app.seed_demo_accounts” in the operation started above.
        "app.seed_demo_accounts",
        # Use “--target” in the operation started above.
        "--target",
        # Use “p3_dev” in the operation started above.
        "p3_dev",
        # Use “--compose” in the operation started above.
        "--compose",
    )
    # Update values to environ from os.
    os.environ.update(values)
    # Update a record with “DATABASE_HOST”, “DATABASE_PORT”, “POSTGRES_DB”, “POSTGRES_USER” and more fields to environ from os.
    os.environ.update(
        # Use a record with “DATABASE_HOST”, “DATABASE_PORT”, “POSTGRES_DB”, “POSTGRES_USER” and more fields in the operation started above.
        {
            # Put “127.0.0.1” in the “DATABASE_HOST” field.
            "DATABASE_HOST": "127.0.0.1",
            # Put database port as text in the “DATABASE_PORT” field.
            "DATABASE_PORT": str(DATABASE_PORT),
            # Put “p3_dev” in the “POSTGRES_DB” field.
            "POSTGRES_DB": "p3_dev",
            # Put “p3_dev” in the “POSTGRES_USER” field.
            "POSTGRES_USER": "p3_dev",
            # Put “false” in the “SESSION_COOKIE_SECURE” field.
            "SESSION_COOKIE_SECURE": "false",
            # Put backend as text plus pathsep from os plus “PYTHONPATH” in environ from os when the “PYTHONPATH” setting from the environment, otherwise empty text in the “PYTHONPATH” field.
            "PYTHONPATH": str(BACKEND)
            # Use pathsep from os plus “PYTHONPATH” in environ from os when the “PYTHONPATH” setting from the environment, otherwise empty text in the operation started above.
            + (os.pathsep + os.environ["PYTHONPATH"] if os.environ.get("PYTHONPATH") else ""),
        }
    )
    # Use configure system ca bundle from the project’s vscode runner file.
    from app.vscode_runner import _configure_system_ca_bundle

    # Run configure system ca bundle.
    _configure_system_ca_bundle()
    # Run print using “Starting FastAPI at http://127.0.0.1:8000/; press Stop in VS Code to…”.
    print("Starting FastAPI at http://127.0.0.1:8000/; press Stop in VS Code to finish.")
    # Make uvicorn available in this file.
    import uvicorn

    # Run.
    uvicorn.run(
        # Use “app.main:app” in the operation started above.
        "app.main:app",
        # Give this call “127.0.0.1” for host.
        host="127.0.0.1",
        # Give this call app port for port.
        port=APP_PORT,
        # Give this call “info” for log level.
        log_level="info",
        # Give this call no for access log.
        access_log=False,
    )


# Stop the Compose database without deleting its local data volume.
def stop() -> None:
    """Stop the Compose database without deleting its local data volume."""
    # Save load env as values.
    values = _load_env()
    # Open or temporarily use socket on socket as listener for the indented steps, then clean up on exit.
    with socket.socket() as listener:
        # Run settimeout using 0.5.
        listener.settimeout(0.5)
        # Continue here if connect ex using “127.0.0.1” and app port on listener equals 0.
        if listener.connect_ex(("127.0.0.1", APP_PORT)) == 0:
            # Stop this path by raising runtime error using “Stop the P3 FastAPI debug session before stopping its database.”.
            raise RuntimeError("Stop the P3 FastAPI debug session before stopping its database.")
    # Run compose using values.
    _compose(values, "stop", "db")
    # Run print using “Compose PostgreSQL stopped. Its local database volume was retained.”.
    print("Compose PostgreSQL stopped. Its local database volume was retained.")


# Work with main.
def main(argv: list[str] | None = None) -> int:
    # Save argument parser using description set to doc on argparse as parser.
    parser = argparse.ArgumentParser(description=__doc__)
    # Run add argument using “action”.
    parser.add_argument("action", choices=("start", "stop"))
    # Save parse args using argv on parser as args.
    args = parser.parse_args(argv)
    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Continue here if action from args equals “start”.
        if args.action == "start":
            # Run start.
            start()
        # Use this path when none of the preceding conditions matched.
        else:
            # Run stop.
            stop()
    # Use this recovery path if os error and runtime error and error from psycopg occurs.
    except (OSError, RuntimeError, psycopg.Error) as error:
        # Run print using text combining “P3 local Compose workflow stopped safely:” with error.
        print(f"P3 local Compose workflow stopped safely: {error}", file=sys.stderr)
        # Return 1 to the caller.
        return 1
    # Return 0 to the caller.
    return 0


# Continue here if name equals “__main__”.
if __name__ == "__main__":
    # Stop this path by raising system exit using main.
    raise SystemExit(main())
