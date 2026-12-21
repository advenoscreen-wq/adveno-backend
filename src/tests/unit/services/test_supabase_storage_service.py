"""Unit tests for the Supabase Storage adapter using mocked HTTP responses."""

from pathlib import Path

import httpx
import pytest

from adapters.services.storage.supabase_storage_service import SupabaseStorageService
from application.exceptions.storage import StorageServiceError


@pytest.mark.asyncio
async def test_upload_file_sends_jpeg_with_owner_token_and_upsert(tmp_path: Path) -> None:
    captured_request: httpx.Request | None = None

    def respond(request: httpx.Request) -> httpx.Response:
        nonlocal captured_request
        captured_request = request
        return httpx.Response(200)

    source = tmp_path / "thumbnail.jpg"
    source.write_bytes(b"jpeg")
    service = SupabaseStorageService(
        supabase_url="https://example.supabase.co",
        supabase_anon_key="anon-key",
        transport=httpx.MockTransport(respond),
    )

    await service.upload_file(
        bucket="media",
        object_path="users/user-id/media-id/thumb.jpg",
        source=source,
        mime_type="image/jpeg",
        access_token="owner-token",
        upsert=True,
    )

    assert captured_request is not None
    assert captured_request.method == "POST"
    assert captured_request.headers["content-type"] == "image/jpeg"
    assert captured_request.headers["authorization"] == "Bearer owner-token"
    assert captured_request.headers["x-upsert"] == "true"
    assert await captured_request.aread() == b"jpeg"


def test_get_public_url_builds_url_from_bucket_and_object_path() -> None:
    service = SupabaseStorageService(
        supabase_url="https://example.supabase.co/",
        supabase_anon_key="anon-key",
    )

    url = service.get_public_url(
        bucket="adveno",
        object_path="users/user-id/folder/image one.png",
    )

    assert url == (
        "https://example.supabase.co/storage/v1/object/public/adveno/"
        "users/user-id/folder/image%20one.png"
    )


@pytest.mark.asyncio
async def test_create_signed_upload_url_returns_supabase_upload_url() -> None:
    captured_request: httpx.Request | None = None

    def respond(request: httpx.Request) -> httpx.Response:
        nonlocal captured_request
        captured_request = request
        return httpx.Response(
            200,
            json={"url": "/object/upload/sign/media/folder/image%20one.png?token=upload-token"},
        )

    service = SupabaseStorageService(
        supabase_url="https://example.supabase.co",
        supabase_anon_key="anon-key",
        transport=httpx.MockTransport(respond),
    )

    signed_url = await service.create_signed_upload_url(
        bucket="media",
        object_path="folder/image one.png",
        access_token="user-access-token",
    )

    assert signed_url == (
        "https://example.supabase.co/storage/v1"
        "/object/upload/sign/media/folder/image%20one.png?token=upload-token"
    )
    assert captured_request is not None
    assert captured_request.method == "POST"
    assert captured_request.url.raw_path == (
        b"/storage/v1/object/upload/sign/media/folder/image%20one.png"
    )
    assert captured_request.headers["apikey"] == "anon-key"
    assert captured_request.headers["authorization"] == "Bearer user-access-token"


@pytest.mark.asyncio
async def test_create_signed_upload_url_builds_url_from_storage_token() -> None:
    service = SupabaseStorageService(
        supabase_url="https://example.supabase.co/",
        supabase_anon_key="anon-key",
        transport=httpx.MockTransport(lambda _: httpx.Response(200, json={"token": "token value"})),
    )

    signed_url = await service.create_signed_upload_url(
        bucket="media",
        object_path="image.png",
        access_token="user-access-token",
    )

    assert signed_url == (
        "https://example.supabase.co/storage/v1/object/upload/sign/media/image.png"
        "?token=token+value"
    )


@pytest.mark.asyncio
async def test_create_signed_upload_url_requests_upsert_when_replacing_object() -> None:
    captured_request: httpx.Request | None = None

    def respond(request: httpx.Request) -> httpx.Response:
        nonlocal captured_request
        captured_request = request
        return httpx.Response(200, json={"token": "upload-token"})

    service = SupabaseStorageService(
        supabase_url="https://example.supabase.co",
        supabase_anon_key="anon-key",
        transport=httpx.MockTransport(respond),
    )

    await service.create_signed_upload_url(
        bucket="media",
        object_path="users/user-id/object.png",
        access_token="user-access-token",
        upsert=True,
    )

    assert captured_request is not None
    assert captured_request.read() == b'{"upsert":true}'


@pytest.mark.asyncio
async def test_create_signed_upload_url_maps_provider_failure() -> None:
    service = SupabaseStorageService(
        supabase_url="https://example.supabase.co",
        supabase_anon_key="anon-key",
        transport=httpx.MockTransport(lambda _: httpx.Response(403)),
    )

    with pytest.raises(StorageServiceError):
        await service.create_signed_upload_url(
            bucket="media",
            object_path="image.png",
            access_token="user-access-token",
        )


@pytest.mark.parametrize("object_path", ["", "/image.png", "../image.png", "folder//image.png"])
@pytest.mark.asyncio
async def test_create_signed_upload_url_rejects_invalid_object_path(
    object_path: str,
) -> None:
    service = SupabaseStorageService(
        supabase_url="https://example.supabase.co",
        supabase_anon_key="anon-key",
    )

    with pytest.raises(ValueError, match="object_path"):
        await service.create_signed_upload_url(
            bucket="media",
            object_path=object_path,
            access_token="user-access-token",
        )


@pytest.mark.asyncio
async def test_inspect_object_streams_and_hashes_uploaded_png() -> None:
    png = (
        b"\x89PNG\r\n\x1a\n"
        + b"\x00\x00\x00\rIHDR"
        + (3).to_bytes(4, "big")
        + (2).to_bytes(4, "big")
    )
    service = SupabaseStorageService(
        supabase_url="https://example.supabase.co",
        supabase_anon_key="anon-key",
        transport=httpx.MockTransport(lambda _: httpx.Response(200, content=png)),
    )

    result = await service.inspect_object(
        bucket="media", object_path="users/u/a/image.png", max_size=50 * 1024 * 1024
    )

    import hashlib

    assert result.size == len(png)
    assert result.mime_type == "image/png"
    assert result.checksum == hashlib.sha256(png).hexdigest()
    assert (result.width, result.height) == (3, 2)


@pytest.mark.asyncio
async def test_inspect_object_reports_missing_uploaded_object() -> None:
    from application.exceptions.storage import UploadedObjectNotFoundError

    service = SupabaseStorageService(
        supabase_url="https://example.supabase.co",
        supabase_anon_key="anon-key",
        transport=httpx.MockTransport(lambda _: httpx.Response(404)),
    )

    with pytest.raises(UploadedObjectNotFoundError):
        await service.inspect_object(
            bucket="media", object_path="users/u/a/missing.png", max_size=50 * 1024 * 1024
        )


@pytest.mark.asyncio
async def test_delete_object_uses_owner_token_and_storage_remove_api() -> None:
    captured_request: httpx.Request | None = None

    def respond(request: httpx.Request) -> httpx.Response:
        nonlocal captured_request
        captured_request = request
        return httpx.Response(200, json={"data": []})

    service = SupabaseStorageService(
        supabase_url="https://example.supabase.co",
        supabase_anon_key="anon-key",
        transport=httpx.MockTransport(respond),
    )
    await service.delete_object(
        bucket="media",
        object_path="users/u/a/image.png",
        access_token="access-token",
    )

    assert captured_request is not None
    assert captured_request.method == "DELETE"
    assert captured_request.url.path == "/storage/v1/object/media"
    assert captured_request.headers["Authorization"] == "Bearer access-token"
    assert captured_request.read() == b'{"prefixes":["users/u/a/image.png"]}'
