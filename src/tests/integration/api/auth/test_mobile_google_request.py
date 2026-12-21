"""Integration tests for starting Google OAuth from a native client."""

import json
from unittest.mock import Mock
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from adapters.services.redis_cache_service import RedisCacheService

pytestmark = pytest.mark.integration
CODE_CHALLENGE = "a" * 43


async def test_mobile_google_request_stores_pkce_challenge_and_redirects(
    client: httpx.AsyncClient,
    oauth_provider: Mock,
    redis_service: RedisCacheService,
) -> None:
    response = await client.get(
        "/api/v1/auth/google/mobile/request",
        params={"code_challenge": CODE_CHALLENGE},
    )

    assert response.status_code == 307
    assert parse_qs(urlparse(response.headers["location"]).query)["code_challenge_method"] == [
        "s256"
    ]
    state = client.cookies.get("adveno_oauth_state")
    assert state
    record = await redis_service.get(f"oauth:state:{state}")
    assert record is not None
    attempt = json.loads(record)
    assert attempt["platform"] == "FLUTTER_MOBILE"
    assert attempt["handoff_challenge"] == CODE_CHALLENGE
    assert "handoff_redirect_uri" not in attempt
    oauth_provider.get_authorization_url.assert_awaited_once()


async def test_mobile_google_request_rejects_malformed_challenge(
    client: httpx.AsyncClient,
) -> None:
    response = await client.get(
        "/api/v1/auth/google/mobile/request",
        params={"code_challenge": "not-a-pkce-challenge"},
    )

    assert response.status_code == 422
