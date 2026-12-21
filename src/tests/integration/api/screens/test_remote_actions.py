"""Integration tests for user-issued remote TV actions."""

from uuid import UUID

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from adapters.repositories.screen_repository import SqlAlchemyScreenRepository
from domain import Screen

pytestmark = pytest.mark.integration

USER_ID = UUID("00000000-0000-0000-0000-000000000099")
AUTH_HEADERS = {"Authorization": "Bearer valid-access-token"}


async def test_sync_action_requires_a_connected_screen(
    client: httpx.AsyncClient,
    integration_session: AsyncSession,
) -> None:
    screen = await SqlAlchemyScreenRepository(integration_session).save(
        Screen(user_id=USER_ID, name="Offline TV")
    )
    await integration_session.commit()

    response = await client.post(
        f"/api/v1/screens/{screen.id}/actions",
        headers=AUTH_HEADERS,
        json={"action": "SYNC"},
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "SCREEN_NOT_CONNECTED"


async def test_logout_action_does_not_change_screen_when_offline(
    client: httpx.AsyncClient,
    integration_session: AsyncSession,
) -> None:
    screen_repository = SqlAlchemyScreenRepository(integration_session)
    screen = await screen_repository.save(Screen(user_id=USER_ID, name="Offline TV"))
    await integration_session.commit()

    response = await client.post(
        f"/api/v1/screens/{screen.id}/actions",
        headers=AUTH_HEADERS,
        json={"action": "LOGOUT"},
    )

    assert response.status_code == 202
    assert response.json() == {
        "screen_id": str(screen.id),
        "action": "LOGOUT",
        "command_id": None,
        "delivered": False,
    }
    integration_session.expire_all()
    updated_screen = await screen_repository.get_by_id(screen.id)
    assert updated_screen is not None
    assert updated_screen.status.value == "ACTIVE"


async def test_remote_action_requires_user_authentication(client: httpx.AsyncClient) -> None:
    response = await client.post(
        f"/api/v1/screens/{UUID(int=1)}/actions",
        json={"action": "PLAYBACK_PUSH"},
    )

    assert response.status_code == 401
