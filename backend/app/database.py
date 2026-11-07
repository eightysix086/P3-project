"""PostgreSQL access for the local P3 application."""

import os
from contextlib import contextmanager
from typing import Iterator

import psycopg
from fastapi import HTTPException
from psycopg.rows import dict_row


ALLOWED_DATABASE_HOSTS = {"db", "localhost", "127.0.0.1", "::1"}
ALLOWED_DATABASE_NAMES = {"p3_dev", "p3_test"}


def connect_local_database() -> psycopg.Connection:
    """Open only a configured local P3 development or test database."""
    host = os.environ.get("DATABASE_HOST", "")
    database = os.environ.get("POSTGRES_DB", "")
    if host not in ALLOWED_DATABASE_HOSTS:
        raise RuntimeError("Database access is restricted to local hosts.")
    if database not in ALLOWED_DATABASE_NAMES:
        raise RuntimeError("Database access is restricted to p3_dev or p3_test.")

    try:
        port = int(os.environ.get("DATABASE_PORT", "5432"))
    except ValueError as error:
        raise RuntimeError("DATABASE_PORT must be an integer.") from error
    if not 1 <= port <= 65535:
        raise RuntimeError("DATABASE_PORT is outside the valid range.")

    try:
        return psycopg.connect(
            host=host,
            port=port,
            dbname=database,
            user=os.environ["POSTGRES_USER"],
            password=os.environ["POSTGRES_PASSWORD"],
            connect_timeout=3,
            row_factory=dict_row,
        )
    except KeyError as error:
        raise RuntimeError("A local database setting is missing.") from error


@contextmanager
def database_session() -> Iterator[psycopg.Connection]:
    """Yield a short transaction and map database failures to a safe response."""
    try:
        with connect_local_database() as connection:
            yield connection
    except (KeyError, ValueError, RuntimeError, psycopg.Error) as error:
        raise HTTPException(
            status_code=503,
            detail="Database unavailable.",
        ) from error


def database_is_ready() -> bool:
    """Return whether PostgreSQL accepts a simple connection and query."""
    try:
        with connect_local_database() as connection:
            # Use the server-side database here so authorization and response data follow the persisted state.
            return connection.execute("SELECT 1 AS ready").fetchone()["ready"] == 1
    except (KeyError, ValueError, RuntimeError, psycopg.Error):
        return False
