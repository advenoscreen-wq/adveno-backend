"""Retrieve a playlist with ordered media and assigned screen details."""

from uuid import UUID

from application.exceptions.playlist import PlaylistNotFoundError
from application.use_cases.playlists.management import build_playlist_management_result
from application.use_cases.playlists.results import PlaylistManagementResult
from ports.repositories.playlist_repository import PlaylistRepository
from ports.services.storage_service import StorageService


class GetPlaylistUseCase:
    def __init__(
        self,
        *,
        playlist_repository: PlaylistRepository,
        storage_service: StorageService,
        bucket: str,
    ) -> None:
        self._playlist_repository = playlist_repository
        self._storage_service = storage_service
        self._bucket = bucket

    async def __call__(self, *, playlist_id: UUID, user_id: UUID) -> PlaylistManagementResult:
        data = await self._playlist_repository.get_management_data_by_id(
            playlist_id,
            user_id=user_id,
        )
        if data is None:
            raise PlaylistNotFoundError()
        return build_playlist_management_result(
            data,
            storage_service=self._storage_service,
            bucket=self._bucket,
        )
