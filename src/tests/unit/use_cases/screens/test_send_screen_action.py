"""Tests for authorized remote screen actions."""

from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest

from application.exceptions.screen import ScreenNotConnectedError, ScreenNotFoundError
from application.use_cases.screens.commands import SendScreenActionCommand
from application.use_cases.screens.send_screen_action_use_case import SendScreenActionUseCase
from domain import Screen
from domain.value_object import ScreenRemoteAction


def build_use_case(
    screen_repository: Mock,
    dispatcher: Mock,
) -> SendScreenActionUseCase:
    return SendScreenActionUseCase(
        screen_repository=screen_repository,
        command_dispatcher=dispatcher,
    )


@pytest.mark.asyncio
async def test_sync_action_is_sent_to_owned_connected_screen() -> None:
    screen_repository = Mock()
    screen_repository.get_by_id = AsyncMock()
    screen = Screen(user_id=uuid4(), name="Lobby")
    screen_repository.get_by_id.return_value = screen
    dispatcher = Mock()
    dispatcher.dispatch = AsyncMock(return_value=uuid4())
    user_id = screen.user_id
    use_case = build_use_case(screen_repository, dispatcher)

    result = await use_case(SendScreenActionCommand(screen.id, user_id, ScreenRemoteAction.SYNC))

    screen_repository.get_by_id.assert_awaited_once_with(screen.id, user_id=user_id)
    dispatcher.dispatch.assert_awaited_once_with(screen.id, ScreenRemoteAction.SYNC)
    assert result.action is ScreenRemoteAction.SYNC
    assert result.command_id is not None
    screen_repository.update.assert_not_called()


@pytest.mark.asyncio
async def test_sync_action_rejects_an_offline_screen() -> None:
    screen_repository = Mock()
    screen_repository.get_by_id = AsyncMock(return_value=Screen(user_id=uuid4(), name="Lobby"))
    dispatcher = Mock()
    dispatcher.dispatch = AsyncMock(return_value=None)
    screen = screen_repository.get_by_id.return_value
    use_case = build_use_case(screen_repository, dispatcher)

    with pytest.raises(ScreenNotConnectedError):
        await use_case(
            SendScreenActionCommand(screen.id, screen.user_id, ScreenRemoteAction.PLAYBACK_PUSH)
        )

    screen_repository.update.assert_not_called()


@pytest.mark.asyncio
async def test_logout_action_is_dispatched_without_changing_persistence() -> None:
    screen_repository = Mock()
    screen = Screen(user_id=uuid4(), name="Lobby")
    screen_repository.get_by_id = AsyncMock(return_value=screen)
    dispatcher = Mock()
    dispatcher.dispatch = AsyncMock(return_value=None)
    use_case = build_use_case(screen_repository, dispatcher)

    result = await use_case(
        SendScreenActionCommand(screen.id, screen.user_id, ScreenRemoteAction.LOGOUT)
    )

    dispatcher.dispatch.assert_awaited_once_with(screen.id, ScreenRemoteAction.LOGOUT)
    screen_repository.update.assert_not_called()
    assert result.command_id is None


@pytest.mark.asyncio
async def test_action_rejects_screen_not_owned_by_the_user() -> None:
    screen_repository = Mock()
    screen_repository.get_by_id = AsyncMock(return_value=None)
    dispatcher = Mock()
    dispatcher.dispatch = AsyncMock()
    use_case = build_use_case(screen_repository, dispatcher)

    with pytest.raises(ScreenNotFoundError):
        await use_case(SendScreenActionCommand(uuid4(), uuid4(), ScreenRemoteAction.SYNC))

    dispatcher.dispatch.assert_not_awaited()
