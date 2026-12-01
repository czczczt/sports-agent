"""/api/agent-review/* доступен только администратору (все методы)."""

import pytest
from fastapi.testclient import TestClient

from app import agent_review
from app.api.auth import get_current_user
from app.main import app
from app.modules.auth.schemas import UserOut

ENDPOINTS = [
    ("GET", "/api/agent-review/page", None),
    ("GET", "/api/agent-review/items", None),
    ("POST", "/api/agent-review/1/decide", {"decision": "approve", "author": "a"}),
    ("POST", "/api/agent-review/1/reset", None),
    ("POST", "/api/agent-review/1/apply", {"push": False}),
    ("DELETE", "/api/agent-review/1", None),
    ("DELETE", "/api/agent-review/clear-all", None),
]


def _user(role: str) -> UserOut:
    return UserOut(id=1, username=role, role=role, status="active", display_name=role, captain_sports=[])


def _client(role: str | None):
    app.dependency_overrides.clear()
    if role is not None:
        app.dependency_overrides[get_current_user] = lambda: _user(role)
    return TestClient(app)


@pytest.fixture(autouse=True)
def _cleanup(monkeypatch):
    def unavailable():
        raise RuntimeError("db down")

    monkeypatch.setattr(agent_review, "_con", unavailable)
    yield
    app.dependency_overrides.clear()


@pytest.mark.parametrize("role", ["user", "captain"])
@pytest.mark.parametrize(("method", "url", "body"), ENDPOINTS)
def test_non_admin_forbidden(role, method, url, body):
    response = _client(role).request(method, url, json=body)
    assert response.status_code == 403


@pytest.mark.parametrize(("method", "url", "body"), ENDPOINTS)
def test_admin_passes_guard(method, url, body):
    response = _client("admin").request(method, url, json=body)
    assert response.status_code in (200, 503)


def test_admin_page_reports_db_error_with_200():
    response = _client("admin").get("/api/agent-review/page")
    assert response.status_code == 200
    assert response.json()["db_error"] == "db down"


def test_reset_demo_removed():
    assert _client("admin").post("/api/agent-review/reset-demo").status_code in (404, 405)


def test_router_level_admin_dependency():
    from app.api.auth import require_admin

    assert [d.dependency for d in agent_review.router.dependencies] == [require_admin]
    assert len(agent_review.router.routes) >= len(ENDPOINTS)
