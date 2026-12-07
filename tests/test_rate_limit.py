# These cases exercise the database-backed assistant limit. Several requests share one counter and later
# requests can be rejected once the account reaches its limit.

"""Verify assistant rate limits are shared per user and reset at the window boundary.

The test calls the application limiter with a synthetic identity and checks both
boolean decisions and persisted counters, including concurrent callers.
"""

# Make thread pool executor available in this file.
from concurrent.futures import ThreadPoolExecutor
# Make time available in this file.
import time

# Bring in pytest for running automated checks.
import pytest

# Use max assistant turns per window, allow assistant turn from the project’s rate limit file.
from app.rate_limit import MAX_ASSISTANT_TURNS_PER_WINDOW, allow_assistant_turn


# Save database from mark from pytest as pytestmark.
pytestmark = pytest.mark.database


# Check that assistant rate limit is shared and resets after window.
def test_assistant_rate_limit_is_shared_and_resets_after_window(make_user, db):
    # Save make user using “employee” as user.
    user = make_user("employee")

    # Fail this check unless allow assistant turn using “user_id” in user for each the unused value in range using 7 equals a list of 7 items.
    assert [allow_assistant_turn(user["user_id"]) for _ in range(7)] == [
        # Use yes in the operation started above.
        True, True, True, True, True, False, False
    ]
    # Save “request_count” in one result row from the result of running “SELECT request_count FROM assistant_rate_limit_windows WHERE user_id…” with “user_id” in user as counter.
    counter = db["connection"].execute(
        # Read matching data from the assistant_rate_limit_windows table. The WHERE conditions decide which
        # rows qualify. The driver receives the values for the placeholders separately from the query text.
        "SELECT request_count FROM assistant_rate_limit_windows WHERE user_id = %s",
        # Use “user_id” in user in the operation started above.
        (user["user_id"],),
    # Use “request_count” in the operation started above.
    ).fetchone()["request_count"]
    # Fail this check unless counter equals max assistant turns per window plus 1.
    assert counter == MAX_ASSISTANT_TURNS_PER_WINDOW + 1

    # Run “UPDATE assistant_rate_limit_windows SET window_started_at = now() - …”.
    db["connection"].execute(
        # Change the matching records in the assistant_rate_limit_windows table. The WHERE conditions
        # decide which rows qualify. The driver receives the values for the placeholders separately from
        # the query text.
        "UPDATE assistant_rate_limit_windows SET window_started_at = now() - interval '61 seconds' WHERE user_id = %s",
        # Use “user_id” in user in the operation started above.
        (user["user_id"],),
    )
    # Fail this check unless allow assistant turn using “user_id” in user is yes.
    assert allow_assistant_turn(user["user_id"]) is True


# Check that concurrent assistant requests share one atomic limit.
def test_concurrent_assistant_requests_share_one_atomic_limit(make_user, db):
    # Save make user using “employee” as user.
    user = make_user("employee")
    # Save “seconds” in one result row from the result of running “SELECT extract(epoch FROM (statement_timestamp() - date_bin(interval…” as seconds into window.
    seconds_into_window = db["connection"].execute(
        # Read matching data from the database.
        "SELECT extract(epoch FROM (statement_timestamp() - date_bin(interval '60 seconds', statement_timestamp(), 'epoch'::timestamptz))) AS seconds"
    # Use “seconds” in the operation started above.
    ).fetchone()["seconds"]
    # Save 60 minus seconds into window as a number as remaining.
    remaining = 60 - float(seconds_into_window)
    # Continue here if remaining is less than 20.
    if remaining < 20:
        # Run sleep using remaining plus 1.
        time.sleep(remaining + 1)
    # Open or temporarily use thread pool executor using max workers set to 12 as pool for the indented steps, then clean up on exit.
    with ThreadPoolExecutor(max_workers=12) as pool:
        # Save a list made from map using a short operation that gives allow assistant turn using “user_id” in user, range using 12 on pool as outcomes.
        outcomes = list(pool.map(lambda _index: allow_assistant_turn(user["user_id"]), range(12)))

    # Fail this check unless sum using outcomes equals max assistant turns per window.
    assert sum(outcomes) == MAX_ASSISTANT_TURNS_PER_WINDOW
    # Fail this check unless “request_count” in one result row from the result of running “SELECT request_count FROM assistant_rate_limit_windows WHERE user_id…” with “user_id” in user equals max assistant turns per window plus 1.
    assert db["connection"].execute(
        # Read matching data from the assistant_rate_limit_windows table. The WHERE conditions decide which
        # rows qualify. The driver receives the values for the placeholders separately from the query text.
        "SELECT request_count FROM assistant_rate_limit_windows WHERE user_id = %s",
        # Use “user_id” in user in the operation started above.
        (user["user_id"],),
    # Use max assistant turns per window plus 1 in the operation started above.
    ).fetchone()["request_count"] == MAX_ASSISTANT_TURNS_PER_WINDOW + 1
