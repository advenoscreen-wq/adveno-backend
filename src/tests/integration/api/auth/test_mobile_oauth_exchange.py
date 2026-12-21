"""Integration tests for mobile OAuth handoff exchange and replay prevention."""

import base64
import hashlib
import json

import httpx
import pytest

from adapters.services.redis_cache_service import RedisCacheService
from application.use_cases.auth.handoff_code import hash_handoff_code

pytestmark = pytest.mark.integration
HANDOFF_CODE = "mobile-one-time-handoff-code"
CODE_VERIFIER = "mobile-client-verifier-012345678901234567890"


def _code_challenge(verifier: str) -> str:
    return (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest())
        .rstrip(b"=")
        .decode("ascii")
    )


async def test_mobile_exchange_retains_handoff_after_wrong_verifier_then_consumes_once(
    client: httpx.AsyncClient,
    redis_service: RedisCacheService,
) -> None:
    payload = {
        "code_challenge": _code_challenge(CODE_VERIFIER),
        "access_token": "mobile-access-token",
        "refresh_token": "mobile-refresh-token",
        "token_type": "bearer",
        "expires_in": 3600,
        "scope": None,
    }
    await redis_service.set(
        f"oauth:handoff:{hash_handoff_code(HANDOFF_CODE)}",
        json.dumps(payload),
        ttl_seconds=60,
    )

    invalid = await client.post(
        "/api/v1/auth/google/mobile/exchange",
        json={"handoff_code": HANDOFF_CODE, "code_verifier": "z" * 43},
    )
    assert invalid.status_code == 400
    assert invalid.json()["error"]["code"] == "INVALID_OAUTH_HANDOFF"

    success = await client.post(
        "/api/v1/auth/google/mobile/exchange",
        json={"handoff_code": HANDOFF_CODE, "code_verifier": CODE_VERIFIER},
    )
    assert success.status_code == 200
    assert success.json() == {
        "access_token": "mobile-access-token",
        "refresh_token": "mobile-refresh-token",
        "token_type": "bearer",
        "expires_in": 3600,
    }

    replay = await client.post(
        "/api/v1/auth/google/mobile/exchange",
        json={"handoff_code": HANDOFF_CODE, "code_verifier": CODE_VERIFIER},
    )
    assert replay.status_code == 400
    assert replay.json()["error"]["code"] == "INVALID_OAUTH_HANDOFF"
