"""HTTP-контракт серверных сессий на in-memory сервисе: БД не нужна."""

import itertools
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from argon2 import PasswordHasher
from fastapi.testclient import TestClient

from app.config import AUTH_SECRET_KEY, SESSION_ABSOLUTE_DAYS
from app.main import app
from app.modules.auth.dependencies import get_service
from app.modules.auth.session_policy import hash_session_token

HASHER = PasswordHasher(time_cost=1, memory_cost=1024, parallelism=1)


class FakeAuthService:
    def __init__(self):
        self.users = {}
        self.sessions = []
        self.employee_status = {}
        self.commits = 0
        self._ids = itertools.count(1)

    def add_user(self, username, role="user", status="active", athlete_id=None):
        uid = next(self._ids)
        self.users[uid] = {
            "id": uid,
            "username": username,
            "email": username + "@example.test",
            "role": role,
            "status": status,
            "display_name": username.title(),
            "athlete_id": athlete_id,
            "password_hash": HASHER.hash(username),
            "failed_logins": 0,
            "locked_until": None,
        }
        return uid

    def add_session(self, token, user_id, last_seen_ago=timedelta(0), absolute_in=timedelta(days=30), revoked=False):
        now = datetime.now(UTC)
        row = {
            "id": next(self._ids),
            "public_id": uuid.uuid4(),
            "user_id": user_id,
            "token_hash": hash_session_token(token, AUTH_SECRET_KEY),
            "created_at": now - last_seen_ago,
            "last_seen_at": now - last_seen_ago,
            "absolute_expires_at": now + absolute_in,
            "user_agent": None,
            "revoked_at": now if revoked else None,
            "revoked_reason": None,
        }
        self.sessions.append(row)
        return row

    async def commit(self):
        self.commits += 1

    async def rollback(self):
        pass

    async def login_user(self, username, email):
        return next((u for u in self.users.values() if u["username"] == username), None)

    async def record_failed_login(self, *args, **kwargs):
        return None

    async def reset_failed_logins(self, user_id):
        pass

    async def login_employee_status(self, athlete_id):
        return self.employee_status.get(athlete_id)

    athlete_employee_status = login_employee_status

    async def block_user(self, user_id):
        self.users[user_id]["status"] = "blocked"

    block_login_user = block_user

    async def log_audit(self, *args, **kwargs):
        pass

    async def get_captain_sports(self, user_id):
        return []

    async def user_by_id(self, user_id):
        return self.users.get(user_id)

    async def create_session(self, user_id, token_hash, absolute_expires_at, user_agent, now):
        row = {
            "id": next(self._ids),
            "public_id": uuid.uuid4(),
            "user_id": user_id,
            "token_hash": token_hash,
            "created_at": now,
            "last_seen_at": now,
            "absolute_expires_at": absolute_expires_at,
            "user_agent": user_agent,
            "revoked_at": None,
            "revoked_reason": None,
        }
        self.sessions.append(row)
        return row

    async def session_by_hash(self, token_hash):
        return next((s for s in self.sessions if s["token_hash"] == token_hash), None)

    async def touch_session(self, session_id, now):
        next(s for s in self.sessions if s["id"] == session_id)["last_seen_at"] = now

    def _revoke(self, rows, reason):
        count = 0
        for row in rows:
            if row["revoked_at"] is None:
                row["revoked_at"], row["revoked_reason"] = datetime.now(UTC), reason
                count += 1
        return count

    async def revoke_session_by_hash(self, token_hash, reason):
        self._revoke([s for s in self.sessions if s["token_hash"] == token_hash], reason)

    async def revoke_own_session(self, user_id, public_id, reason):
        rows = [s for s in self.sessions if s["user_id"] == user_id and s["public_id"] == public_id]
        return self._revoke(rows, reason) > 0

    async def revoke_user_sessions(self, user_id, reason, except_public_id=None):
        rows = [s for s in self.sessions if s["user_id"] == user_id and s["public_id"] != except_public_id]
        return self._revoke(rows, reason)

    async def list_active_sessions(self, user_id, now, idle_cutoff):
        return [
            s
            for s in self.sessions
            if s["user_id"] == user_id
            and s["revoked_at"] is None
            and s["absolute_expires_at"] > now
            and s["last_seen_at"] > idle_cutoff
        ]


@pytest.fixture
def fake():
    return FakeAuthService()


@pytest.fixture
def client(fake):
    app.dependency_overrides[get_service] = lambda: fake
    with TestClient(app) as value:
        yield value
    app.dependency_overrides.pop(get_service, None)


def login(client, username="user", **headers):
    response = client.post("/api/auth/login", json={"username": username, "password": username}, headers=headers)
    assert response.status_code == 200, response.text
    return response


def csrf(client):
    return {"X-CSRF-Token": client.cookies.get("csrf_token")}


def test_login_sets_httponly_cookie_and_returns_no_token(client, fake):
    fake.add_user("user")
    response = client.post(
        "/api/auth/login", json={"username": "user", "password": "user"}, headers={"User-Agent": "u" * 400}
    )
    assert response.status_code == 200
    assert "access_token" not in response.json()
    assert response.json()["username"] == "user"
    sid = next(c for c in response.headers.get_list("set-cookie") if c.startswith("sid="))
    attributes = {part.strip() for part in sid.split(";")[1:]}
    assert {"HttpOnly", "SameSite=lax", "Path=/"} <= attributes
    assert f"Max-Age={12 * 3600}" in sid
    assert fake.sessions[0]["user_agent"] == "u" * 255
    assert fake.sessions[0]["token_hash"] != client.cookies.get("sid")
    assert client.get("/api/auth/me").status_code == 200


def test_secure_flag_follows_settings(client, fake, monkeypatch):
    from app.config import settings

    fake.add_user("user")
    monkeypatch.setattr(settings, "cookie_secure", True)
    response = client.post("/api/auth/login", json={"username": "user", "password": "user"})
    assert all("Secure" in c for c in response.headers.get_list("set-cookie"))


def test_bearer_header_is_not_accepted(client, fake):
    uid = fake.add_user("user")
    fake.add_session("tok", uid)
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer tok"}).status_code == 401


def test_each_login_creates_new_session_and_relogin_revokes_old_cookie(client, fake):
    fake.add_user("user")
    login(client)
    first_sid = client.cookies.get("sid")
    login(client)
    assert client.cookies.get("sid") != first_sid
    assert len(fake.sessions) == 2
    assert fake.sessions[0]["revoked_reason"] == "relogin"
    client.cookies.clear()
    client.cookies.set("sid", first_sid)
    assert client.get("/api/auth/me").status_code == 401


@pytest.mark.parametrize(
    "kwargs",
    [
        {"last_seen_ago": timedelta(hours=12)},
        {"absolute_in": timedelta(seconds=-1)},
        {"revoked": True},
    ],
)
def test_expired_or_revoked_session_is_rejected(client, fake, kwargs):
    uid = fake.add_user("user")
    row = fake.add_session("tok", uid, **kwargs)
    client.cookies.set("sid", "tok")
    assert client.get("/api/auth/me").status_code == 401
    if not kwargs.get("revoked"):
        assert row["revoked_reason"] == "expired"


def test_unknown_cookie_is_401(client):
    client.cookies.set("sid", "nope")
    assert client.get("/api/auth/me").status_code == 401


def test_last_seen_extended_only_after_five_minutes(client, fake):
    uid = fake.add_user("user")
    fresh = fake.add_session("fresh", uid, last_seen_ago=timedelta(minutes=1))
    stale = fake.add_session("stale", uid, last_seen_ago=timedelta(minutes=10))

    client.cookies.set("sid", "fresh")
    response = client.get("/api/auth/me")
    assert response.status_code == 200
    assert fresh["last_seen_at"] < datetime.now(UTC) - timedelta(seconds=30)
    assert "set-cookie" not in response.headers

    client.cookies.clear()
    client.cookies.set("sid", "stale")
    client.cookies.set("csrf_token", "keep-me")
    response = client.get("/api/auth/me")
    assert response.status_code == 200
    assert stale["last_seen_at"] > datetime.now(UTC) - timedelta(seconds=30)
    cookies = response.headers.get_list("set-cookie")
    assert any(c.startswith("sid=stale") and "Max-Age=" in c and "HttpOnly" in c for c in cookies)
    assert any(c.startswith("csrf_token=keep-me") and "HttpOnly" not in c for c in cookies)


def test_sessions_list_only_own_and_marks_current(client, fake):
    uid = fake.add_user("user")
    other = fake.add_user("other")
    mine = fake.add_session("mine", uid)
    fake.add_session("second", uid, last_seen_ago=timedelta(hours=1))
    fake.add_session("expired", uid, last_seen_ago=timedelta(hours=13))
    fake.add_session("revoked", uid, revoked=True)
    fake.add_session("theirs", other)
    client.cookies.set("sid", "mine")

    body = client.get("/api/auth/sessions").json()

    assert len(body) == 2
    assert {s["public_id"] for s in body} >= {str(mine["public_id"])}
    assert [s["current"] for s in body].count(True) == 1
    assert next(s for s in body if s["current"])["public_id"] == str(mine["public_id"])
    assert set(body[0]) == {"public_id", "created_at", "last_seen_at", "absolute_expires_at", "user_agent", "current"}


def test_delete_foreign_session_is_404_and_own_is_revoked(client, fake):
    uid = fake.add_user("user")
    other = fake.add_user("other")
    fake.add_session("mine", uid)
    second = fake.add_session("second", uid)
    theirs = fake.add_session("theirs", other)
    client.cookies.set("sid", "mine")
    client.cookies.set("csrf_token", "c")
    headers = {"X-CSRF-Token": "c"}

    assert client.delete(f"/api/auth/sessions/{theirs['public_id']}", headers=headers).status_code == 404
    assert theirs["revoked_at"] is None
    assert client.delete(f"/api/auth/sessions/{second['public_id']}", headers=headers).status_code == 200
    assert second["revoked_at"] is not None
    assert client.get("/api/auth/me").status_code == 200


def test_delete_current_session_behaves_like_logout(client, fake):
    uid = fake.add_user("user")
    mine = fake.add_session("mine", uid)
    client.cookies.set("sid", "mine")
    client.cookies.set("csrf_token", "c")

    response = client.delete(f"/api/auth/sessions/{mine['public_id']}", headers={"X-CSRF-Token": "c"})

    assert response.status_code == 200
    assert mine["revoked_at"] is not None
    assert all("Max-Age=0" in c for c in response.headers.get_list("set-cookie"))
    assert client.get("/api/auth/me").status_code == 401


def test_revoke_others_keeps_current(client, fake):
    uid = fake.add_user("user")
    mine = fake.add_session("mine", uid)
    others = [fake.add_session("a", uid), fake.add_session("b", uid)]
    client.cookies.set("sid", "mine")
    client.cookies.set("csrf_token", "c")

    response = client.post("/api/auth/sessions/revoke-others", headers={"X-CSRF-Token": "c"})

    assert response.json() == {"status": "ok", "revoked": 2}
    assert mine["revoked_at"] is None
    assert all(s["revoked_at"] for s in others)


def test_logout_all_revokes_everything_and_clears_cookies(client, fake):
    uid = fake.add_user("user")
    rows = [fake.add_session("mine", uid), fake.add_session("a", uid)]
    client.cookies.set("sid", "mine")
    client.cookies.set("csrf_token", "c")

    response = client.post("/api/auth/logout-all", headers={"X-CSRF-Token": "c"})

    assert response.json()["revoked"] == 2
    assert all(s["revoked_at"] for s in rows)
    assert all("Max-Age=0" in c for c in response.headers.get_list("set-cookie"))


def test_logout_is_idempotent(client, fake):
    uid = fake.add_user("user")
    mine = fake.add_session("mine", uid)
    client.cookies.set("sid", "mine")
    client.cookies.set("csrf_token", "c")
    for _ in range(2):
        response = client.post("/api/auth/logout", headers={"X-CSRF-Token": "c"})
        assert response.status_code == 200
    assert mine["revoked_reason"] == "logout"
    client.cookies.clear()
    assert client.post("/api/auth/logout").status_code == 200


def test_session_mutations_require_csrf(client, fake):
    uid = fake.add_user("user")
    s = fake.add_session("mine", uid)
    client.cookies.set("sid", "mine")
    client.cookies.set("csrf_token", "c")
    assert client.post("/api/auth/logout-all").status_code == 403
    assert client.post("/api/auth/sessions/revoke-others").status_code == 403
    assert client.delete(f"/api/auth/sessions/{s['public_id']}").status_code == 403
    assert s["revoked_at"] is None


def test_blocked_user_gets_403(client, fake):
    uid = fake.add_user("user", status="blocked")
    fake.add_session("tok", uid)
    client.cookies.set("sid", "tok")
    assert client.get("/api/auth/me").status_code == 403


def test_auto_block_not_employee_revokes_all_sessions(client, fake):
    uid = fake.add_user("user", athlete_id=7)
    fake.employee_status[7] = "not_employee"
    rows = [fake.add_session("tok", uid), fake.add_session("other", uid)]
    client.cookies.set("sid", "tok")

    assert client.get("/api/auth/me").status_code == 403

    assert fake.users[uid]["status"] == "blocked"
    assert all(s["revoked_at"] for s in rows)


def test_absolute_ceiling_is_thirty_days_from_login(client, fake):
    fake.add_user("user")
    login(client)
    row = fake.sessions[0]
    assert abs((row["absolute_expires_at"] - row["created_at"]) - timedelta(days=SESSION_ABSOLUTE_DAYS)) < timedelta(
        seconds=1
    )
