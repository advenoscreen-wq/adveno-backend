"""Use case for completing Google OAuth sign-in."""

import json
import secrets
from datetime import timedelta
from uuid import UUID

from application.dtos.oauth import MobileOAuthHandoff, OAuthPlatform
from application.exceptions.oauth import (
    InvalidOAuthStateError,
    OAuthProviderError,
)
from application.use_cases.auth.commands import GoogleCallbackCommand
from application.use_cases.auth.handoff_code import hash_handoff_code
from application.use_cases.auth.pkce import is_valid_code_challenge
from application.use_cases.auth.refresh_token_hash import hash_refresh_token
from application.use_cases.auth.results import GoogleCallbackResult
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
        handoff_ttl_seconds: int,
    ) -> None:
        self._provider = provider
        self._cache_service = cache_service
        self._user_repository = user_repository
        self._user_session_repository = user_session_repository
        self._session_ttl_seconds = session_ttl_seconds
        self._handoff_ttl_seconds = handoff_ttl_seconds

    async def __call__(self, command: GoogleCallbackCommand) -> GoogleCallbackResult:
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
            or not isinstance(attempt.get("code_verifier"), str)
            or not attempt.get("code_verifier")
        ):
            raise InvalidOAuthStateError("OAuth state is invalid or expired")

        platform_value = attempt.get("platform")
        if not isinstance(platform_value, str):
            raise InvalidOAuthStateError("OAuth state is invalid or expired")
        try:
            platform = OAuthPlatform(platform_value)
        except (TypeError, ValueError) as error:
            raise InvalidOAuthStateError("OAuth state is invalid or expired") from error

        handoff_challenge = attempt.get("handoff_challenge")
        if (platform is OAuthPlatform.FLUTTER_MOBILE) != (handoff_challenge is not None):
            raise InvalidOAuthStateError("OAuth state is invalid or expired")
        if handoff_challenge is not None and (
            not isinstance(handoff_challenge, str)
            or not is_valid_code_challenge(handoff_challenge)
            or platform is not OAuthPlatform.FLUTTER_MOBILE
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
        if handoff_challenge is None:
            return GoogleCallbackResult(
                access_token=tokens.access_token,
                refresh_token=tokens.refresh_token,
                token_type=tokens.token_type,
                expires_in=tokens.expires_in,
                scope=tokens.scope,
                platform=platform,
            )

        handoff_code = secrets.token_urlsafe(32)
        handoff = MobileOAuthHandoff(
            code_challenge=handoff_challenge,
            access_token=tokens.access_token,
            refresh_token=tokens.refresh_token,
            token_type=tokens.token_type,
            expires_in=tokens.expires_in,
            scope=tokens.scope,
        )
        await self._cache_service.set(
            f"oauth:handoff:{hash_handoff_code(handoff_code)}",
            json.dumps(
                {
                    "code_challenge": handoff.code_challenge,
                    "access_token": handoff.access_token,
                    "refresh_token": handoff.refresh_token,
                    "token_type": handoff.token_type,
                    "expires_in": handoff.expires_in,
                    "scope": handoff.scope,
                }
            ),
            ttl_seconds=self._handoff_ttl_seconds,
        )
        return GoogleCallbackResult(
            access_token=tokens.access_token,
            refresh_token=tokens.refresh_token,
            token_type=tokens.token_type,
            expires_in=tokens.expires_in,
            scope=tokens.scope,
            handoff_code=handoff_code,
            platform=platform,
        )
