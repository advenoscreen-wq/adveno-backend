"""Update user-managed screen details."""

from uuid import UUID

from application.exceptions.screen import InvalidScreenUpdateError, ScreenNotFoundError
from domain import Screen
from domain.exceptions import DomainError
from ports.repositories.screen_repository import ScreenRepository


class UpdateScreenUseCase:
    def __init__(self, *, repository: ScreenRepository) -> None:
        self._repository = repository

    async def __call__(
        self,
        *,
        screen_id: UUID,
        user_id: UUID,
        name: str | None = None,
        location: str | None = None,
        update_location: bool = False,
        screen_code: str | None = None,
    ) -> Screen:
        screen = await self._repository.get_by_id(screen_id, user_id=user_id)
        if screen is None:
            raise ScreenNotFoundError()
        try:
            screen.update_details(
                name=name,
                location=location,
                update_location=update_location,
                screen_code=screen_code,
            )
        except DomainError as error:
            raise InvalidScreenUpdateError() from error
        return await self._repository.update(screen)
