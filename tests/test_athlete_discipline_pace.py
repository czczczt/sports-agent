"""Темп триатлона по этапам; моновиды без изменений."""

import pytest

from app.modules.athletes.service import discipline_pace, get_athlete_results

SPLITS = [{"code": "swim", "time_s": 1900.0}, {"code": "bike", "time_s": 9000.0}, {"code": "run", "time_s": 6330.0}]


def test_half_iron_with_splits_gives_leg_paces():
    pace = discipline_pace("triathlon", "IRONSTAR 113 Сочи", 113000, SPLITS)
    assert pace.swim_s_per_100m == pytest.approx(100.0)
    assert pace.bike_kmh == pytest.approx(36.0)
    assert pace.run_s_per_km == pytest.approx(300.0)


def test_sprint_without_splits_has_only_nones():
    pace = discipline_pace("triathlon", "Спринт", 25750, None)
    assert pace.model_dump() == {"swim_s_per_100m": None, "bike_kmh": None, "run_s_per_km": None}


def test_unknown_class_keeps_split_times_without_pace():
    pace = discipline_pace("triathlon", "Сириус", None, SPLITS)
    assert pace.bike_kmh is None and pace.run_s_per_km is None


def test_run_has_no_discipline_pace():
    assert discipline_pace("run", "10 км", 10000, None) is None


class Repo:
    def __init__(self, rows):
        self.rows = rows

    async def results(self, athlete_id):
        return self.rows

    async def relay_results(self, athlete_id):
        return []


def result_row(sport, name, dist, splits=None, team=None):
    return {
        "result_id": 1, "event_id": 1, "event_title": "E", "event_date": "2026-06-01", "source_name": "s",
        "race_id": 1, "distance_name": name, "norm_distance": None, "distance_m": dist, "place_abs": 1,
        "place_gender": 1, "max_fin_place": 10, "race_total_count": 10, "race_participants_count": 10,
        "chip_time_s": 17230.0, "gun_time_s": None, "status": "FIN", "bib": 1, "sport": sport, "splits": splits,
        "team_name": team, "rating_points": None, "rating_reason": None, "rating_breakdown_json": None,
    }


@pytest.mark.asyncio
async def test_results_list_pace_per_sport():
    rows = [result_row("triathlon", "IRONSTAR 113", 113000, SPLITS), result_row("run", "10 км", 10000),
            result_row("triathlon", "Эстафета", 113000, SPLITS, team="Команда")]
    tri, run, relay = await get_athlete_results(Repo(rows), 1)
    assert tri.pace_formatted == "-" and tri.discipline_pace.bike_kmh == pytest.approx(36.0)
    assert run.pace_formatted != "-" and run.discipline_pace is None
    assert relay.pace_formatted == "-"
