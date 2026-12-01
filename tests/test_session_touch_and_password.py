"""Надёжное продление сессии (A7) и смена пароля залогиненным пользователем (A9) на in-memory сервисе."""

import logging
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.main import app
from app.modules.auth.dependencies import get_service
from tests.test_sessions_http import HASHER, FakeAuthService

H = {"X-CSRF-Token": "c"}


class PasswordFake(FakeAuthService):
    def __init__(self):
        super().__init__()
        self.audits = []
        self.touch_failures = 0
        self.touch_calls = 0
        self.rollbacks = 0
        self.failed_updates = {}

    async def rollback(self):
        self.rollbacks += 1

    async def touch_session(self, session_id, now):
        self.touch_calls += 1
        if self.touch_failures:
            self.touch_failures -= 1
            raise OperationalError("UPDATE auth_session", {}, Exception("could not serialize access"))
        await super().touch_session(session_id, now)

    async def invalidate_reset_tokens(self, user_id):
        return None

    async def credentials_by_id(self, user_id):
        return self.users.get(user_id)

    async def record_failed_login(self, user_id, max_attempts=5, lockout_minutes=15):
        user = self.users[user_id]
        user["failed_logins"] += 1
        if user["failed_logins"] >= max_attempts:
            user["locked_until"] = datetime.now(UTC) + timedelta(minutes=lockout_minutes)
        return {"failed_logins": user["failed_logins"], "locked_until": user["locked_until"]}

    async def update_user_password(self, user_id, password_hash):
        user = self.users[user_id]
        user.update(password_hash=password_hash, failed_logins=0, locked_until=None)

    async def log_audit(self, user_id, action, entity, entity_id=None, diff=None):
        self.audits.append((user_id, action, entity_id))


@pytest.fixture
def fake():
    return PasswordFake()


@pytest.fixture
def client(fake):
    app.dependency_overrides[get_service] = lambda: fake
    with TestClient(app) as value:
        yield value
    app.dependency_overrides.pop(get_service, None)


def stale_session(fake, client, token="tok", **kw):
    uid = fake.add_user("user")
    row = fake.add_session(token, uid, last_seen_ago=timedelta(minutes=10), **kw)
    client.cookies.set("sid", token)
    client.cookies.set("csrf_token", "c")
    return uid, row


def test_touch_retries_after_serialization_failure_and_succeeds(client, fake):
    _, row = stale_session(fake, client)
    fake.touch_failures = 2

    response = client.get("/api/auth/me")

    assert response.status_code == 200
    assert fake.touch_calls == 3
    assert fake.rollbacks == 2
    assert row["last_seen_at"] > datetime.now(UTC) - timedelta(seconds=30)
    assert any(c.startswith("sid=tok") for c in response.headers.get_list("set-cookie"))


def test_touch_giving_up_logs_warning_but_request_succeeds(client, fake, caplog):
    _, row = stale_session(fake, client)
    fake.touch_failures = 99
    before = row["last_seen_at"]

    with caplog.at_level(logging.WARNING, logger="app.api.auth"):
        response = client.get("/api/auth/me")

    assert response.status_code == 200
    assert fake.touch_calls == 3
    assert row["last_seen_at"] == before
    assert "set-cookie" not in response.headers
    assert any("Не удалось продлить сессию" in r.getMessage() and r.levelno == logging.WARNING for r in caplog.records)


def test_touch_sql_is_single_atomic_update_guarded_by_staleness():
    import inspect

    from app.modules.auth.repository import AuthRepository

    source = inspect.getsource(AuthRepository.touch_session)
    assert "last_seen_at < :stale_before" in source and "revoked_at IS NULL" in source


def password_client(fake, client, current="user"):
    uid = fake.add_user("user")
    mine = fake.add_session("mine", uid)
    other = fake.add_session("other", uid)
    foreign = fake.add_session("foreign", fake.add_user("someone"))
    client.cookies.set("sid", "mine")
    client.cookies.set("csrf_token", "c")
    return uid, mine, other, foreign


def change(client, current, new):
    return client.post("/api/auth/change-password", json={"current_password": current, "new_password": new}, headers=H)


def test_change_password_updates_hash_revokes_other_sessions_keeps_current(client, fake):
    uid, mine, other, foreign = password_client(fake, client)

    response = change(client, "user", "brand-new-password")

    assert response.status_code == 204 and response.content == b""
    HASHER.verify(fake.users[uid]["password_hash"], "brand-new-password")
    assert mine["revoked_at"] is None
    assert other["revoked_reason"] == "password_changed"
    assert foreign["revoked_at"] is None
    assert fake.audits == [(uid, "password_change", uid)]
    assert client.get("/api/auth/me").status_code == 200


def test_wrong_current_password_is_400_and_counts_toward_lockout(client, fake):
    uid, mine, other, _ = password_client(fake, client)
    old_hash = fake.users[uid]["password_hash"]

    response = change(client, "nope", "brand-new-password")

    assert response.status_code == 400
    assert response.json()["detail"] == "Неверный текущий пароль"
    assert fake.users[uid]["failed_logins"] == 1
    assert fake.users[uid]["password_hash"] == old_hash
    assert other["revoked_at"] is None


def test_repeated_wrong_current_password_locks_account(client, fake):
    uid, *_ = password_client(fake, client)
    codes = [change(client, "nope", "brand-new-password").status_code for _ in range(6)]
    assert codes[:4] == [400] * 4
    assert codes[4] == 403 and codes[5] == 403
    assert fake.users[uid]["locked_until"] is not None


def test_new_password_must_differ_and_be_long_enough(client, fake):
    uid, *_ = password_client(fake, client)
    fake.users[uid]["password_hash"] = HASHER.hash("same-long-password")

    same = change(client, "same-long-password", "same-long-password")
    short = change(client, "same-long-password", "short")

    assert same.status_code == 400
    assert same.json()["detail"] == "Новый пароль должен отличаться от текущего"
    assert short.status_code == 422


def test_change_password_requires_session_and_csrf(client, fake):
    password_client(fake, client)
    body = {"current_password": "user", "new_password": "brand-new-password"}
    assert client.post("/api/auth/change-password", json=body).status_code == 403
    client.cookies.clear()
    assert client.post("/api/auth/change-password", json=body).status_code == 401


def test_password_flows_invalidate_outstanding_reset_tokens():
    import inspect

    from app.api import auth

    assert "invalidate_reset_tokens" in inspect.getsource(auth.change_password)
    assert "invalidate_reset_tokens" in inspect.getsource(auth.confirm_password_reset)
