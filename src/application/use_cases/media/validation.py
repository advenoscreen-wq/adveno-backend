"""Validation helpers for files already uploaded to object storage."""

from application.exceptions.media import InvalidMediaFileError
from domain.value_object import MediaType
from ports.services.storage_service import StoredObjectInfo

IMAGE_MIME_TYPES = {"image/png", "image/jpeg", "image/webp"}
VIDEO_MIME_TYPES = {"video/mp4", "video/webm"}
MAX_IMAGE_BYTES = 50 * 1024 * 1024
MAX_VIDEO_BYTES = 500 * 1024 * 1024


def max_size_for_type(media_type: MediaType) -> int:
    return MAX_IMAGE_BYTES if media_type is MediaType.IMAGE else MAX_VIDEO_BYTES


def validate_stored_media(
    *,
    media_type: MediaType,
    mime_type: str,
    object_info: StoredObjectInfo,
    width: int | None,
    height: int | None,
    duration_seconds: int | None,
) -> tuple[str, int, int | None, int | None, int | None]:
    allowed_types = IMAGE_MIME_TYPES if media_type is MediaType.IMAGE else VIDEO_MIME_TYPES
    maximum_size = max_size_for_type(media_type)
    if (
        object_info.size <= 0
        or object_info.size > maximum_size
        or object_info.mime_type not in allowed_types
        or mime_type.lower() != object_info.mime_type
    ):
        raise InvalidMediaFileError()

    if media_type is MediaType.IMAGE:
        if object_info.width is None or object_info.height is None:
            raise InvalidMediaFileError()
        if (width is not None and width != object_info.width) or (
            height is not None and height != object_info.height
        ):
            raise InvalidMediaFileError()
        return (
            object_info.mime_type,
            object_info.size,
            object_info.width,
            object_info.height,
            None,
        )

    actual_duration = object_info.duration_seconds
    if (
        duration_seconds is None
        or duration_seconds <= 0
        or actual_duration is None
        or actual_duration <= 0
        or abs(duration_seconds - actual_duration) > 1
    ):
        raise InvalidMediaFileError()
    return object_info.mime_type, object_info.size, width, height, actual_duration
