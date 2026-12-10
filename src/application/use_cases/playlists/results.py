"""Results returned by playlist use cases."""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID

from domain import MediaType, Playlist, ScreenStatus, SyncDisplayStatus, SyncStatus


@dataclass(frozen=True)
class ListPlaylistsResult:
    items: list["PlaylistManagementResult"]
    total_pages: int
    total_items: int
    has_next: bool
    has_prev: bool
    limit: int
    page: int


@dataclass(frozen=True)
class PlaylistMediaItemResult:
    id: UUID
    media_asset_id: UUID
    media_name: str
    media_type: MediaType
    mime_type: str
    media_url: str
    thumbnail_url: str | None
    file_size: int
    media_duration_seconds: int | None
    width: int | None
    height: int | None
    position: int
    duration_seconds: int | None


@dataclass(frozen=True)
class PlaylistAssignedScreenResult:
    screen_id: UUID
    screen_name: str
    screen_code: str
    device_model: str | None
    app_version: str | None
    last_seen_at: datetime | None
    connection_status: ScreenStatus
    sync_status: SyncStatus | None
    display_status: SyncDisplayStatus | None
    desired_revision: int | None
    applied_revision: int | None


@dataclass(frozen=True)
class PlaylistManagementResult:
    playlist: Playlist
    items: list[PlaylistMediaItemResult]
    assigned_screens: list[PlaylistAssignedScreenResult]
    assigned_screen_count: int
    total_duration_seconds: int


@dataclass(frozen=True)
class PlaylistScreenSyncResult:
    screen_id: UUID
    desired_revision: int
    assignment_result: Literal["ASSIGNED", "UNASSIGNED", "REASSIGNED"]


@dataclass(frozen=True)
class AssignPlaylistScreensResult:
    playlist_id: UUID
    assigned_screen_ids: list[UUID]
    unassigned_screen_ids: list[UUID]
    reassigned_screen_ids: list[UUID]
    screen_sync: list[PlaylistScreenSyncResult]
