"""Integration tests for recent playback history."""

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


async def test_recent_playback_is_scoped_by_current_screen_owner(
    client: httpx.AsyncClient, integration_session: AsyncSession
) -> None:
    screen = await SqlAlchemyScreenRepository(integration_session).save(
        Screen(user_id=ADMIN_ID, name="Reception TV")
    )
    event_id = uuid4()
    integration_session.add(
        ScreenPlaybackEventModel(
            event_id=event_id,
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
        "/api/v1/dashboard/recent-playback?limit=5",
        headers={"Authorization": "Bearer valid-access-token"},
    )

    assert response.status_code == 200
    [item] = response.json()["items"]
    assert item["event_id"] == str(event_id)
    assert item["screen_id"] == str(screen.id)
    assert item["played_complete_at"] is None
    assert item["completion_status"] == "INCOMPLETE"
