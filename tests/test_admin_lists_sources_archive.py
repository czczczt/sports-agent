from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

from app.api import admin_athletes, admin_sources, admin_users
from app.api.auth import get_current_user, require_admin, require_captain_or_admin
from app.core.postgres import get_session
from app.main import app
from app.modules.auth.schemas import UserOut
from app.modules.rating.periods import ski_season_label
from app.modules.rating.repository import RatingRepository

ADMIN = UserOut(username="root", role="admin", display_name="Root")


class _Session:
    rollbacks = 0

    async def commit(self):
        pass

    async def rollback(self):
        _Session.rollbacks += 1


@pytest.fixture
def http():
    app.dependency_overrides[require_admin] = lambda: ADMIN
    app.dependency_overrides[require_captain_or_admin] = lambda: ADMIN
    app.dependency_overrides[get_current_user] = lambda: ADMIN
    app.dependency_overrides[get_session] = lambda: _Session()
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_users_list_reports_total_in_headers_and_keeps_list_body(http, monkeypatch):
    seen = {}

    async def list_users(self, role=None, status_filter=None, limit=50, offset=0):
        seen["page"] = (role, status_filter, limit, offset)
        return [
            {"id": 5, "username": "u5", "role": "user", "status": "active", "captain_sports": [], "created_at": None}
        ]

    async def count_users(self, role=None, status_filter=None):
        seen["count"] = (role, status_filter)
        return 137

    monkeypatch.setattr(admin_users.AdminUsersRepository, "list_users", list_users)
    monkeypatch.setattr(admin_users.AdminUsersRepository, "count_users", count_users)
    resp = http.get("/api/admin/users?role=user&status=active&limit=20&offset=40")
    assert resp.status_code == 200, resp.text
    assert [u["id"] for u in resp.json()] == [5]
    assert resp.headers["X-Total-Count"] == "137"
    assert (resp.headers["X-Limit"], resp.headers["X-Offset"]) == ("20", "40")
    assert seen == {"page": ("user", "active", 20, 40), "count": ("user", "active")}


def test_users_list_defaults_to_limit_50_and_rejects_oversized_limit(http, monkeypatch):
    async def list_users(self, **kwargs):
        return []

    async def count_users(self, *args):
        return 0

    monkeypatch.setattr(admin_users.AdminUsersRepository, "list_users", list_users)
    monkeypatch.setattr(admin_users.AdminUsersRepository, "count_users", count_users)
    default = http.get("/api/admin/users")
    assert (default.headers["X-Limit"], default.headers["X-Offset"], default.headers["X-Total-Count"]) == (
        "50",
        "0",
        "0",
    )
    assert http.get("/api/admin/users?limit=201").status_code == 422
    assert http.get("/api/admin/users?offset=-1").status_code == 422


def test_athletes_list_reports_total_in_headers(http, monkeypatch):
    seen = {}

    async def list_athletes(self, query=None, employee_status=None, is_hidden=None, limit=50, offset=0):
        seen["page"] = (query, employee_status, is_hidden, limit, offset)
        return [{"id": 3, "display_name": "Иванов Иван"}]

    async def count_athletes(self, query=None, employee_status=None, is_hidden=None):
        seen["count"] = (query, employee_status, is_hidden)
        return 4321

    monkeypatch.setattr(admin_athletes.AdminAthletesRepository, "list_athletes", list_athletes)
    monkeypatch.setattr(admin_athletes.AdminAthletesRepository, "count_athletes", count_athletes)
    resp = http.get("/api/admin/athletes?query=иван&employee_status=presumed&is_hidden=false&limit=10&offset=30")
    assert resp.status_code == 200, resp.text
    assert resp.json()[0]["id"] == 3
    assert resp.headers["X-Total-Count"] == "4321"
    assert (resp.headers["X-Limit"], resp.headers["X-Offset"]) == ("10", "30")
    assert seen["page"] == ("иван", "presumed", False, 10, 30)
    assert seen["count"] == ("иван", "presumed", False)
    assert http.get("/api/admin/athletes?limit=500").status_code == 422


def test_openapi_documents_total_count_header():
    spec = app.openapi()
    for path in ("/api/admin/users", "/api/admin/athletes"):
        headers = spec["paths"][path]["get"]["responses"]["200"]["headers"]
        assert "X-Total-Count" in headers


@pytest.mark.parametrize("patch", [{"role": "superuser"}, {"status": "pending"}, {"captain_sports": ["chess"]}])
def test_user_update_rejects_values_outside_literals(http, patch):
    assert http.patch("/api/admin/users/1", json=patch).status_code == 422


class _SourceStore:
    def __init__(self):
        self.row = {
            "id": 1,
            "name": "probeg",
            "base_url": "https://probeg.org",
            "platform": "probeg",
            "enabled": True,
            "priority": 1,
            "sport_types": "run",
        }
        self.updates = []


@pytest.fixture
def sources(http, monkeypatch):
    store = _SourceStore()

    async def get_source(self, source_id):
        return dict(store.row) if source_id == 1 else None

    async def update_source(self, source_id, updates):
        store.updates.append(updates)
        store.row.update(updates)

    async def log_audit(self, *args, **kwargs):
        pass

    monkeypatch.setattr(admin_sources.AdminSourcesRepository, "get_source", get_source)
    monkeypatch.setattr(admin_sources.AdminSourcesRepository, "update_source", update_source)
    monkeypatch.setattr(admin_sources.AdminSourcesRepository, "log_audit", log_audit)
    return store


def test_source_name_and_platform_are_updated(http, sources):
    resp = http.patch("/api/admin/sources/1", json={"name": "  Пробег  ", "platform": "rr_api"})
    assert resp.status_code == 200, resp.text
    assert sources.updates == [{"name": "Пробег", "platform": "rr_api"}]
    assert resp.json()["name"] == "Пробег"
    assert resp.json()["platform"] == "rr_api"


def test_source_duplicate_name_returns_409(http, sources, monkeypatch):
    async def duplicate(self, source_id, updates):
        raise IntegrityError("UPDATE source", {}, Exception("source_name_key"))

    monkeypatch.setattr(admin_sources.AdminSourcesRepository, "update_source", duplicate)
    before = _Session.rollbacks
    resp = http.patch("/api/admin/sources/1", json={"name": "Дубликат"})
    assert resp.status_code == 409
    assert resp.json()["detail"] == "Источник с таким названием уже существует"
    assert _Session.rollbacks == before + 1


@pytest.mark.parametrize(
    "patch",
    [{"name": ""}, {"name": "   "}, {"name": "x" * 101}, {"platform": "myspace"}, {"platform": ""}],
)
def test_source_invalid_name_or_platform_rejected(http, sources, patch):
    assert http.patch("/api/admin/sources/1", json=patch).status_code == 422
    assert sources.updates == []


class _ArchiveRepo(RatingRepository):
    def __init__(self, cut_rows, rl_rows):
        self.cut_rows, self.rl_rows = cut_rows, rl_rows
        self.queries = []
        self.rl_args = None

    async def fetchval(self, query, *args):
        return True

    async def fetch(self, query, *args):
        self.queries.append(query)
        if "FROM rl_points" in query:
            self.rl_args = args
            return self.rl_rows
        if "FROM rating_snapshot" in query:
            return [{"athlete_id": 10, "rank": 5}]
        if "c.date_begin BETWEEN" in query:
            return self.cut_rows
        return []


def _cut(points):
    return [
        {
            "athlete_id": 10,
            "display_name": "Лыжник Пётр",
            "birth_year": 1988,
            "gender": "M",
            "points": points,
            "best_points": points,
            "starts_count": 1,
        }
    ]


@pytest.mark.asyncio
async def test_archive_period_has_null_rank_delta_and_skips_snapshots():
    repo = _ArchiveRepo(_cut(100.0), [])
    page = await repo.get_rating_page(sport="run", window=(date(2025, 1, 1), date(2025, 12, 31)))
    assert page["rows"][0]["rank_delta"] is None
    assert not any("rating_snapshot" in q for q in repo.queries)


@pytest.mark.asyncio
async def test_as_of_cut_keeps_rank_delta_from_snapshot():
    repo = _ArchiveRepo(_cut(100.0), [])
    page = await repo.get_rating_page(sport="run", as_of=date(2026, 3, 1))
    assert page["rows"][0]["rank_delta"] == 4


@pytest.mark.asyncio
async def test_ski_archive_reads_rl_points_of_the_period_season():
    repo = _ArchiveRepo(_cut(100.0), [{"athlete_id": 10, "points": 700.0}])
    page = await repo.get_rating_page(sport="ski", window=(date(2024, 11, 1), date(2025, 5, 30)))
    assert repo.rl_args == ("2024/25",)
    assert page["rows"][0]["points"] == pytest.approx(200.0)


@pytest.mark.parametrize(
    "day,label",
    [
        (date(2025, 6, 30), "2024/25"),
        (date(2025, 7, 1), "2025/26"),
        (date(2026, 6, 30), "2025/26"),
        (date(2099, 12, 31), "2099/00"),
        (date(2026, 1, 1), "2025/26"),
    ],
)
def test_ski_season_label_runs_july_to_june(day, label):
    assert ski_season_label(day) == label
