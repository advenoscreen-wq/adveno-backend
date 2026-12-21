"""Application exception foundation."""


class AppError(Exception):
    """Base class for expected application failures exposed through the API."""

    def __init__(self, message: str, code: str, status_code: int = 400) -> None:
        self.message = message
        self.code = code
        self.status_code = status_code
        super().__init__(message)


ApplicationError = AppError
