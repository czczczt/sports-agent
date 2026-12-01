from __future__ import annotations

from datetime import date
from unittest.mock import AsyncMock

import pytest

from app.modules.rating.periods import (
    birth_year_bounds,
    matches_age_group,
    normalize_age_group,
    resolve_period,
)
from app.modules.rating.repository import RatingRepository


def test_normalize_age_group_accepts_url_decoded_plus():
    assert normalize_age_group("60 ") == "60+"
    assert normalize_age_group("60+") == "60+"
    assert normalize_age_group("30-39") == "30-39"
    assert normalize_age_group(None) is None
    assert normalize_age_group("") is None


@pytest.mark.parametrize("value", ["20-29", "60", "all", "18-30"])
def test_normalize_age_group_rejects_unknown(value):
    with pytest.raises(ValueError):
        normalize_age_group(value)


def test_birth_year_bounds_and_matching():
    assert birth_year_bounds("30-39", 2026) == (1987, 1996)
    assert birth_year_bounds("60+", 2026) == (None, 1966)
    assert matches_age_group(1996, "30-39", 2026)
    assert matches_age_group(1987, "30-39", 2026)
    assert not matches_age_group(1997, "30-39", 2026)
    assert matches_age_group(1950, "60+", 2026)
    assert not matches_age_group(None, "18-29", 2026)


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
async def test_window_period_filters_age_group_and_reports_period():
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

    async def mock_fetch(query, *args):
        if "c.date_begin BETWEEN" in query:
            assert args[:2] == (date(2025, 1, 1), date(2025, 12, 31))
            return rows
        return []

    repo.fetch = mock_fetch

    page = await repo.get_rating_page(
        sport="run",
        age_group="40-49",
        window=(date(2025, 1, 1), date(2025, 12, 31)),
    )

    assert page["as_of"] is None
    assert page["period_start"] == "2025-01-01"
    assert page["period_end"] == "2025-12-31"
    assert [r["athlete_id"] for r in page["rows"]] == [2, 3]
    assert [r["rank"] for r in page["rows"]] == [1, 2]
    assert page["total"] == 2


def test_rating_api_rejects_unknown_filters(client, session_headers):
    headers = session_headers("user")
    assert client.get("/api/rating?age_group=20-29", headers=headers).status_code == 422
    assert client.get("/api/rating?period=nonsense", headers=headers).status_code == 422
    assert client.get("/api/rating?sport=ski&period=2025", headers=headers).status_code == 422
    assert client.get("/api/rating?sport=run&period=ski_2026_27", headers=headers).status_code == 422
    assert client.get("/api/rating?period=2025&as_of=2026-01-01", headers=headers).status_code == 422


def test_rating_api_accepts_new_params(client, session_headers):
    headers = session_headers("user")
    res = client.get("/api/rating?sport=run&age_group=30-39&period=2025", headers=headers)
    assert res.status_code == 200
    assert res.json()["period_start"] == "2025-01-01"
    assert res.json()["period_end"] == "2025-12-31"
    assert client.get("/api/rating?age_group=60%2B", headers=headers).status_code == 200
