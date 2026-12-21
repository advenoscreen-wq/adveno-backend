"""Unit tests for persisted refresh-token rotation."""

from datetime import UTC, datetime, timedelta
from unittest.mock import Mock
from uuid import uuid4

import pytest

from application.dtos.oauth import OAuthTokenResult
from application.exceptions.authentication import InvalidRefreshTokenError
from application.exceptions.oauth import OAuthProviderError
from application.use_cases.auth.commands import RefreshTokenCommand
from application.use_cases.auth.refresh_token_hash import hash_refresh_token
from application.use_cases.auth.refresh_token_use_case import RefreshTokenUseCase
from domain import UserSession


@pytest.mark.asyncio
async def test_refresh_rotates_the_persisted_hash_and_updates_last_used_at(
    refresh_token_use_case: RefreshTokenUseCase,
    oauth_provider: Mock,
    user_session_repo: Mock,
) -> None:
    now = datetime.now(UTC)
    session = UserSession(
        user_id=uuid4(),
        refresh_token_hash=hash_refresh_token("old-refresh-token"),
        created_at=now - timedelta(minutes=2),
        expires_at=now + timedelta(minutes=30),
    )
    user_session_repo.get_by_refresh_token_hash.return_value = session

    result = await refresh_token_use_case(RefreshTokenCommand("old-refresh-token"))

    assert result == OAuthTokenResult("new-access", "new-refresh", "bearer", 3600)
    oauth_provider.refresh_access_token.assert_awaited_once_with("old-refresh-token")
    user_session_repo.get_by_refresh_token_hash.assert_awaited_once_with(
        hash_refresh_token("old-refresh-token"), for_update=True
    )
    assert session.refresh_token_hash == hash_refresh_token("new-refresh")
    assert session.refresh_token_hash != "new-refresh"
    assert session.last_used_at is not None
    assert session.expires_at - session.last_used_at == timedelta(seconds=3600)
    user_session_repo.update.assert_awaited_once_with(session)


@pytest.mark.asyncio
async def test_refresh_rejects_an_unknown_or_previously_rotated_token(
    refresh_token_use_case: RefreshTokenUseCase,
    oauth_provider: Mock,
    user_session_repo: Mock,
) -> None:
    user_session_repo.get_by_refresh_token_hash.return_value = None

    with pytest.raises(InvalidRefreshTokenError):
        await refresh_token_use_case(RefreshTokenCommand("old-refresh-token"))

    oauth_provider.refresh_access_token.assert_not_awaited()
    user_session_repo.update.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "is_revoked",
    [False, True],
)
async def test_refresh_rejects_expired_or_revoked_sessions(
    refresh_token_use_case: RefreshTokenUseCase,
    oauth_provider: Mock,
    user_session_repo: Mock,
    is_revoked: bool,
) -> None:
    now = datetime.now(UTC)
    user_session_repo.get_by_refresh_token_hash.return_value = UserSession(
        user_id=uuid4(),
        refresh_token_hash=hash_refresh_token("old-refresh-token"),
        created_at=now - timedelta(minutes=2),
        expires_at=(now + timedelta(minutes=1)) if is_revoked else (now - timedelta(seconds=1)),
        revoked_at=now if is_revoked else None,
    )

    with pytest.raises(InvalidRefreshTokenError):
        await refresh_token_use_case(RefreshTokenCommand("old-refresh-token"))

    oauth_provider.refresh_access_token.assert_not_awaited()
    user_session_repo.update.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("rotated_token", [None, "old-refresh-token"])
async def test_refresh_rejects_a_provider_response_without_rotation(
    refresh_token_use_case: RefreshTokenUseCase,
    oauth_provider: Mock,
    user_session_repo: Mock,
    rotated_token: str | None,
) -> None:
    now = datetime.now(UTC)
    session = UserSession(
        user_id=uuid4(),
        refresh_token_hash=hash_refresh_token("old-refresh-token"),
        created_at=now - timedelta(minutes=2),
        expires_at=now + timedelta(minutes=30),
    )
    user_session_repo.get_by_refresh_token_hash.return_value = session
    oauth_provider.refresh_access_token.return_value = OAuthTokenResult(
        "new-access", rotated_token, "bearer", 3600
    )

    with pytest.raises(OAuthProviderError, match="did not return a refresh token"):
        await refresh_token_use_case(RefreshTokenCommand("old-refresh-token"))

    user_session_repo.update.assert_not_awaited()
