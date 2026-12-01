"""Focused tests for dashboard query behavior."""

from datetime import UTC, date, datetime
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest

from application.exceptions.dashboard import InvalidDashboardDateRangeError
from application.use_cases.dashboard.get_dashboard_section_use_case import (
    GetDashboardPlaybackActivityUseCase,
    GetDashboardSummaryUseCase,
)


@pytest.mark.asyncio
async def test_playback_activity_returns_zero_filled_days_for_requested_range() -> None:
    user_id = uuid4()
    repository = Mock()
    repository.get_playback_activity = AsyncMock(
        return_value=[{"date": date(2026, 11, 29), "total": 3, "completed": 2, "incomplete": 1}]
    )
    use_case = GetDashboardPlaybackActivityUseCase(repository)

    result = await use_case(user_id, date(2026, 11, 28), date(2026, 11, 30))

    assert [day.play_count for day in result] == [0, 3]
    assert [day.incomplete_count for day in result] == [0, 1]
    repository.get_playback_activity.assert_awaited_once_with(
        user_id,
        datetime(2026, 11, 28, tzinfo=UTC),
        datetime(2026, 11, 30, tzinfo=UTC),
    )


@pytest.mark.asyncio
async def test_playback_activity_rejects_ranges_over_ninety_days() -> None:
    repository = Mock()
    repository.get_playback_activity = AsyncMock()
    use_case = GetDashboardPlaybackActivityUseCase(repository)

    with pytest.raises(InvalidDashboardDateRangeError, match="90 days"):
        await use_case(uuid4(), date(2026, 1, 1), date(2026, 4, 2))

    repository.get_playback_activity.assert_not_awaited()


@pytest.mark.asyncio
async def test_dashboard_summary_returns_repository_counts_for_user() -> None:
    user_id = uuid4()
    repository = Mock()
    repository.get_summary = AsyncMock(
        return_value={"total_screens": 4, "active_screens": 3, "media_assets": 8, "playlists": 2}
    )

    result = await GetDashboardSummaryUseCase(repository)(user_id)

    assert result["active_screens"] == 3
    repository.get_summary.assert_awaited_once_with(user_id)
