"""Tests for updating media files and their checksums."""

from unittest.mock import Mock
from uuid import uuid4

import pytest

from application.use_cases.media.commands import UpdateMediaAndSyncCommand
from application.use_cases.media.update_media_and_sync_use_case import UpdateMediaAndSyncUseCase
from domain import MediaAsset
from domain.value_object import MediaType
from ports.services.storage_service import StoredObjectInfo


@pytest.mark.asyncio
async def test_replacement_uses_verified_sha256_and_actual_file_metadata(
    update_media_and_sync_use_case: UpdateMediaAndSyncUseCase,
    media_asset_repo: Mock,
    playlist_item_repo: Mock,
    storage_service: Mock,
) -> None:
    user_id = uuid4()
    media = MediaAsset(
        user_id=user_id,
        name="Old image",
        media_type=MediaType.IMAGE,
        mime_type="image/png",
        storage_path=f"users/{user_id}/old/image.png",
        file_size=512,
        checksum="f" * 64,
    )
    media_asset_repo.get_by_id.return_value = media
    playlist_item_repo.list_by_media_asset_id.return_value = []
    storage_service.inspect_object.return_value = StoredObjectInfo(
        size=4096,
        mime_type="image/png",
        checksum="1" * 64,
        width=800,
        height=600,
    )

    result = await update_media_and_sync_use_case(
        UpdateMediaAndSyncCommand(
            media_id=media.id,
            user_id=user_id,
            is_replaced=True,
            name="New image",
            media_type=MediaType.IMAGE,
            mime_type="image/png",
            storage_path=f"users/{user_id}/new/image.png",
            file_size=1,
            width=800,
            height=600,
        )
    )

    assert result.media.checksum == "1" * 64
    assert result.media.file_size == 4096
    assert (result.media.width, result.media.height) == (800, 600)
    assert result.media.checksum != "f" * 64


@pytest.mark.asyncio
async def test_video_replacement_uses_validated_container_duration(
    update_media_and_sync_use_case: UpdateMediaAndSyncUseCase,
    media_asset_repo: Mock,
    playlist_item_repo: Mock,
    storage_service: Mock,
) -> None:
    user_id = uuid4()
    media = MediaAsset(
        user_id=user_id,
        name="Old video",
        media_type=MediaType.VIDEO,
        mime_type="video/mp4",
        storage_path=f"users/{user_id}/old/video.mp4",
        file_size=4096,
        checksum="2" * 64,
        duration_seconds=10,
    )
    media_asset_repo.get_by_id.return_value = media
    playlist_item_repo.list_by_media_asset_id.return_value = []
    storage_service.inspect_object.return_value = StoredObjectInfo(
        size=8192,
        mime_type="video/mp4",
        checksum="3" * 64,
        duration_seconds=31,
    )

    result = await update_media_and_sync_use_case(
        UpdateMediaAndSyncCommand(
            media_id=media.id,
            user_id=user_id,
            is_replaced=True,
            name="Updated video",
            media_type=MediaType.VIDEO,
            mime_type="video/mp4",
            storage_path=f"users/{user_id}/new/video.mp4",
            file_size=8192,
            width=1920,
            height=1080,
            duration_seconds=31,
        )
    )

    assert result.media.duration_seconds == 31
    assert result.media.width == 1920
    assert result.media.height == 1080
    assert result.media.checksum == "3" * 64
