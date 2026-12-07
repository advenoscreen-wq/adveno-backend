"""Atomically replace a playlist's active screen assignment set."""

from typing import Literal
from uuid import UUID

from application.exceptions.playlist import (
    InvalidPlaylistScreenIdsError,
    PlaylistNotFoundError,
    ScreenAssignmentConflictError,
)
from application.use_cases.playlists.commands import AssignPlaylistScreensCommand
from application.use_cases.playlists.results import (
    AssignPlaylistScreensResult,
    PlaylistScreenSyncResult,
)
from domain import ScreenPlaylistAssignment
from domain.exceptions import PersistenceConflictError
from ports.repositories.playlist_repository import PlaylistRepository
from ports.repositories.screen_playlist_assignment_repository import (
    ScreenPlaylistAssignmentRepository,
)
from ports.repositories.screen_repository import ScreenRepository
from ports.repositories.screen_sync_state_repository import ScreenSyncStateRepository


class AssignPlaylistScreensUseCase:
    def __init__(
        self,
        *,
        playlist_repository: PlaylistRepository,
        screen_repository: ScreenRepository,
        assignment_repository: ScreenPlaylistAssignmentRepository,
        sync_state_repository: ScreenSyncStateRepository,
    ) -> None:
        self._playlist_repository = playlist_repository
        self._screen_repository = screen_repository
        self._assignment_repository = assignment_repository
        self._sync_state_repository = sync_state_repository

    async def __call__(self, command: AssignPlaylistScreensCommand) -> AssignPlaylistScreensResult:
        # Assignment writers lock the destination playlist, then screens in UUID order.
        # Serializing on the playlist also protects its existing assignment set.
        if (
            await self._playlist_repository.get_by_id(command.playlist_id, user_id=command.user_id)
            is None
        ):
            raise PlaylistNotFoundError()

        playlist = await self._playlist_repository.get_by_id(
            command.playlist_id,
            user_id=command.user_id,
            for_update=True,
        )
        if playlist is None:
            raise PlaylistNotFoundError()

        target_assignments = await self._assignment_repository.list_active_by_playlist_ids(
            [command.playlist_id]
        )
        requested_ids = sorted(command.screen_ids, key=str)
        screen_ids_to_lock = sorted(
            set(requested_ids) | {assignment.screen_id for assignment in target_assignments},
            key=str,
        )
        owned_screens = await self._screen_repository.get_owned_by_ids_for_update(
            screen_ids_to_lock,
            user_id=command.user_id,
        )
        owned_screen_ids = {screen.id for screen in owned_screens}
        if not set(requested_ids).issubset(owned_screen_ids):
            raise InvalidPlaylistScreenIdsError()

        target_assignments = await self._assignment_repository.list_active_by_playlist_ids(
            [command.playlist_id]
        )
        selected_assignments = await self._assignment_repository.list_active_by_screen_ids(
            requested_ids
        )
        active_by_screen = {
            assignment.screen_id: assignment
            for assignment in [*target_assignments, *selected_assignments]
        }
        requested_set = set(requested_ids)
        unassignments_by_id: dict[UUID, ScreenPlaylistAssignment] = {}
        assignments_to_create: list[ScreenPlaylistAssignment] = []
        changed_results: dict[UUID, Literal["ASSIGNED", "UNASSIGNED", "REASSIGNED"]] = {}

        for assignment in target_assignments:
            if assignment.screen_id not in requested_set:
                assignment.unassign()
                unassignments_by_id[assignment.id] = assignment
                changed_results[assignment.screen_id] = "UNASSIGNED"

        assigned_screen_ids: list[UUID] = []
        reassigned_screen_ids: list[UUID] = []
        for screen_id in requested_ids:
            current = active_by_screen.get(screen_id)
            if current is not None and current.playlist_id == command.playlist_id:
                continue
            if current is not None:
                current.unassign()
                unassignments_by_id[current.id] = current
                reassigned_screen_ids.append(screen_id)
                changed_results[screen_id] = "REASSIGNED"
            else:
                assigned_screen_ids.append(screen_id)
                changed_results[screen_id] = "ASSIGNED"
            assignments_to_create.append(
                ScreenPlaylistAssignment(screen_id=screen_id, playlist_id=command.playlist_id)
            )

        try:
            await self._assignment_repository.apply_bulk_changes(
                unassignments=list(unassignments_by_id.values()),
                assignments=assignments_to_create,
            )
        except PersistenceConflictError as error:
            raise ScreenAssignmentConflictError() from error

        screen_sync: list[PlaylistScreenSyncResult] = []
        for screen_id in sorted(changed_results, key=str):
            sync_state = await self._sync_state_repository.increment_desired_revision(screen_id)
            screen_sync.append(
                PlaylistScreenSyncResult(
                    screen_id=screen_id,
                    desired_revision=sync_state.desired_revision,
                    assignment_result=changed_results[screen_id],
                )
            )

        return AssignPlaylistScreensResult(
            playlist_id=command.playlist_id,
            assigned_screen_ids=assigned_screen_ids,
            unassigned_screen_ids=sorted(
                (
                    assignment.screen_id
                    for assignment in target_assignments
                    if assignment.screen_id not in requested_set
                ),
                key=str,
            ),
            reassigned_screen_ids=reassigned_screen_ids,
            screen_sync=screen_sync,
        )
