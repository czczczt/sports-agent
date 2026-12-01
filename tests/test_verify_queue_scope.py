"""Видимость очереди проверки по видам спорта: фейковая сессия и подмена зависимостей, БД не нужна."""

import pytest
from fastapi.testclient import TestClient

from app.api import verify_queue
from app.api.auth import get_current_user
from app.core.postgres import get_session
from app.main import app
from app.modules.auth.schemas import UserOut
from app.modules.rating import recalculation as rating_service


def _user(role, sports=()):
    return UserOut(
        id=1, username=role, role=role, status="active", display_name=role, athlete_id=None, captain_sports=list(sports)
    )


@pytest.fixture
def api(monkeypatch):
    calls = []

    async def fake_queue(session, top_n=None, sports=None):
        calls.append(sports)
        return []

    monkeypatch.setattr(verify_queue, "get_unverified_queue", fake_queue)
    app.dependency_overrides[get_session] = lambda: object()
    with TestClient(app) as client:
        yield client, calls
    app.dependency_overrides.pop(get_session, None)
    app.dependency_overrides.pop(get_current_user, None)


def _as(role, sports=()):
    app.dependency_overrides[get_current_user] = lambda: _user(role, sports)


def test_admin_sees_all_sports_or_requested_one(api):
    client, calls = api
    _as("admin")
    assert client.get("/api/admin/verify-queue").status_code == 200
    assert client.get("/api/admin/verify-queue?sport=ski").status_code == 200
    assert calls == [None, ["ski"]]


def test_captain_limited_to_own_sports(api):
    client, calls = api
    _as("captain", ["run", "ski"])
    assert client.get("/api/admin/verify-queue").status_code == 200
    assert client.get("/api/admin/verify-queue?sport=ski").status_code == 200
    assert client.get("/api/admin/verify-queue?sport=trail").status_code == 403
    assert calls == [["run", "ski"], ["ski"]]


def test_captain_without_sports_gets_empty_scope(api):
    client, calls = api
    _as("captain", [])
    assert client.get("/api/admin/verify-queue").json() == []
    assert calls == [[]]


class _Result:
    def mappings(self):
        return self

    def all(self):
        return [{"athlete_id": 1}]


class _RecordingSession:
    def __init__(self):
        self.calls = []

    async def execute(self, statement, params=None):
        self.calls.append((str(statement), params))
        return _Result()


@pytest.mark.asyncio
async def test_queue_reads_rating_entry_with_sport_parameter():
    session = _RecordingSession()
    rows = await rating_service.get_unverified_queue(session, top_n=5, sports=["ski"])
    sql, params = session.calls[0]
    assert rows == [{"athlete_id": 1}]
    assert "running_athlete_rating" not in sql
    assert "'run' AS sport" not in sql
    assert "FROM rating_entry" in sql
    assert params == {"top_n": 5, "sports": ["ski"]}


@pytest.mark.asyncio
async def test_queue_with_empty_sports_does_not_query():
    session = _RecordingSession()
    assert await rating_service.get_unverified_queue(session, top_n=5, sports=[]) == []
    assert session.calls == []


@pytest.mark.asyncio
async def test_queue_sql_includes_flagged_athletes_regardless_of_top_n():
    session = _RecordingSession()
    await rating_service.get_unverified_queue(session, top_n=1)
    sql = session.calls[0][0]
    assert "ra.rank <= :top_n OR ra.review_reason IS NOT NULL" in sql
    assert "UNION ALL" in sql and "a.review_reason IS NOT NULL" in sql


def test_queue_item_exposes_review_reason(monkeypatch):
    async def fake_queue(session, top_n=None, sports=None):
        return [{"athlete_id": 1, "display_name": "A", "gender": "M", "birth_year": 1990, "sport": "run",
                 "rank": 0, "points": 0, "starts_count": 0, "employee_status": "presumed",
                 "review_reason": "club_pattern_excluded", "first_name": None, "last_name": None,
                 "middle_name": None, "birth_date": None, "linked_user_id": None, "linked_username": None,
                 "linked_user_email": None}]

    monkeypatch.setattr(verify_queue, "get_unverified_queue", fake_queue)
    app.dependency_overrides[get_current_user] = lambda: _user("admin")
    app.dependency_overrides[get_session] = lambda: object()
    try:
        body = TestClient(app).get("/api/admin/verify-queue").json()
    finally:
        app.dependency_overrides.clear()
    assert body[0]["review_reason"] == "club_pattern_excluded"
