"""Integration tests for listing the authenticated user's screens."""

from uuid import UUID

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from adapters.repositories.playlist_repository import SqlAlchemyPlaylistRepository
from adapters.repositories.screen_playlist_assignment_repository import (
    SqlAlchemyScreenPlaylistAssignmentRepository,
)
from adapters.repositories.screen_repository import SqlAlchemyScreenRepository
from adapters.repositories.screen_sync_state_repository import (
    SqlAlchemyScreenSyncStateRepository,
)
from adapters.repositories.user_repository import SqlAlchemyUserRepository
from domain import Playlist, Screen, ScreenPlaylistAssignment, ScreenSyncState, User
from domain.value_object import SyncStatus

pytestmark = pytest.mark.integration

USER_ID = UUID("00000000-0000-0000-0000-000000000099")
OTHER_USER_ID = UUID("00000000-0000-0000-0000-000000000098")
AUTH_HEADERS = {"Authorization": "Bearer valid-access-token"}


async def test_list_screens_returns_only_current_user_screens_with_pagination(
    client: httpx.AsyncClient,
    integration_session: AsyncSession,
) -> None:
    repository = SqlAlchemyScreenRepository(integration_session)
    for index in range(3):
        await repository.save(Screen(user_id=USER_ID, name=f"Screen {index}"))
    await SqlAlchemyUserRepository(integration_session).save(User(id=OTHER_USER_ID))
    await repository.save(Screen(user_id=OTHER_USER_ID, name="Private screen"))
    await integration_session.commit()
    expected_page = await repository.list_by_user_id(USER_ID, offset=1, limit=1)

    response = await client.get(
        "/api/v1/screens",
        headers=AUTH_HEADERS,
        params={"page": 2, "limit": 1},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total_items"] == 3
    assert body["total_pages"] == 3
    assert body["has_next"] is True
    assert body["has_prev"] is True
    assert [item["id"] for item in body["items"]] == [str(expected_page[0].id)]
    assert body["items"][0]["realtime_status"] == "DISCONNECTED"


async def test_list_screens_requires_authentication(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/v1/screens")

    assert response.status_code == 401


async def test_list_screens_filters_names_case_insensitively(
    client: httpx.AsyncClient,
    integration_session: AsyncSession,
) -> None:
    repository = SqlAlchemyScreenRepository(integration_session)
    await repository.save(Screen(user_id=USER_ID, name="Lobby Display"))
    await repository.save(Screen(user_id=USER_ID, name="Meeting Room"))
    await integration_session.commit()

    response = await client.get(
        "/api/v1/screens",
        headers=AUTH_HEADERS,
        params={"filter_by_name": "lObBy"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total_items"] == 1
    assert [screen["name"] for screen in body["items"]] == ["Lobby Display"]


async def test_list_screens_includes_assignment_and_sync_card_data(
    client: httpx.AsyncClient,
    integration_session: AsyncSession,
) -> None:
    screen_repository = SqlAlchemyScreenRepository(integration_session)
    screen = await screen_repository.save(Screen(user_id=USER_ID, name="Reception Main TV"))
    playlist = await SqlAlchemyPlaylistRepository(integration_session).save(
        Playlist(user_id=USER_ID, name="Summer Promo Loop", version=2)
    )
    await SqlAlchemyScreenPlaylistAssignmentRepository(integration_session).save(
        ScreenPlaylistAssignment(screen_id=screen.id, playlist_id=playlist.id)
    )
    await SqlAlchemyScreenSyncStateRepository(integration_session).save(
        ScreenSyncState(
            screen_id=screen.id,
            desired_revision=84,
            applied_revision=84,
            sync_status=SyncStatus.SYNCED,
        )
    )
    await integration_session.commit()

    response = await client.get("/api/v1/screens", headers=AUTH_HEADERS)

    assert response.status_code == 200
    [item] = response.json()["items"]
    assert item["assigned_playlist"] == {
        "id": str(playlist.id),
        "name": "Summer Promo Loop",
        "version": 2,
    }
    assert item["sync_state"]["desired_revision"] == 84
    assert item["sync_state"]["applied_revision"] == 84
    assert item["sync_state"]["display_status"] == "SYNCED"
    assert item["sync_state"]["sync_status"] == "SYNCED"


async def test_list_screens_filters_by_active_inactive_and_sync_error(
    client: httpx.AsyncClient,
    integration_session: AsyncSession,
) -> None:
    screen_repository = SqlAlchemyScreenRepository(integration_session)
    await screen_repository.save(Screen(user_id=USER_ID, name="Active Screen"))
    inactive = Screen(user_id=USER_ID, name="Inactive Screen")
    inactive.deactivate()
    await screen_repository.save(inactive)
    failed = await screen_repository.save(Screen(user_id=USER_ID, name="Failed Sync Screen"))
    failed_state = ScreenSyncState(screen_id=failed.id)
    failed_state.mark_sync_failed("Timeout")
    await SqlAlchemyScreenSyncStateRepository(integration_session).save(failed_state)
    await integration_session.commit()

    for filter_value, expected_name in (
        ("active", "Active Screen"),
        ("inactive", "Inactive Screen"),
        ("sync_error", "Failed Sync Screen"),
    ):
        response = await client.get(
            "/api/v1/screens",
            headers=AUTH_HEADERS,
            params={"filter_by_status": filter_value},
        )

        assert response.status_code == 200
        assert [item["name"] for item in response.json()["items"]] == [expected_name]
