"""Tests for targeting actions to one screen's WebSocket."""

from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from domain.value_object import ScreenRemoteAction
from drivers.core.screen_connection_manager import ScreenConnectionManager


@pytest.mark.asyncio
async def test_dispatch_sends_action_only_to_the_requested_screen() -> None:
    manager = ScreenConnectionManager()
    first_socket = AsyncMock()
    second_socket = AsyncMock()
    first_screen_id = uuid4()
    second_screen_id = uuid4()

    await manager.register(first_screen_id, uuid4(), first_socket)
    await manager.register(second_screen_id, uuid4(), second_socket)

    command_id = await manager.dispatch(first_screen_id, ScreenRemoteAction.SYNC)

    assert command_id is not None
    first_socket.send_json.assert_awaited_once()
    sent_message = first_socket.send_json.await_args.args[0]
    assert sent_message["action"] == "SYNC"
    assert sent_message["command_id"] == str(command_id)
    second_socket.send_json.assert_not_awaited()


@pytest.mark.asyncio
async def test_dispatch_reports_offline_screen_without_broadcasting() -> None:
    manager = ScreenConnectionManager()

    command_id = await manager.dispatch(uuid4(), ScreenRemoteAction.PLAYBACK_PUSH)

    assert command_id is None


@pytest.mark.asyncio
async def test_new_connection_replaces_only_the_same_screen_connection() -> None:
    manager = ScreenConnectionManager()
    screen_id = uuid4()
    old_socket = AsyncMock()
    new_socket = AsyncMock()

    await manager.register(screen_id, uuid4(), old_socket)
    await manager.register(screen_id, uuid4(), new_socket)

    old_socket.close.assert_awaited_once()
    new_socket.accept.assert_awaited_once()
    assert await manager.dispatch(screen_id, ScreenRemoteAction.SYNC) is not None
    new_socket.send_json.assert_awaited_once()


@pytest.mark.asyncio
async def test_logout_action_closes_only_the_screen_connection() -> None:
    manager = ScreenConnectionManager()
    target_socket = AsyncMock()
    other_socket = AsyncMock()
    target_screen_id = uuid4()

    await manager.register(target_screen_id, uuid4(), target_socket)
    await manager.register(uuid4(), uuid4(), other_socket)
    command_id = await manager.dispatch(target_screen_id, ScreenRemoteAction.LOGOUT)

    assert command_id is not None
    target_socket.close.assert_awaited_once_with(code=1000, reason="Screen logged out")
    other_socket.close.assert_not_awaited()
