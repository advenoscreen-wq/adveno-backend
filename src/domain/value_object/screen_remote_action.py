"""Remote commands that management clients can send to a screen."""

from enum import StrEnum


class ScreenRemoteAction(StrEnum):
    SYNC = "SYNC"
    PLAYBACK_PUSH = "PLAYBACK_PUSH"
    LOGOUT = "LOGOUT"
