"""Integration tests for current-session logout."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from adapters.repositories.user_session_repository import SqlAlchemyUserSessionRepository
from application.use_cases.auth.refresh_token_hash import hash_refresh_token
from domain import UserSession
from drivers.database.models.user_session import UserSessionModel

pytestmark = pytest.mark.integration

USER_ID = UUID("00000000-0000-0000-0000-000000000099")


async def test_logout_revokes_cookie_session_and_clears_cookie(
    client: httpx.AsyncClient,
    integration_session: AsyncSession,
) -> None:
    raw_token = "logout-refresh-token"
    session = await SqlAlchemyUserSessionRepository(integration_session).save(
        UserSession(
            user_id=USER_ID,
            refresh_token_hash=hash_refresh_token(raw_token),
            expires_at=datetime.now(UTC) + timedelta(minutes=30),
        )
    )
    await integration_session.commit()
    client.cookies.set("adveno_session", raw_token, path="/")

    response = await client.post("/api/v1/auth/logout")

    assert response.status_code == 204
    assert response.content == b""
    set_cookie = response.headers["set-cookie"].lower()
    assert 'adveno_session=""' in set_cookie or "adveno_session=" in set_cookie
    assert "max-age=0" in set_cookie
    assert "httponly" in set_cookie
    integration_session.expire_all()
    stored_session = await integration_session.get(UserSessionModel, session.id)
    assert stored_session is not None and stored_session.revoked_at is not None

    rejected = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": raw_token},
    )
    assert rejected.status_code == 401
    assert rejected.json()["error"]["code"] == "INVALID_REFRESH_TOKEN"


async def test_logout_revokes_mobile_body_session_without_cookie(
    client: httpx.AsyncClient,
    integration_session: AsyncSession,
) -> None:
    raw_token = "mobile-logout-refresh-token"
    session = await SqlAlchemyUserSessionRepository(integration_session).save(
        UserSession(
            user_id=USER_ID,
            refresh_token_hash=hash_refresh_token(raw_token),
            expires_at=datetime.now(UTC) + timedelta(minutes=30),
        )
    )
    await integration_session.commit()

    response = await client.post("/api/v1/auth/logout", json={"refresh_token": raw_token})

    assert response.status_code == 204
    assert "max-age=0" in response.headers["set-cookie"].lower()
    integration_session.expire_all()
    stored_session = await integration_session.get(UserSessionModel, session.id)
    assert stored_session is not None and stored_session.revoked_at is not None
