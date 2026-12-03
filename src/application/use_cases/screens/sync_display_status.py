"""Derive a user-facing synchronization state from persisted sync details."""

from datetime import UTC, datetime, timedelta

from domain import ScreenSyncState, SyncDisplayStatus, SyncStatus

SYNCING_STALE_AFTER = timedelta(minutes=5)


def get_sync_display_status(
    sync_state: ScreenSyncState | None,
    *,
    now: datetime | None = None,
) -> SyncDisplayStatus | None:
    """Return the display state, expiring unacknowledged sync starts after five minutes."""
    if sync_state is None:
        return None
    if sync_state.desired_revision == sync_state.applied_revision:
        return SyncDisplayStatus.SYNCED
    current_time = now or datetime.now(UTC)
    if (
        sync_state.sync_status is SyncStatus.SYNCING
        and sync_state.last_sync_started_at is not None
        and current_time - sync_state.last_sync_started_at <= SYNCING_STALE_AFTER
    ):
        return SyncDisplayStatus.SYNCING
    return SyncDisplayStatus.SYNC_REQUIRED
