"""Tests for bounded FFmpeg thumbnail extraction."""

from pathlib import Path
from unittest.mock import AsyncMock, Mock

import pytest

from adapters.services.media_thumbnail_generator import MediaThumbnailGenerator


@pytest.mark.asyncio
async def test_generator_requests_one_non_upscaled_jpeg_frame(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    video_path = tmp_path / "video.webm"
    thumbnail_path = tmp_path / "thumbnail.jpg"
    video_path.write_bytes(b"video")
    process = AsyncMock()
    process.wait = AsyncMock(return_value=0)

    async def create_process(*args: object, **kwargs: object) -> AsyncMock:
        thumbnail_path.write_bytes(b"jpeg")
        return process

    create_process_mock = AsyncMock(side_effect=create_process)
    monkeypatch.setattr(
        "adapters.services.media_thumbnail_generator.asyncio.create_subprocess_exec",
        create_process_mock,
    )

    await MediaThumbnailGenerator().generate(
        video_path=video_path,
        thumbnail_path=thumbnail_path,
    )

    call = create_process_mock.await_args
    assert call is not None
    args = call.args
    assert args[0] == "ffmpeg"
    assert "thumbnail=50,scale=w='min(480,iw)':h=-2" in args
    assert args[args.index("-frames:v") + 1] == "1"
    assert args[-1] == str(thumbnail_path)
    assert thumbnail_path.read_bytes() == b"jpeg"


@pytest.mark.asyncio
async def test_generator_raises_when_ffmpeg_times_out(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    process = AsyncMock()
    process.wait = AsyncMock(side_effect=[TimeoutError(), 0])
    process.kill = Mock()
    monkeypatch.setattr(
        "adapters.services.media_thumbnail_generator.asyncio.create_subprocess_exec",
        AsyncMock(return_value=process),
    )

    with pytest.raises(TimeoutError):
        await MediaThumbnailGenerator(timeout_seconds=0.01).generate(
            video_path=tmp_path / "video.mp4",
            thumbnail_path=tmp_path / "thumbnail.jpg",
        )
    process.kill.assert_called_once()
    process.wait.assert_awaited()


@pytest.mark.asyncio
async def test_generator_raises_when_ffmpeg_cannot_decode_video(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    process = AsyncMock()
    process.wait = AsyncMock(return_value=1)
    monkeypatch.setattr(
        "adapters.services.media_thumbnail_generator.asyncio.create_subprocess_exec",
        AsyncMock(return_value=process),
    )

    with pytest.raises(RuntimeError, match="did not produce a thumbnail"):
        await MediaThumbnailGenerator().generate(
            video_path=tmp_path / "corrupted.mp4",
            thumbnail_path=tmp_path / "thumbnail.jpg",
        )
