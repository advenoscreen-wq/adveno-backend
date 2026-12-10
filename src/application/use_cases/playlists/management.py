"""Build API-facing playlist data from repository projections."""

from datetime import UTC, datetime

from application.use_cases.playlists.results import (
    PlaylistAssignedScreenResult,
    PlaylistManagementResult,
    PlaylistMediaItemResult,
)
from application.use_cases.screens.sync_display_status import get_sync_display_status
from domain.value_object import MediaType
from ports.repositories.playlist_repository import PlaylistManagementData
from ports.services.storage_service import StorageService


def build_playlist_management_result(
    data: PlaylistManagementData,
    *,
    storage_service: StorageService,
    bucket: str,
    now: datetime | None = None,
) -> PlaylistManagementResult:
    current_time = now or datetime.now(UTC)
    items = [
        PlaylistMediaItemResult(
            id=entry.item.id,
            media_asset_id=entry.media.id,
            media_name=entry.media.name,
            media_type=entry.media.media_type,
            mime_type=entry.media.mime_type,
            media_url=storage_service.get_public_url(
                bucket=bucket,
                object_path=entry.media.storage_path,
            ),
            thumbnail_url=(
                storage_service.get_public_url(
                    bucket=bucket,
                    object_path=entry.media.thumbnail_path,
                )
                if entry.media.thumbnail_path
                else None
            ),
            file_size=entry.media.file_size,
            media_duration_seconds=entry.media.duration_seconds,
            width=entry.media.width,
            height=entry.media.height,
            position=entry.item.position,
            duration_seconds=entry.item.duration_seconds,
        )
        for entry in data.items
    ]
    assigned_screens: list[PlaylistAssignedScreenResult] = []
    for entry in data.assigned_screens:
        screen = entry.screen
        sync_state = entry.sync_state
        assigned_screens.append(
            PlaylistAssignedScreenResult(
                screen_id=screen.id,
                screen_name=screen.name,
                screen_code=screen.screen_code,
                device_model=screen.device_model,
                app_version=screen.app_version,
                last_seen_at=screen.last_seen_at,
                connection_status=screen.status,
                sync_status=sync_state.sync_status if sync_state else None,
                display_status=get_sync_display_status(sync_state, now=current_time),
                desired_revision=sync_state.desired_revision if sync_state else None,
                applied_revision=sync_state.applied_revision if sync_state else None,
            )
        )
    total_duration_seconds = sum(
        (
            item.media_duration_seconds
            if item.media_type is MediaType.VIDEO
            else item.duration_seconds
        )
        or 0
        for item in items
    )
    return PlaylistManagementResult(
        playlist=data.playlist,
        items=items,
        assigned_screens=assigned_screens,
        assigned_screen_count=len(assigned_screens),
        total_duration_seconds=total_duration_seconds,
    )
