from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from domain import (
    MediaAsset,
)


@dataclass(frozen=True)
class MediaAssetUsage:
    media: MediaAsset
    playlist_count: int
    screen_count: int
    play_count: int


@dataclass(frozen=True)
class MediaPlaylistUsage:
    playlist_id: UUID
    playlist_name: str
    position: int
    duration_seconds: int | None
    assigned_screen_count: int


@dataclass(frozen=True)
class MediaScreenUsage:
    screen_id: UUID
    screen_name: str
    screen_code: str
    device_model: str | None
    app_version: str | None
    status: str
    last_seen_at: datetime | None
    sync_status: str | None
    desired_revision: int | None
    applied_revision: int | None


@dataclass(frozen=True)
class MediaPlaybackAnalytics:
    total_plays: int
    weekly_growth_percentage: float | None
    last_played_at: datetime | None
    last_played_screen_name: str | None


class MediaAssetRepository(Protocol):
    async def get_by_id(
        self, asset_id: UUID, *, user_id: UUID | None = None
    ) -> MediaAsset | None: ...

    async def list_all(
        self, *, user_id: UUID | None = None, offset: int = 0, limit: int = 100
    ) -> list[MediaAsset]: ...

    async def list_active(
        self, *, user_id: UUID | None = None, offset: int = 0, limit: int = 100
    ) -> list[MediaAsset]: ...

    async def list_by_user_id(
        self,
        user_id: UUID,
        *,
        filter_by_name: str | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[MediaAsset]: ...

    async def count_by_user_id(
        self, user_id: UUID, *, filter_by_name: str | None = None
    ) -> int: ...

    async def list_usage_by_user_id(
        self,
        user_id: UUID,
        *,
        filter_by_name: str | None,
        media_type: str | None,
        in_use: bool | None,
        sort: str,
        offset: int,
        limit: int,
    ) -> tuple[list[MediaAssetUsage], int]: ...

    async def get_playlist_usage(
        self, asset_id: UUID, *, user_id: UUID
    ) -> list[MediaPlaylistUsage]: ...

    async def get_screen_usage(
        self, asset_id: UUID, *, user_id: UUID
    ) -> list[MediaScreenUsage]: ...

    async def get_playback_analytics(
        self, asset_id: UUID, *, user_id: UUID, now: datetime
    ) -> MediaPlaybackAnalytics: ...

    async def list_playlist_ids_by_media_asset_id(
        self, asset_id: UUID, *, user_id: UUID
    ) -> list[UUID]: ...

    async def save(self, asset: MediaAsset) -> MediaAsset: ...

    async def update(self, asset: MediaAsset) -> MediaAsset: ...

    async def set_thumbnail_path_if_current(
        self, asset_id: UUID, *, checksum: str, thumbnail_path: str
    ) -> bool: ...
