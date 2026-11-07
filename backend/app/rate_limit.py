"""Atomic PostgreSQL-backed assistant rate limit shared across API workers."""

from __future__ import annotations

from uuid import UUID

from app.database import database_session


WINDOW_SECONDS = 60
MAX_ASSISTANT_TURNS_PER_WINDOW = 5


def allow_assistant_turn(user_id: UUID) -> bool:
    """Allow five turns in a shared fixed 60-second window per database user.

    A single atomic upsert serializes concurrent requests and works across API
    processes. The sixth request is retained as a saturated count for audit
    and later requests in the same window do not grow the counter.
    """
    with database_session() as connection:
        # Use the server-side database here so authorization and response data follow the persisted state.
        row = connection.execute(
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
            (user_id, MAX_ASSISTANT_TURNS_PER_WINDOW + 1),
        ).fetchone()
    return row["request_count"] <= MAX_ASSISTANT_TURNS_PER_WINDOW
