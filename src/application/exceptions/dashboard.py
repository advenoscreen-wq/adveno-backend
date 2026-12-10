"""Dashboard request validation errors."""

from application.common.exceptions import AppError


class InvalidDashboardDateRangeError(AppError):
    def __init__(self, message: str = "The playback activity date range is invalid.") -> None:
        super().__init__(message, code="INVALID_DASHBOARD_DATE_RANGE", status_code=422)
