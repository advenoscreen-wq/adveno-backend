from enum import StrEnum


class ScreenStatus(StrEnum):
    """Persisted connection lifecycle state for a screen device."""

    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"
