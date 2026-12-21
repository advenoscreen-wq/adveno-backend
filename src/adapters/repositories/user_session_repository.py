"""SQLAlchemy persistence adapter for application-user refresh sessions."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from adapters.repositories.common import flush_session, log_repository_operations
from domain import UserSession
from drivers.database.models.user_session import UserSessionModel


def _to_entity(model: UserSessionModel) -> UserSession:
    return UserSession(
        id=model.id,
        user_id=model.user_id,
        refresh_token_hash=model.refresh_token_hash,
        created_at=model.created_at,
        expires_at=model.expires_at,
        revoked_at=model.revoked_at,
        last_used_at=model.last_used_at,
    )


@log_repository_operations
class SqlAlchemyUserSessionRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_refresh_token_hash(
        self,
        refresh_token_hash: str,
        *,
        for_update: bool = False,
    ) -> UserSession | None:
        statement = select(UserSessionModel).where(
            UserSessionModel.refresh_token_hash == refresh_token_hash
        )
        if for_update:
            statement = statement.with_for_update()
        model = await self.session.scalar(statement)
        return _to_entity(model) if model is not None else None

    async def save(self, session: UserSession) -> UserSession:
        model = UserSessionModel(
            id=session.id,
            user_id=session.user_id,
            refresh_token_hash=session.refresh_token_hash,
            created_at=session.created_at,
            expires_at=session.expires_at,
            revoked_at=session.revoked_at,
            last_used_at=session.last_used_at,
        )
        self.session.add(model)
        await flush_session(self.session, "user session save")
        return _to_entity(model)

    async def update(self, session: UserSession) -> UserSession:
        model = await self.session.get(UserSessionModel, session.id)
        if model is None:
            raise RuntimeError("user session was not found")
        model.refresh_token_hash = session.refresh_token_hash
        model.expires_at = session.expires_at
        model.revoked_at = session.revoked_at
        model.last_used_at = session.last_used_at
        await flush_session(self.session, "user session update")
        return _to_entity(model)

    async def revoke_all_active_for_user(self, user_id: UUID, *, at: datetime) -> None:
        await self.session.execute(
            update(UserSessionModel)
            .where(
                UserSessionModel.user_id == user_id,
                UserSessionModel.revoked_at.is_(None),
                UserSessionModel.expires_at > at,
            )
            .values(revoked_at=at)
        )
        await self.session.flush()


__all__ = ["SqlAlchemyUserSessionRepository"]
