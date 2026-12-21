"""Generate a one-time PIN for protected settings on the owner's screens."""

import secrets
from datetime import timedelta

from application.use_cases.screens.commands import CreateScreenAdminSessionCommand
from application.use_cases.screens.results import CreateScreenAdminSessionResult
from domain import ScreenAdminSession
from domain.entities.common import utc_now
from ports.repositories.screen_admin_session_repository import ScreenAdminSessionRepository
from ports.services.pin_hasher import PinHasher

PIN_TTL = timedelta(minutes=5)


class CreateScreenAdminSessionUseCase:
    def __init__(
        self,
        *,
        admin_session_repository: ScreenAdminSessionRepository,
        pin_hasher: PinHasher,
    ) -> None:
        self._admin_session_repository = admin_session_repository
        self._pin_hasher = pin_hasher

    async def __call__(
        self, command: CreateScreenAdminSessionCommand
    ) -> CreateScreenAdminSessionResult:
        now = utc_now()
        pin = f"{secrets.randbelow(1_000_000):06d}"
        code_hash = await self._pin_hasher.hash_pin(pin)
        await self._admin_session_repository.revoke_pending_by_user_id(command.user_id, at=now)
        session = await self._admin_session_repository.save(
            ScreenAdminSession(
                user_id=command.user_id,
                code_hash=code_hash,
                created_at=now,
                last_activity_at=now,
                expires_at=now + PIN_TTL,
            )
        )
        return CreateScreenAdminSessionResult(
            session_id=session.id,
            pin=pin,
            expires_at=session.expires_at,
        )
