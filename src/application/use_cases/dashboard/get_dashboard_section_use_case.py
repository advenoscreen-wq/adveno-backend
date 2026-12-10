"""Dashboard read use cases backed by existing application data."""

from datetime import UTC, date, datetime, time, timedelta
from typing import cast
from uuid import UUID

from application.exceptions.dashboard import InvalidDashboardDateRangeError
from application.use_cases.dashboard.results import (
    DashboardPlaybackDay,
    DashboardRecentPlayback,
    DashboardRecentScreen,
)
from ports.repositories.dashboard_repository import DashboardRepository


class GetDashboardSummaryUseCase:
    def __init__(self, repository: DashboardRepository) -> None:
        self.repository = repository

    async def __call__(self, user_id: UUID) -> dict[str, int]:
        return await self.repository.get_summary(user_id)


class GetDashboardPlaybackActivityUseCase:
    def __init__(self, repository: DashboardRepository) -> None:
        self.repository = repository

    async def __call__(
        self, user_id: UUID, start: date | None, end: date | None
    ) -> list[DashboardPlaybackDay]:
        today = datetime.now(UTC).date()
        range_start = start or today - timedelta(days=6)
        range_end = end or today + timedelta(days=1)
        if range_start >= range_end:
            raise InvalidDashboardDateRangeError("from must be earlier than to.")
        if (range_end - range_start).days > 90:
            raise InvalidDashboardDateRangeError(
                "The playback activity range cannot exceed 90 days."
            )
        rows = await self.repository.get_playback_activity(
            user_id,
            datetime.combine(range_start, time.min, tzinfo=UTC),
            datetime.combine(range_end, time.min, tzinfo=UTC),
        )
        by_date = {row["date"]: row for row in rows}
        output = []
        current = range_start
        while current < range_end:
            row = by_date.get(
                current, {"date": current, "total": 0, "completed": 0, "incomplete": 0}
            )
            output.append(
                DashboardPlaybackDay(
                    bucket_start=datetime.combine(current, time.min, tzinfo=UTC),
                    play_count=cast(int, row["total"]),
                    completed_count=cast(int, row["completed"]),
                    incomplete_count=cast(int, row["incomplete"]),
                )
            )
            current += timedelta(days=1)
        return output


class GetDashboardRecentScreensUseCase:
    def __init__(self, repository: DashboardRepository) -> None:
        self.repository = repository

    async def __call__(self, user_id: UUID, limit: int) -> list[DashboardRecentScreen]:
        rows = await self.repository.get_recent_screens(user_id, limit)
        return [
            DashboardRecentScreen(
                screen_id=cast(UUID, row["screen_id"]),
                name=cast(str, row["name"]),
                status=cast(str, row["status"]),
                last_seen_at=cast(datetime, row["last_seen_at"]),
            )
            for row in rows
        ]


class GetDashboardRecentPlaybackUseCase:
    def __init__(self, repository: DashboardRepository) -> None:
        self.repository = repository

    async def __call__(self, user_id: UUID, limit: int) -> list[DashboardRecentPlayback]:
        rows = await self.repository.get_recent_playback(user_id, limit)
        return [
            DashboardRecentPlayback(
                event_id=cast(UUID, row["event_id"]),
                screen_id=cast(UUID, row["screen_id"]),
                playlist_id=cast(UUID, row["playlist_id"]),
                playlist_item_id=cast(UUID, row["playlist_item_id"]),
                media_asset_id=cast(UUID, row["media_asset_id"]),
                playlist_version=cast(int, row["playlist_version"]),
                played_at=cast(datetime, row["played_at"]),
                played_complete_at=cast(datetime | None, row["played_complete_at"]),
            )
            for row in rows
        ]
