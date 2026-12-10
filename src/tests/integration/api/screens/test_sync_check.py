"""Integration tests for a TV screen's synchronization check."""

import hashlib
from uuid import UUID

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from adapters.repositories.domain_repositories import SqlAlchemyScreenRepository
from adapters.repositories.screen_credential_repository import (
    SqlAlchemyScreenCredentialRepository,
)
from adapters.repositories.screen_sync_state_repository import (
    SqlAlchemyScreenSyncStateRepository,
)
from domain import Screen, ScreenCredential, ScreenSyncState
from domain.value_object import ScreenStatus, SyncStatus

pytestmark = pytest.mark.integration

USER_ID = UUID("00000000-0000-0000-0000-000000000099")


async def test_sync_check_returns_need_sync_and_records_heartbeat(
    client: httpx.AsyncClient,
    integration_session: AsyncSession,
) -> None:
    raw_credential = "tv-device-secret"
    screen_repository = SqlAlchemyScreenRepository(integration_session)
    credential_repository = SqlAlchemyScreenCredentialRepository(integration_session)
    screen = await screen_repository.save(Screen(user_id=USER_ID, name="Lobby TV"))
    credential = await credential_repository.save(
        ScreenCredential(
            screen_id=screen.id,
            credential_hash=hashlib.sha256(raw_credential.encode()).hexdigest(),
        )
    )
    await SqlAlchemyScreenSyncStateRepository(integration_session).save(
        ScreenSyncState(screen_id=screen.id, desired_revision=3, applied_revision=2)
    )
    await integration_session.commit()

    response = await client.post(
        "/api/v1/screens/sync-check",
        headers={"Authorization": f"Bearer {raw_credential}"},
    )

    assert response.status_code == 200
    assert response.json() == {"need_sync": True, "desired_revision": 3}
    updated_screen = await screen_repository.get_by_id(screen.id)
    updated_credential = await credential_repository.get_by_id(credential.id)
    assert updated_screen is not None and updated_screen.last_seen_at is not None
    assert updated_credential is not None and updated_credential.last_used_at is not None
    integration_session.expire_all()
    sync_state = await SqlAlchemyScreenSyncStateRepository(integration_session).get_by_screen_id(
        screen.id
    )
    assert sync_state is not None
    assert sync_state.sync_status is SyncStatus.SYNCING
    assert sync_state.last_sync_started_at is not None


async def test_sync_check_returns_false_when_revisions_match(
    client: httpx.AsyncClient,
    integration_session: AsyncSession,
) -> None:
    raw_credential = "already-synced-device"
    screen = await SqlAlchemyScreenRepository(integration_session).save(
        Screen(user_id=USER_ID, name="Synced TV")
    )
    await SqlAlchemyScreenCredentialRepository(integration_session).save(
        ScreenCredential(
            screen_id=screen.id,
            credential_hash=hashlib.sha256(raw_credential.encode()).hexdigest(),
        )
    )
    await SqlAlchemyScreenSyncStateRepository(integration_session).save(
        ScreenSyncState(screen_id=screen.id, desired_revision=2, applied_revision=2)
    )
    await integration_session.commit()

    response = await client.post(
        "/api/v1/screens/sync-check",
        headers={"Authorization": f"Bearer {raw_credential}"},
    )

    assert response.status_code == 200
    assert response.json() == {"need_sync": False, "desired_revision": 2}
    state = await SqlAlchemyScreenSyncStateRepository(integration_session).get_by_screen_id(
        screen.id
    )
    assert state is not None
    assert state.sync_status is SyncStatus.PENDING
    assert state.last_sync_started_at is None


async def test_sync_check_creates_missing_state_as_full_sync_required(
    client: httpx.AsyncClient,
    integration_session: AsyncSession,
) -> None:
    raw_credential = "missing-sync-state-device"
    screen = await SqlAlchemyScreenRepository(integration_session).save(
        Screen(user_id=USER_ID, name="Legacy TV")
    )
    await SqlAlchemyScreenCredentialRepository(integration_session).save(
        ScreenCredential(
            screen_id=screen.id,
            credential_hash=hashlib.sha256(raw_credential.encode()).hexdigest(),
        )
    )
    await integration_session.commit()

    response = await client.post(
        "/api/v1/screens/sync-check",
        headers={"Authorization": f"Bearer {raw_credential}"},
    )

    assert response.status_code == 200
    assert response.json() == {"need_sync": True, "desired_revision": 1}
    state = await SqlAlchemyScreenSyncStateRepository(integration_session).get_by_screen_id(
        screen.id
    )
    assert state is not None
    assert (state.desired_revision, state.applied_revision) == (1, 0)
    assert state.sync_status is SyncStatus.SYNCING
    assert state.last_sync_started_at is not None


async def test_sync_check_rejects_invalid_or_missing_device_credential(
    client: httpx.AsyncClient,
) -> None:
    for headers in ({}, {"Authorization": "Bearer invalid-device-secret"}):
        response = await client.post("/api/v1/screens/sync-check", headers=headers)
        assert response.status_code == (401 if not headers else 404)
        assert response.json()["error"]["code"] == (
            "INVALID_SCREEN_CREDENTIAL" if not headers else "SCREEN_NOT_FOUND"
        )


@pytest.mark.parametrize(
    "screen_status",
    [ScreenStatus.ACTIVE, ScreenStatus.INACTIVE],
)
async def test_sync_check_rejects_revoked_credential(
    client: httpx.AsyncClient,
    integration_session: AsyncSession,
    screen_status: ScreenStatus,
) -> None:
    raw_credential = f"device-{screen_status}-revoked"
    screen = await SqlAlchemyScreenRepository(integration_session).save(
        Screen(user_id=USER_ID, name="Disconnected TV", status=screen_status)
    )
    credential = ScreenCredential(
        screen_id=screen.id,
        credential_hash=hashlib.sha256(raw_credential.encode()).hexdigest(),
    )
    credential.revoke()
    await SqlAlchemyScreenCredentialRepository(integration_session).save(credential)
    await integration_session.commit()

    response = await client.post(
        "/api/v1/screens/sync-check",
        headers={"Authorization": f"Bearer {raw_credential}"},
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "SCREEN_DISCONNECTED"


async def test_sync_check_reactivates_inactive_screen_with_valid_credential(
    client: httpx.AsyncClient,
    integration_session: AsyncSession,
) -> None:
    raw_credential = "inactive-screen-valid-device"
    screen_repository = SqlAlchemyScreenRepository(integration_session)
    screen = await screen_repository.save(
        Screen(user_id=USER_ID, name="Disconnected TV", status=ScreenStatus.INACTIVE)
    )
    await SqlAlchemyScreenCredentialRepository(integration_session).save(
        ScreenCredential(
            screen_id=screen.id,
            credential_hash=hashlib.sha256(raw_credential.encode()).hexdigest(),
        )
    )
    await SqlAlchemyScreenSyncStateRepository(integration_session).save(
        ScreenSyncState(screen_id=screen.id, desired_revision=1, applied_revision=0)
    )
    await integration_session.commit()

    response = await client.post(
        "/api/v1/screens/sync-check",
        headers={"Authorization": f"Bearer {raw_credential}"},
    )

    assert response.status_code == 200
    assert response.json() == {"need_sync": True, "desired_revision": 1}
    integration_session.expire_all()
    updated_screen = await screen_repository.get_by_id(screen.id)
    assert updated_screen is not None
    assert updated_screen.status is ScreenStatus.ACTIVE
    assert updated_screen.last_seen_at is not None
