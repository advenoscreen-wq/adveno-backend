"""Schemas for user-managed screen operations."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import (
    AliasPath,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    ValidationInfo,
    field_validator,
    model_validator,
)

from domain.value_object import (
    MediaStatus,
    MediaType,
    ScreenConnectionStatus,
    ScreenRemoteAction,
    ScreenStatus,
    SyncDisplayStatus,
    SyncStatus,
)
from drivers.schemas.playlists import PlaylistResponse


class UpdateScreenRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, max_length=255)
    location: str | None = Field(default=None, max_length=255)
    screen_code: str | None = None

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("name cannot be blank")
        return normalized

    @field_validator("screen_code")
    @classmethod
    def normalize_screen_code(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip().upper()
        prefix, separator, number = normalized.partition("-")
        if (
            separator != "-"
            or len(prefix) != 3
            or not prefix.isascii()
            or not prefix.isalpha()
            or len(number) < 3
            or not number.isdigit()
        ):
            raise ValueError("screen_code must use the format ABC-001")
        return normalized

    @model_validator(mode="after")
    def validate_changes(self) -> UpdateScreenRequest:
        if not self.model_fields_set:
            raise ValueError("at least one screen field must be provided")
        if "screen_code" in self.model_fields_set and self.screen_code is None:
            raise ValueError("screen_code cannot be null")
        if "name" in self.model_fields_set and self.name is None:
            raise ValueError("name cannot be null")
        return self


class UpdateScreenResponse(BaseModel):
    id: UUID
    screen_code: str
    name: str
    location: str | None
    status: ScreenStatus
    updated_at: datetime


class ScreenResponse(UpdateScreenResponse):
    created_at: datetime
    device_model: str | None
    app_version: str | None
    connection: ScreenConnectionResponse
    assigned_playlist: PlaylistResponse | None
    sync_state: ScreenDetailSyncStateResponse | None
    credential: ScreenCredentialStatusResponse
    latest_playback: ScreenLatestPlaybackResponse | None


class ScreenConnectionResponse(BaseModel):
    status: ScreenStatus
    last_seen_at: datetime | None
    realtime_status: ScreenConnectionStatus


class SendScreenActionRequest(BaseModel):
    action: ScreenRemoteAction


class SendScreenActionResponse(BaseModel):
    screen_id: UUID
    action: ScreenRemoteAction
    command_id: UUID | None
    delivered: bool


class ScreenDetailSyncStateResponse(BaseModel):
    desired_revision: int
    applied_revision: int
    display_status: SyncDisplayStatus
    sync_status: SyncStatus
    last_sync_started_at: datetime | None
    last_successful_sync_at: datetime | None
    last_error: str | None


class ScreenCredentialStatusResponse(BaseModel):
    status: str
    created_at: datetime | None
    last_used_at: datetime | None
    revoked_at: datetime | None


class ScreenLatestPlaybackMediaResponse(BaseModel):
    id: UUID
    name: str
    media_type: MediaType
    mime_type: str
    checksum: str
    media_url: str


class ScreenLatestPlaybackResponse(BaseModel):
    event_id: UUID
    playlist_id: UUID
    playlist_item_id: UUID
    media_asset_id: UUID
    playlist_version: int
    media_checksum: str
    played_at: datetime
    played_complete_at: datetime | None
    completion_status: str
    media: ScreenLatestPlaybackMediaResponse | None


class ScreenListSyncStateResponse(BaseModel):
    desired_revision: int
    applied_revision: int
    display_status: SyncDisplayStatus
    sync_status: SyncStatus
    last_successful_sync_at: datetime | None
    last_error: str | None


class ScreenListPlaylistResponse(BaseModel):
    id: UUID
    name: str
    version: int


class ScreenListItemResponse(UpdateScreenResponse):
    device_model: str | None
    app_version: str | None
    last_seen_at: datetime | None
    last_successful_sync_at: datetime | None
    realtime_status: ScreenConnectionStatus
    assigned_playlist: ScreenListPlaylistResponse | None
    sync_state: ScreenListSyncStateResponse | None


class ScreenReconnectOptionResponse(BaseModel):
    id: UUID
    screen_code: str
    name: str
    location: str | None
    status: ScreenStatus


class AssignPlaylistRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    playlist_id: UUID


class ScreenPlaylistAssignmentResponse(BaseModel):
    id: UUID
    screen_id: UUID
    playlist_id: UUID
    assigned_at: datetime


class ScreenSyncCheckResponse(BaseModel):
    need_sync: bool
    desired_revision: int


class ScreenCredentialVerificationResponse(BaseModel):
    valid: bool


class ScreenSyncAcknowledgmentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    applied_revision: int = Field(ge=0)


class CreateScreenAdminSessionResponse(BaseModel):
    session_id: UUID
    pin: str = Field(pattern=r"^\d{6}$")
    expires_at: AwareDatetime


class VerifyScreenAdminSessionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pin: str = Field(pattern=r"^\d{6}$")


class VerifyScreenAdminSessionResponse(BaseModel):
    session_id: UUID
    session_token: str
    expires_at: AwareDatetime


class ScreenPlaybackEventRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: UUID
    playlist_id: UUID
    playlist_item_id: UUID
    media_asset_id: UUID
    playlist_version: int = Field(ge=1)
    media_checksum: str = Field(min_length=1, max_length=255)
    played_at: AwareDatetime
    played_complete_at: AwareDatetime | None = None

    @field_validator("media_checksum")
    @classmethod
    def validate_checksum(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("media_checksum cannot be blank")
        return value

    @field_validator("played_complete_at")
    @classmethod
    def validate_completion_time(
        cls, value: AwareDatetime | None, info: ValidationInfo
    ) -> AwareDatetime | None:
        played_at = info.data.get("played_at")
        if value is not None and played_at is not None and value < played_at:
            raise ValueError("played_complete_at cannot precede played_at")
        return value


class ReportScreenPlaybackEventsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    events: list[ScreenPlaybackEventRequest] = Field(min_length=1, max_length=100)


class ReportScreenPlaybackEventsResponse(BaseModel):
    stored_count: int = Field(ge=0)
    duplicate_count: int = Field(ge=0)


class ScreenPlaybackLogSummaryResponse(BaseModel):
    events_today: int
    completed_events: int
    incomplete_events: int


class ScreenPlaybackLogItemResponse(BaseModel):
    event_id: UUID
    playlist_id: UUID
    playlist_name: str | None
    playlist_item_id: UUID
    playlist_version: int
    media_asset_id: UUID
    media_name: str | None
    media_type: MediaType | None
    media_url: str | None
    media_checksum_at_play: str
    current_media_checksum: str | None
    integrity_status: str
    played_at: AwareDatetime
    played_complete_at: AwareDatetime | None
    duration_seconds: float | None
    completion_status: str
    received_at: AwareDatetime


class ScreenPlaybackLogsResponse(BaseModel):
    summary: ScreenPlaybackLogSummaryResponse
    items: list[ScreenPlaybackLogItemResponse]
    total_pages: int
    total_items: int
    has_next: bool
    has_prev: bool
    limit: int
    page: int


class ScreenPlaylistMediaResponse(BaseModel):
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
    media_url: str
    thumbnail_url: str | None


class ScreenPlaylistItemResponse(BaseModel):
    id: UUID = Field(validation_alias=AliasPath("item", "id"))
    position: int = Field(validation_alias=AliasPath("item", "position"))
    duration_seconds: int | None = Field(validation_alias=AliasPath("item", "duration_seconds"))
    media: ScreenPlaylistMediaResponse


class PlaylistSummaryResponse(BaseModel):
    id: UUID
    name: str
    description: str | None
    version: int


class AssignedScreenPlaylistResponse(BaseModel):
    playlist: PlaylistSummaryResponse | None
    items: list[ScreenPlaylistItemResponse]
