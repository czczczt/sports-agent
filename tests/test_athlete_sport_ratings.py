import pytest

from app.modules.athletes.schemas import AthleteResultItem
from app.modules.athletes.service import get_sport_ratings


class FakeRepo:
    def __init__(self, rows, rl=None):
        self._rows = rows
        self._rl = rl
        self.rl_season = None

    async def sport_ratings(self, athlete_id):
        return self._rows

    async def rl_points(self, athlete_id, season):
        self.rl_season = season
        return {"points": self._rl} if self._rl is not None else None


def row(sport, points=100.0):
    return {
        "sport": sport,
        "points": points,
        "best_points": 60.0,
        "starts_count": 2,
        "period_start": "2025-12-01",
        "period_end": "2026-12-01",
        "rank": 3,
    }


@pytest.mark.asyncio
async def test_totals_follow_sport_order_and_skip_missing():
    repo = FakeRepo([row("trail"), row("run"), row("triathlon")])
    totals = await get_sport_ratings(repo, 1)
    assert [t.sport for t in totals] == ["run", "triathlon", "trail"]
    assert all(t.rl_points is None for t in totals)


@pytest.mark.asyncio
async def test_ski_total_carries_rl_line():
    repo = FakeRepo([row("ski", 250.0)], rl=1524.0)
    (total,) = await get_sport_ratings(repo, 1)
    assert repo.rl_season == "2026/27"
    assert (total.rl_points, total.rl_divisor) == (1524.0, 7)
    assert total.rl_contribution == pytest.approx(217.714, abs=1e-3)


@pytest.mark.asyncio
async def test_ski_without_rl_has_no_rl_line():
    (total,) = await get_sport_ratings(FakeRepo([row("ski")]), 1)
    assert total.rl_points is None and total.rl_contribution is None


def test_breakdown_is_typed_and_keeps_extra_keys():
    item = AthleteResultItem(
        result_id=1, event_id=1, event_title="e", source_name="s", race_id=1,
        distance_name="d", time_formatted="-", pace_formatted="-", status="FIN",
        rating_breakdown={"sport": "triathlon", "class": "olympic", "r_max": 2500, "bgr": 1, "future": "x"},
    )
    dumped = item.model_dump(by_alias=True)["rating_breakdown"]
    assert dumped["class"] == "olympic" and dumped["r_max"] == 2500.0
    assert dumped["future"] == "x"


def _result_row(result_id, date, team_name=None):
    return {
        "result_id": result_id, "event_id": 1, "event_title": "e", "event_date": date,
        "sport": "triathlon", "source_name": "s", "race_id": 1, "distance_name": "d",
        "norm_distance": "sprint", "distance_m": None, "race_total_count": 10,
        "place_abs": 1, "place_gender": None, "chip_time_s": 3600.0, "gun_time_s": None,
        "rating_points": 100.0, "rating_reason": None,
        "rating_breakdown_json": '{"relay": true, "legs": 2, "team_type": "mix"}' if team_name else None,
        "status": "FIN", "bib": None, "max_fin_place": None, "race_participants_count": None,
        "splits": None, "team_name": team_name,
    }


class FakeResultsRepo:
    async def results(self, athlete_id):
        return [_result_row(1, "2026-05-01")]

    async def relay_results(self, athlete_id):
        return [_result_row(2, "2026-06-01", "Команда")]


@pytest.mark.asyncio
async def test_relay_rows_merge_into_results_by_date():
    from app.modules.athletes.service import get_athlete_results

    items = await get_athlete_results(FakeResultsRepo(), 1)
    assert [i.result_id for i in items] == [2, 1]
    assert items[0].team_name == "Команда"
    assert items[0].rating_breakdown.legs == 2
    assert items[1].team_name is None
