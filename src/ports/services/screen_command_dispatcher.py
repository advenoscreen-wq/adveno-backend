"""Port for sending a command to one authenticated screen connection."""

from typing import Protocol
from uuid import UUID

from domain.value_object import ScreenRemoteAction


class ScreenCommandDispatcher(Protocol):
    async def dispatch(self, screen_id: UUID, action: ScreenRemoteAction) -> UUID | None: ...

    async def disconnect(self, screen_id: UUID) -> None: ...
