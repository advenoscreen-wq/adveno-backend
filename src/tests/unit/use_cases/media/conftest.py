"""Fixtures for media use case tests."""

from unittest.mock import Mock

import pytest

from application.use_cases.media.create_media_asset_use_case import CreateMediaAssetUseCase
from application.use_cases.media.delete_media_asset_use_case import DeleteMediaAssetUseCase
from application.use_cases.media.get_media_asset_use_case import GetMediaAssetUseCase
from application.use_cases.media.list_media_assets_use_case import ListMediaAssetsUseCase
from application.use_cases.media.update_media_and_sync_use_case import UpdateMediaAndSyncUseCase


@pytest.fixture
def create_media_asset_use_case(
    media_asset_repo: Mock, storage_service: Mock
) -> CreateMediaAssetUseCase:
    return CreateMediaAssetUseCase(
        repository=media_asset_repo,
        storage_service=storage_service,
        bucket="media",
    )


@pytest.fixture
def list_media_assets_use_case(
    media_asset_repo: Mock, storage_service: Mock
) -> ListMediaAssetsUseCase:
    return ListMediaAssetsUseCase(
        repository=media_asset_repo,
        storage_service=storage_service,
        bucket="media",
    )


@pytest.fixture
def get_media_asset_use_case(media_asset_repo: Mock, storage_service: Mock) -> GetMediaAssetUseCase:
    return GetMediaAssetUseCase(
        repository=media_asset_repo,
        storage_service=storage_service,
        bucket="media",
    )


@pytest.fixture
def update_media_and_sync_use_case(
    media_asset_repo: Mock,
    playlist_item_repo: Mock,
    playlist_write_repo: Mock,
    screen_assignment_repo: Mock,
    screen_sync_state_repo: Mock,
    storage_service: Mock,
) -> UpdateMediaAndSyncUseCase:
    return UpdateMediaAndSyncUseCase(
        media_repository=media_asset_repo,
        playlist_item_repository=playlist_item_repo,
        playlist_repository=playlist_write_repo,
        assignment_repository=screen_assignment_repo,
        sync_state_repository=screen_sync_state_repo,
        storage_service=storage_service,
        bucket="media",
    )


@pytest.fixture
def delete_media_asset_use_case(
    media_asset_repo: Mock,
    playlist_item_repo: Mock,
    playlist_write_repo: Mock,
    screen_assignment_repo: Mock,
    screen_sync_state_repo: Mock,
    storage_service: Mock,
) -> DeleteMediaAssetUseCase:
    return DeleteMediaAssetUseCase(
        media_repository=media_asset_repo,
        playlist_item_repository=playlist_item_repo,
        playlist_repository=playlist_write_repo,
        assignment_repository=screen_assignment_repo,
        sync_state_repository=screen_sync_state_repo,
        storage_service=storage_service,
        bucket="media",
    )
