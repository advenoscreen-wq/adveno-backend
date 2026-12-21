"""Storage service application errors."""

from application.common.exceptions import AppError


class StorageServiceError(AppError):
    """Raised when the configured object storage provider fails."""

    def __init__(self) -> None:
        super().__init__(
            "Object storage request failed.",
            code="STORAGE_SERVICE_ERROR",
            status_code=502,
        )


class UploadedObjectNotFoundError(AppError):
    """Raised when media registration references an object not in storage."""

    def __init__(self) -> None:
        super().__init__(
            "The uploaded media object was not found in storage.",
            code="UPLOADED_MEDIA_NOT_FOUND",
            status_code=422,
        )
