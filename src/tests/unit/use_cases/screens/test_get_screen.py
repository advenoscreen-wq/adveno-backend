"""Tests for screen detail aggregation."""

from datetime import UTC, datetime, timedelta
from unittest.mock import Mock
from uuid import uuid4

import pytest

from application.exceptions.screen import ScreenNotFoundError
from application.use_cases.screens.get_screen_use_case import GetScreenUseCase
from domain import (
    MediaAsset,
    Playlist,
    Screen,
    ScreenCredential,
    ScreenPlaybackEvent,
    ScreenSyncState,
)
from domain.value_object import MediaType, SyncStatus


@pytest.mark.asyncio
async def test_get_screen_includes_related_diagnostics_and_public_media_url(
    get_screen_use_case: GetScreenUseCase,
    screen_repo: Mock,
    playlist_repo: Mock,
    storage_service: Mock,
) -> None:
    user_id = uuid4()
    screen = Screen(user_id=user_id, name="Reception TV", last_seen_at=datetime.now(UTC))
    playlist = Playlist(user_id=user_id, name="Summer Playlist")
    sync_state = ScreenSyncState(
        screen_id=screen.id,
        desired_revision=5,
        applied_revision=4,
        sync_status=SyncStatus.SYNCING,
    )
    credential = ScreenCredential(screen_id=screen.id, credential_hash="hash")
    media = MediaAsset(
        user_id=user_id,
        name="Summer Campaign",
        media_type=MediaType.IMAGE,
        mime_type="image/png",
        storage_path="users/example/summer.png",
        file_size=20,
        checksum="checksum",
    )
    event = ScreenPlaybackEvent(
        screen_id=screen.id,
        event_id=uuid4(),
        playlist_id=playlist.id,
        playlist_item_id=uuid4(),
        media_asset_id=media.id,
        playlist_version=playlist.version,
        media_checksum=media.checksum,
        played_at=datetime.now(UTC),
    )
    screen_repo.get_detail_by_id.return_value = (
        screen,
        playlist,
        sync_state,
        credential,
        event,
        media,
    )
    playlist_repo.get_by_id.return_value = playlist

    result = await get_screen_use_case(screen_id=screen.id, user_id=user_id)

    assert result.connection_status == "ACTIVE"
    assert result.assigned_playlist is playlist
    assert result.sync_state is sync_state
    assert result.credential is credential
    assert result.latest_playback is not None
    assert result.latest_playback.event is event
    assert result.latest_playback.media is media
    assert result.latest_playback.media_url == "https://storage.example/public/media.png"
    storage_service.get_public_url.assert_called_once_with(
        bucket="adveno", object_path=media.storage_path
    )


@pytest.mark.asyncio
async def test_get_screen_reports_optional_related_data_as_missing(
    get_screen_use_case: GetScreenUseCase,
    screen_repo: Mock,
) -> None:
    screen = Screen(user_id=uuid4(), name="Offline TV")
    screen_repo.get_detail_by_id.return_value = (screen, None, None, None, None, None)

    result = await get_screen_use_case(screen_id=screen.id, user_id=screen.user_id)

    assert result.connection_status == "ACTIVE"
    assert result.assigned_playlist is None
    assert result.sync_state is None
    assert result.credential is None
    assert result.latest_playback is None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    (
        "desired_revision",
        "applied_revision",
        "status",
        "minutes_since_sync_started",
        "expected",
    ),
    [
        (4, 4, SyncStatus.FAILED, None, "SYNCED"),
        (5, 4, SyncStatus.SYNCING, 4, "SYNCING"),
        (5, 4, SyncStatus.SYNCING, 6, "SYNC_REQUIRED"),
        (5, 4, SyncStatus.SYNCING, None, "SYNC_REQUIRED"),
        (5, 4, SyncStatus.PENDING, None, "SYNC_REQUIRED"),
        (5, 4, SyncStatus.FAILED, None, "SYNC_REQUIRED"),
    ],
)
async def test_get_screen_derives_sync_display_status(
    get_screen_use_case: GetScreenUseCase,
    screen_repo: Mock,
    desired_revision: int,
    applied_revision: int,
    status: SyncStatus,
    minutes_since_sync_started: int | None,
    expected: str,
) -> None:
    screen = Screen(user_id=uuid4(), name="Sync status TV")
    sync_state = ScreenSyncState(
        screen_id=screen.id,
        desired_revision=desired_revision,
        applied_revision=applied_revision,
        sync_status=status,
        last_sync_started_at=(
            datetime.now(UTC) - timedelta(minutes=minutes_since_sync_started)
            if minutes_since_sync_started is not None
            else None
        ),
    )
    screen_repo.get_detail_by_id.return_value = (screen, None, sync_state, None, None, None)

    result = await get_screen_use_case(screen_id=screen.id, user_id=screen.user_id)

    assert result.sync_display_status == expected


@pytest.mark.asyncio
async def test_get_screen_raises_not_found_for_unowned_or_missing_screen(
    get_screen_use_case: GetScreenUseCase,
    screen_repo: Mock,
) -> None:
    screen_repo.get_detail_by_id.return_value = None

    with pytest.raises(ScreenNotFoundError):
        await get_screen_use_case(screen_id=uuid4(), user_id=uuid4())
