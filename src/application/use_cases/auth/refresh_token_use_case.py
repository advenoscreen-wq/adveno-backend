"""Validate and rotate a persisted Supabase Auth refresh session."""

import hmac
from datetime import timedelta

from application.dtos.oauth import OAuthTokenResult
from application.exceptions.authentication import InvalidRefreshTokenError
from application.exceptions.oauth import OAuthProviderError
from application.use_cases.auth.commands import RefreshTokenCommand
from application.use_cases.auth.refresh_token_hash import hash_refresh_token
from domain.entities.common import utc_now
from ports.repositories.user_session_repository import UserSessionRepository
from ports.services.oauth_provider import OAuthProvider


class RefreshTokenUseCase:
    def __init__(
        self,
        *,
        provider: OAuthProvider,
        user_session_repository: UserSessionRepository,
        session_ttl_seconds: int,
    ) -> None:
        self._provider = provider
        self._user_session_repository = user_session_repository
        self._session_ttl_seconds = session_ttl_seconds

    async def __call__(self, command: RefreshTokenCommand) -> OAuthTokenResult:
        """Exchange a refresh token for the current access and refresh tokens."""
        now = utc_now()
        session = await self._user_session_repository.get_by_refresh_token_hash(
            hash_refresh_token(command.refresh_token),
            for_update=True,
        )
        if session is None or not session.is_active(at=now):
            raise InvalidRefreshTokenError()

        result = await self._provider.refresh_access_token(command.refresh_token)
        if not result.refresh_token or hmac.compare_digest(
            result.refresh_token, command.refresh_token
        ):
            raise OAuthProviderError("OAuth provider did not return a refresh token")
        session.rotate_refresh_token(
            hash_refresh_token(result.refresh_token),
            expires_at=now + timedelta(seconds=self._session_ttl_seconds),
            at=now,
        )
        await self._user_session_repository.update(session)
        return result
