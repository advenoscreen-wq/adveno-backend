"""Unit tests for separating authentication and authorization failures."""

from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest

from application.exceptions.authentication import UserAccessDeniedError
from domain import User
from drivers.routers.dependencies import get_current_user


@pytest.mark.asyncio
async def test_get_current_user_returns_an_active_registered_user() -> None:
    user = User(id=uuid4())
    user_repository = Mock(get_by_id=AsyncMock(return_value=user))

    result = await get_current_user(user.id, user_repository)

    assert result is user
    user_repository.get_by_id.assert_awaited_once_with(user.id)


@pytest.mark.asyncio
@pytest.mark.parametrize("user", [None, User(id=uuid4(), is_active=False)])
async def test_get_current_user_denies_missing_or_inactive_users(user: User | None) -> None:
    user_id = user.id if user is not None else uuid4()
    user_repository = Mock(get_by_id=AsyncMock(return_value=user))

    with pytest.raises(UserAccessDeniedError) as error:
        await get_current_user(user_id, user_repository)

    assert error.value.status_code == 403
    assert error.value.code == "USER_ACCESS_DENIED"
