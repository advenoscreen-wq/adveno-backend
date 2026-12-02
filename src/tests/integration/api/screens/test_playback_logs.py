"""Integration tests for the screen playback log endpoint."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from adapters.repositories.screen_playback_event_repository import (
    SqlAlchemyScreenPlaybackEventRepository,
)
from adapters.repositories.screen_repository import SqlAlchemyScreenRepository
from domain import Screen, ScreenPlaybackEvent

pytestmark = pytest.mark.integration
USER_ID = UUID("00000000-0000-0000-0000-000000000099")


async def test_playback_logs_return_screen_events_and_summary(
    client: httpx.AsyncClient,
    integration_session: AsyncSession,
) -> None:
    screen = await SqlAlchemyScreenRepository(integration_session).save(
        Screen(user_id=USER_ID, screen_code="LOG-001", name="Playback test")
    )
    now = datetime.now(UTC)
    events = [
        ScreenPlaybackEvent(
            screen_id=screen.id,
            event_id=uuid4(),
            playlist_id=uuid4(),
            playlist_item_id=uuid4(),
            media_asset_id=uuid4(),
            playlist_version=1,
            media_checksum="checksum-one",
            played_at=now - timedelta(minutes=2),
            played_complete_at=now - timedelta(minutes=1),
        ),
        ScreenPlaybackEvent(
            screen_id=screen.id,
            event_id=uuid4(),
            playlist_id=uuid4(),
            playlist_item_id=uuid4(),
            media_asset_id=uuid4(),
            playlist_version=1,
            media_checksum="checksum-two",
            played_at=now,
        ),
    ]
    await SqlAlchemyScreenPlaybackEventRepository(integration_session).save_many_idempotently(
        events
    )
    await integration_session.commit()

    response = await client.get(
        f"/api/v1/screens/{screen.id}/playback-events?period=TODAY&page=1&limit=1",
        headers={"Authorization": "Bearer valid-access-token"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["summary"] == {
        "events_today": 2,
        "completed_events": 1,
        "incomplete_events": 1,
    }
    assert body["total_items"] == 2
    assert body["total_pages"] == 2
    assert body["items"][0]["completion_status"] == "INCOMPLETE"
    assert body["items"][0]["integrity_status"] == "ASSET_UNAVAILABLE"
    assert "screen_name" not in body["items"][0]


async def test_playback_logs_reject_custom_range_without_bounds(
    client: httpx.AsyncClient,
) -> None:
    response = await client.get(
        f"/api/v1/screens/{uuid4()}/playback-events?period=CUSTOM",
        headers={"Authorization": "Bearer valid-access-token"},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_PLAYBACK_LOG_FILTER"
