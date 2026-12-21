"""Revoke all active refresh sessions belonging to one user."""

from application.use_cases.auth.commands import LogoutAllSessionsCommand
from domain.entities.common import utc_now
from ports.repositories.user_session_repository import UserSessionRepository


class LogoutAllUserSessionsUseCase:
    def __init__(self, *, user_session_repository: UserSessionRepository) -> None:
        self._user_session_repository = user_session_repository

    async def __call__(self, command: LogoutAllSessionsCommand) -> None:
        await self._user_session_repository.revoke_all_active_for_user(
            command.user_id,
            at=utc_now(),
        )
