"""Results returned by screen use cases."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from domain import (
    MediaAsset,
    Playlist,
    PlaylistItem,
    Screen,
    ScreenAdminSession,
    ScreenCredential,
    ScreenPlaybackEvent,
    ScreenRemoteAction,
    ScreenSyncState,
    SyncDisplayStatus,
)


@dataclass(frozen=True)
class PlaylistMediaWithUrl:
    media: MediaAsset
    media_url: str
    thumbnail_url: str | None


@dataclass(frozen=True)
class AssignedPlaylistItem:
    item: PlaylistItem
    media: PlaylistMediaWithUrl


@dataclass(frozen=True)
class AssignedPlaylistResult:
    playlist: Playlist | None
    items: list[AssignedPlaylistItem]


@dataclass(frozen=True)
class GetScreenResult:
    screen: Screen
    assigned_playlist: Playlist | None
    connection_status: str
    sync_state: ScreenSyncState | None
    sync_display_status: SyncDisplayStatus | None
    credential: ScreenCredential | None
    latest_playback: "LatestScreenPlaybackResult | None"


@dataclass(frozen=True)
class LatestScreenPlaybackResult:
    event: ScreenPlaybackEvent
    media: MediaAsset | None
    media_url: str | None


@dataclass(frozen=True)
class ScreenListItem:
    screen: Screen
    assigned_playlist: Playlist | None
    sync_state: ScreenSyncState | None
    sync_display_status: SyncDisplayStatus | None


@dataclass(frozen=True)
class ListScreensResult:
    items: list[ScreenListItem]
    total_pages: int
    total_items: int
    has_next: bool
    has_prev: bool
    limit: int
    page: int


@dataclass(frozen=True)
class ListReconnectScreenOptionsResult:
    items: list[Screen]
    total_pages: int
    total_items: int
    has_next: bool
    has_prev: bool
    limit: int
    page: int


@dataclass(frozen=True)
class ScreenSyncCheckResult:
    need_sync: bool
    desired_revision: int


@dataclass(frozen=True)
class ReportScreenPlaybackEventsResult:
    stored_count: int
    duplicate_count: int


@dataclass(frozen=True)
class ScreenPlaybackLogSummary:
    events_today: int
    completed_events: int
    incomplete_events: int


@dataclass(frozen=True)
class ScreenPlaybackLogItem:
    event: ScreenPlaybackEvent
    received_at: datetime
    playlist_name: str | None
    media: MediaAsset | None
    media_url: str | None
    integrity_status: str
    duration_seconds: float | None
    completion_status: str


@dataclass(frozen=True)
class ScreenPlaybackLogsResult:
    summary: ScreenPlaybackLogSummary
    items: list[ScreenPlaybackLogItem]
    total_pages: int
    total_items: int
    has_next: bool
    has_prev: bool
    limit: int
    page: int


@dataclass(frozen=True)
class CreateScreenAdminSessionResult:
    session_id: UUID
    pin: str
    expires_at: datetime


@dataclass(frozen=True)
class VerifyScreenAdminSessionResult:
    session_id: UUID
    session_token: str
    expires_at: datetime


@dataclass(frozen=True)
class ProtectedScreenAdminSession:
    screen: Screen
    credential: ScreenCredential
    admin_session: ScreenAdminSession


@dataclass(frozen=True)
class SendScreenActionResult:
    screen_id: UUID
    action: ScreenRemoteAction
    command_id: UUID | None
