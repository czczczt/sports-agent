from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

from app.api import admin_users
from app.api.auth import get_current_user, require_admin
from app.core.postgres import get_session
from app.main import app
from app.modules.auth.schemas import UserOut

ADMIN = UserOut(username="root", role="admin", display_name="Root")
VALID = {"username": "new_user", "password": "correct-horse-1", "email": "New@Example.test"}


class FakeStore:
    def __init__(self):
        self.users: dict[int, dict] = {}
        self.audit: list[dict] = []
        self.sports: dict[int, list[str]] = {}
        self.athletes = {7}
        self.session = MagicMock(commit=AsyncMock(), rollback=AsyncMock())


@pytest.fixture
def store(monkeypatch):
    st = FakeStore()
    R = admin_users.AdminUsersRepository

    async def find_conflicts(self, username, email):
        out = set()
        for u in st.users.values():
            if u["username"].lower() == username.lower():
                out.add("username")
            if email and (u["email"] or "") == email:
                out.add("email")
        return sorted(out)

    async def athlete_exists(self, athlete_id):
        return athlete_id in st.athletes

    async def create_user(self, data):
        uid = len(st.users) + 1
        st.users[uid] = {"id": uid, "created_at": None, "athlete_id": None, **data}
        return uid

    async def get_user_detail(self, user_id):
        u = st.users.get(user_id)
        if not u:
            return None
        keys = ("id", "username", "email", "role", "status", "display_name", "athlete_id", "city", "created_at")
        return {**{k: u.get(k) for k in keys}, "captain_sports": st.sports.get(user_id, [])}

    async def set_captain_sports(self, user_id, sports):
        st.sports[user_id] = sports

    async def log_audit(self, user_id, action, entity, entity_id=None, diff=None):
        st.audit.append({"action": action, "entity_id": entity_id, "diff": diff})

    async def update_user(self, user_id, updates):
        st.users[user_id].update(updates)

    for fn in (
        find_conflicts,
        athlete_exists,
        create_user,
        get_user_detail,
        set_captain_sports,
        log_audit,
        update_user,
    ):
        monkeypatch.setattr(R, fn.__name__, fn)
    app.dependency_overrides[require_admin] = lambda: ADMIN
    app.dependency_overrides[get_current_user] = lambda: ADMIN
    app.dependency_overrides[get_session] = lambda: st.session
    yield st
    app.dependency_overrides.clear()


@pytest.fixture
def http():
    return TestClient(app)


def test_create_user_ok_hashes_password_and_audits_without_it(http, store):
    resp = http.post("/api/admin/users", json=VALID)
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["username"] == "new_user"
    assert body["email"] == "new@example.test"
    assert body["role"] == "user" and body["status"] == "active"
    assert "password" not in body and "password_hash" not in body
    stored = store.users[body["id"]]
    assert stored["password_hash"].startswith("$argon2")
    assert VALID["password"] not in repr(store.audit)
    assert store.audit[0]["action"] == "create_user"
    assert "password" not in store.audit[0]["diff"]["created"]
    store.session.commit.assert_awaited()


def test_create_captain_with_sports_and_athlete(http, store):
    resp = http.post(
        "/api/admin/users",
        json={**VALID, "role": "captain", "captain_sports": ["run", "ski"], "athlete_id": 7, "city": "Москва"},
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["captain_sports"] == ["run", "ski"]
    assert resp.json()["city"] == "Москва"


@pytest.mark.parametrize(
    "patch",
    [
        {"password": "short"},
        {"username": "ab"},
        {"email": "not-an-email"},
        {"role": "superuser"},
        {"status": "pending"},
        {"captain_sports": ["run"]},
        {"role": "captain", "captain_sports": ["chess"]},
    ],
)
def test_create_user_validation_422(http, store, patch):
    assert http.post("/api/admin/users", json={**VALID, **patch}).status_code == 422
    assert not store.users


def test_create_user_unknown_athlete_422(http, store):
    assert http.post("/api/admin/users", json={**VALID, "athlete_id": 999}).status_code == 422


def test_create_user_conflicts_409(http, store):
    assert http.post("/api/admin/users", json=VALID).status_code == 201
    dup_login = http.post("/api/admin/users", json={**VALID, "email": "other@example.test"})
    assert dup_login.status_code == 409
    assert "логином" in dup_login.json()["detail"]
    dup_email = http.post("/api/admin/users", json={**VALID, "username": "someone_else"})
    assert dup_email.status_code == 409
    assert "email" in dup_email.json()["detail"]
    assert len(store.users) == 1


def test_create_user_requires_admin(http, store):
    del app.dependency_overrides[require_admin]
    app.dependency_overrides[get_current_user] = lambda: UserOut(username="cap", role="captain", display_name="C")
    assert http.post("/api/admin/users", json=VALID).status_code == 403
    assert not store.users


def test_patch_status_blocks_and_unblocks_with_session_revocation(http, store, monkeypatch):
    http.post("/api/admin/users", json=VALID)
    revoked = []

    async def fake_revoke(session, user_id, reason, except_public_id=None):
        revoked.append((user_id, reason))
        return 1

    monkeypatch.setattr(admin_users, "revoke_user_sessions", fake_revoke)

    blocked = http.patch("/api/admin/users/1", json={"status": "blocked"})
    assert blocked.status_code == 200, blocked.text
    assert blocked.json()["status"] == "blocked"
    assert revoked == [(1, "status_changed")]

    unblocked = http.patch("/api/admin/users/1", json={"status": "active"})
    assert unblocked.status_code == 200
    assert unblocked.json()["status"] == "active"
    assert revoked == [(1, "status_changed")]
