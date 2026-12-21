"""Authentication use-case results."""

from dataclasses import dataclass

from application.dtos.oauth import OAuthPlatform, OAuthTokenResult


@dataclass(frozen=True)
class GoogleSigninResult:
    """Generated provider authorization URL."""

    authorization_url: str
    state: str


@dataclass(frozen=True)
class GoogleCallbackResult(OAuthTokenResult):
    """OAuth tokens plus the validated platform and optional mobile handoff code."""

    handoff_code: str | None = None
    platform: OAuthPlatform = OAuthPlatform.WEB
