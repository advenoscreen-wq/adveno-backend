"""API tests distinguishing invalid authentication from denied user access."""

from uuid import uuid4

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession

from adapters.repositories.user_repository import SqlAlchemyUserRepository
from domain import User
from drivers.routers.dependencies import get_access_token_user_id

pytestmark = pytest.mark.integration


async def test_logout_all_returns_401_for_invalid_access_token(
    client: httpx.AsyncClient,
) -> None:
    response = await client.post(
        "/api/v1/auth/logout-all",
        headers={"Authorization": "Bearer invalid-access-token"},
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"


async def test_logout_all_returns_403_when_user_is_missing_from_app_users(
    api_app: FastAPI,
    client: httpx.AsyncClient,
) -> None:
    missing_user_id = uuid4()
    api_app.dependency_overrides[get_access_token_user_id] = lambda: missing_user_id

    response = await client.post(
        "/api/v1/auth/logout-all",
        headers={"Authorization": "Bearer valid-access-token"},
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "USER_ACCESS_DENIED"


async def test_logout_all_returns_403_when_user_is_inactive(
    api_app: FastAPI,
    client: httpx.AsyncClient,
    integration_session: AsyncSession,
) -> None:
    inactive_user = User(id=uuid4(), is_active=False)
    await SqlAlchemyUserRepository(integration_session).save(inactive_user)
    await integration_session.commit()
    api_app.dependency_overrides[get_access_token_user_id] = lambda: inactive_user.id

    response = await client.post(
        "/api/v1/auth/logout-all",
        headers={"Authorization": "Bearer valid-access-token"},
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "USER_ACCESS_DENIED"
