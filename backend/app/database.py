"""Minimal PostgreSQL connectivity check for local foundation setup."""

import os

import psycopg


def database_is_ready() -> bool:
    """Return whether PostgreSQL accepts a simple connection and query."""
    try:
        with psycopg.connect(
            host=os.environ["DATABASE_HOST"],
            port=int(os.environ.get("DATABASE_PORT", "5432")),
            dbname=os.environ["POSTGRES_DB"],
            user=os.environ["POSTGRES_USER"],
            password=os.environ["POSTGRES_PASSWORD"],
            connect_timeout=3,
        ) as connection:
            return connection.execute("SELECT 1").fetchone() == (1,)
    except (KeyError, ValueError, psycopg.Error):
        return False
