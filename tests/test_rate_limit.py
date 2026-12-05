"""Verify assistant rate limits are shared per user and reset at the window boundary.

The test calls the application limiter with a synthetic identity and checks both
boolean decisions and persisted counters, including concurrent callers.
"""

from concurrent.futures import ThreadPoolExecutor
import time

import pytest

from app.rate_limit import MAX_ASSISTANT_TURNS_PER_WINDOW, allow_assistant_turn


pytestmark = pytest.mark.database


def test_assistant_rate_limit_is_shared_and_resets_after_window(make_user, db):
    user = make_user("employee")

    assert [allow_assistant_turn(user["user_id"]) for _ in range(7)] == [
        True, True, True, True, True, False, False
    ]
    counter = db["connection"].execute(
        "SELECT request_count FROM assistant_rate_limit_windows WHERE user_id = %s",
        (user["user_id"],),
    ).fetchone()["request_count"]
    assert counter == MAX_ASSISTANT_TURNS_PER_WINDOW + 1

    db["connection"].execute(
        "UPDATE assistant_rate_limit_windows SET window_started_at = now() - interval '61 seconds' WHERE user_id = %s",
        (user["user_id"],),
    )
    assert allow_assistant_turn(user["user_id"]) is True


def test_concurrent_assistant_requests_share_one_atomic_limit(make_user, db):
    user = make_user("employee")
    # Keep the whole concurrent batch inside one aligned database window. A
    # test that begins at the minute boundary could correctly straddle two
    # fixed windows and observe up to ten allowed calls.
    seconds_into_window = db["connection"].execute(
        "SELECT extract(epoch FROM (statement_timestamp() - date_bin(interval '60 seconds', statement_timestamp(), 'epoch'::timestamptz))) AS seconds"
    ).fetchone()["seconds"]
    remaining = 60 - float(seconds_into_window)
    if remaining < 20:
        time.sleep(remaining + 1)
    with ThreadPoolExecutor(max_workers=12) as pool:
        outcomes = list(pool.map(lambda _index: allow_assistant_turn(user["user_id"]), range(12)))

    assert sum(outcomes) == MAX_ASSISTANT_TURNS_PER_WINDOW
    assert db["connection"].execute(
        "SELECT request_count FROM assistant_rate_limit_windows WHERE user_id = %s",
        (user["user_id"],),
    ).fetchone()["request_count"] == MAX_ASSISTANT_TURNS_PER_WINDOW + 1
