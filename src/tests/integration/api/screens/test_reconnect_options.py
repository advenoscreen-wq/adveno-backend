"""Integration tests for the compact reconnect screen list."""

from uuid import UUID

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from adapters.repositories.screen_repository import SqlAlchemyScreenRepository
from adapters.repositories.user_repository import SqlAlchemyUserRepository
from domain import Screen, User

pytestmark = pytest.mark.integration

USER_ID = UUID("00000000-0000-0000-0000-000000000099")
OTHER_USER_ID = UUID("00000000-0000-0000-0000-000000000098")
AUTH_HEADERS = {"Authorization": "Bearer valid-access-token"}


async def test_reconnect_options_returns_only_compact_screens_owned_by_current_user(
    client: httpx.AsyncClient,
    integration_session: AsyncSession,
) -> None:
    repository = SqlAlchemyScreenRepository(integration_session)
    active = await repository.save(
        Screen(
            user_id=USER_ID,
            screen_code="REC-001",
            name="Reception TV",
            location="Front desk",
        )
    )
    inactive = Screen(
        user_id=USER_ID,
        screen_code="LOB-001",
        name="Lobby Display",
    )
    inactive.deactivate()
    inactive = await repository.save(inactive)
    await SqlAlchemyUserRepository(integration_session).save(User(id=OTHER_USER_ID))
    await repository.save(
        Screen(user_id=OTHER_USER_ID, screen_code="PRI-001", name="Private screen")
    )
    await integration_session.commit()

    response = await client.get(
        "/api/v1/screens/reconnect-options",
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total_items"] == 2
    assert body["total_pages"] == 1
    assert body["limit"] == 20
    assert body["page"] == 1
    assert {item["id"] for item in body["items"]} == {str(active.id), str(inactive.id)}
    assert {item["status"] for item in body["items"]} == {"ACTIVE", "INACTIVE"}
    assert all(
        set(item) == {"id", "screen_code", "name", "location", "status"} for item in body["items"]
    )

    filtered = await client.get(
        "/api/v1/screens/reconnect-options",
        headers=AUTH_HEADERS,
        params={"filter_by_name": "lObBy"},
    )
    assert filtered.status_code == 200
    assert [item["id"] for item in filtered.json()["items"]] == [str(inactive.id)]


async def test_reconnect_options_requires_authentication(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/v1/screens/reconnect-options")

    assert response.status_code == 401
