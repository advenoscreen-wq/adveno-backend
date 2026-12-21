"""Authenticated per-screen WebSocket connection for remote commands."""

import asyncio
import logging
from uuid import uuid4

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from application.common.exceptions import AppError
from domain.value_object import ScreenConnectionStatus
from drivers.routers.screens.dependencies import (
    ScreenConnectionManagerDependency,
    ScreenConnectionServiceDependency,
)

logger = logging.getLogger(__name__)
router = APIRouter()
HEARTBEAT_TIMEOUT_SECONDS = 75


@router.websocket("/connection")
async def screen_connection(
    websocket: WebSocket,
    connection_service: ScreenConnectionServiceDependency,
    manager: ScreenConnectionManagerDependency,
) -> None:
    """Authenticate a TV credential and keep only its own command channel open."""
    authorization = websocket.headers.get("authorization", "")
    scheme, separator, credential = authorization.partition(" ")
    if not separator or scheme.lower() != "bearer" or not credential.strip():
        await websocket.close(code=4401, reason="Screen credential required")
        return

    try:
        screen = await connection_service.authenticate(credential.strip())
    except AppError:
        logger.info("Screen WebSocket authentication failed")
        await websocket.close(code=4401, reason="Invalid screen credential")
        return
    except Exception as error:
        logger.warning(
            "Screen WebSocket authentication could not be completed",
            extra={"error_type": type(error).__name__},
        )
        await websocket.close(code=1011, reason="Authentication service unavailable")
        return

    connection_id = uuid4()
    await manager.register(screen.id, connection_id, websocket)
    try:
        connected = await connection_service.set_connection_state(
            screen_id=screen.id,
            connection_id=connection_id,
            status=ScreenConnectionStatus.CONNECTED,
        )
    except Exception as error:
        await manager.unregister(screen.id, connection_id)
        logger.warning(
            "Screen WebSocket state could not be persisted",
            extra={"screen_id": str(screen.id), "error_type": type(error).__name__},
        )
        await websocket.close(code=1011, reason="Connection state unavailable")
        return
    if not connected:
        await manager.unregister(screen.id, connection_id)
        await websocket.close(code=1011, reason="Could not register connection")
        return

    try:
        await websocket.send_json(
            {
                "type": "CONNECTED",
                "screen_id": str(screen.id),
                "connection_id": str(connection_id),
            }
        )
        logger.info(
            "Screen WebSocket connected",
            extra={"screen_id": str(screen.id), "connection_id": str(connection_id)},
        )
        while True:
            message = await asyncio.wait_for(
                websocket.receive_json(), timeout=HEARTBEAT_TIMEOUT_SECONDS
            )
            if not isinstance(message, dict) or message.get("type") != "HEARTBEAT":
                await websocket.close(code=1008, reason="Unsupported screen message")
                break
            await websocket.send_json({"type": "HEARTBEAT_ACK"})
    except TimeoutError:
        await websocket.close(code=1001, reason="Screen heartbeat timed out")
        logger.info("Screen WebSocket heartbeat timed out", extra={"screen_id": str(screen.id)})
    except WebSocketDisconnect:
        logger.info("Screen WebSocket closed", extra={"screen_id": str(screen.id)})
    except Exception as error:
        logger.warning(
            "Screen WebSocket ended unexpectedly",
            extra={"screen_id": str(screen.id), "error_type": type(error).__name__},
        )
        try:
            await websocket.close(code=1011, reason="Screen connection failed")
        except (RuntimeError, WebSocketDisconnect):
            pass
    finally:
        await manager.unregister(screen.id, connection_id)
        await connection_service.set_connection_state(
            screen_id=screen.id,
            connection_id=connection_id,
            status=ScreenConnectionStatus.DISCONNECTED,
        )
