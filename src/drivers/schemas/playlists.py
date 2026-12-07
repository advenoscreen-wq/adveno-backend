"""Schemas for playlist management endpoints."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from application.use_cases.playlists.results import (
    AssignPlaylistScreensResult,
    PlaylistManagementResult,
)
from domain.value_object import MediaType, ScreenStatus, SyncDisplayStatus, SyncStatus


class CreatePlaylistItemRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    media_asset_id: UUID
    position: int = Field(ge=1)
    duration_seconds: int | None = Field(default=None, gt=0)


class CreatePlaylistRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=255)
    description: str | None = None
    items: list[CreatePlaylistItemRequest] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def validate_positions_are_unique(self) -> "CreatePlaylistRequest":
        positions = [item.position for item in self.items]
        if len(positions) != len(set(positions)):
            raise ValueError("item positions must be unique")
        return self


class UpdatePlaylistRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=255)
    description: str | None = None
    items: list[CreatePlaylistItemRequest] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def validate_positions_are_unique(self) -> "UpdatePlaylistRequest":
        positions = [item.position for item in self.items]
        if len(positions) != len(set(positions)):
            raise ValueError("item positions must be unique")
        return self


class PlaylistItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    media_asset_id: UUID
    position: int
    duration_seconds: int | None


class PlaylistResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    description: str | None
    version: int
    created_at: datetime
    items: list[PlaylistItemResponse]

    @classmethod
    def from_entity(cls, playlist: object) -> "PlaylistResponse":
        return cls.model_validate(playlist, from_attributes=True)


class PlaylistMediaSummaryResponse(BaseModel):
    id: UUID
    media_asset_id: UUID
    media_name: str
    media_type: MediaType
    mime_type: str
    media_url: str
    thumbnail_url: str | None
    media_duration_seconds: int | None
    width: int | None
    height: int | None
    position: int
    duration_seconds: int | None


class PlaylistMediaDetailsResponse(PlaylistMediaSummaryResponse):
    file_size: int


class AssignedScreenSummaryResponse(BaseModel):
    screen_id: UUID
    screen_name: str
    screen_code: str


class AssignedScreenDetailsResponse(AssignedScreenSummaryResponse):
    device_model: str | None
    app_version: str | None
    last_seen_at: datetime | None
    connection_status: ScreenStatus
    sync_status: SyncStatus | None
    display_status: SyncDisplayStatus | None
    desired_revision: int | None
    applied_revision: int | None


class PlaylistMetadataResponse(BaseModel):
    id: UUID
    name: str
    description: str | None
    version: int
    created_at: datetime
    updated_at: datetime
    assigned_screen_count: int
    total_duration_seconds: int


class PlaylistListItemResponse(PlaylistMetadataResponse):
    assigned_screens: list[AssignedScreenSummaryResponse]
    items: list[PlaylistMediaSummaryResponse]

    @classmethod
    def from_result(cls, result: PlaylistManagementResult) -> "PlaylistListItemResponse":
        return cls(
            id=result.playlist.id,
            name=result.playlist.name,
            description=result.playlist.description,
            version=result.playlist.version,
            created_at=result.playlist.created_at,
            updated_at=result.playlist.updated_at,
            assigned_screen_count=result.assigned_screen_count,
            total_duration_seconds=result.total_duration_seconds,
            assigned_screens=[
                AssignedScreenSummaryResponse(
                    screen_id=screen.screen_id,
                    screen_name=screen.screen_name,
                    screen_code=screen.screen_code,
                )
                for screen in result.assigned_screens
            ],
            items=[
                PlaylistMediaSummaryResponse(
                    id=item.id,
                    media_asset_id=item.media_asset_id,
                    media_name=item.media_name,
                    media_type=item.media_type,
                    mime_type=item.mime_type,
                    media_url=item.media_url,
                    thumbnail_url=item.thumbnail_url,
                    media_duration_seconds=item.media_duration_seconds,
                    width=item.width,
                    height=item.height,
                    position=item.position,
                    duration_seconds=item.duration_seconds,
                )
                for item in result.items
            ],
        )


class PlaylistDetailsResponse(PlaylistMetadataResponse):
    items: list[PlaylistMediaDetailsResponse]
    assigned_screens: list[AssignedScreenDetailsResponse]

    @classmethod
    def from_result(cls, result: PlaylistManagementResult) -> "PlaylistDetailsResponse":
        return cls(
            id=result.playlist.id,
            name=result.playlist.name,
            description=result.playlist.description,
            version=result.playlist.version,
            created_at=result.playlist.created_at,
            updated_at=result.playlist.updated_at,
            assigned_screen_count=result.assigned_screen_count,
            total_duration_seconds=result.total_duration_seconds,
            assigned_screens=[
                AssignedScreenDetailsResponse(
                    screen_id=screen.screen_id,
                    screen_name=screen.screen_name,
                    screen_code=screen.screen_code,
                    device_model=screen.device_model,
                    app_version=screen.app_version,
                    last_seen_at=screen.last_seen_at,
                    connection_status=screen.connection_status,
                    sync_status=screen.sync_status,
                    display_status=screen.display_status,
                    desired_revision=screen.desired_revision,
                    applied_revision=screen.applied_revision,
                )
                for screen in result.assigned_screens
            ],
            items=[
                PlaylistMediaDetailsResponse(
                    id=item.id,
                    media_asset_id=item.media_asset_id,
                    media_name=item.media_name,
                    media_type=item.media_type,
                    mime_type=item.mime_type,
                    media_url=item.media_url,
                    thumbnail_url=item.thumbnail_url,
                    file_size=item.file_size,
                    media_duration_seconds=item.media_duration_seconds,
                    width=item.width,
                    height=item.height,
                    position=item.position,
                    duration_seconds=item.duration_seconds,
                )
                for item in result.items
            ],
        )


class AssignPlaylistScreensRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    screen_ids: list[UUID]

    @model_validator(mode="after")
    def validate_unique_screen_ids(self) -> "AssignPlaylistScreensRequest":
        if len(self.screen_ids) != len(set(self.screen_ids)):
            raise ValueError("screen_ids must be unique")
        return self


class PlaylistScreenSyncResponse(BaseModel):
    screen_id: UUID
    desired_revision: int
    assignment_result: Literal["ASSIGNED", "UNASSIGNED", "REASSIGNED"]


class AssignPlaylistScreensResponse(BaseModel):
    playlist_id: UUID
    assigned_screen_ids: list[UUID]
    unassigned_screen_ids: list[UUID]
    reassigned_screen_ids: list[UUID]
    screen_sync: list[PlaylistScreenSyncResponse]

    @classmethod
    def from_result(cls, result: AssignPlaylistScreensResult) -> "AssignPlaylistScreensResponse":
        return cls(
            playlist_id=result.playlist_id,
            assigned_screen_ids=result.assigned_screen_ids,
            unassigned_screen_ids=result.unassigned_screen_ids,
            reassigned_screen_ids=result.reassigned_screen_ids,
            screen_sync=[
                PlaylistScreenSyncResponse(
                    screen_id=item.screen_id,
                    desired_revision=item.desired_revision,
                    assignment_result=item.assignment_result,
                )
                for item in result.screen_sync
            ],
        )
