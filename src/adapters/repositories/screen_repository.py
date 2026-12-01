"""SQLAlchemy repository implementations for domain persistence contracts."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.engine import CursorResult
from sqlalchemy.ext.asyncio import AsyncSession

from adapters.repositories.common import flush_session, log_repository_operations
from adapters.repositories.mappers import (
    apply_screen,
    to_playlist,
    to_screen,
    to_sync_state,
)
from domain.entities.entities import Playlist, Screen, ScreenSyncState
from domain.exceptions import PersistenceError
from drivers.database.models.entities import (
    PlaylistModel,
    ScreenModel,
    ScreenPlaylistAssignmentModel,
    ScreenSyncStateModel,
)


@log_repository_operations
class SqlAlchemyScreenRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_id(
        self, screen_id: UUID, *, user_id: UUID | None = None, for_update: bool = False
    ) -> Screen | None:
        statement = select(ScreenModel).where(ScreenModel.id == screen_id)
        if user_id is not None:
            statement = statement.where(ScreenModel.user_id == user_id)
        if for_update:
            statement = statement.with_for_update()
        model = await self.session.scalar(statement)
        return to_screen(model) if model else None

    async def get_by_screen_code(
        self, screen_code: str, *, user_id: UUID | None = None
    ) -> Screen | None:
        statement = select(ScreenModel).where(ScreenModel.screen_code == screen_code)
        if user_id is not None:
            statement = statement.where(ScreenModel.user_id == user_id)
        model = await self.session.scalar(statement)
        return to_screen(model) if model else None

    async def list_all(
        self, *, user_id: UUID | None = None, offset: int = 0, limit: int = 100
    ) -> list[Screen]:
        statement = select(ScreenModel)
        if user_id is not None:
            statement = statement.where(ScreenModel.user_id == user_id)
        result = await self.session.scalars(
            statement.order_by(ScreenModel.created_at, ScreenModel.id).offset(offset).limit(limit)
        )
        return [to_screen(model) for model in result]

    async def list_by_user_id(
        self,
        user_id: UUID,
        *,
        filter_by_name: str | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[Screen]:
        statement = select(ScreenModel).where(ScreenModel.user_id == user_id)
        if filter_by_name:
            search = f"%{filter_by_name}%"
            statement = statement.where(
                or_(ScreenModel.name.ilike(search), ScreenModel.screen_code.ilike(search))
            )
        result = await self.session.scalars(
            statement.order_by(ScreenModel.created_at, ScreenModel.id).offset(offset).limit(limit)
        )
        return [to_screen(model) for model in result]

    async def count_by_user_id(
        self,
        user_id: UUID,
        *,
        filter_by_name: str | None = None,
        filter_by_status: str | None = None,
    ) -> int:
        statement = select(func.count(ScreenModel.id)).where(ScreenModel.user_id == user_id)
        if filter_by_name:
            search = f"%{filter_by_name}%"
            statement = statement.where(
                or_(ScreenModel.name.ilike(search), ScreenModel.screen_code.ilike(search))
            )
        if filter_by_status in {"ACTIVE", "INACTIVE"}:
            statement = statement.where(ScreenModel.status == filter_by_status)
        elif filter_by_status == "SYNC_ERROR":
            statement = statement.join(
                ScreenSyncStateModel,
                and_(
                    ScreenSyncStateModel.screen_id == ScreenModel.id,
                    ScreenSyncStateModel.sync_status == "FAILED",
                ),
            )
        return int(await self.session.scalar(statement) or 0)

    async def list_with_dashboard_state_by_user_id(
        self,
        user_id: UUID,
        *,
        filter_by_name: str | None = None,
        filter_by_status: str | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[tuple[Screen, Playlist | None, ScreenSyncState | None]]:
        statement = (
            select(ScreenModel, PlaylistModel, ScreenSyncStateModel)
            .outerjoin(
                ScreenPlaylistAssignmentModel,
                and_(
                    ScreenPlaylistAssignmentModel.screen_id == ScreenModel.id,
                    ScreenPlaylistAssignmentModel.unassigned_at.is_(None),
                ),
            )
            .outerjoin(
                PlaylistModel,
                and_(
                    PlaylistModel.id == ScreenPlaylistAssignmentModel.playlist_id,
                    PlaylistModel.user_id == user_id,
                ),
            )
            .outerjoin(ScreenSyncStateModel, ScreenSyncStateModel.screen_id == ScreenModel.id)
            .where(ScreenModel.user_id == user_id)
        )
        if filter_by_name:
            search = f"%{filter_by_name}%"
            statement = statement.where(
                or_(ScreenModel.name.ilike(search), ScreenModel.screen_code.ilike(search))
            )
        if filter_by_status in {"ACTIVE", "INACTIVE"}:
            statement = statement.where(ScreenModel.status == filter_by_status)
        elif filter_by_status == "SYNC_ERROR":
            statement = statement.where(ScreenSyncStateModel.sync_status == "FAILED")
        result = await self.session.execute(
            statement.order_by(ScreenModel.created_at, ScreenModel.id).offset(offset).limit(limit)
        )
        return [
            (
                to_screen(screen),
                to_playlist(playlist) if playlist is not None else None,
                to_sync_state(sync_state) if sync_state is not None else None,
            )
            for screen, playlist, sync_state in result
        ]

    async def save(self, screen: Screen) -> Screen:
        model = ScreenModel()
        apply_screen(screen, model)
        self.session.add(model)
        await flush_session(self.session, "screen save")
        return to_screen(model)

    async def update(self, screen: Screen) -> Screen:
        model = await self.session.scalar(
            select(ScreenModel).where(
                ScreenModel.id == screen.id, ScreenModel.user_id == screen.user_id
            )
        )
        if model is None:
            raise PersistenceError("screen was not found")
        apply_screen(screen, model)
        await flush_session(self.session, "screen update")
        return to_screen(model)

    async def delete(self, screen_id: UUID, *, user_id: UUID | None = None) -> None:
        statement = delete(ScreenModel).where(ScreenModel.id == screen_id)
        if user_id is not None:
            statement = statement.where(ScreenModel.user_id == user_id)
        result = await self.session.execute(statement)
        if not isinstance(result, CursorResult) or result.rowcount == 0:
            raise PersistenceError("screen was not found")
        await flush_session(self.session, "screen delete")
