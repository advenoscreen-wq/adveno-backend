"""Generate bounded JPEG previews from uploaded video files with FFmpeg."""

from __future__ import annotations

import asyncio
from pathlib import Path


class MediaThumbnailGenerator:
    def __init__(self, *, ffmpeg_binary: str = "ffmpeg", timeout_seconds: float = 30) -> None:
        self._ffmpeg_binary = ffmpeg_binary
        self._timeout_seconds = timeout_seconds

    async def generate(self, *, video_path: Path, thumbnail_path: Path) -> None:
        process = await asyncio.create_subprocess_exec(
            self._ffmpeg_binary,
            "-nostdin",
            "-hide_banner",
            "-loglevel",
            "error",
            "-threads",
            "1",
            "-ss",
            "0.5",
            "-i",
            str(video_path),
            "-t",
            "3",
            "-vf",
            "thumbnail=50,scale=w='min(480,iw)':h=-2",
            "-frames:v",
            "1",
            "-f",
            "image2",
            "-y",
            str(thumbnail_path),
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            return_code = await asyncio.wait_for(process.wait(), timeout=self._timeout_seconds)
        except TimeoutError:
            process.kill()
            await process.wait()
            raise
        has_output = await asyncio.to_thread(_has_output, thumbnail_path)
        if return_code != 0 or not has_output:
            raise RuntimeError("FFmpeg did not produce a thumbnail")


def _has_output(path: Path) -> bool:
    return path.is_file() and path.stat().st_size > 0
