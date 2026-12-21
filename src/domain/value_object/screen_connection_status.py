"""Realtime transport state for a screen's WebSocket connection."""

from enum import StrEnum


class ScreenConnectionStatus(StrEnum):
    CONNECTED = "CONNECTED"
    DISCONNECTED = "DISCONNECTED"
