"""Unit tests for the Google sign-in request use case."""

import base64
import hashlib
import json
from unittest.mock import Mock

import pytest

from application.dtos.oauth import OAuthPlatform
from application.exceptions.oauth import InvalidOAuthHandoffError
from application.use_cases.auth.commands import GoogleSigninCommand
from application.use_cases.auth.google_signin_use_case import GoogleSigninUseCase
from application.use_cases.auth.results import GoogleSigninResult


async def test_google_signin_uses_fixed_provider_callback_and_stores_web_platform(
    google_signin_use_case: GoogleSigninUseCase,
    oauth_provider: Mock,
    cache_service: Mock,
) -> None:
    provider_callback_uri = "http://localhost:8000/api/v1/auth/google/callback"
    result = await google_signin_use_case(
        GoogleSigninCommand(
            platform=OAuthPlatform.WEB,
            provider_callback_uri=provider_callback_uri,
        )
    )

    assert isinstance(result, GoogleSigninResult)
    assert result.authorization_url.startswith("https://provider.example/authorize?")
    provider_args = oauth_provider.get_authorization_url.await_args.kwargs
    assert provider_args["redirect_uri"] == provider_callback_uri
    cache_key, serialized_attempt = cache_service.set.await_args.args
    attempt = json.loads(serialized_attempt)
    assert cache_key == f"oauth:state:{result.state}"
    assert attempt["state"] == result.state
    assert attempt["platform"] == OAuthPlatform.WEB
    assert "redirect_uri" not in attempt
    expected_challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(attempt["code_verifier"].encode("ascii")).digest())
        .rstrip(b"=")
        .decode("ascii")
    )
    assert provider_args["code_challenge"] == expected_challenge
    assert cache_service.set.await_args.kwargs["ttl_seconds"] == 600


async def test_google_signin_stores_mobile_platform_and_pkce_challenge(
    google_signin_use_case: GoogleSigninUseCase,
    cache_service: Mock,
) -> None:
    await google_signin_use_case(
        GoogleSigninCommand(
            platform=OAuthPlatform.FLUTTER_MOBILE,
            provider_callback_uri="https://api.example/callback",
            handoff_challenge="a" * 43,
        )
    )

    attempt = json.loads(cache_service.set.await_args.args[1])
    assert attempt["platform"] == OAuthPlatform.FLUTTER_MOBILE
    assert attempt["handoff_challenge"] == "a" * 43
    assert "handoff_redirect_uri" not in attempt


@pytest.mark.parametrize(
    "command",
    [
        GoogleSigninCommand(
            platform=OAuthPlatform.FLUTTER_MOBILE,
            provider_callback_uri="https://api.example/callback",
        ),
        GoogleSigninCommand(
            platform=OAuthPlatform.WEB,
            provider_callback_uri="https://api.example/callback",
            handoff_challenge="a" * 43,
        ),
    ],
)
async def test_google_signin_rejects_inconsistent_platform_handoff(
    google_signin_use_case: GoogleSigninUseCase,
    cache_service: Mock,
    command: GoogleSigninCommand,
) -> None:
    with pytest.raises(InvalidOAuthHandoffError):
        await google_signin_use_case(command)

    cache_service.set.assert_not_awaited()
