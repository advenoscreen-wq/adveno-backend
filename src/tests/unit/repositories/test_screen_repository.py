"""Tests for screen read query construction."""

from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from sqlalchemy.dialects import postgresql
from sqlalchemy.ext.asyncio import AsyncSession

from adapters.repositories.screen_repository import SqlAlchemyScreenRepository


@pytest.mark.asyncio
async def test_screen_detail_query_compiles_with_optional_related_records() -> None:
    session = Mock(spec=AsyncSession)

    async def compile_query(statement: object) -> Mock:
        statement.compile(dialect=postgresql.dialect())  # type: ignore[attr-defined, no-untyped-call]
        return Mock(one_or_none=Mock(return_value=None))

    session.execute = AsyncMock(side_effect=compile_query)
    repository = SqlAlchemyScreenRepository(session)

    result = await repository.get_detail_by_id(uuid4(), user_id=uuid4())

    assert result is None
    session.execute.assert_awaited_once()
