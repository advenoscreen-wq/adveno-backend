"""Integration tests for dashboard summary counts."""

from uuid import UUID

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from adapters.repositories.domain_repositories import SqlAlchemyScreenRepository
from domain import Screen

pytestmark = pytest.mark.integration
ADMIN_ID = UUID("00000000-0000-0000-0000-000000000099")


async def test_summary_counts_owned_screens_and_returns_empty_resource_counts(
    client: httpx.AsyncClient, integration_session: AsyncSession
) -> None:
    await SqlAlchemyScreenRepository(integration_session).save(
        Screen(user_id=ADMIN_ID, name="Reception TV")
    )
    await integration_session.commit()

    response = await client.get(
        "/api/v1/dashboard/summary", headers={"Authorization": "Bearer valid-access-token"}
    )

    assert response.status_code == 200
    assert response.json() == {
        "total_screens": 1,
        "active_screens": 1,
        "media_assets": 0,
        "playlists": 0,
    }
