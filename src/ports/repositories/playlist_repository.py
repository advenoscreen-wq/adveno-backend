from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from domain import (
    MediaAsset,
    Playlist,
    PlaylistItem,
    Screen,
    ScreenSyncState,
)


@dataclass(frozen=True)
class PlaylistMediaEntry:
    item: PlaylistItem
    media: MediaAsset


@dataclass(frozen=True)
class PlaylistAssignedScreen:
    screen: Screen
    sync_state: ScreenSyncState | None


@dataclass(frozen=True)
class PlaylistManagementData:
    playlist: Playlist
    items: list[PlaylistMediaEntry]
    assigned_screens: list[PlaylistAssignedScreen]


class PlaylistRepository(Protocol):
    async def get_by_id(
        self,
        playlist_id: UUID,
        *,
        user_id: UUID | None = None,
        for_update: bool = False,
    ) -> Playlist | None: ...

    async def list_all(
        self, *, user_id: UUID | None = None, offset: int = 0, limit: int = 100
    ) -> list[Playlist]: ...

    async def list_by_user_id(
        self,
        user_id: UUID,
        *,
        filter_by_title: str | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[Playlist]: ...

    async def count_by_user_id(
        self, user_id: UUID, *, filter_by_title: str | None = None
    ) -> int: ...

    async def list_management_data_by_user_id(
        self,
        user_id: UUID,
        *,
        filter_by_title: str | None,
        assigned: bool | None,
        sort: str,
        offset: int,
        limit: int,
    ) -> tuple[list[PlaylistManagementData], int]: ...

    async def get_management_data_by_id(
        self,
        playlist_id: UUID,
        *,
        user_id: UUID,
    ) -> PlaylistManagementData | None: ...

    async def save(self, playlist: Playlist) -> Playlist: ...

    async def update(self, playlist: Playlist) -> Playlist: ...

    async def increment_versions(self, playlist_ids: list[UUID]) -> None: ...

    async def delete(self, playlist_id: UUID) -> None: ...
