"""Short-lived database operations for screen WebSocket lifecycle events."""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from adapters.repositories.screen_credential_repository import (
    SqlAlchemyScreenCredentialRepository,
)
from adapters.repositories.screen_repository import SqlAlchemyScreenRepository
from application.use_cases.screens.verify_screen_credential_use_case import (
    VerifyScreenCredentialUseCase,
)
from domain import Screen
from domain.value_object import ScreenConnectionStatus


class ScreenConnectionService:
    """Compose existing repositories and credential verification for WebSockets."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def authenticate(self, credential: str) -> Screen:
        async with self._session_factory() as session:
            use_case = VerifyScreenCredentialUseCase(
                screen_repository=SqlAlchemyScreenRepository(session),
                credential_repository=SqlAlchemyScreenCredentialRepository(session),
            )
            screen = await use_case(credential=credential)
            await session.commit()
            return screen

    async def set_connection_state(
        self,
        *,
        screen_id: UUID,
        connection_id: UUID,
        status: ScreenConnectionStatus,
    ) -> bool:
        async with self._session_factory() as session:
            repository = SqlAlchemyScreenRepository(session)
            changed = await repository.set_connection_state(
                screen_id,
                connection_id=connection_id,
                status=status,
            )
            await session.commit()
            return changed
