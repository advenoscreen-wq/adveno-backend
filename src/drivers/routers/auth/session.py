"""Authentication session routes."""

from fastapi import APIRouter, Request, Response, status

from application.exceptions.oauth import OAuthProviderError
from application.use_cases.auth.commands import (
    LogoutAllSessionsCommand,
    LogoutSessionCommand,
    RefreshTokenCommand,
)
from config.settings import Settings
from drivers.routers.auth.dependencies import (
    LogoutAllUserSessions,
    LogoutUserSession,
    RefreshToken,
)
from drivers.routers.dependencies import CurrentUser, SettingsDependency
from drivers.schemas.auth import (
    CurrentUserResponse,
    LogoutRequest,
    RefreshTokenRequest,
    RefreshTokenResponse,
)

router = APIRouter(tags=["authentication"])


@router.get("/me", response_model=CurrentUserResponse)
async def get_current_user_profile(current_user: CurrentUser) -> CurrentUserResponse:
    """Return the active application user associated with the bearer token."""
    return CurrentUserResponse.model_validate(current_user)


@router.post("/refresh", response_model=RefreshTokenResponse)
async def refresh_session(
    body: RefreshTokenRequest,
    refresh_token: RefreshToken,
    settings: SettingsDependency,
    response: Response,
) -> RefreshTokenResponse:
    tokens = await refresh_token(
        RefreshTokenCommand(refresh_token=body.refresh_token.get_secret_value())
    )
    rotated_refresh_token = tokens.refresh_token
    if not rotated_refresh_token:
        raise OAuthProviderError("OAuth provider did not return a refresh token")
    response.set_cookie(
        key=settings.session_cookie_name,
        value=rotated_refresh_token,
        max_age=settings.session_ttl_seconds,
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite="lax",
        path="/",
    )
    return RefreshTokenResponse(
        access_token=tokens.access_token,
        refresh_token=rotated_refresh_token,
        token_type=tokens.token_type,
        expires_in=tokens.expires_in,
    )


def _clear_session_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        key=settings.session_cookie_name,
        path="/",
        secure=settings.session_cookie_secure,
        httponly=True,
        samesite="lax",
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout_session(
    request: Request,
    use_case: LogoutUserSession,
    settings: SettingsDependency,
    body: LogoutRequest | None = None,
) -> Response:
    refresh_token = (
        body.refresh_token.get_secret_value()
        if body is not None and body.refresh_token is not None
        else request.cookies.get(settings.session_cookie_name)
    )
    await use_case(LogoutSessionCommand(refresh_token=refresh_token))
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    _clear_session_cookie(response, settings)
    return response


@router.post("/logout-all", status_code=status.HTTP_204_NO_CONTENT)
async def logout_all_sessions(
    current_user: CurrentUser,
    use_case: LogoutAllUserSessions,
    settings: SettingsDependency,
) -> Response:
    await use_case(LogoutAllSessionsCommand(user_id=current_user.id))
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    _clear_session_cookie(response, settings)
    return response
