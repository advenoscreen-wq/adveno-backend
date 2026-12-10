"""Tests for aggregate media listing behavior."""

from unittest.mock import Mock
from uuid import uuid4

import pytest

from application.use_cases.media.list_media_assets_use_case import ListMediaAssetsUseCase
from domain import MediaAsset
from domain.value_object import MediaType
from ports.repositories.media_asset_repository import MediaAssetUsage


@pytest.mark.asyncio
async def test_list_media_applies_filters_and_returns_usage_counts(
    list_media_assets_use_case: ListMediaAssetsUseCase,
    media_asset_repo: Mock,
) -> None:
    user_id = uuid4()
    media = MediaAsset(
        user_id=user_id,
        name="Summer Campaign",
        media_type=MediaType.IMAGE,
        mime_type="image/png",
        storage_path=f"users/{user_id}/campaign/summer.png",
        file_size=2048,
        checksum="c" * 64,
        thumbnail_path=f"users/{user_id}/campaign/thumbnail.jpg",
    )
    media_asset_repo.list_usage_by_user_id.return_value = (
        [MediaAssetUsage(media, playlist_count=2, screen_count=3, play_count=19)],
        1,
    )

    result = await list_media_assets_use_case(
        user_id=user_id,
        filter_by_name=" summer ",
        media_type="IMAGE",
        in_use=True,
        sort="size_desc",
        page=2,
        limit=10,
    )

    media_asset_repo.list_usage_by_user_id.assert_awaited_once_with(
        user_id,
        filter_by_name="summer",
        media_type="IMAGE",
        in_use=True,
        sort="size_desc",
        offset=10,
        limit=10,
    )
    assert result.items[0].playlist_count == 2
    assert result.items[0].screen_count == 3
    assert result.items[0].play_count == 19
    assert result.items[0].thumbnail_url == "https://storage.example/public/media.png"
    assert result.total_items == 1
    assert result.total_pages == 1
