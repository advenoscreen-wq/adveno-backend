"""Application errors for playlist operations."""

from application.common.exceptions import AppError


class InvalidPlaylistRequestError(AppError):
    def __init__(self) -> None:
        super().__init__(
            "The playlist details or item ordering are invalid.",
            code="INVALID_PLAYLIST_REQUEST",
            status_code=422,
        )


class PlaylistNotFoundError(AppError):
    def __init__(self) -> None:
        super().__init__(
            "The requested playlist was not found for this user.",
            code="PLAYLIST_NOT_FOUND",
            status_code=404,
        )


class InvalidPlaylistScreenIdsError(AppError):
    def __init__(self) -> None:
        super().__init__(
            "One or more selected screens were not found for this user.",
            code="INVALID_SCREEN_IDS",
            status_code=422,
        )


class ScreenAssignmentConflictError(AppError):
    def __init__(self) -> None:
        super().__init__(
            "The screen assignments changed concurrently. Retry the request.",
            code="SCREEN_ASSIGNMENT_CONFLICT",
            status_code=409,
        )
