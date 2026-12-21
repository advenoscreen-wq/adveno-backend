"""Dependencies for authentication routes."""

from typing import Annotated

from fastapi import Depends

from adapters.repositories.user_repository import SqlAlchemyUserRepository
from application.use_cases.auth.exchange_oauth_handoff_use_case import (
    ExchangeOAuthHandoffUseCase,
)
from application.use_cases.auth.google_callback_use_case import GoogleCallbackUseCase
from application.use_cases.auth.google_signin_use_case import GoogleSigninUseCase
from application.use_cases.auth.logout_all_user_sessions_use_case import (
    LogoutAllUserSessionsUseCase,
)
from application.use_cases.auth.logout_user_session_use_case import LogoutUserSessionUseCase
from application.use_cases.auth.refresh_token_use_case import RefreshTokenUseCase
from drivers.routers.dependencies import (
    CacheService,
    OAuthProvider,
    SettingsDependency,
    get_user_repository,
    get_user_session_repository,
)
from ports.repositories.user_session_repository import UserSessionRepository


def get_google_signin_use_case(
    settings: SettingsDependency,
    cache_service: CacheService,
    provider: OAuthProvider,
) -> GoogleSigninUseCase:
    """Build the Google sign-in use case from its required services."""
    return GoogleSigninUseCase(
        provider=provider,
        cache_service=cache_service,
        state_ttl_seconds=settings.oauth_state_ttl_seconds,
    )


UserRepositoryDependency = Annotated[
    SqlAlchemyUserRepository,
    Depends(get_user_repository),
]


def get_google_callback_use_case(
    settings: SettingsDependency,
    cache_service: CacheService,
    provider: OAuthProvider,
    user_repository: UserRepositoryDependency,
    user_session_repository: Annotated[
        UserSessionRepository,
        Depends(get_user_session_repository),
    ],
) -> GoogleCallbackUseCase:
    """Build the Google callback use case from its required services."""
    return GoogleCallbackUseCase(
        provider=provider,
        cache_service=cache_service,
        user_repository=user_repository,
        user_session_repository=user_session_repository,
        session_ttl_seconds=settings.session_ttl_seconds,
        handoff_ttl_seconds=settings.mobile_handoff_ttl_seconds,
    )


def get_refresh_token_use_case(
    provider: OAuthProvider,
    user_session_repository: Annotated[
        UserSessionRepository,
        Depends(get_user_session_repository),
    ],
    settings: SettingsDependency,
) -> RefreshTokenUseCase:
    """Build the refresh use case with provider and persisted sessions."""
    return RefreshTokenUseCase(
        provider=provider,
        user_session_repository=user_session_repository,
        session_ttl_seconds=settings.session_ttl_seconds,
    )


def get_logout_user_session_use_case(
    user_session_repository: Annotated[
        UserSessionRepository,
        Depends(get_user_session_repository),
    ],
) -> LogoutUserSessionUseCase:
    return LogoutUserSessionUseCase(user_session_repository=user_session_repository)


def get_logout_all_user_sessions_use_case(
    user_session_repository: Annotated[
        UserSessionRepository,
        Depends(get_user_session_repository),
    ],
) -> LogoutAllUserSessionsUseCase:
    return LogoutAllUserSessionsUseCase(user_session_repository=user_session_repository)


def get_exchange_oauth_handoff_use_case(cache_service: CacheService) -> ExchangeOAuthHandoffUseCase:
    return ExchangeOAuthHandoffUseCase(cache_service=cache_service)


GoogleSignin = Annotated[
    GoogleSigninUseCase,
    Depends(get_google_signin_use_case),
]
GoogleCallback = Annotated[
    GoogleCallbackUseCase,
    Depends(get_google_callback_use_case),
]
RefreshToken = Annotated[
    RefreshTokenUseCase,
    Depends(get_refresh_token_use_case),
]
LogoutUserSession = Annotated[
    LogoutUserSessionUseCase,
    Depends(get_logout_user_session_use_case),
]
LogoutAllUserSessions = Annotated[
    LogoutAllUserSessionsUseCase,
    Depends(get_logout_all_user_sessions_use_case),
]
ExchangeOAuthHandoff = Annotated[
    ExchangeOAuthHandoffUseCase,
    Depends(get_exchange_oauth_handoff_use_case),
]
