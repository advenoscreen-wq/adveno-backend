from __future__ import annotations

import secrets
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID, uuid4

from domain.entities.common import utc_now, validate_timestamp
from domain.exceptions import DomainError, InvalidStateTransition
from domain.value_object import ScreenConnectionStatus, ScreenStatus

_SCREEN_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def screen_code_prefix(source_text: str) -> str:
    """Return the first three normalized letters for a readable screen code."""
    ascii_text = unicodedata.normalize("NFKD", source_text).encode("ascii", "ignore").decode()
    letters = "".join(character for character in ascii_text if character.isalpha()).upper()
    return letters[:3] if len(letters) >= 3 else "SCR"


def generate_screen_code() -> str:
    """Generate a readable uppercase screen code with grouped characters."""
    code = "".join(secrets.choice(_SCREEN_CODE_ALPHABET) for _ in range(16))
    groups = (code[index : index + 4] for index in range(0, len(code), 4))
    return "SCR-" + "-".join(groups)


@dataclass
class Screen:
    """Registered Adveno TV screen."""

    user_id: UUID
    id: UUID = field(default_factory=uuid4)
    screen_code: str = field(default_factory=generate_screen_code)
    name: str = ""
    device_model: str | None = None
    app_version: str | None = None
    location: str | None = None
    status: ScreenStatus = ScreenStatus.ACTIVE
    connection_status: ScreenConnectionStatus = ScreenConnectionStatus.DISCONNECTED
    connection_id: UUID | None = None
    last_seen_at: datetime | None = None
    last_successful_sync_at: datetime | None = None
    created_at: datetime = field(default_factory=utc_now)
    updated_at: datetime = field(default_factory=utc_now)

    def __post_init__(self) -> None:
        if not self.screen_code.strip():
            raise DomainError("screen_code is required")
        if not self.name.strip():
            raise DomainError("screen name is required")
        if self.location is not None and len(self.location) > 255:
            raise DomainError("screen location must be at most 255 characters")
        for timestamp in (
            self.last_seen_at,
            self.last_successful_sync_at,
            self.created_at,
            self.updated_at,
        ):
            if timestamp is not None:
                validate_timestamp(timestamp)

    @property
    def is_active(self) -> bool:
        """Return whether the screen is administratively active."""
        return self.status is ScreenStatus.ACTIVE

    def activate(self) -> None:
        self.status = ScreenStatus.ACTIVE
        self.updated_at = utc_now()

    def deactivate(self) -> None:
        self.status = ScreenStatus.INACTIVE
        self.connection_status = ScreenConnectionStatus.DISCONNECTED
        self.connection_id = None
        self.updated_at = utc_now()

    def rename(self, name: str) -> None:
        if not name.strip():
            raise DomainError("screen name is required")
        self.name = name.strip()
        self.updated_at = utc_now()

    def update_details(
        self,
        *,
        name: str | None = None,
        location: str | None = None,
        update_location: bool = False,
        screen_code: str | None = None,
    ) -> None:
        if name is not None:
            normalized_name = name.strip()
            if not normalized_name:
                raise DomainError("screen name is required")
            self.name = normalized_name
        if update_location:
            normalized_location = location.strip() if location is not None else None
            if normalized_location is not None and len(normalized_location) > 255:
                raise DomainError("screen location must be at most 255 characters")
            self.location = normalized_location or None
        if screen_code is not None:
            normalized_code = screen_code.strip().upper()
            if not _valid_screen_code(normalized_code):
                raise DomainError("screen code must use the format ABC-001")
            self.screen_code = normalized_code
        self.updated_at = utc_now()

    def record_heartbeat(
        self,
        *,
        at: datetime | None = None,
        device_model: str | None = None,
        app_version: str | None = None,
    ) -> None:
        if not self.is_active:
            raise InvalidStateTransition("an inactive screen cannot record a heartbeat")
        heartbeat_at = at or utc_now()
        validate_timestamp(heartbeat_at)
        self.last_seen_at = heartbeat_at
        self.update_device_info(device_model=device_model, app_version=app_version)

    def record_successful_sync(self, *, at: datetime | None = None) -> None:
        if not self.is_active:
            raise InvalidStateTransition("an inactive screen cannot complete synchronization")
        sync_at = at or utc_now()
        validate_timestamp(sync_at)
        self.last_successful_sync_at = sync_at
        self.updated_at = sync_at

    def mark_connection_open(self, connection_id: UUID, *, at: datetime | None = None) -> None:
        connected_at = at or utc_now()
        validate_timestamp(connected_at)
        self.connection_status = ScreenConnectionStatus.CONNECTED
        self.connection_id = connection_id
        self.last_seen_at = connected_at
        self.updated_at = connected_at

    def mark_connection_closed(self, connection_id: UUID, *, at: datetime | None = None) -> bool:
        if self.connection_id != connection_id:
            return False
        disconnected_at = at or utc_now()
        validate_timestamp(disconnected_at)
        self.connection_status = ScreenConnectionStatus.DISCONNECTED
        self.connection_id = None
        self.updated_at = disconnected_at
        return True

    def update_device_info(
        self,
        *,
        device_model: str | None = None,
        app_version: str | None = None,
    ) -> None:
        if device_model is not None:
            self.device_model = device_model
        if app_version is not None:
            self.app_version = app_version
        self.updated_at = utc_now()


def _valid_screen_code(value: str) -> bool:
    prefix, separator, number = value.partition("-")
    return (
        separator == "-"
        and len(prefix) == 3
        and prefix.isascii()
        and prefix.isalpha()
        and number.isdigit()
        and len(number) >= 3
    )
