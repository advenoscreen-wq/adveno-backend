"""Representative PostgreSQL coverage for all domain repositories."""

from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from adapters.repositories.domain_repositories import (
    SqlAlchemyAuditLogRepository,
    SqlAlchemyMediaAssetRepository,
    SqlAlchemyPlaylistItemRepository,
    SqlAlchemyPlaylistRepository,
    SqlAlchemyScreenCredentialRepository,
    SqlAlchemyScreenPairingSessionRepository,
    SqlAlchemyScreenPlaylistAssignmentRepository,
    SqlAlchemyScreenRepository,
    SqlAlchemyScreenSyncStateRepository,
    SqlAlchemyUserRepository,
)
from domain.entities.entities import (
    AuditLog,
    MediaAsset,
    Playlist,
    PlaylistItem,
    Screen,
    ScreenCredential,
    ScreenPairingSession,
    ScreenPlaylistAssignment,
    ScreenSyncState,
    User,
)
from domain.value_object import MediaType, PairingSessionStatus, PairingType


@pytest.mark.integration
async def test_all_domain_repositories_round_trip_entities(
    integration_session: AsyncSession,
) -> None:
    admin = User(id=uuid4())
    screen = Screen(user_id=admin.id, screen_code="SCR-1", name="Lobby")
    media = MediaAsset(
        name="welcome",
        media_type=MediaType.IMAGE,
        mime_type="image/png",
        storage_path="media/welcome.png",
        file_size=10,
        checksum="checksum",
        user_id=admin.id,
    )
    playlist = Playlist(name="Lobby playlist", user_id=admin.id)

    await integration_session.execute(
        text("INSERT INTO auth.users (id) VALUES (:id)"), {"id": admin.id}
    )
    await SqlAlchemyUserRepository(integration_session).save(admin)
    await SqlAlchemyScreenRepository(integration_session).save(screen)
    await SqlAlchemyMediaAssetRepository(integration_session).save(media)
    await SqlAlchemyPlaylistRepository(integration_session).save(playlist)

    pairing = ScreenPairingSession.create(
        "pairing-hash",
        timedelta(minutes=5),
        pairing_type=PairingType.RECONNECT_EXISTING,
    )
    pairing.mark_as_connecting(screen_id=screen.id)
    credential = ScreenCredential(screen_id=screen.id, credential_hash="credential-hash")
    item = PlaylistItem(playlist_id=playlist.id, media_asset_id=media.id, position=1)
    assignment = ScreenPlaylistAssignment(screen_id=screen.id, playlist_id=playlist.id)
    sync_state = ScreenSyncState(screen_id=screen.id)
    audit = AuditLog(action="SCREEN_REGISTERED", admin_id=admin.id, screen_id=screen.id)

    pairing_repository = SqlAlchemyScreenPairingSessionRepository(integration_session)
    await pairing_repository.save(pairing)
    await SqlAlchemyScreenCredentialRepository(integration_session).save(credential)
    await SqlAlchemyPlaylistItemRepository(integration_session).save(item)
    await SqlAlchemyScreenPlaylistAssignmentRepository(integration_session).save(assignment)
    await SqlAlchemyScreenSyncStateRepository(integration_session).save(sync_state)
    await SqlAlchemyAuditLogRepository(integration_session).save(audit)

    assert await SqlAlchemyUserRepository(integration_session).get_by_id(admin.id)
    persisted_pairing = await pairing_repository.get_by_id(pairing.id)
    assert persisted_pairing is not None
    assert persisted_pairing.status is PairingSessionStatus.CONNECTING
    assert persisted_pairing.screen_id == screen.id
    assert await pairing_repository.get_by_token_hash(pairing.token_hash)
    assert await SqlAlchemyScreenCredentialRepository(integration_session).get_by_id(credential.id)
    assert await SqlAlchemyMediaAssetRepository(integration_session).get_by_id(media.id)
    assert await SqlAlchemyPlaylistRepository(integration_session).get_by_id(playlist.id)
    assert await SqlAlchemyPlaylistItemRepository(integration_session).list_by_playlist_id(
        playlist.id
    )
    assert await SqlAlchemyScreenPlaylistAssignmentRepository(
        integration_session
    ).get_active_by_screen_id(screen.id)
    assert await SqlAlchemyScreenSyncStateRepository(integration_session).get_by_screen_id(
        screen.id
    )
    assert await SqlAlchemyAuditLogRepository(integration_session).list_by_screen_id(screen.id)
