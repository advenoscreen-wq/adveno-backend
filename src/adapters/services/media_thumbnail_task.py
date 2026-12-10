"""Best-effort background thumbnail generation for registered video assets."""

from __future__ import annotations

import logging
import tempfile
from pathlib import Path
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from adapters.repositories.media_asset_repository import SqlAlchemyMediaAssetRepository
from adapters.services.media_thumbnail_generator import MediaThumbnailGenerator
from domain.value_object import MediaStatus, MediaType
from ports.services.storage_service import StorageService

logger = logging.getLogger(__name__)
MAX_VIDEO_SIZE = 500 * 1024 * 1024


class GenerateMediaThumbnailTask:
    def __init__(
        self,
        *,
        session_factory: async_sessionmaker[AsyncSession],
        storage_service: StorageService,
        generator: MediaThumbnailGenerator,
        bucket: str,
    ) -> None:
        self._session_factory = session_factory
        self._storage_service = storage_service
        self._generator = generator
        self._bucket = bucket

    async def __call__(self, media_id: UUID, checksum: str, access_token: str) -> None:
        uploaded_path: str | None = None
        try:
            async with self._session_factory() as session:
                media = await SqlAlchemyMediaAssetRepository(session).get_by_id(media_id)
            if (
                media is None
                or media.status is not MediaStatus.ACTIVE
                or media.media_type is not MediaType.VIDEO
                or media.checksum != checksum
            ):
                return

            uploaded_path = f"users/{media.user_id}/{media.id}/thumbnails/{checksum}.jpg"
            old_thumbnail_path = media.thumbnail_path
            with tempfile.TemporaryDirectory(prefix="adveno-thumbnail-") as temp_dir:
                video_path = Path(temp_dir) / "source-video"
                thumbnail_path = Path(temp_dir) / "thumbnail.jpg"
                await self._storage_service.download_object_to_file(
                    bucket=self._bucket,
                    object_path=media.storage_path,
                    destination=video_path,
                    max_size=MAX_VIDEO_SIZE,
                )
                await self._generator.generate(
                    video_path=video_path,
                    thumbnail_path=thumbnail_path,
                )
                await self._storage_service.upload_file(
                    bucket=self._bucket,
                    object_path=uploaded_path,
                    source=thumbnail_path,
                    mime_type="image/jpeg",
                    access_token=access_token,
                    upsert=True,
                )

            async with self._session_factory() as session:
                repository = SqlAlchemyMediaAssetRepository(session)
                is_current = await repository.set_thumbnail_path_if_current(
                    media_id,
                    checksum=checksum,
                    thumbnail_path=uploaded_path,
                )
                if is_current:
                    await session.commit()
                else:
                    await session.rollback()
            if not is_current:
                await self._delete_generated_object(uploaded_path, access_token, media_id)
                return
            if old_thumbnail_path and old_thumbnail_path != uploaded_path:
                await self._delete_generated_object(old_thumbnail_path, access_token, media_id)
        except Exception as error:
            if uploaded_path is not None:
                await self._delete_generated_object(uploaded_path, access_token, media_id)
            logger.warning(
                "Media thumbnail generation failed",
                extra={"media_id": str(media_id), "error_type": type(error).__name__},
            )

    async def _delete_generated_object(
        self, object_path: str, access_token: str, media_id: UUID
    ) -> None:
        try:
            await self._storage_service.delete_object(
                bucket=self._bucket,
                object_path=object_path,
                access_token=access_token,
            )
        except Exception as error:
            logger.warning(
                "Generated media thumbnail cleanup failed",
                extra={"media_id": str(media_id), "error_type": type(error).__name__},
            )
