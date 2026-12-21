"""Screen management routes for the user-facing app."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query, Response, status

from application.use_cases.screens.commands import (
    AcknowledgeScreenSyncCommand,
    CreateScreenAdminSessionCommand,
    GetScreenPlaybackLogsCommand,
    PlaybackEventData,
    ReportScreenPlaybackEventsCommand,
    SendScreenActionCommand,
    VerifyScreenAdminSessionCommand,
)
from domain.value_object import (
    ScreenRemoteAction,
    SyncDisplayStatus,
)
from drivers.routers.dependencies import CurrentUser
from drivers.routers.screens.dependencies import (
    AcknowledgeScreenSync,
    AssignPlaylist,
    CheckScreenSync,
    CreateScreenAdminSession,
    DeleteScreen,
    GetAssignedPlaylist,
    GetScreen,
    GetScreenPlaybackLogs,
    ListReconnectScreenOptions,
    ListScreens,
    LogoutScreen,
    ProtectedScreenAdminSessionDependency,
    ReportScreenPlaybackEvents,
    RevokeScreenAdminSession,
    ScreenCommandDispatcherDependency,
    ScreenDeviceCredential,
    SendScreenAction,
    UnassignPlaylist,
    UpdateScreen,
    VerifyScreenAdminSession,
    VerifyScreenCredential,
)
from drivers.schemas.common import PaginationResponse
from drivers.schemas.playlists import PlaylistResponse
from drivers.schemas.screens import (
    AssignedScreenPlaylistResponse,
    AssignPlaylistRequest,
    CreateScreenAdminSessionResponse,
    ReportScreenPlaybackEventsRequest,
    ReportScreenPlaybackEventsResponse,
    ScreenConnectionResponse,
    ScreenCredentialStatusResponse,
    ScreenCredentialVerificationResponse,
    ScreenDetailSyncStateResponse,
    ScreenLatestPlaybackMediaResponse,
    ScreenLatestPlaybackResponse,
    ScreenListItemResponse,
    ScreenListPlaylistResponse,
    ScreenListSyncStateResponse,
    ScreenPlaybackLogItemResponse,
    ScreenPlaybackLogsResponse,
    ScreenPlaybackLogSummaryResponse,
    ScreenPlaylistAssignmentResponse,
    ScreenReconnectOptionResponse,
    ScreenResponse,
    ScreenSyncAcknowledgmentRequest,
    ScreenSyncCheckResponse,
    SendScreenActionRequest,
    SendScreenActionResponse,
    UpdateScreenRequest,
    UpdateScreenResponse,
    VerifyScreenAdminSessionRequest,
    VerifyScreenAdminSessionResponse,
)

router = APIRouter(prefix="/screens", tags=["screens"])


@router.get("/{screen_id}/playback-events", response_model=ScreenPlaybackLogsResponse)
async def get_screen_playback_logs(
    screen_id: UUID,
    current_user: CurrentUser,
    use_case: GetScreenPlaybackLogs,
    period: Literal["TODAY", "YESTERDAY", "LAST_7_DAYS", "CUSTOM"] = Query(default="TODAY"),
    from_datetime: Annotated[datetime | None, Query(alias="from")] = None,
    to_datetime: Annotated[datetime | None, Query(alias="to")] = None,
    search: str | None = Query(default=None, max_length=255),
    completion_status: Literal["COMPLETED", "INCOMPLETE"] | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
) -> ScreenPlaybackLogsResponse:
    result = await use_case(
        GetScreenPlaybackLogsCommand(
            screen_id=screen_id,
            user_id=current_user.id,
            period=period,
            start=from_datetime,
            end=to_datetime,
            search=search,
            completion_status=completion_status,
            page=page,
            limit=limit,
        )
    )
    return ScreenPlaybackLogsResponse(
        summary=ScreenPlaybackLogSummaryResponse(
            events_today=result.summary.events_today,
            completed_events=result.summary.completed_events,
            incomplete_events=result.summary.incomplete_events,
        ),
        items=[
            ScreenPlaybackLogItemResponse(
                event_id=item.event.event_id,
                playlist_id=item.event.playlist_id,
                playlist_name=item.playlist_name,
                playlist_item_id=item.event.playlist_item_id,
                playlist_version=item.event.playlist_version,
                media_asset_id=item.event.media_asset_id,
                media_name=item.media.name if item.media is not None else None,
                media_type=item.media.media_type if item.media is not None else None,
                media_url=item.media_url,
                media_checksum_at_play=item.event.media_checksum,
                current_media_checksum=item.media.checksum if item.media is not None else None,
                integrity_status=item.integrity_status,
                played_at=item.event.played_at,
                played_complete_at=item.event.played_complete_at,
                duration_seconds=item.duration_seconds,
                completion_status=item.completion_status,
                received_at=item.received_at,
            )
            for item in result.items
        ],
        total_pages=result.total_pages,
        total_items=result.total_items,
        has_next=result.has_next,
        has_prev=result.has_prev,
        limit=result.limit,
        page=result.page,
    )


@router.post(
    "/credential/verify",
    response_model=ScreenCredentialVerificationResponse,
    status_code=status.HTTP_200_OK,
)
async def verify_screen_credential(
    use_case: VerifyScreenCredential,
    credential: ScreenDeviceCredential,
) -> ScreenCredentialVerificationResponse:
    """Check whether the TV's stored device credential is still active."""
    await use_case(credential=credential)
    return ScreenCredentialVerificationResponse(valid=True)


@router.post(
    "/sync-check",
    response_model=ScreenSyncCheckResponse,
    status_code=status.HTTP_200_OK,
)
async def check_screen_sync(
    use_case: CheckScreenSync,
    credential: ScreenDeviceCredential,
) -> ScreenSyncCheckResponse:
    """Record a TV heartbeat and report whether it needs to fetch updates."""
    result = await use_case(credential=credential)
    return ScreenSyncCheckResponse(
        need_sync=result.need_sync,
        desired_revision=result.desired_revision,
    )


@router.get(
    "/assigned-playlist",
    response_model=AssignedScreenPlaylistResponse,
    status_code=status.HTTP_200_OK,
)
async def get_assigned_playlist(
    use_case: GetAssignedPlaylist,
    credential: ScreenDeviceCredential,
) -> AssignedScreenPlaylistResponse:
    """Return the authenticated TV's assigned playlist and media metadata."""
    result = await use_case(credential=credential)
    return AssignedScreenPlaylistResponse.model_validate(result, from_attributes=True)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout_screen(
    use_case: LogoutScreen,
    authorization: ProtectedScreenAdminSessionDependency,
    command_dispatcher: ScreenCommandDispatcherDependency,
) -> Response:
    """Revoke the TV credential after protected-session authorization."""
    await use_case(authorization)
    await command_dispatcher.disconnect(authorization.screen.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/admin-session",
    response_model=CreateScreenAdminSessionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_screen_admin_session(
    current_user: CurrentUser,
    use_case: CreateScreenAdminSession,
) -> CreateScreenAdminSessionResponse:
    """Generate a one-time PIN for the current user's screens."""
    result = await use_case(CreateScreenAdminSessionCommand(user_id=current_user.id))
    return CreateScreenAdminSessionResponse(
        session_id=result.session_id,
        pin=result.pin,
        expires_at=result.expires_at,
    )


@router.post(
    "/admin-session/verify",
    response_model=VerifyScreenAdminSessionResponse,
    status_code=status.HTTP_200_OK,
)
async def verify_screen_admin_session(
    body: VerifyScreenAdminSessionRequest,
    use_case: VerifyScreenAdminSession,
    credential: ScreenDeviceCredential,
) -> VerifyScreenAdminSessionResponse:
    """Verify a dashboard PIN and issue a temporary TV settings token."""
    result = await use_case(
        credential=credential,
        command=VerifyScreenAdminSessionCommand(pin=body.pin),
    )
    return VerifyScreenAdminSessionResponse(
        session_id=result.session_id,
        session_token=result.session_token,
        expires_at=result.expires_at,
    )


@router.post(
    "/admin-session/revoke",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def revoke_screen_admin_session(
    use_case: RevokeScreenAdminSession,
    authorization: ProtectedScreenAdminSessionDependency,
) -> Response:
    """Revoke this TV's temporary settings access."""
    await use_case(authorization)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/sync-acknowledgments",
    status_code=status.HTTP_202_ACCEPTED,
)
async def acknowledge_screen_sync(
    body: ScreenSyncAcknowledgmentRequest,
    use_case: AcknowledgeScreenSync,
    credential: ScreenDeviceCredential,
) -> Response:
    """Persist the revision the TV reports as successfully applied."""
    await use_case(
        credential=credential,
        command=AcknowledgeScreenSyncCommand(applied_revision=body.applied_revision),
    )
    return Response(status_code=status.HTTP_202_ACCEPTED)


@router.post(
    "/playback-events",
    response_model=ReportScreenPlaybackEventsResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def report_screen_playback_events(
    body: ReportScreenPlaybackEventsRequest,
    use_case: ReportScreenPlaybackEvents,
    credential: ScreenDeviceCredential,
) -> ReportScreenPlaybackEventsResponse:
    """Store completed ad playback events reported by this screen."""
    print(*[event.played_at for event in body.events])
    result = await use_case(
        credential=credential,
        command=ReportScreenPlaybackEventsCommand(
            events=[
                PlaybackEventData(
                    event_id=event.event_id,
                    playlist_id=event.playlist_id,
                    playlist_item_id=event.playlist_item_id,
                    media_asset_id=event.media_asset_id,
                    playlist_version=event.playlist_version,
                    media_checksum=event.media_checksum,
                    played_at=event.played_at,
                    played_complete_at=event.played_complete_at,
                )
                for event in body.events
            ]
        ),
    )
    return ReportScreenPlaybackEventsResponse(
        stored_count=result.stored_count,
        duplicate_count=result.duplicate_count,
    )


@router.get(
    "",
    response_model=PaginationResponse[ScreenListItemResponse],
    status_code=status.HTTP_200_OK,
)
async def list_screens(
    current_user: CurrentUser,
    use_case: ListScreens,
    filter_by_name: str | None = Query(default=None, max_length=255),
    filter_by_status: str | None = Query(
        default=None, pattern=r"(?i)^(active|inactive|sync_error)$"
    ),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
) -> PaginationResponse[ScreenListItemResponse]:
    result = await use_case(
        user_id=current_user.id,
        filter_by_name=filter_by_name,
        filter_by_status=filter_by_status,
        page=page,
        limit=limit,
    )
    return PaginationResponse[ScreenListItemResponse](
        items=[
            ScreenListItemResponse(
                id=item.screen.id,
                screen_code=item.screen.screen_code,
                name=item.screen.name,
                location=item.screen.location,
                status=item.screen.status,
                updated_at=item.screen.updated_at,
                device_model=item.screen.device_model,
                app_version=item.screen.app_version,
                last_seen_at=item.screen.last_seen_at,
                last_successful_sync_at=item.screen.last_successful_sync_at,
                realtime_status=item.screen.connection_status,
                assigned_playlist=(
                    ScreenListPlaylistResponse(
                        id=item.assigned_playlist.id,
                        name=item.assigned_playlist.name,
                        version=item.assigned_playlist.version,
                    )
                    if item.assigned_playlist is not None
                    else None
                ),
                sync_state=(
                    ScreenListSyncStateResponse(
                        desired_revision=item.sync_state.desired_revision,
                        applied_revision=item.sync_state.applied_revision,
                        display_status=item.sync_display_status or SyncDisplayStatus.SYNC_REQUIRED,
                        sync_status=item.sync_state.sync_status,
                        last_successful_sync_at=item.sync_state.last_successful_sync_at,
                        last_error=item.sync_state.last_error,
                    )
                    if item.sync_state is not None
                    else None
                ),
            )
            for item in result.items
        ],
        total_pages=result.total_pages,
        total_items=result.total_items,
        has_next=result.has_next,
        has_prev=result.has_prev,
        limit=result.limit,
        page=result.page,
    )


@router.get(
    "/reconnect-options",
    response_model=PaginationResponse[ScreenReconnectOptionResponse],
    status_code=status.HTTP_200_OK,
)
async def list_reconnect_screen_options(
    current_user: CurrentUser,
    use_case: ListReconnectScreenOptions,
    filter_by_name: str | None = Query(default=None, max_length=255),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
) -> PaginationResponse[ScreenReconnectOptionResponse]:
    result = await use_case(
        user_id=current_user.id,
        filter_by_name=filter_by_name,
        page=page,
        limit=limit,
    )
    return PaginationResponse[ScreenReconnectOptionResponse](
        items=[
            ScreenReconnectOptionResponse(
                id=screen.id,
                screen_code=screen.screen_code,
                name=screen.name,
                location=screen.location,
                status=screen.status,
            )
            for screen in result.items
        ],
        total_pages=result.total_pages,
        total_items=result.total_items,
        has_next=result.has_next,
        has_prev=result.has_prev,
        limit=result.limit,
        page=result.page,
    )


@router.get("/{screen_id}", response_model=ScreenResponse, status_code=status.HTTP_200_OK)
async def get_screen(
    screen_id: UUID,
    current_user: CurrentUser,
    use_case: GetScreen,
) -> ScreenResponse:
    result = await use_case(screen_id=screen_id, user_id=current_user.id)
    credential = result.credential
    playback = result.latest_playback
    return ScreenResponse(
        id=result.screen.id,
        screen_code=result.screen.screen_code,
        name=result.screen.name,
        location=result.screen.location,
        status=result.screen.status,
        updated_at=result.screen.updated_at,
        created_at=result.screen.created_at,
        device_model=result.screen.device_model,
        app_version=result.screen.app_version,
        connection=ScreenConnectionResponse(
            status=result.screen.status,
            last_seen_at=result.screen.last_seen_at,
            realtime_status=result.screen.connection_status,
        ),
        assigned_playlist=(
            PlaylistResponse.from_entity(result.assigned_playlist)
            if result.assigned_playlist is not None
            else None
        ),
        sync_state=(
            ScreenDetailSyncStateResponse(
                desired_revision=result.sync_state.desired_revision,
                applied_revision=result.sync_state.applied_revision,
                display_status=result.sync_display_status or SyncDisplayStatus.SYNC_REQUIRED,
                sync_status=result.sync_state.sync_status,
                last_sync_started_at=result.sync_state.last_sync_started_at,
                last_successful_sync_at=result.sync_state.last_successful_sync_at,
                last_error=result.sync_state.last_error,
            )
            if result.sync_state is not None
            else None
        ),
        credential=ScreenCredentialStatusResponse(
            status=(
                "NEVER_ISSUED"
                if credential is None
                else "REVOKED"
                if credential.revoked_at is not None
                else "ACTIVE"
            ),
            created_at=credential.created_at if credential is not None else None,
            last_used_at=credential.last_used_at if credential is not None else None,
            revoked_at=credential.revoked_at if credential is not None else None,
        ),
        latest_playback=(
            ScreenLatestPlaybackResponse(
                event_id=playback.event.event_id,
                playlist_id=playback.event.playlist_id,
                playlist_item_id=playback.event.playlist_item_id,
                media_asset_id=playback.event.media_asset_id,
                playlist_version=playback.event.playlist_version,
                media_checksum=playback.event.media_checksum,
                played_at=playback.event.played_at,
                played_complete_at=playback.event.played_complete_at,
                completion_status=(
                    "COMPLETED" if playback.event.played_complete_at is not None else "INCOMPLETE"
                ),
                media=(
                    ScreenLatestPlaybackMediaResponse(
                        id=playback.media.id,
                        name=playback.media.name,
                        media_type=playback.media.media_type,
                        mime_type=playback.media.mime_type,
                        checksum=playback.media.checksum,
                        media_url=playback.media_url,
                    )
                    if playback.media is not None and playback.media_url is not None
                    else None
                ),
            )
            if playback is not None
            else None
        ),
    )


@router.put(
    "/{screen_id}/playlist",
    response_model=ScreenPlaylistAssignmentResponse,
    status_code=status.HTTP_200_OK,
)
async def assign_playlist(
    screen_id: UUID,
    body: AssignPlaylistRequest,
    current_user: CurrentUser,
    use_case: AssignPlaylist,
) -> ScreenPlaylistAssignmentResponse:
    assignment = await use_case(
        screen_id=screen_id,
        playlist_id=body.playlist_id,
        user_id=current_user.id,
    )
    return ScreenPlaylistAssignmentResponse(
        id=assignment.id,
        screen_id=assignment.screen_id,
        playlist_id=assignment.playlist_id,
        assigned_at=assignment.assigned_at,
    )


@router.delete(
    "/{screen_id}/playlist",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def unassign_playlist(
    screen_id: UUID,
    current_user: CurrentUser,
    use_case: UnassignPlaylist,
) -> Response:
    await use_case(screen_id=screen_id, user_id=current_user.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.patch("/{screen_id}", response_model=UpdateScreenResponse, status_code=status.HTTP_200_OK)
async def update_screen(
    screen_id: UUID,
    body: UpdateScreenRequest,
    current_user: CurrentUser,
    use_case: UpdateScreen,
) -> UpdateScreenResponse:
    screen = await use_case(
        screen_id=screen_id,
        user_id=current_user.id,
        name=body.name,
        location=body.location,
        update_location="location" in body.model_fields_set,
        screen_code=body.screen_code,
    )
    return UpdateScreenResponse(
        id=screen.id,
        screen_code=screen.screen_code,
        name=screen.name,
        location=screen.location,
        status=screen.status,
        updated_at=screen.updated_at,
    )


@router.post(
    "/{screen_id}/disconnect",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def disconnect_screen(
    screen_id: UUID,
    current_user: CurrentUser,
    use_case: SendScreenAction,
) -> Response:
    await use_case(
        SendScreenActionCommand(
            screen_id=screen_id,
            user_id=current_user.id,
            action=ScreenRemoteAction.LOGOUT,
        )
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{screen_id}/actions",
    response_model=SendScreenActionResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def send_screen_action(
    screen_id: UUID,
    body: SendScreenActionRequest,
    current_user: CurrentUser,
    use_case: SendScreenAction,
) -> SendScreenActionResponse:
    result = await use_case(
        SendScreenActionCommand(
            screen_id=screen_id,
            user_id=current_user.id,
            action=body.action,
        )
    )
    return SendScreenActionResponse(
        screen_id=result.screen_id,
        action=result.action,
        command_id=result.command_id,
        delivered=result.command_id is not None,
    )


@router.delete(
    "/{screen_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_screen(
    screen_id: UUID,
    current_user: CurrentUser,
    use_case: DeleteScreen,
    send_action: SendScreenAction,
) -> Response:
    await send_action(
        SendScreenActionCommand(
            screen_id=screen_id,
            user_id=current_user.id,
            action=ScreenRemoteAction.LOGOUT,
        )
    )
    await use_case(screen_id=screen_id, user_id=current_user.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
