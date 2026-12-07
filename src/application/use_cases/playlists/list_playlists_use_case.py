"""List a user's playlists with management summaries and pagination."""

from math import ceil
from uuid import UUID

from application.use_cases.playlists.management import build_playlist_management_result
from application.use_cases.playlists.results import ListPlaylistsResult
from ports.repositories.playlist_repository import PlaylistRepository
from ports.services.storage_service import StorageService


class ListPlaylistsUseCase:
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

    async def __call__(
        self,
        *,
        user_id: UUID,
        filter_by_title: str | None,
        assigned: bool | None,
        sort: str,
        page: int,
        limit: int,
    ) -> ListPlaylistsResult:
        title_filter = filter_by_title.strip() if filter_by_title else None
        title_filter = title_filter or None
        records, total_items = await self._playlist_repository.list_management_data_by_user_id(
            user_id,
            filter_by_title=title_filter,
            assigned=assigned,
            sort=sort,
            offset=(page - 1) * limit,
            limit=limit,
        )
        total_pages = ceil(total_items / limit) if total_items else 0
        return ListPlaylistsResult(
            items=[
                build_playlist_management_result(
                    record,
                    storage_service=self._storage_service,
                    bucket=self._bucket,
                )
                for record in records
            ],
            total_pages=total_pages,
            total_items=total_items,
            has_next=page < total_pages,
            has_prev=page > 1,
            limit=limit,
            page=page,
        )
