"""Integration tests for paginated media listing."""

from typing import cast
from uuid import UUID, uuid4

import httpx
import pytest

pytestmark = pytest.mark.integration

USER_ID = UUID("00000000-0000-0000-0000-000000000099")
AUTH_HEADERS = {"Authorization": "Bearer valid-access-token"}


async def create_media(client: httpx.AsyncClient, name: str) -> dict[str, object]:
    response = await client.post(
        "/api/v1/media",
        headers=AUTH_HEADERS,
        json={
            "name": name,
            "media_type": "IMAGE",
            "mime_type": "image/png",
            "storage_path": f"users/{USER_ID}/{uuid4().hex}/{name}.png",
            "file_size": 512,
        },
    )
    assert response.status_code == 201
    return cast(dict[str, object], response.json())


async def test_list_media_returns_pagination_metadata_and_media_urls(
    client: httpx.AsyncClient,
) -> None:
    created = [await create_media(client, f"Asset {index}") for index in range(3)]

    first_page = await client.get(
        "/api/v1/media",
        headers=AUTH_HEADERS,
        params={"page": 1, "limit": 2},
    )
    second_page = await client.get(
        "/api/v1/media",
        headers=AUTH_HEADERS,
        params={"page": 2, "limit": 2},
    )

    assert first_page.status_code == second_page.status_code == 200
    first_body = first_page.json()
    second_body = second_page.json()
    assert first_body["total_items"] == 3
    assert first_body["total_pages"] == 2
    assert first_body["has_next"] is True
    assert first_body["has_prev"] is False
    assert second_body["has_next"] is False
    assert second_body["has_prev"] is True
    assert all(
        item["media_url"].startswith("https://project.supabase.co/") for item in first_body["items"]
    )
    assert all(item["thumbnail_url"] is None for item in first_body["items"])
    returned_ids = {item["id"] for item in first_body["items"] + second_body["items"]}
    assert returned_ids == {item["id"] for item in created}


async def test_list_media_filters_by_name_case_insensitively(
    client: httpx.AsyncClient,
) -> None:
    await create_media(client, "Lobby Banner")
    await create_media(client, "Lobby Poster")
    await create_media(client, "Kitchen Menu")

    response = await client.get(
        "/api/v1/media",
        headers=AUTH_HEADERS,
        params={"filter_by_name": "lObBy"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total_items"] == 2
    assert {item["name"] for item in body["items"]} == {
        "Lobby Banner",
        "Lobby Poster",
    }


async def test_list_media_searches_filename_and_returns_usage_aggregates(
    client: httpx.AsyncClient,
) -> None:
    first = await create_media(client, "Summer Campaign")
    second = await create_media(client, "Other Asset")
    playlist = await client.post(
        "/api/v1/playlists",
        headers=AUTH_HEADERS,
        json={
            "name": "Summer ads",
            "items": [
                {"media_asset_id": first["id"], "position": 1},
                {"media_asset_id": second["id"], "position": 2},
            ],
        },
    )
    assert playlist.status_code == 201

    filename_response = await client.get(
        "/api/v1/media",
        headers=AUTH_HEADERS,
        params={"filter_by_name": "Summer Campaign.png"},
    )
    in_use_response = await client.get(
        "/api/v1/media", headers=AUTH_HEADERS, params={"in_use": "true"}
    )
    unused_response = await client.get(
        "/api/v1/media", headers=AUTH_HEADERS, params={"in_use": "false"}
    )

    assert filename_response.status_code == 200
    assert [item["id"] for item in filename_response.json()["items"]] == [first["id"]]
    assert in_use_response.status_code == unused_response.status_code == 200
    in_use_assets = {item["id"]: item for item in in_use_response.json()["items"]}
    assert in_use_assets[first["id"]]["playlist_count"] == 1
    assert in_use_assets[second["id"]]["playlist_count"] == 1
    assert unused_response.json()["items"] == []


@pytest.mark.parametrize(
    ("params", "expected_names"),
    [
        ({"media_type": "IMAGE", "sort": "name_asc"}, ["A Asset", "B Asset"]),
        ({"media_type": "VIDEO"}, []),
    ],
)
async def test_list_media_filters_type_and_sorts_results(
    client: httpx.AsyncClient,
    params: dict[str, str],
    expected_names: list[str],
) -> None:
    await create_media(client, "B Asset")
    await create_media(client, "A Asset")

    response = await client.get("/api/v1/media", headers=AUTH_HEADERS, params=params)

    assert response.status_code == 200
    assert [item["name"] for item in response.json()["items"]] == expected_names


async def test_list_media_requires_authentication(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/v1/media")

    assert response.status_code == 401


@pytest.mark.parametrize("params", [{"page": 0}, {"limit": 0}, {"limit": 101}])
async def test_list_media_rejects_invalid_pagination_parameters(
    client: httpx.AsyncClient,
    params: dict[str, int],
) -> None:
    response = await client.get(
        "/api/v1/media",
        headers=AUTH_HEADERS,
        params=params,
    )

    assert response.status_code == 422
