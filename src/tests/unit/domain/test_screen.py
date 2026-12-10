"""Unit tests for screen state and identity behavior."""

import re
from uuid import uuid4

import pytest

from domain import Screen, screen_code_prefix
from domain.exceptions import InvalidStateTransition
from domain.value_object import ScreenStatus


def test_screen_generates_unique_human_readable_code() -> None:
    first = Screen(user_id=uuid4(), name="First TV")
    second = Screen(user_id=uuid4(), name="Second TV")
    pattern = r"SCR-(?:[A-HJ-NP-Z2-9]{4}-){3}[A-HJ-NP-Z2-9]{4}"

    assert re.fullmatch(pattern, first.screen_code)
    assert re.fullmatch(pattern, second.screen_code)
    assert first.screen_code != second.screen_code


def test_screen_heartbeat_updates_device_information() -> None:
    screen = Screen(user_id=uuid4(), name="Lobby")

    screen.record_heartbeat(device_model="Model X", app_version="2.1.0")

    assert screen.last_seen_at is not None
    assert screen.device_model == "Model X"
    assert screen.app_version == "2.1.0"


def test_inactive_screen_cannot_record_heartbeat() -> None:
    screen = Screen(user_id=uuid4(), name="Lobby")
    screen.deactivate()

    with pytest.raises(InvalidStateTransition):
        screen.record_heartbeat()

    assert screen.status is ScreenStatus.INACTIVE
    assert screen.last_seen_at is None


def test_screen_can_be_reactivated() -> None:
    screen = Screen(user_id=uuid4(), name="Lobby")
    screen.deactivate()

    screen.activate()

    assert screen.status is ScreenStatus.ACTIVE


def test_screen_code_prefix_uses_first_three_name_letters() -> None:
    assert screen_code_prefix("Irshad Ismail") == "IRS"


def test_screen_code_prefix_falls_back_when_name_has_too_few_letters() -> None:
    assert screen_code_prefix("TV 2") == "SCR"


def test_screen_location_can_be_updated_or_cleared() -> None:
    screen = Screen(user_id=uuid4(), screen_code="IRS-001", name="Lobby")

    screen.update_details(location="Floor 2", update_location=True)
    assert screen.location == "Floor 2"

    screen.update_details(location=None, update_location=True)
    assert screen.location is None
