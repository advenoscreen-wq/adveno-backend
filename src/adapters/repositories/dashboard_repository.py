"""SQL queries for dashboard sections, scoped to the authenticated user."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import Date, case, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from adapters.repositories.common import log_repository_operations
from drivers.database.models.entities import (
    MediaAssetModel,
    PlaylistModel,
    ScreenModel,
    ScreenPlaybackEventModel,
)


@log_repository_operations
class SqlAlchemyDashboardRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_summary(self, user_id: UUID) -> dict[str, int]:
        screens = (
            select(func.count())
            .select_from(ScreenModel)
            .where(ScreenModel.user_id == user_id)
            .scalar_subquery()
        )
        active = (
            select(func.count())
            .select_from(ScreenModel)
            .where(ScreenModel.user_id == user_id, ScreenModel.status == "ACTIVE")
            .scalar_subquery()
        )
        media = (
            select(func.count())
            .select_from(MediaAssetModel)
            .where(MediaAssetModel.user_id == user_id)
            .scalar_subquery()
        )
        playlists = (
            select(func.count())
            .select_from(PlaylistModel)
            .where(PlaylistModel.user_id == user_id)
            .scalar_subquery()
        )
        row = (await self.session.execute(select(screens, active, media, playlists))).one()
        return {
            "total_screens": row[0],
            "active_screens": row[1],
            "media_assets": row[2],
            "playlists": row[3],
        }

    async def get_playback_activity(
        self, user_id: UUID, start: datetime, end: datetime
    ) -> list[dict[str, object]]:
        day = cast(func.timezone("UTC", ScreenPlaybackEventModel.played_at), Date).label("date")
        statement = (
            select(
                day,
                func.count().label("total"),
                func.sum(
                    case((ScreenPlaybackEventModel.played_complete_at.is_not(None), 1), else_=0)
                ).label("completed"),
            )
            .join(ScreenModel, ScreenModel.id == ScreenPlaybackEventModel.screen_id)
            .where(
                ScreenModel.user_id == user_id,
                ScreenPlaybackEventModel.played_at >= start,
                ScreenPlaybackEventModel.played_at < end,
            )
            .group_by(day)
            .order_by(day)
        )
        result = await self.session.execute(statement)
        return [
            {
                "date": row.date,
                "total": row.total,
                "completed": row.completed or 0,
                "incomplete": row.total - (row.completed or 0),
            }
            for row in result
        ]

    async def get_recent_screens(self, user_id: UUID, limit: int) -> list[dict[str, object]]:
        statement = (
            select(
                ScreenModel.id.label("screen_id"),
                ScreenModel.name,
                ScreenModel.status,
                ScreenModel.last_seen_at,
            )
            .where(ScreenModel.user_id == user_id, ScreenModel.last_seen_at.is_not(None))
            .order_by(ScreenModel.last_seen_at.desc(), ScreenModel.id)
            .limit(limit)
        )
        result = await self.session.execute(statement)
        return [dict(row._mapping) for row in result]

    async def get_recent_playback(self, user_id: UUID, limit: int) -> list[dict[str, object]]:
        event = ScreenPlaybackEventModel
        statement = (
            select(
                event.event_id,
                event.screen_id,
                event.playlist_id,
                event.playlist_item_id,
                event.media_asset_id,
                event.playlist_version,
                event.played_at,
                event.played_complete_at,
            )
            .join(ScreenModel, ScreenModel.id == event.screen_id)
            .where(ScreenModel.user_id == user_id)
            .order_by(event.played_at.desc(), event.id)
            .limit(limit)
        )
        result = await self.session.execute(statement)
        return [dict(row._mapping) for row in result]
