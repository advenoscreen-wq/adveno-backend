"""Unit tests for authentication request schemas."""

import pytest
from pydantic import ValidationError

from drivers.schemas.auth import OAuthHandoffExchangeRequest


def test_oauth_handoff_request_accepts_valid_pkce_verifier() -> None:
    verifier = "A" * 43

    request = OAuthHandoffExchangeRequest(
        handoff_code="handoff-code-value-long-enough",
        code_verifier=verifier,
    )

    assert request.code_verifier.get_secret_value() == verifier


def test_oauth_handoff_request_rejects_invalid_pkce_verifier_characters() -> None:
    with pytest.raises(ValidationError):
        OAuthHandoffExchangeRequest(
            handoff_code="handoff-code-value-long-enough",
            code_verifier=f"{'A' * 42}!",
        )


def test_oauth_handoff_request_rejects_pkce_verifier_outside_length_bounds() -> None:
    with pytest.raises(ValidationError):
        OAuthHandoffExchangeRequest(
            handoff_code="handoff-code-value-long-enough",
            code_verifier="A" * 42,
        )
