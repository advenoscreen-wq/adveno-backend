"""Persistence contract for screen playback events."""

from collections.abc import Sequence
from datetime import datetime
from typing import Protocol
from uuid import UUID

from domain import MediaAsset, ScreenPlaybackEvent


class ScreenPlaybackEventRepository(Protocol):
    async def save_many_idempotently(self, events: Sequence[ScreenPlaybackEvent]) -> int: ...

    async def get_log_summary(
        self,
        screen_id: UUID,
        user_id: UUID,
        *,
        start: datetime,
        end: datetime,
        today_start: datetime,
        today_end: datetime,
    ) -> tuple[int, int, int]: ...

    async def count_for_screen(
        self,
        screen_id: UUID,
        user_id: UUID,
        *,
        start: datetime,
        end: datetime,
        search: str | None,
        completion_status: str | None,
    ) -> int: ...

    async def list_for_screen(
        self,
        screen_id: UUID,
        user_id: UUID,
        *,
        start: datetime,
        end: datetime,
        search: str | None,
        completion_status: str | None,
        offset: int,
        limit: int,
    ) -> list[tuple[ScreenPlaybackEvent, datetime, str | None, MediaAsset | None]]: ...
