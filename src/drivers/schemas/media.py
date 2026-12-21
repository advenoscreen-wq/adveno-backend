"""Schemas for media endpoints."""

from datetime import datetime
from typing import Self
from uuid import UUID

from pydantic import (
    AliasPath,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from domain.value_object import MediaStatus, MediaType, ScreenStatus


class RequestMediaUploadUrlRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    file_name: str = Field(min_length=1, max_length=255)

    @field_validator("file_name")
    @classmethod
    def validate_file_name(cls, value: str) -> str:
        value = value.strip()
        if value in {".", ".."} or "/" in value or "\\" in value or "\x00" in value:
            raise ValueError("file_name must be a file name, not a path")
        return value


class RequestMediaUploadUrlResponse(BaseModel):
    signed_url: str
    storage_path: str


class CreateMediaAssetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=255)
    media_type: MediaType
    mime_type: str = Field(min_length=1, max_length=100)
    storage_path: str = Field(min_length=1, max_length=1024)
    file_size: int = Field(ge=0)
    width: int | None = Field(default=None, gt=0)
    height: int | None = Field(default=None, gt=0)
    duration_seconds: int | None = Field(default=None, gt=0)

    @field_validator("name", "mime_type", "storage_path")
    @classmethod
    def reject_blank_values(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("value cannot be blank")
        return value.strip()

    @model_validator(mode="after")
    def validate_mime_type_matches_media_type(self) -> "CreateMediaAssetRequest":
        allowed_types = (
            {"image/png", "image/jpeg", "image/webp"}
            if self.media_type is MediaType.IMAGE
            else {"video/mp4", "video/webm"}
        )
        if self.mime_type.lower() not in allowed_types:
            raise ValueError("mime_type must match media_type")
        max_size = 50 * 1024 * 1024 if self.media_type is MediaType.IMAGE else 500 * 1024 * 1024
        if self.file_size > max_size:
            raise ValueError("file_size exceeds the media type limit")
        if self.media_type is MediaType.VIDEO and self.duration_seconds is None:
            raise ValueError("video requires duration_seconds")
        return self


class MediaAssetResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID = Field(validation_alias=AliasPath("media", "id"))
    name: str = Field(validation_alias=AliasPath("media", "name"))
    media_type: MediaType = Field(validation_alias=AliasPath("media", "media_type"))
    mime_type: str = Field(validation_alias=AliasPath("media", "mime_type"))
    storage_path: str = Field(validation_alias=AliasPath("media", "storage_path"))
    file_size: int = Field(validation_alias=AliasPath("media", "file_size"))
    checksum: str = Field(validation_alias=AliasPath("media", "checksum"))
    width: int | None = Field(validation_alias=AliasPath("media", "width"))
    height: int | None = Field(validation_alias=AliasPath("media", "height"))
    duration_seconds: int | None = Field(validation_alias=AliasPath("media", "duration_seconds"))
    status: MediaStatus = Field(validation_alias=AliasPath("media", "status"))
    created_at: datetime = Field(validation_alias=AliasPath("media", "created_at"))
    updated_at: datetime = Field(validation_alias=AliasPath("media", "updated_at"))
    media_url: str
    thumbnail_url: str | None = None
    playlist_count: int = 0
    screen_count: int = 0
    play_count: int = 0

    @classmethod
    def from_result(cls, result: object) -> Self:
        return cls.model_validate(result, from_attributes=True)


class UpdateMediaAndSyncRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_replaced: bool
    name: str = Field(min_length=1, max_length=255)
    media_type: MediaType | None = None
    mime_type: str | None = Field(default=None, min_length=1, max_length=100)
    storage_path: str | None = Field(default=None, min_length=1, max_length=1024)
    file_size: int | None = Field(default=None, ge=0)
    width: int | None = Field(default=None, gt=0)
    height: int | None = Field(default=None, gt=0)
    duration_seconds: int | None = Field(default=None, gt=0)

    @field_validator("name", "mime_type", "storage_path")
    @classmethod
    def strip_non_blank_values(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("value cannot be blank")
        return value

    @model_validator(mode="after")
    def validate_update_fields(self) -> "UpdateMediaAndSyncRequest":
        file_fields = (
            self.media_type,
            self.mime_type,
            self.storage_path,
            self.file_size,
            self.width,
            self.height,
            self.duration_seconds,
        )
        if self.is_replaced:
            if (
                self.media_type is None
                or self.mime_type is None
                or self.storage_path is None
                or self.file_size is None
            ):
                raise ValueError("replacement requires media file metadata")
            if self.media_type is MediaType.VIDEO and self.duration_seconds is None:
                raise ValueError("video replacement requires duration_seconds")
            allowed_types = (
                {"image/png", "image/jpeg", "image/webp"}
                if self.media_type is MediaType.IMAGE
                else {"video/mp4", "video/webm"}
            )
            if self.mime_type.lower() not in allowed_types:
                raise ValueError("mime_type must match media_type")
            max_size = 50 * 1024 * 1024 if self.media_type is MediaType.IMAGE else 500 * 1024 * 1024
            if self.file_size is not None and self.file_size > max_size:
                raise ValueError("file_size exceeds the media type limit")
        elif any(value is not None for value in file_fields):
            raise ValueError("metadata updates require a name only")
        return self


class ScreenSyncRevision(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    screen_id: UUID
    desired_revision: int


class UpdateMediaAndSyncResponse(MediaAssetResponse):
    screen_sync: list[ScreenSyncRevision] = Field(validation_alias="sync_states")


class MediaPlaylistSlotResponse(BaseModel):
    position: int
    duration_seconds: int | None


class MediaPlaylistUsageResponse(BaseModel):
    playlist_id: UUID
    playlist_name: str
    slots: list[MediaPlaylistSlotResponse]
    assigned_screen_count: int


class MediaScreenUsageResponse(BaseModel):
    screen_id: UUID
    screen_name: str
    screen_code: str
    device_model: str | None
    app_version: str | None
    connection_status: ScreenStatus
    last_seen_at: datetime | None
    sync_status: str | None
    desired_revision: int | None
    applied_revision: int | None


class MediaPlaybackAnalyticsResponse(BaseModel):
    total_plays: int
    weekly_growth_percentage: float | None
    last_played_at: datetime | None
    last_played_screen_name: str | None


class MediaAssetDetailsResponse(MediaAssetResponse):
    playlists: list[MediaPlaylistUsageResponse]
    screens: list[MediaScreenUsageResponse]
    analytics: MediaPlaybackAnalyticsResponse


class DeleteMediaResponse(BaseModel):
    id: UUID
    deleted: bool
    affected_playlist_count: int
    affected_screen_count: int
