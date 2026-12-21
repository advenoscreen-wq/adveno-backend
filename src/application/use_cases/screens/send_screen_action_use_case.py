"""Send a targeted management action to an authenticated screen connection."""

from application.exceptions.screen import ScreenNotConnectedError, ScreenNotFoundError
from application.use_cases.screens.commands import SendScreenActionCommand
from application.use_cases.screens.results import SendScreenActionResult
from domain.value_object import ScreenRemoteAction
from ports.repositories.screen_repository import ScreenRepository
from ports.services.screen_command_dispatcher import ScreenCommandDispatcher


class SendScreenActionUseCase:
    def __init__(
        self,
        *,
        screen_repository: ScreenRepository,
        command_dispatcher: ScreenCommandDispatcher,
    ) -> None:
        self._screen_repository = screen_repository
        self._command_dispatcher = command_dispatcher

    async def __call__(self, command: SendScreenActionCommand) -> SendScreenActionResult:
        screen = await self._screen_repository.get_by_id(
            command.screen_id,
            user_id=command.user_id,
        )
        if screen is None:
            raise ScreenNotFoundError()

        command_id = await self._command_dispatcher.dispatch(command.screen_id, command.action)
        if command_id is None and command.action is not ScreenRemoteAction.LOGOUT:
            raise ScreenNotConnectedError()

        return SendScreenActionResult(
            screen_id=command.screen_id,
            action=command.action,
            command_id=command_id,
        )
