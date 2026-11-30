"""Use case for completing Google OAuth sign-in."""

import json
from datetime import timedelta
from uuid import UUID

from application.dtos.oauth import OAuthTokenResult
from application.exceptions.oauth import InvalidOAuthStateError, OAuthProviderError
from application.use_cases.auth.commands import GoogleCallbackCommand
from application.use_cases.auth.refresh_token_hash import hash_refresh_token
from domain import User, UserSession
from domain.entities.common import utc_now
from ports.repositories.user_repository import UserRepository
from ports.repositories.user_session_repository import UserSessionRepository
from ports.services.cache_service import CacheService
from ports.services.oauth_provider import OAuthProvider


class GoogleCallbackUseCase:
    def __init__(
        self,
        *,
        provider: OAuthProvider,
        cache_service: CacheService,
        user_repository: UserRepository,
        user_session_repository: UserSessionRepository,
        session_ttl_seconds: int,
    ) -> None:
        self._provider = provider
        self._cache_service = cache_service
        self._user_repository = user_repository
        self._user_session_repository = user_session_repository
        self._session_ttl_seconds = session_ttl_seconds

    async def __call__(self, command: GoogleCallbackCommand) -> OAuthTokenResult:
        """Consume the callback state and exchange its code for tokens."""
        stored_attempt = await self._cache_service.pop(f"oauth:state:{command.state}")
        if stored_attempt is None:
            raise InvalidOAuthStateError("OAuth state is invalid or expired")

        try:
            attempt = json.loads(stored_attempt)
        except (json.JSONDecodeError, TypeError) as error:
            raise InvalidOAuthStateError("OAuth state is invalid or expired") from error

        if (
            not isinstance(attempt, dict)
            or attempt.get("state") != command.state
            or attempt.get("redirect_uri") != command.redirect_uri
            or not isinstance(attempt.get("code_verifier"), str)
            or not attempt.get("code_verifier")
        ):
            raise InvalidOAuthStateError("OAuth state is invalid or expired")

        tokens = await self._provider.exchange_code(
            command.code,
            code_verifier=attempt["code_verifier"],
        )
        if not tokens.refresh_token:
            raise OAuthProviderError("OAuth provider did not return a refresh token")
        user_info = await self._provider.get_user_info(tokens.access_token)
        try:
            user_id = UUID(user_info.provider_user_id)
        except (TypeError, ValueError) as error:
            raise OAuthProviderError("OAuth provider returned an invalid user ID") from error

        user = await self._user_repository.get_by_id(user_id)
        if user is None:
            await self._user_repository.save(User(id=user_id))
        else:
            user.updated_at = utc_now()
            await self._user_repository.update(user)

        now = utc_now()
        await self._user_session_repository.save(
            UserSession(
                user_id=user_id,
                refresh_token_hash=hash_refresh_token(tokens.refresh_token),
                created_at=now,
                expires_at=now + timedelta(seconds=self._session_ttl_seconds),
            )
        )
        return tokens
