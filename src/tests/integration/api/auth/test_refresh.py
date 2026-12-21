"""Integration tests for persisted and atomic refresh-token rotation."""

import asyncio
from datetime import UTC, datetime, timedelta
from unittest.mock import Mock
from uuid import UUID

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from adapters.repositories.user_session_repository import SqlAlchemyUserSessionRepository
from application.dtos.oauth import OAuthTokenResult
from application.use_cases.auth.refresh_token_hash import hash_refresh_token
from domain import UserSession
from drivers.database.models.user_session import UserSessionModel

pytestmark = pytest.mark.integration

USER_ID = UUID("00000000-0000-0000-0000-000000000099")


async def test_refresh_rotates_hash_and_rejects_the_previous_token(
    client: httpx.AsyncClient,
    oauth_provider: Mock,
    integration_session: AsyncSession,
) -> None:
    old_token = "current-refresh-token"
    session = await SqlAlchemyUserSessionRepository(integration_session).save(
        UserSession(
            user_id=USER_ID,
            refresh_token_hash=hash_refresh_token(old_token),
            expires_at=datetime.now(UTC) + timedelta(minutes=30),
        )
    )
    await integration_session.commit()

    response = await client.post("/api/v1/auth/refresh", json={"refresh_token": old_token})

    assert response.status_code == 200
    assert response.json() == {
        "access_token": "new-access-token",
        "refresh_token": "rotated-refresh-token",
        "token_type": "bearer",
        "expires_in": 3600,
    }
    assert response.cookies.get("adveno_session") == "rotated-refresh-token"
    assert "httponly" in response.headers["set-cookie"].lower()
    oauth_provider.refresh_access_token.assert_awaited_once_with(old_token)

    integration_session.expire_all()
    stored_session = await integration_session.get(UserSessionModel, session.id)
    assert stored_session is not None
    assert stored_session.refresh_token_hash == hash_refresh_token("rotated-refresh-token")
    assert stored_session.refresh_token_hash != "rotated-refresh-token"
    assert stored_session.last_used_at is not None

    replay = await client.post("/api/v1/auth/refresh", json={"refresh_token": old_token})
    assert replay.status_code == 401
    assert replay.json()["error"]["code"] == "INVALID_REFRESH_TOKEN"
    assert oauth_provider.refresh_access_token.await_count == 1


async def test_refresh_rejects_a_token_without_a_persisted_session(
    client: httpx.AsyncClient,
    oauth_provider: Mock,
) -> None:
    response = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": "unknown-refresh-token"},
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "INVALID_REFRESH_TOKEN"
    oauth_provider.refresh_access_token.assert_not_awaited()


@pytest.mark.parametrize("is_revoked", [False, True])
async def test_refresh_rejects_expired_or_revoked_sessions(
    client: httpx.AsyncClient,
    oauth_provider: Mock,
    integration_session: AsyncSession,
    is_revoked: bool,
) -> None:
    raw_token = f"inactive-refresh-token-{is_revoked}"
    now = datetime.now(UTC)
    session = UserSession(
        user_id=USER_ID,
        refresh_token_hash=hash_refresh_token(raw_token),
        created_at=now - timedelta(minutes=2),
        expires_at=(now + timedelta(minutes=10)) if is_revoked else (now - timedelta(seconds=1)),
        revoked_at=now if is_revoked else None,
    )
    await SqlAlchemyUserSessionRepository(integration_session).save(session)
    await integration_session.commit()

    response = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": raw_token},
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "INVALID_REFRESH_TOKEN"
    oauth_provider.refresh_access_token.assert_not_awaited()


async def test_concurrent_refresh_requests_rotate_only_once(
    client: httpx.AsyncClient,
    oauth_provider: Mock,
    integration_session: AsyncSession,
) -> None:
    raw_token = "concurrent-refresh-token"
    await SqlAlchemyUserSessionRepository(integration_session).save(
        UserSession(
            user_id=USER_ID,
            refresh_token_hash=hash_refresh_token(raw_token),
            expires_at=datetime.now(UTC) + timedelta(minutes=30),
        )
    )
    await integration_session.commit()

    provider_started = asyncio.Event()
    allow_provider_to_finish = asyncio.Event()

    async def rotate_once(token: str) -> OAuthTokenResult:
        provider_started.set()
        await allow_provider_to_finish.wait()
        return OAuthTokenResult("new-access-token", "rotated-once", "bearer", 3600)

    oauth_provider.refresh_access_token.side_effect = rotate_once
    first_request = asyncio.create_task(
        client.post("/api/v1/auth/refresh", json={"refresh_token": raw_token})
    )
    await asyncio.wait_for(provider_started.wait(), timeout=5)
    second_request = asyncio.create_task(
        client.post("/api/v1/auth/refresh", json={"refresh_token": raw_token})
    )
    await asyncio.sleep(0.05)
    allow_provider_to_finish.set()
    responses = await asyncio.gather(first_request, second_request)

    assert sorted(response.status_code for response in responses) == [200, 401]
    rejected = next(response for response in responses if response.status_code == 401)
    assert rejected.json()["error"]["code"] == "INVALID_REFRESH_TOKEN"
    oauth_provider.refresh_access_token.assert_awaited_once_with(raw_token)
