"""Alembic environment for the isolated local P3 database."""

# Bring in os for reading operating-system settings.
import os
# Bring in file config for recording what the server does.
from logging.config import fileConfig

# Bring in context for changing the database structure in order.
from alembic import context
# Make engine from config, pool available in this file.
from sqlalchemy import engine_from_config, pool
# Make URL available in this file.
from sqlalchemy.engine import URL

# Save config from context as config.
config = context.config

# Continue here if config file name from config is different from no value.
if config.config_file_name is not None:
    # Run file config using config file name from config.
    fileConfig(config.config_file_name)


# Build a connection URL and refuse non-local or non-P3 databases.
def local_database_url() -> URL:
    """Build a connection URL and refuse non-local or non-P3 databases."""
    # Save the “DATABASE_HOST” setting from the environment, using empty text when it is missing as host.
    host = os.environ.get("DATABASE_HOST", "")
    # Save the “POSTGRES_DB” setting from the environment, using empty text when it is missing as database.
    database = os.environ.get("POSTGRES_DB", "")
    # Save a set of 4 items as allowed hosts.
    allowed_hosts = {"db", "localhost", "127.0.0.1", "::1"}
    # Save “p3_dev” and “p3_test” as allowed databases.
    allowed_databases = {"p3_dev", "p3_test"}

    # Continue here if host is missing from allowed hosts.
    if host not in allowed_hosts:
        # Stop this path by raising runtime error using “Alembic is restricted to local P3 databases; DATABASE_HOST must be d…”.
        raise RuntimeError(
            # Use “Alembic is restricted to local P3 databases; DATABASE_HOST must be d…” in the operation started above.
            "Alembic is restricted to local P3 databases; "
            "DATABASE_HOST must be db, localhost, 127.0.0.1, or ::1."
        )
    # Continue here if database is missing from allowed databases.
    if database not in allowed_databases:
        # Stop this path by raising runtime error using “Alembic is restricted to POSTGRES_DB=p3_dev or p3_test.”.
        raise RuntimeError("Alembic is restricted to POSTGRES_DB=p3_dev or p3_test.")

    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Save the “DATABASE_PORT” setting from the environment, using “5432” when it is missing as a whole number as port.
        port = int(os.environ.get("DATABASE_PORT", "5432"))
    # Use this recovery path if value error occurs.
    except ValueError as error:
        # Stop this path by raising runtime error using “DATABASE_PORT must be an integer.”.
        raise RuntimeError("DATABASE_PORT must be an integer.") from error

    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Return create on URL to the caller.
        return URL.create(
            # Give this call “postgresql+psycopg” for drivername.
            drivername="postgresql+psycopg",
            # Give this call “POSTGRES_USER” in environ from os for username.
            username=os.environ["POSTGRES_USER"],
            # Give this call “POSTGRES_PASSWORD” in environ from os for password.
            password=os.environ["POSTGRES_PASSWORD"],
            # Give this call host for host.
            host=host,
            # Give this call port for port.
            port=port,
            # Give this call database for database.
            database=database,
        )
    # Use this recovery path if key error occurs.
    except KeyError as error:
        # Stop this path by raising runtime error using text combining “Missing local database setting:” with item at position 0 in args from error (counting from zero).
        raise RuntimeError(f"Missing local database setting: {error.args[0]}") from error


# Generate SQL without opening a database connection.
def run_migrations_offline() -> None:
    """Generate SQL without opening a database connection."""
    # Run configure.
    context.configure(
        # Give this call local database URL for URL.
        url=local_database_url(),
        # Give this call no value for target metadata.
        target_metadata=None,
        # Give this call yes for literal binds.
        literal_binds=True,
        # Give this call a record with “paramstyle” for dialect opts.
        dialect_opts={"paramstyle": "named"},
        # Give this call yes for compare type.
        compare_type=True,
    )

    # Open or temporarily use begin transaction on context for the indented steps, then clean up on exit.
    with context.begin_transaction():
        # Run migrations.
        context.run_migrations()


# Run migrations against the explicitly configured local database.
def run_migrations_online() -> None:
    """Run migrations against the explicitly configured local database."""
    # Save engine from config using a record with “sqlalchemy.url” as connectable.
    connectable = engine_from_config(
        # Give this call no for hide password.
        {"sqlalchemy.url": local_database_url().render_as_string(hide_password=False)},
        # Give this call “sqlalchemy.” for prefix.
        prefix="sqlalchemy.",
        # Give this call null pool from pool for poolclass.
        poolclass=pool.NullPool,
    )

    # Open or temporarily use connect on connectable as connection for the indented steps, then clean up on exit.
    with connectable.connect() as connection:
        # Run configure.
        context.configure(
            # Give this call connection for connection.
            connection=connection,
            # Give this call no value for target metadata.
            target_metadata=None,
            # Give this call yes for compare type.
            compare_type=True,
        )

        # Open or temporarily use begin transaction on context for the indented steps, then clean up on exit.
        with context.begin_transaction():
            # Run migrations.
            context.run_migrations()


# Continue here if is offline mode on context.
if context.is_offline_mode():
    # Run migrations offline.
    run_migrations_offline()
# Use this path when none of the preceding conditions matched.
else:
    # Run migrations online.
    run_migrations_online()
