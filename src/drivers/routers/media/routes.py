"""Media upload routes."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Query, status

from application.use_cases.media.commands import (
    CreateMediaAssetCommand,
    DeleteMediaAssetCommand,
    RequestMediaReplacementUploadUrlCommand,
    RequestMediaUploadUrlCommand,
    UpdateMediaAndSyncCommand,
)
from domain.value_object import MediaType
from drivers.routers.dependencies import (
    AuthenticatedAccessToken,
    CurrentUser,
)
from drivers.routers.media.dependencies import (
    CreateMediaAsset,
    DeleteMediaAsset,
    GenerateMediaThumbnail,
    GetMediaAsset,
    ListMediaAssets,
    RequestMediaReplacementUploadUrl,
    RequestMediaUploadUrl,
    UpdateMediaAndSync,
)
from drivers.schemas.common import PaginationResponse
from drivers.schemas.media import (
    CreateMediaAssetRequest,
    DeleteMediaResponse,
    MediaAssetDetailsResponse,
    MediaAssetResponse,
    RequestMediaUploadUrlRequest,
    RequestMediaUploadUrlResponse,
    UpdateMediaAndSyncRequest,
    UpdateMediaAndSyncResponse,
)

router = APIRouter(prefix="/media", tags=["media"])


@router.get(
    "",
    status_code=status.HTTP_200_OK,
    response_model=PaginationResponse[MediaAssetResponse],
)
async def list_media_assets(
    current_user: CurrentUser,
    use_case: ListMediaAssets,
    filter_by_name: str | None = Query(default=None, max_length=255),
    media_type: MediaType | None = Query(default=None),  # noqa: B008
    in_use: bool | None = Query(default=None),
    sort: Literal["recent", "oldest", "name_asc", "size_desc"] = Query(default="recent"),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
) -> PaginationResponse[MediaAssetResponse]:
    result = await use_case(
        user_id=current_user.id,
        filter_by_name=filter_by_name,
        media_type=media_type.value if media_type else None,
        in_use=in_use,
        sort=sort,
        page=page,
        limit=limit,
    )
    media_responses: list[MediaAssetResponse] = [
        MediaAssetResponse.model_validate(item, from_attributes=True) for item in result.items
    ]
    return PaginationResponse[MediaAssetResponse](
        items=media_responses,
        total_pages=result.total_pages,
        total_items=result.total_items,
        has_next=result.has_next,
        has_prev=result.has_prev,
        limit=result.limit,
        page=result.page,
    )


@router.post(
    "/upload-url",
    status_code=status.HTTP_200_OK,
    response_model=RequestMediaUploadUrlResponse,
)
async def request_media_upload_url(
    body: RequestMediaUploadUrlRequest,
    current_user: CurrentUser,
    access_token: AuthenticatedAccessToken,
    use_case: RequestMediaUploadUrl,
) -> RequestMediaUploadUrlResponse:
    result = await use_case(
        RequestMediaUploadUrlCommand(
            user_id=current_user.id,
            file_name=body.file_name,
            access_token=access_token,
        )
    )
    return RequestMediaUploadUrlResponse(
        signed_url=result.signed_url,
        storage_path=result.storage_path,
    )


@router.post(
    "/{media_id}/upload-url",
    status_code=status.HTTP_200_OK,
    response_model=RequestMediaUploadUrlResponse,
)
async def request_media_replacement_upload_url(
    media_id: UUID,
    current_user: CurrentUser,
    access_token: AuthenticatedAccessToken,
    use_case: RequestMediaReplacementUploadUrl,
) -> RequestMediaUploadUrlResponse:
    result = await use_case(
        RequestMediaReplacementUploadUrlCommand(
            media_id=media_id,
            user_id=current_user.id,
            access_token=access_token,
        )
    )
    return RequestMediaUploadUrlResponse(
        signed_url=result.signed_url,
        storage_path=result.storage_path,
    )


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=MediaAssetResponse,
)
async def create_media_asset(
    body: CreateMediaAssetRequest,
    current_user: CurrentUser,
    access_token: AuthenticatedAccessToken,
    use_case: CreateMediaAsset,
    thumbnail_task: GenerateMediaThumbnail,
    background_tasks: BackgroundTasks,
) -> MediaAssetResponse:
    result = await use_case(
        CreateMediaAssetCommand(
            user_id=current_user.id,
            name=body.name,
            media_type=body.media_type,
            mime_type=body.mime_type,
            storage_path=body.storage_path,
            file_size=body.file_size,
            width=body.width,
            height=body.height,
            duration_seconds=body.duration_seconds,
        )
    )
    if result.media.media_type is MediaType.VIDEO:
        background_tasks.add_task(
            thumbnail_task, result.media.id, result.media.checksum, access_token
        )
    return MediaAssetResponse.from_result(result)


@router.get(
    "/{media_id}",
    status_code=status.HTTP_200_OK,
    response_model=MediaAssetDetailsResponse,
)
async def get_media_asset(
    media_id: UUID,
    current_user: CurrentUser,
    use_case: GetMediaAsset,
) -> MediaAssetDetailsResponse:
    result = await use_case(media_id=media_id, user_id=current_user.id)
    return MediaAssetDetailsResponse.from_result(result)


@router.put(
    "/{media_id}",
    status_code=status.HTTP_200_OK,
    response_model=UpdateMediaAndSyncResponse,
)
async def update_media_and_sync(
    media_id: UUID,
    body: UpdateMediaAndSyncRequest,
    current_user: CurrentUser,
    access_token: AuthenticatedAccessToken,
    use_case: UpdateMediaAndSync,
    thumbnail_task: GenerateMediaThumbnail,
    background_tasks: BackgroundTasks,
) -> UpdateMediaAndSyncResponse:
    result = await use_case(
        UpdateMediaAndSyncCommand(
            media_id=media_id,
            user_id=current_user.id,
            is_replaced=body.is_replaced,
            name=body.name,
            media_type=body.media_type,
            mime_type=body.mime_type,
            storage_path=body.storage_path,
            file_size=body.file_size,
            width=body.width,
            height=body.height,
            duration_seconds=body.duration_seconds,
        )
    )
    if body.is_replaced and body.media_type is MediaType.VIDEO:
        background_tasks.add_task(
            thumbnail_task, result.media.id, result.media.checksum, access_token
        )
    return UpdateMediaAndSyncResponse.from_result(result)


@router.delete(
    "/{media_id}",
    status_code=status.HTTP_200_OK,
    response_model=DeleteMediaResponse,
)
async def delete_media_asset(
    media_id: UUID,
    current_user: CurrentUser,
    access_token: AuthenticatedAccessToken,
    use_case: DeleteMediaAsset,
    force: bool = Query(default=False),
) -> DeleteMediaResponse:
    result = await use_case(
        DeleteMediaAssetCommand(
            media_id=media_id,
            user_id=current_user.id,
            access_token=access_token,
            force=force,
        )
    )
    return DeleteMediaResponse(
        id=result.media_id,
        deleted=True,
        affected_playlist_count=result.affected_playlist_count,
        affected_screen_count=result.affected_screen_count,
    )
