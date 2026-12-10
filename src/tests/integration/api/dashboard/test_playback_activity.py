"""Integration tests for daily dashboard playback aggregation."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from adapters.repositories.domain_repositories import SqlAlchemyScreenRepository
from domain import Screen
from drivers.database.models.screen_playback_event import ScreenPlaybackEventModel

pytestmark = pytest.mark.integration
ADMIN_ID = UUID("00000000-0000-0000-0000-000000000099")


async def test_activity_counts_owned_events_and_zero_fills_days(
    client: httpx.AsyncClient, integration_session: AsyncSession
) -> None:
    screen = await SqlAlchemyScreenRepository(integration_session).save(
        Screen(user_id=ADMIN_ID, name="Reception TV")
    )
    integration_session.add(
        ScreenPlaybackEventModel(
            event_id=uuid4(),
            screen_id=screen.id,
            playlist_id=uuid4(),
            playlist_item_id=uuid4(),
            media_asset_id=uuid4(),
            playlist_version=1,
            media_checksum="test-checksum",
            played_at=datetime(2026, 11, 30, 12, tzinfo=UTC),
            played_complete_at=None,
        )
    )
    await integration_session.commit()

    response = await client.get(
        "/api/v1/dashboard/playback-activity?from=2026-11-29&to=2026-12-01",
        headers={"Authorization": "Bearer valid-access-token"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "from": "2026-11-29",
        "to": "2026-12-01",
        "items": [
            {
                "bucket_start": "2026-11-29T00:00:00Z",
                "play_count": 0,
                "completed_count": 0,
                "incomplete_count": 0,
            },
            {
                "bucket_start": "2026-11-30T00:00:00Z",
                "play_count": 1,
                "completed_count": 0,
                "incomplete_count": 1,
            },
        ],
    }


async def test_activity_rejects_one_sided_date_range(client: httpx.AsyncClient) -> None:
    response = await client.get(
        "/api/v1/dashboard/playback-activity?from=2026-11-29",
        headers={"Authorization": "Bearer valid-access-token"},
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_DASHBOARD_DATE_RANGE"
