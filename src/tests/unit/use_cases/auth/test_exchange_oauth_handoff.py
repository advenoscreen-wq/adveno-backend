"""Unit tests for PKCE-protected OAuth handoff redemption."""

import json
from unittest.mock import Mock

import pytest

from application.dtos.oauth import OAuthTokenResult
from application.exceptions.oauth import InvalidOAuthHandoffError
from application.use_cases.auth.commands import ExchangeOAuthHandoffCommand
from application.use_cases.auth.exchange_oauth_handoff_use_case import (
    ExchangeOAuthHandoffUseCase,
)
from application.use_cases.auth.handoff_code import hash_handoff_code
from application.use_cases.auth.pkce import derive_code_challenge

VERIFIER = "a" * 43
HANDOFF_CODE = "one-time-code"


@pytest.mark.asyncio
async def test_exchange_returns_tokens_only_for_the_matching_pkce_verifier(
    exchange_oauth_handoff_use_case: ExchangeOAuthHandoffUseCase,
    cache_service: Mock,
) -> None:
    cache_service.pop_json_field_if_matches.return_value = json.dumps(
        {
            "code_challenge": derive_code_challenge(VERIFIER),
            "access_token": "access",
            "refresh_token": "refresh",
            "token_type": "bearer",
            "expires_in": 3600,
            "scope": None,
        }
    )

    result = await exchange_oauth_handoff_use_case(
        ExchangeOAuthHandoffCommand(HANDOFF_CODE, VERIFIER)
    )

    assert result == OAuthTokenResult("access", "refresh", "bearer", 3600, None)
    cache_service.pop_json_field_if_matches.assert_awaited_once_with(
        f"oauth:handoff:{hash_handoff_code(HANDOFF_CODE)}",
        "code_challenge",
        derive_code_challenge(VERIFIER),
    )


@pytest.mark.asyncio
async def test_exchange_rejects_wrong_verifier_without_consuming_record(
    exchange_oauth_handoff_use_case: ExchangeOAuthHandoffUseCase,
    cache_service: Mock,
) -> None:
    cache_service.pop_json_field_if_matches.return_value = None

    with pytest.raises(InvalidOAuthHandoffError):
        await exchange_oauth_handoff_use_case(ExchangeOAuthHandoffCommand(HANDOFF_CODE, "b" * 43))

    cache_service.pop_json_field_if_matches.assert_awaited_once()


@pytest.mark.asyncio
async def test_exchange_rejects_invalid_verifier_before_redis_lookup(
    exchange_oauth_handoff_use_case: ExchangeOAuthHandoffUseCase,
    cache_service: Mock,
) -> None:
    with pytest.raises(InvalidOAuthHandoffError):
        await exchange_oauth_handoff_use_case(ExchangeOAuthHandoffCommand(HANDOFF_CODE, "short"))

    cache_service.pop_json_field_if_matches.assert_not_awaited()
