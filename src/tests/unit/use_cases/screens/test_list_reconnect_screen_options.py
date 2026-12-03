"""Tests for the compact screen list used by reconnect selection."""

from unittest.mock import Mock
from uuid import uuid4

import pytest

from application.use_cases.screens.list_reconnect_screen_options_use_case import (
    ListReconnectScreenOptionsUseCase,
)
from domain import Screen


@pytest.mark.asyncio
async def test_list_reconnect_options_returns_paginated_owned_screens(
    list_reconnect_screen_options_use_case: ListReconnectScreenOptionsUseCase,
    screen_repo: Mock,
) -> None:
    user_id = uuid4()
    screens = [
        Screen(user_id=user_id, name="Lobby TV", screen_code="LOB-001", location="Lobby"),
        Screen(user_id=user_id, name="Meeting TV", screen_code="MEE-001"),
    ]
    screen_repo.count_by_user_id.return_value = 3
    screen_repo.list_by_user_id.return_value = screens

    result = await list_reconnect_screen_options_use_case(
        user_id=user_id,
        filter_by_name="  lobby  ",
        page=2,
        limit=2,
    )

    screen_repo.count_by_user_id.assert_awaited_once_with(user_id, filter_by_name="lobby")
    screen_repo.list_by_user_id.assert_awaited_once_with(
        user_id,
        filter_by_name="lobby",
        offset=2,
        limit=2,
    )
    assert result.items == screens
    assert result.total_items == 3
    assert result.total_pages == 2
    assert result.has_next is False
    assert result.has_prev is True


@pytest.mark.asyncio
async def test_list_reconnect_options_returns_empty_page_for_no_owned_screens(
    list_reconnect_screen_options_use_case: ListReconnectScreenOptionsUseCase,
    screen_repo: Mock,
) -> None:
    screen_repo.count_by_user_id.return_value = 0
    screen_repo.list_by_user_id.return_value = []

    result = await list_reconnect_screen_options_use_case(
        user_id=uuid4(),
        filter_by_name=None,
        page=1,
        limit=20,
    )

    assert result.items == []
    assert result.total_pages == 0
    assert result.total_items == 0
    assert result.has_next is False
    assert result.has_prev is False
