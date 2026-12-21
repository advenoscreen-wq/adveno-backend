"""Unit tests for refresh-session lifecycle rules."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from domain import UserSession


def test_user_session_is_active_before_expiration() -> None:
    now = datetime.now(UTC)
    session = UserSession(
        user_id=uuid4(),
        refresh_token_hash="a" * 64,
        created_at=now - timedelta(minutes=1),
        expires_at=now + timedelta(minutes=1),
    )

    assert session.is_active(at=now)


def test_user_session_is_inactive_after_expiration() -> None:
    now = datetime.now(UTC)
    session = UserSession(
        user_id=uuid4(),
        refresh_token_hash="a" * 64,
        created_at=now - timedelta(minutes=2),
        expires_at=now - timedelta(seconds=1),
    )

    assert not session.is_active(at=now)


def test_user_session_is_inactive_after_revocation() -> None:
    now = datetime.now(UTC)
    session = UserSession(
        user_id=uuid4(),
        refresh_token_hash="a" * 64,
        created_at=now - timedelta(minutes=1),
        expires_at=now + timedelta(minutes=1),
        revoked_at=now,
    )

    assert not session.is_active(at=now)


def test_rotate_replaces_hash_and_slides_expiration() -> None:
    now = datetime.now(UTC)
    session = UserSession(
        user_id=uuid4(),
        refresh_token_hash="a" * 64,
        created_at=now - timedelta(minutes=1),
        expires_at=now + timedelta(minutes=1),
    )

    session.rotate_refresh_token(
        "b" * 64,
        expires_at=now + timedelta(hours=1),
        at=now,
    )

    assert session.refresh_token_hash == "b" * 64
    assert session.last_used_at == now
    assert session.expires_at == now + timedelta(hours=1)


def test_revoke_records_the_first_revocation_time() -> None:
    now = datetime.now(UTC)
    session = UserSession(
        user_id=uuid4(),
        refresh_token_hash="a" * 64,
        created_at=now - timedelta(minutes=1),
        expires_at=now + timedelta(minutes=1),
    )

    session.revoke(at=now)
    session.revoke(at=now + timedelta(seconds=1))

    assert session.revoked_at == now
