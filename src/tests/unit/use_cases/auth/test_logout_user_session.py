"""Unit tests for single-session and all-session logout use cases."""

from datetime import UTC, datetime, timedelta
from unittest.mock import Mock
from uuid import uuid4

import pytest

from application.use_cases.auth.commands import LogoutAllSessionsCommand, LogoutSessionCommand
from application.use_cases.auth.logout_all_user_sessions_use_case import (
    LogoutAllUserSessionsUseCase,
)
from application.use_cases.auth.logout_user_session_use_case import LogoutUserSessionUseCase
from application.use_cases.auth.refresh_token_hash import hash_refresh_token
from domain import UserSession


@pytest.mark.asyncio
async def test_logout_revokes_the_session_for_the_cookie_token(
    logout_user_session_use_case: LogoutUserSessionUseCase,
    user_session_repo: Mock,
) -> None:
    now = datetime.now(UTC)
    session = UserSession(
        user_id=uuid4(),
        refresh_token_hash=hash_refresh_token("refresh-secret"),
        created_at=now - timedelta(minutes=1),
        expires_at=now + timedelta(minutes=10),
    )
    user_session_repo.get_by_refresh_token_hash.return_value = session

    await logout_user_session_use_case(LogoutSessionCommand("refresh-secret"))

    user_session_repo.get_by_refresh_token_hash.assert_awaited_once_with(
        hash_refresh_token("refresh-secret"), for_update=True
    )
    assert session.revoked_at is not None
    user_session_repo.update.assert_awaited_once_with(session)


@pytest.mark.asyncio
async def test_logout_without_a_valid_session_is_idempotent(
    logout_user_session_use_case: LogoutUserSessionUseCase,
    user_session_repo: Mock,
) -> None:
    user_session_repo.get_by_refresh_token_hash.return_value = None

    await logout_user_session_use_case(LogoutSessionCommand(None))
    await logout_user_session_use_case(LogoutSessionCommand("unknown-refresh-secret"))

    assert user_session_repo.get_by_refresh_token_hash.await_count == 1
    user_session_repo.update.assert_not_awaited()


@pytest.mark.asyncio
async def test_logout_all_revokes_active_sessions_for_only_the_user(
    logout_all_user_sessions_use_case: LogoutAllUserSessionsUseCase,
    user_session_repo: Mock,
) -> None:
    user_id = uuid4()

    await logout_all_user_sessions_use_case(LogoutAllSessionsCommand(user_id=user_id))

    user_session_repo.revoke_all_active_for_user.assert_awaited_once()
    assert user_session_repo.revoke_all_active_for_user.await_args.args[0] == user_id
    assert user_session_repo.revoke_all_active_for_user.await_args.kwargs["at"] is not None
