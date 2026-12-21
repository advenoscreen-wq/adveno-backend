"""Supabase Storage implementation of the storage service port."""

from __future__ import annotations

import asyncio
import hashlib
import logging
import struct
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlencode
from uuid import uuid4

import httpx

from application.exceptions.media import InvalidMediaFileError
from application.exceptions.storage import StorageServiceError, UploadedObjectNotFoundError
from ports.services.storage_service import StoredObjectInfo

logger = logging.getLogger(__name__)


class SupabaseStorageService:
    def __init__(
        self,
        *,
        supabase_url: str,
        supabase_anon_key: str,
        timeout_seconds: float = 60.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.base_url = supabase_url.rstrip("/")
        self.anon_key = supabase_anon_key
        self.timeout_seconds = timeout_seconds
        self.transport = transport

    def get_public_url(self, *, bucket: str, object_path: str) -> str:
        self._validate_upload_path(bucket, object_path)
        return (
            f"{self.base_url}/storage/v1/object/public/"
            f"{quote(bucket, safe='')}/{quote(object_path, safe='/')}"
        )

    async def create_signed_upload_url(
        self,
        *,
        bucket: str,
        object_path: str,
        access_token: str,
        upsert: bool = False,
    ) -> str:
        self._validate_upload_target(bucket, object_path, access_token)
        operation = {"bucket": bucket}
        endpoint = (
            "/storage/v1/object/upload/sign/"
            f"{quote(bucket, safe='')}/{quote(object_path, safe='/')}"
        )
        logger.info("Supabase signed upload URL request started", extra=operation)
        try:
            async with httpx.AsyncClient(
                base_url=self.base_url,
                timeout=self.timeout_seconds,
                transport=self.transport,
            ) as client:
                response = await client.post(
                    endpoint,
                    json={"upsert": True} if upsert else {},
                    headers={
                        "apikey": self.anon_key,
                        "Authorization": f"Bearer {access_token}",
                        "x-upsert": str(upsert).lower(),
                    },
                )
            response.raise_for_status()
            signed_url = self._extract_signed_url(response.json(), endpoint)
            logger.info("Supabase signed upload URL created", extra=operation)
            return signed_url
        except httpx.HTTPStatusError as error:
            logger.error(
                "Supabase Storage error",
                extra={
                    **operation,
                    "status_code": error.response.status_code,
                    "response_body": error.response.text,
                },
            )
            raise StorageServiceError() from error
        except (httpx.HTTPError, KeyError, TypeError, ValueError) as error:
            logger.exception(
                "Supabase signed upload URL request failed",
                extra=operation,
            )
            raise StorageServiceError() from error

    async def inspect_object(
        self, *, bucket: str, object_path: str, max_size: int
    ) -> StoredObjectInfo:
        """Stream an uploaded object to validate it and compute its SHA-256."""
        self._validate_upload_path(bucket, object_path)
        endpoint = (
            "/storage/v1/object/public/"
            f"{quote(bucket, safe='')}/{quote(object_path, safe='/')}"
            f"?cacheNonce={uuid4().hex}"
        )
        logger.info("Supabase object inspection started", extra={"bucket": bucket})
        digest = hashlib.sha256()
        prefix = bytearray()
        rolling_window = bytearray()
        actual_duration_seconds: int | None = None
        webm_timecode_scale = 1_000_000
        size = 0
        try:
            async with httpx.AsyncClient(
                base_url=self.base_url,
                timeout=self.timeout_seconds,
                transport=self.transport,
            ) as client:
                async with client.stream(
                    "GET", endpoint, headers={"apikey": self.anon_key}
                ) as response:
                    if response.status_code == 404:
                        raise UploadedObjectNotFoundError()
                    response.raise_for_status()
                    content_length = response.headers.get("content-length")
                    if content_length is not None and int(content_length) > max_size:
                        raise InvalidMediaFileError()
                    async for chunk in response.aiter_bytes():
                        digest.update(chunk)
                        size += len(chunk)
                        if size > max_size:
                            raise InvalidMediaFileError()
                        if len(prefix) < 1024 * 1024:
                            prefix.extend(chunk[: 1024 * 1024 - len(prefix)])
                        if actual_duration_seconds is None:
                            scan = bytes(rolling_window) + chunk
                            actual_duration_seconds = _mp4_duration_seconds(scan)
                            webm_metadata = _webm_duration(scan)
                            if webm_metadata is not None:
                                duration_value, parsed_scale = webm_metadata
                                webm_timecode_scale = parsed_scale or webm_timecode_scale
                                actual_duration_seconds = round(
                                    duration_value * webm_timecode_scale / 1_000_000_000
                                )
                            rolling_window = bytearray(scan[-128:])
            detected_mime, width, height = _inspect_file_header(bytes(prefix))
            if detected_mime is None:
                raise InvalidMediaFileError()
            # The file signature takes precedence over user-controlled upload headers.
            logger.info(
                "Supabase object inspection completed",
                extra={"bucket": bucket, "size": size},
            )
            return StoredObjectInfo(
                size=size,
                mime_type=detected_mime,
                checksum=digest.hexdigest(),
                width=width,
                height=height,
                duration_seconds=actual_duration_seconds,
            )
        except UploadedObjectNotFoundError:
            raise
        except httpx.HTTPStatusError as error:
            logger.error(
                "Supabase object inspection failed",
                extra={"bucket": bucket, "status_code": error.response.status_code},
            )
            raise StorageServiceError() from error
        except (httpx.HTTPError, ValueError) as error:
            logger.exception("Supabase object inspection failed", extra={"bucket": bucket})
            raise StorageServiceError() from error

    async def delete_object(self, *, bucket: str, object_path: str, access_token: str) -> None:
        """Remove an object with the authenticated owner's Storage permissions."""
        self._validate_upload_path(bucket, object_path)
        if not access_token.strip():
            raise ValueError("access_token is required")
        endpoint = f"/storage/v1/object/{quote(bucket, safe='')}"
        logger.info("Supabase object deletion started", extra={"bucket": bucket})
        try:
            async with httpx.AsyncClient(
                base_url=self.base_url,
                timeout=self.timeout_seconds,
                transport=self.transport,
            ) as client:
                response = await client.request(
                    "DELETE",
                    endpoint,
                    json={"prefixes": [object_path]},
                    headers={
                        "apikey": self.anon_key,
                        "Authorization": f"Bearer {access_token}",
                    },
                )
            response.raise_for_status()
            logger.info("Supabase object deletion completed", extra={"bucket": bucket})
        except httpx.HTTPStatusError as error:
            logger.error(
                "Supabase object deletion failed",
                extra={"bucket": bucket, "status_code": error.response.status_code},
            )
            raise StorageServiceError() from error
        except httpx.HTTPError as error:
            logger.warning("Supabase object deletion failed", extra={"bucket": bucket})
            raise StorageServiceError() from error

    async def download_object_to_file(
        self, *, bucket: str, object_path: str, destination: Path, max_size: int
    ) -> None:
        """Stream a public bucket object to disk without buffering the full video."""
        self._validate_upload_path(bucket, object_path)
        endpoint = (
            f"/storage/v1/object/public/{quote(bucket, safe='')}/{quote(object_path, safe='/')}"
        )
        size = 0
        try:
            async with httpx.AsyncClient(
                base_url=self.base_url,
                timeout=self.timeout_seconds,
                transport=self.transport,
            ) as client:
                async with client.stream(
                    "GET", endpoint, headers={"apikey": self.anon_key}
                ) as response:
                    if response.status_code == 404:
                        raise UploadedObjectNotFoundError()
                    response.raise_for_status()
                    content_length = response.headers.get("content-length")
                    if content_length is not None and int(content_length) > max_size:
                        raise InvalidMediaFileError()
                    with destination.open("wb") as output:
                        async for chunk in response.aiter_bytes():
                            size += len(chunk)
                            if size > max_size:
                                raise InvalidMediaFileError()
                            output.write(chunk)
        except (UploadedObjectNotFoundError, InvalidMediaFileError):
            await asyncio.to_thread(destination.unlink, missing_ok=True)
            raise
        except (httpx.HTTPError, OSError, ValueError) as error:
            await asyncio.to_thread(destination.unlink, missing_ok=True)
            logger.warning("Supabase object download failed", extra={"bucket": bucket})
            raise StorageServiceError() from error

    async def upload_file(
        self,
        *,
        bucket: str,
        object_path: str,
        source: Path,
        mime_type: str,
        access_token: str,
        upsert: bool = False,
    ) -> None:
        """Upload a generated file using the authenticated owner's Storage permissions."""
        self._validate_upload_target(bucket, object_path, access_token)
        endpoint = f"/storage/v1/object/{quote(bucket, safe='')}/{quote(object_path, safe='/')}"
        try:
            content = await asyncio.to_thread(source.read_bytes)
            async with httpx.AsyncClient(
                base_url=self.base_url,
                timeout=self.timeout_seconds,
                transport=self.transport,
            ) as client:
                response = await client.post(
                    endpoint,
                    content=content,
                    headers={
                        "apikey": self.anon_key,
                        "Authorization": f"Bearer {access_token}",
                        "Content-Type": mime_type,
                        "x-upsert": str(upsert).lower(),
                    },
                )
            response.raise_for_status()
        except (httpx.HTTPError, OSError) as error:
            logger.warning("Supabase generated object upload failed", extra={"bucket": bucket})
            raise StorageServiceError() from error

    def _extract_signed_url(self, data: Any, endpoint: str) -> str:
        if not isinstance(data, dict):
            raise TypeError("Supabase Storage response must be an object")

        response_url = data.get("signedUrl") or data.get("signedURL") or data.get("url")
        if isinstance(response_url, str) and response_url:
            if response_url.startswith(("https://", "http://")):
                return response_url
            if response_url.startswith("/storage/v1/"):
                return f"{self.base_url}{response_url}"
            if response_url.startswith("/"):
                return f"{self.base_url}/storage/v1{response_url}"
            return f"{self.base_url}/storage/v1/{response_url}"

        token = data.get("token")
        if isinstance(token, str) and token:
            return f"{self.base_url}{endpoint}?{urlencode({'token': token})}"
        raise KeyError("Supabase Storage response did not include an upload URL")

    @staticmethod
    def _validate_upload_target(bucket: str, object_path: str, access_token: str) -> None:
        SupabaseStorageService._validate_upload_path(bucket, object_path)
        if not access_token.strip():
            raise ValueError("access_token is required")

    @staticmethod
    def _validate_upload_path(bucket: str, object_path: str) -> None:
        if not bucket.strip() or "/" in bucket:
            raise ValueError("bucket must be a non-empty bucket name")
        if (
            not object_path.strip()
            or object_path.startswith("/")
            or any(segment in ("", ".", "..") for segment in object_path.split("/"))
        ):
            raise ValueError("object_path must be a relative object path")


def _inspect_file_header(content: bytes) -> tuple[str | None, int | None, int | None]:
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        if len(content) >= 24 and content[12:16] == b"IHDR":
            return (
                "image/png",
                int.from_bytes(content[16:20], "big"),
                int.from_bytes(content[20:24], "big"),
            )
        return "image/png", None, None
    if content.startswith(b"\xff\xd8\xff"):
        return "image/jpeg", *_jpeg_dimensions(content)
    if len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "image/webp", *_webp_dimensions(content)
    if len(content) >= 8 and content[4:8] == b"ftyp":
        return "video/mp4", None, None
    if content.startswith(b"\x1a\x45\xdf\xa3"):
        return "video/webm", None, None
    return None, None, None


def _jpeg_dimensions(content: bytes) -> tuple[int | None, int | None]:
    offset = 2
    while offset + 4 <= len(content):
        if content[offset] != 0xFF:
            offset += 1
            continue
        marker = content[offset + 1]
        offset += 2
        if marker in {0xD8, 0xD9} or 0xD0 <= marker <= 0xD7:
            continue
        if offset + 2 > len(content):
            break
        segment_length = int.from_bytes(content[offset : offset + 2], "big")
        if segment_length < 2 or offset + segment_length > len(content):
            break
        if marker in {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}:
            if segment_length >= 7:
                height = int.from_bytes(content[offset + 3 : offset + 5], "big")
                width = int.from_bytes(content[offset + 5 : offset + 7], "big")
                return width, height
            break
        offset += segment_length
    return None, None


def _webp_dimensions(content: bytes) -> tuple[int | None, int | None]:
    if len(content) < 25:
        return None, None
    chunk_type = content[12:16]
    if chunk_type == b"VP8X" and len(content) >= 30:
        width = int.from_bytes(content[24:27], "little") + 1
        height = int.from_bytes(content[27:30], "little") + 1
        return width, height
    if chunk_type == b"VP8 " and len(content) >= 30 and content[23:26] == b"\x9d\x01\x2a":
        width = int.from_bytes(content[26:28], "little") & 0x3FFF
        height = int.from_bytes(content[28:30], "little") & 0x3FFF
        return width or None, height or None
    if chunk_type == b"VP8L" and len(content) >= 25 and content[20] == 0x2F:
        width = 1 + content[21] + ((content[22] & 0x3F) << 8)
        height = 1 + (content[22] >> 6) + (content[23] << 2) + ((content[24] & 0x0F) << 10)
        return width, height
    return None, None


def _mp4_duration_seconds(content: bytes) -> int | None:
    marker = content.find(b"mvhd")
    if marker < 0 or marker + 24 > len(content):
        return None
    version = content[marker + 4]
    if version == 0 and marker + 24 <= len(content):
        timescale = int.from_bytes(content[marker + 16 : marker + 20], "big")
        duration = int.from_bytes(content[marker + 20 : marker + 24], "big")
    elif version == 1 and marker + 36 <= len(content):
        timescale = int.from_bytes(content[marker + 24 : marker + 28], "big")
        duration = int.from_bytes(content[marker + 28 : marker + 36], "big")
    else:
        return None
    if timescale == 0:
        return None
    return round(duration / timescale)


def _webm_duration(content: bytes) -> tuple[float, int | None] | None:
    duration_marker = content.find(b"\x44\x89")
    if duration_marker < 0:
        return None
    duration = _ebml_float(content, duration_marker + 2)
    if duration is None:
        return None
    scale_marker = content.find(b"\x2a\xd7\xb1")
    scale = _ebml_integer(content, scale_marker + 3) if scale_marker >= 0 else None
    return duration, scale


def _ebml_payload(content: bytes, offset: int) -> tuple[int, int] | None:
    if offset >= len(content):
        return None
    first = content[offset]
    mask = 0x80
    size_length = 1
    while size_length <= 8 and not first & mask:
        mask >>= 1
        size_length += 1
    if size_length > 8 or offset + size_length > len(content):
        return None
    size = first & (mask - 1)
    for byte in content[offset + 1 : offset + size_length]:
        size = (size << 8) | byte
    return offset + size_length, size


def _ebml_float(content: bytes, offset: int) -> float | None:
    payload = _ebml_payload(content, offset)
    if payload is None:
        return None
    start, size = payload
    data = content[start : start + size]
    if size == 4 and len(data) == 4:
        return float(struct.unpack(">f", data)[0])
    if size == 8 and len(data) == 8:
        return float(struct.unpack(">d", data)[0])
    return None


def _ebml_integer(content: bytes, offset: int) -> int | None:
    payload = _ebml_payload(content, offset)
    if payload is None:
        return None
    start, size = payload
    data = content[start : start + size]
    return int.from_bytes(data, "big") if data and len(data) == size else None
