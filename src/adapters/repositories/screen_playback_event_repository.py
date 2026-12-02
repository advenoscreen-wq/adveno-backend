"""SQLAlchemy repository for immutable screen playback events."""

from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

from sqlalchemy import String, and_, cast, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from adapters.repositories.common import log_repository_operations
from adapters.repositories.mappers import to_media_asset
from domain import MediaAsset, ScreenPlaybackEvent
from drivers.database.models.entities import (
    MediaAssetModel,
    PlaylistModel,
    ScreenModel,
    ScreenPlaybackEventModel,
)


@log_repository_operations
class SqlAlchemyScreenPlaybackEventRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def save_many_idempotently(self, events: Sequence[ScreenPlaybackEvent]) -> int:
        if not events:
            return 0
        statement = (
            insert(ScreenPlaybackEventModel)
            .values(
                [
                    {
                        "id": event.id,
                        "event_id": event.event_id,
                        "screen_id": event.screen_id,
                        "playlist_id": event.playlist_id,
                        "playlist_item_id": event.playlist_item_id,
                        "media_asset_id": event.media_asset_id,
                        "playlist_version": event.playlist_version,
                        "media_checksum": event.media_checksum,
                        "played_at": event.played_at,
                        "played_complete_at": event.played_complete_at,
                    }
                    for event in events
                ]
            )
            .on_conflict_do_nothing(constraint="uq_playback_events_screen_event_id")
            .returning(ScreenPlaybackEventModel.id)
        )
        result = await self.session.scalars(statement)
        return len(result.all())

    async def get_log_summary(
        self,
        screen_id: UUID,
        user_id: UUID,
        *,
        start: datetime,
        end: datetime,
        today_start: datetime,
        today_end: datetime,
    ) -> tuple[int, int, int]:
        event = ScreenPlaybackEventModel
        base = (
            select(event)
            .join(ScreenModel, ScreenModel.id == event.screen_id)
            .where(event.screen_id == screen_id, ScreenModel.user_id == user_id)
        )
        today_count = (
            select(func.count())
            .select_from(
                base.where(event.played_at >= today_start, event.played_at < today_end).subquery()
            )
            .scalar_subquery()
        )
        completed_count = (
            select(func.count())
            .select_from(
                base.where(
                    event.played_at >= start,
                    event.played_at < end,
                    event.played_complete_at.is_not(None),
                ).subquery()
            )
            .scalar_subquery()
        )
        incomplete_count = (
            select(func.count())
            .select_from(
                base.where(
                    event.played_at >= start,
                    event.played_at < end,
                    event.played_complete_at.is_(None),
                ).subquery()
            )
            .scalar_subquery()
        )
        row = (
            await self.session.execute(select(today_count, completed_count, incomplete_count))
        ).one()
        return int(row[0]), int(row[1]), int(row[2])

    @staticmethod
    def _filters(
        screen_id: UUID,
        user_id: UUID,
        *,
        start: datetime,
        end: datetime,
        search: str | None,
        completion_status: str | None,
    ) -> tuple[list[ColumnElement[bool]], bool]:
        event = ScreenPlaybackEventModel
        filters: list[ColumnElement[bool]] = [
            event.screen_id == screen_id,
            ScreenModel.user_id == user_id,
            event.played_at >= start,
            event.played_at < end,
        ]
        if completion_status == "COMPLETED":
            filters.append(event.played_complete_at.is_not(None))
        elif completion_status == "INCOMPLETE":
            filters.append(event.played_complete_at.is_(None))
        has_search = bool(search and search.strip())
        if has_search and search is not None:
            pattern = f"%{search.strip()}%"
            filters.append(
                or_(
                    cast(event.event_id, String).ilike(pattern),
                    cast(event.playlist_id, String).ilike(pattern),
                    cast(event.media_asset_id, String).ilike(pattern),
                    PlaylistModel.name.ilike(pattern),
                    MediaAssetModel.name.ilike(pattern),
                )
            )
        return filters, has_search

    async def count_for_screen(
        self,
        screen_id: UUID,
        user_id: UUID,
        *,
        start: datetime,
        end: datetime,
        search: str | None,
        completion_status: str | None,
    ) -> int:
        filters, has_search = self._filters(
            screen_id,
            user_id,
            start=start,
            end=end,
            search=search,
            completion_status=completion_status,
        )
        statement = (
            select(func.count(func.distinct(ScreenPlaybackEventModel.id)))
            .select_from(ScreenPlaybackEventModel)
            .join(ScreenModel, ScreenModel.id == ScreenPlaybackEventModel.screen_id)
        )
        if has_search:
            statement = statement.outerjoin(
                PlaylistModel,
                and_(
                    PlaylistModel.id == ScreenPlaybackEventModel.playlist_id,
                    PlaylistModel.user_id == user_id,
                ),
            ).outerjoin(
                MediaAssetModel,
                and_(
                    MediaAssetModel.id == ScreenPlaybackEventModel.media_asset_id,
                    MediaAssetModel.user_id == user_id,
                ),
            )
        result = await self.session.execute(statement.where(*filters))
        value = result.scalar_one()
        return int(value or 0)

    async def list_for_screen(
        self,
        screen_id: UUID,
        user_id: UUID,
        *,
        start: datetime,
        end: datetime,
        search: str | None,
        completion_status: str | None,
        offset: int,
        limit: int,
    ) -> list[tuple[ScreenPlaybackEvent, datetime, str | None, MediaAsset | None]]:
        event = ScreenPlaybackEventModel
        filters, _ = self._filters(
            screen_id,
            user_id,
            start=start,
            end=end,
            search=search,
            completion_status=completion_status,
        )
        statement = (
            select(event, PlaylistModel.name, MediaAssetModel)
            .join(ScreenModel, ScreenModel.id == event.screen_id)
            .outerjoin(
                PlaylistModel,
                and_(PlaylistModel.id == event.playlist_id, PlaylistModel.user_id == user_id),
            )
            .outerjoin(
                MediaAssetModel,
                and_(
                    MediaAssetModel.id == event.media_asset_id, MediaAssetModel.user_id == user_id
                ),
            )
            .where(*filters)
            .order_by(event.played_at.desc(), event.received_at.desc(), event.event_id.desc())
            .offset(offset)
            .limit(limit)
        )
        rows = (await self.session.execute(statement)).all()
        return [
            (
                ScreenPlaybackEvent(
                    id=row[0].id,
                    screen_id=row[0].screen_id,
                    event_id=row[0].event_id,
                    playlist_id=row[0].playlist_id,
                    playlist_item_id=row[0].playlist_item_id,
                    media_asset_id=row[0].media_asset_id,
                    playlist_version=row[0].playlist_version,
                    media_checksum=row[0].media_checksum,
                    played_at=row[0].played_at,
                    played_complete_at=row[0].played_complete_at,
                ),
                row[0].received_at,
                row[1],
                to_media_asset(row[2]) if row[2] is not None else None,
            )
            for row in rows
        ]
