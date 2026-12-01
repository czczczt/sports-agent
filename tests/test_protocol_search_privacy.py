"""Поиск по протоколу (?search=) ограничен строками, видимыми роли: SQL-контракт без БД."""

import pytest

from app.modules.events.web_repository import EventsWebRepository
from app.services.events_service import get_race_results

VISIBLE = (
    "a.id IS NOT NULL AND a.is_hidden IS NOT TRUE "
    "AND (a.employee_status IS NULL OR a.employee_status != 'not_employee')"
)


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
    return sql.split(" WHERE ", 1)[1].split(" ORDER BY ", 1)[0], params


@pytest.mark.asyncio
async def test_user_search_matches_only_visible_employees_by_athlete_name_and_bib():
    where, params = await _where(search="Иванов 003", employees_only=True, privileged=False)
    assert f"(({VISIBLE} AND search_text(r.bib)=:bib)" in where
    assert f"({VISIBLE} AND strpos(a.name_key,:word0)>0)" in where
    assert "full_name_raw" not in where
    assert params["word0"] == "иванов"


@pytest.mark.asyncio
async def test_privileged_raw_name_match_is_still_limited_to_visible_employees():
    where, _ = await _where(search="Иванов", employees_only=False, privileged=True)
    assert f"({VISIBLE} AND strpos(search_text(r.full_name_raw),:word0)>0)" in where
    raw_name_hits = where.count("r.full_name_raw")
    assert raw_name_hits == 1
    assert where.count(f"{VISIBLE} AND") >= 3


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
    where = sql.split(" WHERE ", 1)[1]
    assert where.startswith(f"r.race_id=:id AND r.duplicate_of IS NULL AND {VISIBLE} AND")
