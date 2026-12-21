"""Application errors for screen management operations."""

from application.common.exceptions import AppError


class ScreenNotFoundError(AppError):
    def __init__(self) -> None:
        super().__init__(
            "The requested screen was not found for this user.",
            code="SCREEN_NOT_FOUND",
            status_code=404,
        )


class ScreenNotConnectedError(AppError):
    def __init__(self) -> None:
        super().__init__(
            "The screen does not have an active connection.",
            code="SCREEN_NOT_CONNECTED",
            status_code=409,
        )


class InvalidScreenPlaybackFilterError(AppError):
    def __init__(self) -> None:
        super().__init__(
            "The playback log date range is invalid.",
            code="INVALID_PLAYBACK_LOG_FILTER",
            status_code=422,
        )


class ScreenDeviceNotFoundError(AppError):
    """Raised when an authenticated device credential has no screen record."""

    def __init__(self) -> None:
        super().__init__(
            "The screen registered to this device was not found.",
            code="SCREEN_NOT_FOUND",
            status_code=404,
        )


class ScreenDisconnectedError(AppError):
    """Raised when the screen has been disconnected or deactivated."""

    def __init__(self) -> None:
        super().__init__(
            "This screen has been disconnected. Pair it again to continue.",
            code="SCREEN_DISCONNECTED",
            status_code=401,
        )


class InvalidScreenUpdateError(AppError):
    def __init__(self) -> None:
        super().__init__(
            "The screen name, location, or code is invalid.",
            code="INVALID_SCREEN_UPDATE",
            status_code=422,
        )


class ScreenSyncStateNotFoundError(AppError):
    def __init__(self) -> None:
        super().__init__(
            "Synchronization state was not found for this screen.",
            code="SCREEN_SYNC_STATE_NOT_FOUND",
            status_code=404,
        )


class SyncRevisionConflictError(AppError):
    def __init__(self) -> None:
        super().__init__(
            "Applied revision cannot be greater than the screen's desired revision.",
            code="SYNC_REVISION_CONFLICT",
            status_code=409,
        )


class ExpiredScreenAdminSessionError(AppError):
    def __init__(self) -> None:
        super().__init__(
            "The protected session expired or was revoked. Enter the PIN again.",
            code="EXPIRED_SESSION",
            status_code=401,
        )


class InvalidScreenAdminPinError(AppError):
    def __init__(self) -> None:
        super().__init__(
            "The admin PIN is invalid.",
            code="INVALID_ADMIN_PIN",
            status_code=401,
        )


class ScreenAdminPinRateLimitError(AppError):
    def __init__(self) -> None:
        super().__init__(
            "Too many PIN attempts. Wait before trying again.",
            code="ADMIN_PIN_RATE_LIMITED",
            status_code=429,
        )
