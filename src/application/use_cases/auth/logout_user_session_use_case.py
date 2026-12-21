"""Revoke the session represented by the supplied refresh token."""

from application.use_cases.auth.commands import LogoutSessionCommand
from application.use_cases.auth.refresh_token_hash import hash_refresh_token
from domain.entities.common import utc_now
from ports.repositories.user_session_repository import UserSessionRepository


class LogoutUserSessionUseCase:
    def __init__(self, *, user_session_repository: UserSessionRepository) -> None:
        self._user_session_repository = user_session_repository

    async def __call__(self, command: LogoutSessionCommand) -> None:
        refresh_token = command.refresh_token
        if not refresh_token:
            return
        session = await self._user_session_repository.get_by_refresh_token_hash(
            hash_refresh_token(refresh_token),
            for_update=True,
        )
        if session is None or session.revoked_at is not None:
            return
        session.revoke(at=utc_now())
        await self._user_session_repository.update(session)
