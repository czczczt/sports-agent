"""Поиск по протоколу (?search=) ограничен строками, видимыми роли: SQL-контракт без БД."""

import pytest

from app.modules.events.service import get_race_results
from app.modules.events.web_repository import EventsWebRepository

VISIBLE = (
    "a.id IS NOT NULL AND a.is_hidden IS NOT TRUE "
    "AND (a.employee_status IS NULL OR a.employee_status != 'not_employee')"
)


MEMBER = (
    "EXISTS (SELECT 1 FROM relay_member rm JOIN athlete ma ON ma.id=rm.athlete_id "
    "WHERE rm.result_id=r.id AND ma.is_hidden IS NOT TRUE "
    "AND (ma.employee_status IS NULL OR ma.employee_status != 'not_employee'))"
)
ROW_VISIBLE = f"(({VISIBLE}) OR {MEMBER})"


class RecordingRepo(EventsWebRepository):
    def __init__(self):
        self.calls = []

    async def rows(self, sql, params=None):
        self.calls.append((" ".join(sql.split()), params))
        return []


async def _where(**kwargs):
    repo = RecordingRepo()
    await repo.protocol(1, **kwargs)
    sql, params = repo.calls[0]
    where = "r.race_id" + sql.split(" WHERE r.race_id", 1)[1].split(" ORDER BY ", 1)[0]
    return where, params


@pytest.mark.asyncio
async def test_user_search_matches_only_visible_employees_by_athlete_name_and_bib():
    where, params = await _where(search="Иванов 003", employees_only=True, privileged=False)
    assert f"((({ROW_VISIBLE}) AND search_text(r.bib)=:bib)" in where
    assert f"({VISIBLE} AND strpos(a.name_key,:word0)>0)" in where
    assert f"{MEMBER[:-1]} AND strpos(ma.name_key,:word0)>0)" in where
    assert "full_name_raw" not in where
    assert params["word0"] == "иванов"


@pytest.mark.asyncio
async def test_privileged_raw_name_match_is_still_limited_to_visible_employees():
    where, _ = await _where(search="Иванов", employees_only=False, privileged=True)
    assert f"({VISIBLE} AND strpos(search_text(r.full_name_raw),:word0)>0)" in where
    raw_name_hits = where.count("r.full_name_raw")
    assert raw_name_hits == 1
    assert where.count(f"{VISIBLE} AND") >= 2


@pytest.mark.asyncio
async def test_search_without_visible_words_matches_nothing_by_name():
    where, _ = await _where(search="№ ---", employees_only=True, privileged=False)
    assert "false" in where


@pytest.mark.asyncio
async def test_service_forces_employees_only_for_regular_user_even_with_search():
    repo = RecordingRepo()

    async def race(race_id):
        return {"distance_m": 10000}

    repo.race = race
    await get_race_results(repo, 1, "Иванова", employees_only=False, privileged=False)
    sql, _ = repo.calls[0]
    where = "r.race_id" + sql.split(" WHERE r.race_id", 1)[1]
    assert where.startswith(f"r.race_id=:id AND r.duplicate_of IS NULL AND {ROW_VISIBLE} AND")


@pytest.mark.asyncio
async def test_employees_only_keeps_team_row_when_a_member_is_a_visible_employee():
    where, _ = await _where(employees_only=True, privileged=False)
    assert where == f"r.race_id=:id AND r.duplicate_of IS NULL AND {ROW_VISIBLE}"


@pytest.mark.asyncio
async def test_privileged_without_employees_only_sees_every_row():
    where, _ = await _where(employees_only=False, privileged=True)
    assert where == "r.race_id=:id AND r.duplicate_of IS NULL"


@pytest.mark.asyncio
async def test_select_masks_team_name_and_points_by_row_visibility():
    repo = RecordingRepo()
    await repo.protocol(1, employees_only=False, privileged=True)
    sql, _ = repo.calls[0]
    assert f"WHEN {ROW_VISIBLE} THEN COALESCE(r.full_name_raw, 'Участник')" in sql
    assert f"WHEN {ROW_VISIBLE} THEN sc.points" in sql
    assert f"{ROW_VISIBLE} AS visible" in sql


@pytest.mark.parametrize(
    "sport_clause",
    ["WHEN 'run' THEN 'run-v1'", "WHEN 'ski' THEN 'ski-v1'", "WHEN 'triathlon' THEN 'triathlon-v1'",
     "WHEN 'trail' THEN 'trail-v1'", "WHEN 'biathlon' THEN 'ski-v1'"],
)
@pytest.mark.asyncio
async def test_points_use_formula_version_of_race_sport(sport_clause):
    repo = RecordingRepo()
    await repo.protocol(1, employees_only=False, privileged=True)
    sql, _ = repo.calls[0]
    assert sport_clause in sql and "formula_version='run-v1'" not in sql


@pytest.mark.asyncio
async def test_race_counts_include_teams_with_visible_member():
    class Repo(RecordingRepo):
        async def row(self, sql, params=None):
            self.calls.append((" ".join(sql.split()), params))
            return {"finishers": 0, "sber_finishers": 0}

    repo = Repo()
    await repo.race_counts(1)
    assert MEMBER in repo.calls[0][0]


@pytest.mark.asyncio
async def test_athlete_result_finds_relay_team_through_member():
    class Repo(RecordingRepo):
        async def row(self, sql, params=None):
            self.calls.append((" ".join(sql.split()), params))

    repo = Repo()
    await repo.athlete_result(1, 5)
    sql, _ = repo.calls[0]
    assert "rm.athlete_id=:athlete_id" in sql and "TRUE AS visible" in sql
