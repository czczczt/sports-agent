import hashlib
import hmac
import secrets
from datetime import datetime, timedelta

TOUCH_INTERVAL = timedelta(minutes=5)
USER_AGENT_MAX_LENGTH = 255
CLEANUP_RETENTION = timedelta(days=7)


def new_session_token() -> str:
    return secrets.token_urlsafe(32)


def hash_session_token(token: str, pepper: str) -> str:
    return hmac.new(pepper.encode("utf-8"), token.encode("utf-8"), hashlib.sha256).hexdigest()


def truncate_user_agent(value: str | None) -> str | None:
    return value[:USER_AGENT_MAX_LENGTH] if value else None


def absolute_expiry(now: datetime, absolute_days: int) -> datetime:
    return now + timedelta(days=absolute_days)


def is_session_expired(now: datetime, last_seen_at: datetime, absolute_expires_at: datetime, idle_hours: int) -> bool:
    return now >= last_seen_at + timedelta(hours=idle_hours) or now >= absolute_expires_at


def needs_touch(now: datetime, last_seen_at: datetime) -> bool:
    return now - last_seen_at > TOUCH_INTERVAL


def cookie_max_age(now: datetime, last_seen_at: datetime, absolute_expires_at: datetime, idle_hours: int) -> int:
    deadline = min(last_seen_at + timedelta(hours=idle_hours), absolute_expires_at)
    return max(0, int((deadline - now).total_seconds()))
