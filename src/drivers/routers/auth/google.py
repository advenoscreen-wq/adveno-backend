"""Google OAuth request routes."""

from typing import Annotated
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from fastapi import APIRouter, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from application.dtos.oauth import OAuthPlatform
from application.exceptions.oauth import (
    InvalidOAuthHandoffError,
    InvalidOAuthStateError,
    OAuthCallbackError,
    OAuthProviderError,
)
from application.use_cases.auth.commands import (
    ExchangeOAuthHandoffCommand,
    GoogleCallbackCommand,
    GoogleSigninCommand,
)
from config.settings import Settings
from drivers.routers.auth.dependencies import (
    ExchangeOAuthHandoff,
    GoogleCallback,
    GoogleSignin,
)
from drivers.routers.dependencies import SettingsDependency
from drivers.schemas.auth import OAuthHandoffExchangeRequest, RefreshTokenResponse

router = APIRouter(tags=["authentication"])


def _redirect_with_parameters(uri: str, parameters: dict[str, str]) -> str:
    parts = urlsplit(uri)
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    query.update(parameters)
    return urlunsplit(parts._replace(query=urlencode(query)))


def _clear_oauth_cookies(response: Response, settings: Settings) -> None:
    for cookie_name in (settings.oauth_state_cookie_name, settings.oauth_mobile_cookie_name):
        response.delete_cookie(
            key=cookie_name,
            path="/api/v1/auth/google/callback",
            secure=settings.session_cookie_secure,
            httponly=True,
            samesite="lax",
        )


CALLBACK_FRAGMENT_BRIDGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Completing sign-in</title></head>
<body><p id="message">Completing sign-in…</p><script>
const fragment = new URLSearchParams(window.location.hash.slice(1));
const oauthError = fragment.get("error");
window.history.replaceState(
  null,
  "",
  window.location.pathname + window.location.search
);
if (oauthError) {
  const query = new URLSearchParams(window.location.search);
  for (const key of ["error", "error_code", "error_description"]) {
    const value = fragment.get(key);
    if (value) query.set(key, value);
  }
  window.location.replace(window.location.pathname + "?" + query.toString());
} else {
  document.getElementById("message").textContent =
    "No authorization code was returned. Please start sign-in again.";
}
</script></body></html>"""


@router.get("/google/request")
async def google_signin_request(
    settings: SettingsDependency,
    google_signin: GoogleSignin,
) -> RedirectResponse:
    result = await google_signin(
        GoogleSigninCommand(
            platform=OAuthPlatform.WEB,
            provider_callback_uri=settings.oauth_redirect_uri,
        )
    )
    response = RedirectResponse(result.authorization_url, status_code=307)
    response.set_cookie(
        key=settings.oauth_state_cookie_name,
        value=result.state,
        max_age=settings.oauth_state_ttl_seconds,
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite="lax",
        path="/api/v1/auth/google/callback",
    )
    response.delete_cookie(
        key=settings.oauth_mobile_cookie_name,
        path="/api/v1/auth/google/callback",
        secure=settings.session_cookie_secure,
        httponly=True,
        samesite="lax",
    )
    return response


@router.get("/google/mobile/request")
async def google_mobile_signin_request(
    settings: SettingsDependency,
    google_signin: GoogleSignin,
    code_challenge: Annotated[
        str,
        Query(min_length=43, max_length=43, pattern=r"^[A-Za-z0-9_-]{43}$"),
    ],
) -> RedirectResponse:
    result = await google_signin(
        GoogleSigninCommand(
            platform=OAuthPlatform.FLUTTER_MOBILE,
            provider_callback_uri=settings.oauth_redirect_uri,
            handoff_challenge=code_challenge,
        )
    )
    response = RedirectResponse(result.authorization_url, status_code=307)
    response.set_cookie(
        key=settings.oauth_state_cookie_name,
        value=result.state,
        max_age=settings.oauth_state_ttl_seconds,
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite="lax",
        path="/api/v1/auth/google/callback",
    )
    response.set_cookie(
        key=settings.oauth_mobile_cookie_name,
        value="1",
        max_age=settings.oauth_state_ttl_seconds,
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite="lax",
        path="/api/v1/auth/google/callback",
    )
    return response


@router.get("/google/callback")
async def google_signin_callback(
    request: Request,
    settings: SettingsDependency,
    google_callback: GoogleCallback,
    code: str | None = None,
    error: str | None = None,
    error_code: str | None = None,
    error_description: str | None = None,
) -> Response:
    if error is not None:
        callback_error = OAuthCallbackError(error, error_code)
        if request.cookies.get(settings.oauth_mobile_cookie_name) == "1":
            response = RedirectResponse(
                _redirect_with_parameters(
                    settings.oauth_flutter_mobile_redirect_uri,
                    {"error_code": callback_error.code},
                ),
                status_code=303,
            )
            response.headers["Cache-Control"] = "no-store"
            response.headers["Referrer-Policy"] = "no-referrer"
            _clear_oauth_cookies(response, settings)
            return response
        raise callback_error
    if not code:
        return HTMLResponse(
            CALLBACK_FRAGMENT_BRIDGE,
            headers={
                "Cache-Control": "no-store",
                "Referrer-Policy": "no-referrer",
                "Content-Security-Policy": (
                    "default-src 'none'; script-src 'unsafe-inline'; "
                    "base-uri 'none'; frame-ancestors 'none'"
                ),
            },
        )

    state = request.cookies.get(settings.oauth_state_cookie_name)
    if not state:
        raise InvalidOAuthStateError()
    tokens = await google_callback(
        GoogleCallbackCommand(
            code=code,
            state=state,
        )
    )

    if tokens.handoff_code is not None:
        if tokens.platform is not OAuthPlatform.FLUTTER_MOBILE:
            raise InvalidOAuthHandoffError()
        response = RedirectResponse(
            _redirect_with_parameters(
                settings.oauth_flutter_mobile_redirect_uri,
                {"code": tokens.handoff_code},
            ),
            status_code=303,
        )
        response.headers["Cache-Control"] = "no-store"
        response.headers["Referrer-Policy"] = "no-referrer"
        _clear_oauth_cookies(response, settings)
        return response

    if not tokens.refresh_token:
        raise OAuthProviderError("OAuth provider did not return a refresh token")
    if tokens.platform is not OAuthPlatform.WEB:
        raise OAuthProviderError("OAuth callback platform did not return a mobile handoff")
    response = RedirectResponse(settings.oauth_web_redirect_uri, status_code=303)
    response.set_cookie(
        key=settings.session_cookie_name,
        value=tokens.refresh_token,
        max_age=settings.session_ttl_seconds,
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite="lax",
        path="/",
    )
    _clear_oauth_cookies(response, settings)
    return response


@router.post("/google/mobile/exchange", response_model=RefreshTokenResponse)
async def exchange_mobile_oauth_handoff(
    body: OAuthHandoffExchangeRequest,
    use_case: ExchangeOAuthHandoff,
) -> RefreshTokenResponse:
    tokens = await use_case(
        ExchangeOAuthHandoffCommand(
            handoff_code=body.handoff_code.get_secret_value(),
            code_verifier=body.code_verifier.get_secret_value(),
        )
    )
    if not tokens.refresh_token:
        raise OAuthProviderError("OAuth provider did not return a refresh token")
    return RefreshTokenResponse(
        access_token=tokens.access_token,
        refresh_token=tokens.refresh_token,
        token_type=tokens.token_type,
        expires_in=tokens.expires_in,
    )
