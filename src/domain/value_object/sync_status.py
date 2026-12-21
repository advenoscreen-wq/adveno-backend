from enum import StrEnum


class SyncStatus(StrEnum):
    """Screen synchronization lifecycle state."""

    PENDING = "PENDING"
    SYNCING = "SYNCING"
    SYNCED = "SYNCED"
    FAILED = "FAILED"


class SyncDisplayStatus(StrEnum):
    """Derived synchronization state shown in screen details."""

    SYNC_REQUIRED = "SYNC_REQUIRED"
    SYNCING = "SYNCING"
    SYNCED = "SYNCED"
