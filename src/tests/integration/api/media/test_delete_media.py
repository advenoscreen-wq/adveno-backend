"""Integration tests for media soft deletion and playlist cleanup."""

from typing import cast
from unittest.mock import Mock
from uuid import UUID

import httpx
import pytest

from application.exceptions.storage import StorageServiceError

pytestmark = pytest.mark.integration

USER_ID = UUID("00000000-0000-0000-0000-000000000099")
AUTH_HEADERS = {"Authorization": "Bearer valid-access-token"}


async def create_media(client: httpx.AsyncClient) -> dict[str, object]:
    response = await client.post(
        "/api/v1/media",
        headers=AUTH_HEADERS,
        json={
            "name": "Delete test image",
            "media_type": "IMAGE",
            "mime_type": "image/png",
            "storage_path": f"users/{USER_ID}/delete-test/image.png",
            "file_size": 2048,
        },
    )
    assert response.status_code == 201
    return cast(dict[str, object], response.json())


async def test_delete_requires_force_for_playlist_media_and_removes_references(
    client: httpx.AsyncClient,
    storage_service: Mock,
) -> None:
    media = await create_media(client)
    playlist = await client.post(
        "/api/v1/playlists",
        headers=AUTH_HEADERS,
        json={
            "name": "Delete test playlist",
            "items": [{"media_asset_id": media["id"], "position": 1}],
        },
    )
    assert playlist.status_code == 201

    refused = await client.delete(f"/api/v1/media/{media['id']}", headers=AUTH_HEADERS)
    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "MEDIA_IN_USE"
    storage_service.delete_object.assert_not_awaited()

    deleted = await client.delete(
        f"/api/v1/media/{media['id']}",
        headers=AUTH_HEADERS,
        params={"force": "true"},
    )

    assert deleted.status_code == 200
    assert deleted.json() == {
        "id": media["id"],
        "deleted": True,
        "affected_playlist_count": 1,
        "affected_screen_count": 0,
    }
    storage_service.delete_object.assert_awaited_once()
    assert (
        await client.get(f"/api/v1/media/{media['id']}", headers=AUTH_HEADERS)
    ).status_code == 404
    updated_playlist = await client.get(
        f"/api/v1/playlists/{playlist.json()['id']}", headers=AUTH_HEADERS
    )
    assert updated_playlist.status_code == 200
    assert updated_playlist.json()["items"] == []


async def test_storage_delete_failure_rolls_back_soft_delete(
    client: httpx.AsyncClient,
    storage_service: Mock,
) -> None:
    media = await create_media(client)
    storage_service.delete_object.side_effect = StorageServiceError()

    response = await client.delete(f"/api/v1/media/{media['id']}", headers=AUTH_HEADERS)

    assert response.status_code == 502
    assert response.json()["error"]["code"] == "STORAGE_SERVICE_ERROR"
    fetched = await client.get(f"/api/v1/media/{media['id']}", headers=AUTH_HEADERS)
    assert fetched.status_code == 200
    assert fetched.json()["status"] == "ACTIVE"
