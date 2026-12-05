"""Verify Google OAuth callback protections without contacting Google."""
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
    assert response.headers["location"] == "/?google=error&reason=invalid_or_expired_state#calendar"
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
    assert response.headers["location"] == "/?google=error&reason=invalid_or_expired_state#calendar"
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
    assert response.headers["location"] == "/?google=error&reason=invalid_or_expired_state#calendar"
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
    assert replay.headers["location"] == "/?google=error&reason=invalid_callback#calendar"
    exchange_code.assert_not_called()
    fetch_user_info.assert_not_called()


def test_oauth_callback_saves_tokens_from_mocked_google_responses(
    client, make_user, monkeypatch
):
    user = make_user("employee")
    login(client, user)
    monkeypatch.setattr(google, "_oauth_settings", lambda: ("test-client", "test-secret"))
    token_response = {
        "access_token": "mock-access-token",
        "refresh_token": "mock-refresh-token",
        "expires_in": 3600,
        "scope": " ".join(google.OAUTH_SCOPES),
    }
    user_info = {"sub": "mock-google-subject", "email": "mock@example.test"}
    exchange_code = Mock(return_value=token_response)
    fetch_user_info = Mock(return_value=user_info)
    monkeypatch.setattr(google, "_form_post", exchange_code)
    monkeypatch.setattr(google, "_google_json", fetch_user_info)

    start = client.get("/google/oauth/start", follow_redirects=False)
    state = parse_qs(urlsplit(start.headers["location"]).query)["state"][0]
    response = client.get(
        "/google/oauth/callback",
        params={"code": "mock-authorization-code", "state": state},
        follow_redirects=False,
    )

    assert response.status_code == 303
    assert response.headers["location"] == "/?google=connected#calendar"
    exchange_code.assert_called_once_with(
        google.TOKEN_ENDPOINT,
        {
            "code": "mock-authorization-code",
            "client_id": "test-client",
            "client_secret": "test-secret",
            "redirect_uri": google.REDIRECT_URI,
            "grant_type": "authorization_code",
        },
    )
    fetch_user_info.assert_called_once_with(
        google.USERINFO_ENDPOINT, "mock-access-token"
    )

    connection = google._connection(user["user_id"])
    assert connection is not None
    assert connection["google_subject"] == "mock-google-subject"
    assert connection["google_email"] == "mock@example.test"
    assert b"mock-access-token" not in connection["token_ciphertext"]
    assert b"mock-refresh-token" not in connection["token_ciphertext"]
    saved_tokens = google._decrypt_tokens(user["user_id"], connection["token_ciphertext"])
    assert saved_tokens["access_token"] == "mock-access-token"
    assert saved_tokens["refresh_token"] == "mock-refresh-token"
    assert saved_tokens["expires_in"] == 3600
