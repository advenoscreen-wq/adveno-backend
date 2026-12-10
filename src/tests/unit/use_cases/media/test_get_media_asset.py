"""Tests for media details and no-history analytics behavior."""

from datetime import UTC, datetime
from unittest.mock import Mock
from uuid import uuid4

import pytest

from application.exceptions.media import MediaNotFoundError
from application.use_cases.media.get_media_asset_use_case import GetMediaAssetUseCase
from domain import MediaAsset
from domain.value_object import MediaType
from ports.repositories.media_asset_repository import MediaPlaybackAnalytics, MediaScreenUsage


@pytest.mark.asyncio
async def test_get_media_returns_empty_analytics_and_live_screen_status(
    get_media_asset_use_case: GetMediaAssetUseCase,
    media_asset_repo: Mock,
) -> None:
    user_id = uuid4()
    media = MediaAsset(
        user_id=user_id,
        name="Lobby image",
        media_type=MediaType.IMAGE,
        mime_type="image/png",
        storage_path=f"users/{user_id}/lobby/image.png",
        file_size=2048,
        checksum="d" * 64,
    )
    now = datetime.now(UTC)
    media_asset_repo.get_by_id.return_value = media
    media_asset_repo.get_playlist_usage.return_value = []
    media_asset_repo.get_screen_usage.return_value = [
        MediaScreenUsage(
            screen_id=uuid4(),
            screen_name="Lobby TV",
            screen_code="IRS-001",
            device_model="Android TV",
            app_version="1.0.0",
            status="ACTIVE",
            last_seen_at=now,
            sync_status="SYNCED",
            desired_revision=1,
            applied_revision=1,
        )
    ]
    media_asset_repo.get_playback_analytics.return_value = MediaPlaybackAnalytics(
        total_plays=0,
        weekly_growth_percentage=None,
        last_played_at=None,
        last_played_screen_name=None,
    )

    result = await get_media_asset_use_case(media_id=media.id, user_id=user_id)

    assert result.analytics.total_plays == 0
    assert result.analytics.weekly_growth_percentage is None
    assert result.analytics.last_played_at is None
    assert result.analytics.last_played_screen_name is None
    assert result.screens[0].connection_status.value == "ACTIVE"


@pytest.mark.asyncio
async def test_get_media_returns_public_thumbnail_url_when_available(
    get_media_asset_use_case: GetMediaAssetUseCase,
    media_asset_repo: Mock,
    storage_service: Mock,
) -> None:
    user_id = uuid4()
    media = MediaAsset(
        user_id=user_id,
        name="Lobby video",
        media_type=MediaType.VIDEO,
        mime_type="video/mp4",
        storage_path=f"users/{user_id}/video.mp4",
        thumbnail_path=f"users/{user_id}/thumbnail.jpg",
        file_size=2048,
        checksum="f" * 64,
        duration_seconds=10,
    )
    media_asset_repo.get_by_id.return_value = media
    media_asset_repo.get_playlist_usage.return_value = []
    media_asset_repo.get_screen_usage.return_value = []
    media_asset_repo.get_playback_analytics.return_value = MediaPlaybackAnalytics(
        total_plays=0,
        weekly_growth_percentage=None,
        last_played_at=None,
        last_played_screen_name=None,
    )
    storage_service.get_public_url.side_effect = lambda *, bucket, object_path: (
        f"https://storage.example/{object_path}"
    )

    result = await get_media_asset_use_case(media_id=media.id, user_id=user_id)

    assert result.thumbnail_url == f"https://storage.example/{media.thumbnail_path}"


@pytest.mark.asyncio
async def test_get_media_returns_not_found_for_deleted_asset(
    get_media_asset_use_case: GetMediaAssetUseCase,
    media_asset_repo: Mock,
) -> None:
    media = MediaAsset(
        user_id=uuid4(),
        name="Deleted asset",
        media_type=MediaType.IMAGE,
        mime_type="image/png",
        storage_path="users/u/deleted/image.png",
        file_size=1,
        checksum="e" * 64,
    )
    media.mark_as_deleted()
    media_asset_repo.get_by_id.return_value = media

    with pytest.raises(MediaNotFoundError):
        await get_media_asset_use_case(media_id=media.id, user_id=media.user_id)
