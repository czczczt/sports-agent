from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.modules.auth.session_policy import (
    CLEANUP_RETENTION,
    absolute_expiry,
    cookie_max_age,
    hash_session_token,
    is_session_expired,
    needs_touch,
    new_session_token,
    truncate_user_agent,
)
from app.services.privacy_service import purge_stale_auth_sessions

NOW = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)


def test_tokens_are_random_and_hash_depends_on_pepper():
    assert new_session_token() != new_session_token()
    token = new_session_token()
    assert hash_session_token(token, "pepper-a" * 4) == hash_session_token(token, "pepper-a" * 4)
    assert hash_session_token(token, "pepper-a" * 4) != hash_session_token(token, "pepper-b" * 4)
    assert token not in hash_session_token(token, "pepper-a" * 4)
    assert len(hash_session_token(token, "pepper-a" * 4)) == 64


def test_idle_timeout_boundary():
    absolute = NOW + timedelta(days=30)
    assert not is_session_expired(NOW, NOW - timedelta(hours=12) + timedelta(seconds=1), absolute, 12)
    assert is_session_expired(NOW, NOW - timedelta(hours=12), absolute, 12)


def test_absolute_ceiling_wins_over_recent_activity():
    absolute = absolute_expiry(NOW - timedelta(days=30), 30)
    assert absolute == NOW
    assert is_session_expired(NOW, NOW, absolute, 12)
    assert not is_session_expired(NOW - timedelta(seconds=1), NOW - timedelta(seconds=1), absolute, 12)


def test_touch_only_after_five_minutes():
    assert not needs_touch(NOW, NOW - timedelta(minutes=5))
    assert needs_touch(NOW, NOW - timedelta(minutes=5, seconds=1))
    assert not needs_touch(NOW, NOW)


def test_cookie_max_age_is_remaining_lifetime():
    assert cookie_max_age(NOW, NOW, NOW + timedelta(days=30), 12) == 12 * 3600
    assert cookie_max_age(NOW, NOW, NOW + timedelta(hours=1), 12) == 3600
    assert cookie_max_age(NOW, NOW - timedelta(hours=11), NOW + timedelta(days=30), 12) == 3600
    assert cookie_max_age(NOW, NOW - timedelta(hours=20), NOW + timedelta(days=30), 12) == 0


def test_user_agent_truncated_and_empty_normalized():
    assert truncate_user_agent("x" * 400) == "x" * 255
    assert truncate_user_agent("") is None
    assert truncate_user_agent(None) is None


@pytest.mark.asyncio
async def test_purge_stale_sessions_uses_seven_day_cutoff():
    session = MagicMock()
    session.execute = AsyncMock(return_value=MagicMock(rowcount=3))

    assert await purge_stale_auth_sessions(session, now=NOW) == 3

    statement, params = session.execute.await_args.args
    assert "DELETE FROM auth_session" in str(statement)
    assert "revoked_at < :cutoff" in str(statement)
    assert params["cutoff"] == NOW - CLEANUP_RETENTION == NOW - timedelta(days=7)
