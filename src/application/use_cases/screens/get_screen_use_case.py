"""Retrieve a user's screen and its active playlist assignment."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from application.exceptions.screen import ScreenNotFoundError
from application.use_cases.screens.results import GetScreenResult, LatestScreenPlaybackResult
from application.use_cases.screens.sync_display_status import get_sync_display_status
from ports.repositories.playlist_repository import PlaylistRepository
from ports.repositories.screen_repository import ScreenRepository
from ports.services.storage_service import StorageService


class GetScreenUseCase:
    def __init__(
        self,
        *,
        screen_repository: ScreenRepository,
        playlist_repository: PlaylistRepository,
        storage_service: StorageService,
        media_storage_bucket: str,
        heartbeat_timeout_seconds: int,
    ) -> None:
        self._screen_repository = screen_repository
        self._playlist_repository = playlist_repository
        self._storage_service = storage_service
        self._media_storage_bucket = media_storage_bucket
        self._heartbeat_timeout_seconds = heartbeat_timeout_seconds

    async def __call__(self, *, screen_id: UUID, user_id: UUID) -> GetScreenResult:
        detail = await self._screen_repository.get_detail_by_id(screen_id, user_id=user_id)
        if detail is None:
            raise ScreenNotFoundError()
        screen, assigned_playlist, sync_state, credential, playback_event, media = detail
        if assigned_playlist is not None:
            assigned_playlist = await self._playlist_repository.get_by_id(
                assigned_playlist.id,
                user_id=user_id,
            )
        now = datetime.now(UTC)
        if not screen.is_active:
            connection_status = "INACTIVE"
        elif screen.last_seen_at is None or now - screen.last_seen_at > timedelta(
            seconds=self._heartbeat_timeout_seconds
        ):
            connection_status = "OFFLINE"
        else:
            connection_status = "ONLINE"
        sync_display_status = get_sync_display_status(sync_state, now=now)
        latest_playback = None
        if playback_event is not None:
            latest_playback = LatestScreenPlaybackResult(
                event=playback_event,
                media=media,
                media_url=(
                    self._storage_service.get_public_url(
                        bucket=self._media_storage_bucket,
                        object_path=media.storage_path,
                    )
                    if media is not None
                    else None
                ),
            )
        return GetScreenResult(
            screen=screen,
            assigned_playlist=assigned_playlist,
            connection_status=connection_status,
            heartbeat_timeout_seconds=self._heartbeat_timeout_seconds,
            sync_state=sync_state,
            sync_display_status=sync_display_status,
            credential=credential,
            latest_playback=latest_playback,
        )
