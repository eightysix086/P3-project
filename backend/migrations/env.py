"""Alembic environment for the isolated local P3 database."""

import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool
from sqlalchemy.engine import URL

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)


def local_database_url() -> URL:
    """Build a connection URL and refuse non-local or non-P3 databases."""
    host = os.environ.get("DATABASE_HOST", "")
    database = os.environ.get("POSTGRES_DB", "")
    allowed_hosts = {"db", "localhost", "127.0.0.1", "::1"}
    allowed_databases = {"p3_dev", "p3_test"}

    if host not in allowed_hosts:
        raise RuntimeError(
            "Alembic is restricted to local P3 databases; "
            "DATABASE_HOST must be db, localhost, 127.0.0.1, or ::1."
        )
    if database not in allowed_databases:
        raise RuntimeError("Alembic is restricted to POSTGRES_DB=p3_dev or p3_test.")

    try:
        port = int(os.environ.get("DATABASE_PORT", "5432"))
    except ValueError as error:
        raise RuntimeError("DATABASE_PORT must be an integer.") from error

    try:
        return URL.create(
            drivername="postgresql+psycopg",
            username=os.environ["POSTGRES_USER"],
            password=os.environ["POSTGRES_PASSWORD"],
            host=host,
            port=port,
            database=database,
        )
    except KeyError as error:
        raise RuntimeError(f"Missing local database setting: {error.args[0]}") from error


def run_migrations_offline() -> None:
    """Generate SQL without opening a database connection."""
    # Configure Alembic with the validated local database settings before running migration work.
    context.configure(
        url=local_database_url(),
        target_metadata=None,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations against the explicitly configured local database."""
    # Configure Alembic with the validated local database settings before running migration work.
    connectable = engine_from_config(
        {"sqlalchemy.url": local_database_url().render_as_string(hide_password=False)},
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=None,
            compare_type=True,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
