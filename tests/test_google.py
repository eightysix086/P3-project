"""Verify Google OAuth callback protections without contacting Google."""
"""
Google OAuth Security Tests
What they are

Added two automated tests for the Google OAuth callback flow:

OAuth State Mismatch Test

Sends a callback with an intentionally incorrect state value.
Verifies the request is rejected before any Google interaction occurs.

OAuth State Replay Test

Uses a valid OAuth state once, then attempts to reuse it.
Verifies the state is single-use and that replayed callbacks are rejected.
"""
"""Verify Google OAuth callback state protections without contacting Google."""
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlsplit
from unittest.mock import Mock

import pytest

from app.auth import get_current_user
from app import google
from tests.helpers import login


pytestmark = pytest.mark.database


def test_oauth_callback_rejects_mismatched_state_without_google_requests(
    client, make_user, monkeypatch
):
    user = make_user("employee")
    login(client, user)
    monkeypatch.setattr(google, "_oauth_settings", lambda: ("test-client", "test-secret"))
    exchange_code = Mock()
    fetch_user_info = Mock()
    monkeypatch.setattr(google, "_form_post", exchange_code)
    monkeypatch.setattr(google, "_google_json", fetch_user_info)

    start = client.get("/google/oauth/start", follow_redirects=False)
    expected_state = parse_qs(urlsplit(start.headers["location"]).query)["state"][0]
    response = client.get(
        "/google/oauth/callback",
        params={"code": "authorization-code", "state": f"{expected_state}-mismatch"},
        follow_redirects=False,
    )

    assert response.status_code == 303
    assert response.headers["location"] == "/?google=error#calendar"
    exchange_code.assert_not_called()
    fetch_user_info.assert_not_called()


def test_oauth_callback_rejects_expired_state_without_google_requests(
    client, make_user, monkeypatch
):
    user = make_user("employee")
    login(client, user)
    monkeypatch.setattr(google, "_oauth_settings", lambda: ("test-client", "test-secret"))
    exchange_code = Mock()
    fetch_user_info = Mock()
    monkeypatch.setattr(google, "_form_post", exchange_code)
    monkeypatch.setattr(google, "_google_json", fetch_user_info)

    start = client.get("/google/oauth/start", follow_redirects=False)
    state = parse_qs(urlsplit(start.headers["location"]).query)["state"][0]
    expired_now = datetime.now(timezone.utc) + timedelta(seconds=601)
    monkeypatch.setattr(google, "datetime", Mock(now=Mock(return_value=expired_now)))
    response = client.get(
        "/google/oauth/callback",
        params={"code": "authorization-code", "state": state},
        follow_redirects=False,
    )

    assert response.status_code == 303
    assert response.headers["location"] == "/?google=error#calendar"
    exchange_code.assert_not_called()
    fetch_user_info.assert_not_called()


def test_oauth_callback_rejects_state_from_another_user_without_google_requests(
    client, make_user, monkeypatch
):
    user = make_user("employee")
    other_user = make_user("employee")
    login(client, user)
    monkeypatch.setattr(google, "_oauth_settings", lambda: ("test-client", "test-secret"))
    exchange_code = Mock()
    fetch_user_info = Mock()
    monkeypatch.setattr(google, "_form_post", exchange_code)
    monkeypatch.setattr(google, "_google_json", fetch_user_info)

    start = client.get("/google/oauth/start", follow_redirects=False)
    state = parse_qs(urlsplit(start.headers["location"]).query)["state"][0]
    monkeypatch.setitem(
        client.app.dependency_overrides,
        get_current_user,
        lambda: {"user_id_value": other_user["user_id"]},
    )
    response = client.get(
        "/google/oauth/callback",
        params={"code": "authorization-code", "state": state},
        follow_redirects=False,
    )

    assert response.status_code == 303
    assert response.headers["location"] == "/?google=error#calendar"
    exchange_code.assert_not_called()
    fetch_user_info.assert_not_called()


def test_oauth_callback_rejects_replayed_state_without_google_requests(
    client, make_user, monkeypatch
):
    user = make_user("employee")
    login(client, user)
    monkeypatch.setattr(google, "_oauth_settings", lambda: ("test-client", "test-secret"))
    exchange_code = Mock()
    fetch_user_info = Mock()
    monkeypatch.setattr(google, "_form_post", exchange_code)
    monkeypatch.setattr(google, "_google_json", fetch_user_info)

    start = client.get("/google/oauth/start", follow_redirects=False)
    state = parse_qs(urlsplit(start.headers["location"]).query)["state"][0]
    first = client.get(
        "/google/oauth/callback",
        params={"state": state, "error": "access_denied"},
        follow_redirects=False,
    )
    replay = client.get(
        "/google/oauth/callback",
        params={"state": state, "code": "authorization-code"},
        follow_redirects=False,
    )

    assert first.headers["location"] == "/?google=cancelled#calendar"
    assert replay.headers["location"] == "/?google=error#calendar"
    exchange_code.assert_not_called()
    fetch_user_info.assert_not_called()

"""
Before
The application already contained both protections, but there were no dedicated automated tests proving they worked correctly.

After
The new tests verify that:
- Invalid OAuth state values are rejected.
- Previously used OAuth state values cannot be reused.
- Users are redirected to the correct error flows.
- No authorization-code exchange occurs.
- No Google user-information requests are performed.

Why it matters
The OAuth state parameter protects against forged, manipulated, and replayed OAuth callback requests. 
These tests provide automated verification that the callback flow correctly enforces those protections.
"""