from __future__ import annotations

from datetime import date
from unittest.mock import AsyncMock

import pytest

from app.modules.rating.periods import (
    birth_year_range,
    matches_age,
    resolve_period,
)
from app.modules.rating.repository import RatingRepository


def test_birth_year_range_and_matching():
    assert birth_year_range(30, 39, 2026) == (1987, 1996)
    assert birth_year_range(60, None, 2026) == (None, 1966)
    assert birth_year_range(None, 17, 2026) == (2009, None)
    assert matches_age(1996, 30, 39, 2026)
    assert matches_age(1987, 30, 39, 2026)
    assert not matches_age(1997, 30, 39, 2026)
    assert matches_age(1950, 60, None, 2026)
    assert not matches_age(None, 18, 29, 2026)
    assert not matches_age(None, None, 29, 2026)


def test_resolve_period_rolling_is_none():
    assert resolve_period(None, "run") is None
    assert resolve_period("rolling", "ski") is None


def test_resolve_period_calendar_year():
    assert resolve_period("2025", "trail") == (date(2025, 1, 1), date(2025, 12, 31))


def test_resolve_period_ski_season():
    assert resolve_period("ski_2026_27", "ski") == (date(2026, 11, 1), date(2027, 5, 30))


@pytest.mark.parametrize(
    ("period", "sport"),
    [
        ("2025", "ski"),
        ("ski_2026_27", "run"),
        ("ski_2026_28", "ski"),
        ("1850", "run"),
        ("last-year", "run"),
    ],
)
def test_resolve_period_rejects_invalid(period, sport):
    with pytest.raises(ValueError):
        resolve_period(period, sport)


@pytest.mark.asyncio
async def test_window_period_filters_age_range_and_reports_period():
    repo = RatingRepository(AsyncMock())
    rows = [
        {
            "athlete_id": 1,
            "display_name": "А",
            "birth_year": 1990,
            "gender": "M",
            "points": 900.0,
            "best_points": 900.0,
            "starts_count": 1,
        },
        {
            "athlete_id": 2,
            "display_name": "Б",
            "birth_year": 1980,
            "gender": "M",
            "points": 800.0,
            "best_points": 800.0,
            "starts_count": 1,
        },
        {
            "athlete_id": 3,
            "display_name": "В",
            "birth_year": 1981,
            "gender": "F",
            "points": 700.0,
            "best_points": 700.0,
            "starts_count": 1,
        },
        {
            "athlete_id": 4,
            "display_name": "Г",
            "birth_year": None,
            "gender": "F",
            "points": 600.0,
            "best_points": 600.0,
            "starts_count": 1,
        },
    ]
    for row in rows:
        row.update(club=None, employee_status="presumed")

    async def mock_fetch(query, *args):
        if "c.date_begin BETWEEN" in query:
            assert args[:2] == (date(2025, 1, 1), date(2025, 12, 31))
            return rows
        return []

    repo.fetch = mock_fetch

    page = await repo.get_rating_page(
        sport="run",
        age_from=40,
        age_to=49,
        window=(date(2025, 1, 1), date(2025, 12, 31)),
    )

    assert page["as_of"] is None
    assert page["period_start"] == "2025-01-01"
    assert page["period_end"] == "2025-12-31"
    assert [r["athlete_id"] for r in page["rows"]] == [2, 3]
    assert [r["rank"] for r in page["rows"]] == [1, 2]
    assert page["total"] == 2


def test_rating_api_rejects_invalid_filters(client, session_headers):
    headers = session_headers("user")
    assert client.get("/api/rating?period=nonsense", headers=headers).status_code == 422
    assert client.get("/api/rating?sport=ski&period=2025", headers=headers).status_code == 422
    assert client.get("/api/rating?sport=run&period=ski_2026_27", headers=headers).status_code == 422
    assert client.get("/api/rating?period=2025&as_of=2026-01-01", headers=headers).status_code == 422
    assert client.get("/api/rating?age_from=40&age_to=30", headers=headers).status_code == 422
    assert client.get("/api/rating?age_from=121", headers=headers).status_code == 422
    assert client.get("/api/rating?age_from=-1", headers=headers).status_code == 422
    assert client.get("/api/rating?employee=nobody", headers=headers).status_code == 422
    assert client.get("/api/rating?date_from=2026-02-01&date_to=2026-01-01", headers=headers).status_code == 422
    assert client.get("/api/rating?date_from=2026-01-01&period=2025", headers=headers).status_code == 422
    assert client.get("/api/rating?date_to=2026-01-01&as_of=2026-01-01", headers=headers).status_code == 422


def test_rating_api_accepts_new_params(client, session_headers):
    headers = session_headers("user")
    res = client.get("/api/rating?sport=run&age_from=30&age_to=39&period=2025", headers=headers)
    assert res.status_code == 200
    assert res.json()["period_start"] == "2025-01-01"
    assert res.json()["period_end"] == "2025-12-31"
    res = client.get("/api/rating?date_from=2026-03-01&date_to=2026-06-30&employee=active", headers=headers)
    assert res.status_code == 200
    assert res.json()["period_start"] == "2026-03-01"
    assert res.json()["period_end"] == "2026-06-30"
