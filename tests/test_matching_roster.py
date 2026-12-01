"""Сопоставление строки импорта списка с карточками: auto обновляет, спорное не создаёт дубль, слабое создаёт."""

import pytest

from app.modules.matching import roster
from app.modules.matching.matcher import Candidate, RowInfo


@pytest.fixture
def candidates(monkeypatch):
    holder = {"items": []}

    async def fake(session, info):
        return holder["items"]

    monkeypatch.setattr(roster, "find_candidates", fake)
    return holder


async def decision(**fields):
    return await roster.match_roster_row(None, RowInfo(name="Иванов Иван", **fields), (0.9, 0.75))


@pytest.mark.asyncio
async def test_birth_data_and_confident_candidate_updates_existing(candidates):
    candidates["items"] = [Candidate(1, "Иванов Иван", birth_year=1985)]
    assert (await decision(birth_year=1985)).action == "auto"


@pytest.mark.asyncio
async def test_row_without_birth_data_is_ambiguous_not_duplicate(candidates):
    candidates["items"] = [Candidate(1, "Иванов Иван", birth_year=1985)]
    assert (await decision()).action == "pending"


@pytest.mark.asyncio
async def test_namesakes_are_ambiguous(candidates):
    candidates["items"] = [Candidate(1, "Иванов Иван", birth_year=1985), Candidate(2, "Иванов Иван", birth_year=1985)]
    result = await decision(birth_year=1985)
    assert result.action == "pending" and [item.athlete_id for item in result.candidates] == [1, 2]


@pytest.mark.asyncio
async def test_weak_or_missing_candidates_create_new(candidates):
    assert (await decision(birth_year=1985)).action == "none"
    candidates["items"] = [Candidate(1, "Петров Пётр", birth_year=1985)]
    assert (await decision(birth_year=1985)).action == "none"
