"""Results returned by media use cases."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from domain import MediaAsset, ScreenStatus, ScreenSyncState
from ports.repositories.media_asset_repository import (
    MediaPlaybackAnalytics,
)


@dataclass(frozen=True)
class RequestMediaUploadUrlResult:
    signed_url: str
    storage_path: str


@dataclass(frozen=True)
class RequestMediaReplacementUploadUrlResult:
    signed_url: str
    storage_path: str


@dataclass(frozen=True)
class CreateMediaAssetResult:
    media: MediaAsset
    media_url: str
    thumbnail_url: str | None = None


@dataclass(frozen=True)
class MediaAssetWithUrl:
    media: MediaAsset
    media_url: str
    playlist_count: int = 0
    screen_count: int = 0
    play_count: int = 0
    thumbnail_url: str | None = None


@dataclass(frozen=True)
class MediaAssetDetailsWithUrl:
    media: MediaAsset
    media_url: str
    playlists: list[MediaPlaylistDetails]
    screens: list[MediaScreenDetails]
    analytics: MediaPlaybackAnalytics
    playlist_count: int
    screen_count: int
    play_count: int
    thumbnail_url: str | None = None


@dataclass(frozen=True)
class MediaPlaylistSlot:
    position: int
    duration_seconds: int | None


@dataclass(frozen=True)
class MediaPlaylistDetails:
    playlist_id: UUID
    playlist_name: str
    slots: list[MediaPlaylistSlot]
    assigned_screen_count: int


@dataclass(frozen=True)
class MediaScreenDetails:
    screen_id: UUID
    screen_name: str
    screen_code: str
    device_model: str | None
    app_version: str | None
    connection_status: ScreenStatus
    last_seen_at: datetime | None
    sync_status: str | None
    desired_revision: int | None
    applied_revision: int | None


@dataclass(frozen=True)
class UpdateMediaAndSyncResult:
    media: MediaAsset
    media_url: str
    sync_states: list[ScreenSyncState]
    thumbnail_url: str | None = None


@dataclass(frozen=True)
class DeleteMediaAssetResult:
    media_id: UUID
    affected_playlist_count: int
    affected_screen_count: int


@dataclass(frozen=True)
class ListMediaAssetsResult:
    items: list[MediaAssetWithUrl]
    total_pages: int
    total_items: int
    has_next: bool
    has_prev: bool
    limit: int
    page: int
