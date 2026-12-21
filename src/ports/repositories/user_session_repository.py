"""Persistence contract for application-user refresh sessions."""

from datetime import datetime
from typing import Protocol
from uuid import UUID

from domain import UserSession


class UserSessionRepository(Protocol):
    async def get_by_refresh_token_hash(
        self, refresh_token_hash: str, *, for_update: bool = False
    ) -> UserSession | None: ...

    async def save(self, session: UserSession) -> UserSession: ...

    async def update(self, session: UserSession) -> UserSession: ...

    async def revoke_all_active_for_user(self, user_id: UUID, *, at: datetime) -> None: ...
