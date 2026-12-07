"""Tests for safe media soft deletion."""

from unittest.mock import Mock
from uuid import UUID, uuid4

import pytest

from application.exceptions.media import MediaInUseError
from application.use_cases.media.commands import DeleteMediaAssetCommand
from application.use_cases.media.delete_media_asset_use_case import DeleteMediaAssetUseCase
from domain import MediaAsset
from domain.value_object import MediaType


def owned_media(user_id: UUID) -> MediaAsset:
    return MediaAsset(
        user_id=user_id,
        name="Campaign image",
        media_type=MediaType.IMAGE,
        mime_type="image/png",
        storage_path=f"users/{user_id}/campaign/image.png",
        file_size=1024,
        checksum="4" * 64,
    )


@pytest.mark.asyncio
async def test_delete_without_force_rejects_referenced_media(
    delete_media_asset_use_case: DeleteMediaAssetUseCase,
    media_asset_repo: Mock,
    storage_service: Mock,
) -> None:
    user_id = uuid4()
    media = owned_media(user_id)
    media_asset_repo.get_by_id.return_value = media
    media_asset_repo.list_playlist_ids_by_media_asset_id.return_value = [uuid4()]

    with pytest.raises(MediaInUseError):
        await delete_media_asset_use_case(
            DeleteMediaAssetCommand(
                media_id=media.id,
                user_id=user_id,
                access_token="owner-token",
            )
        )

    storage_service.delete_object.assert_not_awaited()
    media_asset_repo.update.assert_not_awaited()


@pytest.mark.asyncio
async def test_force_delete_soft_deletes_media_and_updates_affected_records(
    delete_media_asset_use_case: DeleteMediaAssetUseCase,
    media_asset_repo: Mock,
    playlist_item_repo: Mock,
    playlist_write_repo: Mock,
    screen_assignment_repo: Mock,
    screen_sync_state_repo: Mock,
    storage_service: Mock,
) -> None:
    user_id = uuid4()
    media = owned_media(user_id)
    playlist_id = uuid4()
    screen_id = uuid4()
    media_asset_repo.get_by_id.return_value = media
    media_asset_repo.list_playlist_ids_by_media_asset_id.return_value = [playlist_id]
    screen_assignment_repo.list_active_by_playlist_ids.return_value = [Mock(screen_id=screen_id)]

    result = await delete_media_asset_use_case(
        DeleteMediaAssetCommand(
            media_id=media.id,
            user_id=user_id,
            access_token="owner-token",
            force=True,
        )
    )

    assert media.status.value == "DELETED"
    media_asset_repo.update.assert_awaited_once_with(media)
    playlist_item_repo.delete_media_from_playlists.assert_awaited_once_with(media.id, [playlist_id])
    playlist_write_repo.increment_versions.assert_awaited_once_with([playlist_id])
    screen_sync_state_repo.increment_desired_revision.assert_awaited_once_with(screen_id)
    storage_service.delete_object.assert_awaited_once_with(
        bucket="media",
        object_path=media.storage_path,
        access_token="owner-token",
    )
    assert result.affected_playlist_count == 1
    assert result.affected_screen_count == 1
