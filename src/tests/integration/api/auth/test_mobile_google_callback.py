"""Integration tests for delivering a mobile OAuth handoff via deep link."""

import json
from unittest.mock import Mock
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from adapters.services.redis_cache_service import RedisCacheService
from application.use_cases.auth.handoff_code import hash_handoff_code
from drivers.database.models.user_session import UserSessionModel

pytestmark = pytest.mark.integration
CODE_CHALLENGE = "a" * 43


async def test_mobile_google_callback_redirects_with_one_time_code_only(
    client: httpx.AsyncClient,
    oauth_provider: Mock,
    redis_service: RedisCacheService,
    integration_session: AsyncSession,
) -> None:
    await client.get(
        "/api/v1/auth/google/mobile/request",
        params={"code_challenge": CODE_CHALLENGE},
    )
    state = client.cookies.get("adveno_oauth_state")
    response = await client.get(
        "/api/v1/auth/google/callback",
        params={"code": "mobile-authorization-code"},
    )

    assert response.status_code == 303
    parsed_redirect = urlparse(response.headers["location"])
    assert f"{parsed_redirect.scheme}://{parsed_redirect.netloc}{parsed_redirect.path}" == (
        "adveno://auth-callback"
    )
    handoff_code = parse_qs(parsed_redirect.query)["code"][0]
    assert "refresh-token" not in response.headers["location"]
    assert response.cookies.get("adveno_session") is None
    assert "adveno_oauth_state" in response.headers["set-cookie"]
    assert "max-age=0" in response.headers["set-cookie"].lower()
    assert oauth_provider.exchange_code.await_count == 1
    assert state and await redis_service.get(f"oauth:state:{state}") is None

    handoff_json = await redis_service.get(f"oauth:handoff:{hash_handoff_code(handoff_code)}")
    assert handoff_json is not None
    handoff = json.loads(handoff_json)
    assert handoff["code_challenge"] == CODE_CHALLENGE
    assert handoff["refresh_token"] == "refresh-token"
    sessions = list((await integration_session.scalars(select(UserSessionModel))).all())
    assert len(sessions) == 1
    assert sessions[0].refresh_token_hash != "refresh-token"


async def test_mobile_google_callback_returns_provider_error_to_the_app(
    client: httpx.AsyncClient,
) -> None:
    await client.get(
        "/api/v1/auth/google/mobile/request",
        params={"code_challenge": CODE_CHALLENGE},
    )

    response = await client.get(
        "/api/v1/auth/google/callback",
        params={
            "error": "access_denied",
            "error_description": "User cancelled",
        },
    )

    assert response.status_code == 303
    assert response.headers["location"] == ("adveno://auth-callback?error_code=OAUTH_ACCESS_DENIED")
    assert "max-age=0" in response.headers["set-cookie"].lower()
