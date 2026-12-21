"""Application port for cloud object storage operations."""

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True)
class StoredObjectInfo:
    size: int
    mime_type: str
    checksum: str
    width: int | None = None
    height: int | None = None
    duration_seconds: int | None = None


class StorageService(Protocol):
    def get_public_url(self, *, bucket: str, object_path: str) -> str: ...

    async def create_signed_upload_url(
        self,
        *,
        bucket: str,
        object_path: str,
        access_token: str,
        upsert: bool = False,
    ) -> str: ...

    async def inspect_object(
        self, *, bucket: str, object_path: str, max_size: int
    ) -> StoredObjectInfo: ...

    async def delete_object(self, *, bucket: str, object_path: str, access_token: str) -> None: ...

    async def download_object_to_file(
        self, *, bucket: str, object_path: str, destination: Path, max_size: int
    ) -> None: ...

    async def upload_file(
        self,
        *,
        bucket: str,
        object_path: str,
        source: Path,
        mime_type: str,
        access_token: str,
        upsert: bool = False,
    ) -> None: ...
