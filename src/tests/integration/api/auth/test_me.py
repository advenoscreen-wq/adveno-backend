"""Integration tests for the authenticated current-user endpoint."""

from uuid import UUID, uuid4

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession

from adapters.repositories.user_repository import SqlAlchemyUserRepository
from domain import User
from drivers.routers.dependencies import get_access_token_user_id

pytestmark = pytest.mark.integration

USER_ID = UUID("00000000-0000-0000-0000-000000000099")


async def test_get_me_returns_the_active_application_user(client: httpx.AsyncClient) -> None:
    response = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer valid-access-token"},
    )

    assert response.status_code == 200
    assert response.json() == {"id": str(USER_ID), "role": "USER", "is_active": True}


async def test_get_me_returns_401_without_a_valid_access_token(
    client: httpx.AsyncClient,
) -> None:
    response = await client.get("/api/v1/auth/me")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"


async def test_get_me_returns_403_when_user_is_missing_from_app_users(
    api_app: FastAPI,
    client: httpx.AsyncClient,
) -> None:
    missing_user_id = uuid4()
    api_app.dependency_overrides[get_access_token_user_id] = lambda: missing_user_id

    response = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer valid-access-token"},
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "USER_ACCESS_DENIED"


async def test_get_me_returns_403_when_user_is_inactive(
    api_app: FastAPI,
    client: httpx.AsyncClient,
    integration_session: AsyncSession,
) -> None:
    inactive_user = User(id=uuid4(), is_active=False)
    await SqlAlchemyUserRepository(integration_session).save(inactive_user)
    await integration_session.commit()
    api_app.dependency_overrides[get_access_token_user_id] = lambda: inactive_user.id

    response = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer valid-access-token"},
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "USER_ACCESS_DENIED"
