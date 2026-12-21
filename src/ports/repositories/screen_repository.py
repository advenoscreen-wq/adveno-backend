from __future__ import annotations

from typing import Protocol
from uuid import UUID

from domain import (
    MediaAsset,
    Playlist,
    Screen,
    ScreenConnectionStatus,
    ScreenCredential,
    ScreenPlaybackEvent,
    ScreenSyncState,
)


class ScreenRepository(Protocol):
    async def generate_screen_code(self, source_text: str) -> str: ...

    async def get_detail_by_id(
        self, screen_id: UUID, *, user_id: UUID
    ) -> (
        tuple[
            Screen,
            Playlist | None,
            ScreenSyncState | None,
            ScreenCredential | None,
            ScreenPlaybackEvent | None,
            MediaAsset | None,
        ]
        | None
    ): ...

    async def get_by_id(
        self, screen_id: UUID, *, user_id: UUID | None = None, for_update: bool = False
    ) -> Screen | None: ...

    async def set_connection_state(
        self,
        screen_id: UUID,
        *,
        connection_id: UUID,
        status: ScreenConnectionStatus,
    ) -> bool: ...

    async def disconnect_all_connections(self) -> int: ...

    async def get_owned_by_ids_for_update(
        self, screen_ids: list[UUID], *, user_id: UUID
    ) -> list[Screen]: ...

    async def get_by_screen_code(
        self, screen_code: str, *, user_id: UUID | None = None
    ) -> Screen | None: ...

    async def list_all(
        self, *, user_id: UUID | None = None, offset: int = 0, limit: int = 100
    ) -> list[Screen]: ...

    async def list_by_user_id(
        self,
        user_id: UUID,
        *,
        filter_by_name: str | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[Screen]: ...

    async def list_with_dashboard_state_by_user_id(
        self,
        user_id: UUID,
        *,
        filter_by_name: str | None = None,
        filter_by_status: str | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[tuple[Screen, Playlist | None, ScreenSyncState | None]]: ...

    async def count_by_user_id(
        self,
        user_id: UUID,
        *,
        filter_by_name: str | None = None,
        filter_by_status: str | None = None,
    ) -> int: ...

    async def save(self, screen: Screen) -> Screen: ...

    async def update(self, screen: Screen) -> Screen: ...

    async def delete(self, screen_id: UUID, *, user_id: UUID | None = None) -> None: ...
