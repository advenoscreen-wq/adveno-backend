"""Refresh-token session owned by an application user."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID, uuid4

from domain.entities.common import utc_now, validate_timestamp
from domain.exceptions import DomainError


@dataclass
class UserSession:
    user_id: UUID
    refresh_token_hash: str
    expires_at: datetime
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=utc_now)
    revoked_at: datetime | None = None
    last_used_at: datetime | None = None

    def __post_init__(self) -> None:
        if not self.refresh_token_hash.strip():
            raise DomainError("refresh token hash is required")
        for timestamp in (self.created_at, self.expires_at, self.revoked_at, self.last_used_at):
            if timestamp is not None:
                validate_timestamp(timestamp)
        if self.expires_at <= self.created_at:
            raise DomainError("session expiration must follow its creation")

    def is_active(self, *, at: datetime | None = None) -> bool:
        now = at or utc_now()
        validate_timestamp(now)
        return self.revoked_at is None and now < self.expires_at

    def rotate_refresh_token(
        self,
        refresh_token_hash: str,
        *,
        expires_at: datetime,
        at: datetime | None = None,
    ) -> None:
        now = at or utc_now()
        validate_timestamp(now)
        validate_timestamp(expires_at)
        if not self.is_active(at=now):
            raise DomainError("inactive session cannot be refreshed")
        if not refresh_token_hash.strip() or expires_at <= now:
            raise DomainError("valid refresh token hash and expiration are required")
        self.refresh_token_hash = refresh_token_hash
        self.last_used_at = now
        self.expires_at = expires_at

    def revoke(self, *, at: datetime | None = None) -> None:
        revoked_at = at or utc_now()
        validate_timestamp(revoked_at)
        if self.revoked_at is None:
            self.revoked_at = revoked_at


__all__ = ["UserSession"]
