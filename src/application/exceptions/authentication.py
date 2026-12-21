"""Authentication application exceptions."""

from application.common.exceptions import AppError


class AuthenticationRequiredError(AppError):
    """Raised when request authentication is missing or invalid."""

    def __init__(self) -> None:
        super().__init__(
            "Valid authentication is required.",
            code="AUTHENTICATION_REQUIRED",
            status_code=401,
        )


class InvalidAccessTokenError(AppError):
    """Raised when the OAuth provider rejects a bearer access token."""

    def __init__(self) -> None:
        super().__init__(
            "Access token is invalid or expired.",
            code="INVALID_ACCESS_TOKEN",
            status_code=401,
        )


class UserAccessDeniedError(AppError):
    """Raised when a valid access token belongs to an unauthorized app user."""

    def __init__(self) -> None:
        super().__init__(
            "This user is not allowed to access the application.",
            code="USER_ACCESS_DENIED",
            status_code=403,
        )


class InvalidRefreshTokenError(AppError):
    """Raised for an unknown, rotated, expired, or revoked refresh token."""

    def __init__(self) -> None:
        super().__init__(
            "Refresh token is invalid or expired.",
            code="INVALID_REFRESH_TOKEN",
            status_code=401,
        )


class InvalidScreenCredentialError(AppError):
    """Raised when a TV device credential is missing, invalid, or revoked."""

    def __init__(self) -> None:
        super().__init__(
            "Valid screen authentication is required.",
            code="INVALID_SCREEN_CREDENTIAL",
            status_code=401,
        )
