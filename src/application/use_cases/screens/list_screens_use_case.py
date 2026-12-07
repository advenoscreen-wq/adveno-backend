"""List a user's screens with pagination."""

from datetime import UTC, datetime
from math import ceil
from uuid import UUID

from application.use_cases.screens.results import ListScreensResult, ScreenListItem
from application.use_cases.screens.sync_display_status import get_sync_display_status
from ports.repositories.screen_repository import ScreenRepository


class ListScreensUseCase:
    def __init__(self, *, screen_repository: ScreenRepository) -> None:
        self._screen_repository = screen_repository

    async def __call__(
        self,
        *,
        user_id: UUID,
        filter_by_name: str | None,
        filter_by_status: str | None = None,
        page: int,
        limit: int,
    ) -> ListScreensResult:
        name_filter = filter_by_name.strip() if filter_by_name else None
        name_filter = name_filter or None
        status_filter = filter_by_status.strip().upper() if filter_by_status else None
        now = datetime.now(UTC)
        total_items = await self._screen_repository.count_by_user_id(
            user_id,
            filter_by_name=name_filter,
            filter_by_status=status_filter,
        )
        total_pages = ceil(total_items / limit) if total_items else 0
        rows = await self._screen_repository.list_with_dashboard_state_by_user_id(
            user_id,
            filter_by_name=name_filter,
            filter_by_status=status_filter,
            offset=(page - 1) * limit,
            limit=limit,
        )
        items = [
            ScreenListItem(
                screen=screen,
                assigned_playlist=playlist,
                sync_state=sync_state,
                sync_display_status=get_sync_display_status(sync_state, now=now),
            )
            for screen, playlist, sync_state in rows
        ]
        return ListScreensResult(
            items=items,
            total_pages=total_pages,
            total_items=total_items,
            has_next=page < total_pages,
            has_prev=page > 1,
            limit=limit,
            page=page,
        )
