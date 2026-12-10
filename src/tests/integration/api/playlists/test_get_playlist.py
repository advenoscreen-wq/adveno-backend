"""Integration tests for retrieving a playlist."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from adapters.repositories.media_asset_repository import SqlAlchemyMediaAssetRepository
from adapters.repositories.playlist_item_repository import SqlAlchemyPlaylistItemRepository
from adapters.repositories.playlist_repository import SqlAlchemyPlaylistRepository
from adapters.repositories.screen_playlist_assignment_repository import (
    SqlAlchemyScreenPlaylistAssignmentRepository,
)
from adapters.repositories.screen_repository import SqlAlchemyScreenRepository
from adapters.repositories.screen_sync_state_repository import (
    SqlAlchemyScreenSyncStateRepository,
)
from adapters.repositories.user_repository import SqlAlchemyUserRepository
from domain import (
    MediaAsset,
    Playlist,
    PlaylistItem,
    Screen,
    ScreenPlaylistAssignment,
    ScreenSyncState,
    User,
)
from domain.value_object import MediaType, SyncStatus

pytestmark = pytest.mark.integration

USER_ID = UUID("00000000-0000-0000-0000-000000000099")
AUTH_HEADERS = {"Authorization": "Bearer valid-access-token"}
OTHER_USER_ID = UUID("00000000-0000-0000-0000-000000000098")


async def test_get_playlist_returns_owned_playlist(
    client: httpx.AsyncClient,
    integration_session: AsyncSession,
) -> None:
    playlist = Playlist(name="Saved playlist", user_id=USER_ID, description="For lobby")
    await SqlAlchemyPlaylistRepository(integration_session).save(playlist)
    await integration_session.commit()

    response = await client.get(
        f"/api/v1/playlists/{playlist.id}",
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 200
    assert response.json()["id"] == str(playlist.id)
    assert response.json()["name"] == "Saved playlist"
    assert response.json()["items"] == []
    assert response.json()["assigned_screens"] == []
    assert response.json()["assigned_screen_count"] == 0
    assert response.json()["total_duration_seconds"] == 0


async def test_get_playlist_returns_ordered_media_and_active_screen_details(
    client: httpx.AsyncClient,
    integration_session: AsyncSession,
) -> None:
    playlist = await SqlAlchemyPlaylistRepository(integration_session).save(
        Playlist(name="Lobby playlist", user_id=USER_ID)
    )
    media = await SqlAlchemyMediaAssetRepository(integration_session).save(
        MediaAsset(
            user_id=USER_ID,
            name="Lobby video",
            media_type=MediaType.VIDEO,
            mime_type="video/mp4",
            storage_path=f"users/{USER_ID}/folder/video.mp4",
            file_size=4096,
            checksum="b" * 64,
            width=1920,
            height=1080,
            duration_seconds=35,
        )
    )
    playlist_item = await SqlAlchemyPlaylistItemRepository(integration_session).save(
        PlaylistItem(
            playlist_id=playlist.id,
            media_asset_id=media.id,
            position=1,
            duration_seconds=30,
        )
    )
    screen = await SqlAlchemyScreenRepository(integration_session).save(
        Screen(
            user_id=USER_ID,
            name="Lobby TV",
            screen_code="LOB-002",
            device_model="Android TV",
            app_version="2.0",
            last_seen_at=datetime.now(UTC),
        )
    )
    await SqlAlchemyScreenPlaylistAssignmentRepository(integration_session).save(
        ScreenPlaylistAssignment(screen_id=screen.id, playlist_id=playlist.id)
    )
    await SqlAlchemyScreenSyncStateRepository(integration_session).save(
        ScreenSyncState(
            screen_id=screen.id,
            desired_revision=4,
            applied_revision=3,
            sync_status=SyncStatus.PENDING,
        )
    )
    await integration_session.commit()

    response = await client.get(
        f"/api/v1/playlists/{playlist.id}",
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total_duration_seconds"] == 35
    assert body["assigned_screen_count"] == 1
    assert body["items"] == [
        {
            "id": str(playlist_item.id),
            "media_asset_id": str(media.id),
            "media_name": "Lobby video",
            "media_type": "VIDEO",
            "mime_type": "video/mp4",
            "media_url": "https://project.supabase.co/storage/v1/object/public/media/"
            f"users/{USER_ID}/folder/video.mp4",
            "thumbnail_url": None,
            "file_size": 4096,
            "media_duration_seconds": 35,
            "width": 1920,
            "height": 1080,
            "position": 1,
            "duration_seconds": 30,
        }
    ]
    assert body["assigned_screens"][0] == {
        "screen_id": str(screen.id),
        "screen_name": "Lobby TV",
        "screen_code": "LOB-002",
        "device_model": "Android TV",
        "app_version": "2.0",
        "last_seen_at": body["assigned_screens"][0]["last_seen_at"],
        "connection_status": "ACTIVE",
        "sync_status": "PENDING",
        "display_status": "SYNC_REQUIRED",
        "desired_revision": 4,
        "applied_revision": 3,
    }


async def test_get_playlist_returns_not_found_for_missing_or_unowned_playlist(
    client: httpx.AsyncClient,
    integration_session: AsyncSession,
) -> None:
    await SqlAlchemyUserRepository(integration_session).save(User(id=OTHER_USER_ID))
    other_user_playlist = Playlist(name="Private", user_id=OTHER_USER_ID)
    await SqlAlchemyPlaylistRepository(integration_session).save(other_user_playlist)
    await integration_session.commit()

    for playlist_id in (uuid4(), other_user_playlist.id):
        response = await client.get(
            f"/api/v1/playlists/{playlist_id}",
            headers=AUTH_HEADERS,
        )

        assert response.status_code == 404
        assert response.json()["error"]["code"] == "PLAYLIST_NOT_FOUND"


async def test_get_playlist_requires_authentication(client: httpx.AsyncClient) -> None:
    response = await client.get(f"/api/v1/playlists/{uuid4()}")

    assert response.status_code == 401
