"""Integration tests for replacing playlist screen assignments atomically."""

import asyncio
from unittest.mock import AsyncMock, Mock
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi import FastAPI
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
from domain import Playlist, Screen, ScreenPlaylistAssignment, User
from drivers.routers.playlists.dependencies import get_screen_sync_state_repository

pytestmark = pytest.mark.integration

USER_ID = UUID("00000000-0000-0000-0000-000000000099")
OTHER_USER_ID = UUID("00000000-0000-0000-0000-000000000098")
AUTH_HEADERS = {"Authorization": "Bearer valid-access-token"}


async def test_bulk_assignment_assigns_reassigns_and_is_idempotent(
    client: httpx.AsyncClient,
    integration_session: AsyncSession,
) -> None:
    playlist_repo = SqlAlchemyPlaylistRepository(integration_session)
    assignment_repo = SqlAlchemyScreenPlaylistAssignmentRepository(integration_session)
    screen_repo = SqlAlchemyScreenRepository(integration_session)
    target_playlist = await playlist_repo.save(Playlist(user_id=USER_ID, name="Target"))
    other_playlist = await playlist_repo.save(Playlist(user_id=USER_ID, name="Other"))
    newly_assigned = await screen_repo.save(Screen(user_id=USER_ID, name="New screen"))
    reassigned = await screen_repo.save(Screen(user_id=USER_ID, name="Moved screen"))
    await assignment_repo.save(
        ScreenPlaylistAssignment(screen_id=reassigned.id, playlist_id=other_playlist.id)
    )
    await integration_session.commit()

    request_body = {"screen_ids": [str(newly_assigned.id), str(reassigned.id)]}
    response = await client.put(
        f"/api/v1/playlists/{target_playlist.id}/screens",
        headers=AUTH_HEADERS,
        json=request_body,
    )

    assert response.status_code == 200
    body = response.json()
    assert body["playlist_id"] == str(target_playlist.id)
    assert set(body["assigned_screen_ids"]) == {str(newly_assigned.id)}
    assert body["unassigned_screen_ids"] == []
    assert set(body["reassigned_screen_ids"]) == {str(reassigned.id)}
    assert {item["assignment_result"] for item in body["screen_sync"]} == {
        "ASSIGNED",
        "REASSIGNED",
    }
    assert {item["desired_revision"] for item in body["screen_sync"]} == {1}
    new_assignment = await assignment_repo.get_active_by_screen_id(newly_assigned.id)
    moved_assignment = await assignment_repo.get_active_by_screen_id(reassigned.id)
    assert new_assignment is not None and new_assignment.playlist_id == target_playlist.id
    assert moved_assignment is not None and moved_assignment.playlist_id == target_playlist.id
    assert len(await assignment_repo.list_by_screen_id(reassigned.id)) == 2

    repeated = await client.put(
        f"/api/v1/playlists/{target_playlist.id}/screens",
        headers=AUTH_HEADERS,
        json=request_body,
    )
    assert repeated.status_code == 200
    assert repeated.json()["assigned_screen_ids"] == []
    assert repeated.json()["unassigned_screen_ids"] == []
    assert repeated.json()["reassigned_screen_ids"] == []
    assert repeated.json()["screen_sync"] == []
    states = await SqlAlchemyScreenSyncStateRepository(integration_session).get_by_screen_id(
        newly_assigned.id
    )
    assert states is not None and states.desired_revision == 1

    emptied = await client.put(
        f"/api/v1/playlists/{target_playlist.id}/screens",
        headers=AUTH_HEADERS,
        json={"screen_ids": []},
    )
    assert emptied.status_code == 200
    assert set(emptied.json()["unassigned_screen_ids"]) == {
        str(newly_assigned.id),
        str(reassigned.id),
    }
    assert await assignment_repo.get_active_by_screen_id(newly_assigned.id) is None
    states = await SqlAlchemyScreenSyncStateRepository(integration_session).get_by_screen_id(
        newly_assigned.id
    )
    assert states is not None and states.desired_revision == 2


async def test_bulk_assignment_rejects_missing_and_cross_user_screens(
    client: httpx.AsyncClient,
    integration_session: AsyncSession,
) -> None:
    playlist = await SqlAlchemyPlaylistRepository(integration_session).save(
        Playlist(user_id=USER_ID, name="Owned playlist")
    )
    await SqlAlchemyUserRepository(integration_session).save(User(id=OTHER_USER_ID))
    foreign_screen = await SqlAlchemyScreenRepository(integration_session).save(
        Screen(user_id=OTHER_USER_ID, name="Foreign screen")
    )
    await integration_session.commit()

    for screen_id in (str(foreign_screen.id), str(uuid4())):
        response = await client.put(
            f"/api/v1/playlists/{playlist.id}/screens",
            headers=AUTH_HEADERS,
            json={"screen_ids": [screen_id]},
        )
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "INVALID_SCREEN_IDS"


async def test_concurrent_bulk_assignment_keeps_one_active_assignment(
    client: httpx.AsyncClient,
    integration_session: AsyncSession,
) -> None:
    playlist_repo = SqlAlchemyPlaylistRepository(integration_session)
    screen_repo = SqlAlchemyScreenRepository(integration_session)
    first_playlist = await playlist_repo.save(Playlist(user_id=USER_ID, name="First"))
    second_playlist = await playlist_repo.save(Playlist(user_id=USER_ID, name="Second"))
    screen = await screen_repo.save(Screen(user_id=USER_ID, name="Shared screen"))
    await integration_session.commit()

    first, second = await asyncio.gather(
        client.put(
            f"/api/v1/playlists/{first_playlist.id}/screens",
            headers=AUTH_HEADERS,
            json={"screen_ids": [str(screen.id)]},
        ),
        client.put(
            f"/api/v1/playlists/{second_playlist.id}/screens",
            headers=AUTH_HEADERS,
            json={"screen_ids": [str(screen.id)]},
        ),
    )

    assert first.status_code == second.status_code == 200
    active = await SqlAlchemyScreenPlaylistAssignmentRepository(
        integration_session
    ).get_active_by_screen_id(screen.id)
    assert active is not None
    assert active.playlist_id in {first_playlist.id, second_playlist.id}


async def test_bulk_assignment_rolls_back_when_sync_revision_update_fails(
    client: httpx.AsyncClient,
    api_app: FastAPI,
    integration_session: AsyncSession,
) -> None:
    playlist = await SqlAlchemyPlaylistRepository(integration_session).save(
        Playlist(user_id=USER_ID, name="Rollback playlist")
    )
    screen = await SqlAlchemyScreenRepository(integration_session).save(
        Screen(user_id=USER_ID, name="Rollback screen")
    )
    await integration_session.commit()

    broken_repository = Mock()
    broken_repository.increment_desired_revision = AsyncMock(
        side_effect=RuntimeError("simulated sync state failure")
    )
    api_app.dependency_overrides[get_screen_sync_state_repository] = lambda: broken_repository
    try:
        transport = httpx.ASGITransport(app=api_app, raise_app_exceptions=False)
        async with httpx.AsyncClient(
            transport=transport,
            base_url=str(client.base_url),
        ) as isolated_client:
            response = await isolated_client.put(
                f"/api/v1/playlists/{playlist.id}/screens",
                headers=AUTH_HEADERS,
                json={"screen_ids": [str(screen.id)]},
            )
    finally:
        api_app.dependency_overrides.pop(get_screen_sync_state_repository, None)

    assert response.status_code == 500
    assert (
        await SqlAlchemyScreenPlaylistAssignmentRepository(
            integration_session
        ).get_active_by_screen_id(screen.id)
        is None
    )
