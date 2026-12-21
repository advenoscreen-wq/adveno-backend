"""Shared mocks and use-case fixtures for unit tests."""

from unittest.mock import AsyncMock, Mock

import pytest

from application.dtos.oauth import OAuthTokenResult, OAuthUserInfo
from application.use_cases.auth.exchange_oauth_handoff_use_case import (
    ExchangeOAuthHandoffUseCase,
)
from application.use_cases.auth.google_callback_use_case import GoogleCallbackUseCase
from application.use_cases.auth.google_signin_use_case import GoogleSigninUseCase
from application.use_cases.auth.logout_all_user_sessions_use_case import (
    LogoutAllUserSessionsUseCase,
)
from application.use_cases.auth.logout_user_session_use_case import LogoutUserSessionUseCase
from application.use_cases.auth.refresh_token_use_case import RefreshTokenUseCase
from application.use_cases.pairing.approve_screen_pairing_session_use_case import (
    ApproveScreenPairingSessionUseCase,
)
from application.use_cases.pairing.create_paired_screen_use_case import (
    CreatePairedScreenUseCase,
)
from application.use_cases.pairing.create_screen_pairing_session_use_case import (
    CreateScreenPairingSessionUseCase,
)
from application.use_cases.pairing.get_screen_pairing_session_status_use_case import (
    GetScreenPairingSessionStatusUseCase,
)
from application.use_cases.pairing.issue_paired_screen_credential_use_case import (
    IssuePairedScreenCredentialUseCase,
)
from application.use_cases.pairing.verify_screen_pairing_session_use_case import (
    VerifyScreenPairingSessionUseCase,
)
from application.use_cases.playlists.assign_playlist_screens_use_case import (
    AssignPlaylistScreensUseCase,
)
from application.use_cases.playlists.get_playlist_use_case import GetPlaylistUseCase
from application.use_cases.playlists.list_playlists_use_case import ListPlaylistsUseCase
from application.use_cases.screens.acknowledge_screen_sync_use_case import (
    AcknowledgeScreenSyncUseCase,
)
from application.use_cases.screens.authorize_screen_admin_session_use_case import (
    AuthorizeScreenAdminSessionUseCase,
)
from application.use_cases.screens.create_screen_admin_session_use_case import (
    CreateScreenAdminSessionUseCase,
)
from application.use_cases.screens.get_screen_use_case import GetScreenUseCase
from application.use_cases.screens.list_reconnect_screen_options_use_case import (
    ListReconnectScreenOptionsUseCase,
)
from application.use_cases.screens.logout_screen_use_case import LogoutScreenUseCase
from application.use_cases.screens.verify_screen_admin_session_use_case import (
    VerifyScreenAdminSessionUseCase,
)
from application.use_cases.screens.verify_screen_credential_use_case import (
    VerifyScreenCredentialUseCase,
)
from ports.repositories.media_asset_repository import MediaAssetRepository
from ports.repositories.playlist_item_repository import PlaylistItemRepository
from ports.repositories.playlist_repository import PlaylistRepository
from ports.repositories.screen_admin_session_repository import ScreenAdminSessionRepository
from ports.repositories.screen_credential_repository import ScreenCredentialRepository
from ports.repositories.screen_pairing_session_repository import (
    ScreenPairingSessionRepository,
)
from ports.repositories.screen_playlist_assignment_repository import (
    ScreenPlaylistAssignmentRepository,
)
from ports.repositories.screen_repository import ScreenRepository
from ports.repositories.screen_sync_state_repository import ScreenSyncStateRepository
from ports.repositories.user_repository import UserRepository
from ports.repositories.user_session_repository import UserSessionRepository
from ports.services.cache_service import CacheService
from ports.services.oauth_provider import OAuthProvider
from ports.services.pin_hasher import PinHasher
from ports.services.storage_service import StorageService, StoredObjectInfo


def _async_port_mock(port: type, *methods: str) -> Mock:
    port_mock = Mock(spec=port)
    for method in methods:
        setattr(port_mock, method, AsyncMock())
    return port_mock


@pytest.fixture
def user_repo() -> Mock:
    repository = _async_port_mock(UserRepository, "get_by_id", "save", "update")
    repository.get_by_id.return_value = None
    repository.save.side_effect = lambda user: user
    repository.update.side_effect = lambda user: user
    return repository


@pytest.fixture
def user_session_repo() -> Mock:
    repository = _async_port_mock(
        UserSessionRepository,
        "get_by_refresh_token_hash",
        "save",
        "update",
        "revoke_all_active_for_user",
    )
    repository.save.side_effect = lambda session: session
    repository.update.side_effect = lambda session: session
    return repository


@pytest.fixture
def cache_service() -> Mock:
    return _async_port_mock(
        CacheService,
        "set",
        "get",
        "delete",
        "pop",
        "pop_json_field_if_matches",
        "increment_with_ttl",
    )


@pytest.fixture
def oauth_provider() -> Mock:
    provider = _async_port_mock(
        OAuthProvider,
        "get_authorization_url",
        "exchange_code",
        "refresh_access_token",
        "get_user_info",
    )
    provider.get_authorization_url.return_value = (
        "https://provider.example/authorize?challenge=example"
    )
    provider.exchange_code.return_value = OAuthTokenResult("access", "refresh", "bearer", 3600)
    provider.refresh_access_token.return_value = OAuthTokenResult(
        "new-access", "new-refresh", "bearer", 3600
    )
    provider.get_user_info.return_value = OAuthUserInfo(
        provider_user_id="00000000-0000-0000-0000-000000000001",
        email="user@example.com",
        email_verified=True,
    )
    return provider


@pytest.fixture
def pairing_session_repo() -> Mock:
    repository = _async_port_mock(
        ScreenPairingSessionRepository,
        "get_by_id",
        "get_by_token_hash",
        "get_valid_session",
        "save",
        "update",
    )
    repository.save.side_effect = lambda session: session
    repository.update.side_effect = lambda session: session
    return repository


@pytest.fixture
def screen_repo() -> Mock:
    repository = _async_port_mock(
        ScreenRepository,
        "generate_screen_code",
        "get_detail_by_id",
        "get_by_id",
        "get_by_screen_code",
        "get_owned_by_ids_for_update",
        "list_all",
        "list_by_user_id",
        "list_with_dashboard_state_by_user_id",
        "count_by_user_id",
        "save",
        "update",
    )
    repository.generate_screen_code.return_value = "IRS-001"
    repository.save.side_effect = lambda screen: screen
    repository.update.side_effect = lambda screen: screen
    return repository


@pytest.fixture
def list_reconnect_screen_options_use_case(
    screen_repo: Mock,
) -> ListReconnectScreenOptionsUseCase:
    return ListReconnectScreenOptionsUseCase(screen_repository=screen_repo)


@pytest.fixture
def playlist_repo() -> Mock:
    return _async_port_mock(
        PlaylistRepository,
        "get_by_id",
        "list_management_data_by_user_id",
        "get_management_data_by_id",
    )


@pytest.fixture
def media_asset_repo() -> Mock:
    repository = _async_port_mock(
        MediaAssetRepository,
        "get_by_id",
        "list_usage_by_user_id",
        "get_playlist_usage",
        "get_screen_usage",
        "get_playback_analytics",
        "list_playlist_ids_by_media_asset_id",
        "save",
        "update",
    )
    repository.save.side_effect = lambda media: media
    repository.update.side_effect = lambda media: media
    return repository


@pytest.fixture
def playlist_item_repo() -> Mock:
    repository = _async_port_mock(
        PlaylistItemRepository,
        "list_by_media_asset_id",
        "delete_media_from_playlists",
        "update",
    )
    repository.update.side_effect = lambda item: item
    return repository


@pytest.fixture
def playlist_write_repo() -> Mock:
    repository = _async_port_mock(PlaylistRepository, "increment_versions")
    return repository


@pytest.fixture
def screen_assignment_repo() -> Mock:
    return _async_port_mock(
        ScreenPlaylistAssignmentRepository,
        "list_active_by_playlist_ids",
        "list_active_by_screen_ids",
        "apply_bulk_changes",
    )


@pytest.fixture
def screen_sync_state_repo() -> Mock:
    return _async_port_mock(
        ScreenSyncStateRepository,
        "get_by_screen_id",
        "increment_desired_revision",
        "save",
        "update",
    )


@pytest.fixture
def storage_service() -> Mock:
    service = Mock(spec=StorageService)
    service.get_public_url.return_value = "https://storage.example/public/media.png"
    service.inspect_object = AsyncMock(
        return_value=StoredObjectInfo(
            size=2048,
            mime_type="image/png",
            checksum="a" * 64,
            width=1920,
            height=1080,
        )
    )
    service.delete_object = AsyncMock()
    return service


@pytest.fixture
def assign_playlist_screens_use_case(
    playlist_repo: Mock,
    screen_repo: Mock,
    screen_assignment_repo: Mock,
    screen_sync_state_repo: Mock,
) -> AssignPlaylistScreensUseCase:
    return AssignPlaylistScreensUseCase(
        playlist_repository=playlist_repo,
        screen_repository=screen_repo,
        assignment_repository=screen_assignment_repo,
        sync_state_repository=screen_sync_state_repo,
    )


@pytest.fixture
def list_playlists_use_case(
    playlist_repo: Mock,
    storage_service: Mock,
) -> ListPlaylistsUseCase:
    return ListPlaylistsUseCase(
        playlist_repository=playlist_repo,
        storage_service=storage_service,
        bucket="media",
    )


@pytest.fixture
def get_playlist_use_case(
    playlist_repo: Mock,
    storage_service: Mock,
) -> GetPlaylistUseCase:
    return GetPlaylistUseCase(
        playlist_repository=playlist_repo,
        storage_service=storage_service,
        bucket="media",
    )


@pytest.fixture
def get_screen_use_case(
    screen_repo: Mock, playlist_repo: Mock, storage_service: Mock
) -> GetScreenUseCase:
    return GetScreenUseCase(
        screen_repository=screen_repo,
        playlist_repository=playlist_repo,
        storage_service=storage_service,
        media_storage_bucket="adveno",
    )


@pytest.fixture
def screen_credential_repo() -> Mock:
    repository = _async_port_mock(
        ScreenCredentialRepository,
        "get_by_hash",
        "get_by_id",
        "get_active_credential_by_screen",
        "get_active_credentials_by_screen",
        "save",
        "update",
    )
    repository.save.side_effect = lambda credential: credential
    repository.update.side_effect = lambda credential: credential
    return repository


@pytest.fixture
def screen_admin_session_repo() -> Mock:
    repository = _async_port_mock(
        ScreenAdminSessionRepository,
        "get_pending_pin_by_user_id",
        "get_by_user_id_and_token_hash",
        "save",
        "update",
        "revoke_pending_by_user_id",
    )
    repository.save.side_effect = lambda session: session
    repository.update.side_effect = lambda session: session
    return repository


@pytest.fixture
def pin_hasher() -> Mock:
    hasher = _async_port_mock(PinHasher, "hash_pin", "verify_pin")
    hasher.hash_pin.return_value = "scrypt$mock-hash"
    hasher.verify_pin.return_value = True
    return hasher


@pytest.fixture
def google_callback_use_case(
    oauth_provider: Mock,
    cache_service: Mock,
    user_repo: Mock,
    user_session_repo: Mock,
) -> GoogleCallbackUseCase:
    return GoogleCallbackUseCase(
        provider=oauth_provider,
        cache_service=cache_service,
        user_repository=user_repo,
        user_session_repository=user_session_repo,
        session_ttl_seconds=3600,
        handoff_ttl_seconds=60,
    )


@pytest.fixture
def google_signin_use_case(
    oauth_provider: Mock,
    cache_service: Mock,
) -> GoogleSigninUseCase:
    return GoogleSigninUseCase(
        provider=oauth_provider,
        cache_service=cache_service,
        state_ttl_seconds=600,
    )


@pytest.fixture
def exchange_oauth_handoff_use_case(cache_service: Mock) -> ExchangeOAuthHandoffUseCase:
    return ExchangeOAuthHandoffUseCase(cache_service=cache_service)


@pytest.fixture
def refresh_token_use_case(
    oauth_provider: Mock,
    user_session_repo: Mock,
) -> RefreshTokenUseCase:
    return RefreshTokenUseCase(
        provider=oauth_provider,
        user_session_repository=user_session_repo,
        session_ttl_seconds=3600,
    )


@pytest.fixture
def logout_user_session_use_case(user_session_repo: Mock) -> LogoutUserSessionUseCase:
    return LogoutUserSessionUseCase(user_session_repository=user_session_repo)


@pytest.fixture
def logout_all_user_sessions_use_case(
    user_session_repo: Mock,
) -> LogoutAllUserSessionsUseCase:
    return LogoutAllUserSessionsUseCase(user_session_repository=user_session_repo)


@pytest.fixture
def approve_screen_pairing_session_use_case(
    pairing_session_repo: Mock,
    screen_repo: Mock,
    screen_credential_repo: Mock,
) -> ApproveScreenPairingSessionUseCase:
    return ApproveScreenPairingSessionUseCase(
        pairing_session_repository=pairing_session_repo,
        screen_repository=screen_repo,
        screen_credential_repository=screen_credential_repo,
    )


@pytest.fixture
def create_paired_screen_use_case(
    pairing_session_repo: Mock,
    screen_repo: Mock,
    screen_credential_repo: Mock,
    screen_sync_state_repo: Mock,
) -> CreatePairedScreenUseCase:
    return CreatePairedScreenUseCase(
        pairing_session_repository=pairing_session_repo,
        screen_repository=screen_repo,
        screen_credential_repository=screen_credential_repo,
        screen_sync_state_repository=screen_sync_state_repo,
    )


@pytest.fixture
def create_screen_pairing_session_use_case(
    pairing_session_repo: Mock,
) -> CreateScreenPairingSessionUseCase:
    return CreateScreenPairingSessionUseCase(repository=pairing_session_repo)


@pytest.fixture
def get_screen_pairing_session_status_use_case(
    pairing_session_repo: Mock,
) -> GetScreenPairingSessionStatusUseCase:
    return GetScreenPairingSessionStatusUseCase(repository=pairing_session_repo)


@pytest.fixture
def issue_paired_screen_credential_use_case(
    pairing_session_repo: Mock,
    screen_repo: Mock,
    screen_credential_repo: Mock,
    screen_sync_state_repo: Mock,
) -> IssuePairedScreenCredentialUseCase:
    return IssuePairedScreenCredentialUseCase(
        pairing_session_repository=pairing_session_repo,
        screen_repository=screen_repo,
        screen_credential_repository=screen_credential_repo,
        screen_sync_state_repository=screen_sync_state_repo,
    )


@pytest.fixture
def verify_screen_pairing_session_use_case(
    pairing_session_repo: Mock,
) -> VerifyScreenPairingSessionUseCase:
    return VerifyScreenPairingSessionUseCase(repository=pairing_session_repo)


@pytest.fixture
def logout_screen_use_case(
    screen_repo: Mock,
    screen_credential_repo: Mock,
    screen_admin_session_repo: Mock,
) -> LogoutScreenUseCase:
    return LogoutScreenUseCase(
        screen_repository=screen_repo,
        credential_repository=screen_credential_repo,
        admin_session_repository=screen_admin_session_repo,
    )


@pytest.fixture
def create_screen_admin_session_use_case(
    screen_admin_session_repo: Mock,
    pin_hasher: Mock,
) -> CreateScreenAdminSessionUseCase:
    return CreateScreenAdminSessionUseCase(
        admin_session_repository=screen_admin_session_repo,
        pin_hasher=pin_hasher,
    )


@pytest.fixture
def verify_screen_admin_session_use_case(
    screen_repo: Mock,
    screen_credential_repo: Mock,
    screen_admin_session_repo: Mock,
    pin_hasher: Mock,
    cache_service: Mock,
) -> VerifyScreenAdminSessionUseCase:
    cache_service.increment_with_ttl.return_value = 1
    return VerifyScreenAdminSessionUseCase(
        screen_repository=screen_repo,
        credential_repository=screen_credential_repo,
        admin_session_repository=screen_admin_session_repo,
        pin_hasher=pin_hasher,
        cache_service=cache_service,
    )


@pytest.fixture
def authorize_screen_admin_session_use_case(
    screen_repo: Mock,
    screen_credential_repo: Mock,
    screen_admin_session_repo: Mock,
) -> AuthorizeScreenAdminSessionUseCase:
    return AuthorizeScreenAdminSessionUseCase(
        screen_repository=screen_repo,
        credential_repository=screen_credential_repo,
        admin_session_repository=screen_admin_session_repo,
    )


@pytest.fixture
def acknowledge_screen_sync_use_case(
    screen_repo: Mock,
    screen_credential_repo: Mock,
    screen_sync_state_repo: Mock,
) -> AcknowledgeScreenSyncUseCase:
    return AcknowledgeScreenSyncUseCase(
        screen_repository=screen_repo,
        credential_repository=screen_credential_repo,
        sync_state_repository=screen_sync_state_repo,
    )


@pytest.fixture
def verify_screen_credential_use_case(
    screen_repo: Mock,
    screen_credential_repo: Mock,
) -> VerifyScreenCredentialUseCase:
    return VerifyScreenCredentialUseCase(
        screen_repository=screen_repo,
        credential_repository=screen_credential_repo,
    )
