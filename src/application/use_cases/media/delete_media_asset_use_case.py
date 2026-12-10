"""Soft-delete a media asset and clean up its playlist references."""

from application.exceptions.media import MediaInUseError, MediaNotFoundError
from application.use_cases.media.commands import DeleteMediaAssetCommand
from application.use_cases.media.results import DeleteMediaAssetResult
from domain.value_object import MediaStatus
from ports.repositories.media_asset_repository import MediaAssetRepository
from ports.repositories.playlist_item_repository import PlaylistItemRepository
from ports.repositories.playlist_repository import PlaylistRepository
from ports.repositories.screen_playlist_assignment_repository import (
    ScreenPlaylistAssignmentRepository,
)
from ports.repositories.screen_sync_state_repository import ScreenSyncStateRepository
from ports.services.storage_service import StorageService


class DeleteMediaAssetUseCase:
    def __init__(
        self,
        *,
        media_repository: MediaAssetRepository,
        playlist_item_repository: PlaylistItemRepository,
        playlist_repository: PlaylistRepository,
        assignment_repository: ScreenPlaylistAssignmentRepository,
        sync_state_repository: ScreenSyncStateRepository,
        storage_service: StorageService,
        bucket: str,
    ) -> None:
        self._media_repository = media_repository
        self._playlist_item_repository = playlist_item_repository
        self._playlist_repository = playlist_repository
        self._assignment_repository = assignment_repository
        self._sync_state_repository = sync_state_repository
        self._storage_service = storage_service
        self._bucket = bucket

    async def __call__(self, command: DeleteMediaAssetCommand) -> DeleteMediaAssetResult:
        media = await self._media_repository.get_by_id(command.media_id, user_id=command.user_id)
        if media is None or media.status is MediaStatus.DELETED:
            raise MediaNotFoundError()

        playlist_ids = await self._media_repository.list_playlist_ids_by_media_asset_id(
            media.id, user_id=command.user_id
        )
        if playlist_ids and not command.force:
            raise MediaInUseError()

        assignments = await self._assignment_repository.list_active_by_playlist_ids(playlist_ids)
        screen_ids = sorted({item.screen_id for item in assignments}, key=str)

        if playlist_ids:
            await self._playlist_item_repository.delete_media_from_playlists(media.id, playlist_ids)
            await self._playlist_repository.increment_versions(playlist_ids)
        for screen_id in screen_ids:
            await self._sync_state_repository.increment_desired_revision(screen_id)

        media.mark_as_deleted()
        await self._media_repository.update(media)

        # Storage errors raise before the request transaction commits, rolling back
        # every database change made above.
        await self._storage_service.delete_object(
            bucket=self._bucket,
            object_path=media.storage_path,
            access_token=command.access_token,
        )
        return DeleteMediaAssetResult(
            media_id=media.id,
            affected_playlist_count=len(playlist_ids),
            affected_screen_count=len(screen_ids),
        )
