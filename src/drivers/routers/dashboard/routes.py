"""Dashboard aggregation endpoints for the management application."""

from datetime import UTC, date, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Query

from application.exceptions.dashboard import InvalidDashboardDateRangeError
from drivers.routers.dashboard.dependencies import (
    DashboardPlaybackActivity,
    DashboardRecentPlayback,
    DashboardRecentScreens,
    DashboardSummary,
)
from drivers.routers.dependencies import CurrentUser
from drivers.schemas.dashboard import (
    DashboardPlaybackActivityResponse,
    DashboardPlaybackDayResponse,
    DashboardRecentPlaybackListResponse,
    DashboardRecentPlaybackResponse,
    DashboardRecentScreenListResponse,
    DashboardRecentScreenResponse,
    DashboardSummaryResponse,
)

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/summary", response_model=DashboardSummaryResponse)
async def dashboard_summary(
    current_user: CurrentUser, use_case: DashboardSummary
) -> DashboardSummaryResponse:
    return DashboardSummaryResponse(**(await use_case(current_user.id)))


@router.get("/playback-activity", response_model=DashboardPlaybackActivityResponse)
async def dashboard_playback_activity(
    current_user: CurrentUser,
    use_case: DashboardPlaybackActivity,
    from_date: Annotated[date | None, Query(alias="from")] = None,
    to_date: Annotated[date | None, Query(alias="to")] = None,
) -> DashboardPlaybackActivityResponse:
    if (from_date is None) != (to_date is None):
        raise InvalidDashboardDateRangeError("from and to must be provided together.")
    if from_date is not None and to_date is not None and from_date >= to_date:
        raise InvalidDashboardDateRangeError("from must be earlier than to.")
    today = datetime.now(UTC).date()
    effective_to = to_date or today
    effective_from = from_date or effective_to - timedelta(days=6)
    query_end = to_date if to_date is not None else effective_to + timedelta(days=1)
    items = await use_case(current_user.id, from_date or effective_from, query_end)
    return DashboardPlaybackActivityResponse(
        from_date=effective_from,
        to_date=effective_to,
        items=[
            DashboardPlaybackDayResponse(
                bucket_start=item.bucket_start,
                play_count=item.play_count,
                completed_count=item.completed_count,
                incomplete_count=item.incomplete_count,
            )
            for item in items
        ],
    )


@router.get("/recent-screens", response_model=DashboardRecentScreenListResponse)
async def dashboard_recent_screens(
    current_user: CurrentUser,
    use_case: DashboardRecentScreens,
    limit: int = Query(default=5, ge=1, le=20),
) -> DashboardRecentScreenListResponse:
    items = await use_case(current_user.id, limit)
    return DashboardRecentScreenListResponse(
        items=[
            DashboardRecentScreenResponse(
                screen_id=item.screen_id,
                name=item.name,
                status=item.status,
                last_seen_at=item.last_seen_at,
            )
            for item in items
        ]
    )


@router.get("/recent-playback", response_model=DashboardRecentPlaybackListResponse)
async def dashboard_recent_playback(
    current_user: CurrentUser,
    use_case: DashboardRecentPlayback,
    limit: int = Query(default=5, ge=1, le=20),
) -> DashboardRecentPlaybackListResponse:
    items = await use_case(current_user.id, limit)
    return DashboardRecentPlaybackListResponse(
        items=[
            DashboardRecentPlaybackResponse(
                event_id=item.event_id,
                screen_id=item.screen_id,
                playlist_id=item.playlist_id,
                playlist_item_id=item.playlist_item_id,
                media_asset_id=item.media_asset_id,
                playlist_version=item.playlist_version,
                played_at=item.played_at,
                played_complete_at=item.played_complete_at,
                completion_status=item.completion_status,
            )
            for item in items
        ]
    )
