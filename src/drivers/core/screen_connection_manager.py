"""Maintain one private WebSocket connection for each authenticated screen."""

import logging
from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi import WebSocket

from domain.value_object import ScreenRemoteAction

logger = logging.getLogger(__name__)


class ScreenConnectionManager:
    def __init__(self) -> None:
        self._connections: dict[UUID, tuple[UUID, WebSocket]] = {}

    async def register(self, screen_id: UUID, connection_id: UUID, websocket: WebSocket) -> None:
        await websocket.accept()
        previous: tuple[UUID, WebSocket] | None = self._connections.get(screen_id)
        self._connections[screen_id] = (connection_id, websocket)
        if previous is not None and previous[0] != connection_id:
            try:
                await previous[1].close(code=4001, reason="Replaced by a newer connection")
            except Exception:
                logger.debug("Previous screen WebSocket was already closed")

    async def unregister(self, screen_id: UUID, connection_id: UUID) -> bool:
        current = self._connections.get(screen_id)
        if current is None or current[0] != connection_id:
            return False
        del self._connections[screen_id]
        return True

    async def dispatch(self, screen_id: UUID, action: ScreenRemoteAction) -> UUID | None:
        current = self._connections.get(screen_id)
        if current is None:
            return None
        command_id = uuid4()
        websocket = current[1]
        try:
            await websocket.send_json(
                {
                    "type": "ACTION",
                    "command_id": str(command_id),
                    "action": action.value,
                    "issued_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
                }
            )
            if action is ScreenRemoteAction.LOGOUT:
                await websocket.close(code=1000, reason="Screen logged out")
                await self.unregister(screen_id, current[0])
        except Exception as error:
            logger.info(
                "Screen action could not be sent",
                extra={"screen_id": str(screen_id), "error_type": type(error).__name__},
            )
            await self.unregister(screen_id, current[0])
            return None
        return command_id

    async def disconnect(self, screen_id: UUID) -> None:
        current = self._connections.get(screen_id)
        if current is None:
            return
        await self.unregister(screen_id, current[0])
        try:
            await current[1].close(code=1000, reason="Screen logged out")
        except Exception as error:
            logger.debug(
                "Screen WebSocket was already closed",
                extra={"screen_id": str(screen_id), "error_type": type(error).__name__},
            )

    async def close_all(self) -> None:
        connections = list(self._connections.items())
        self._connections.clear()
        for _, (_, websocket) in connections:
            try:
                await websocket.close(code=1001, reason="Server shutting down")
            except Exception:
                logger.debug("Screen WebSocket was already closed during shutdown")
