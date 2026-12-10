"""Unit tests for screen playback log aggregation behavior."""

from datetime import UTC, datetime
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest

from application.use_cases.screens.commands import GetScreenPlaybackLogsCommand
from application.use_cases.screens.get_screen_playback_logs_use_case import (
    GetScreenPlaybackLogsUseCase,
)


@pytest.mark.asyncio
async def test_logs_use_case_builds_completion_and_integrity_data(
    screen_repo: Mock,
    storage_service: Mock,
) -> None:
    screen_repo.get_by_id.return_value = object()
    events = AsyncMock()
    now = datetime.now(UTC)
    event = type(
        "Event",
        (),
        {
            "event_id": uuid4(),
            "playlist_id": uuid4(),
            "playlist_item_id": uuid4(),
            "media_asset_id": uuid4(),
            "playlist_version": 3,
            "media_checksum": "same",
            "played_at": now,
            "played_complete_at": now,
        },
    )()
    media = type("Media", (), {"checksum": "same", "storage_path": "path", "name": "Ad"})()
    events.get_log_summary.return_value = (1, 1, 0)
    events.count_for_screen.return_value = 1
    events.list_for_screen.return_value = [(event, now, "Playlist", media)]
    use_case = GetScreenPlaybackLogsUseCase(
        screen_repository=screen_repo,
        playback_event_repository=events,
        storage_service=storage_service,
        bucket="media",
    )

    result = await use_case(
        GetScreenPlaybackLogsCommand(
            screen_id=uuid4(),
            user_id=uuid4(),
            period="TODAY",
            start=None,
            end=None,
            search=None,
            completion_status=None,
            page=1,
            limit=20,
        )
    )

    assert result.items[0].completion_status == "COMPLETED"
    assert result.items[0].integrity_status == "MATCHES_CURRENT_ASSET"
    assert result.items[0].duration_seconds == 0
    assert result.summary.events_today == 1
    events.get_log_summary.assert_awaited_once()
