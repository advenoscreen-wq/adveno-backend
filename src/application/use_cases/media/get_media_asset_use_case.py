"""Retrieve a media asset owned by the requesting user."""

from uuid import UUID

from application.exceptions.media import MediaNotFoundError
from application.use_cases.media.results import (
    MediaAssetDetailsWithUrl,
    MediaPlaylistDetails,
    MediaPlaylistSlot,
    MediaScreenDetails,
)
from domain.entities.common import utc_now
from domain.value_object import MediaStatus, ScreenStatus
from ports.repositories.media_asset_repository import MediaAssetRepository
from ports.services.storage_service import StorageService


class GetMediaAssetUseCase:
    def __init__(
        self,
        *,
        repository: MediaAssetRepository,
        storage_service: StorageService,
        bucket: str,
    ) -> None:
        self._repository = repository
        self._storage_service = storage_service
        self._bucket = bucket

    async def __call__(self, *, media_id: UUID, user_id: UUID) -> MediaAssetDetailsWithUrl:
        media = await self._repository.get_by_id(media_id, user_id=user_id)
        if media is None or media.status is MediaStatus.DELETED:
            raise MediaNotFoundError()
        playlist_usage = await self._repository.get_playlist_usage(media_id, user_id=user_id)
        grouped_playlists: dict[UUID, MediaPlaylistDetails] = {}
        for item in playlist_usage:
            details = grouped_playlists.get(item.playlist_id)
            slot = MediaPlaylistSlot(item.position, item.duration_seconds)
            if details is None:
                grouped_playlists[item.playlist_id] = MediaPlaylistDetails(
                    playlist_id=item.playlist_id,
                    playlist_name=item.playlist_name,
                    slots=[slot],
                    assigned_screen_count=item.assigned_screen_count,
                )
            else:
                grouped_playlists[item.playlist_id] = MediaPlaylistDetails(
                    playlist_id=details.playlist_id,
                    playlist_name=details.playlist_name,
                    slots=[*details.slots, slot],
                    assigned_screen_count=details.assigned_screen_count,
                )

        screen_usage = await self._repository.get_screen_usage(media_id, user_id=user_id)
        screens = []
        for screen in screen_usage:
            screens.append(
                MediaScreenDetails(
                    screen_id=screen.screen_id,
                    screen_name=screen.screen_name,
                    screen_code=screen.screen_code,
                    device_model=screen.device_model,
                    app_version=screen.app_version,
                    connection_status=ScreenStatus(screen.status),
                    last_seen_at=screen.last_seen_at,
                    sync_status=screen.sync_status,
                    desired_revision=screen.desired_revision,
                    applied_revision=screen.applied_revision,
                )
            )

        analytics = await self._repository.get_playback_analytics(
            media_id, user_id=user_id, now=utc_now()
        )
        return MediaAssetDetailsWithUrl(
            media=media,
            media_url=self._storage_service.get_public_url(
                bucket=self._bucket,
                object_path=media.storage_path,
            ),
            playlists=list(grouped_playlists.values()),
            screens=screens,
            analytics=analytics,
            playlist_count=len(grouped_playlists),
            screen_count=len(screens),
            play_count=analytics.total_plays,
            thumbnail_url=(
                self._storage_service.get_public_url(
                    bucket=self._bucket,
                    object_path=media.thumbnail_path,
                )
                if media.thumbnail_path
                else None
            ),
        )
