"""SQLAlchemy repository implementations for domain persistence contracts."""

from __future__ import annotations

from typing import Any, cast
from uuid import UUID

from sqlalchemy import delete, exists, func, or_, select, update
from sqlalchemy.engine import CursorResult
from sqlalchemy.ext.asyncio import AsyncSession

from adapters.repositories.common import flush_session, log_repository_operations
from adapters.repositories.mappers import (
    apply_playlist,
    to_media_asset,
    to_playlist,
    to_playlist_item,
    to_screen,
    to_sync_state,
)
from domain.entities.entities import (
    Playlist,
    PlaylistItem,
)
from domain.exceptions import PersistenceError
from drivers.database.models.entities import (
    MediaAssetModel,
    PlaylistItemModel,
    PlaylistModel,
)
from drivers.database.models.screen import ScreenModel
from drivers.database.models.screen_playlist_assignment import ScreenPlaylistAssignmentModel
from drivers.database.models.screen_sync_state import ScreenSyncStateModel
from ports.repositories.playlist_repository import (
    PlaylistAssignedScreen,
    PlaylistManagementData,
    PlaylistMediaEntry,
)


@log_repository_operations
class SqlAlchemyPlaylistRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_id(
        self,
        playlist_id: UUID,
        *,
        user_id: UUID | None = None,
        for_update: bool = False,
    ) -> Playlist | None:
        statement = select(PlaylistModel).where(PlaylistModel.id == playlist_id)
        if user_id is not None:
            statement = statement.where(PlaylistModel.user_id == user_id)
        if for_update:
            statement = statement.with_for_update()
        model = await self.session.scalar(statement)
        if model is None:
            return None
        items = await self.session.scalars(
            select(PlaylistItemModel)
            .where(PlaylistItemModel.playlist_id == playlist_id)
            .order_by(PlaylistItemModel.position)
        )
        return to_playlist(model, [to_playlist_item(item) for item in items])

    async def list_all(
        self, *, user_id: UUID | None = None, offset: int = 0, limit: int = 100
    ) -> list[Playlist]:
        statement = select(PlaylistModel)
        if user_id is not None:
            statement = statement.where(PlaylistModel.user_id == user_id)
        result = await self.session.scalars(
            statement.order_by(PlaylistModel.created_at).offset(offset).limit(limit)
        )
        return [to_playlist(model) for model in result]

    async def list_by_user_id(
        self,
        user_id: UUID,
        *,
        filter_by_title: str | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[Playlist]:
        statement = select(PlaylistModel).where(PlaylistModel.user_id == user_id)
        if filter_by_title:
            pattern = f"%{filter_by_title}%"
            statement = statement.where(
                or_(PlaylistModel.name.ilike(pattern), PlaylistModel.description.ilike(pattern))
            )
        models = list(
            await self.session.scalars(
                statement.order_by(PlaylistModel.created_at, PlaylistModel.id)
                .offset(offset)
                .limit(limit)
            )
        )
        if not models:
            return []
        items = await self.session.scalars(
            select(PlaylistItemModel)
            .where(PlaylistItemModel.playlist_id.in_([model.id for model in models]))
            .order_by(PlaylistItemModel.playlist_id, PlaylistItemModel.position)
        )
        items_by_playlist: dict[UUID, list[PlaylistItem]] = {model.id: [] for model in models}
        for item in items:
            items_by_playlist[item.playlist_id].append(to_playlist_item(item))
        return [to_playlist(model, items_by_playlist[model.id]) for model in models]

    async def count_by_user_id(self, user_id: UUID, *, filter_by_title: str | None = None) -> int:
        statement = select(func.count(PlaylistModel.id)).where(PlaylistModel.user_id == user_id)
        if filter_by_title:
            pattern = f"%{filter_by_title}%"
            statement = statement.where(
                or_(PlaylistModel.name.ilike(pattern), PlaylistModel.description.ilike(pattern))
            )
        return int(await self.session.scalar(statement) or 0)

    async def list_management_data_by_user_id(
        self,
        user_id: UUID,
        *,
        filter_by_title: str | None,
        assigned: bool | None,
        sort: str,
        offset: int,
        limit: int,
    ) -> tuple[list[PlaylistManagementData], int]:
        active_assignment = exists(
            select(ScreenPlaylistAssignmentModel.id).where(
                ScreenPlaylistAssignmentModel.playlist_id == PlaylistModel.id,
                ScreenPlaylistAssignmentModel.unassigned_at.is_(None),
            )
        )
        conditions = [PlaylistModel.user_id == user_id]
        if filter_by_title:
            pattern = f"%{filter_by_title}%"
            conditions.append(
                or_(PlaylistModel.name.ilike(pattern), PlaylistModel.description.ilike(pattern))
            )
        if assigned is True:
            conditions.append(active_assignment)
        elif assigned is False:
            conditions.append(~active_assignment)

        total_items = int(
            await self.session.scalar(select(func.count(PlaylistModel.id)).where(*conditions)) or 0
        )
        ordering = {
            "recent": (PlaylistModel.updated_at.desc(), PlaylistModel.id.desc()),
            "oldest": (PlaylistModel.updated_at.asc(), PlaylistModel.id.asc()),
            "name_asc": (func.lower(PlaylistModel.name).asc(), PlaylistModel.id.asc()),
        }[sort]
        playlist_models = list(
            await self.session.scalars(
                select(PlaylistModel)
                .where(*conditions)
                .order_by(*ordering)
                .offset(offset)
                .limit(limit)
            )
        )
        return (
            await self._management_data_for_models(
                playlist_models,
                user_id=user_id,
            ),
            total_items,
        )

    async def get_management_data_by_id(
        self,
        playlist_id: UUID,
        *,
        user_id: UUID,
    ) -> PlaylistManagementData | None:
        model = await self.session.scalar(
            select(PlaylistModel).where(
                PlaylistModel.id == playlist_id,
                PlaylistModel.user_id == user_id,
            )
        )
        if model is None:
            return None
        records = await self._management_data_for_models(
            [model],
            user_id=user_id,
        )
        return records[0]

    async def _management_data_for_models(
        self,
        playlist_models: list[PlaylistModel],
        *,
        user_id: UUID,
    ) -> list[PlaylistManagementData]:
        if not playlist_models:
            return []
        playlist_ids = [model.id for model in playlist_models]
        items_by_playlist: dict[UUID, list[PlaylistMediaEntry]] = {
            playlist_id: [] for playlist_id in playlist_ids
        }
        item_rows = (
            await self.session.execute(
                select(PlaylistItemModel, MediaAssetModel)
                .join(MediaAssetModel, MediaAssetModel.id == PlaylistItemModel.media_asset_id)
                .where(
                    PlaylistItemModel.playlist_id.in_(playlist_ids),
                    MediaAssetModel.user_id == user_id,
                    MediaAssetModel.status == "ACTIVE",
                )
                .order_by(PlaylistItemModel.playlist_id, PlaylistItemModel.position)
            )
        ).all()
        for item_model, media_model in item_rows:
            items_by_playlist[item_model.playlist_id].append(
                PlaylistMediaEntry(
                    item=to_playlist_item(item_model),
                    media=to_media_asset(media_model),
                )
            )

        screens_by_playlist: dict[UUID, list[PlaylistAssignedScreen]] = {
            playlist_id: [] for playlist_id in playlist_ids
        }
        screen_rows = (
            await self.session.execute(
                select(ScreenPlaylistAssignmentModel.playlist_id, ScreenModel, ScreenSyncStateModel)
                .join(ScreenModel, ScreenModel.id == ScreenPlaylistAssignmentModel.screen_id)
                .outerjoin(ScreenSyncStateModel, ScreenSyncStateModel.screen_id == ScreenModel.id)
                .where(
                    ScreenPlaylistAssignmentModel.playlist_id.in_(playlist_ids),
                    ScreenPlaylistAssignmentModel.unassigned_at.is_(None),
                    ScreenModel.user_id == user_id,
                )
                .order_by(
                    ScreenPlaylistAssignmentModel.playlist_id, ScreenModel.name, ScreenModel.id
                )
            )
        ).all()
        for playlist_id, screen_model, sync_model in screen_rows:
            screens_by_playlist[playlist_id].append(
                PlaylistAssignedScreen(
                    screen=to_screen(screen_model),
                    sync_state=to_sync_state(sync_model) if sync_model is not None else None,
                )
            )

        return [
            PlaylistManagementData(
                playlist=to_playlist(model),
                items=items_by_playlist[model.id],
                assigned_screens=screens_by_playlist[model.id],
            )
            for model in playlist_models
        ]

    async def save(self, playlist: Playlist) -> Playlist:
        model = PlaylistModel()
        apply_playlist(playlist, model)
        self.session.add(model)
        await flush_session(self.session, "playlist save")
        return to_playlist(model)

    async def update(self, playlist: Playlist) -> Playlist:
        model = await self.session.scalar(
            select(PlaylistModel).where(
                PlaylistModel.id == playlist.id, PlaylistModel.user_id == playlist.user_id
            )
        )
        if model is None:
            raise PersistenceError("playlist was not found")
        apply_playlist(playlist, model)
        await flush_session(self.session, "playlist update")
        return to_playlist(model)

    async def increment_versions(self, playlist_ids: list[UUID]) -> None:
        if not playlist_ids:
            return
        await self.session.execute(
            update(PlaylistModel)
            .where(PlaylistModel.id.in_(playlist_ids))
            .values(
                version=PlaylistModel.version + 1,
                updated_at=func.now(),
            )
        )
        await flush_session(self.session, "playlist version increment")

    async def delete(self, playlist_id: UUID) -> None:
        result = cast(
            CursorResult[Any],
            await self.session.execute(
                delete(PlaylistModel).where(PlaylistModel.id == playlist_id)
            ),
        )
        if result.rowcount == 0:
            raise PersistenceError("playlist was not found")
        await flush_session(self.session, "playlist delete")
