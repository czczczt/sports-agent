import importlib
import re

import psycopg
import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from app.core.database import async_postgres_url
from app.main import app
from app.pipeline.import_sqlite import migrate

try:
    from fastapi.routing import iter_route_contexts
except ImportError:  # FastAPI versions that eagerly flatten included routers.
    def iter_route_contexts(routes):
        return iter(routes)


def headers(client):
    response = client.post(
        "/api/auth/login", json={"username": "user", "password": "user"}
    )
    assert response.status_code == 200
    csrf = client.cookies.get("csrf_token")
    headers = {"Cookie": f"sid={client.cookies.get('sid')}; csrf_token={csrf}", "X-CSRF-Token": csrf}
    client.cookies.clear()
    return headers


def test_every_domain_route_requires_auth():
    with TestClient(app) as client:
        routes = [
            route
            for route in iter_route_contexts(app.routes)
            if isinstance(getattr(route, "original_route", route), APIRoute)
            and (
                route.path.startswith("/api/")
                or route.path.startswith(("/athletes", "/events", "/races"))
            )
            and not route.path.startswith("/api/auth")
        ]
        assert routes
        for route in routes:
            path = re.sub(r"\{[^}]+\}", "1", route.path)
            for method in route.methods:
                response = client.request(method, path)
                assert response.status_code == 401, (method, path, response.text)


def test_empty_startup_and_health(empty_client):
    client = empty_client
    assert client.get("/health/live").status_code == 200
    assert client.get("/health/ready").status_code == 200
    auth = headers(client)
    assert client.get("/api/athletes/search?last_name=test", headers=auth).json() == []
    assert client.get("/api/events", headers=auth).json() == []
    rating = client.get("/api/rating", headers=auth)
    assert rating.status_code == 200, rating.text
    assert rating.json()["rows"] == []
    assert client.get("/api/athletes/999/summary", headers=auth).status_code == 404
    assert client.get("/api/races/999", headers=auth).status_code == 404


def test_login_profiles_events_protocol_and_rating(client, migrated_url, sqlite_source):
    migrate(sqlite_source, migrated_url)
    auth = headers(client)
    admin_response = client.post(
        "/api/auth/login", json={"username": "admin", "password": "admin"}
    )
    assert admin_response.status_code == 200
    admin_csrf = client.cookies.get("csrf_token")
    auth = {"Cookie": f"sid={client.cookies.get('sid')}; csrf_token={admin_csrf}", "X-CSRF-Token": admin_csrf}
    client.cookies.clear()
    for spelling in ("федоров", "ФЁДОРОВ"):
        response = client.get(
            "/api/athletes/search", params={"last_name": spelling}, headers=auth
        )
        assert response.status_code == 200, response.text
        assert [row["id"] for row in response.json()] == [1]
    expectations = {
        "/api/athletes/1/summary": {"athlete", "personal_bests", "dynamics", "rating"},
        "/api/events/1": {"id", "races"},
        "/api/races/1": {"race", "event", "results", "competition", "rating_leaders"},
        "/api/rating": {"rows", "total", "period_start", "period_end", "me_row"},
        "/api/rating/formula": {"norms"},
    }
    for path, keys in expectations.items():
        response = client.get(path, headers=auth)
        assert response.status_code == 200, (path, response.text)
        assert keys <= response.json().keys(), (path, response.json())
    response = client.get("/api/athletes/1/results", headers=auth)
    assert response.status_code == 200, response.text
    assert response.json()[0]["result_id"] == 1
    response = client.get("/api/races/1/results", headers=auth)
    assert response.status_code == 200, response.text
    results = response.json()
    assert [row["result_id"] for row in results] == [1, 2, 3]
    assert [row["bib"] for row in results] == ["A-7", None, None]
    employee = results[0]
    assert employee["athlete_id"] == 1
    assert employee["full_name_raw"] == "Фёдоров Иван"
    outsider = results[2]
    assert outsider["athlete_id"] is None
    assert outsider["full_name_raw"] == "Участник"
    assert outsider["club_raw"] is None
    assert outsider["place_abs"] == 3
    assert outsider["chip_time_s"] == 2600
    found = client.get("/api/races/1/results", params={"search": "A-7"}, headers=auth)
    assert len(found.json()) == 1
    rating = client.get("/api/rating?athlete_id=1", headers=auth).json()
    assert rating["me_row"]["points"] == 123.456
    assert {row["athlete_id"]: row["points"] for row in rating["rows"]} == {
        1: 123.456,
        2: 87.125,
    }


def test_competition_with_unknown_athlete_status(client, migrated_url, auth_headers):
    with psycopg.connect(migrated_url) as connection:
        connection.execute(
            "UPDATE result SET status=NULL, chip_time_s=NULL, gun_time_s=NULL, position=NULL WHERE id=1"
        )
    response = client.get(
        "/api/races/1/competition", params={"athlete_id": 1}, headers=auth_headers("admin")
    )
    assert response.status_code == 200
    result = response.json()["athlete_result"]
    assert result["result_id"] == 1
    assert result["status"] is None
    assert result["time_formatted"] is None
    assert result["pace_formatted"] is None


def test_assessment_uses_cache_without_real_llm(
    client, migrated_url, sqlite_source, monkeypatch
):
    migrate(sqlite_source, migrated_url)
    agent = importlib.import_module("app.services.agent_service")
    monkeypatch.setattr(agent, "GIGACHAT_CREDENTIALS", "test-credentials")
    calls = []

    async def token(*args):
        calls.append("token")
        return "fake-token"

    async def completion(*args):
        calls.append("completion")
        return "Synthetic assessment"

    monkeypatch.setattr(agent, "get_gigachat_token", token)
    monkeypatch.setattr(agent, "call_gigachat_chat", completion)
    auth = headers(client)
    first = client.post("/api/athletes/1/assessment", headers=auth)
    assert first.status_code == 200, first.text
    assert first.json()["cached"] is False
    second = client.post("/api/athletes/1/assessment", headers=auth)
    assert second.status_code == 200, second.text
    assert second.json()["cached"] is True
    assert second.json()["assessment_text"] == "Synthetic assessment"
    assert calls == ["token", "completion"]


def test_sqlite_runtime_is_rejected():
    for url in ("sqlite:///running.db", "sqlite+aiosqlite:///running.db"):
        with pytest.raises(ValueError, match="PostgreSQL"):
            async_postgres_url(url)
