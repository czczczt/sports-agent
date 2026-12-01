"""Приватность по ролям (SPEC v1.3 §2, §5, §10.2) без БД: фейковые репозитории и сессия."""

import pytest
from fastapi.testclient import TestClient

from app.api.auth import get_current_user, get_optional_current_user
from app.core.postgres import get_session
from app.main import app
from app.modules.athletes.dependencies import get_athlete_service
from app.modules.athletes.schemas import AthleteCandidate, AthleteSummaryResponse, RatingPlaceholder
from app.modules.auth.schemas import UserOut
from app.modules.events.dependencies import get_event_service
from app.modules.events.service import EventService
from app.modules.privacy.service import anonymize_athlete_results, anonymize_non_employee_results

EMPLOYEE_ROW = {
    "result_id": 1,
    "athlete_id": 1,
    "bib": "A-7",
    "full_name_raw": "Фёдоров Иван Иванович",
    "athlete_display_name": "Фёдоров Иван",
    "gender": "M",
    "age": 36,
    "birth_year": 1990,
    "club_raw": "Сбер Клуб",
    "place_abs": 1,
    "place_gender": 1,
    "chip_time_s": 2400.0,
    "gun_time_s": 2403.0,
    "status": "FIN",
    "official_time_s": None,
    "place_by": "chip",
    "points": 123.4,
}
STRANGER_ROW = {
    **EMPLOYEE_ROW,
    "result_id": 3,
    "athlete_id": None,
    "bib": None,
    "full_name_raw": "Участник",
    "athlete_display_name": None,
    "club_raw": None,
    "place_abs": 3,
    "points": None,
}


class FakeEventsRepo:
    def __init__(self, visible_athletes=(1,)):
        self.visible_athletes = set(visible_athletes)
        self.protocol_calls = []
        self.athlete_result_calls = []

    async def race(self, race_id):
        return {
            "id": race_id,
            "event_id": 1,
            "name_raw": "10 км",
            "norm_distance": "10k",
            "distance_m": 10000,
            "total_count": 5,
        }

    async def race_distance(self, race_id):
        return {"distance_m": 10000}

    async def relay_members(self, race_id):
        return []

    async def event(self, event_id):
        return {
            "id": event_id,
            "source_id": 1,
            "source_name": "test",
            "title": "Старт",
            "date_begin": "2026-11-01",
            "date_end": "2026-11-01",
            "place": "Москва",
            "address": None,
            "status": "done",
            "sport": "run",
            "series_id": None,
            "series_name": None,
            "possible_duplicate_id": None,
        }

    async def event_races(self, event_id):
        return []

    async def get_past_edition_stats(self, **kwargs):
        return None

    async def protocol(self, race_id, search=None, limit=300, offset=0, employees_only=False, privileged=False):
        self.protocol_calls.append({"employees_only": employees_only, "privileged": privileged})
        rows = [EMPLOYEE_ROW]
        if not employees_only:
            rows.append(STRANGER_ROW)
        return rows

    async def race_counts(self, race_id):
        return {"finishers": 3, "sber_finishers": 1}

    async def finishers(self, race_id):
        return [
            {"id": 1, "chip_time_s": 2400.0, "gun_time_s": None, "place_abs": 1, "athlete_id": 1},
            {"id": 3, "chip_time_s": 2600.0, "gun_time_s": None, "place_abs": 3, "athlete_id": None},
        ]

    async def athlete_status(self, race_id, athlete_id):
        return None

    async def athlete_visible(self, athlete_id):
        return athlete_id in self.visible_athletes

    async def athlete_result(self, race_id, athlete_id):
        self.athlete_result_calls.append(athlete_id)
        return {**EMPLOYEE_ROW, "athlete_id": athlete_id, "place_abs": 500}


def make_user(role, athlete_id=None):
    return UserOut(id=10, username=role, role=role, display_name=role, athlete_id=athlete_id)


@pytest.fixture
def repo():
    return FakeEventsRepo()


@pytest.fixture
def as_role(repo):
    def apply(role, athlete_id=None):
        user = make_user(role, athlete_id)
        app.dependency_overrides[get_current_user] = lambda: user
        app.dependency_overrides[get_optional_current_user] = lambda: user
        app.dependency_overrides[get_event_service] = lambda: EventService(repo)

    yield apply
    for dependency in (get_current_user, get_optional_current_user, get_event_service):
        app.dependency_overrides.pop(dependency, None)


@pytest.fixture
def http():
    return TestClient(app)


def test_user_protocol_contains_only_employees_without_club_and_patronymic(http, as_role, repo):
    as_role("user")
    response = http.get("/api/races/1")
    assert response.status_code == 200, response.text
    data = response.json()
    assert repo.protocol_calls == [{"employees_only": True, "privileged": False}]
    assert [r["result_id"] for r in data["results"]] == [1]
    row = data["results"][0]
    assert row["full_name_raw"] == "Фёдоров Иван"
    assert row["club_raw"] is None
    assert row["birth_year"] == 1990


def test_user_cannot_disable_employees_only_filter(http, as_role, repo):
    as_role("user")
    response = http.get("/api/races/1/results?employees_only=false")
    assert response.status_code == 200
    assert repo.protocol_calls == [{"employees_only": True, "privileged": False}]
    assert [r["result_id"] for r in response.json()] == [1]


@pytest.mark.parametrize("role", ["captain", "admin"])
def test_privileged_protocol_is_full_with_masked_strangers(http, as_role, repo, role):
    as_role(role)
    data = http.get("/api/races/1").json()
    assert repo.protocol_calls == [{"employees_only": False, "privileged": True}]
    by_id = {r["result_id"]: r for r in data["results"]}
    assert by_id[1]["full_name_raw"] == "Фёдоров Иван Иванович"
    assert by_id[1]["club_raw"] == "Сбер Клуб"
    assert by_id[3]["full_name_raw"] == "Участник"
    assert by_id[3]["athlete_id"] is None
    assert by_id[3]["club_raw"] is None


@pytest.mark.parametrize("role", ["user", "captain", "admin"])
def test_race_page_counters_for_every_role(http, as_role, role):
    as_role(role)
    data = http.get("/api/races/1").json()
    assert data["finishers_count"] == 3
    assert data["sber_finishers_count"] == 1
    assert data["competition"]["total_finishers"] == 2


def test_user_highlight_of_foreign_hidden_athlete_is_ignored(http, as_role, repo):
    as_role("user", athlete_id=1)
    data = http.get("/api/races/1?athlete_id=99").json()
    assert repo.athlete_result_calls == []
    assert data["pinned_athlete_result"] is None
    assert data["competition"]["athlete_result"] is None


def test_user_highlight_of_visible_athlete_and_self_is_allowed(http, as_role, repo):
    repo.visible_athletes = {1, 2}
    as_role("user", athlete_id=7)
    http.get("/api/races/1?athlete_id=2")
    http.get("/api/races/1?athlete_id=7")
    assert repo.athlete_result_calls == [2, 7]


def test_competition_endpoint_does_not_reveal_foreign_hidden_athlete(http, as_role):
    as_role("user", athlete_id=1)
    data = http.get("/api/races/1/competition?athlete_id=99").json()
    assert data["athlete_result"] is None


def test_privileged_highlight_is_not_restricted(http, as_role, repo):
    as_role("admin")
    http.get("/api/races/1?athlete_id=99")
    assert repo.athlete_result_calls == [99]


class FakeAthleteService:
    def __init__(self, athlete):
        self.stored = athlete

    async def search_candidates(self, last_name, birth_year=None, limit=50):
        return [self.stored.model_copy()]

    async def athlete(self, athlete_id):
        return self.stored.model_copy()

    async def results(self, athlete_id):
        return []

    async def summary(self, athlete_id):
        return AthleteSummaryResponse(
            athlete=self.stored.model_copy(),
            total_starts=0,
            personal_bests=[],
            dynamics=[],
            rating=RatingPlaceholder(status="no_data", message="-", starts_count=0),
            has_cached_assessment=False,
        )


def full_athlete(**overrides):
    data = {
        "id": 1,
        "display_name": "Фёдоров Иван",
        "first_name": "Иван",
        "last_name": "Фёдоров",
        "middle_name": "Иванович",
        "birth_date": "1990-05-15",
        "birth_year": 1990,
        "gender": "M",
        "city": "Москва",
        "region": "Москва",
        "club": "Сбер Клуб",
        "employee_status": "presumed",
    }
    return AthleteCandidate(**(data | overrides))


@pytest.fixture
def as_athlete_viewer():
    def apply(role, athlete, athlete_id=None):
        user = make_user(role, athlete_id)
        app.dependency_overrides[get_current_user] = lambda: user
        app.dependency_overrides[get_optional_current_user] = lambda: user
        app.dependency_overrides[get_athlete_service] = lambda: FakeAthleteService(athlete)

    yield apply
    for dependency in (get_current_user, get_optional_current_user, get_athlete_service):
        app.dependency_overrides.pop(dependency, None)


HIDDEN_FOR_USER = ("birth_date", "middle_name", "city", "region", "club")


@pytest.mark.parametrize("endpoint", ["summary", "search"])
def test_user_never_sees_private_athlete_fields(http, as_athlete_viewer, endpoint):
    as_athlete_viewer("user", full_athlete(), athlete_id=555)
    url = "/api/athletes/1/summary" if endpoint == "summary" else "/api/athletes/search?last_name=Фёдоров"
    body = http.get(url).json()
    athlete = body["athlete"] if endpoint == "summary" else body[0]
    assert all(athlete[field] is None for field in HIDDEN_FOR_USER)
    assert athlete["birth_year"] == 1990
    assert athlete["first_name"] == "Иван"


@pytest.mark.parametrize("role", ["captain", "admin"])
def test_privileged_sees_private_athlete_fields(http, as_athlete_viewer, role):
    as_athlete_viewer(role, full_athlete())
    athlete = http.get("/api/athletes/1/summary").json()["athlete"]
    assert athlete["birth_date"] == "1990-05-15"
    assert athlete["middle_name"] == "Иванович"
    assert athlete["city"] == "Москва"
    assert athlete["club"] == "Сбер Клуб"


def test_athlete_sees_own_private_fields(http, as_athlete_viewer):
    as_athlete_viewer("user", full_athlete(), athlete_id=1)
    athlete = http.get("/api/athletes/1/summary").json()["athlete"]
    assert athlete["birth_date"] == "1990-05-15"
    assert athlete["city"] == "Москва"


@pytest.mark.parametrize("variant", [{"is_hidden": True}, {"employee_status": "not_employee"}])
@pytest.mark.parametrize("endpoint", ["summary", "results"])
def test_hidden_or_not_employee_athlete_is_404_for_user_only(http, as_athlete_viewer, variant, endpoint):
    url = f"/api/athletes/1/{endpoint}"
    as_athlete_viewer("user", full_athlete(**variant), athlete_id=555)
    assert http.get(url).status_code == 404
    as_athlete_viewer("captain", full_athlete(**variant))
    assert http.get(url).status_code == 200
    as_athlete_viewer("user", full_athlete(**variant), athlete_id=1)
    assert http.get(url).status_code == 200


class FakeResult:
    def __init__(self, rows=None, rowcount=0):
        self.rows = rows or []
        self.rowcount = rowcount

    def mappings(self):
        return self

    def first(self):
        return self.rows[0] if self.rows else None

    def all(self):
        return self.rows


class FakeSession:
    def __init__(self, anonymize_rowcount=2, athlete_status="presumed"):
        self.anonymize_rowcount = anonymize_rowcount
        self.athlete_status = athlete_status
        self.statements = []
        self.audit_actions = []
        self.commits = 0

    async def execute(self, clause, params=None):
        sql = str(clause)
        self.statements.append(sql)
        if "UPDATE result r" in sql:
            return FakeResult(rowcount=self.anonymize_rowcount)
        if "INSERT INTO audit_log" in sql:
            self.audit_actions.append(params.get("action") or "anonymize_athlete_results")
            return FakeResult()
        if "FROM athlete WHERE id" in sql:
            return FakeResult([{"id": 1, "display_name": "Фёдоров Иван", "employee_status": self.athlete_status}])
        return FakeResult()

    async def commit(self):
        self.commits += 1


@pytest.mark.asyncio
async def test_anonymize_athlete_results_is_idempotent_and_audited():
    session = FakeSession(anonymize_rowcount=3)
    assert await anonymize_athlete_results(session, 1, actor_id=10) == 3
    update = session.statements[0]
    assert "is_anonymized IS NOT TRUE" in update
    assert "birth_date = NULL" in update
    assert "full_name_raw = 'Участник'" in update
    assert len(session.audit_actions) == 1

    again = FakeSession(anonymize_rowcount=0)
    assert await anonymize_athlete_results(again, 1, actor_id=10) == 0
    assert again.audit_actions == []


@pytest.mark.asyncio
async def test_anonymize_non_employee_results_clears_birth_date_and_is_idempotent():
    session = FakeSession(anonymize_rowcount=4)
    assert await anonymize_non_employee_results(session) == 4
    assert "is_anonymized IS NOT TRUE" in session.statements[0]
    assert "birth_date = NULL" in session.statements[0]


@pytest.fixture
def as_moderator():
    session = FakeSession()
    user = make_user("admin")
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_session] = lambda: session
    yield session
    app.dependency_overrides.pop(get_current_user, None)
    app.dependency_overrides.pop(get_session, None)


def test_not_employee_verdict_defers_anonymization(http, as_moderator):
    response = http.post("/api/admin/verify-queue/1/decision", json={"status": "not_employee"})
    assert response.status_code == 200, response.text
    statements = as_moderator.statements
    assert not any("UPDATE result r" in sql for sql in statements)
    update = next(sql for sql in statements if "UPDATE athlete" in sql)
    assert "not_employee_since" in update
    assert "anonymize_athlete_results" not in as_moderator.audit_actions
    assert "not_employee_marked" in as_moderator.audit_actions
    assert as_moderator.commits == 1


def test_confirmed_verdict_does_not_anonymize(http, as_moderator):
    response = http.post("/api/admin/verify-queue/1/decision", json={"status": "confirmed"})
    assert response.status_code == 200, response.text
    assert not any("UPDATE result r" in sql for sql in as_moderator.statements)


def test_repeated_not_employee_verdict_does_not_re_mark(http, as_moderator):
    as_moderator.athlete_status = "not_employee"
    response = http.post("/api/admin/verify-queue/1/decision", json={"status": "not_employee"})
    assert response.status_code == 200, response.text
    assert "not_employee_marked" not in as_moderator.audit_actions


def test_confirmed_after_not_employee_cancels_deferred_anonymization(http, as_moderator):
    as_moderator.athlete_status = "not_employee"
    response = http.post("/api/admin/verify-queue/1/decision", json={"status": "confirmed"})
    assert response.status_code == 200, response.text
    update = next(sql for sql in as_moderator.statements if "UPDATE athlete" in sql)
    assert "ELSE NULL END" in update
    assert "not_employee_cancelled" in as_moderator.audit_actions


def _patch_athlete(http, as_moderator, monkeypatch, old_status, new_status):
    from app.api import admin_athletes

    existing = {
        "id": 1,
        "display_name": "Фёдоров Иван",
        "first_name": "Иван",
        "last_name": "Фёдоров",
        "employee_status": old_status,
        "employee_until": None,
    }

    async def fake_detail(self, athlete_id):
        return {
            **existing,
            "middle_name": None,
            "birth_date": None,
            "birth_year": 1990,
            "gender": "M",
            "city": None,
            "club": None,
            "employee_since": None,
            "is_hidden": False,
            "starts_count": 0,
            "results_count": 0,
        }

    monkeypatch.setattr(admin_athletes.AdminAthletesRepository, "get_athlete_detail", fake_detail)
    response = http.patch("/api/admin/athletes/1", json={"employee_status": new_status})
    assert response.status_code == 200, response.text


def test_patch_not_employee_defers_anonymization(http, as_moderator, monkeypatch):
    _patch_athlete(http, as_moderator, monkeypatch, "presumed", "not_employee")
    assert not any("UPDATE result r" in sql for sql in as_moderator.statements)
    update = next(sql for sql in as_moderator.statements if "UPDATE athlete" in sql)
    assert "COALESCE(not_employee_since, now())" in update
    assert "not_employee_marked" in as_moderator.audit_actions
    assert "anonymize_athlete_results" not in as_moderator.audit_actions


def test_patch_out_of_not_employee_cancels(http, as_moderator, monkeypatch):
    _patch_athlete(http, as_moderator, monkeypatch, "not_employee", "presumed")
    assert "not_employee_cancelled" in as_moderator.audit_actions
    assert not any("UPDATE result r" in sql for sql in as_moderator.statements)
