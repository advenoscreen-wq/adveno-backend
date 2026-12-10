"""Unit tests for replacing playlist screen assignments."""

from unittest.mock import Mock
from uuid import uuid4

import pytest

from application.exceptions.playlist import InvalidPlaylistScreenIdsError
from application.use_cases.playlists.assign_playlist_screens_use_case import (
    AssignPlaylistScreensUseCase,
)
from application.use_cases.playlists.commands import AssignPlaylistScreensCommand
from domain import Playlist, Screen, ScreenPlaylistAssignment, ScreenSyncState


@pytest.mark.asyncio
async def test_bulk_assignment_creates_assignment_and_increments_sync_revision(
    assign_playlist_screens_use_case: AssignPlaylistScreensUseCase,
    playlist_repo: Mock,
    screen_repo: Mock,
    screen_assignment_repo: Mock,
    screen_sync_state_repo: Mock,
) -> None:
    user_id = uuid4()
    playlist = Playlist(user_id=user_id, name="Lobby ads")
    screen = Screen(user_id=user_id, name="Lobby TV")
    playlist_repo.get_by_id.return_value = playlist
    screen_repo.get_owned_by_ids_for_update.return_value = [screen]
    screen_assignment_repo.list_active_by_playlist_ids.return_value = []
    screen_assignment_repo.list_active_by_screen_ids.return_value = []
    screen_sync_state_repo.increment_desired_revision.return_value = ScreenSyncState(
        screen_id=screen.id,
        desired_revision=4,
    )

    result = await assign_playlist_screens_use_case(
        AssignPlaylistScreensCommand(
            playlist_id=playlist.id,
            user_id=user_id,
            screen_ids=[screen.id],
        )
    )

    assert result.assigned_screen_ids == [screen.id]
    assert result.unassigned_screen_ids == []
    assert result.reassigned_screen_ids == []
    assert result.screen_sync[0].desired_revision == 4
    assert result.screen_sync[0].assignment_result == "ASSIGNED"
    screen_assignment_repo.apply_bulk_changes.assert_awaited_once()
    screen_sync_state_repo.increment_desired_revision.assert_awaited_once_with(screen.id)


@pytest.mark.asyncio
async def test_bulk_assignment_reassigns_screen_from_another_playlist(
    assign_playlist_screens_use_case: AssignPlaylistScreensUseCase,
    playlist_repo: Mock,
    screen_repo: Mock,
    screen_assignment_repo: Mock,
    screen_sync_state_repo: Mock,
) -> None:
    user_id = uuid4()
    target_playlist = Playlist(user_id=user_id, name="New playlist")
    old_playlist = Playlist(user_id=user_id, name="Old playlist")
    screen = Screen(user_id=user_id, name="Lobby TV")
    existing_assignment = ScreenPlaylistAssignment(
        screen_id=screen.id,
        playlist_id=old_playlist.id,
    )
    playlist_repo.get_by_id.return_value = target_playlist
    screen_repo.get_owned_by_ids_for_update.return_value = [screen]
    screen_assignment_repo.list_active_by_playlist_ids.return_value = []
    screen_assignment_repo.list_active_by_screen_ids.return_value = [existing_assignment]
    screen_sync_state_repo.increment_desired_revision.return_value = ScreenSyncState(
        screen_id=screen.id,
        desired_revision=2,
    )

    result = await assign_playlist_screens_use_case(
        AssignPlaylistScreensCommand(
            playlist_id=target_playlist.id,
            user_id=user_id,
            screen_ids=[screen.id],
        )
    )

    assert existing_assignment.unassigned_at is not None
    assert result.assigned_screen_ids == []
    assert result.reassigned_screen_ids == [screen.id]
    assert result.screen_sync[0].assignment_result == "REASSIGNED"
    changes = screen_assignment_repo.apply_bulk_changes.await_args.kwargs
    assert changes["unassignments"] == [existing_assignment]
    assert len(changes["assignments"]) == 1
    assert changes["assignments"][0].playlist_id == target_playlist.id


@pytest.mark.asyncio
async def test_identical_bulk_assignment_is_idempotent(
    assign_playlist_screens_use_case: AssignPlaylistScreensUseCase,
    playlist_repo: Mock,
    screen_repo: Mock,
    screen_assignment_repo: Mock,
    screen_sync_state_repo: Mock,
) -> None:
    user_id = uuid4()
    playlist = Playlist(user_id=user_id, name="Lobby ads")
    screen = Screen(user_id=user_id, name="Lobby TV")
    current_assignment = ScreenPlaylistAssignment(
        screen_id=screen.id,
        playlist_id=playlist.id,
    )
    playlist_repo.get_by_id.return_value = playlist
    screen_repo.get_owned_by_ids_for_update.return_value = [screen]
    screen_assignment_repo.list_active_by_playlist_ids.return_value = [current_assignment]
    screen_assignment_repo.list_active_by_screen_ids.return_value = [current_assignment]

    result = await assign_playlist_screens_use_case(
        AssignPlaylistScreensCommand(
            playlist_id=playlist.id,
            user_id=user_id,
            screen_ids=[screen.id],
        )
    )

    assert result.assigned_screen_ids == []
    assert result.unassigned_screen_ids == []
    assert result.reassigned_screen_ids == []
    assert result.screen_sync == []
    screen_assignment_repo.apply_bulk_changes.assert_awaited_once_with(
        unassignments=[], assignments=[]
    )
    screen_sync_state_repo.increment_desired_revision.assert_not_awaited()


@pytest.mark.asyncio
async def test_bulk_assignment_rejects_unowned_screen_ids_without_writes(
    assign_playlist_screens_use_case: AssignPlaylistScreensUseCase,
    playlist_repo: Mock,
    screen_repo: Mock,
    screen_assignment_repo: Mock,
    screen_sync_state_repo: Mock,
) -> None:
    user_id = uuid4()
    playlist_repo.get_by_id.return_value = Playlist(user_id=user_id, name="Lobby ads")
    screen_repo.get_owned_by_ids_for_update.return_value = []

    with pytest.raises(InvalidPlaylistScreenIdsError):
        await assign_playlist_screens_use_case(
            AssignPlaylistScreensCommand(
                playlist_id=uuid4(),
                user_id=user_id,
                screen_ids=[uuid4()],
            )
        )

    screen_assignment_repo.apply_bulk_changes.assert_not_awaited()
    screen_sync_state_repo.increment_desired_revision.assert_not_awaited()
