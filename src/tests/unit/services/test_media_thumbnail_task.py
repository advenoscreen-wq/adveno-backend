"""Tests for best-effort thumbnail task validation and persistence."""

import asyncio
from pathlib import Path
from unittest.mock import AsyncMock, Mock
from uuid import UUID

import pytest

from adapters.services.media_thumbnail_task import GenerateMediaThumbnailTask
from domain import MediaAsset
from domain.value_object import MediaStatus, MediaType

USER_ID = UUID("00000000-0000-0000-0000-000000000001")
MEDIA_ID = UUID("00000000-0000-0000-0000-000000000002")
CHECKSUM = "a" * 64


class SessionContext:
    async def __aenter__(self) -> object:
        return Session()

    async def __aexit__(self, *args: object) -> None:
        return None


class Session:
    async def commit(self) -> None:
        return None

    async def rollback(self) -> None:
        return None


def make_media(**overrides: object) -> MediaAsset:
    values: dict[str, object] = {
        "id": MEDIA_ID,
        "user_id": USER_ID,
        "name": "Trailer",
        "media_type": MediaType.VIDEO,
        "mime_type": "video/mp4",
        "storage_path": f"users/{USER_ID}/{MEDIA_ID}/video.mp4",
        "file_size": 128,
        "checksum": CHECKSUM,
        "duration_seconds": 10,
    }
    values.update(overrides)
    return MediaAsset(**values)  # type: ignore[arg-type]


def make_task(
    monkeypatch: pytest.MonkeyPatch,
    media: MediaAsset | None,
    *,
    current: bool = True,
) -> tuple[GenerateMediaThumbnailTask, Mock, Mock, AsyncMock, Mock]:
    from adapters.repositories.media_asset_repository import SqlAlchemyMediaAssetRepository

    get_media = AsyncMock(return_value=media)
    persist = AsyncMock(return_value=current)
    monkeypatch.setattr(SqlAlchemyMediaAssetRepository, "get_by_id", get_media)
    monkeypatch.setattr(SqlAlchemyMediaAssetRepository, "set_thumbnail_path_if_current", persist)

    storage = Mock()
    temporary_directories: list[Path] = []

    async def download(*, destination: Path, **kwargs: object) -> None:
        temporary_directories.append(destination.parent)
        await asyncio.to_thread(destination.write_bytes, b"video")

    async def upload(*, source: Path, **kwargs: object) -> None:
        assert await asyncio.to_thread(source.read_bytes) == b"jpeg"

    storage.download_object_to_file = AsyncMock(side_effect=download)
    storage.temporary_directories = temporary_directories
    storage.upload_file = AsyncMock(side_effect=upload)
    storage.delete_object = AsyncMock()
    generator = Mock()

    async def generate(*, thumbnail_path: Path, **kwargs: object) -> None:
        await asyncio.to_thread(thumbnail_path.write_bytes, b"jpeg")

    generator.generate = AsyncMock(side_effect=generate)
    factory = Mock(side_effect=lambda: SessionContext())
    task = GenerateMediaThumbnailTask(
        session_factory=factory,
        storage_service=storage,
        generator=generator,
        bucket="media",
    )
    return task, storage, generator, persist, factory


@pytest.mark.asyncio
async def test_task_generates_uploads_and_persists_thumbnail(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    task, storage, generator, persist, factory = make_task(monkeypatch, make_media())

    await task(MEDIA_ID, CHECKSUM, "user-secret")

    storage.download_object_to_file.assert_awaited_once()
    generator.generate.assert_awaited_once()
    storage.upload_file.assert_awaited_once()
    upload_args = storage.upload_file.await_args.kwargs
    assert upload_args["mime_type"] == "image/jpeg"
    assert upload_args["object_path"] == (f"users/{USER_ID}/{MEDIA_ID}/thumbnails/{CHECKSUM}.jpg")
    persist.assert_awaited_once_with(
        MEDIA_ID,
        checksum=CHECKSUM,
        thumbnail_path=upload_args["object_path"],
    )
    assert factory.call_count == 2
    assert not await asyncio.to_thread(storage.temporary_directories[0].exists)


@pytest.mark.asyncio
async def test_task_skips_missing_inactive_or_outdated_video(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for media in (
        None,
        make_media(status=MediaStatus.DELETED),
        make_media(media_type=MediaType.IMAGE),
        make_media(checksum="b" * 64),
    ):
        task, storage, generator, persist, _ = make_task(monkeypatch, media)
        await task(MEDIA_ID, CHECKSUM, "user-secret")
        storage.download_object_to_file.assert_not_awaited()
        generator.generate.assert_not_awaited()
        persist.assert_not_awaited()


@pytest.mark.asyncio
async def test_task_removes_uploaded_object_if_video_changed_during_generation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    task, storage, _, persist, _ = make_task(monkeypatch, make_media(), current=False)

    await task(MEDIA_ID, CHECKSUM, "user-secret")

    persist.assert_awaited_once()
    storage.delete_object.assert_awaited_once_with(
        bucket="media",
        object_path=f"users/{USER_ID}/{MEDIA_ID}/thumbnails/{CHECKSUM}.jpg",
        access_token="user-secret",
    )


@pytest.mark.asyncio
async def test_task_keeps_media_valid_when_thumbnail_upload_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    task, storage, _, persist, _ = make_task(monkeypatch, make_media())
    storage.upload_file.side_effect = RuntimeError("upload failed")

    await task(MEDIA_ID, CHECKSUM, "user-secret")

    persist.assert_not_awaited()
