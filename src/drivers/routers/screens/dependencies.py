"""Dependencies for screen management routes."""

from typing import Annotated, cast

from fastapi import Depends, Header, Request, WebSocket
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from adapters.repositories.media_asset_repository import SqlAlchemyMediaAssetRepository
from adapters.repositories.playlist_item_repository import SqlAlchemyPlaylistItemRepository
from adapters.repositories.playlist_repository import SqlAlchemyPlaylistRepository
from adapters.repositories.screen_admin_session_repository import (
    SqlAlchemyScreenAdminSessionRepository,
)
from adapters.repositories.screen_credential_repository import (
    SqlAlchemyScreenCredentialRepository,
)
from adapters.repositories.screen_playback_event_repository import (
    SqlAlchemyScreenPlaybackEventRepository,
)
from adapters.repositories.screen_playlist_assignment_repository import (
    SqlAlchemyScreenPlaylistAssignmentRepository,
)
from adapters.repositories.screen_repository import SqlAlchemyScreenRepository
from adapters.repositories.screen_sync_state_repository import SqlAlchemyScreenSyncStateRepository
from application.exceptions.authentication import InvalidScreenCredentialError
from application.exceptions.screen import ExpiredScreenAdminSessionError
from application.use_cases.screens.acknowledge_screen_sync_use_case import (
    AcknowledgeScreenSyncUseCase,
)
from application.use_cases.screens.assign_playlist_use_case import AssignPlaylistUseCase
from application.use_cases.screens.authorize_screen_admin_session_use_case import (
    AuthorizeScreenAdminSessionUseCase,
)
from application.use_cases.screens.check_screen_sync_use_case import CheckScreenSyncUseCase
from application.use_cases.screens.create_screen_admin_session_use_case import (
    CreateScreenAdminSessionUseCase,
)
from application.use_cases.screens.delete_screen_use_case import DeleteScreenUseCase
from application.use_cases.screens.disconnect_screen_use_case import DisconnectScreenUseCase
from application.use_cases.screens.get_assigned_playlist_use_case import (
    GetAssignedPlaylistUseCase,
)
from application.use_cases.screens.get_screen_playback_logs_use_case import (
    GetScreenPlaybackLogsUseCase,
)
from application.use_cases.screens.get_screen_use_case import GetScreenUseCase
from application.use_cases.screens.list_reconnect_screen_options_use_case import (
    ListReconnectScreenOptionsUseCase,
)
from application.use_cases.screens.list_screens_use_case import ListScreensUseCase
from application.use_cases.screens.logout_screen_use_case import LogoutScreenUseCase
from application.use_cases.screens.report_screen_playback_events_use_case import (
    ReportScreenPlaybackEventsUseCase,
)
from application.use_cases.screens.results import ProtectedScreenAdminSession
from application.use_cases.screens.revoke_screen_admin_session_use_case import (
    RevokeScreenAdminSessionUseCase,
)
from application.use_cases.screens.send_screen_action_use_case import SendScreenActionUseCase
from application.use_cases.screens.unassign_playlist_use_case import UnassignPlaylistUseCase
from application.use_cases.screens.update_screen_use_case import UpdateScreenUseCase
from application.use_cases.screens.verify_screen_admin_session_use_case import (
    VerifyScreenAdminSessionUseCase,
)
from application.use_cases.screens.verify_screen_credential_use_case import (
    VerifyScreenCredentialUseCase,
)
from drivers.core.screen_connection_manager import ScreenConnectionManager
from drivers.database.database import session_dependency
from drivers.routers.dependencies import CacheService, PinHasherDependency, SettingsDependency
from drivers.routers.media.dependencies import StorageServiceDependency
from drivers.routers.screens.connection_service import ScreenConnectionService
from ports.repositories.media_asset_repository import MediaAssetRepository
from ports.repositories.playlist_item_repository import PlaylistItemRepository
from ports.repositories.playlist_repository import PlaylistRepository
from ports.repositories.screen_admin_session_repository import ScreenAdminSessionRepository
from ports.repositories.screen_credential_repository import ScreenCredentialRepository
from ports.repositories.screen_playback_event_repository import ScreenPlaybackEventRepository
from ports.repositories.screen_playlist_assignment_repository import (
    ScreenPlaylistAssignmentRepository,
)
from ports.repositories.screen_repository import ScreenRepository
from ports.repositories.screen_sync_state_repository import ScreenSyncStateRepository
from ports.services.screen_command_dispatcher import ScreenCommandDispatcher


def get_screen_repository(
    session: Annotated[AsyncSession, Depends(session_dependency)],
) -> ScreenRepository:
    """Build the request-scoped screen repository."""
    return SqlAlchemyScreenRepository(session)


ScreenRepositoryDependency = Annotated[
    ScreenRepository,
    Depends(get_screen_repository),
]


def get_playlist_repository(
    session: Annotated[AsyncSession, Depends(session_dependency)],
) -> PlaylistRepository:
    return SqlAlchemyPlaylistRepository(session)


def get_playlist_item_repository(
    session: Annotated[AsyncSession, Depends(session_dependency)],
) -> PlaylistItemRepository:
    return SqlAlchemyPlaylistItemRepository(session)


def get_media_asset_repository(
    session: Annotated[AsyncSession, Depends(session_dependency)],
) -> MediaAssetRepository:
    return SqlAlchemyMediaAssetRepository(session)


def get_assignment_repository(
    session: Annotated[AsyncSession, Depends(session_dependency)],
) -> ScreenPlaylistAssignmentRepository:
    return SqlAlchemyScreenPlaylistAssignmentRepository(session)


def get_sync_state_repository(
    session: Annotated[AsyncSession, Depends(session_dependency)],
) -> ScreenSyncStateRepository:
    return SqlAlchemyScreenSyncStateRepository(session)


def get_screen_credential_repository(
    session: Annotated[AsyncSession, Depends(session_dependency)],
) -> ScreenCredentialRepository:
    return SqlAlchemyScreenCredentialRepository(session)


def get_screen_admin_session_repository(
    session: Annotated[AsyncSession, Depends(session_dependency)],
) -> ScreenAdminSessionRepository:
    return SqlAlchemyScreenAdminSessionRepository(session)


ScreenAdminSessionRepositoryDependency = Annotated[
    ScreenAdminSessionRepository,
    Depends(get_screen_admin_session_repository),
]


def get_create_screen_admin_session_use_case(
    admin_session_repository: ScreenAdminSessionRepositoryDependency,
    pin_hasher: PinHasherDependency,
) -> CreateScreenAdminSessionUseCase:
    return CreateScreenAdminSessionUseCase(
        admin_session_repository=admin_session_repository,
        pin_hasher=pin_hasher,
    )


CreateScreenAdminSession = Annotated[
    CreateScreenAdminSessionUseCase,
    Depends(get_create_screen_admin_session_use_case),
]


def get_verify_screen_admin_session_use_case(
    screen_repository: ScreenRepositoryDependency,
    credential_repository: Annotated[
        ScreenCredentialRepository,
        Depends(get_screen_credential_repository),
    ],
    admin_session_repository: ScreenAdminSessionRepositoryDependency,
    pin_hasher: PinHasherDependency,
    cache_service: CacheService,
) -> VerifyScreenAdminSessionUseCase:
    return VerifyScreenAdminSessionUseCase(
        screen_repository=screen_repository,
        credential_repository=credential_repository,
        admin_session_repository=admin_session_repository,
        pin_hasher=pin_hasher,
        cache_service=cache_service,
    )


VerifyScreenAdminSession = Annotated[
    VerifyScreenAdminSessionUseCase,
    Depends(get_verify_screen_admin_session_use_case),
]


def get_authorize_screen_admin_session_use_case(
    screen_repository: ScreenRepositoryDependency,
    credential_repository: Annotated[
        ScreenCredentialRepository,
        Depends(get_screen_credential_repository),
    ],
    admin_session_repository: ScreenAdminSessionRepositoryDependency,
) -> AuthorizeScreenAdminSessionUseCase:
    return AuthorizeScreenAdminSessionUseCase(
        screen_repository=screen_repository,
        credential_repository=credential_repository,
        admin_session_repository=admin_session_repository,
    )


AuthorizeScreenAdminSession = Annotated[
    AuthorizeScreenAdminSessionUseCase,
    Depends(get_authorize_screen_admin_session_use_case),
]


def get_revoke_screen_admin_session_use_case(
    admin_session_repository: ScreenAdminSessionRepositoryDependency,
) -> RevokeScreenAdminSessionUseCase:
    return RevokeScreenAdminSessionUseCase(
        admin_session_repository=admin_session_repository,
    )


RevokeScreenAdminSession = Annotated[
    RevokeScreenAdminSessionUseCase,
    Depends(get_revoke_screen_admin_session_use_case),
]


def get_screen_playback_event_repository(
    session: Annotated[AsyncSession, Depends(session_dependency)],
) -> ScreenPlaybackEventRepository:
    return SqlAlchemyScreenPlaybackEventRepository(session)


def get_report_screen_playback_events_use_case(
    screen_repository: ScreenRepositoryDependency,
    credential_repository: Annotated[
        ScreenCredentialRepository,
        Depends(get_screen_credential_repository),
    ],
    playback_event_repository: Annotated[
        ScreenPlaybackEventRepository,
        Depends(get_screen_playback_event_repository),
    ],
) -> ReportScreenPlaybackEventsUseCase:
    return ReportScreenPlaybackEventsUseCase(
        screen_repository=screen_repository,
        credential_repository=credential_repository,
        playback_event_repository=playback_event_repository,
    )


ReportScreenPlaybackEvents = Annotated[
    ReportScreenPlaybackEventsUseCase,
    Depends(get_report_screen_playback_events_use_case),
]


def get_screen_playback_logs_use_case(
    screen_repository: ScreenRepositoryDependency,
    playback_event_repository: Annotated[
        ScreenPlaybackEventRepository,
        Depends(get_screen_playback_event_repository),
    ],
    storage_service: StorageServiceDependency,
    settings: SettingsDependency,
) -> GetScreenPlaybackLogsUseCase:
    return GetScreenPlaybackLogsUseCase(
        screen_repository=screen_repository,
        playback_event_repository=playback_event_repository,
        storage_service=storage_service,
        bucket=settings.media_storage_bucket,
    )


GetScreenPlaybackLogs = Annotated[
    GetScreenPlaybackLogsUseCase,
    Depends(get_screen_playback_logs_use_case),
]


def get_update_screen_use_case(
    repository: ScreenRepositoryDependency,
) -> UpdateScreenUseCase:
    return UpdateScreenUseCase(repository=repository)


UpdateScreen = Annotated[UpdateScreenUseCase, Depends(get_update_screen_use_case)]


def get_check_screen_sync_use_case(
    screen_repository: ScreenRepositoryDependency,
    credential_repository: Annotated[
        ScreenCredentialRepository,
        Depends(get_screen_credential_repository),
    ],
    sync_state_repository: Annotated[
        ScreenSyncStateRepository,
        Depends(get_sync_state_repository),
    ],
) -> CheckScreenSyncUseCase:
    return CheckScreenSyncUseCase(
        screen_repository=screen_repository,
        credential_repository=credential_repository,
        sync_state_repository=sync_state_repository,
    )


CheckScreenSync = Annotated[
    CheckScreenSyncUseCase,
    Depends(get_check_screen_sync_use_case),
]


def get_acknowledge_screen_sync_use_case(
    screen_repository: ScreenRepositoryDependency,
    credential_repository: Annotated[
        ScreenCredentialRepository,
        Depends(get_screen_credential_repository),
    ],
    sync_state_repository: Annotated[
        ScreenSyncStateRepository,
        Depends(get_sync_state_repository),
    ],
) -> AcknowledgeScreenSyncUseCase:
    return AcknowledgeScreenSyncUseCase(
        screen_repository=screen_repository,
        credential_repository=credential_repository,
        sync_state_repository=sync_state_repository,
    )


AcknowledgeScreenSync = Annotated[
    AcknowledgeScreenSyncUseCase,
    Depends(get_acknowledge_screen_sync_use_case),
]


def get_assigned_playlist_use_case(
    screen_repository: ScreenRepositoryDependency,
    credential_repository: Annotated[
        ScreenCredentialRepository,
        Depends(get_screen_credential_repository),
    ],
    assignment_repository: Annotated[
        ScreenPlaylistAssignmentRepository,
        Depends(get_assignment_repository),
    ],
    playlist_repository: Annotated[PlaylistRepository, Depends(get_playlist_repository)],
    playlist_item_repository: Annotated[
        PlaylistItemRepository,
        Depends(get_playlist_item_repository),
    ],
    media_repository: Annotated[MediaAssetRepository, Depends(get_media_asset_repository)],
    storage_service: StorageServiceDependency,
    settings: SettingsDependency,
) -> GetAssignedPlaylistUseCase:
    return GetAssignedPlaylistUseCase(
        screen_repository=screen_repository,
        credential_repository=credential_repository,
        assignment_repository=assignment_repository,
        playlist_repository=playlist_repository,
        playlist_item_repository=playlist_item_repository,
        media_repository=media_repository,
        storage_service=storage_service,
        bucket=settings.media_storage_bucket,
    )


GetAssignedPlaylist = Annotated[
    GetAssignedPlaylistUseCase,
    Depends(get_assigned_playlist_use_case),
]


async def get_screen_device_credential(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(HTTPBearer(auto_error=False)),
    ],
) -> str:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise InvalidScreenCredentialError()
    return credentials.credentials


ScreenDeviceCredential = Annotated[str, Depends(get_screen_device_credential)]


async def get_protected_screen_admin_session(
    use_case: AuthorizeScreenAdminSession,
    credential: ScreenDeviceCredential,
    session_token: Annotated[str | None, Header(alias="X-Admin-Session")] = None,
) -> ProtectedScreenAdminSession:
    if not session_token:
        raise ExpiredScreenAdminSessionError()
    return await use_case(credential=credential, session_token=session_token)


ProtectedScreenAdminSessionDependency = Annotated[
    ProtectedScreenAdminSession,
    Depends(get_protected_screen_admin_session),
]


def get_list_screens_use_case(
    screen_repository: ScreenRepositoryDependency,
) -> ListScreensUseCase:
    return ListScreensUseCase(screen_repository=screen_repository)


ListScreens = Annotated[ListScreensUseCase, Depends(get_list_screens_use_case)]


def get_list_reconnect_screen_options_use_case(
    screen_repository: ScreenRepositoryDependency,
) -> ListReconnectScreenOptionsUseCase:
    return ListReconnectScreenOptionsUseCase(screen_repository=screen_repository)


ListReconnectScreenOptions = Annotated[
    ListReconnectScreenOptionsUseCase,
    Depends(get_list_reconnect_screen_options_use_case),
]


def get_get_screen_use_case(
    screen_repository: ScreenRepositoryDependency,
    playlist_repository: Annotated[PlaylistRepository, Depends(get_playlist_repository)],
    storage_service: StorageServiceDependency,
    settings: SettingsDependency,
) -> GetScreenUseCase:
    return GetScreenUseCase(
        screen_repository=screen_repository,
        playlist_repository=playlist_repository,
        storage_service=storage_service,
        media_storage_bucket=settings.media_storage_bucket,
    )


GetScreen = Annotated[GetScreenUseCase, Depends(get_get_screen_use_case)]


def get_assign_playlist_use_case(
    screen_repository: ScreenRepositoryDependency,
    playlist_repository: Annotated[PlaylistRepository, Depends(get_playlist_repository)],
    assignment_repository: Annotated[
        ScreenPlaylistAssignmentRepository,
        Depends(get_assignment_repository),
    ],
    sync_state_repository: Annotated[
        ScreenSyncStateRepository,
        Depends(get_sync_state_repository),
    ],
) -> AssignPlaylistUseCase:
    return AssignPlaylistUseCase(
        screen_repository=screen_repository,
        playlist_repository=playlist_repository,
        assignment_repository=assignment_repository,
        sync_state_repository=sync_state_repository,
    )


AssignPlaylist = Annotated[AssignPlaylistUseCase, Depends(get_assign_playlist_use_case)]


def get_unassign_playlist_use_case(
    screen_repository: ScreenRepositoryDependency,
    assignment_repository: Annotated[
        ScreenPlaylistAssignmentRepository,
        Depends(get_assignment_repository),
    ],
    sync_state_repository: Annotated[
        ScreenSyncStateRepository,
        Depends(get_sync_state_repository),
    ],
) -> UnassignPlaylistUseCase:
    return UnassignPlaylistUseCase(
        screen_repository=screen_repository,
        assignment_repository=assignment_repository,
        sync_state_repository=sync_state_repository,
    )


UnassignPlaylist = Annotated[
    UnassignPlaylistUseCase,
    Depends(get_unassign_playlist_use_case),
]


def get_delete_screen_use_case(
    screen_repository: ScreenRepositoryDependency,
) -> DeleteScreenUseCase:
    return DeleteScreenUseCase(screen_repository=screen_repository)


DeleteScreen = Annotated[DeleteScreenUseCase, Depends(get_delete_screen_use_case)]


def get_disconnect_screen_use_case(
    screen_repository: ScreenRepositoryDependency,
    credential_repository: Annotated[
        ScreenCredentialRepository,
        Depends(get_screen_credential_repository),
    ],
) -> DisconnectScreenUseCase:
    return DisconnectScreenUseCase(
        screen_repository=screen_repository,
        credential_repository=credential_repository,
    )


DisconnectScreen = Annotated[
    DisconnectScreenUseCase,
    Depends(get_disconnect_screen_use_case),
]


def get_screen_command_dispatcher(request: Request) -> ScreenCommandDispatcher:
    return cast(ScreenCommandDispatcher, request.app.state.screen_connection_manager)


ScreenCommandDispatcherDependency = Annotated[
    ScreenCommandDispatcher,
    Depends(get_screen_command_dispatcher),
]


def get_screen_connection_manager(websocket: WebSocket) -> ScreenConnectionManager:
    return cast(ScreenConnectionManager, websocket.app.state.screen_connection_manager)


ScreenConnectionManagerDependency = Annotated[
    ScreenConnectionManager,
    Depends(get_screen_connection_manager),
]


def get_screen_connection_service(websocket: WebSocket) -> ScreenConnectionService:
    return ScreenConnectionService(
        cast(async_sessionmaker[AsyncSession], websocket.app.state.session_factory)
    )


ScreenConnectionServiceDependency = Annotated[
    ScreenConnectionService,
    Depends(get_screen_connection_service),
]


def get_send_screen_action_use_case(
    screen_repository: ScreenRepositoryDependency,
    command_dispatcher: ScreenCommandDispatcherDependency,
) -> SendScreenActionUseCase:
    return SendScreenActionUseCase(
        screen_repository=screen_repository,
        command_dispatcher=command_dispatcher,
    )


SendScreenAction = Annotated[
    SendScreenActionUseCase,
    Depends(get_send_screen_action_use_case),
]


def get_logout_screen_use_case(
    screen_repository: ScreenRepositoryDependency,
    credential_repository: Annotated[
        ScreenCredentialRepository,
        Depends(get_screen_credential_repository),
    ],
    admin_session_repository: ScreenAdminSessionRepositoryDependency,
) -> LogoutScreenUseCase:
    return LogoutScreenUseCase(
        screen_repository=screen_repository,
        credential_repository=credential_repository,
        admin_session_repository=admin_session_repository,
    )


LogoutScreen = Annotated[LogoutScreenUseCase, Depends(get_logout_screen_use_case)]


def get_verify_screen_credential_use_case(
    screen_repository: ScreenRepositoryDependency,
    credential_repository: Annotated[
        ScreenCredentialRepository,
        Depends(get_screen_credential_repository),
    ],
) -> VerifyScreenCredentialUseCase:
    return VerifyScreenCredentialUseCase(
        screen_repository=screen_repository,
        credential_repository=credential_repository,
    )


VerifyScreenCredential = Annotated[
    VerifyScreenCredentialUseCase,
    Depends(get_verify_screen_credential_use_case),
]
