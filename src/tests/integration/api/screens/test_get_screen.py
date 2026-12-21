"""Integration tests for retrieving screens and their active playlist."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from adapters.repositories.domain_repositories import (
    SqlAlchemyMediaAssetRepository,
    SqlAlchemyPlaylistRepository,
    SqlAlchemyScreenCredentialRepository,
    SqlAlchemyScreenPlaylistAssignmentRepository,
    SqlAlchemyScreenRepository,
    SqlAlchemyScreenSyncStateRepository,
)
from adapters.repositories.screen_playback_event_repository import (
    SqlAlchemyScreenPlaybackEventRepository,
)
from adapters.repositories.user_repository import SqlAlchemyUserRepository
from domain import (
    MediaAsset,
    Playlist,
    Screen,
    ScreenCredential,
    ScreenPlaybackEvent,
    ScreenPlaylistAssignment,
    ScreenSyncState,
    User,
)
from domain.value_object import MediaType, SyncStatus

pytestmark = pytest.mark.integration

USER_ID = UUID("00000000-0000-0000-0000-000000000099")
AUTH_HEADERS = {"Authorization": "Bearer valid-access-token"}
OTHER_USER_ID = UUID("00000000-0000-0000-0000-000000000098")


async def test_get_screen_returns_null_assigned_playlist_when_unassigned(
    client: httpx.AsyncClient,
    integration_session: AsyncSession,
) -> None:
    screen = await SqlAlchemyScreenRepository(integration_session).save(
        Screen(user_id=USER_ID, name="Unassigned screen")
    )
    await integration_session.commit()

    response = await client.get(f"/api/v1/screens/{screen.id}", headers=AUTH_HEADERS)

    assert response.status_code == 200
    assert response.json()["id"] == str(screen.id)
    assert response.json()["assigned_playlist"] is None
    assert response.json()["connection"]["status"] == "ACTIVE"
    assert response.json()["connection"]["realtime_status"] == "DISCONNECTED"
    assert response.json()["credential"]["status"] == "NEVER_ISSUED"
    assert response.json()["sync_state"] is None
    assert response.json()["latest_playback"] is None


async def test_get_screen_returns_active_assigned_playlist(
    client: httpx.AsyncClient,
    integration_session: AsyncSession,
) -> None:
    screen = await SqlAlchemyScreenRepository(integration_session).save(
        Screen(user_id=USER_ID, name="Assigned screen")
    )
    playlist = await SqlAlchemyPlaylistRepository(integration_session).save(
        Playlist(name="Lobby playlist", user_id=USER_ID, description="Lobby content")
    )
    await SqlAlchemyScreenPlaylistAssignmentRepository(integration_session).save(
        ScreenPlaylistAssignment(screen_id=screen.id, playlist_id=playlist.id)
    )
    await integration_session.commit()

    response = await client.get(f"/api/v1/screens/{screen.id}", headers=AUTH_HEADERS)

    assert response.status_code == 200
    assert response.json()["assigned_playlist"]["id"] == str(playlist.id)
    assert response.json()["assigned_playlist"]["name"] == "Lobby playlist"


async def test_get_screen_returns_connection_sync_credential_and_latest_playback_details(
    client: httpx.AsyncClient,
    integration_session: AsyncSession,
) -> None:
    screen_repository = SqlAlchemyScreenRepository(integration_session)
    screen = Screen(user_id=USER_ID, name="Diagnostics TV")
    played_at = datetime.now(UTC)
    screen.record_heartbeat(at=played_at)
    await screen_repository.save(screen)
    await SqlAlchemyScreenSyncStateRepository(integration_session).save(
        ScreenSyncState(
            screen_id=screen.id,
            desired_revision=12,
            applied_revision=10,
            sync_status=SyncStatus.SYNCING,
            last_sync_started_at=played_at,
        )
    )
    credential = ScreenCredential(screen_id=screen.id, credential_hash="only-hashed")
    await SqlAlchemyScreenCredentialRepository(integration_session).save(credential)
    media = await SqlAlchemyMediaAssetRepository(integration_session).save(
        MediaAsset(
            user_id=USER_ID,
            name="Summer Campaign",
            media_type=MediaType.IMAGE,
            mime_type="image/png",
            storage_path="users/example/summer.png",
            file_size=128,
            checksum="current-checksum",
        )
    )
    event = ScreenPlaybackEvent(
        screen_id=screen.id,
        event_id=uuid4(),
        playlist_id=uuid4(),
        playlist_item_id=uuid4(),
        media_asset_id=media.id,
        playlist_version=3,
        media_checksum="played-checksum",
        played_at=played_at,
    )
    await SqlAlchemyScreenPlaybackEventRepository(integration_session).save_many_idempotently(
        [event]
    )
    await integration_session.commit()

    response = await client.get(f"/api/v1/screens/{screen.id}", headers=AUTH_HEADERS)

    assert response.status_code == 200
    body = response.json()
    assert body["connection"]["status"] == "ACTIVE"
    assert body["connection"]["realtime_status"] == "DISCONNECTED"
    assert body["sync_state"]["desired_revision"] == 12
    assert body["sync_state"]["applied_revision"] == 10
    assert body["sync_state"]["display_status"] == "SYNCING"
    assert body["sync_state"]["sync_status"] == "SYNCING"
    assert body["credential"]["status"] == "ACTIVE"
    assert "credential_hash" not in body["credential"]
    assert body["latest_playback"]["event_id"] == str(event.event_id)
    assert body["latest_playback"]["completion_status"] == "INCOMPLETE"
    assert body["latest_playback"]["media"]["name"] == "Summer Campaign"
    assert body["latest_playback"]["media"]["media_url"].endswith("/media/users/example/summer.png")


async def test_get_screen_returns_not_found_for_unknown_or_unowned_screen(
    client: httpx.AsyncClient,
    integration_session: AsyncSession,
) -> None:
    await SqlAlchemyUserRepository(integration_session).save(User(id=OTHER_USER_ID))
    other_screen = await SqlAlchemyScreenRepository(integration_session).save(
        Screen(user_id=OTHER_USER_ID, name="Private screen")
    )
    await integration_session.commit()

    for screen_id in (uuid4(), other_screen.id):
        response = await client.get(f"/api/v1/screens/{screen_id}", headers=AUTH_HEADERS)
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "SCREEN_NOT_FOUND"


async def test_get_screen_requires_authentication(client: httpx.AsyncClient) -> None:
    response = await client.get(f"/api/v1/screens/{uuid4()}")

    assert response.status_code == 401
