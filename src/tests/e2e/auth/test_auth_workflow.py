"""End-to-end OAuth login, refresh, and provider denial workflows."""

import base64
import hashlib
from unittest.mock import Mock
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

pytestmark = [pytest.mark.integration, pytest.mark.e2e]


async def test_google_login_sets_session_cookie_then_refreshes_tokens(
    client: httpx.AsyncClient,
    oauth_provider: Mock,
) -> None:
    authorization = await client.get("/api/v1/auth/google/request")

    assert authorization.status_code == 307
    assert "code_challenge_method=s256" in authorization.headers["location"]
    state_cookie = client.cookies.get("adveno_oauth_state")
    assert state_cookie

    callback = await client.get(
        "/api/v1/auth/google/callback",
        params={"code": "e2e-authorization-code"},
    )
    assert callback.status_code == 303
    assert callback.headers["location"] == "http://localhost:3000/login"
    assert callback.cookies.get("adveno_session") == "refresh-token"
    oauth_provider.exchange_code.assert_awaited_once()

    refreshed = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": callback.cookies["adveno_session"]},
    )
    assert refreshed.status_code == 200
    assert refreshed.json() == {
        "access_token": "new-access-token",
        "refresh_token": "rotated-refresh-token",
        "token_type": "bearer",
        "expires_in": 3600,
    }
    oauth_provider.refresh_access_token.assert_awaited_once_with("refresh-token")


async def test_google_login_reports_signup_disabled_provider_error(
    client: httpx.AsyncClient,
) -> None:
    response = await client.get(
        "/api/v1/auth/google/callback",
        params={
            "error": "access_denied",
            "error_code": "signup_disabled",
            "error_description": "Signups not allowed for this instance",
        },
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "SIGNUP_DISABLED"


async def test_mobile_google_login_exchanges_and_revokes_session(
    client: httpx.AsyncClient,
    oauth_provider: Mock,
) -> None:
    verifier = "mobile-client-verifier-012345678901234567890"
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest())
        .rstrip(b"=")
        .decode("ascii")
    )
    authorization = await client.get(
        "/api/v1/auth/google/mobile/request",
        params={"code_challenge": challenge},
    )

    assert authorization.status_code == 307
    assert "adveno_oauth_state" in client.cookies
    callback = await client.get(
        "/api/v1/auth/google/callback",
        params={"code": "mobile-e2e-code"},
    )
    handoff_code = parse_qs(urlparse(callback.headers["location"]).query)["code"][0]
    assert callback.status_code == 303
    assert urlparse(callback.headers["location"]).scheme == "adveno"
    assert "refresh-token" not in callback.headers["location"]
    assert callback.cookies.get("adveno_session") is None

    exchanged = await client.post(
        "/api/v1/auth/google/mobile/exchange",
        json={"handoff_code": handoff_code, "code_verifier": verifier},
    )
    assert exchanged.status_code == 200
    assert exchanged.json() == {
        "access_token": "access-token",
        "refresh_token": "refresh-token",
        "token_type": "bearer",
        "expires_in": 3600,
    }

    refreshed = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": exchanged.json()["refresh_token"]},
    )
    assert refreshed.status_code == 200
    assert refreshed.json()["refresh_token"] == "rotated-refresh-token"

    logged_out = await client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": refreshed.json()["refresh_token"]},
    )
    assert logged_out.status_code == 204
    replay = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": "rotated-refresh-token"},
    )
    assert replay.status_code == 401
    assert replay.json()["error"]["code"] == "INVALID_REFRESH_TOKEN"
    oauth_provider.refresh_access_token.assert_awaited_once_with("refresh-token")
