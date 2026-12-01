"""Аудит доступов без БД: анонимный вызов любого /api-маршрута даёт 401, легаси-маунтов без /api нет."""

import re

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

try:
    from fastapi.routing import iter_route_contexts
except ImportError:
    def iter_route_contexts(routes):
        return iter(routes)

from app.api.auth import get_current_user, get_optional_current_user
from app.core.postgres import get_session
from app.main import app
from app.modules.athletes.dependencies import get_athlete_service
from app.modules.athletes.schemas import AthleteCandidate
from app.modules.auth.schemas import UserOut

PUBLIC_API_PREFIXES = ("/api/auth/",)
LEGACY_PREFIXES = ("/athletes", "/events", "/races")


def _api_routes():
    for route in iter_route_contexts(app.routes):
        if isinstance(getattr(route, "original_route", route), APIRoute) and route.path.startswith("/api/") and not route.path.startswith(PUBLIC_API_PREFIXES):
            for method in sorted(route.methods - {"HEAD", "OPTIONS"}):
                yield method, re.sub(r"\{[^}]+\}", "1", route.path)


def test_no_unprefixed_legacy_api_routes():
    paths = [r.path for r in iter_route_contexts(app.routes) if isinstance(getattr(r, "original_route", r), APIRoute)]
    assert not [p for p in paths if p.startswith(LEGACY_PREFIXES)]


@pytest.mark.parametrize(("method", "path"), list(_api_routes()))
def test_anonymous_gets_401(method, path):
    app.dependency_overrides[get_session] = lambda: object()
    try:
        response = TestClient(app).request(method, path)
    finally:
        app.dependency_overrides.pop(get_session, None)
    assert response.status_code == 401, response.text


class FakeAthletes:
    def __init__(self, hidden: bool):
        self.hidden = hidden

    async def search_candidates(self, **kwargs):
        return [
            AthleteCandidate(
                id=1, display_name="Иванов Иван", city="Москва", region="МО", club="Сбер",
                birth_date="1990-01-01", middle_name="Иванович",
            )
        ]

    async def athlete(self, athlete_id):
        return type("A", (), {"is_hidden": self.hidden, "employee_status": "confirmed"})()

    async def results(self, athlete_id):
        return []


def _user(role):
    return UserOut(id=5, username=role, role=role, display_name=role)


@pytest.fixture
def client():
    yield TestClient(app)
    app.dependency_overrides.clear()


def _login(role, hidden=False):
    app.dependency_overrides[get_athlete_service] = lambda: FakeAthletes(hidden)
    user = _user(role)
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_optional_current_user] = lambda: user


@pytest.mark.parametrize(("role", "sees_pii"), [("user", False), ("captain", True), ("admin", True)])
def test_search_pii_by_role(client, role, sees_pii):
    _login(role)
    row = client.get("/api/athletes/search?last_name=Иванов").json()[0]
    assert (row["city"] is not None) is sees_pii
    assert (row["birth_date"] is not None) is sees_pii
    assert (row["club"] is not None) is sees_pii


def test_hidden_athlete_results_404_for_user(client):
    _login("user", hidden=True)
    assert client.get("/api/athletes/2/results").status_code == 404
