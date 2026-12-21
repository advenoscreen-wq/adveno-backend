"""SQLAlchemy repository implementations for domain persistence contracts."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import and_, delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import CursorResult
from sqlalchemy.ext.asyncio import AsyncSession

from adapters.repositories.common import flush_session, log_repository_operations
from adapters.repositories.mappers import (
    apply_screen,
    to_credential,
    to_media_asset,
    to_playlist,
    to_screen,
    to_sync_state,
)
from domain import (
    MediaAsset,
    Playlist,
    Screen,
    ScreenConnectionStatus,
    ScreenCredential,
    ScreenPlaybackEvent,
    ScreenSyncState,
    screen_code_prefix,
)
from domain.exceptions import PersistenceError
from drivers.database.models.entities import (
    MediaAssetModel,
    PlaylistModel,
    ScreenCodeSequenceModel,
    ScreenCredentialModel,
    ScreenModel,
    ScreenPlaybackEventModel,
    ScreenPlaylistAssignmentModel,
    ScreenSyncStateModel,
)


@log_repository_operations
class SqlAlchemyScreenRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def generate_screen_code(self, source_text: str) -> str:
        prefix = screen_code_prefix(source_text)
        while True:
            statement = (
                insert(ScreenCodeSequenceModel)
                .values(prefix=prefix, last_number=1)
                .on_conflict_do_update(
                    index_elements=[ScreenCodeSequenceModel.prefix],
                    set_={"last_number": ScreenCodeSequenceModel.last_number + 1},
                )
                .returning(ScreenCodeSequenceModel.last_number)
            )
            number = await self.session.scalar(statement)
            if number is None:
                raise RuntimeError("screen code sequence did not return a number")
            candidate = f"{prefix}-{number:03d}"
            existing = await self.session.scalar(
                select(ScreenModel.id).where(ScreenModel.screen_code == candidate)
            )
            if existing is None:
                return candidate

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
    ):
        latest_credential_id = (
            select(ScreenCredentialModel.id)
            .where(ScreenCredentialModel.screen_id == ScreenModel.id)
            .order_by(
                ScreenCredentialModel.revoked_at.is_(None).desc(),
                ScreenCredentialModel.created_at.desc(),
            )
            .limit(1)
            .correlate(ScreenModel)
            .scalar_subquery()
        )
        latest_event_id = (
            select(ScreenPlaybackEventModel.id)
            .where(ScreenPlaybackEventModel.screen_id == ScreenModel.id)
            .order_by(ScreenPlaybackEventModel.played_at.desc(), ScreenPlaybackEventModel.id.desc())
            .limit(1)
            .correlate(ScreenModel)
            .scalar_subquery()
        )
        statement = (
            select(
                ScreenModel,
                PlaylistModel,
                ScreenSyncStateModel,
                ScreenCredentialModel,
                ScreenPlaybackEventModel,
                MediaAssetModel,
            )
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
            .outerjoin(ScreenCredentialModel, ScreenCredentialModel.id == latest_credential_id)
            .outerjoin(ScreenPlaybackEventModel, ScreenPlaybackEventModel.id == latest_event_id)
            .outerjoin(
                MediaAssetModel,
                and_(
                    MediaAssetModel.id == ScreenPlaybackEventModel.media_asset_id,
                    MediaAssetModel.user_id == user_id,
                ),
            )
            .where(ScreenModel.id == screen_id, ScreenModel.user_id == user_id)
        )
        row = (await self.session.execute(statement)).one_or_none()
        if row is None:
            return None
        screen_model, playlist_model, sync_model, credential_model, event_model, media_model = row
        playback_event = (
            ScreenPlaybackEvent(
                id=event_model.id,
                screen_id=event_model.screen_id,
                event_id=event_model.event_id,
                playlist_id=event_model.playlist_id,
                playlist_item_id=event_model.playlist_item_id,
                media_asset_id=event_model.media_asset_id,
                playlist_version=event_model.playlist_version,
                media_checksum=event_model.media_checksum,
                played_at=event_model.played_at,
                played_complete_at=event_model.played_complete_at,
            )
            if event_model is not None
            else None
        )
        return (
            to_screen(screen_model),
            to_playlist(playlist_model) if playlist_model is not None else None,
            to_sync_state(sync_model) if sync_model is not None else None,
            to_credential(credential_model) if credential_model is not None else None,
            playback_event,
            to_media_asset(media_model) if media_model is not None else None,
        )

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

    async def set_connection_state(
        self,
        screen_id: UUID,
        *,
        connection_id: UUID,
        status: ScreenConnectionStatus,
    ) -> bool:
        screen = await self.get_by_id(screen_id, for_update=True)
        if screen is None:
            return False
        if status is ScreenConnectionStatus.CONNECTED:
            screen.mark_connection_open(connection_id)
            await self.update(screen)
            return True
        changed = screen.mark_connection_closed(connection_id)
        if changed:
            await self.update(screen)
        return changed

    async def disconnect_all_connections(self) -> int:
        result = await self.session.execute(
            update(ScreenModel)
            .where(ScreenModel.connection_status == ScreenConnectionStatus.CONNECTED.value)
            .values(
                connection_status=ScreenConnectionStatus.DISCONNECTED.value,
                connection_id=None,
            )
        )
        if not isinstance(result, CursorResult):
            return 0
        return result.rowcount or 0

    async def get_owned_by_ids_for_update(
        self, screen_ids: list[UUID], *, user_id: UUID
    ) -> list[Screen]:
        if not screen_ids:
            return []
        models = await self.session.scalars(
            select(ScreenModel)
            .where(ScreenModel.user_id == user_id, ScreenModel.id.in_(screen_ids))
            .order_by(ScreenModel.id)
            .with_for_update()
        )
        return [to_screen(model) for model in models]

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
            statement = statement.outerjoin(
                ScreenSyncStateModel,
                ScreenSyncStateModel.screen_id == ScreenModel.id,
            ).where(
                ScreenModel.status == filter_by_status,
                or_(
                    ScreenSyncStateModel.sync_status.is_(None),
                    ScreenSyncStateModel.sync_status != "FAILED",
                ),
            )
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
            statement = statement.where(
                ScreenModel.status == filter_by_status,
                or_(
                    ScreenSyncStateModel.sync_status.is_(None),
                    ScreenSyncStateModel.sync_status != "FAILED",
                ),
            )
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
