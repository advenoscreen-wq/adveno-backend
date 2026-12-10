"""Integration tests for paginated playlist listing and filtering."""

from datetime import UTC, datetime
from uuid import UUID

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
from adapters.repositories.user_repository import SqlAlchemyUserRepository
from domain import MediaAsset, Playlist, PlaylistItem, Screen, ScreenPlaylistAssignment, User
from domain.value_object import MediaType

pytestmark = pytest.mark.integration

USER_ID = UUID("00000000-0000-0000-0000-000000000099")
AUTH_HEADERS = {"Authorization": "Bearer valid-access-token"}
OTHER_USER_ID = UUID("00000000-0000-0000-0000-000000000098")


async def test_list_playlists_filters_name_and_description_for_current_user(
    client: httpx.AsyncClient,
    integration_session: AsyncSession,
) -> None:
    repository = SqlAlchemyPlaylistRepository(integration_session)
    await repository.save(Playlist(name="Keyword name", user_id=USER_ID))
    await repository.save(
        Playlist(name="Another playlist", description="Has keyword here", user_id=USER_ID)
    )
    await repository.save(Playlist(name="Unrelated", user_id=USER_ID))
    await SqlAlchemyUserRepository(integration_session).save(User(id=OTHER_USER_ID))
    await repository.save(Playlist(name="Keyword private", user_id=OTHER_USER_ID))
    await integration_session.commit()

    response = await client.get(
        "/api/v1/playlists",
        headers=AUTH_HEADERS,
        params={"filter_by_title": "keyword"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total_items"] == 2
    assert body["total_pages"] == 1
    assert len(body["items"]) == 2
    assert {item["name"] for item in body["items"]} == {
        "Keyword name",
        "Another playlist",
    }


async def test_list_playlists_returns_requested_page(
    client: httpx.AsyncClient,
    integration_session: AsyncSession,
) -> None:
    repository = SqlAlchemyPlaylistRepository(integration_session)
    for index in range(3):
        await repository.save(Playlist(name=f"Playlist {index}", user_id=USER_ID))
    await integration_session.commit()
    all_playlists = await repository.list_by_user_id(USER_ID, offset=0, limit=10)
    expected_page = sorted(
        all_playlists,
        key=lambda playlist: (playlist.updated_at, playlist.id),
        reverse=True,
    )[2:4]

    response = await client.get(
        "/api/v1/playlists",
        headers=AUTH_HEADERS,
        params={"page": 2, "limit": 2},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total_items"] == 3
    assert body["total_pages"] == 2
    assert body["page"] == 2
    assert body["limit"] == 2
    assert body["has_next"] is False
    assert body["has_prev"] is True
    assert [item["id"] for item in body["items"]] == [
        str(playlist.id) for playlist in expected_page
    ]


async def test_list_playlists_requires_authentication(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/v1/playlists")

    assert response.status_code == 401


async def test_list_playlists_filters_assignments_and_includes_media_and_screen_summaries(
    client: httpx.AsyncClient,
    integration_session: AsyncSession,
) -> None:
    playlist_repo = SqlAlchemyPlaylistRepository(integration_session)
    playlist_item_repo = SqlAlchemyPlaylistItemRepository(integration_session)
    media_repo = SqlAlchemyMediaAssetRepository(integration_session)
    assignment_repo = SqlAlchemyScreenPlaylistAssignmentRepository(integration_session)
    screen_repo = SqlAlchemyScreenRepository(integration_session)
    assigned_playlist = await playlist_repo.save(
        Playlist(name="Assigned media", user_id=USER_ID, description="has an item")
    )
    empty_playlist = await playlist_repo.save(Playlist(name="Empty media", user_id=USER_ID))
    image = await media_repo.save(
        MediaAsset(
            user_id=USER_ID,
            name="Lobby poster",
            media_type=MediaType.IMAGE,
            mime_type="image/png",
            storage_path=f"users/{USER_ID}/folder/poster.png",
            file_size=2048,
            checksum="a" * 64,
            width=1920,
            height=1080,
        )
    )
    playlist_item = await playlist_item_repo.save(
        PlaylistItem(
            playlist_id=assigned_playlist.id,
            media_asset_id=image.id,
            position=1,
            duration_seconds=20,
        )
    )
    screen = await screen_repo.save(
        Screen(
            user_id=USER_ID,
            name="Lobby TV",
            screen_code="LOB-001",
            last_seen_at=datetime.now(UTC),
        )
    )
    await assignment_repo.save(
        ScreenPlaylistAssignment(screen_id=screen.id, playlist_id=assigned_playlist.id)
    )
    await integration_session.commit()

    assigned_response = await client.get(
        "/api/v1/playlists",
        headers=AUTH_HEADERS,
        params={"assigned": "true", "sort": "name_asc"},
    )
    unassigned_response = await client.get(
        "/api/v1/playlists",
        headers=AUTH_HEADERS,
        params={"assigned": "false"},
    )

    assert assigned_response.status_code == unassigned_response.status_code == 200
    [item] = assigned_response.json()["items"]
    assert item["id"] == str(assigned_playlist.id)
    assert item["updated_at"]
    assert item["assigned_screen_count"] == 1
    assert item["total_duration_seconds"] == 20
    assert item["assigned_screens"] == [
        {"screen_id": str(screen.id), "screen_name": "Lobby TV", "screen_code": "LOB-001"}
    ]
    assert item["items"] == [
        {
            "id": str(playlist_item.id),
            "media_asset_id": str(image.id),
            "media_name": "Lobby poster",
            "media_type": "IMAGE",
            "mime_type": "image/png",
            "media_url": "https://project.supabase.co/storage/v1/object/public/media/"
            f"users/{USER_ID}/folder/poster.png",
            "thumbnail_url": None,
            "media_duration_seconds": None,
            "width": 1920,
            "height": 1080,
            "position": 1,
            "duration_seconds": 20,
        }
    ]
    assert [item["id"] for item in unassigned_response.json()["items"]] == [str(empty_playlist.id)]
