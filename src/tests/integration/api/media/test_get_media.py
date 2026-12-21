"""Integration tests for retrieving an owned media asset."""

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from drivers.database.models.media_asset import MediaAssetModel

pytestmark = pytest.mark.integration


async def test_get_media_returns_media_asset_with_readable_url(
    client: httpx.AsyncClient,
    integration_session: AsyncSession,
) -> None:
    created = await client.post(
        "/api/v1/media",
        headers={"Authorization": "Bearer valid-access-token"},
        json={
            "name": "Lobby video",
            "media_type": "VIDEO",
            "mime_type": "video/mp4",
            "storage_path": "users/00000000-0000-0000-0000-000000000099/get-test/video.mp4",
            "file_size": 1024,
            "duration_seconds": 45,
        },
    )
    media_id = created.json()["id"]
    model = await integration_session.scalar(
        select(MediaAssetModel).where(MediaAssetModel.id == media_id)
    )
    assert model is not None
    model.thumbnail_path = "users/00000000-0000-0000-0000-000000000099/get-test/thumbnail.jpg"
    await integration_session.commit()

    response = await client.get(
        f"/api/v1/media/{media_id}",
        headers={"Authorization": "Bearer valid-access-token"},
    )

    assert response.status_code == 200
    assert response.json()["id"] == media_id
    assert response.json()["updated_at"]
    assert response.json()["media_url"] == (
        "https://project.supabase.co/storage/v1/object/public/media/"
        "users/00000000-0000-0000-0000-000000000099/get-test/video.mp4"
    )
    assert response.json()["thumbnail_url"] == (
        "https://project.supabase.co/storage/v1/object/public/media/"
        "users/00000000-0000-0000-0000-000000000099/get-test/thumbnail.jpg"
    )
    assert response.json()["playlists"] == []
    assert response.json()["screens"] == []
    assert response.json()["analytics"] == {
        "total_plays": 0,
        "weekly_growth_percentage": None,
        "last_played_at": None,
        "last_played_screen_name": None,
    }


async def test_get_media_returns_not_found_for_unknown_asset(
    client: httpx.AsyncClient,
) -> None:
    response = await client.get(
        "/api/v1/media/00000000-0000-0000-0000-000000000123",
        headers={"Authorization": "Bearer valid-access-token"},
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "MEDIA_NOT_FOUND"


async def test_get_media_requires_authentication(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/v1/media/00000000-0000-0000-0000-000000000123")

    assert response.status_code == 401
