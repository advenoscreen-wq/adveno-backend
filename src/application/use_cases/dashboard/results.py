"""Dashboard section results."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass(frozen=True)
class DashboardPlaybackDay:
    bucket_start: datetime
    play_count: int
    completed_count: int
    incomplete_count: int


@dataclass(frozen=True)
class DashboardRecentScreen:
    screen_id: UUID
    name: str
    status: str
    last_seen_at: datetime


@dataclass(frozen=True)
class DashboardRecentPlayback:
    event_id: UUID
    screen_id: UUID
    playlist_id: UUID
    playlist_item_id: UUID
    media_asset_id: UUID
    playlist_version: int
    played_at: datetime
    played_complete_at: datetime | None

    @property
    def completion_status(self) -> str:
        return "COMPLETED" if self.played_complete_at is not None else "INCOMPLETE"
