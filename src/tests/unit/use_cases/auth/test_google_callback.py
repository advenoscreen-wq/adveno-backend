"""Unit tests for completing Google OAuth callbacks."""

import json
from unittest.mock import Mock
from uuid import UUID

import pytest

from application.dtos.oauth import OAuthPlatform, OAuthUserInfo
from application.exceptions.oauth import InvalidOAuthStateError, OAuthProviderError
from application.use_cases.auth.commands import GoogleCallbackCommand
from application.use_cases.auth.google_callback_use_case import GoogleCallbackUseCase
from application.use_cases.auth.refresh_token_hash import hash_refresh_token
from domain import User


@pytest.mark.asyncio
async def test_google_callback_consumes_web_state_and_persists_session(
    google_callback_use_case: GoogleCallbackUseCase,
    cache_service: Mock,
    oauth_provider: Mock,
    user_repo: Mock,
    user_session_repo: Mock,
) -> None:
    state = "web-state"
    verifier = "test-verifier"
    cache_service.pop.return_value = json.dumps(
        {"state": state, "platform": "WEB", "code_verifier": verifier}
    )

    result = await google_callback_use_case(GoogleCallbackCommand(code="auth-code", state=state))

    assert result.platform is OAuthPlatform.WEB
    assert result.refresh_token == "refresh"
    oauth_provider.exchange_code.assert_awaited_once_with("auth-code", code_verifier=verifier)
    oauth_provider.get_user_info.assert_awaited_once_with("access")
    user_repo.save.assert_awaited_once()
    saved_user = user_repo.save.await_args.args[0]
    assert saved_user.id == UUID("00000000-0000-0000-0000-000000000001")
    cache_service.pop.assert_awaited_once_with(f"oauth:state:{state}")
    saved_session = user_session_repo.save.await_args.args[0]
    assert saved_session.user_id == saved_user.id
    assert saved_session.refresh_token_hash == hash_refresh_token("refresh")
    assert saved_session.refresh_token_hash != "refresh"
    assert (saved_session.expires_at - saved_session.created_at).total_seconds() == 3600


@pytest.mark.asyncio
async def test_mobile_google_callback_creates_short_lived_handoff(
    google_callback_use_case: GoogleCallbackUseCase,
    cache_service: Mock,
    user_session_repo: Mock,
) -> None:
    state = "mobile-state"
    cache_service.pop.return_value = json.dumps(
        {
            "state": state,
            "platform": "FLUTTER_MOBILE",
            "code_verifier": "server-pkce-verifier",
            "handoff_challenge": "a" * 43,
        }
    )

    result = await google_callback_use_case(
        GoogleCallbackCommand(code="authorization-code", state=state)
    )

    assert result.handoff_code
    assert result.platform is OAuthPlatform.FLUTTER_MOBILE
    assert result.refresh_token == "refresh"
    user_session = user_session_repo.save.await_args.args[0]
    assert user_session.refresh_token_hash == hash_refresh_token("refresh")
    cache_service.set.assert_awaited_once()
    handoff_key, serialized_handoff = cache_service.set.await_args.args
    assert handoff_key.startswith("oauth:handoff:")
    assert result.handoff_code not in handoff_key
    assert json.loads(serialized_handoff)["code_challenge"] == "a" * 43
    assert cache_service.set.await_args.kwargs["ttl_seconds"] == 60


@pytest.mark.asyncio
async def test_google_callback_updates_existing_application_user(
    google_callback_use_case: GoogleCallbackUseCase,
    cache_service: Mock,
    user_repo: Mock,
) -> None:
    state = "existing-user-state"
    user_id = UUID("00000000-0000-0000-0000-000000000001")
    existing_user = User(id=user_id, is_active=False)
    user_repo.get_by_id.return_value = existing_user
    cache_service.pop.return_value = json.dumps(
        {"state": state, "platform": "WEB", "code_verifier": "test-verifier"}
    )

    await google_callback_use_case(GoogleCallbackCommand(code="auth-code", state=state))

    user_repo.update.assert_awaited_once_with(existing_user)
    assert not existing_user.is_active
    user_repo.save.assert_not_awaited()


@pytest.mark.asyncio
async def test_google_callback_rejects_missing_state(
    google_callback_use_case: GoogleCallbackUseCase,
    cache_service: Mock,
    oauth_provider: Mock,
) -> None:
    cache_service.pop.return_value = None

    with pytest.raises(InvalidOAuthStateError):
        await google_callback_use_case(GoogleCallbackCommand(code="auth-code", state="unknown"))

    oauth_provider.exchange_code.assert_not_awaited()


@pytest.mark.asyncio
async def test_google_callback_rejects_replayed_state(
    google_callback_use_case: GoogleCallbackUseCase,
    cache_service: Mock,
    oauth_provider: Mock,
) -> None:
    state = "single-use-state"
    cache_service.pop.side_effect = [
        json.dumps({"state": state, "platform": "WEB", "code_verifier": "verifier"}),
        None,
    ]
    command = GoogleCallbackCommand(code="auth-code", state=state)

    await google_callback_use_case(command)
    with pytest.raises(InvalidOAuthStateError):
        await google_callback_use_case(command)

    oauth_provider.exchange_code.assert_awaited_once_with("auth-code", code_verifier="verifier")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "attempt",
    [
        "not-json",
        json.dumps(["not", "an", "object"]),
        json.dumps({"state": "different", "platform": "WEB", "code_verifier": "v"}),
        json.dumps({"state": "state", "platform": "UNKNOWN", "code_verifier": "v"}),
        json.dumps({"state": "state", "platform": "WEB", "code_verifier": ""}),
        json.dumps(
            {
                "state": "state",
                "platform": "WEB",
                "code_verifier": "v",
                "handoff_challenge": "a" * 43,
            }
        ),
    ],
)
async def test_google_callback_rejects_invalid_cached_platform_state(
    google_callback_use_case: GoogleCallbackUseCase,
    cache_service: Mock,
    oauth_provider: Mock,
    attempt: str,
) -> None:
    cache_service.pop.return_value = attempt
    state = "state"

    with pytest.raises(InvalidOAuthStateError):
        await google_callback_use_case(GoogleCallbackCommand(code="auth-code", state=state))

    oauth_provider.exchange_code.assert_not_awaited()


@pytest.mark.asyncio
async def test_google_callback_rejects_invalid_provider_user_id(
    google_callback_use_case: GoogleCallbackUseCase,
    cache_service: Mock,
    oauth_provider: Mock,
    user_repo: Mock,
) -> None:
    cache_service.pop.return_value = json.dumps(
        {"state": "state", "platform": "WEB", "code_verifier": "verifier"}
    )
    oauth_provider.get_user_info.return_value = OAuthUserInfo(
        provider_user_id="invalid-uuid",
        email="user@example.com",
        email_verified=True,
    )

    with pytest.raises(OAuthProviderError, match="invalid user ID"):
        await google_callback_use_case(GoogleCallbackCommand(code="auth-code", state="state"))

    user_repo.get_by_id.assert_not_awaited()
    user_repo.save.assert_not_awaited()
    user_repo.update.assert_not_awaited()
