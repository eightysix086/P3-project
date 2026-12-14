# These cases replace parts of the Google interaction with controlled responses. This lets the tests check
# binding, permissions or failures in P3 without requiring someone to complete Google’s live consent flow.

"""Verify Google OAuth callback protections without contacting Google."""
# Bring in datetime, timedelta, timezone for working with dates and times.
from datetime import datetime, timedelta, timezone
# Bring in parse qs, urlsplit for working with web addresses or requests.
from urllib.parse import parse_qs, urlsplit
# Make mock available in this file.
from unittest.mock import Mock

# Bring in pytest for running automated checks.
import pytest

# Use get current user from the project’s auth file.
from app.auth import get_current_user
# Make Google available in this file.
from app import google
# Make login available in this file.
from tests.helpers import login


# Save database from mark from pytest as pytestmark.
pytestmark = pytest.mark.database


# Check that OAuth callback rejects mismatched state without Google requests.
def test_oauth_callback_rejects_mismatched_state_without_google_requests(
    # Accept client.
    client, make_user, monkeypatch
):
    # Save make user using “employee” as user.
    user = make_user("employee")
    # Run login using client.
    login(client, user)
    # Run setattr using Google.
    monkeypatch.setattr(google, "_oauth_settings", lambda: ("test-client", "test-secret"))
    # Save mock as exchange code.
    exchange_code = Mock()
    # Save mock as fetch user info.
    fetch_user_info = Mock()
    # Run setattr using Google.
    monkeypatch.setattr(google, "_form_post", exchange_code)
    # Run setattr using Google.
    monkeypatch.setattr(google, "_google_json", fetch_user_info)

    # Save a GET request from client to “/google/oauth/start” as start.
    start = client.get("/google/oauth/start", follow_redirects=False)
    # Save item at position 0 in “state” in parse qs using query from urlsplit using “location” in headers from start (counting from zero) as expected state.
    expected_state = parse_qs(urlsplit(start.headers["location"]).query)["state"][0]
    # Save a GET request from client to “/google/oauth/callback” as response.
    response = client.get(
        # Use “/google/oauth/callback” in the operation started above.
        "/google/oauth/callback",
        # Give this call a record with “code”, “state” for params.
        params={"code": "authorization-code", "state": f"{expected_state}-mismatch"},
        # Give this call no for follow redirects.
        follow_redirects=False,
    )

    # Fail this check unless status code from response equals 303.
    assert response.status_code == 303
    # Fail this check unless “location” in headers from response equals “/?google=error&reason=invalid_or_expired_state#calendar”.
    assert response.headers["location"] == "/?google=error&reason=invalid_or_expired_state#calendar"
    # Check assert not called on exchange code.
    exchange_code.assert_not_called()
    # Check assert not called on fetch user info.
    fetch_user_info.assert_not_called()


# Check that OAuth callback rejects expired state without Google requests.
def test_oauth_callback_rejects_expired_state_without_google_requests(
    # Accept client.
    client, make_user, monkeypatch
):
    # Save make user using “employee” as user.
    user = make_user("employee")
    # Run login using client.
    login(client, user)
    # Run setattr using Google.
    monkeypatch.setattr(google, "_oauth_settings", lambda: ("test-client", "test-secret"))
    # Save mock as exchange code.
    exchange_code = Mock()
    # Save mock as fetch user info.
    fetch_user_info = Mock()
    # Run setattr using Google.
    monkeypatch.setattr(google, "_form_post", exchange_code)
    # Run setattr using Google.
    monkeypatch.setattr(google, "_google_json", fetch_user_info)

    # Save a GET request from client to “/google/oauth/start” as start.
    start = client.get("/google/oauth/start", follow_redirects=False)
    # Save item at position 0 in “state” in parse qs using query from urlsplit using “location” in headers from start (counting from zero) as state.
    state = parse_qs(urlsplit(start.headers["location"]).query)["state"][0]
    # Save now using utc from timezone on datetime plus timedelta using seconds set to 601 as expired now.
    expired_now = datetime.now(timezone.utc) + timedelta(seconds=601)
    # Run setattr using Google.
    monkeypatch.setattr(google, "datetime", Mock(now=Mock(return_value=expired_now)))
    # Save a GET request from client to “/google/oauth/callback” as response.
    response = client.get(
        # Use “/google/oauth/callback” in the operation started above.
        "/google/oauth/callback",
        # Give this call a record with “code”, “state” for params.
        params={"code": "authorization-code", "state": state},
        # Give this call no for follow redirects.
        follow_redirects=False,
    )

    # Fail this check unless status code from response equals 303.
    assert response.status_code == 303
    # Fail this check unless “location” in headers from response equals “/?google=error&reason=invalid_or_expired_state#calendar”.
    assert response.headers["location"] == "/?google=error&reason=invalid_or_expired_state#calendar"
    # Check assert not called on exchange code.
    exchange_code.assert_not_called()
    # Check assert not called on fetch user info.
    fetch_user_info.assert_not_called()


# Check that OAuth callback rejects state from another user without Google requests.
def test_oauth_callback_rejects_state_from_another_user_without_google_requests(
    # Accept client.
    client, make_user, monkeypatch
):
    # Save make user using “employee” as user.
    user = make_user("employee")
    # Save make user using “employee” as other user.
    other_user = make_user("employee")
    # Run login using client.
    login(client, user)
    # Run setattr using Google.
    monkeypatch.setattr(google, "_oauth_settings", lambda: ("test-client", "test-secret"))
    # Save mock as exchange code.
    exchange_code = Mock()
    # Save mock as fetch user info.
    fetch_user_info = Mock()
    # Run setattr using Google.
    monkeypatch.setattr(google, "_form_post", exchange_code)
    # Run setattr using Google.
    monkeypatch.setattr(google, "_google_json", fetch_user_info)

    # Save a GET request from client to “/google/oauth/start” as start.
    start = client.get("/google/oauth/start", follow_redirects=False)
    # Save item at position 0 in “state” in parse qs using query from urlsplit using “location” in headers from start (counting from zero) as state.
    state = parse_qs(urlsplit(start.headers["location"]).query)["state"][0]
    # Run setitem.
    monkeypatch.setitem(
        # Use dependency overrides from app from client in the operation started above.
        client.app.dependency_overrides,
        # Use get current user in the operation started above.
        get_current_user,
        # Use a short operation that gives a record with “user_id_value” in the operation started above.
        lambda: {"user_id_value": other_user["user_id"]},
    )
    # Save a GET request from client to “/google/oauth/callback” as response.
    response = client.get(
        # Use “/google/oauth/callback” in the operation started above.
        "/google/oauth/callback",
        # Give this call a record with “code”, “state” for params.
        params={"code": "authorization-code", "state": state},
        # Give this call no for follow redirects.
        follow_redirects=False,
    )

    # Fail this check unless status code from response equals 303.
    assert response.status_code == 303
    # Fail this check unless “location” in headers from response equals “/?google=error&reason=invalid_or_expired_state#calendar”.
    assert response.headers["location"] == "/?google=error&reason=invalid_or_expired_state#calendar"
    # Check assert not called on exchange code.
    exchange_code.assert_not_called()
    # Check assert not called on fetch user info.
    fetch_user_info.assert_not_called()


# Check that OAuth callback rejects replayed state without Google requests.
def test_oauth_callback_rejects_replayed_state_without_google_requests(
    # Accept client.
    client, make_user, monkeypatch
):
    # Save make user using “employee” as user.
    user = make_user("employee")
    # Run login using client.
    login(client, user)
    # Run setattr using Google.
    monkeypatch.setattr(google, "_oauth_settings", lambda: ("test-client", "test-secret"))
    # Save mock as exchange code.
    exchange_code = Mock()
    # Save mock as fetch user info.
    fetch_user_info = Mock()
    # Run setattr using Google.
    monkeypatch.setattr(google, "_form_post", exchange_code)
    # Run setattr using Google.
    monkeypatch.setattr(google, "_google_json", fetch_user_info)

    # Save a GET request from client to “/google/oauth/start” as start.
    start = client.get("/google/oauth/start", follow_redirects=False)
    # Save item at position 0 in “state” in parse qs using query from urlsplit using “location” in headers from start (counting from zero) as state.
    state = parse_qs(urlsplit(start.headers["location"]).query)["state"][0]
    # Save a GET request from client to “/google/oauth/callback” as first.
    first = client.get(
        # Use “/google/oauth/callback” in the operation started above.
        "/google/oauth/callback",
        # Give this call a record with “state”, “error” for params.
        params={"state": state, "error": "access_denied"},
        # Give this call no for follow redirects.
        follow_redirects=False,
    )
    # Save a GET request from client to “/google/oauth/callback” as replay.
    replay = client.get(
        # Use “/google/oauth/callback” in the operation started above.
        "/google/oauth/callback",
        # Give this call a record with “state”, “code” for params.
        params={"state": state, "code": "authorization-code"},
        # Give this call no for follow redirects.
        follow_redirects=False,
    )

    # Fail this check unless “location” in headers from first equals “/?google=cancelled#calendar”.
    assert first.headers["location"] == "/?google=cancelled#calendar"
    # Fail this check unless “location” in headers from replay equals “/?google=error&reason=invalid_callback#calendar”.
    assert replay.headers["location"] == "/?google=error&reason=invalid_callback#calendar"
    # Check assert not called on exchange code.
    exchange_code.assert_not_called()
    # Check assert not called on fetch user info.
    fetch_user_info.assert_not_called()


# Check that OAuth callback saves tokens from mocked Google responses.
def test_oauth_callback_saves_tokens_from_mocked_google_responses(
    # Accept client.
    client, make_user, monkeypatch
):
    # Save make user using “employee” as user.
    user = make_user("employee")
    # Run login using client.
    login(client, user)
    # Run setattr using Google.
    monkeypatch.setattr(google, "_oauth_settings", lambda: ("test-client", "test-secret"))
    # Save a record with “access_token”, “refresh_token”, “expires_in”, “scope” as token response.
    token_response = {
        # Put “mock-access-token” in the “access_token” field.
        "access_token": "mock-access-token",
        # Put “mock-refresh-token” in the “refresh_token” field.
        "refresh_token": "mock-refresh-token",
        # Put 3600 in the “expires_in” field.
        "expires_in": 3600,
        # Put join using OAuth scopes from Google on “” in the “scope” field.
        "scope": " ".join(google.OAUTH_SCOPES),
    }
    # Save a record with “sub”, “email” as user info.
    user_info = {"sub": "mock-google-subject", "email": "mock@example.test"}
    # Save mock using return value set to token response as exchange code.
    exchange_code = Mock(return_value=token_response)
    # Save mock using return value set to user info as fetch user info.
    fetch_user_info = Mock(return_value=user_info)
    # Run setattr using Google.
    monkeypatch.setattr(google, "_form_post", exchange_code)
    # Run setattr using Google.
    monkeypatch.setattr(google, "_google_json", fetch_user_info)

    # Save a GET request from client to “/google/oauth/start” as start.
    start = client.get("/google/oauth/start", follow_redirects=False)
    # Save item at position 0 in “state” in parse qs using query from urlsplit using “location” in headers from start (counting from zero) as state.
    state = parse_qs(urlsplit(start.headers["location"]).query)["state"][0]
    # Save a GET request from client to “/google/oauth/callback” as response.
    response = client.get(
        # Use “/google/oauth/callback” in the operation started above.
        "/google/oauth/callback",
        # Give this call a record with “code”, “state” for params.
        params={"code": "mock-authorization-code", "state": state},
        # Give this call no for follow redirects.
        follow_redirects=False,
    )

    # Fail this check unless status code from response equals 303.
    assert response.status_code == 303
    # Fail this check unless “location” in headers from response equals “/?google=connected#calendar”.
    assert response.headers["location"] == "/?google=connected#calendar"
    # Check assert called once with using token endpoint from Google, a record with “code”, “client_id”, “client_secret”, “redirect_uri” and more fields on exchange code.
    exchange_code.assert_called_once_with(
        # Use token endpoint from Google in the operation started above.
        google.TOKEN_ENDPOINT,
        # Use a record with “code”, “client_id”, “client_secret”, “redirect_uri” and more fields in the operation started above.
        {
            # Put “mock-authorization-code” in the “code” field.
            "code": "mock-authorization-code",
            # Put “test-client” in the “client_id” field.
            "client_id": "test-client",
            # Put “test-secret” in the “client_secret” field.
            "client_secret": "test-secret",
            # Put redirect uri from Google in the “redirect_uri” field.
            "redirect_uri": google.REDIRECT_URI,
            # Put “authorization_code” in the “grant_type” field.
            "grant_type": "authorization_code",
        },
    )
    # Check assert called once with using userinfo endpoint from Google, “mock-access-token” on fetch user info.
    fetch_user_info.assert_called_once_with(
        # Use userinfo endpoint from Google in the operation started above.
        google.USERINFO_ENDPOINT, "mock-access-token"
    )

    # Save connection using “user_id” in user on Google as connection.
    connection = google._connection(user["user_id"])
    # Fail this check unless connection is different from no value.
    assert connection is not None
    # Fail this check unless “google_subject” in connection equals “mock-google-subject”.
    assert connection["google_subject"] == "mock-google-subject"
    # Fail this check unless “google_email” in connection equals “mock@example.test”.
    assert connection["google_email"] == "mock@example.test"
    # Fail this check unless b'mock-access-token' is missing from “token_ciphertext” in connection.
    assert b"mock-access-token" not in connection["token_ciphertext"]
    # Fail this check unless b'mock-refresh-token' is missing from “token_ciphertext” in connection.
    assert b"mock-refresh-token" not in connection["token_ciphertext"]
    # Save decrypt tokens using “user_id” in user, “token_ciphertext” in connection on Google as saved tokens.
    saved_tokens = google._decrypt_tokens(user["user_id"], connection["token_ciphertext"])
    # Fail this check unless “access_token” in saved tokens equals “mock-access-token”.
    assert saved_tokens["access_token"] == "mock-access-token"
    # Fail this check unless “refresh_token” in saved tokens equals “mock-refresh-token”.
    assert saved_tokens["refresh_token"] == "mock-refresh-token"
    # Fail this check unless “expires_in” in saved tokens equals 3600.
    assert saved_tokens["expires_in"] == 3600


# Work with complete callback.
def _complete_callback(client):
    # Save a GET request from client to “/google/oauth/start” as start.
    start = client.get("/google/oauth/start", follow_redirects=False)
    # Fail this check unless status code from start equals 303.
    assert start.status_code == 303
    # Save item at position 0 in “state” in parse qs using query from urlsplit using “location” in headers from start (counting from zero) as state.
    state = parse_qs(urlsplit(start.headers["location"]).query)["state"][0]
    # Return a GET request from client to “/google/oauth/callback” to the caller.
    return client.get(
        # Use “/google/oauth/callback” in the operation started above.
        "/google/oauth/callback",
        # Give this call a record with “code”, “state” for params.
        params={"code": "synthetic-callback-code", "state": state},
        # Give this call no for follow redirects.
        follow_redirects=False,
    )


# Work with grant.
def _grant(access_token, *, refresh_token=None, expires_in=3600):
    # Save a record with “access_token”, “expires_in”, “scope” as grant.
    grant = {
        # Put access token in the “access_token” field.
        "access_token": access_token,
        # Put expires in in the “expires_in” field.
        "expires_in": expires_in,
        # Put join using OAuth scopes from Google on “” in the “scope” field.
        "scope": " ".join(google.OAUTH_SCOPES),
    }
    # Continue here if refresh token is different from no value.
    if refresh_token is not None:
        # Save refresh token as “refresh_token” in grant.
        grant["refresh_token"] = refresh_token
    # Return grant to the caller.
    return grant


# Apply parametrize using a group of 4 items, a list of 7 items on mark from pytest to test reconnect keeps only verified grants.
@pytest.mark.parametrize(
    # Use a group of 4 items in the operation started above.
    ("subject", "returned_refresh", "verified_subject", "expected_reason"),
    # Use a list of 7 items in the operation started above.
    [
        # Use a group of 4 items in the operation started above.
        ("original", None, "original", None),
        # Use a group of 4 items in the operation started above.
        ("new-account", "new-refresh-fixture", None, None),
        # Use a group of 4 items in the operation started above.
        ("new-account", None, None, "missing_refresh_token"),
        # Use a group of 4 items in the operation started above.
        ("original", None, "new-account", "identity_mismatch"),
        # Use a group of 4 items in the operation started above.
        ("original", "", None, "invalid_token_response"),
        # Use a group of 4 items in the operation started above.
        (None, "new-refresh-fixture", None, "invalid_userinfo"),
        # Use a group of 4 items in the operation started above.
        ("original", None, None, "invalid_grant"),
    ],
)
# Check that reconnect keeps only verified grants.
def test_reconnect_keeps_only_verified_grants(
    # Accept client.
    client, make_user, monkeypatch, caplog,
    # Accept subject.
    subject, returned_refresh, verified_subject, expected_reason,
):
    # Save make user using “employee” as user.
    user = make_user("employee")
    # Save make user using “employee” as other.
    other = make_user("employee")
    # Run login using client.
    login(client, user)
    # Save tokens using “user_id” in user.
    google._save_tokens(user["user_id"], "original", "original@example.test",
                        # Give this call “original-refresh-fixture” for refresh token.
                        _grant("original-access-fixture", refresh_token="original-refresh-fixture"))
    # Save tokens using “user_id” in other.
    google._save_tokens(other["user_id"], "another-user", "another@example.test",
                        # Give this call “another-refresh-fixture” for refresh token.
                        _grant("another-access-fixture", refresh_token="another-refresh-fixture"))
    # Save connection using “user_id” in user on Google as original.
    original = google._connection(user["user_id"])
    # Save connection using “user_id” in other on Google as other original.
    other_original = google._connection(other["user_id"])

    # Work with exchange.
    def exchange(_url, fields):
        # Continue here if “grant_type” in fields equals “authorization_code”.
        if fields["grant_type"] == "authorization_code":
            # Return grant using “new-access-fixture” to the caller.
            return _grant("new-access-fixture", refresh_token=returned_refresh)
        # Fail this check unless “refresh_token” in fields equals “original-refresh-fixture”.
        assert fields["refresh_token"] == "original-refresh-fixture"
        # Continue here if verified subject is no value.
        if verified_subject is None:
            # Stop this path by raising Google o auth provider error using “invalid_grant” on Google.
            raise google.GoogleOAuthProviderError("invalid_grant")
        # Return grant using “verification-access-fixture” to the caller.
        return _grant("verification-access-fixture", refresh_token="rotated-refresh-fixture")

    # Work with userinfo.
    def userinfo(url, access_token):
        # Fail this check unless URL equals userinfo endpoint from Google.
        assert url == google.USERINFO_ENDPOINT
        # Save subject when access token equals “new-access-fixture”, otherwise verified subject as returned subject.
        returned_subject = subject if access_token == "new-access-fixture" else verified_subject
        # Return a record with “sub”, “email” to the caller.
        return {"sub": returned_subject, "email": "current@example.test"}

    # Save mock using side effect set to exchange as exchange mock.
    exchange_mock = Mock(side_effect=exchange)
    # Run setattr using Google.
    monkeypatch.setattr(google, "_oauth_settings", lambda: ("test-client", "test-secret"))
    # Run setattr using Google.
    monkeypatch.setattr(google, "_form_post", exchange_mock)
    # Run setattr using Google.
    monkeypatch.setattr(google, "_google_json", userinfo)
    # Save complete callback using client as response.
    response = _complete_callback(client)
    # Save connection using “user_id” in user on Google as current.
    current = google._connection(user["user_id"])
    # Fail this check unless connection using “user_id” in other on Google equals other original.
    assert google._connection(other["user_id"]) == other_original
    # Fail this check unless call count from exchange mock equals 2 when subject equals “original” and returned refresh is no value, otherwise 1.
    assert exchange_mock.call_count == (2 if subject == "original" and returned_refresh is None else 1)

    # Continue here if expected reason.
    if expected_reason:
        # Fail this check unless “location” in headers from response equals text combining “/?google=error&reason=” with expected reason.
        assert response.headers["location"] == f"/?google=error&reason={expected_reason}#calendar"
        # Fail this check unless current equals original.
        assert current == original
    # Use this path when none of the preceding conditions matched.
    else:
        # Fail this check unless “location” in headers from response equals “/?google=connected#calendar”.
        assert response.headers["location"] == "/?google=connected#calendar"
        # Fail this check unless “google_subject” in current equals subject.
        assert current["google_subject"] == subject
        # Save decrypt tokens using “user_id” in user, “token_ciphertext” in current on Google as saved.
        saved = google._decrypt_tokens(user["user_id"], current["token_ciphertext"])
        # Fail this check unless “verified_google_subject” in saved equals subject.
        assert saved["verified_google_subject"] == subject
        # Fail this check unless “refresh_token” in saved equals returned refresh or “rotated-refresh-fixture”.
        assert saved["refresh_token"] == (returned_refresh or "rotated-refresh-fixture")
        # Fail this check unless “access_token” in saved equals “new-access-fixture”.
        assert saved["access_token"] == "new-access-fixture"

    # Save “location” in headers from response plus text from a GET request from client to “/google/status” plus text from caplog as visible.
    visible = response.headers["location"] + client.get("/google/status").text + caplog.text
    # Repeat these steps for each secret in a group of 6 items.
    for secret in ("original-refresh-fixture", "new-refresh-fixture", "rotated-refresh-fixture",
                   # Use “new-access-fixture” in the operation started above.
                   "new-access-fixture", "verification-access-fixture", "test-secret"):
        # Fail this check unless secret is missing from visible.
        assert secret not in visible


# Apply parametrize using “subject_returned” and “expected_http”, “original” and 200 and “another-google-identity” and 409 and no value and 409 on mark from pytest to test legacy calendar credentials are verified before use.
@pytest.mark.parametrize(
    # Use “subject_returned” and “expected_http” in the operation started above.
    ("subject_returned", "expected_http"),
    # Use “original” and 200 and “another-google-identity” and 409 and no value and 409 in the operation started above.
    [("original", 200), ("another-google-identity", 409), (None, 409)],
)
# Check that legacy calendar credentials are verified before use.
def test_legacy_calendar_credentials_are_verified_before_use(
    # Accept client.
    client, make_user, monkeypatch, caplog, subject_returned, expected_http,
):
    # Save make user using “employee” as user.
    user = make_user("employee")
    # Run login using client.
    login(client, user)
    # Save timestamp on now using utc from timezone on datetime plus 3600 as future.
    future = datetime.now(timezone.utc).timestamp() + 3600
    # Save grant using “legacy-access-fixture” as tokens.
    tokens = _grant("legacy-access-fixture", refresh_token="legacy-refresh-fixture")
    # Save tokens using “user_id” in user.
    google._save_tokens(user["user_id"], "original", None, {**tokens, "expires_at": future})
    # Save connection using “user_id” in user on Google as original.
    original = google._connection(user["user_id"])

    # Refresh.
    def refresh(_url, _fields):
        # Continue here if subject returned is no value.
        if subject_returned is None:
            # Stop this path by raising Google o auth provider error using “invalid_grant” on Google.
            raise google.GoogleOAuthProviderError("invalid_grant")
        # Return grant using “refreshed-access-fixture” to the caller.
        return _grant("refreshed-access-fixture")

    # Work with provider.
    def provider(url, token):
        # Continue here if URL equals userinfo endpoint from Google.
        if url == google.USERINFO_ENDPOINT:
            # Return a record with “sub” to the caller.
            return {"sub": subject_returned}
        # Fail this check unless startswith using text combining “/calendars/primary/events?” with calendar API from Google on URL.
        assert url.startswith(f"{google.CALENDAR_API}/calendars/primary/events?")
        # Fail this check unless token equals “refreshed-access-fixture”.
        assert token == "refreshed-access-fixture"
        # Return a record with “items” to the caller.
        return {"items": []}

    # Save mock using side effect set to provider as provider mock.
    provider_mock = Mock(side_effect=provider)
    # Run setattr using Google.
    monkeypatch.setattr(google, "_oauth_settings", lambda: ("test-client", "test-secret"))
    # Run setattr using Google.
    monkeypatch.setattr(google, "_form_post", refresh)
    # Run setattr using Google.
    monkeypatch.setattr(google, "_google_json", provider_mock)
    # Save a GET request from client to “/google/calendar/events” as response.
    response = client.get("/google/calendar/events", params={
        # Put “2026-12-07T08:00:00Z” in the “timeMin” field.
        "timeMin": "2026-12-07T08:00:00Z", "timeMax": "2026-12-07T18:00:00Z",
    })
    # Fail this check unless status code from response equals expected HTTP.
    assert response.status_code == expected_http
    # Continue here if expected HTTP equals 200.
    if expected_http == 200:
        # Fail this check unless JSON on response equals a record with “items”.
        assert response.json() == {"items": []}
        # Save connection using “user_id” in user on Google as current.
        current = google._connection(user["user_id"])
        # Save decrypt tokens using “user_id” in user, “token_ciphertext” in current on Google as saved.
        saved = google._decrypt_tokens(user["user_id"], current["token_ciphertext"])
        # Fail this check unless “verified_google_subject” in saved equals “original”.
        assert saved["verified_google_subject"] == "original"
        # Fail this check unless call count from provider mock equals 2.
        assert provider_mock.call_count == 2
    # Use this path when none of the preceding conditions matched.
    else:
        # Fail this check unless connection using “user_id” in user on Google equals original.
        assert google._connection(user["user_id"]) == original
        # Fail this check unless call count from provider mock equals subject returned is different from no value as a whole number.
        assert provider_mock.call_count == int(subject_returned is not None)
    # Repeat these steps for each secret in a group of 4 items.
    for secret in ("legacy-access-fixture", "legacy-refresh-fixture", "refreshed-access-fixture", "test-secret"):
        # Fail this check unless secret is missing from text from response plus text from caplog.
        assert secret not in response.text + caplog.text


# Check that refresh does not replace a concurrently reconnected grant.
def test_refresh_does_not_replace_a_concurrently_reconnected_grant(client, make_user, monkeypatch):
    # Save make user using “employee” as user.
    user = make_user("employee")
    # Run login using client.
    login(client, user)
    # Save “user_id” in user as user ID.
    user_id = user["user_id"]
    # Save tokens using user ID.
    google._save_tokens(user_id, "original", None, _grant("legacy-access-fixture", refresh_token="old-fixture"))
    # Save grant using “newer-access-fixture” as newer.
    newer = _grant("newer-access-fixture", refresh_token="newer-refresh-fixture")

    # Verify.
    def verify(_url, _token):
        # Save tokens using user ID.
        google._save_tokens(user_id, "original", None, newer)
        # Return a record with “sub” to the caller.
        return {"sub": "original"}

    # Run setattr using Google.
    monkeypatch.setattr(google, "_oauth_settings", lambda: ("test-client", "test-secret"))
    # Run setattr using Google.
    monkeypatch.setattr(google, "_form_post", lambda *_args: _grant("refreshed-access-fixture"))
    # Run setattr using Google.
    monkeypatch.setattr(google, "_google_json", verify)
    # Save a GET request from client to “/google/calendar/events” as response.
    response = client.get("/google/calendar/events", params={
        # Put “2026-12-07T08:00:00Z” in the “timeMin” field.
        "timeMin": "2026-12-07T08:00:00Z", "timeMax": "2026-12-07T18:00:00Z",
    })
    # Expect HTTP 409 because the operation conflicts with the current record or workflow state.
    assert response.status_code == 409
    # Save connection using user ID on Google as current.
    current = google._connection(user_id)
    # Fail this check unless decrypt tokens using user ID, “token_ciphertext” in current on Google equals newer.
    assert google._decrypt_tokens(user_id, current["token_ciphertext"]) == newer


# Check that first connection requires refresh token.
def test_first_connection_requires_refresh_token(client, make_user, monkeypatch):
    # Save make user using “employee” as user.
    user = make_user("employee")
    # Run login using client.
    login(client, user)
    # Run setattr using Google.
    monkeypatch.setattr(google, "_oauth_settings", lambda: ("test-client", "test-secret"))
    # Run setattr using Google.
    monkeypatch.setattr(google, "_form_post", lambda *_args: _grant("new-access-fixture"))
    # Run setattr using Google.
    monkeypatch.setattr(google, "_google_json", lambda *_args: {"sub": "first-identity"})
    # Save complete callback using client as response.
    response = _complete_callback(client)
    # Fail this check unless “location” in headers from response equals “/?google=error&reason=missing_refresh_token#calendar”.
    assert response.headers["location"] == "/?google=error&reason=missing_refresh_token#calendar"
    # Fail this check unless connection using “user_id” in user on Google is no value.
    assert google._connection(user["user_id"]) is None


# Check that switch to new Google identity hides earlier selections.
def test_switch_to_new_google_identity_hides_earlier_selections(client, make_user, db, monkeypatch):
    # Save make user using “employee” as user.
    user = make_user("employee")
    # Run login using client.
    login(client, user)
    # Save “user_id” in user as user ID.
    user_id = user["user_id"]
    # Save tokens using user ID.
    google._save_tokens(user_id, "original", None, _grant("original-access-fixture", refresh_token="older-fixture"))
    # Run a database insert involving Google drive selections.
    db["connection"].execute(
        # Add a row to the google_drive_selections table. The driver receives the values for the
        # placeholders separately from the query text.
        """INSERT INTO google_drive_selections (owner_user_id, file_id, name, mime_type, google_subject)
           VALUES (%s, 'original-doc', 'Original private selection', %s, 'original')""",
        # Use user ID and docs mime type from Google in the operation started above.
        (user_id, google.DOCS_MIME_TYPE),
    )
    # Run setattr using Google.
    monkeypatch.setattr(google, "_oauth_settings", lambda: ("test-client", "test-secret"))
    # Run setattr using Google.
    monkeypatch.setattr(google, "_form_post", lambda *_args: _grant("new-access-fixture", refresh_token="newer-fixture"))
    # Save mock using return value set to a record with “sub” as userinfo.
    userinfo = Mock(return_value={"sub": "new-identity"})
    # Run setattr using Google.
    monkeypatch.setattr(google, "_google_json", userinfo)

    # Fail this check unless “location” in headers from complete callback using client equals “/?google=connected#calendar”.
    assert _complete_callback(client).headers["location"] == "/?google=connected#calendar"
    # Fail this check unless JSON on a GET request from client to “/google/drive/files” equals a record with “items”.
    assert client.get("/google/drive/files").json() == {"items": []}
    # Fail this check unless status code from a GET request from client to “/google/drive/files/original-doc” equals 404.
    assert client.get("/google/drive/files/original-doc").status_code == 404
    # Check assert called once with using userinfo endpoint from Google, “new-access-fixture” on userinfo.
    userinfo.assert_called_once_with(google.USERINFO_ENDPOINT, "new-access-fixture")


def test_private_drive_selection_removal_and_disconnect(client, make_user, monkeypatch):
    employee = make_user("employee")
    headers = {"X-CSRF-Token": login(client, employee)["csrf_token"]}
    google._save_tokens(employee["user_id"], "selection-demo", None, {
        "scope": google.DRIVE_SCOPE, "verified_google_subject": "selection-demo",
        "refresh_token": "fixture-refresh",
    })
    file = {"id": "selection-check", "name": "Practice review", "mimeType": google.DOCS_MIME_TYPE}

    def metadata(url, token):
        assert token == "fixture-read"
        if "/files?" in url:
            assert "Practice" in parse_qs(urlsplit(url).query)["q"][0]
            return {"files": [file]}
        assert urlsplit(url).path.endswith("/files/selection-check")
        return file

    revoked = Mock(return_value=True)
    monkeypatch.setattr(google, "_revoke_refresh_token", revoked)
    monkeypatch.setattr(google, "_fresh_access_token", lambda *_args, **_kwargs: ("fixture-read", 60))
    monkeypatch.setattr(google, "_google_json", metadata)
    assert client.post("/google/picker-token", headers=headers).status_code == 503
    available = client.get("/google/drive/available-files?q=Practice").json()["items"]
    assert [item["file_id"] for item in available] == [file["id"]]
    path = "/google/drive/files"
    for _ in range(2):
        assert client.post(path, headers=headers, json={"file_id": file["id"]}).status_code == 201
    assert len(client.get(path).json()["items"]) == 1
    assert client.delete(f"{path}/{file['id']}", headers=headers).status_code == 204
    assert client.get(path).json()["items"] == []
    assert client.post(path, headers=headers, json={"file_id": file["id"]}).status_code == 201
    assert client.post("/google/disconnect", headers=headers).json() == {
        "disconnected": True, "google_access_revoked": True,
    }
    revoked.assert_called_once_with("fixture-refresh")
    assert google._connection(employee["user_id"]) is None
    assert client.get(path).json()["items"] == []
