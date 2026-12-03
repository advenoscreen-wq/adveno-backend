"""Issue a fresh screen credential after pairing has completed."""

import hashlib
import hmac
import secrets

from application.exceptions.pairing import (
    PairingScreenNotFoundError,
    PairingSessionExpiredError,
    PairingSessionNotFoundError,
    PairingSessionNotPairedError,
)
from application.use_cases.pairing.commands import IssuePairedScreenCredentialCommand
from application.use_cases.pairing.results import IssuePairedScreenCredentialResult
from domain.entities.common import utc_now
from domain.entities.screen_credential import ScreenCredential
from domain.value_object import PairingSessionStatus
from ports.repositories.screen_admin_session_repository import ScreenAdminSessionRepository
from ports.repositories.screen_credential_repository import ScreenCredentialRepository
from ports.repositories.screen_pairing_session_repository import (
    ScreenPairingSessionRepository,
)
from ports.repositories.screen_repository import ScreenRepository
from ports.repositories.screen_sync_state_repository import ScreenSyncStateRepository


class IssuePairedScreenCredentialUseCase:
    def __init__(
        self,
        *,
        pairing_session_repository: ScreenPairingSessionRepository,
        screen_repository: ScreenRepository,
        screen_credential_repository: ScreenCredentialRepository,
        screen_sync_state_repository: ScreenSyncStateRepository,
        screen_admin_session_repository: ScreenAdminSessionRepository,
    ) -> None:
        self._pairing_session_repository = pairing_session_repository
        self._screen_repository = screen_repository
        self._screen_credential_repository = screen_credential_repository
        self._screen_sync_state_repository = screen_sync_state_repository
        self._screen_admin_session_repository = screen_admin_session_repository

    async def __call__(
        self, command: IssuePairedScreenCredentialCommand
    ) -> IssuePairedScreenCredentialResult:
        token_hash = hashlib.sha256(command.pairing_token.encode("utf-8")).hexdigest()
        session = await self._pairing_session_repository.get_by_id(
            command.session_id,
            for_update=True,
        )
        if session is None or not hmac.compare_digest(session.token_hash, token_hash):
            raise PairingSessionNotFoundError()
        if session.status is PairingSessionStatus.EXPIRED or (
            session.status in (PairingSessionStatus.PENDING, PairingSessionStatus.CONNECTING)
            and session.is_expired()
        ):
            raise PairingSessionExpiredError()
        if (
            session.status
            not in (
                PairingSessionStatus.CONNECTING,
                PairingSessionStatus.PAIRED,
            )
            or session.screen_id is None
        ):
            raise PairingSessionNotPairedError()

        screen = await self._screen_repository.get_by_id(session.screen_id)
        if screen is None:
            raise PairingScreenNotFoundError()

        active_credential = (
            await self._screen_credential_repository.get_active_credential_by_screen(
                session.screen_id,
                for_update=True,
            )
        )
        if active_credential is not None:
            active_credential.revoke()
            await self._screen_credential_repository.update(active_credential)

        raw_credential = secrets.token_urlsafe(32)
        credential_hash = hashlib.sha256(raw_credential.encode("utf-8")).hexdigest()
        await self._screen_credential_repository.save(
            ScreenCredential(
                screen_id=session.screen_id,
                credential_hash=credential_hash,
            )
        )
        await self._screen_sync_state_repository.increment_desired_revision(session.screen_id)
        await self._screen_admin_session_repository.revoke_all_for_screen(
            session.screen_id,
            at=utc_now(),
        )
        screen.activate()
        screen.record_heartbeat()
        await self._screen_repository.update(screen)
        if session.status is PairingSessionStatus.CONNECTING:
            session.mark_as_paired()
            await self._pairing_session_repository.update(session)
        return IssuePairedScreenCredentialResult(
            screen_id=session.screen_id,
            credential=raw_credential,
        )
