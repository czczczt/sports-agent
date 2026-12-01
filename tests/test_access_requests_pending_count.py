from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.api.auth import get_current_user
from app.core.postgres import get_session
from app.main import app
from app.modules.access_requests.repository import AccessRequestsRepository
from app.modules.auth.schemas import UserOut

URL = "/api/admin/access-requests/pending-count"


def _user(role: str) -> UserOut:
    return UserOut(id=1, username=role, role=role, status="active", display_name=role, captain_sports=[])


def _client(role: str | None):
    app.dependency_overrides.clear()
    app.dependency_overrides[get_session] = lambda: MagicMock()
    if role is not None:
        app.dependency_overrides[get_current_user] = lambda: _user(role)
    return TestClient(app)


@pytest.fixture(autouse=True)
def _cleanup(monkeypatch):
    calls = []

    async def scalar(self, sql, params=None):
        calls.append(params)
        return 4

    monkeypatch.setattr(AccessRequestsRepository, "scalar", scalar)
    yield calls
    app.dependency_overrides.clear()


def test_user_forbidden():
    assert _client("user").get(URL).status_code == 403


def test_anonymous_unauthorized():
    assert _client(None).get(URL).status_code == 401


@pytest.mark.parametrize("role", ["captain", "admin"])
def test_captain_and_admin_get_count(role, _cleanup):
    response = _client(role).get(URL)
    assert response.status_code == 200
    assert response.json() == {"pending": 4}
    assert _cleanup == [{"status": "pending"}]
