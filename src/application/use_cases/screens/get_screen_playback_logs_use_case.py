"""Retrieve paginated playback activity for one owned screen."""

from datetime import UTC, datetime, time, timedelta
from math import ceil

from application.exceptions.screen import InvalidScreenPlaybackFilterError, ScreenNotFoundError
from application.use_cases.screens.commands import GetScreenPlaybackLogsCommand
from application.use_cases.screens.results import (
    ScreenPlaybackLogItem,
    ScreenPlaybackLogsResult,
    ScreenPlaybackLogSummary,
)
from ports.repositories.screen_playback_event_repository import ScreenPlaybackEventRepository
from ports.repositories.screen_repository import ScreenRepository
from ports.services.storage_service import StorageService


class GetScreenPlaybackLogsUseCase:
    def __init__(
        self,
        *,
        screen_repository: ScreenRepository,
        playback_event_repository: ScreenPlaybackEventRepository,
        storage_service: StorageService,
        bucket: str,
    ) -> None:
        self._screen_repository = screen_repository
        self._playback_event_repository = playback_event_repository
        self._storage_service = storage_service
        self._bucket = bucket

    async def __call__(self, command: GetScreenPlaybackLogsCommand) -> ScreenPlaybackLogsResult:
        now = datetime.now(UTC)
        today_start = datetime.combine(now.date(), time.min, tzinfo=UTC)
        today_end = today_start + timedelta(days=1)
        if command.period == "CUSTOM":
            if (
                command.start is None
                or command.end is None
                or command.start.utcoffset() is None
                or command.end.utcoffset() is None
            ):
                raise InvalidScreenPlaybackFilterError()
            start, end = command.start.astimezone(UTC), command.end.astimezone(UTC)
            if start >= end:
                raise InvalidScreenPlaybackFilterError()
        elif command.period == "YESTERDAY":
            start, end = today_start - timedelta(days=1), today_start
        elif command.period == "LAST_7_DAYS":
            start, end = today_start - timedelta(days=6), today_end
        else:
            start, end = today_start, today_end

        if (
            await self._screen_repository.get_by_id(command.screen_id, user_id=command.user_id)
            is None
        ):
            raise ScreenNotFoundError()
        search = command.search.strip() or None if command.search else None

        today_count, completed, incomplete = await self._playback_event_repository.get_log_summary(
            command.screen_id,
            command.user_id,
            start=start,
            end=end,
            today_start=today_start,
            today_end=today_end,
        )
        total_items = await self._playback_event_repository.count_for_screen(
            command.screen_id,
            command.user_id,
            start=start,
            end=end,
            search=search,
            completion_status=command.completion_status,
        )
        total_pages = ceil(total_items / command.limit) if total_items else 0
        rows = await self._playback_event_repository.list_for_screen(
            command.screen_id,
            command.user_id,
            start=start,
            end=end,
            search=search,
            completion_status=command.completion_status,
            offset=(command.page - 1) * command.limit,
            limit=command.limit,
        )
        items = []
        for event, received_at, playlist_name, media in rows:
            integrity = (
                "ASSET_UNAVAILABLE"
                if media is None
                else "MATCHES_CURRENT_ASSET"
                if media.checksum == event.media_checksum
                else "DIFFERS_FROM_CURRENT_ASSET"
            )
            items.append(
                ScreenPlaybackLogItem(
                    event=event,
                    received_at=received_at,
                    playlist_name=playlist_name,
                    media=media,
                    media_url=(
                        self._storage_service.get_public_url(
                            bucket=self._bucket, object_path=media.storage_path
                        )
                        if media is not None
                        else None
                    ),
                    integrity_status=integrity,
                    duration_seconds=(
                        (event.played_complete_at - event.played_at).total_seconds()
                        if event.played_complete_at is not None
                        else None
                    ),
                    completion_status="COMPLETED"
                    if event.played_complete_at is not None
                    else "INCOMPLETE",
                )
            )
        return ScreenPlaybackLogsResult(
            summary=ScreenPlaybackLogSummary(today_count, completed, incomplete),
            items=items,
            total_pages=total_pages,
            total_items=total_items,
            has_next=command.page < total_pages,
            has_prev=command.page > 1,
            limit=command.limit,
            page=command.page,
        )
