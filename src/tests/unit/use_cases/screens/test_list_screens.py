"""Unit tests for derived sync status in screen-list items."""

from datetime import UTC, datetime, timedelta
from unittest.mock import Mock
from uuid import uuid4

import pytest

from application.use_cases.screens.list_screens_use_case import ListScreensUseCase
from domain import Screen, ScreenSyncState
from domain.value_object import SyncDisplayStatus, SyncStatus


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status", "minutes_since_sync_started", "expected"),
    [
        (
            SyncStatus.SYNCING,
            4,
            SyncDisplayStatus.SYNCING,
        ),
        (
            SyncStatus.SYNCING,
            6,
            SyncDisplayStatus.SYNC_REQUIRED,
        ),
        (SyncStatus.FAILED, None, SyncDisplayStatus.SYNC_REQUIRED),
    ],
)
async def test_list_screens_items_include_derived_sync_display_status(
    screen_repo: Mock,
    status: SyncStatus,
    minutes_since_sync_started: int | None,
    expected: SyncDisplayStatus,
) -> None:
    screen = Screen(user_id=uuid4(), name="Lobby")
    sync_state = ScreenSyncState(
        screen_id=screen.id,
        desired_revision=2,
        applied_revision=1,
        sync_status=status,
        last_sync_started_at=(
            datetime.now(UTC) - timedelta(minutes=minutes_since_sync_started)
            if minutes_since_sync_started is not None
            else None
        ),
    )
    screen_repo.count_by_user_id.return_value = 1
    screen_repo.list_with_dashboard_state_by_user_id.return_value = [(screen, None, sync_state)]
    use_case = ListScreensUseCase(
        screen_repository=screen_repo,
    )

    result = await use_case(
        user_id=screen.user_id,
        filter_by_name=None,
        page=1,
        limit=20,
    )

    assert result.items[0].sync_display_status is expected


@pytest.mark.asyncio
async def test_list_screens_without_sync_state_has_no_display_status(
    screen_repo: Mock,
) -> None:
    screen = Screen(user_id=uuid4(), name="Lobby")
    screen_repo.count_by_user_id.return_value = 1
    screen_repo.list_with_dashboard_state_by_user_id.return_value = [(screen, None, None)]

    result = await ListScreensUseCase(
        screen_repository=screen_repo,
    )(
        user_id=screen.user_id,
        filter_by_name=None,
        page=1,
        limit=20,
    )

    assert result.items[0].sync_display_status is None
