"""SQLAlchemy repository implementations for domain persistence contracts."""

from __future__ import annotations

from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import and_, case, distinct, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from adapters.repositories.common import flush_session, log_repository_operations
from adapters.repositories.mappers import (
    apply_media_asset,
    to_media_asset,
)
from domain.entities.entities import (
    MediaAsset,
)
from domain.exceptions import PersistenceError
from drivers.database.models.entities import (
    MediaAssetModel,
)
from drivers.database.models.playlist import PlaylistModel
from drivers.database.models.playlist_item import PlaylistItemModel
from drivers.database.models.screen import ScreenModel
from drivers.database.models.screen_playback_event import ScreenPlaybackEventModel
from drivers.database.models.screen_playlist_assignment import ScreenPlaylistAssignmentModel
from drivers.database.models.screen_sync_state import ScreenSyncStateModel
from ports.repositories.media_asset_repository import (
    MediaAssetUsage,
    MediaPlaybackAnalytics,
    MediaPlaylistUsage,
    MediaScreenUsage,
)


@log_repository_operations
class SqlAlchemyMediaAssetRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_id(self, asset_id: UUID, *, user_id: UUID | None = None) -> MediaAsset | None:
        statement = select(MediaAssetModel).where(MediaAssetModel.id == asset_id)
        if user_id is not None:
            statement = statement.where(MediaAssetModel.user_id == user_id)
        model = await self.session.scalar(statement)
        return to_media_asset(model) if model else None

    async def list_all(
        self, *, user_id: UUID | None = None, offset: int = 0, limit: int = 100
    ) -> list[MediaAsset]:
        statement = select(MediaAssetModel)
        if user_id is not None:
            statement = statement.where(MediaAssetModel.user_id == user_id)
        result = await self.session.scalars(
            statement.order_by(MediaAssetModel.created_at).offset(offset).limit(limit)
        )
        return [to_media_asset(model) for model in result]

    async def list_active(
        self, *, user_id: UUID | None = None, offset: int = 0, limit: int = 100
    ) -> list[MediaAsset]:
        statement = select(MediaAssetModel).where(MediaAssetModel.status == "ACTIVE")
        if user_id is not None:
            statement = statement.where(MediaAssetModel.user_id == user_id)
        result = await self.session.scalars(
            statement.order_by(MediaAssetModel.created_at).offset(offset).limit(limit)
        )
        return [to_media_asset(model) for model in result]

    async def list_by_user_id(
        self,
        user_id: UUID,
        *,
        filter_by_name: str | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[MediaAsset]:
        statement = select(MediaAssetModel).where(MediaAssetModel.user_id == user_id)
        if filter_by_name:
            statement = statement.where(MediaAssetModel.name.ilike(f"%{filter_by_name}%"))
        result = await self.session.scalars(
            statement.order_by(MediaAssetModel.created_at, MediaAssetModel.id)
            .offset(offset)
            .limit(limit)
        )
        return [to_media_asset(model) for model in result]

    async def count_by_user_id(self, user_id: UUID, *, filter_by_name: str | None = None) -> int:
        statement = select(func.count(MediaAssetModel.id)).where(MediaAssetModel.user_id == user_id)
        if filter_by_name:
            statement = statement.where(MediaAssetModel.name.ilike(f"%{filter_by_name}%"))
        return int(await self.session.scalar(statement) or 0)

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
    ) -> tuple[list[MediaAssetUsage], int]:
        playlist_count = (
            select(func.count(distinct(PlaylistItemModel.playlist_id)))
            .join(PlaylistModel, PlaylistModel.id == PlaylistItemModel.playlist_id)
            .where(
                PlaylistItemModel.media_asset_id == MediaAssetModel.id,
                PlaylistModel.user_id == user_id,
            )
            .scalar_subquery()
        )
        screen_count = (
            select(func.count(distinct(ScreenPlaylistAssignmentModel.screen_id)))
            .join(
                PlaylistItemModel,
                PlaylistItemModel.playlist_id == ScreenPlaylistAssignmentModel.playlist_id,
            )
            .join(ScreenModel, ScreenModel.id == ScreenPlaylistAssignmentModel.screen_id)
            .where(
                PlaylistItemModel.media_asset_id == MediaAssetModel.id,
                ScreenModel.user_id == user_id,
                ScreenPlaylistAssignmentModel.unassigned_at.is_(None),
            )
            .scalar_subquery()
        )
        play_count = (
            select(func.count(ScreenPlaybackEventModel.id))
            .where(ScreenPlaybackEventModel.media_asset_id == MediaAssetModel.id)
            .scalar_subquery()
        )
        conditions = [
            MediaAssetModel.user_id == user_id,
            MediaAssetModel.status != "DELETED",
        ]
        if media_type:
            conditions.append(MediaAssetModel.media_type == media_type)
        if filter_by_name:
            pattern = f"%{filter_by_name}%"
            filename = func.regexp_replace(MediaAssetModel.storage_path, r"^.*/", "")
            conditions.append(
                or_(
                    MediaAssetModel.name.ilike(pattern),
                    filename.ilike(pattern),
                )
            )
        if in_use is True:
            conditions.append(playlist_count > 0)
        elif in_use is False:
            conditions.append(playlist_count == 0)

        total_items = int(
            await self.session.scalar(select(func.count(MediaAssetModel.id)).where(*conditions))
            or 0
        )
        order_by = {
            "recent": (MediaAssetModel.created_at.desc(), MediaAssetModel.id.desc()),
            "oldest": (MediaAssetModel.created_at.asc(), MediaAssetModel.id.asc()),
            "name_asc": (func.lower(MediaAssetModel.name).asc(), MediaAssetModel.id.asc()),
            "size_desc": (MediaAssetModel.file_size.desc(), MediaAssetModel.id.desc()),
        }[sort]
        rows = (
            await self.session.execute(
                select(MediaAssetModel, playlist_count, screen_count, play_count)
                .where(*conditions)
                .order_by(*order_by)
                .offset(offset)
                .limit(limit)
            )
        ).all()
        return (
            [
                MediaAssetUsage(
                    media=to_media_asset(row[0]),
                    playlist_count=int(row[1] or 0),
                    screen_count=int(row[2] or 0),
                    play_count=int(row[3] or 0),
                )
                for row in rows
            ],
            total_items,
        )

    async def get_playlist_usage(
        self, asset_id: UUID, *, user_id: UUID
    ) -> list[MediaPlaylistUsage]:
        active_screen_counts = (
            select(
                ScreenPlaylistAssignmentModel.playlist_id.label("playlist_id"),
                func.count(distinct(ScreenPlaylistAssignmentModel.screen_id)).label("screen_count"),
            )
            .join(ScreenModel, ScreenModel.id == ScreenPlaylistAssignmentModel.screen_id)
            .where(
                ScreenModel.user_id == user_id,
                ScreenPlaylistAssignmentModel.unassigned_at.is_(None),
            )
            .group_by(ScreenPlaylistAssignmentModel.playlist_id)
            .subquery()
        )
        rows = (
            await self.session.execute(
                select(
                    PlaylistModel.id,
                    PlaylistModel.name,
                    PlaylistItemModel.position,
                    PlaylistItemModel.duration_seconds,
                    func.coalesce(active_screen_counts.c.screen_count, 0),
                )
                .join(PlaylistItemModel, PlaylistItemModel.playlist_id == PlaylistModel.id)
                .outerjoin(
                    active_screen_counts,
                    active_screen_counts.c.playlist_id == PlaylistModel.id,
                )
                .where(
                    PlaylistItemModel.media_asset_id == asset_id,
                    PlaylistModel.user_id == user_id,
                )
                .order_by(PlaylistModel.name, PlaylistItemModel.position)
            )
        ).all()
        return [
            MediaPlaylistUsage(
                playlist_id=row[0],
                playlist_name=row[1],
                position=row[2],
                duration_seconds=row[3],
                assigned_screen_count=int(row[4]),
            )
            for row in rows
        ]

    async def get_screen_usage(self, asset_id: UUID, *, user_id: UUID) -> list[MediaScreenUsage]:
        rows = (
            await self.session.execute(
                select(
                    ScreenModel.id,
                    ScreenModel.name,
                    ScreenModel.screen_code,
                    ScreenModel.device_model,
                    ScreenModel.app_version,
                    ScreenModel.status,
                    ScreenModel.last_seen_at,
                    ScreenSyncStateModel.sync_status,
                    ScreenSyncStateModel.desired_revision,
                    ScreenSyncStateModel.applied_revision,
                )
                .join(
                    ScreenPlaylistAssignmentModel,
                    ScreenPlaylistAssignmentModel.screen_id == ScreenModel.id,
                )
                .join(
                    PlaylistItemModel,
                    PlaylistItemModel.playlist_id == ScreenPlaylistAssignmentModel.playlist_id,
                )
                .outerjoin(ScreenSyncStateModel, ScreenSyncStateModel.screen_id == ScreenModel.id)
                .where(
                    PlaylistItemModel.media_asset_id == asset_id,
                    ScreenModel.user_id == user_id,
                    ScreenPlaylistAssignmentModel.unassigned_at.is_(None),
                )
                .distinct()
                .order_by(ScreenModel.name, ScreenModel.id)
            )
        ).all()
        return [
            MediaScreenUsage(
                screen_id=row[0],
                screen_name=row[1],
                screen_code=row[2],
                device_model=row[3],
                app_version=row[4],
                status=row[5],
                last_seen_at=row[6],
                sync_status=row[7],
                desired_revision=row[8],
                applied_revision=row[9],
            )
            for row in rows
        ]

    async def get_playback_analytics(
        self, asset_id: UUID, *, user_id: UUID, now: datetime
    ) -> MediaPlaybackAnalytics:
        recent_start = now - timedelta(days=7)
        previous_start = now - timedelta(days=14)
        recent_count = func.count(
            case(
                (
                    and_(
                        ScreenPlaybackEventModel.played_at >= recent_start,
                        ScreenPlaybackEventModel.played_at <= now,
                    ),
                    1,
                )
            )
        )
        previous_count = func.count(
            case(
                (
                    and_(
                        ScreenPlaybackEventModel.played_at >= previous_start,
                        ScreenPlaybackEventModel.played_at < recent_start,
                        ScreenPlaybackEventModel.played_at <= now,
                    ),
                    1,
                )
            )
        )
        total, recent, previous = (
            await self.session.execute(
                select(
                    func.count(ScreenPlaybackEventModel.id),
                    recent_count,
                    previous_count,
                ).where(ScreenPlaybackEventModel.media_asset_id == asset_id)
            )
        ).one()
        latest = (
            await self.session.execute(
                select(ScreenPlaybackEventModel.played_at, ScreenModel.name)
                .select_from(ScreenPlaybackEventModel)
                .outerjoin(ScreenModel, ScreenModel.id == ScreenPlaybackEventModel.screen_id)
                .where(
                    ScreenPlaybackEventModel.media_asset_id == asset_id,
                    ScreenPlaybackEventModel.played_at <= now,
                )
                .order_by(ScreenPlaybackEventModel.played_at.desc())
                .limit(1)
            )
        ).one_or_none()
        growth = (
            None
            if int(previous or 0) == 0
            else (int(recent or 0) - int(previous)) * 100 / int(previous)
        )
        return MediaPlaybackAnalytics(
            total_plays=int(total or 0),
            weekly_growth_percentage=growth,
            last_played_at=latest[0] if latest else None,
            last_played_screen_name=latest[1] if latest else None,
        )

    async def list_playlist_ids_by_media_asset_id(
        self, asset_id: UUID, *, user_id: UUID
    ) -> list[UUID]:
        result = await self.session.scalars(
            select(PlaylistItemModel.playlist_id)
            .join(PlaylistModel, PlaylistModel.id == PlaylistItemModel.playlist_id)
            .where(
                PlaylistItemModel.media_asset_id == asset_id,
                PlaylistModel.user_id == user_id,
            )
            .distinct()
        )
        return list(result)

    async def save(self, asset: MediaAsset) -> MediaAsset:
        model = MediaAssetModel()
        apply_media_asset(asset, model)
        self.session.add(model)
        await flush_session(self.session, "media asset save")
        return to_media_asset(model)

    async def update(self, asset: MediaAsset) -> MediaAsset:
        model = await self.session.scalar(
            select(MediaAssetModel).where(
                MediaAssetModel.id == asset.id, MediaAssetModel.user_id == asset.user_id
            )
        )
        if model is None:
            raise PersistenceError("media asset was not found")
        apply_media_asset(asset, model)
        await flush_session(self.session, "media asset update")
        return to_media_asset(model)

    async def set_thumbnail_path_if_current(
        self, asset_id: UUID, *, checksum: str, thumbnail_path: str
    ) -> bool:
        result = await self.session.execute(
            update(MediaAssetModel)
            .where(
                MediaAssetModel.id == asset_id,
                MediaAssetModel.checksum == checksum,
                MediaAssetModel.status == "ACTIVE",
                MediaAssetModel.media_type == "VIDEO",
            )
            .values(thumbnail_path=thumbnail_path, updated_at=func.now())
            .returning(MediaAssetModel.id)
        )
        return result.scalar_one_or_none() is not None
