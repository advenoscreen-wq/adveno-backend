"""Redis integration coverage for the application cache adapter."""

import asyncio
import json

import pytest

from adapters.services.redis_cache_service import RedisCacheService


@pytest.mark.integration
async def test_redis_cache_set(redis_service: RedisCacheService) -> None:
    await redis_service.set("set-key", "value", ttl_seconds=60)

    assert await redis_service.get("set-key") == "value"


@pytest.mark.integration
async def test_redis_cache_get_missing_value(redis_service: RedisCacheService) -> None:
    assert await redis_service.get("missing-key") is None


@pytest.mark.integration
async def test_redis_cache_delete(redis_service: RedisCacheService) -> None:
    await redis_service.set("delete-key", "value", ttl_seconds=60)

    await redis_service.delete("delete-key")

    assert await redis_service.get("delete-key") is None


@pytest.mark.integration
async def test_redis_cache_pop_consumes_value_once(redis_service: RedisCacheService) -> None:
    await redis_service.set("pop-key", "value", ttl_seconds=60)

    assert await redis_service.pop("pop-key") == "value"
    assert await redis_service.pop("pop-key") is None


@pytest.mark.integration
async def test_redis_cache_handoff_mismatch_does_not_consume_value(
    redis_service: RedisCacheService,
) -> None:
    record = json.dumps({"code_challenge": "expected", "access_token": "secret"})
    await redis_service.set("handoff-key", record, ttl_seconds=60)

    assert (
        await redis_service.pop_json_field_if_matches("handoff-key", "code_challenge", "incorrect")
        is None
    )
    assert await redis_service.get("handoff-key") == record


@pytest.mark.integration
async def test_redis_cache_handoff_can_be_consumed_only_once_concurrently(
    redis_service: RedisCacheService,
) -> None:
    record = json.dumps({"code_challenge": "expected", "access_token": "secret"})
    await redis_service.set("handoff-key", record, ttl_seconds=60)

    results = await asyncio.gather(
        redis_service.pop_json_field_if_matches("handoff-key", "code_challenge", "expected"),
        redis_service.pop_json_field_if_matches("handoff-key", "code_challenge", "expected"),
    )

    assert results.count(record) == 1
    assert results.count(None) == 1
