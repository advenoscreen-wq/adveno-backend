"""Integration tests for revoking every active session of a user."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from adapters.repositories.user_repository import SqlAlchemyUserRepository
from adapters.repositories.user_session_repository import SqlAlchemyUserSessionRepository
from domain import User, UserSession
from drivers.database.models.user_session import UserSessionModel

pytestmark = pytest.mark.integration

USER_ID = UUID("00000000-0000-0000-0000-000000000099")
OTHER_USER_ID = UUID("00000000-0000-0000-0000-000000000098")


async def test_logout_all_revokes_only_the_authenticated_users_sessions(
    client: httpx.AsyncClient,
    integration_session: AsyncSession,
) -> None:
    user_repository = SqlAlchemyUserRepository(integration_session)
    await user_repository.save(User(id=OTHER_USER_ID))
    session_repository = SqlAlchemyUserSessionRepository(integration_session)
    expiration = datetime.now(UTC) + timedelta(minutes=30)
    own_sessions = [
        await session_repository.save(
            UserSession(
                user_id=USER_ID,
                refresh_token_hash=f"{index:064x}",
                expires_at=expiration,
            )
        )
        for index in (1, 2)
    ]
    other_session = await session_repository.save(
        UserSession(
            user_id=OTHER_USER_ID,
            refresh_token_hash=f"{3:064x}",
            expires_at=expiration,
        )
    )
    await integration_session.commit()

    response = await client.post(
        "/api/v1/auth/logout-all",
        headers={"Authorization": "Bearer valid-access-token"},
    )

    assert response.status_code == 204
    assert "max-age=0" in response.headers["set-cookie"].lower()
    integration_session.expire_all()
    for session in own_sessions:
        stored = await integration_session.get(UserSessionModel, session.id)
        assert stored is not None and stored.revoked_at is not None
    other = await integration_session.get(UserSessionModel, other_session.id)
    assert other is not None and other.revoked_at is None
