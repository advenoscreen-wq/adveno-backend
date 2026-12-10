"""Read contract for user dashboard summaries."""

from datetime import datetime
from typing import Protocol
from uuid import UUID


class DashboardRepository(Protocol):
    async def get_summary(self, user_id: UUID) -> dict[str, int]: ...
    async def get_playback_activity(
        self, user_id: UUID, start: datetime, end: datetime
    ) -> list[dict[str, object]]: ...
    async def get_recent_screens(self, user_id: UUID, limit: int) -> list[dict[str, object]]: ...
    async def get_recent_playback(self, user_id: UUID, limit: int) -> list[dict[str, object]]: ...
