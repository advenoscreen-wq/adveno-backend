"""Dashboard response schemas."""

from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, Field


class DashboardSummaryResponse(BaseModel):
    total_screens: int
    active_screens: int
    media_assets: int
    playlists: int


class DashboardPlaybackDayResponse(BaseModel):
    bucket_start: datetime
    play_count: int
    completed_count: int
    incomplete_count: int


class DashboardPlaybackActivityResponse(BaseModel):
    from_date: date = Field(serialization_alias="from")
    to_date: date = Field(serialization_alias="to")
    items: list[DashboardPlaybackDayResponse]


class DashboardRecentScreenResponse(BaseModel):
    screen_id: UUID
    name: str
    status: str
    last_seen_at: datetime


class DashboardRecentPlaybackResponse(BaseModel):
    event_id: UUID
    screen_id: UUID
    playlist_id: UUID
    playlist_item_id: UUID
    media_asset_id: UUID
    playlist_version: int
    played_at: datetime
    played_complete_at: datetime | None
    completion_status: str


class DashboardRecentPlaybackListResponse(BaseModel):
    items: list[DashboardRecentPlaybackResponse]


class DashboardRecentScreenListResponse(BaseModel):
    items: list[DashboardRecentScreenResponse]
