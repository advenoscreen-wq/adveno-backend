"""Tests for registering uploaded media objects."""

from unittest.mock import Mock
from uuid import uuid4

import pytest

from application.exceptions.media import InvalidMediaFileError
from application.exceptions.storage import UploadedObjectNotFoundError
from application.use_cases.media.commands import CreateMediaAssetCommand
from application.use_cases.media.create_media_asset_use_case import CreateMediaAssetUseCase
from domain.value_object import MediaType
from ports.services.storage_service import StoredObjectInfo


@pytest.mark.asyncio
async def test_create_media_persists_storage_checksum_and_verified_metadata(
    create_media_asset_use_case: CreateMediaAssetUseCase,
    media_asset_repo: Mock,
    storage_service: Mock,
) -> None:
    user_id = uuid4()
    result = await create_media_asset_use_case(
        CreateMediaAssetCommand(
            user_id=user_id,
            name="Welcome screen",
            media_type=MediaType.IMAGE,
            mime_type="image/png",
            storage_path=f"users/{user_id}/file-id/welcome.png",
            file_size=10,
            width=1920,
            height=1080,
        )
    )

    saved = media_asset_repo.save.await_args.args[0]
    assert saved.checksum == "a" * 64
    assert saved.file_size == 2048
    assert (saved.width, saved.height) == (1920, 1080)
    assert result.media.id == saved.id
    storage_service.inspect_object.assert_awaited_once_with(
        bucket="media",
        object_path=f"users/{user_id}/file-id/welcome.png",
        max_size=50 * 1024 * 1024,
    )


@pytest.mark.asyncio
async def test_create_media_rejects_metadata_that_disagrees_with_uploaded_file(
    create_media_asset_use_case: CreateMediaAssetUseCase,
    media_asset_repo: Mock,
    storage_service: Mock,
) -> None:
    user_id = uuid4()
    storage_service.inspect_object.return_value = StoredObjectInfo(
        size=2048,
        mime_type="image/jpeg",
        checksum="b" * 64,
        width=100,
        height=200,
    )

    with pytest.raises(InvalidMediaFileError):
        await create_media_asset_use_case(
            CreateMediaAssetCommand(
                user_id=user_id,
                name="Incorrect metadata",
                media_type=MediaType.IMAGE,
                mime_type="image/png",
                storage_path=f"users/{user_id}/file-id/image.png",
                file_size=1,
                width=100,
                height=200,
            )
        )

    media_asset_repo.save.assert_not_awaited()


@pytest.mark.asyncio
async def test_create_media_does_not_register_missing_storage_object(
    create_media_asset_use_case: CreateMediaAssetUseCase,
    media_asset_repo: Mock,
    storage_service: Mock,
) -> None:
    storage_service.inspect_object.side_effect = UploadedObjectNotFoundError()
    user_id = uuid4()

    with pytest.raises(UploadedObjectNotFoundError):
        await create_media_asset_use_case(
            CreateMediaAssetCommand(
                user_id=user_id,
                name="Missing upload",
                media_type=MediaType.IMAGE,
                mime_type="image/png",
                storage_path=f"users/{user_id}/file-id/missing.png",
                file_size=1,
            )
        )

    media_asset_repo.save.assert_not_awaited()
