"""Playlist management routes for authenticated users."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Query, Response, status

from application.use_cases.playlists.commands import (
    AssignPlaylistScreensCommand,
    CreatePlaylistCommand,
    CreatePlaylistItemCommand,
    UpdatePlaylistCommand,
)
from drivers.routers.dependencies import CurrentUser
from drivers.routers.playlists.dependencies import (
    AssignPlaylistScreens,
    CreatePlaylist,
    DeletePlaylist,
    GetPlaylist,
    ListPlaylists,
    UpdatePlaylist,
)
from drivers.schemas.common import PaginationResponse
from drivers.schemas.playlists import (
    AssignPlaylistScreensRequest,
    AssignPlaylistScreensResponse,
    CreatePlaylistRequest,
    PlaylistDetailsResponse,
    PlaylistListItemResponse,
    PlaylistResponse,
    UpdatePlaylistRequest,
)

router = APIRouter(prefix="/playlists", tags=["playlists"])


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=PlaylistResponse,
)
async def create_playlist(
    body: CreatePlaylistRequest,
    current_user: CurrentUser,
    use_case: CreatePlaylist,
) -> PlaylistResponse:
    playlist = await use_case(
        CreatePlaylistCommand(
            user_id=current_user.id,
            name=body.name,
            description=body.description,
            items=[
                CreatePlaylistItemCommand(
                    media_asset_id=item.media_asset_id,
                    position=item.position,
                    duration_seconds=item.duration_seconds,
                )
                for item in body.items
            ],
        )
    )
    return PlaylistResponse.from_entity(playlist)


@router.get(
    "/{playlist_id}",
    status_code=status.HTTP_200_OK,
    response_model=PlaylistDetailsResponse,
)
async def get_playlist(
    playlist_id: UUID,
    current_user: CurrentUser,
    use_case: GetPlaylist,
) -> PlaylistDetailsResponse:
    result = await use_case(playlist_id=playlist_id, user_id=current_user.id)
    return PlaylistDetailsResponse.from_result(result)


@router.get(
    "",
    status_code=status.HTTP_200_OK,
    response_model=PaginationResponse[PlaylistListItemResponse],
)
async def list_playlists(
    current_user: CurrentUser,
    use_case: ListPlaylists,
    filter_by_title: str | None = Query(default=None, max_length=255),
    assigned: bool | None = Query(default=None),
    sort: Literal["recent", "oldest", "name_asc"] = Query(default="recent"),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
) -> PaginationResponse[PlaylistListItemResponse]:
    result = await use_case(
        user_id=current_user.id,
        filter_by_title=filter_by_title,
        assigned=assigned,
        sort=sort,
        page=page,
        limit=limit,
    )
    playlist_responses = [PlaylistListItemResponse.from_result(item) for item in result.items]
    return PaginationResponse[PlaylistListItemResponse](
        items=playlist_responses,
        total_pages=result.total_pages,
        total_items=result.total_items,
        has_next=result.has_next,
        has_prev=result.has_prev,
        limit=result.limit,
        page=result.page,
    )


@router.put(
    "/{playlist_id}/screens",
    status_code=status.HTTP_200_OK,
    response_model=AssignPlaylistScreensResponse,
)
async def assign_playlist_screens(
    playlist_id: UUID,
    body: AssignPlaylistScreensRequest,
    current_user: CurrentUser,
    use_case: AssignPlaylistScreens,
) -> AssignPlaylistScreensResponse:
    result = await use_case(
        AssignPlaylistScreensCommand(
            playlist_id=playlist_id,
            user_id=current_user.id,
            screen_ids=body.screen_ids,
        )
    )
    return AssignPlaylistScreensResponse.from_result(result)


@router.put(
    "/{playlist_id}",
    status_code=status.HTTP_200_OK,
    response_model=PlaylistResponse,
)
async def update_playlist(
    playlist_id: UUID,
    body: UpdatePlaylistRequest,
    current_user: CurrentUser,
    use_case: UpdatePlaylist,
) -> PlaylistResponse:
    playlist = await use_case(
        UpdatePlaylistCommand(
            playlist_id=playlist_id,
            user_id=current_user.id,
            name=body.name,
            description=body.description,
            items=[
                CreatePlaylistItemCommand(
                    media_asset_id=item.media_asset_id,
                    position=item.position,
                    duration_seconds=item.duration_seconds,
                )
                for item in body.items
            ],
        )
    )
    return PlaylistResponse.from_entity(playlist)


@router.delete(
    "/{playlist_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_playlist(
    playlist_id: UUID,
    current_user: CurrentUser,
    use_case: DeletePlaylist,
) -> Response:
    await use_case(playlist_id=playlist_id, user_id=current_user.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
