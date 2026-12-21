"""Authentication use-case commands."""

from dataclasses import dataclass
from uuid import UUID

from application.dtos.oauth import OAuthPlatform


@dataclass(frozen=True)
class GoogleSigninCommand:
    """Request a Google OAuth authorization URL."""

    platform: OAuthPlatform
    provider_callback_uri: str
    handoff_challenge: str | None = None


@dataclass(frozen=True)
class GoogleCallbackCommand:
    """Complete Google OAuth using the state and authorization code."""

    code: str
    state: str


@dataclass(frozen=True)
class RefreshTokenCommand:
    """Refresh a Supabase Auth session using its refresh token."""

    refresh_token: str


@dataclass(frozen=True)
class ExchangeOAuthHandoffCommand:
    """Redeem a mobile OAuth handoff using its PKCE verifier."""

    handoff_code: str
    code_verifier: str


@dataclass(frozen=True)
class LogoutSessionCommand:
    """Revoke the session identified by a refresh token."""

    refresh_token: str | None


@dataclass(frozen=True)
class LogoutAllSessionsCommand:
    """Revoke all refresh sessions owned by the authenticated user."""

    user_id: UUID
