# A rate limit caps how many assistant turns an account can start in a short time. This module keeps the
# count in PostgreSQL so two server processes handling requests for the same account consult the same
# limit.

"""Atomic PostgreSQL-backed assistant rate limit shared across API workers."""

# Bring in annotations for allowing type descriptions to be resolved later.
from __future__ import annotations

# Bring in uuid for working with unique IDs.
from uuid import UUID

# Use database session from the project’s database file.
from app.database import database_session


# Use sixty-second counting windows for requests to the assistant. The database starts a new counter when
# requests reach a new window.
WINDOW_SECONDS = 60
# Let one authenticated account start at most five assistant turns during a single counting window.
MAX_ASSISTANT_TURNS_PER_WINDOW = 5


# Allow five turns in a shared fixed 60-second window per database user.
def allow_assistant_turn(user_id: UUID) -> bool:
    """Allow five turns in a shared fixed 60-second window per database user.

    A single atomic upsert serializes concurrent requests and works across API
    processes. The sixth request is retained as a saturated count for audit
    and later requests in the same window do not grow the counter.
    """
    # Open a transaction for the database steps indented below. Related changes are committed together when
    # the block finishes successfully, and an exception leaving the block rolls those changes back.
    with database_session() as connection:
        # Save one result row from the result of running a database insert involving assistant rate limit windows with user ID and max assistant turns per window plus 1 as row.
        row = connection.execute(
            # Add a row to the assistant_rate_limit_windows table. Apply the stated update if the insert
            # hits an existing key. Return fields from the affected row so the caller can tell whether a
            # change happened. The driver receives the values for the placeholders separately from the
            # query text.
            """INSERT INTO assistant_rate_limit_windows (
                       user_id, window_started_at, request_count
                   ) VALUES (
                       %s,
                       date_bin(interval '60 seconds', statement_timestamp(), 'epoch'::timestamptz),
                       1
                   )
                   ON CONFLICT (user_id) DO UPDATE SET
                       request_count = CASE
                           WHEN assistant_rate_limit_windows.window_started_at = EXCLUDED.window_started_at
                           THEN LEAST(assistant_rate_limit_windows.request_count + 1, %s)
                           ELSE 1
                       END,
                       window_started_at = EXCLUDED.window_started_at
                   RETURNING request_count""",
            # Use user ID and max assistant turns per window plus 1 in the operation started above.
            (user_id, MAX_ASSISTANT_TURNS_PER_WINDOW + 1),
        ).fetchone()
    # After PostgreSQL updates the counter, allow the turn only if this request’s new count is at or below
    # the permitted total.
    return row["request_count"] <= MAX_ASSISTANT_TURNS_PER_WINDOW
